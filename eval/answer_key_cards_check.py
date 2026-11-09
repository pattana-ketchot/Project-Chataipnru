"""
ตรวจตัววัด — การจับคู่เฉลยกับรหัสการ์ด และการนับคะแนน

    python -m eval.answer_key_cards_check

ไม่เรียกโมเดล · ไม่ต่อฐานข้อมูล · ไม่ยิง API · ใช้ข้อมูลสมมติเป็นหลัก

ทำไมต้องมีชุดตรวจนี้
--------------------
ตัววัดเดิมเทียบ "ชื่อการ์ด" กับ "ชื่อในเฉลย" แบบตรงตัว แล้วนับสาขาเดียวกันว่าผิด
เมื่อสองฝั่งเขียนชื่อไม่เหมือนกัน (เช่น "สาขาวิชาสาธารณสุขศาสตร์" กับ
"สาธารณสุขศาสตร์") ความผิดชนิดนี้ไม่มีอาการ — ทุกเคสยังตอบ 200 ตัวเลขยังออก
และยังดูสมเหตุสมผล จึงต้องมีข้อตรวจที่ล็อกพฤติกรรมการนับไว้โดยตรง

ห้าข้อที่ชุดนี้ล็อกไว้
    1. ชื่อแสดงผลต่างกันแต่เป็นการ์ดใบเดียวกัน ต้องนับว่าตรงเฉลย
    2. ชื่อคล้ายกันแต่คนละรหัสหรือคนละระดับปริญญา ต้องไม่ถูกรวมเป็นใบเดียวกัน
    3. รายการซ้ำต้องไม่เพิ่มคะแนน
    4. เคสที่เส้นทางตอบไม่สำเร็จ ต้องยังอยู่ในตัวหาร
    5. จับคู่เฉลยไม่ครบหรือกำกวม ต้องเป็นข้อผิดพลาด ไม่ใช่ผลผ่านเงียบ ๆ
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from eval.answer_key_cards import (
    AnswerKeyMatchError,
    ProgrammeCard,
    answer_key_index,
    card_id_by_title,
    cards_from_registry,
    displayed_card_ids,
    match_answer_key_names,
    score_case,
)
from eval.find_major_recount import counted, recount_arm

HERE = Path(__file__).parent
REPO = HERE.parent
REGISTRY_PATH = REPO / "backend" / "app" / "data" / "program_editions.json"
CASES_PATH = HERE / "find_major_cases.json"
SNAPSHOT_PATH = HERE / "site_cards_snapshot.json"
UNDERGRAD_CARD_LEVEL = "ปริญญาตรี"

PUBLIC_HEALTH = "11111111-1111-1111-1111-111111111111"
PUBLIC_HEALTH_COMMUNITY = "22222222-2222-2222-2222-222222222222"
FOOD_TECH = "33333333-3333-3333-3333-333333333333"
AGRI = "44444444-4444-4444-4444-444444444444"
AGRI_MASTER = "55555555-5555-5555-5555-555555555555"

# ไฟล์รายการฉบับสมมติ — สะท้อนสามสภาพที่ของจริงมี คือชื่อการ์ดเท่าชื่อเล่ม
# ชื่อการ์ดเติมคำนำหน้า และชื่อการ์ดต่างจากชื่อเล่มคนละคำ
FAKE_REGISTRY = {
    "schema_version": 1,
    "entries": [
        {"programme": "สาธารณสุขศาสตร์", "degree_level": "bachelor",
         "card_id": PUBLIC_HEALTH, "card_title": "สาขาวิชาสาธารณสุขศาสตร์"},
        {"programme": "สาธารณสุขศาสตร์ชุมชน", "degree_level": "bachelor",
         "card_id": PUBLIC_HEALTH_COMMUNITY, "card_title": "สาธารณสุขศาสตร์ชุมชน"},
        {"programme": "เทคโนโลยีอาหาร", "degree_level": "bachelor",
         "card_id": FOOD_TECH, "card_title": "สาขาวิชาเทคโนโลยีอาหาร"},
        {"programme": "การจัดการเทคโนโลยีการเกษตรสมัยใหม่", "degree_level": "bachelor",
         "card_id": AGRI, "card_title": "เทคโนโลยีการเกษตรสมัยใหม่"},
        {"programme": "การจัดการเทคโนโลยีการเกษตรสมัยใหม่", "degree_level": "master",
         "card_id": AGRI_MASTER, "card_title": "(ปริญญาโท) เทคโนโลยีการเกษตรสมัยใหม่"},
    ],
}

fails: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    mark = "ผ่าน" if condition else "ไม่ผ่าน"
    print(f"  [{mark}] {label}" + (f" · {detail}" if detail else ""))
    if not condition:
        fails.append(label)


def raises(label: str, call, expected: type[Exception] = AnswerKeyMatchError) -> None:
    """เรียกแล้วต้องยกข้อผิดพลาด — เก็บข้อความไว้แสดง เพื่อให้เห็นว่าแจ้งเหตุผลอะไร"""
    try:
        call()
    except expected as exc:
        check(label, True, str(exc)[:110])
        return
    check(label, False, "ไม่ยกข้อผิดพลาด")


def name_equality_hit(shown_titles: list[str], answer_key: list[str]) -> bool:
    """วิธีนับแบบเดิม — เทียบชื่อตรงตัว · เก็บไว้เพื่อแสดงว่าของเดิมให้ผลต่างกันจริง"""
    return any(title in answer_key for title in shown_titles)


def group_1_display_name_differs(cards: list[ProgrammeCard]) -> None:
    print("\n1. ชื่อแสดงผลต่างกันแต่เป็นการ์ดใบเดียวกัน")
    matched = match_answer_key_names(["สาธารณสุขศาสตร์", "เทคโนโลยีอาหาร"], cards)
    check("เฉลย 'สาธารณสุขศาสตร์' ชี้ไปที่การ์ด 'สาขาวิชาสาธารณสุขศาสตร์'",
          matched["สาธารณสุขศาสตร์"].card_id == PUBLIC_HEALTH,
          matched["สาธารณสุขศาสตร์"].card_title)

    index = card_id_by_title(cards)
    shown_titles = ["สาขาวิชาสาธารณสุขศาสตร์", "สาขาวิชาเทคโนโลยีอาหาร",
                    "สาธารณสุขศาสตร์ชุมชน"]
    shown_ids = displayed_card_ids(shown_titles, index)
    score = score_case(shown_ids, [matched["สาธารณสุขศาสตร์"].card_id], [])
    check("นับด้วยรหัสการ์ด → อันดับ 1 ตรงเฉลย", score.top1_acceptable is True)
    check("นับด้วยชื่อตรงตัว → ไม่ตรงเฉลย (คือข้อผิดพลาดที่รอบนี้แก้)",
          not name_equality_hit(shown_titles, ["สาธารณสุขศาสตร์"]))


def group_2_similar_names_not_merged(cards: list[ProgrammeCard]) -> None:
    print("\n2. ชื่อคล้ายกันแต่คนละรหัสหรือคนละระดับ")
    matched = match_answer_key_names(
        ["สาธารณสุขศาสตร์", "สาธารณสุขศาสตร์ชุมชน"], cards)
    check("สองชื่อที่ซ้อนกันได้รหัสคนละใบ",
          matched["สาธารณสุขศาสตร์"].card_id != matched["สาธารณสุขศาสตร์ชุมชน"].card_id)

    index = card_id_by_title(cards)
    shown_ids = displayed_card_ids(["สาธารณสุขศาสตร์ชุมชน"], index)
    score = score_case(shown_ids, [matched["สาธารณสุขศาสตร์"].card_id], [])
    check("แสดงการ์ดชื่อคล้ายกัน → ไม่นับว่าตรงเฉลย", score.hit_at_3 is False)

    check("ตารางการ์ดระดับปริญญาตรีไม่มีการ์ดปริญญาโท",
          AGRI_MASTER not in {card.card_id for card in cards},
          f"การ์ดปริญญาตรี {len(cards)} ใบ")
    agri = match_answer_key_names(["การจัดการเทคโนโลยีการเกษตรสมัยใหม่"], cards)
    check("ชื่อสาขาที่มีทั้งสองระดับ ชี้ไปที่การ์ดปริญญาตรีเท่านั้น",
          agri["การจัดการเทคโนโลยีการเกษตรสมัยใหม่"].card_id == AGRI)
    raises("ชื่อการ์ดปริญญาโทไม่อยู่ในตารางกู้รหัส จึงถือเป็นข้อผิดพลาด",
           lambda: displayed_card_ids(["(ปริญญาโท) เทคโนโลยีการเกษตรสมัยใหม่"], index))

    master_cards = cards_from_registry(FAKE_REGISTRY, "master")
    check("อ่านระดับปริญญาโทได้แยกกัน ไม่ปนกับปริญญาตรี",
          [card.card_id for card in master_cards] == [AGRI_MASTER])


def group_3_duplicates_do_not_score(cards: list[ProgrammeCard]) -> None:
    print("\n3. รายการซ้ำไม่เพิ่มคะแนน")
    matched = match_answer_key_names(
        ["สาธารณสุขศาสตร์", "เทคโนโลยีอาหาร", "สาธารณสุขศาสตร์ชุมชน"], cards)
    health = matched["สาธารณสุขศาสตร์"].card_id
    food = matched["เทคโนโลยีอาหาร"].card_id
    community = matched["สาธารณสุขศาสตร์ชุมชน"].card_id

    once = score_case([health, food, community], [health], [health, food])
    twice = score_case([health, food, community], [health, health],
                       [health, food, health, food])
    check("เฉลยที่เขียนชื่อซ้ำให้คะแนนเท่ากับเขียนครั้งเดียว",
          (once.top1_acceptable, once.hit_at_3, once.required_all_in_top3)
          == (twice.top1_acceptable, twice.hit_at_3, twice.required_all_in_top3))

    duplicated_display = score_case([health, health, health], [health],
                                    [health, food])
    check("การ์ดเดียวกันซ้ำสามใบ ไม่ทำให้ required ที่ต้องมีสองสาขาผ่าน",
          duplicated_display.required_all_in_top3 is False)
    check("การ์ดเดียวกันซ้ำสามใบ ยังนับ hit@3 ได้ครั้งเดียว",
          duplicated_display.hit_at_3 is True)

    four_cards = score_case([community, community, community, health], [health], [])
    check("นับเฉพาะสามใบที่ผู้ใช้เห็น ใบที่สี่ไม่ถูกนับ",
          four_cards.hit_at_3 is False)


def group_4_failed_case_stays_in_divisor(cards: list[ProgrammeCard]) -> None:
    print("\n4. เคสที่เส้นทางตอบไม่สำเร็จยังอยู่ในตัวหาร")
    matched = match_answer_key_names(["สาธารณสุขศาสตร์"], cards)
    index = card_id_by_title(cards)
    keys = {
        "F01": {"id": "F01", "acceptable_programmes": ["สาธารณสุขศาสตร์"],
                "required_programmes": ["สาธารณสุขศาสตร์"]},
        "F02": {"id": "F02", "acceptable_programmes": ["สาธารณสุขศาสตร์"],
                "required_programmes": []},
    }
    arm_raw = {
        "unmatched_cards": [],
        "cases": [
            {"id": "F01", "status": 500, "shown": [], "top1_acceptable": False,
             "hit@3": False, "required_all_in_top3": False},
            {"id": "F02", "status": 200, "shown": ["สาขาวิชาสาธารณสุขศาสตร์"],
             "top1_acceptable": False, "hit@3": False,
             "required_all_in_top3": None},
        ],
    }
    recounted = recount_arm(arm_raw, keys, matched, index)
    for metric in ("top1_acceptable", "hit@3"):
        divisor, hits = counted(recounted, metric, "new")
        check(f"{metric}: ตัวหารนับเคสที่ตอบไม่สำเร็จด้วย", divisor == 2,
              f"ตัวหาร {divisor} · ผ่าน {hits}")
    divisor, hits = counted(recounted, "required_all_in_top3", "new")
    check("required: ตัวหารนับเฉพาะเคสที่เฉลยกำหนด required ไว้", divisor == 1,
          f"ตัวหาร {divisor} · ผ่าน {hits}")
    check("เคสที่ตอบไม่สำเร็จไม่ถูกนับว่าผ่าน",
          recounted["F01"]["new"] == {"top1_acceptable": False, "hit@3": False,
                                      "required_all_in_top3": False})


def group_5_incomplete_mapping_is_an_error(cards: list[ProgrammeCard]) -> None:
    print("\n5. จับคู่เฉลยไม่ครบหรือกำกวม ต้องเป็นข้อผิดพลาด")
    raises("ชื่อในเฉลยที่ไม่มีการ์ด → ยกข้อผิดพลาด พร้อมบอกชื่อที่ขาด",
           lambda: match_answer_key_names(["สาธารณสุขศาสตร์", "ดาราศาสตร์"], cards))

    ambiguous = {"schema_version": 1, "entries": [
        {"programme": "ก", "degree_level": "bachelor",
         "card_id": PUBLIC_HEALTH, "card_title": "เทคโนโลยีอาหาร"},
        {"programme": "เทคโนโลยีอาหาร", "degree_level": "bachelor",
         "card_id": FOOD_TECH, "card_title": "สาขาวิชาเทคโนโลยีอาหาร"},
    ]}
    raises("ชื่อเดียวชี้ได้สองการ์ด (ชื่อเล่มใบหนึ่ง ชื่อการ์ดอีกใบ) → ยกข้อผิดพลาด",
           lambda: match_answer_key_names(
               ["เทคโนโลยีอาหาร"], cards_from_registry(ambiguous)))

    no_card = {"schema_version": 1, "entries": [
        {"programme": "สาธารณสุขศาสตร์", "degree_level": "bachelor",
         "card_id": "", "card_title": ""},
    ]}
    raises("รายการฉบับที่ยังไม่มีรหัสการ์ด → ยกข้อผิดพลาด ไม่ข้ามเงียบ ๆ",
           lambda: cards_from_registry(no_card))

    duplicate_titles = [
        ProgrammeCard(card_id=PUBLIC_HEALTH, card_title="ชื่อซ้ำ",
                      programme="ก", degree_level="bachelor"),
        ProgrammeCard(card_id=FOOD_TECH, card_title="ชื่อซ้ำ",
                      programme="ข", degree_level="bachelor"),
    ]
    raises("ชื่อการ์ดซ้ำกัน → กู้รหัสจากชื่อไม่ได้ ต้องยกข้อผิดพลาด",
           lambda: card_id_by_title(duplicate_titles))


def group_6_real_files_still_map(registry: dict) -> None:
    """ของจริงต้องยังจับคู่ครบ — ถ้าแก้ไฟล์รายการฉบับแล้วหลุด ข้อนี้จะดังทันที"""
    print("\n6. ไฟล์จริงของโครงการยังจับคู่ครบ")
    cards = cards_from_registry(registry)
    cases = [case for case in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if case["set"] == "tune" and case["kind"] == "scored"]
    names = {name for case in cases
             for name in case["acceptable_programmes"]
             + (case.get("required_programmes") or [])}
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    undergrad = {row["card_id"] for row in snapshot["cards"]
                 if row["card_level"] == UNDERGRAD_CARD_LEVEL}
    matched = answer_key_index(cases, registry, undergrad)
    check("การ์ดปริญญาตรีที่เผยแพร่อยู่เป็นชุดเดียวกับการ์ดในไฟล์รายการฉบับ",
          len(undergrad) == len(cards), f"เว็บ {len(undergrad)} ใบ · รายการ {len(cards)} ใบ")
    raises("การ์ดสองชุดไม่ตรงกัน → ยกข้อผิดพลาด ไม่คิดสรุปต่อ",
           lambda: answer_key_index(cases, registry, undergrad - {min(undergrad)}))
    check("ชื่อสาขาในเฉลยชุดปรับค่าจับคู่รหัสการ์ดได้ครบ",
          len(matched) == len(names), f"{len(matched)}/{len(names)} ชื่อ")
    differing = sorted(name for name, hit in matched.items() if hit.card_title != name)
    check("มีชื่อที่ต่างจากชื่อการ์ดจริง จึงต้องเทียบด้วยรหัส", bool(differing),
          f"{len(differing)} ชื่อ: {differing}")
    check("ทุกชื่อชี้ไปที่การ์ดไม่ซ้ำกัน",
          len({hit.card_id for hit in matched.values()}) == len(matched))


def main() -> int:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    cards = cards_from_registry(FAKE_REGISTRY)
    print(f"การ์ดสมมติระดับปริญญาตรี {len(cards)} ใบ")

    group_1_display_name_differs(cards)
    group_2_similar_names_not_merged(cards)
    group_3_duplicates_do_not_score(cards)
    group_4_failed_case_stays_in_divisor(cards)
    group_5_incomplete_mapping_is_an_error(cards)
    group_6_real_files_still_map(registry)

    if fails:
        print(f"\nไม่ผ่าน {len(fails)} ข้อ:")
        for item in fails:
            print("  -", item)
        return 1
    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
