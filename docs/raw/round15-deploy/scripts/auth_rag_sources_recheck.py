"""
ตรวจซ้ำเฉพาะข้อ ค ของ auth_sources_round15.py — คำตอบสาย RAG ผ่าน /chat ที่ตรวจสิทธิ์

คำถามเดิมที่ผมเลือก ("มีกิจกรรมเสริมหลักสูตรอะไรบ้าง") ถูกด่านรายชื่อหลักสูตรตอบไปก่อน
จึงไม่เคยถึงขั้นค้นเอกสาร — เป็นความผิดของคำถามที่เลือก ไม่ใช่ของระบบ
รอบนี้ใช้คำถามที่ชั้นข้อมูลไม่มีให้ตอบจริง (การวัดและประเมินผล) และยังไม่เคยถามบน production

ถ้าบรรทัด timing บอกว่า cache_hit ให้รายงานว่า "ยังยืนยันไม่ได้" ไม่นับว่าผ่าน
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import create_engine, text

from app.core.security import create_access_token

BASE = "http://localhost:8000"
Q = (sys.argv[1] if len(sys.argv) > 1 else
     "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2566 มีสิ่งสนับสนุนการเรียนรู้อะไรบ้าง")

eng = create_engine(os.environ["DATABASE_URL"], future=True)
with eng.begin() as c:
    uid = c.execute(text("SELECT id FROM users WHERE is_active ORDER BY created_at LIMIT 1")).scalar()
    cached = c.execute(text(
        "SELECT count(*) FROM chat_answer_cache WHERE question_key = :k"),
        {"k": __import__("re").sub(r"(?i)\b(ครับ|ค่ะ|คะ|หรอ|หรือ)\b", "", Q).lower()}).scalar()
print(f"  แถวในแคชที่ตรงกับคำถามนี้ (ประมาณจาก question_key): {cached}")
token = create_access_token(str(uid))

req = urllib.request.Request(
    BASE + "/chat",
    data=json.dumps({"message": Q}).encode("utf-8"),
    headers={"content-type": "application/json", "authorization": "Bearer " + token},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        code, d = r.status, json.loads(r.read().decode("utf-8"))
except urllib.error.HTTPError as e:
    code, d = e.code, {"detail": e.read().decode("utf-8", "replace")[:300]}

reply = d.get("reply") or ""
srcs = d.get("sources") or []
print(f"  HTTP {code} · status={d.get('status')} · top_score={d.get('top_score')}"
      f" · citations={len(d.get('citations') or [])}")
print(f"  คำตอบ (ย่อ): {' '.join(reply.split())[:260]}")
print(f"  คำตอบ (ท้าย): {' '.join(reply.split())[-160:]}")
for s in srcs:
    print("  source: " + json.dumps(
        {k: s.get(k) for k in ("file", "page_start", "claim_status", "unverified_claims",
                               "answer_coverage")}, ensure_ascii=False))
if not srcs:
    print("  source: (ว่าง)")
print(f"  คีย์ของรายการแรกใน sources: {sorted(srcs[0].keys()) if srcs else '(ไม่มี)'}")
