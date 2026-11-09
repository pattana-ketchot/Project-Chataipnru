"""
เทียบรายการที่อ้าง "หน้า 1" กับไฟล์ PDF ต้นฉบับโดยตรง

    python -m eval.find_major_pdf_verify

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่แก้สถานะเผยแพร่ · ไม่แก้ชื่อผู้ตรวจ

ต่างจาก `find_major_provenance_check.py` อย่างไร
-----------------------------------------------
ไฟล์นั้นเทียบกับ **คลังข้อความที่นำเข้าแล้ว** ถ้าตัวสกัดกำหนดเลขหน้าผิดตั้งแต่ต้น
การเทียบแบบนั้นจะผ่านไปด้วย · ไฟล์นี้เปิด **ไฟล์ PDF จริง** ด้วย PyMuPDF (ตัวเดียวกับ
ที่ `pipeline/extract_pdf.py` ใช้) แล้วอ่านข้อความของหน้านั้นมาเทียบ จึงปิดช่องว่างนั้น

ถ้าหาไฟล์ไม่ได้ จะรายงานว่า **ยังไม่ยืนยัน** ไม่เดาและไม่ถือว่าผ่าน
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal

HERE = Path(__file__).parent
PDF_DIR = HERE / "pdf_src"
OUT = HERE / "pdf_verify.json"
_WS = re.compile(r"[\s ​]+")
_PREFIX = re.compile(r"^(อาชีพที่สามารถประกอบได้|วัตถุประสงค์ของหลักสูตร)\s*")


def squash(s: str) -> str:
    return _WS.sub("", s or "")


# ความเพี้ยนของตัวสกัดข้อความที่ยืนยันแล้ว — ต้องชดเชยตอนเทียบ ไม่ใช่ตอนเก็บข้อมูล
#
# PyMuPDF อ่าน **สระ อำ (U+0E33)** ของบางฟอนต์ออกมาเป็น **สระ อา (U+0E32)** เพราะ
# นิคหิตหายไป · "ทำงาน" จึงกลายเป็น "ทางาน" และ "นำ" กลายเป็น "นา"
# วัดแล้วว่าเป็นสาเหตุของความไม่ตรงทั้ง 5 รายการ และเป็นสาเหตุเดียว
# (ตรวจทีละอักขระแล้วพบว่าจุดที่ต่างกันเป็น U+0E33 เทียบ U+0E32 ทุกจุด)
#
# ฝั่งฐานข้อมูลเก็บ "ทำงาน" ไว้ถูกต้อง ความเพี้ยนอยู่ที่ตัวอ่าน PDF ของการตรวจนี้
# จึงยุบ U+0E33 เป็น U+0E32 **ทั้งสองฝั่ง** เพื่อให้เทียบได้ โดยไม่แก้ข้อมูลใด
def fold_sara_am(s: str) -> str:
    return (s or "").replace("ำ", "า")


def main() -> None:
    try:
        import fitz
    except ImportError:
        print("** ไม่มี PyMuPDF ในสภาพแวดล้อมนี้ — ยังยืนยันกับ PDF ต้นฉบับไม่ได้ **")
        return

    with SessionLocal() as db:
        items = db.execute(text("""
            select f.course_title, f.item_type, f.seq, f.body, f.source_filename,
                   f.page_start, f.page_end, f.reviewed_by,
                   d.page_count as db_page_count
            from exp.fill_published f
            left join course_documents d on d.id = f.document_id
            where f.page_start = 1 and f.page_end = 1
            order by f.source_filename, f.seq
        """)).mappings().all()
    print(f"รายการที่อ้างหน้า 1 เท่านั้น: {len(items)} รายการ")

    # ข้อความของทุกหน้าในไฟล์ PDF จริง (เก็บไว้เทียบเผื่อข้อความอยู่หน้าอื่น)
    pdf_pages: dict[str, list[str]] = {}
    for fn in sorted({i["source_filename"] for i in items}):
        path = PDF_DIR / fn
        if not path.exists():
            print(f"  {fn}: ** ไม่พบไฟล์ที่ {path} — ยังไม่ยืนยัน **")
            continue
        with fitz.open(path) as doc:
            pdf_pages[fn] = [p.get_text() for p in doc]
        print(f"  {fn}: เปิดได้ {len(pdf_pages[fn])} หน้า"
              f" · ขนาด {path.stat().st_size:,} ไบต์")

    rows, tally = [], {}
    for it in items:
        fn = it["source_filename"]
        body = squash(_PREFIX.sub("", it["body"]))
        if fn not in pdf_pages:
            verdict, found = "ยังไม่ยืนยัน — ไม่พบไฟล์ PDF ต้นฉบับ", None
        else:
            pages = pdf_pages[fn]
            page1 = squash(pages[0]) if pages else ""
            if body and body in page1:
                verdict, found = "ตรงกับหน้า 1 ของ PDF ต้นฉบับ", 1
            elif body and fold_sara_am(body) in fold_sara_am(page1):
                verdict, found = ("ตรงกับหน้า 1 เมื่อชดเชยสระ อำ ที่ตัวอ่าน PDF ทำหาย", 1)
            else:
                hits = [n + 1 for n, t in enumerate(pages)
                        if body and fold_sara_am(body) in fold_sara_am(squash(t))]
                if hits:
                    verdict, found = "** อยู่หน้าอื่นของ PDF ต้นฉบับ **", hits
                else:
                    verdict, found = "** ไม่พบข้อความนี้ใน PDF ต้นฉบับเลย **", None
        tally[verdict] = tally.get(verdict, 0) + 1
        n_pdf = len(pdf_pages.get(fn, [])) or None
        rows.append({"file": fn, "item_type": it["item_type"], "seq": it["seq"],
                     "programme": it["course_title"], "reviewed_by": it["reviewed_by"],
                     "pdf_pages": n_pdf, "db_page_count": it["db_page_count"],
                     "page_count_matches": (n_pdf == it["db_page_count"])
                     if n_pdf else None,
                     "verdict": verdict, "found_on_pages": found,
                     "body_head": it["body"][:70]})

    print("\n=== ผลเทียบกับ PDF ต้นฉบับ ===")
    for k, n in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {k:48s} {n}")

    print("\n=== รายรายการ ===")
    for r in rows:
        extra = f" (พบหน้า {r['found_on_pages']})" if r["found_on_pages"] not in (None, 1) else ""
        print(f"  {r['file']:17s} {r['item_type']:10s} seq {r['seq']:2d}  {r['verdict']}{extra}")
        print(f"      {r['body_head']}")

    print("\n=== จำนวนหน้า: PDF ต้นฉบับ เทียบ ที่บันทึกในฐาน ===")
    for fn in sorted(pdf_pages):
        db_n = next((r["db_page_count"] for r in rows if r["file"] == fn), None)
        ok = len(pdf_pages[fn]) == db_n
        print(f"  {fn:17s} PDF {len(pdf_pages[fn]):3d} หน้า · ฐานบันทึก {db_n} หน้า"
              f"  {'ตรงกัน' if ok else '** ไม่ตรง **'}")

    OUT.write_text(json.dumps(
        {"note": "เทียบรายการที่อ้างหน้า 1 กับไฟล์ PDF ต้นฉบับด้วย PyMuPDF"
                 " · อ่านอย่างเดียว ไม่แก้สถานะเผยแพร่หรือชื่อผู้ตรวจ",
         "tally": tally, "items": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
