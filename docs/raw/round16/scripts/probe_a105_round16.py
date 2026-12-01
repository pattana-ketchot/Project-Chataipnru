"""ตรวจเหตุผลของข้อ a1-05 กับเอกสารของแต่ละหลักสูตรด้วยมือ (อ่านอย่างเดียว)

เงื่อนไขที่ตรวจ: ถ้อยคำในเหตุผลของสาขาหนึ่ง ต้องมีที่มาในเอกสาร "ของสาขานั้น"
ไม่ใช่ของสาขาอื่น — อาการยืมข้ามหลักสูตรคือสิ่งที่พบในรอบ 13
เทียบด้วยข้อความที่ตัดสระ/วรรณยุกต์ (normalise) เพราะ PDF ภาษาไทยเก็บสระในย่าน PUA
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
from sqlalchemy import create_engine, text  # noqa: E402

from app.services.answer_evidence import normalise  # noqa: E402

GROUPS = {
    "วิทยาการคอมพิวเตอร์ (CS)": (["cs66.pdf", "cs66_brief.pdf", "cs61.pdf"],
        ["นวัตกรรมทางคอมพิวเตอร์", "หลักการทางวิทยาการคอมพิวเตอร์",
         "ความรู้และหลักการ", "พัฒนานวัตกรรม"]),
    "เทคโนโลยีสารสนเทศ (IT)": (["it66.pdf", "it66_brief.pdf", "it61.pdf"],
        ["ความรู้ความเชี่ยวชาญ", "ยุคดิจิทัล", "ผลิตบัณฑิตด้านเทคโนโลยีสารสนเทศ",
         "ตอบสนองแรงงาน"]),
    "คอมพิวเตอร์แอนิเมชันและมัลติมีเดีย": (["animation64.pdf", "animation69.pdf"],
        ["คอมพิวเตอร์", "แอนิเมชัน", "ซอฟต์แวร์", "โปรแกรม"]),
}

eng = create_engine(os.environ["DATABASE_URL"], future=True)
with eng.begin() as c:
    names = [r[0] for r in c.execute(text(
        "select distinct original_filename from course_documents order by 1"))]
    print("เอกสารในคลังทั้งหมด:")
    print("  " + ", ".join(names))
    print()
    for label, (files, phrases) in GROUPS.items():
        print("=" * 100)
        print(f"กลุ่ม {label} · เอกสารที่ค้น: {files}")
        rows = c.execute(text(
            "select d.original_filename, ch.page_number, ch.content "
            "from course_chunks ch join course_documents d on d.id = ch.document_id "
            "where d.original_filename = any(:f)"), {"f": files}).all()
        if not rows:
            print("  (ไม่พบเอกสารชื่อนี้ในคลัง)")
            continue
        flat = {}
        for fn, pg, content in rows:
            flat.setdefault((fn, pg), []).append(content)
        for ph in phrases:
            n = normalise(ph)
            hits = [(fn, pg) for (fn, pg), parts in flat.items()
                    if n and n in normalise(" ".join(parts))]
            print(f"  '{ph}' พบใน {len(hits)} หน้า: {sorted(hits)[:6]}")
