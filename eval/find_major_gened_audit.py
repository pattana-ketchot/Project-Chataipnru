"""
ตรวจชิ้นที่ถูกติดป้าย "หมวดวิชาศึกษาทั่วไป" ว่ามีรายวิชาหลักของสาขาปนอยู่หรือไม่

    python -m eval.find_major_gened_audit

**ไม่ถือว่าป้ายเดิมถูกทั้งหมด** — ป้ายมาจากกฎรหัสวิชาและกฎช่วงหน้า ซึ่งอาจกินหน้า
ที่มีรายวิชาของสาขาติดไปด้วย ไฟล์นี้ตรวจย้อนด้วยสัญญาณที่เป็นอิสระจากกฎนั้น

สัญญาณที่ใช้ตรวจย้อน
    รหัสวิชาของคณะ   เจ็ดหลักขึ้นต้นด้วยเลขที่ไม่ใช่ 0 (เช่น 4141301 การวาดภาพ)
                     ถ้าชิ้นที่ถูกตัดมีรหัสแบบนี้ **มากกว่า** รหัสศึกษาทั่วไป แปลว่าน่าจะตัดผิด
    คำของสาขาเป้าหมาย  ศิลปะ / ออกแบบ / คณิตศาสตร์ ตามที่สั่งให้เน้น

อ่านอย่างเดียว ไม่เรียกโมเดล ไม่แก้ป้าย ไม่เขียนอะไรลงฐาน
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
OUT = HERE / "gened_audit.json"

_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")
_YEAR = re.compile(r"25\d{2}")
# คำของสาขาที่สั่งให้เน้น — ใช้คัดชิ้นมาอ่านด้วยตา ไม่ใช่เกณฑ์ตัดสินอัตโนมัติ
FOCUS = {"ศิลปะ": ["ศิลปะ", "วาดภาพ", "ทัศนศิลป์", "ศิลปกรรม"],
         "ออกแบบ": ["ออกแบบ", "สร้างสรรค์", "แอนิเมชัน", "มัลติมีเดีย"],
         "คณิตศาสตร์": ["คณิตศาสตร์", "แคลคูลัส", "พีชคณิต", "สถิติ"]}


def main() -> None:
    with SessionLocal() as db:
        rows = db.execute(text("""
            select k.chunk_id::text as cid, c.title as course_title, k.filename,
                   k.page_number as pg, k.label_run, k.rule_run, ch.content
            from exp.chunk_class_exp k
            join courses c on c.id = k.course_id
            join course_chunks ch on ch.id = k.chunk_id
            where k.label_run like 'gened%'
            order by k.filename, k.page_number
        """)).mappings().all()
        print(f"ชิ้นที่ถูกติดป้ายหมวดศึกษาทั่วไป {len(rows)} ชิ้น")

        audit, tally, suspect = [], Counter(), []
        for r in rows:
            body = r["content"] or ""
            n_ge, n_major = len(_GE_CODE.findall(body)), len(_MAJOR_CODE.findall(body))
            ym = _YEAR.search(r["course_title"] or "")
            hits = {k: [w for w in ws if w in body] for k, ws in FOCUS.items()}
            hits = {k: v for k, v in hits.items() if v}
            # เกณฑ์ "น่าสงสัยว่าตัดผิด": มีรหัสวิชาของคณะมากกว่ารหัสศึกษาทั่วไป
            bad = n_major > n_ge and n_major >= 1
            tally["น่าสงสัยว่าตัดผิด" if bad else "สอดคล้องกับป้าย"] += 1
            item = {"chunk_id": r["cid"], "file": r["filename"],
                    "edition": ym.group(0) if ym else "ไม่ระบุปี", "page": r["pg"],
                    "label": r["label_run"], "rule": r["rule_run"],
                    "ge_codes": n_ge, "major_codes": n_major,
                    "focus_words": hits,
                    "text": re.sub(r"\s+", " ", body)[:240]}
            audit.append(item)
            if bad:
                suspect.append(item)

        print("\n=== ผลตรวจย้อนด้วยรหัสวิชา ===")
        for k, n in tally.most_common():
            print(f"  {k:24s} {n}")

        print(f"\n=== ชิ้นที่น่าสงสัยว่าตัดผิด ({len(suspect)} ชิ้น) ===")
        by_file = Counter(x["file"] for x in suspect)
        for f, n in by_file.most_common():
            print(f"  {f:18s} {n} ชิ้น")
        for x in suspect[:14]:
            print(f"\n  {x['file']} ฉบับ {x['edition']} น.{x['page']} [{x['label']}]")
            print(f"    รหัสคณะ {x['major_codes']} · รหัสศึกษาทั่วไป {x['ge_codes']}"
                  f" · เหตุผลที่ตัด: {x['rule'][:70]}")
            print(f"    {x['text'][:200]}")
        if len(suspect) > 14:
            print(f"\n  … อีก {len(suspect) - 14} ชิ้น (ดูทั้งหมดใน {OUT.name})")

        print("\n=== ชิ้นที่ถูกตัดและมีคำของสาขาเป้าหมาย (ศิลปะ / ออกแบบ / คณิตศาสตร์) ===")
        for topic in FOCUS:
            got = [x for x in audit if topic in x["focus_words"]]
            risky = [x for x in got if x["major_codes"] > x["ge_codes"]]
            print(f"  {topic:12s} ถูกตัด {len(got):4d} ชิ้น · ในนั้นน่าสงสัยว่าตัดผิด {len(risky)}")
            for x in risky[:3]:
                print(f"      {x['file']} น.{x['page']} — {x['text'][:110]}")

        OUT.write_text(json.dumps(
            {"note": "ตรวจย้อนป้ายหมวดศึกษาทั่วไปด้วยรหัสวิชา ไม่เชื่อป้ายเดิมโดยอัตโนมัติ",
             "tally": dict(tally), "suspect_count": len(suspect), "items": audit},
            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
