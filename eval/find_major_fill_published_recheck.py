"""
ตรวจที่มาของหลักฐานในคำตอบที่บันทึกไว้แล้ว — **ไม่ยิง API ใหม่ ไม่เรียกโมเดลเพิ่ม**

    python -m eval.find_major_fill_published_recheck

ทำไมต้องมีไฟล์นี้
-----------------
ตัวตรวจในรอบยิง API จำกัดการค้นข้อความต้นทางไว้เฉพาะ `course_id` ที่การ์ดผูกไว้
แล้วรายงานว่าชิ้นหลักฐานจาก `cs61.pdf` "ไม่ใช่เอกสารของหลักสูตรนี้" ซึ่ง**ไม่ถูก** —
การ์ดวิทยาการคอมพิวเตอร์ผูกกับฉบับ 2566 แต่สูตรเลือกใช้ฉบับ 2561 เพราะคะแนนสูงกว่า
(`_collapse_editions` เก็บฉบับที่ได้คะแนนสูงกว่า) หลักฐานจึงมาจากเล่มของ**สาขาเดียวกัน
แต่คนละฉบับ** ซึ่งเป็นพฤติกรรมที่ออกแบบไว้ ไม่ใช่ข้อผิดพลาด

ไฟล์นี้จึงแยกสามอย่างให้ชัด
    ถูกต้อง        ชิ้นหลักฐานเป็นเอกสารของสาขานี้ ฉบับเดียวกับที่การ์ดผูกไว้
    ต่างฉบับ        เป็นเอกสารของสาขาเดียวกัน แต่คนละฉบับกับที่การ์ดผูกไว้ — รายงานไว้
                   เพราะผู้ใช้เห็นชื่อการ์ดฉบับหนึ่งแต่เห็นที่มาเป็นอีกฉบับ
    ข้ามสาขา        เป็นเอกสารของสาขาอื่น — ต้องไม่เกิดขึ้นเลย
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name

HERE = Path(__file__).parent
OUT = HERE / "fill_published_recheck.json"


def main() -> None:
    with SessionLocal() as db:
        # ไฟล์ -> (ชื่อแยกแยะของสาขา, course_id ของฉบับนั้น)
        doc_owner = {}
        for r in db.execute(text("""
                select d.original_filename, c.id::text as cid, c.title
                from course_documents d join courses c on c.id = d.course_id""")).all():
            doc_owner[r.original_filename] = (_distinctive_name(r.title), r.cid)
        # การ์ด -> (ชื่อแยกแยะ, course_id ที่ผูกไว้)
        card = {}
        for r in db.execute(text("""
                select s.id::text as sid, s.title as stitle, c.id::text as cid, c.title
                from web.site_courses s left join courses c on c.id = s.course_id
                where s.is_published""")).all():
            card[r.sid] = (_distinctive_name(r.stitle), r.cid,
                           _distinctive_name(r.title) if r.title else None)
        # ชื่อการ์ดกับชื่อเล่มไม่ตรงกันหนึ่งสาขา (เกษตร) — เทียบผ่าน course_id ที่ผูกไว้
        pub_files = {r[0] for r in db.execute(
            text("select distinct source_filename from exp.fill_published")).all()}

    report, tally = [], Counter()
    for arm in ("baseline", "fill_published"):
        path = HERE / f"fill_published_api_{arm}.json"
        if not path.exists():
            print(f"ข้าม {arm}: ไม่มีไฟล์ผล")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        per_case = defaultdict(Counter)
        for run in data["cases"]:
            for v in run["reason_checks"]:
                cid = str(v.get("course_id"))
                own_name, linked_course, linked_name = card.get(cid, (None, None, None))
                for src in (v.get("source_files") or []):
                    owner = doc_owner.get(src)
                    if src in pub_files and owner is None:
                        kind = "ชั้นข้อมูลที่ตรวจรับแล้ว"
                    elif owner is None:
                        kind = "** หาเจ้าของไฟล์ไม่ได้ **"
                    elif linked_course and owner[1] == linked_course:
                        kind = "ฉบับเดียวกับที่การ์ดผูกไว้"
                    elif linked_name and owner[0] == linked_name:
                        kind = "สาขาเดียวกัน คนละฉบับ"
                    elif linked_course is None and owner[0] == own_name:
                        # การ์ดใบนี้ไม่มี course_id ผูกไว้เลย (พบจริงกับการ์ด
                        # วิทยาการคอมพิวเตอร์) จึงเทียบได้แค่ชื่อ — ถ้าชื่อสาขาตรงกัน
                        # ก็เป็นเอกสารของสาขานี้ แต่บอกไม่ได้ว่าฉบับไหนถูกต้อง
                        kind = "สาขาเดียวกัน (การ์ดไม่มีความสัมพันธ์ผูกไว้)"
                    else:
                        kind = "** ข้ามสาขา **"
                    per_case[(run["id"], own_name)][kind] += 1
                    tally[(arm, kind)] += 1
        print(f"\n{'='*86}\nARM {arm}")
        for (case_id, prog), counts in sorted(per_case.items()):
            print(f"  {case_id:6s} {str(prog)[:40]:42s} "
                  + " · ".join(f"{k} {n}" for k, n in sorted(counts.items())))
        report.append({"arm": arm,
                       "by_case": {f"{k[0]}|{k[1]}": dict(v) for k, v in per_case.items()}})

    print(f"\n{'='*86}\nรวมทุกแขน")
    for (arm, kind), n in sorted(tally.items()):
        print(f"  {arm:16s} {kind:34s} {n}")
    cross = sum(n for (_, k), n in tally.items() if "ข้ามสาขา" in k)
    print(f"\nชิ้นหลักฐานข้ามสาขา: {cross} — {'ไม่มี ถูกต้อง' if cross == 0 else '** ต้องตรวจ **'}")

    OUT.write_text(json.dumps(
        {"note": "ตรวจที่มาของหลักฐานจากคำตอบที่บันทึกไว้ ไม่เรียก API หรือโมเดลใหม่",
         "tally": {f"{a}|{k}": n for (a, k), n in tally.items()},
         "detail": report}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
