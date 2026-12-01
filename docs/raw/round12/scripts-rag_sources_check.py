"""
ตรวจที่มาของคำตอบสาย RAG ผ่าน /chat ที่ตรวจสิทธิ์ — รันในคอนเทนเนอร์ backend
อ่านอย่างเดียว ไม่เขียนอะไรนอกจากบทสนทนาที่ระบบบันทึกตามปกติ
"""
from __future__ import annotations
import json, os, sys, time, urllib.error, urllib.request
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from sqlalchemy import create_engine, text
from app.core.security import create_access_token

Q = [
    ("r1-02", "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 โครงสร้างหลักสูตรแบ่งเป็นหมวดอะไร"),
    ("r1-05", "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม"),
    ("r1-06", "หลักสูตรวิทยาการคอมพิวเตอร์เรียนกี่ปี"),
    ("r1-07", "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร"),
    ("c1-01", "วิทยาการคอมพิวเตอร์กับเทคโนโลยีสารสนเทศต่างกันอย่างไร"),
]

eng = create_engine(os.environ["DATABASE_URL"], future=True)
with eng.begin() as c:
    uid = c.execute(text("SELECT id FROM users WHERE is_active ORDER BY created_at LIMIT 1")).scalar()
tok = create_access_token(str(uid))
print("ใช้บัญชีที่มีอยู่แล้วหนึ่งราย (ไม่แสดงอีเมลและไม่แสดง token)")

for qid, q in Q:
    time.sleep(4)
    req = urllib.request.Request(
        "http://localhost:8000/chat",
        data=json.dumps({"message": q}).encode("utf-8"),
        headers={"content-type": "application/json", "authorization": "Bearer " + tok},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            code, d = r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"[{qid}] HTTP {e.code} · {e.read().decode('utf-8','replace')[:160]}")
        continue
    cits = d.get("citations") or []
    srcs = d.get("sources") or []
    print(f"[{qid}] HTTP {code} · status={d.get('status')} · top_score={d.get('top_score')}")
    print(f"   search_query: {d.get('search_query')}")
    print(f"   citations: {len(cits)} รายการ")
    for c0 in cits[:4]:
        print(f"     - {c0.get('course_title')} หน้า {c0.get('page_number')} score={c0.get('score'):.3f}"
              if c0.get("score") is not None else f"     - {c0}")
    print(f"   source: {json.dumps(d.get('source'), ensure_ascii=False)}")
    print(f"   sources: {len(srcs)} รายการ {json.dumps(srcs, ensure_ascii=False)[:300]}")
    print(f"   มีคำว่า 'ที่มา' ในเนื้อคำตอบ: {'ที่มา' in (d.get('reply') or '')}")
