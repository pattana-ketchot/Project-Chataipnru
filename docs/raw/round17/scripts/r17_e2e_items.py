"""ทดสอบปลายทางจริงในสภาพแวดล้อมทดสอบ: คำถามรายการหลายสำนวน + คำตอบหลายหน้า/หลายหลักสูตร

ปิดแคช · ยิงผ่าน /chat-web ด้วย TestClient (ปั๊ม generator แบบเดียวกับ uvicorn)
พิมพ์บรรทัดที่มา และ "ข้อความหลักฐานของแต่ละหน้า" ที่ยืนยันแต่ละรายการ
"""
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from sqlalchemy import text  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services.answer_evidence import list_items, normalise  # noqa: E402

C.cache_lookup = lambda db, q, v: None
C.cache_store = lambda *a, **k: None
CLIENT = TestClient(app)

QS = [
    "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม",
    "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีแคลคูลัสอะไรบ้าง",
    "คณิตศาสตร์ 2564 เรียนแคลคูลัสกี่ตัว",
    "วิชาแคลคูลัสของหลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาอะไร",
    "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 โครงสร้างหลักสูตรแบ่งเป็นหมวดอะไร",
    "วิทยาการคอมพิวเตอร์กับเทคโนโลยีสารสนเทศต่างกันอย่างไร",
]
SRC = re.compile(r"^(ที่มา:|ที่มา \(|หน้าที่ใกล้เคียงคำตอบ|ยังยืนยันไม่ได้จากหน้าที่อ้าง)")
PAGE_REF = re.compile(r"([a-z0-9_]+\.pdf) หน้า (\d+)")
SENT: list[float] = []


def page_text(db, fname: str, page: int) -> str:
    row = db.execute(text(
        "select string_agg(ch.content, ' ' order by ch.id) "
        "from course_chunks ch join course_documents d on d.id = ch.document_id "
        "where d.original_filename = :f and ch.page_number = :p"),
        {"f": fname, "p": page}).scalar()
    return row or ""


with SessionLocal() as db:
    for q in QS:
        SENT[:] = [t for t in SENT if time.monotonic() - t < 60.0]
        if len(SENT) >= 17:
            time.sleep(60.0 - (time.monotonic() - SENT[0]) + 0.3)
        SENT.append(time.monotonic())
        t0 = time.perf_counter()
        body = CLIENT.post("/chat-web", json={"messages": [{"role": "user", "content": q}]}).text.strip()
        took = time.perf_counter() - t0
        srclines = [ln.strip() for ln in body.split("\n") if SRC.match(ln.strip())]
        answer = "\n".join(ln for ln in body.split("\n") if not SRC.match(ln.strip())).strip()
        items = list_items(body)
        print("=" * 108)
        print(f"[{took:.2f}s] {q}")
        print(f"  คำตอบ: {' '.join(answer.split())[:420]}")
        print(f"  บรรทัดที่มา: {' / '.join(srclines) if srclines else '(ไม่มี)'}")
        print(f"  รายการที่คำตอบไล่ชื่อ ({len(items)}): {list(items)[:8]}")
        refs = [(f, int(p)) for f, p in PAGE_REF.findall(" ".join(srclines))]
        for fname, page in dict.fromkeys(refs):
            flat = normalise(page_text(db, fname, page))
            print(f"  -- หลักฐานในหน้า {fname} หน้า {page} ({len(flat)} ตัวอักษรหลังตัดสระ) --")
            if not items:
                print("     (คำตอบความเรียง — ดูสถานะข้ออ้างจากบรรทัดที่มา)")
            for it in items[:8]:
                n = normalise(it)
                i = flat.find(n)
                if i >= 0:
                    print(f"     ✓ {it}: …{flat[max(0, i - 36):i + len(n) + 24]}…")
                else:
                    print(f"     · {it}: ไม่พบในหน้านี้")
