"""อ่านข้อความของหน้าที่คำตอบอ้างถึง (อ่านอย่างเดียว) เพื่อตรวจข้ออ้างที่ระบบบอกว่ายืนยันไม่ได้"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
from sqlalchemy import create_engine, text  # noqa: E402

WANT = [("cs66.pdf", 13, ["94", "30", "6"]),
        ("cs66_brief.pdf", 4, ["94", "30", "6"]),
        ("ma64.pdf", 139, ["แคลคูลัส", "รายวิชา"]),
        ("ma64.pdf", 20, ["แคลคูลัส", "รายวิชา"])]

eng = create_engine(os.environ["DATABASE_URL"], future=True)
with eng.begin() as c:
    for fname, page, needles in WANT:
        rows = c.execute(text(
            "select ch.content from course_chunks ch "
            "join course_documents d on d.id = ch.document_id "
            "where d.original_filename = :f and ch.page_number = :p order by ch.id"),
            {"f": fname, "p": page}).all()
        page_text = " ".join(r[0] for r in rows)
        flat = re.sub(r"\s+", "", page_text)
        print("=" * 100)
        print(f"{fname} หน้า {page} · {len(rows)} ชิ้น · {len(flat)} ตัวอักษร (ตัดช่องว่าง)")
        for n in needles:
            hits = [m.start() for m in re.finditer(re.escape(n), flat)]
            print(f"  '{n}' พบ {len(hits)} ครั้ง")
            for i in hits[:3]:
                print(f"     บริบท: …{flat[max(0, i - 55):i + len(n) + 20]}…")
