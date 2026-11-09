"""
เคสในรูปกับ A14 เป็นคำตอบชุดเดียวกันหรือไม่ — ตรวจรายช่องและตรวจข้อความที่ใช้ทำเวกเตอร์

    python -m eval.find_major_image_vs_a14

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่ต้องใช้ฐานข้อมูล

ทำไมต้องตรวจ
-----------
รายงาน FINDMAJOR_EDITION_PROTOTYPE_2569-11-10 เขียนว่า "A14 คือคำตอบชุดเดียวกัน"
กับเคสในรูป แล้วรายงานอันดับของสองเคสนี้คนละแบบ ซึ่งขัดกันในตัวเอง
สคริปต์นี้ตัดสินด้วยหลักฐาน: เทียบ payload รายช่อง แล้วเทียบ **ข้อความที่
build_match_query() สร้างจริง** ซึ่งเป็นสิ่งเดียวที่กลายเป็นเวกเตอร์และมีผลต่ออันดับ
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.services.program_match import build_match_query, build_profile_text

from eval.find_major_gened_cut2 import IMAGE_CASE, answers_of

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"
OUT = HERE / "image_vs_a14.json"

# ช่องที่ build_match_query() นำไปทำเวกเตอร์ — ช่องอื่นถูกตัดออกโดยเจตนา
FIELDS_IN_QUERY = ("subjects", "interests", "skills", "goals")


def main() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    a14 = next(c for c in cases if c["id"] == "A14")
    pair = {"A14": a14["answers"], "image": IMAGE_CASE["answers"]}

    report = {}
    for name, raw in pair.items():
        answers = answers_of(raw)
        query = build_match_query(answers)
        report[name] = {
            "payload": raw,
            "answers_after_labels": answers,
            "query_text": query,
            "query_sha256": hashlib.sha256(query.encode("utf-8")).hexdigest(),
            "profile_text": build_profile_text(answers),
        }
        print(f"=== {name} ===")
        print(f"  ข้อความที่ใช้ทำเวกเตอร์: {query}")
        print(f"  sha256: {report[name]['query_sha256'][:16]}")

    differing = sorted(k for k in set(pair["A14"]) | set(pair["image"])
                       if pair["A14"].get(k) != pair["image"].get(k))
    in_query = [k for k in differing if k in FIELDS_IN_QUERY]
    dropped = [k for k in differing if k not in FIELDS_IN_QUERY]
    same_query = report["A14"]["query_text"] == report["image"]["query_text"]

    print()
    print(f"ช่องที่ต่างกันใน payload: {differing}")
    print(f"  ต่างแล้วมีผลต่ออันดับ (อยู่ในข้อความทำเวกเตอร์): {in_query}")
    print(f"  ต่างแต่ไม่มีผลต่ออันดับ (build_match_query ตัดออก): {dropped}")
    print(f"ข้อความที่ใช้ทำเวกเตอร์: {'เหมือนกัน' if same_query else '** ต่างกัน **'}")
    for name in pair:
        print(f"  {name}: ถนัด = {pair[name].get('skills')}")

    verdict = ("สองเคสนี้เป็นคำตอบคนละชุด และความต่างอยู่ในช่องที่มีผลต่ออันดับจริง"
               if not same_query else
               "สองเคสนี้ให้ข้อความทำเวกเตอร์เหมือนกัน ความต่างของอันดับต้องมาจากสาเหตุอื่น")
    print(f"\nข้อสรุป: {verdict}")

    OUT.write_text(json.dumps({
        "note": "เทียบเคสในรูปกับ A14 — ตรวจรายช่องและตรวจข้อความที่ใช้ทำเวกเตอร์",
        "differing_payload_fields": differing,
        "differing_fields_that_affect_ranking": in_query,
        "differing_fields_dropped_by_build_match_query": dropped,
        "query_text_identical": same_query,
        "verdict": verdict,
        "cases": report,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
