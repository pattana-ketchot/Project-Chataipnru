"""
ธงปิดต้องให้ผลเท่าเดิมทุกค่า — พิสูจน์ด้วยการรัน match_programs ตัวจริงแล้วเทียบ sha256

    python -m eval.find_major_flag_off_parity

รันในสองคอนเทนเนอร์แล้วเทียบค่าที่พิมพ์ออกมา
    คอนเทนเนอร์ baseline   โค้ด production + แพตช์จับคู่
    คอนเทนเนอร์นโยบาย      โค้ดเดียวกัน + การเปลี่ยนแปลงของรอบนี้ โดย **ไม่ตั้งธง**
ค่า sha256 ต้องตรงกัน ถ้าต่าง แปลว่าโค้ดรอบนี้เปลี่ยนพฤติกรรมแม้ปิดธงอยู่

ใช้ embedding จากแคช · ขั้นเขียนเหตุผลถูกแทนด้วยผลว่าง · ไม่เรียกโมเดลเลย
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.db.session import SessionLocal
from app.services import program_match as pm

from eval.find_major_gened_cut2 import IMAGE_CASE, answers_of, cached

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"


class CachedConnector:
    """คืนเวกเตอร์จากแคชเท่านั้น — ถ้าไม่มีในแคชให้หยุด ไม่ใช่ไปเรียกโมเดล"""

    def embed(self, value: str) -> list[float]:
        return cached(value)


def _rank_all(db, cases: list[dict]) -> list[dict]:
    rows = []
    for case in cases:
        matches = pm.match_programs(db, answers_of(case["answers"]), limit=5)
        rows.append({
            "id": case["id"],
            "cards": [{
                "course_id": str(m.course_id),
                "title": m.title,
                "score": m.score,
                "percent": m.match_percent,
                "breakdown": m.breakdown,
                "evidence": m.evidence,
            } for m in matches],
        })
    return rows


def _digest(rows: list[dict]) -> str:
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main() -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"] + [IMAGE_CASE]

    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    pm.get_llm_connector = CachedConnector
    pm._generate_rationales = lambda connector, profile, evidence: {}
    try:
        with SessionLocal() as db:
            os.environ.pop("FINDMAJOR_VERIFIED_EDITION", None)
            pm._TITLE_CACHE = None
            without_flag = _rank_all(db, cases)

            # ธงเปิดแต่ผู้เรียกไม่ขอใช้นโยบาย — คือรูปที่เส้นทางแชทเรียก ต้องได้ผลเดิม
            os.environ["FINDMAJOR_VERIFIED_EDITION"] = "1"
            pm._TITLE_CACHE = None
            flag_on_no_optin = _rank_all(db, cases)
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        os.environ.pop("FINDMAJOR_VERIFIED_EDITION", None)
        pm._TITLE_CACHE = None

    print(f"เคส {len(without_flag)} · ใบรวม {sum(len(r['cards']) for r in without_flag)}")
    print(f"sha256 ธงปิด                  : {_digest(without_flag)}")
    print(f"sha256 ธงเปิดแต่ผู้เรียกไม่ขอใช้ : {_digest(flag_on_no_optin)}")
    print("สองค่าตรงกัน:"
          f" {'ตรงกัน' if _digest(without_flag) == _digest(flag_on_no_optin) else '** ไม่ตรง **'}")
    print("อันดับ 1 ของสามเคสแรก:",
          " | ".join(f"{r['id']}={r['cards'][0]['title'][:34]}" for r in without_flag[:3]))


if __name__ == "__main__":
    main()
