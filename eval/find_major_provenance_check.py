"""
ตรวจว่าข้อความของรายการที่เผยแพร่แล้ว อยู่ในไฟล์และหน้าที่มันอ้างจริงหรือไม่

    python -m eval.find_major_provenance_check

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่แก้สถานะเผยแพร่ · ไม่เขียนอะไรลงฐาน

วิธีเทียบ
--------
ข้อความใน PDF ไทยที่สกัดออกมามีการขึ้นบรรทัดและช่องว่างแทรกกลางคำเป็นปกติ
การเทียบแบบตรงตัวจะได้ "ไม่พบ" ปลอมเกือบทุกรายการ จึง **ตัดอักขระว่างทุกชนิดออก
จากทั้งสองฝั่งก่อนเทียบ** (ช่องว่าง แท็บ ขึ้นบรรทัด และ non-breaking space)

ผลที่เป็นไปได้
    พบในหน้าที่อ้าง        ที่มาตรวจครบ
    พบในไฟล์เดียวกันแต่หน้าอื่น   ไฟล์ถูก แต่ **เลขหน้าผิด** — ยังไม่นับว่าตรวจครบ
    ไม่พบในไฟล์ที่อ้าง      ที่มายืนยันไม่ได้ — ยังไม่นับว่าตรวจครบ
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal

HERE = Path(__file__).parent
OUT = HERE / "provenance_check.json"
_WS = re.compile(r"[\s ​]+")
# ตัดคำนำหน้าที่การทดลองใส่เข้าไปเอง ไม่ใช่ถ้อยคำในเอกสาร
_PREFIX = re.compile(r"^(อาชีพที่สามารถประกอบได้|วัตถุประสงค์ของหลักสูตร)\s*")


def squash(s: str) -> str:
    return _WS.sub("", s or "")


def main() -> None:
    with SessionLocal() as db:
        items = db.execute(text("""
            select id, course_title, item_type, seq, body, source_filename,
                   page_start, page_end, reviewed_by, document_id::text as doc
            from exp.fill_published order by source_filename, item_type, seq
        """)).mappings().all()
        print(f"รายการที่เผยแพร่แล้วในชุดทดลอง {len(items)} รายการ")

        # ข้อความรายหน้าของทุกไฟล์ (รวมทุกชิ้นในหน้าเดียวกัน)
        pages: dict[tuple[str, int], str] = {}
        whole: dict[str, str] = {}
        for r in db.execute(text("""
                select d.original_filename as fn, ch.page_number as pg, ch.content
                from course_chunks ch join course_documents d on d.id = ch.document_id
                where ch.page_number is not null""")).all():
            key = (r.fn, r.pg)
            pages[key] = pages.get(key, "") + (r.content or "")
            whole[r.fn] = whole.get(r.fn, "") + (r.content or "")
        sq_pages = {k: squash(v) for k, v in pages.items()}
        sq_whole = {k: squash(v) for k, v in whole.items()}

        rows, tally = [], Counter()
        for it in items:
            body = squash(_PREFIX.sub("", it["body"]))
            fn = it["source_filename"]
            # ข้อความสั้นมากเทียบไม่ได้อย่างมีความหมาย
            if len(body) < 12:
                verdict, found_on = "ข้อความสั้นเกินกว่าจะเทียบได้", None
            else:
                cited = [p for p in range(it["page_start"], it["page_end"] + 1)]
                if any(body in sq_pages.get((fn, p), "") for p in cited):
                    verdict, found_on = "พบในหน้าที่อ้าง", None
                elif fn in sq_whole and body in sq_whole[fn]:
                    hits = [p for (f, p), t in sq_pages.items() if f == fn and body in t]
                    verdict = "** พบในไฟล์เดียวกันแต่หน้าอื่น **"
                    found_on = sorted(hits)
                else:
                    verdict, found_on = "** ไม่พบในไฟล์ที่อ้าง **", None
            tally[verdict] += 1
            rows.append({"course_title": it["course_title"], "item_type": it["item_type"],
                         "seq": it["seq"], "file": fn,
                         "page_cited": [it["page_start"], it["page_end"]],
                         "reviewed_by": it["reviewed_by"], "verdict": verdict,
                         "found_on_pages": found_on,
                         "body_head": it["body"][:70]})

        print("\n=== สรุปผลตรวจที่มา ทั้ง 125 รายการ ===")
        for k, n in tally.most_common():
            print(f"  {k:42s} {n}")

        print("\n=== กลุ่มที่ 1: รายการที่อ้างหน้า 1 เท่านั้น ===")
        p1 = [r for r in rows if r["page_cited"] == [1, 1]]
        print(f"  มี {len(p1)} รายการ")
        for r in p1:
            extra = f" (พบที่หน้า {r['found_on_pages']})" if r["found_on_pages"] else ""
            print(f"  {r['file']:17s} {r['item_type']:10s} seq {r['seq']:2d}"
                  f"  {r['verdict']}{extra}")
            print(f"      {r['body_head']}")

        print("\n=== กลุ่มที่ 2: รายการที่ป้ายผู้ตรวจไม่เข้ารูปแบบที่รู้จัก ===")
        odd = [r for r in rows if not str(r["reviewed_by"]).startswith(("human:", "auto:"))]
        print(f"  มี {len(odd)} รายการ · ป้าย: {sorted({r['reviewed_by'] for r in odd})}")
        for r in odd:
            extra = f" (พบที่หน้า {r['found_on_pages']})" if r["found_on_pages"] else ""
            print(f"  {r['file']:17s} {r['item_type']:10s} seq {r['seq']:2d}"
                  f"  น.{r['page_cited']}  {r['verdict']}{extra}")
            print(f"      {r['body_head']}")

        print("\n=== รายการอื่นที่ยืนยันที่มาไม่ได้ (นอกสองกลุ่มข้างต้น) ===")
        bad = [r for r in rows if r["verdict"].startswith("**")
               and r["page_cited"] != [1, 1]
               and str(r["reviewed_by"]).startswith(("human:", "auto:"))]
        if not bad:
            print("  ไม่มี")
        for r in bad:
            extra = f" (พบที่หน้า {r['found_on_pages']})" if r["found_on_pages"] else ""
            print(f"  {r['file']:17s} {r['item_type']:10s} seq {r['seq']:2d}"
                  f"  น.{r['page_cited']}  {r['verdict']}{extra}")

        OUT.write_text(json.dumps({
            "note": "ตรวจที่มาของรายการที่เผยแพร่ โดยตัดอักขระว่างทุกชนิดก่อนเทียบ"
                    " · อ่านอย่างเดียว ไม่แก้สถานะเผยแพร่",
            "tally": dict(tally), "items": rows}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
