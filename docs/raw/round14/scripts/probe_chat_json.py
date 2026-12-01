"""ตรวจเส้นทาง POST /chat (JSON มีการตรวจสิทธิ์) ว่าช่อง sources พาสถานะการตรวจข้ออ้างออกไปด้วย

รันในคอนเทนเนอร์ของ image ที่จะปล่อย · ปิดแคช · ใช้โมเดลจริงสำหรับคำถามสาย RAG
"""
import json
import sys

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
    ("คำตอบจากฐาน", "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"),
    ("คำตอบสาย RAG", "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร"),
    ("คำตอบหลายเอกสาร", "วิทยาการคอมพิวเตอร์กับเทคโนโลยีสารสนเทศต่างกันอย่างไร"),
]
for label, q in QS:
    r = CLIENT.post("/chat", headers=AUTH, json={"message": q})
    print("=" * 95)
    print(f"[{label}] {q}")
    print("  HTTP", r.status_code)
    if r.status_code != 200:
        print("  body:", r.text[:200])
        continue
    d = r.json()
    print("  คีย์ที่ได้:", sorted(d))
    print("  status:", d.get("status"), "· top_score:", d.get("top_score"),
          "· citations:", len(d.get("citations") or []))
    print("  reply (ท้าย 180 ตัวอักษร):", " ".join((d.get("reply") or "").split())[-180:])
    for s in (d.get("sources") or []):
        print("   source:", json.dumps({k: s.get(k) for k in
              ("file", "page_start", "claim_status", "unverified_claims", "answer_coverage")},
              ensure_ascii=False))
    if not d.get("sources"):
        print("   source: (ว่าง)")
