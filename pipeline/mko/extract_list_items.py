"""
สกัดรายการแบบมีเลขข้อใต้หัวข้อหนึ่ง (อาชีพ / วัตถุประสงค์ / คุณสมบัติผู้เข้าศึกษา)

    python pipeline/mko/extract_list_items.py --pdf samples/ma64.pdf --page 7 \
        --item-type career --number 8 \
        --course-title "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)" \
        --out pipeline/mko/out/ma64_careers.json

ใช้เมื่อหลักสูตรใดยังไม่มีรายการนั้นในฐาน แต่เอกสารต้นฉบับมีหลักฐานอยู่ — เช่น
คณิตศาสตร์ไม่มีแถว career เลยใน mko.v_live_list_items ทั้งที่ ma64.pdf หน้า 7
มีหัวข้อ "8. อาชีพที่สามารถประกอบได้หลังสำเร็จการศึกษา" ครบ 5 ข้อ
(พบจากการตรวจทางตอบเร็ว 14 ต.ค. 2569)

ไม่เรียกโมเดลและไม่เรียบเรียงใหม่ — ตัดมาจากหน้าเอกสารตรง ๆ พร้อมเลขหน้าและข้อความ
หลักฐาน เพื่อให้ขั้นตรวจรับเทียบกับเล่มได้
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pymupdf

# สระบนล่าง/วรรณยุกต์ รวมย่าน Private Use — ฟอนต์ไทยในเล่มเก่าใส่วรรณยุกต์ไว้ที่นั่น
# และ ma64.pdf ยังแกะได้ "อำชีพ" แทน "อาชีพ" ด้วย จึงต้องเทียบหัวข้อแบบตัดเครื่องหมาย
_MARKS = re.compile(r"[ัิ-ฺ็-๎-]")


def bare(s: str) -> str:
    return _MARKS.sub("", s)


def clean(s: str) -> str:
    """
    ซ่อมช่องว่างที่ตัวแกะข้อความแทรกไว้ "กลางคำ" แล้วยุบช่องว่างซ้ำ

    ซ่อมเฉพาะช่องว่างที่อยู่หน้า **สระบน/ล่างและวรรณยุกต์** (เช่น ma64.pdf แกะได้
    "ส ำเร็จ" ซึ่งต้องเป็น "สำเร็จ") · ห้ามรวมสระหน้าอย่าง เ แ โ ใ ไ เข้ามาด้วย
    เพราะคำถัดไปขึ้นต้นด้วยสระหน้าได้จริง — รอบแรกเขียนรวมไว้ ทำให้
    "ควบคุมคุณภาพ และนักสถิติ" กลายเป็น "ควบคุมคุณภาพและนักสถิติ"
    ซึ่งเป็นการแก้ข้อความต้นฉบับ ไม่ใช่การซ่อมการแกะข้อความ
    """
    s = re.sub(r"(?<=[ก-ฮ])\s+(?=[ัิ-ฺ็-๎])", "", s)
    return re.sub(r"\s{2,}", " ", s.replace("\n", " ")).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True, help="หน้าใน PDF (เริ่มที่ 1)")
    ap.add_argument("--number", required=True, help="เลขหัวข้อ เช่น 8 -> จับ 8.1 8.2 ...")
    ap.add_argument("--item-type", required=True,
                    choices=["career", "objective", "admission", "philosophy"])
    ap.add_argument("--course-title", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    path = Path(args.pdf)
    doc = pymupdf.open(path)
    raw = doc[args.page - 1].get_text()
    doc.close()

    n = re.escape(args.number)
    # ข้อความต่อเนื่องของหนึ่งข้อ จบเมื่อขึ้นข้อถัดไปหรือหัวข้อใหม่
    pattern = re.compile(rf"^{n}\.(\d+)\s*(.*?)(?=^{n}\.\d+|\Z|^\d+\.\s)",
                         re.S | re.M)
    items = []
    for m in pattern.finditer(raw):
        text = clean(m.group(2))
        if not text:
            continue
        items.append({
            "seq": int(m.group(1)),
            "item_type": args.item_type,
            "text": text,
            "status": "candidate",
            "evidence": {
                "file": path.name,
                "pdf_page": args.page,
                "quote": clean(m.group(0))[:400],
            },
        })

    heading = next((clean(ln) for ln in raw.split("\n")
                    if bare(ln).strip().startswith(args.number + ".")
                    or (args.item_type == "career" and "อาชพ" in bare(ln))), None)

    payload = {
        "_อ่านก่อนใช้": {
            "ที่มา": path.name,
            "หน้า": args.page,
            "หัวข้อที่พบในหน้า": heading,
            "หลักสูตร": args.course_title,
            "ชนิดรายการ": args.item_type,
            "กติกา": "ตัดข้อความจากหน้าเอกสารตรง ๆ ไม่เรียบเรียงใหม่ ไม่เรียกโมเดล "
                     "· ทุกข้อมีไฟล์ หน้า และข้อความหลักฐาน",
        },
        "items": sorted(items, key=lambda r: r["seq"]),
        "_สรุป": {"จำนวนข้อ": len(items),
                   "ลำดับที่พบ": [r["seq"] for r in sorted(items, key=lambda x: x["seq"])]},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"พบ {len(items)} ข้อ จาก {path.name} หน้า {args.page}")
    print(f"หัวข้อในหน้า: {heading}")
    for r in payload["items"]:
        print(f"  {args.number}.{r['seq']} {r['text'][:96]}")
    print(f"บันทึกไว้ที่ {out}")
    return 0 if items else 1


if __name__ == "__main__":
    raise SystemExit(main())
