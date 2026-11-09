"""
นับผล tune ใหม่ด้วย **รหัสการ์ด** แทนการเทียบชื่อแบบตรงตัว

    python -m eval.find_major_recount

คิดจากผลดิบที่บันทึกไว้แล้วทั้งหมด (eval/web_measure.json)
**ไม่ยิง API · ไม่เรียกโมเดล · ไม่สร้าง embedding ใหม่ · ไม่ต่อฐานข้อมูล**

ทำไมต้องนับใหม่
--------------
ผลดิบบันทึก "ชื่อการ์ดสามใบที่ผู้ใช้เห็น" ส่วนเฉลยบันทึก "ชื่อสาขา" และสองฝั่งเขียน
ชื่อไม่เหมือนกันในบางสาขา (เช่น "สาธารณสุขศาสตร์" กับ "สาขาวิชาสาธารณสุขศาสตร์")
ตัววัดเดิมเทียบตรงตัว สาขาเดียวกันจึงถูกนับว่าไม่ตรงเฉลย

กู้รหัสการ์ดจากผลดิบได้ไหม
------------------------
ได้ และไม่กำกวม — ผลดิบเก็บชื่อการ์ด และชื่อการ์ดที่เผยแพร่ทั้ง 14 ใบไม่ซ้ำกัน
(หลักฐานใน eval/site_cards_snapshot.json ซึ่งอ่านจาก web.site_courses โดยตรง)
สคริปต์นี้ตรวจความไม่ซ้ำนั้นทุกครั้งก่อนกู้ ถ้าซ้ำจะหยุด ไม่ใช่เดารหัสแทน
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from eval.answer_key_cards import (
    DISPLAY_SLOTS,
    AnswerKeyMatchError,
    ProgrammeCard,
    answer_key_index,
    card_id_by_title,
    cards_from_registry,
    displayed_card_ids,
    score_case,
)

HERE = Path(__file__).parent
REPO = HERE.parent
RAW_PATH = HERE / "web_measure.json"
CASES_PATH = HERE / "find_major_cases.json"
SNAPSHOT_PATH = HERE / "site_cards_snapshot.json"
REGISTRY_PATH = REPO / "backend" / "app" / "data" / "program_editions.json"
OUT = HERE / "web_measure_recount.json"

UNDERGRAD_CARD_LEVEL = "ปริญญาตรี"
METRICS = ("top1_acceptable", "hit@3", "required_all_in_top3")
# ชื่อตัวชี้วัดในผลดิบ → ชื่อช่องใน CaseScore
SCORE_FIELD = {"top1_acceptable": "top1_acceptable", "hit@3": "hit_at_3",
               "required_all_in_top3": "required_all_in_top3"}

REASON_COUNTED = "นับตรงอยู่แล้ว (ชื่อเหมือนกันทั้งสองฝั่ง)"
REASON_NAME_DIFFERS = "ชื่อไม่ตรงแต่เป็นสาขาเดียวกัน — ตัววัดเดิมนับว่าผิด"
REASON_CARD_UNMATCHED = "การ์ดจับคู่เอกสารไม่ได้ จึงไม่มีโอกาสขึ้นแสดง"
REASON_NOT_RANKED = "จับคู่ได้และแสดงได้ แต่อันดับไม่ถึงสามใบ — จัดอันดับไม่ตรงเฉลยจริง"


def check_card_titles_match_site(cards: list[ProgrammeCard], snapshot: dict) -> None:
    """
    ชื่อการ์ดในไฟล์รายการฉบับต้องตรงกับชื่อที่เผยแพร่อยู่บนเว็บ

    ผลดิบเก็บผลไว้เป็น "ชื่อการ์ด" การกู้รหัสกลับจึงพึ่งชื่อ ถ้าชื่อสองฝั่งไม่ตรงกัน
    การกู้จะได้รหัสผิดใบหรือกู้ไม่ได้ ซึ่งต้องหยุด ไม่ใช่เดาต่อ
    """
    live = {row["card_id"]: row["card_title"] for row in snapshot["cards"]}
    renamed = [f"{card.card_id[:8]} · รายการ {card.card_title!r}"
               f" · เว็บ {live[card.card_id]!r}"
               for card in cards
               if card.card_id in live and live[card.card_id] != card.card_title]
    if renamed:
        raise AnswerKeyMatchError(
            f"ชื่อการ์ดในไฟล์รายการฉบับไม่ตรงกับชื่อบนเว็บ: {renamed}")


def audit_names(case: dict | None, shown_ids: list[str], matched: dict,
                unmatched_titles: set[str]) -> list[dict]:
    """
    แยกสาเหตุรายชื่อสาขาในเฉลย — ชื่อไม่ตรง / จับคู่ไม่ได้ / อันดับไม่ถึง

    สามสาเหตุนี้แก้ด้วยวิธีคนละอย่าง จึงต้องแยกให้เห็นก่อนใช้ตัวเลขตัดสินงาน
    """
    if case is None:
        return []
    rows: list[dict] = []
    on_screen = shown_ids[:DISPLAY_SLOTS]
    for role, names in (("acceptable", case["acceptable_programmes"]),
                        ("required", case.get("required_programmes") or [])):
        for name in names:
            hit = matched[name]
            displayed = hit.card_id in on_screen
            if displayed:
                reason = (REASON_COUNTED if hit.card_title == name
                          else REASON_NAME_DIFFERS)
            elif hit.card_title in unmatched_titles:
                reason = REASON_CARD_UNMATCHED
            else:
                reason = REASON_NOT_RANKED
            rows.append({"role": role, "answer_key_name": name,
                         "card_title": hit.card_title, "card_id": hit.card_id,
                         "matched_field": hit.matched_field,
                         "displayed": displayed, "reason": reason})
    return rows


def recount_arm(arm_raw: dict, keys: dict[str, dict], matched: dict,
                title_index: dict[str, str]) -> dict[str, dict]:
    """นับใหม่ทีละเคสในแขนหนึ่ง · เก็บทั้งผลการนับแบบเดิมและแบบแก้แล้วไว้เทียบกัน"""
    unmatched_titles = set(arm_raw["unmatched_cards"])
    out: dict[str, dict] = {}
    for raw in arm_raw["cases"]:
        case = keys.get(raw["id"])
        shown_ids = displayed_card_ids(raw["shown"], title_index)
        acceptable = [matched[name].card_id
                      for name in (case or {}).get("acceptable_programmes", [])]
        required = [matched[name].card_id
                    for name in (case or {}).get("required_programmes", []) or []]
        score = score_case(shown_ids, acceptable, required)
        out[raw["id"]] = {
            "id": raw["id"],
            "status": raw["status"],
            "has_answer_key": case is not None and bool(case["acceptable_programmes"]),
            "shown_titles": raw["shown"],
            "shown_card_ids": shown_ids,
            "old": {metric: raw[metric] for metric in METRICS},
            "new": {metric: getattr(score, SCORE_FIELD[metric]) for metric in METRICS},
            "name_audit": audit_names(case, shown_ids, matched, unmatched_titles),
        }
    return out


def counted(recounted: dict[str, dict], metric: str, which: str) -> tuple[int, list[str]]:
    """ตัวหารและรายการเคสที่ผ่านของตัวชี้วัดหนึ่ง · which = "old" หรือ "new" """
    scored = [case_id for case_id, row in recounted.items()
              if row["new"][metric] is not None]
    hits = [case_id for case_id in scored if recounted[case_id][which][metric]]
    return len(scored), hits


def main() -> None:
    raw = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    cases = [case for case in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if case["set"] == "tune" and case["kind"] == "scored"]

    cards = cards_from_registry(registry)
    check_card_titles_match_site(cards, snapshot)
    title_index = card_id_by_title(cards)
    keys = {case["id"]: case for case in cases}

    key_names = {name for case in cases
                 for name in case["acceptable_programmes"]
                 + (case.get("required_programmes") or [])}
    undergrad_card_ids = {row["card_id"] for row in snapshot["cards"]
                          if row["card_level"] == UNDERGRAD_CARD_LEVEL}
    matched = answer_key_index(cases, registry, undergrad_card_ids)

    print(f"การ์ดปริญญาตรีที่เผยแพร่ {len(cards)} ใบ · ชื่อในเฉลย {len(key_names)} ชื่อ"
          f" · จับคู่ได้ {len(matched)} ชื่อ")
    print("\n=== ตารางจับคู่ชื่อในเฉลย → รหัสการ์ด ===")
    for name in sorted(matched):
        hit = matched[name]
        same = "ชื่อเดียวกัน" if hit.card_title == name else "** ชื่อต่างกัน **"
        print(f"  {name:46s} → {hit.card_id[:8]} · การ์ด {hit.card_title!r}"
              f" · จับคู่ด้วย {hit.matched_field} · {same}")

    arms = list(raw["results"])
    recounted = {arm: recount_arm(raw["results"][arm], keys, matched, title_index)
                 for arm in arms}

    no_key = [case_id for case_id, row in recounted[arms[0]].items()
              if not row["has_answer_key"]]
    failed = sorted({case_id for arm in arms for case_id, row in recounted[arm].items()
                     if row["status"] != 200})
    print(f"\nเคสในผลดิบ {len(recounted[arms[0]])} · ไม่มีเฉลยจึงไม่อยู่ในตัวหาร {no_key}"
          f" · เคสที่เส้นทางตอบไม่สำเร็จ {failed or 'ไม่มี'}")

    print("\n=== ผลก่อน–หลังแก้การนับ (คะแนนเปลี่ยนเพราะการนับ ไม่ใช่เพราะโค้ดระบบ) ===")
    for arm in arms:
        changed = [(case_id, metric, recounted[arm][case_id]["old"][metric],
                    recounted[arm][case_id]["new"][metric])
                   for case_id in recounted[arm] for metric in METRICS
                   if recounted[arm][case_id]["old"][metric]
                   != recounted[arm][case_id]["new"][metric]]
        print(f"  {arm:18s} เปลี่ยน {len(changed)} ช่อง")
        for case_id, metric, old, new in changed:
            print(f"      {case_id} · {metric}: {old} → {new}")

    print("\n=== ความสอดคล้องกับเฉลยร่างของทีมพัฒนา (นับด้วยรหัสการ์ด) ===")
    for metric in METRICS:
        print(f"\n  {metric}")
        for arm in arms:
            divisor, new_hits = counted(recounted[arm], metric, "new")
            _, old_hits = counted(recounted[arm], metric, "old")
            print(f"    {arm:18s} นับแบบเดิม {len(old_hits)}/{divisor}"
                  f" → นับด้วยรหัสการ์ด {len(new_hits)}/{divisor} (ตัวหาร {divisor})")
        previous = arms[0]
        for arm in arms[1:]:
            scored = [case_id for case_id, row in recounted[arm].items()
                      if row["new"][metric] is not None]
            before = recounted[previous]
            better = [case_id for case_id in scored if not before[case_id]["new"][metric]
                      and recounted[arm][case_id]["new"][metric]]
            worse = [case_id for case_id in scored if before[case_id]["new"][metric]
                     and not recounted[arm][case_id]["new"][metric]]
            same = [case_id for case_id in scored
                    if case_id not in better and case_id not in worse]
            print(f"    {arm:18s} เทียบ {previous}: ดีขึ้น {better or 'ไม่มี'}"
                  f" · แย่ลง {worse or 'ไม่มี'} · คงเดิม {len(same)} เคส")
            previous = arm

    print("\n=== สาเหตุที่สาขาในเฉลยไม่ติดสามใบ (เฉพาะ acceptable) ===")
    for arm in arms:
        buckets: dict[str, list[str]] = {}
        for case_id, row in recounted[arm].items():
            for item in row["name_audit"]:
                if item["role"] != "acceptable" or item["displayed"]:
                    continue
                buckets.setdefault(item["reason"], []).append(
                    f"{case_id}:{item['card_title']}")
        print(f"  {arm}")
        for reason, items in sorted(buckets.items()):
            print(f"      {reason} · {len(items)} รายการ")
            print(f"          {items}")

    print("\n=== ชื่อที่นับผิดเพราะชื่อไม่ตรง ===")
    for arm in arms:
        wrong = sorted({f"{case_id}:{item['answer_key_name']}"
                        for case_id, row in recounted[arm].items()
                        for item in row["name_audit"]
                        if item["reason"] == REASON_NAME_DIFFERS})
        print(f"  {arm:18s} {len(wrong)} รายการ {wrong or ''}")

    print("\n=== การ์ดที่ไม่เคยถูกแสดงเลย (เทียบด้วยรหัส) ===")
    for arm in arms:
        ever = {card_id for row in recounted[arm].values()
                for card_id in row["shown_card_ids"]}
        never = sorted(card.card_title for card in cards if card.card_id not in ever)
        print(f"  {arm:18s} {never or 'ไม่มี'}")

    OUT.write_text(json.dumps({
        "note": "นับผล tune ใหม่ด้วยรหัสการ์ด · คิดจากผลดิบ web_measure.json เท่านั้น"
                " ไม่ยิง API ไม่เรียกโมเดล ไม่ต่อฐานข้อมูล",
        "raw_source": RAW_PATH.name,
        "answer_key_to_card": {name: vars(hit) for name, hit in matched.items()},
        "cases_without_answer_key": no_key,
        "cases_with_failed_request": failed,
        "metrics": {metric: {arm: {
            "divisor": counted(recounted[arm], metric, "new")[0],
            "old_count": len(counted(recounted[arm], metric, "old")[1]),
            "new_count": len(counted(recounted[arm], metric, "new")[1]),
            "new_hits": counted(recounted[arm], metric, "new")[1],
        } for arm in arms} for metric in METRICS},
        "per_arm": recounted,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกผลลง {OUT.name}")


if __name__ == "__main__":
    main()
