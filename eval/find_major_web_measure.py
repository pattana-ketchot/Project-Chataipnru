"""
วัดผลด้วย **ผลที่ผู้ใช้เห็นจริง** — ยิง POST /recommend-major แล้วอ่านการ์ดที่ตอบกลับ

    python -m eval.find_major_web_measure

อ่านอย่างเดียว · embedding จากแคช · ขั้นเขียนเหตุผลถูกแทนด้วยผลว่าง
**ไม่เรียก Gemini และไม่เรียก embedding ของจริงแม้ครั้งเดียว**

ต่างจาก eval/find_major_edition_measure.py อย่างไร
-------------------------------------------------
ตัววัดเดิมจัดอันดับจากชื่อเล่มในคลัง แล้วแปลงกลับเป็นชื่อการ์ดด้วยตัวช่วย `shown()`
ซึ่ง **จับคู่ได้มากกว่าเส้นทางจริง** — มันยอมให้การ์ดที่ชื่อไม่ตรงกับเล่มผ่านไปได้
โดยอาศัย `course_id` ที่ผูกไว้ ส่วนเส้นทางจริงใช้ `_rank_key` ซึ่งไม่ยอม
ตัวเลขของตัววัดเดิมจึงมองโลกในแง่ดีกว่าหน้าเว็บ

ตัวนี้ส่ง **รูปคำขอเดียวกับหน้าเว็บจริง** (แถวจาก /site/courses กรองบัณฑิตศึกษาออก
และไม่มีช่อง level) แล้วอ่านการ์ดที่ผู้ใช้จะเห็นจริงสามใบ ตัวเลขจึงตรงกับหน้าเว็บ

นับคะแนนด้วยรหัสการ์ด ไม่ใช่ด้วยชื่อ
-----------------------------------
ชื่อการ์ดบนเว็บกับชื่อสาขาในเฉลยเขียนไม่เหมือนกันในสามสาขา (เช่น
"สาขาวิชาสาธารณสุขศาสตร์" กับ "สาธารณสุขศาสตร์") รุ่นแรกของตัววัดนี้เทียบชื่อ
ตรงตัว จึงนับสาขาเดียวกันว่าไม่ตรงเฉลย · ตอนนี้เทียบด้วยรหัสการ์ดผ่าน
eval/answer_key_cards.py และเก็บชื่อไว้แสดงผลเท่านั้น
(การนับผลดิบชุดเดิมซ้ำอยู่ที่ eval/find_major_recount.py)

แขนที่เทียบ — แยกเครดิตการจับคู่ออกจากเครดิตนโยบายฉบับ
    before_card_fix   ก่อนแก้การจับคู่ · ไม่มีนโยบาย   (ฐานเทียบ)
    after_card_fix    หลังแก้การจับคู่ · ไม่มีนโยบาย
    card_fix+edition  หลังแก้การจับคู่ · เปิดนโยบายฉบับ
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import web_rate_limiter
from app.db.session import SessionLocal
from app.main import app
from app.services import program_edition as pe
from app.services import program_match as pm
from app.services import web_compat as wc

from eval.answer_key_cards import NameMatch, answer_key_index, score_case
from eval.find_major_gened_cut2 import IMAGE_CASE, answers_of, cached

HERE = Path(__file__).parent
REPO = HERE.parent
CASES_PATH = HERE / "find_major_cases.json"
REGISTRY_PATH = REPO / "backend" / "app" / "data" / "program_editions.json"
OUT = HERE / "web_measure.json"
RECOMMEND_PATH = "/recommend-major"
GRADUATE_LEVELS = ("ปริญญาโท", "ปริญญาเอก")


class CachedConnector:
    """คืนเวกเตอร์จากแคชเท่านั้น — ไม่มีในแคชให้หยุด ไม่ใช่ไปเรียกโมเดล"""

    def embed(self, value: str) -> list[float]:
        return cached(value)


def web_payload_cards(db) -> list[dict]:
    """
    การ์ดในรูปที่หน้าเว็บส่งมาจริง

    ตรวจกับ bundle ที่ปล่อยใช้งานอยู่ (release-compare-button-2569-11-09)
    หน้าแนะนำสาขาส่งแถวจาก /site/courses ตรง ๆ กรอง detail.level ที่เป็นโท/เอกออกเอง
    และ **ไม่เพิ่มช่อง level** · WebCourse ก็ไม่มีช่อง detail ค่านั้นจึงไม่ถึงหลังบ้าน
    """
    rows = db.execute(text("""
        SELECT id::text AS id, title, coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE is_published ORDER BY title
    """)).all()
    return [{"id": r.id, "title": r.title}
            for r in rows if r.level not in GRADUATE_LEVELS]


def card_titles(db) -> dict[str, str]:
    rows = db.execute(text(
        "SELECT id::text AS id, title FROM web.site_courses WHERE is_published")).all()
    return {r.id: r.title for r in rows}


def displayed_cards(body: dict) -> list[dict]:
    """การ์ดที่หน้าเว็บจะแสดง — ใบหลักหนึ่งใบ บวกใบทางเลือก"""
    return [c for c in [body.get("primary"), *(body.get("alternatives") or [])] if c]


def run_case(client, cards: list[dict], case: dict, titles: dict[str, str],
             matched: dict[str, NameMatch]) -> dict:
    """
    ยิงหนึ่งเคสผ่านเส้นทางจริง แล้วนับคะแนนด้วย **รหัสการ์ด** ไม่ใช่ด้วยชื่อ

    ชื่อการ์ดบนเว็บกับชื่อสาขาในเฉลยเขียนไม่เหมือนกันในบางสาขา (เช่น
    "สาขาวิชาสาธารณสุขศาสตร์" กับ "สาธารณสุขศาสตร์") การเทียบชื่อตรงตัวจึงนับ
    สาขาเดียวกันว่าผิด — เก็บชื่อไว้แสดงผลเท่านั้น และเทียบคะแนนด้วยรหัส
    """
    acceptable_ids = [matched[name].card_id for name in case["acceptable_programmes"]]
    required_ids = [matched[name].card_id
                    for name in case.get("required_programmes") or []]

    response = client.post(RECOMMEND_PATH,
                           json={"answers": case["answers"], "courses": cards})
    if response.status_code != 200:
        # เคสที่ระบบตอบไม่ได้ **ยังอยู่ในรายงานและยังอยู่ในตัวหาร** ไม่ตัดออกเงียบ ๆ
        empty = score_case([], acceptable_ids, required_ids)
        return {"id": case["id"], "name": case["name"], "status": response.status_code,
                "error": str(response.json())[:160], "shown": [], "shown_card_ids": [],
                "editions": [],
                "top1_acceptable": empty.top1_acceptable, "hit@3": empty.hit_at_3,
                "required_all_in_top3": empty.required_all_in_top3}

    body = response.json()
    shown_cards = displayed_cards(body)
    shown_ids = [c["courseId"] for c in shown_cards]
    shown = [titles.get(card_id, card_id) for card_id in shown_ids]
    editions = [str(((c.get("why") or {}).get("edition") or {}).get("year") or "-")
                for c in shown_cards]
    score = score_case(shown_ids, acceptable_ids, required_ids)
    return {
        "id": case["id"], "name": case["name"], "status": 200,
        "shown": shown, "shown_card_ids": shown_ids, "editions": editions,
        "evidence_files": sorted({item.get("file") for c in shown_cards
                                  for item in (c.get("why") or {}).get("evidence") or []
                                  if item.get("file")}),
        "top1_acceptable": score.top1_acceptable,
        "hit@3": score.hit_at_3,
        "required_all_in_top3": score.required_all_in_top3,
        "missing_from_display": sorted(matched[name].card_title
                                       for name in case["acceptable_programmes"]
                                       if matched[name].card_id not in shown_ids),
    }


def main() -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"]
    # เคสในรูปใช้คำตอบตามภาพ และ **ไม่ใช่ชุดคำตอบเดียวกับ A14** (ดูรายงาน)
    cases = cases + [dict(IMAGE_CASE)]

    with SessionLocal() as db:
        cards = web_payload_cards(db)
        titles = card_titles(db)
        scope = pe.recommendation_scope(db)

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    matched = answer_key_index(cases, registry, {str(card["id"]) for card in cards})
    differing = sorted(name for name, hit in matched.items() if hit.card_title != name)

    print(f"การ์ดที่ส่งไปเส้นทางแนะนำสาขา {len(cards)} ใบ (กรองบัณฑิตศึกษาออกเหมือนหน้าเว็บ)")
    print(f"ชื่อสาขาในเฉลยจับคู่รหัสการ์ดได้ {len(matched)} ชื่อ"
          f" · ชื่อที่ต่างจากชื่อการ์ด {differing or 'ไม่มี'}")
    print(f"เคสที่วัด {len(cases)} = ชุดปรับค่า 24 + เคสในรูป 1")
    print(f"ขอบเขตนโยบาย {len(scope['course_ids'])} ฉบับ · ช่องว่าง"
          f" {[g['reason'][:30] for g in scope['gaps']] or 'ไม่มี'}"
          f" · ความสัมพันธ์การ์ดที่ตรวจไม่ผ่าน {len(scope['card_issues'])}")

    # ปิดตัวจำกัดจำนวนคำขอต่อ IP เฉพาะในชุดวัดนี้
    #
    # ชุดวัดยิง 25 คำขอติดกันจากที่อยู่เดียว ซึ่งเกินเพดานของเส้นทางสาธารณะ
    # ใช้ dependency override ของ FastAPI แทนการแก้ตัวจำกัด เพื่อให้เส้นทางที่ทดสอบ
    # ยังเป็นเส้นทางจริงทุกชั้นที่เหลือ
    app.dependency_overrides[web_rate_limiter] = lambda: None

    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    original_card_levels = wc._card_degree_levels
    pm.get_llm_connector = CachedConnector
    pm._generate_rationales = lambda connector, profile, evidence: {}

    arms = {
        "before_card_fix": (False, False),
        "after_card_fix": (True, False),
        "card_fix+edition": (True, True),
    }
    results: dict[str, dict] = {}
    try:
        for arm, (card_fix, edition) in arms.items():
            # ปิดการแก้การจับคู่ด้วยการทำให้ "ฐานไม่มีระดับปริญญาของการ์ด" ซึ่งเป็น
            # สภาพก่อนแก้พอดี — ลูปหลักและทางสำรองจะถอยไปใช้ค่าจาก payload เหมือนเดิม
            wc._card_degree_levels = (original_card_levels if card_fix
                                      else (lambda db, ids: {}))
            if edition:
                os.environ[pe._ENABLE_FLAG] = "1"
            else:
                os.environ.pop(pe._ENABLE_FLAG, None)
            pm._TITLE_CACHE = None
            with TestClient(app) as client, SessionLocal() as db:
                unmatched_cards = sorted(
                    {u["title"] for u in wc.match_by_title(db, cards)[1]})
                per_case = [run_case(client, cards, case, titles, matched)
                            for case in cases]
            results[arm] = {"unmatched_cards": unmatched_cards, "cases": per_case}
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        wc._card_degree_levels = original_card_levels
        os.environ.pop(pe._ENABLE_FLAG, None)
        pm._TITLE_CACHE = None
        app.dependency_overrides.pop(web_rate_limiter, None)

    print("\n=== การ์ดที่จับคู่กับเอกสารไม่ได้ (ด้วยรูปคำขอของหน้าเว็บ) ===")
    for arm in arms:
        got = results[arm]["unmatched_cards"]
        print(f"  {arm:18s} {got or 'ไม่มี'}")

    print("\n=== เคสที่เส้นทางตอบไม่สำเร็จ ===")
    any_failure = False
    for arm in arms:
        bad = [c["id"] for c in results[arm]["cases"] if c["status"] != 200]
        any_failure = any_failure or bool(bad)
        print(f"  {arm:18s} {bad or 'ไม่มี'}")
    if not any_failure:
        print("  (ทุกเคสตอบ 200 · ตัวหารจึงเป็นจำนวนเคสทั้งหมดที่มีเฉลย)")

    base = {c["id"]: c for c in results["before_card_fix"]["cases"]}
    print("\n=== ความสอดคล้องกับเฉลยร่างของทีมพัฒนา (วัดจากการ์ดที่ผู้ใช้เห็น) ===")
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        print(f"\n  {metric}")
        for arm in arms:
            current = {c["id"]: c for c in results[arm]["cases"]}
            scored = [i for i in base if base[i][metric] is not None]
            hits = sum(1 for i in scored if current[i][metric])
            print(f"    {arm:18s} {hits}/{len(scored)} (ตัวหาร {len(scored)})")
        previous = "before_card_fix"
        for arm in list(arms)[1:]:
            current = {c["id"]: c for c in results[arm]["cases"]}
            prior = {c["id"]: c for c in results[previous]["cases"]}
            scored = [i for i in base if base[i][metric] is not None]
            better = [i for i in scored if not prior[i][metric] and current[i][metric]]
            worse = [i for i in scored if prior[i][metric] and not current[i][metric]]
            print(f"    {arm:18s} เทียบ {previous}: ดีขึ้น {better or 'ไม่มี'}"
                  f" · แย่ลง {worse or 'ไม่มี'}")
            previous = arm

    print("\n=== การ์ดที่แสดงเปลี่ยน (เทียบแขนก่อนหน้า) ===")
    previous = "before_card_fix"
    for arm in list(arms)[1:]:
        current = {c["id"]: c for c in results[arm]["cases"]}
        prior = {c["id"]: c for c in results[previous]["cases"]}
        moved = [i for i in base if prior[i]["shown"] != current[i]["shown"]]
        print(f"  {arm:18s} เทียบ {previous}: {len(moved)} เคส — {moved}")
        previous = arm

    print("\n=== สาขาที่ไม่เคยถูกแสดงเลยในแขนนั้น ===")
    everything = {titles[c["id"]] for c in cards}
    for arm in arms:
        ever = {name for c in results[arm]["cases"] for name in c["shown"]}
        never = sorted(everything - ever)
        print(f"  {arm:18s} {never or 'ไม่มี'}")

    print("\n=== เคสในรูป ===")
    for arm in arms:
        row = next(c for c in results[arm]["cases"] if c["id"] == "image")
        print(f"  {arm:18s} "
              + " > ".join(f"{n}({e})" for n, e in zip(row["shown"], row["editions"])))

    print("\n=== A14 (คำตอบคนละชุดกับเคสในรูป) ===")
    for arm in arms:
        row = next(c for c in results[arm]["cases"] if c["id"] == "A14")
        print(f"  {arm:18s} "
              + " > ".join(f"{n}({e})" for n, e in zip(row["shown"], row["editions"])))

    OUT.write_text(json.dumps({
        "note": "ความสอดคล้องกับเฉลยร่างของทีมพัฒนา · วัดจากการ์ดที่ผู้ใช้เห็นจริง"
                " ผ่าน POST /recommend-major · นับด้วยรหัสการ์ด ไม่ใช่ชื่อ"
                " · embedding จากแคช ไม่เรียกโมเดล",
        "answer_key_to_card": {name: vars(hit) for name, hit in matched.items()},
        "cards_sent": len(cards),
        "scope_size": len(scope["course_ids"]),
        "scope_gaps": scope["gaps"],
        "card_issues": scope["card_issues"],
        "results": results,
    }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nบันทึกผลลง {OUT.name}")


if __name__ == "__main__":
    main()
