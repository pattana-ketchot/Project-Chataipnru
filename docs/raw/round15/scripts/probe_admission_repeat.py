"""วัดซ้ำคำถามคุณสมบัติผู้สมัครหลายสำนวน โดยปิดแคช — ทั้ง /chat-web และ /chat

คำตอบมาจากชั้นข้อมูลที่ตรวจรับแล้ว ไม่เรียกโมเดล จึงต้องได้ข้อความเดิมทุกรอบ
ถ้าต่างกันแม้รอบเดียว แปลว่ายังมีขั้นที่ไม่คงที่ปนอยู่ ต้องรายงาน
"""
import hashlib
import json
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.security import create_access_token  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import chat as C  # noqa: E402

C.cache_lookup = lambda db, q, v: None
C.cache_store = lambda *a, **k: None
CLIENT = TestClient(app)

with SessionLocal() as db:
    uid = db.scalars(select(User.id).limit(1)).first()
AUTH = {"Authorization": f"Bearer {create_access_token(str(uid))}"}

QS = [
    "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร",
    "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2566 คุณสมบัติผู้สมัครมีอะไรบ้าง",
    "ใครสมัครเรียนเทคโนโลยีสารสนเทศได้",
    "สมัครเรียนเทคโนโลยีสารสนเทศ ต้องจบอะไรมา",
    "หลักสูตรเทคโนโลยีสารสนเทศรับผู้จบ ปวส. ไหม",
    "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2561 คุณสมบัติผู้สมัครมีอะไรบ้าง",
    "คุณสมบัติของผู้เข้าศึกษาหลักสูตรวิทยาการคอมพิวเตอร์มีอะไรบ้าง",
]
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5

print(f"== /chat-web · {len(QS)} สำนวน × {ROUNDS} รอบ (ปิดแคช) ==")
seen: dict[str, dict] = {q: {} for q in QS}
SENT: list[float] = []
for r in range(ROUNDS):
    for q in QS:
        # ด่านจำกัดอัตรา 20 คำขอ/นาที/IP — ถ้ายิงรวดเดียวจะได้ข้อความจำกัดอัตราปนมา
        # แล้วดูเหมือนคำตอบ "ไม่คงที่" ซึ่งไม่ใช่ความจริงของคำตอบ
        SENT[:] = [t for t in SENT if time.monotonic() - t < 60.0]
        if len(SENT) >= 17:
            time.sleep(60.0 - (time.monotonic() - SENT[0]) + 0.3)
            SENT[:] = [t for t in SENT if time.monotonic() - t < 60.0]
        SENT.append(time.monotonic())
        body = CLIENT.post("/chat-web", json={"messages": [{"role": "user", "content": q}]}).text.strip()
        seen[q].setdefault(hashlib.sha256(body.encode()).hexdigest()[:12], body)
for q in QS:
    forms = seen[q]
    print(f"  {'คงที่ทุกรอบ' if len(forms) == 1 else '** ไม่คงที่ **'}  {len(forms)} รูปแบบ  {q[:62]}")
    if len(forms) > 1:
        for h, body in forms.items():
            print(f"     [{h}] {' '.join(body.split())[:150]}")

print()
print("== /chat (JSON มีการตรวจสิทธิ์) — ช่อง sources ของคำตอบคุณสมบัติ ==")
for q in QS[:2] + QS[5:]:
    res = CLIENT.post("/chat", headers=AUTH, json={"message": q})
    d = res.json()
    print(f"  [{res.status_code}] {q[:58]}")
    print("     status:", d.get("status"), "· citations:", len(d.get("citations") or []),
          "· top_score:", d.get("top_score"))
    for s in (d.get("sources") or []):
        print("     source:", json.dumps({k: s.get(k) for k in
              ("file", "page_start", "course_title", "claim_status")}, ensure_ascii=False))
    if not d.get("sources"):
        print("     source: (ว่าง)")
