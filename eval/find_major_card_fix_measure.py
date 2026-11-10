"""
วัดชุดปล่อย "จับคู่การ์ดด้วยข้อมูลฝั่งเซิร์ฟเวอร์" ด้วยเส้นทาง /recommend-major จริง

    python -m eval.find_major_card_fix_measure before_card_fix   # ในคอนเทนเนอร์โค้ด production
    python -m eval.find_major_card_fix_measure after_card_fix    # ในคอนเทนเนอร์ที่ซ้อนไฟล์ชุดปล่อย
    python -m eval.find_major_card_fix_measure compare           # เทียบผลสองแขนที่วัดไว้

ต่างจาก eval/find_major_web_measure.py อย่างไร
---------------------------------------------
ตัวนั้นสลับแขนในโปรเซสเดียวด้วยการแทนฟังก์ชัน ซึ่งเหมาะกับการทดลองแต่ไม่ตอบคำถาม
ของรอบปล่อยว่า "โค้ดที่จะปล่อยจริง ทำงานบนอิมเมจของ production แล้วได้ผลอะไร"
ตัวนี้จึง **วัดหนึ่งแขนต่อหนึ่งโปรเซส** โดยแขนคือโค้ดที่อยู่ในคอนเทนเนอร์นั้นจริง ๆ
และไม่พูดถึงนโยบายฉบับเลย — ชุดปล่อยรอบนี้ไม่มีนโยบายฉบับอยู่ด้วย

นับคะแนนด้วยรหัสการ์ด ไม่ใช่ชื่อ (ดู eval/answer_key_cards.py)
embedding อ่านจากแคช · ขั้นเขียนเหตุผลคืนผลว่าง · **ไม่เรียกโมเดลเลย**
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
from app.services import program_match as pm
from app.services import web_compat as wc

from eval.answer_key_cards import NameMatch, answer_key_index, score_case
from eval.find_major_gened_cut2 import IMAGE_CASE, answers_of, cached

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"
RECOMMEND_PATH = "/recommend-major"
GRADUATE_LEVELS = ("ปริญญาโท", "ปริญญาเอก")
METRICS = ("top1_acceptable", "hit@3", "required_all_in_top3")
ARMS = ("before_card_fix", "after_card_fix")

# ตารางการ์ดที่ตรวจยืนยันไว้ — ใช้เป็น **ข้อมูลของตัววัด** เท่านั้น
# วางไว้ในโฟลเดอร์ eval ไม่ใช่ใน app/data เพื่อให้ชัดว่าชุดปล่อยไม่ได้พึ่งไฟล์นี้
CARD_TABLE_PATH = Path(os.getenv("CARD_TABLE_PATH") or (HERE / "program_editions.json"))


class CachedConnector:
    """คืนเวกเตอร์จากแคชเท่านั้น — ไม่มีในแคชให้หยุด ไม่ใช่ไปเรียกโมเดล"""

    def embed(self, value: str) -> list[float]:
        return cached(value)


def web_payload_cards(db) -> list[dict]:
    """
    การ์ดในรูปที่หน้าแนะนำสาขาส่งมาจริง — แถวจาก /site/courses กรองบัณฑิตศึกษาออก
    และ **ไม่มีช่อง level** (ตรวจกับบันเดิลที่ปล่อยใช้งานอยู่)
    """
    rows = db.execute(text("""
        SELECT id::text AS id, title, coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE is_published ORDER BY title
    """)).all()
    return [{"id": row.id, "title": row.title}
            for row in rows if row.level not in GRADUATE_LEVELS]


def card_titles(db) -> dict[str, str]:
    rows = db.execute(text(
        "SELECT id::text AS id, title FROM web.site_courses WHERE is_published")).all()
    return {row.id: row.title for row in rows}


def displayed_cards(body: dict) -> list[dict]:
    """การ์ดที่หน้าเว็บจะแสดง — ใบหลักหนึ่งใบ บวกใบทางเลือก"""
    return [card for card in [body.get("primary"), *(body.get("alternatives") or [])] if card]


def run_case(client, cards: list[dict], case: dict, titles: dict[str, str],
             matched: dict[str, NameMatch]) -> dict:
    """ยิงหนึ่งเคสผ่านเส้นทางจริง · เคสที่ตอบไม่สำเร็จยังอยู่ในรายงานและในตัวหาร"""
    acceptable_ids = [matched[name].card_id for name in case["acceptable_programmes"]]
    required_ids = [matched[name].card_id
                    for name in case.get("required_programmes") or []]
    response = client.post(RECOMMEND_PATH,
                           json={"answers": case["answers"], "courses": cards})
    if response.status_code != 200:
        empty = score_case([], acceptable_ids, required_ids)
        return {"id": case["id"], "status": response.status_code,
                "error": str(response.json())[:160],
                "shown": [], "shown_card_ids": [],
                "top1_acceptable": empty.top1_acceptable, "hit@3": empty.hit_at_3,
                "required_all_in_top3": empty.required_all_in_top3}

    shown_cards = displayed_cards(response.json())
    shown_ids = [card["courseId"] for card in shown_cards]
    score = score_case(shown_ids, acceptable_ids, required_ids)
    return {
        "id": case["id"], "status": 200,
        "shown": [titles.get(card_id, card_id) for card_id in shown_ids],
        "shown_card_ids": shown_ids,
        "top1_acceptable": score.top1_acceptable, "hit@3": score.hit_at_3,
        "required_all_in_top3": score.required_all_in_top3,
    }


def measure(arm: str) -> dict:
    cases = [case for case in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if case["set"] == "tune" and case["kind"] == "scored"]
    card_table = json.loads(CARD_TABLE_PATH.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        cards = web_payload_cards(db)
        titles = card_titles(db)
    matched = answer_key_index(cases, card_table, {card["id"] for card in cards})

    print(f"แขน {arm} · การ์ดที่ส่งไป {len(cards)} ใบ · เคสที่วัด {len(cases)}")
    print(f"ชื่อสาขาในเฉลยจับคู่รหัสการ์ดได้ {len(matched)} ชื่อ")

    # ปิดตัวจำกัดจำนวนคำขอต่อ IP เฉพาะชุดวัดนี้ (ยิง 24 คำขอติดกันจากที่อยู่เดียว)
    # ใช้ dependency override เพื่อให้ชั้นอื่นของเส้นทางยังเป็นของจริงทั้งหมด
    app.dependency_overrides[web_rate_limiter] = lambda: None
    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    pm.get_llm_connector = CachedConnector
    pm._generate_rationales = lambda connector, profile, evidence: {}
    try:
        with TestClient(app) as client, SessionLocal() as db:
            unmatched = sorted({item["title"] for item in wc.match_by_title(db, cards)[1]})
            per_case = [run_case(client, cards, case, titles, matched) for case in cases]
            image_case = run_case(client, cards, dict(IMAGE_CASE), titles, matched)
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        app.dependency_overrides.pop(web_rate_limiter, None)

    result = {
        "arm": arm,
        "note": "ความสอดคล้องกับเฉลยร่างของทีมพัฒนา · วัดจากการ์ดที่ผู้ใช้เห็นจริง"
                " ผ่าน POST /recommend-major · นับด้วยรหัสการ์ด · ไม่เรียกโมเดล",
        "cards_sent": len(cards),
        "unmatched_cards": unmatched,
        "web_compat_sha256": _file_sha256("app/services/web_compat.py"),
        "cases": per_case,
        "image_case": image_case,
    }
    out = HERE / f"card_fix_measure_{arm}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"การ์ดที่จับคู่เอกสารไม่ได้: {unmatched or 'ไม่มี'}")
    for metric in METRICS:
        scored = [case for case in per_case if case[metric] is not None]
        hits = [case["id"] for case in scored if case[metric]]
        print(f"  {metric:22s} {len(hits)}/{len(scored)}")
    print(f"เคสในรูป: {' > '.join(image_case['shown'])}")
    print(f"บันทึกผลลง {out.name}")
    return result


def _file_sha256(relative: str) -> str:
    """sha256 ของไฟล์โค้ดที่กำลังรันอยู่จริง — ผูกตัวเลขไว้กับไฟล์ที่ใช้วัด"""
    import hashlib

    for root in (Path("/app/backend"), Path(__file__).parent.parent / "backend"):
        path = root / relative
        if path.exists():
            return hashlib.sha256(path.read_bytes()).hexdigest()
    return "ไม่พบไฟล์"


def compare() -> None:
    """เทียบผลสองแขนที่วัดไว้แล้ว — ไม่ยิงคำขอใหม่"""
    results = {}
    for arm in ARMS:
        path = HERE / f"card_fix_measure_{arm}.json"
        if not path.exists():
            raise SystemExit(f"ยังไม่มีผลของแขน {arm} ({path.name}) — วัดแขนนั้นก่อน")
        results[arm] = json.loads(path.read_text(encoding="utf-8"))

    for arm in ARMS:
        print(f"{arm:18s} web_compat.py sha256 {results[arm]['web_compat_sha256'][:16]}"
              f" · การ์ดที่จับคู่ไม่ได้ {results[arm]['unmatched_cards'] or 'ไม่มี'}")

    by_id = {arm: {case["id"]: case for case in results[arm]["cases"]} for arm in ARMS}
    print("\n=== ความสอดคล้องกับเฉลยร่างของทีมพัฒนา ===")
    for metric in METRICS:
        counts = []
        for arm in ARMS:
            scored = [case for case in results[arm]["cases"] if case[metric] is not None]
            counts.append((len([c for c in scored if c[metric]]), len(scored)))
        before, after = by_id[ARMS[0]], by_id[ARMS[1]]
        scored_ids = [i for i in before if before[i][metric] is not None]
        better = [i for i in scored_ids if not before[i][metric] and after[i][metric]]
        worse = [i for i in scored_ids if before[i][metric] and not after[i][metric]]
        print(f"  {metric:22s} {counts[0][0]}/{counts[0][1]} → {counts[1][0]}/{counts[1][1]}"
              f" · ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}"
              f" · คงเดิม {len(scored_ids) - len(better) - len(worse)} เคส")

    changed = [i for i in by_id[ARMS[0]]
               if by_id[ARMS[0]][i]["shown"] != by_id[ARMS[1]][i]["shown"]]
    print(f"\nการ์ดที่แสดงเปลี่ยน {len(changed)} เคส: {changed or 'ไม่มี'}")
    for case_id in changed:
        print(f"  {case_id}: {by_id[ARMS[0]][case_id]['shown']}")
        print(f"       → {by_id[ARMS[1]][case_id]['shown']}")
    for arm in ARMS:
        print(f"เคสในรูป {arm:18s} {' > '.join(results[arm]['image_case']['shown'])}")


def main() -> None:
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "compare":
        compare()
    elif what in ARMS:
        measure(what)
    else:
        raise SystemExit(f"ระบุแขนที่วัด {ARMS} หรือ compare")


if __name__ == "__main__":
    main()
