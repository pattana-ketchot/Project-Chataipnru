"""
ตรวจไฟล์ .xlsx ที่จะส่งให้อาจารย์ตรวจเฉลย — ไม่ต่อเน็ต ไม่เรียกโมเดล

    python -m eval.find_major_review_check

ทำไมต้องตรวจ
------------
ไฟล์สองไฟล์นี้ออกจากมือเราไปอยู่กับอาจารย์ แก้ทีหลังไม่ได้ และมีสองอย่างที่ถ้าพลาด
จะทำให้ผลตรวจใช้ไม่ได้ทั้งชุด

    1. **เฉลยร่างหรือผลของระบบหลุดไปในไฟล์** — ต่อให้หลุดแค่คอลัมน์เดียว ความเห็นของ
       อาจารย์ก็ถูกชี้นำไปแล้ว และเราจะไม่มีทางรู้ว่าท่านคิดเองหรือเห็นของเราก่อน
    2. **ข้อความไทยหาย/ถูกตัด หรือรหัสเคสไม่ตรงกับ JSON** — ทำให้รวมผลกลับไม่ได้

ชุดนี้จึงเทียบทุกเซลล์กับ find_major_cases.json ตรง ๆ และกวาดหาข้อความต้องห้าม
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).parent
ROOT = HERE.parent
BOOKS = sorted((ROOT / "docs/advisor-review-2569-11-07").glob("find_major_review_advisor*.xlsx"))

TRACK_TH = {"sci-math": "วิทย์-คณิต", "art-cal": "ศิลป์-คำนวณ", "art-lang": "ศิลป์-ภาษา",
            "voc": "ปวช-ปวส", "other": "อื่นๆ"}

FILL_COLUMNS = (9, 10, 11, 12, 13, 14, 15)   # I..O — ช่องที่อาจารย์กรอก ต้องว่างทุกเคส

fails: list[str] = []


def check(no: str, name: str, cond: bool, detail: object = "") -> None:
    if cond:
        print(f"  ผ่าน  {no} {name}")
    else:
        fails.append(f"{no} ({name}) — {detail}")
        print(f"  ไม่ผ่าน  {no} {name} — {detail}")


def all_text(wb) -> list[str]:
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    out.append(c.value)
    return out


def main(argv=None) -> int:
    doc = json.loads((HERE / "find_major_cases.json").read_text(encoding="utf-8"))
    mapping = json.loads((HERE / "find_major_review_map.json").read_text(encoding="utf-8"))
    by_case = {c["id"]: c for c in doc["cases"]}
    by_review = {m["review_id"]: by_case[m["case_id"]] for m in mapping["map"]}

    check("0", "มีไฟล์ของอาจารย์ครบสองไฟล์", len(BOOKS) == 2, [p.name for p in BOOKS])
    if len(BOOKS) != 2:
        return 1

    # ── 1. ตารางแปลงรหัสครบและไม่ซ้ำ ────────────────────────────────
    web = [c for c in doc["cases"] if c["set"] in ("tune", "holdout")]
    check("1", "ตารางแปลงรหัสครอบคลุมทุกโปรไฟล์ของหน้าเว็บ",
          {m["case_id"] for m in mapping["map"]} == {c["id"] for c in web},
          len(mapping["map"]))
    rid = [m["review_id"] for m in mapping["map"]]
    check("1", "รหัสกลางไม่ซ้ำ", len(rid) == len(set(rid)))
    check("1", "ไม่มีเคสชุด api ปนเข้ามา",
          all(m["set"] in ("tune", "holdout") for m in mapping["map"]))

    for path in BOOKS:
        print(f"\n— {path.name} —")
        wb = load_workbook(path)
        check("2", "เปิดไฟล์ได้และมีแผ่นครบ",
              {"คำชี้แจง", "แผ่นตรวจ", "รายการสาขา"} <= set(wb.sheetnames), wb.sheetnames)
        ws = wb["แผ่นตรวจ"]

        # ── 3. รหัสเคสและคำตอบต้องตรงกับ JSON ทุกตัวอักษร ───────────
        rows = [r for r in ws.iter_rows(min_row=3, values_only=True) if r[0]]
        check("3", "มีครบ 52 เคส", len(rows) == 52, len(rows))
        ids_in_sheet = [r[0] for r in rows]
        check("3", "รหัสเคสตรงกับตารางแปลงรหัส",
              set(ids_in_sheet) == set(by_review), len(ids_in_sheet))

        mismatch = []
        for r in rows:
            case = by_review.get(r[0])
            if case is None:
                mismatch.append(f"{r[0]} ไม่รู้จัก")
                continue
            a = case["answers"]
            want = [TRACK_TH[a["track"]], a["gender"], "\n".join(a["subjects"]),
                    "\n".join(a["interests"]), "\n".join(a["skills"]),
                    "\n".join(a["goals"]), a["environment"]]
            for col, (got, exp) in enumerate(zip(r[1:8], want), start=2):
                if (got or "") != exp:
                    mismatch.append(f"{r[0]} คอลัมน์ {col}: {got!r} != {exp!r}")
        check("3", "คำตอบทุกช่องตรงกับ JSON ทุกตัวอักษร (ภาษาไทยไม่ถูกตัด)",
              not mismatch, mismatch[:3])

        # ── 4. ช่องที่อาจารย์ต้องกรอก ต้องว่างทุกเคส ────────────────
        prefilled = [f"{r[0]}" for r in rows if any(r[c - 1] for c in FILL_COLUMNS)]
        check("4", "ช่องที่อาจารย์ต้องกรอกว่างทุกเคส (ไม่มีเฉลยร่างเติมไว้)",
              not prefilled, prefilled[:5])

        # ── 5. ไม่มีเฉลยร่าง ผลระบบ ชื่อเคส หรือป้ายชุดหลุดไปในไฟล์ ──
        text = all_text(wb)
        blob = "\n".join(text)

        leaked_names = [c["name"] for c in web if c["name"] in blob]
        check("5", "ไม่มีชื่อเคสที่บอกใบ้สาขาอยู่ในไฟล์", not leaked_names, leaked_names[:3])

        leaked_basis = [c["id"] for c in web if c["expect_basis"] in blob]
        check("5", "ไม่มีเหตุผลของเฉลยร่างอยู่ในไฟล์", not leaked_basis, leaked_basis[:3])

        leaked_ids = [c["id"] for c in web
                      if any(t.strip() == c["id"] for t in text)]
        check("5", "ไม่มีรหัสเคสจริง (A01/B01) อยู่ในไฟล์", not leaked_ids, leaked_ids[:5])

        for word in ("tune", "holdout", "ชุดปรับค่า", "ชุดวัดผล", "ควบคุม",
                     "acceptable", "required", "matchScore", "อันดับ 1 ที่ระบบ"):
            check("5", f"ไม่มีคำว่า {word!r} หลุดไปในไฟล์",
                  not any(word in t for t in text))

        # เฉลยร่างของเคสไหนก็ตาม ต้องไม่ถูกเติมไว้ในแถวของเคสนั้น
        # (ชื่อสาขาปรากฏได้ในรายการให้เลือกและในแผ่นคำชี้แจง ซึ่งเหมือนกันทุกเคส)
        bad = []
        for r in rows:
            case = by_review[r[0]]
            for p in case["acceptable_programmes"] + case["required_programmes"]:
                if any(p == (r[c - 1] or "") for c in FILL_COLUMNS):
                    bad.append(f'{r[0]} -> {p}')
        check("5", "ไม่มีเฉลยร่างของเคสใดถูกเติมไว้ในแถวของเคสนั้น", not bad, bad[:3])

        # ── 6. รายการให้เลือกครบ 12 สาขา ────────────────────────────
        ref = wb["รายการสาขา"]
        progs = [ref.cell(row=i, column=1).value for i in range(1, 13)]
        offered = json.loads(
            (HERE / "find_major_programmes.json").read_text(encoding="utf-8"))["programmes"]
        check("6", "รายการสาขาให้เลือกครบ 12 สาขา ตรงกับรายการที่เปิดรับสมัคร",
              progs == offered, progs)
        check("6", "แผ่นรายการสาขาซ่อนไว้ ไม่รบกวนการกรอก", ref.sheet_state == "hidden")

        # ── 7. แถวตัวอย่างต้องมี และต้องไม่ถูกนับเป็นเคส ────────────
        check("7", "มีแถวตัวอย่างแสดงรูปแบบการกรอก",
              ws.cell(row=2, column=1).value == "ตัวอย่าง", ws.cell(row=2, column=1).value)
        check("7", "แถวตัวอย่างไม่ใช่รหัสเคสจริง",
              ws.cell(row=2, column=1).value not in by_review)

    # ── 8. สองไฟล์ต้องมีเนื้อหาเหมือนกันทุกประการ ยกเว้นชื่อผู้ตรวจ ──
    a, b = (load_workbook(p)["แผ่นตรวจ"] for p in BOOKS)
    rows_a = [r for r in a.iter_rows(min_row=1, values_only=True)]
    rows_b = [r for r in b.iter_rows(min_row=1, values_only=True)]
    check("8", "แผ่นตรวจของสองไฟล์เหมือนกันทุกเซลล์ (ลำดับเคสเดียวกัน)", rows_a == rows_b)
    t1 = load_workbook(BOOKS[0])["คำชี้แจง"]["A1"].value
    t2 = load_workbook(BOOKS[1])["คำชี้แจง"]["A1"].value
    check("8", "หัวเรื่องระบุชื่อผู้ตรวจต่างกัน", t1 != t2, (t1, t2))

    if fails:
        print("\nไม่ผ่าน:")
        for f in fails:
            print("  -", f)
        return 1
    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
