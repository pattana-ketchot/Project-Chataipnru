"""
ตรวจตรรกะการให้คะแนนของ find_major_eval.py — ไม่ต้องมีเซิร์ฟเวอร์ ไม่เรียกโมเดล

    python -m eval.find_major_eval_check

ทำไมต้องตรวจตัวชุดวัดเอง
------------------------
ชุดวัดผลเป็นเครื่องมือที่ตัวเลขทั้งหมดในรายงานจะอ้างอิง ถ้าตรรกะการนับผิด ผลที่ได้
จะผิดโดยไม่มีอะไรฟ้อง และผิดแบบที่ดูน่าเชื่อ ชุดนี้ป้อนคำตอบจำลองที่รู้เฉลยแน่นอน
แล้วตรวจจุดที่พลาดง่าย โดยเฉพาะ

    1. สามตัวชี้วัดต้องถามคนละคำถาม — top1_acceptable ไม่บังคับลำดับในกลุ่มที่ยอมรับได้
       · hit@3 ขอแค่หนึ่งสาขา · required_all_in_top3 ต้องครบทุกสาขา
    2. เคสที่ไม่ได้ตั้งเฉลยของตัวชี้วัดใด ต้อง **ไม่ถูกนับ** ในตัวชี้วัดนั้น (None ไม่ใช่ False)
    3. **เคสที่เรียกไม่สำเร็จต้องไม่หายไปเงียบ ๆ** ต้องโผล่ในรายการ problems ทุกครั้ง
       และต้องไม่ถูกนับเป็นผลลัพธ์ใด ๆ
    4. เคสชุด api วัดแค่ว่าไม่ล้มด้วย 5xx และต้องไม่ปนกับตัวหารของตัวชี้วัดการแนะนำ
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from eval import find_major_eval as ev

COURSES = [
    {"id": "c-cs", "title": "วิทยาการคอมพิวเตอร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-it", "title": "เทคโนโลยีสารสนเทศ", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-ph", "title": "สาขาวิชาสาธารณสุขศาสตร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-ma", "title": "คณิตศาสตร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-grad", "title": "(ปริญญาโท) อะไรสักอย่าง", "detail": {"level": "ปริญญาโท"}},
]

ANS = {"track": "sci-math", "gender": "ไม่ต้องการระบุ", "subjects": ["คอมพิวเตอร์"],
       "interests": ["เทคโนโลยีและคอมพิวเตอร์"], "skills": ["ชอบเขียนโค้ด พัฒนาโปรแกรม"],
       "goals": ["ทำงานในบริษัทขนาดใหญ่"], "environment": "ออฟฟิศ"}


def case(cid, acceptable, required, kind="scored", st="tune", **extra):
    return {"id": cid, "set": st, "kind": kind, "name": cid, "answers": ANS,
            "acceptable_programmes": acceptable, "required_programmes": required,
            "ambiguous_with": [], "expect_basis": "-",
            "advisor_review": {"status": "draft"}, **extra}


CASES = {"note": "-", "created": "-", "status": "-", "sets": {}, "metrics": {}, "fields": {},
         "cases": [
             # อันดับที่ระบบ "ตอบ" ทุกเคสคือ CS > IT > คณิตศาสตร์ (ยกเว้น T7)
             case("T1", ["วิทยาการคอมพิวเตอร์"], []),                      # อันดับ 1 อยู่ในกลุ่ม
             case("T2", ["เทคโนโลยีสารสนเทศ"], []),                        # อันดับ 1 ไม่อยู่ แต่ hit@3
             case("T3", ["วิทยาการคอมพิวเตอร์", "เทคโนโลยีสารสนเทศ"], []),  # กลุ่มสองสาขา ไม่บังคับลำดับ
             case("T4", ["สาขาวิชาสาธารณสุขศาสตร์"], []),                   # ไม่อยู่เลยทั้งสองตัวชี้วัด
             case("T5", ["วิทยาการคอมพิวเตอร์"],
                  ["วิทยาการคอมพิวเตอร์", "เทคโนโลยีสารสนเทศ"]),            # required ครบ
             case("T6", ["วิทยาการคอมพิวเตอร์"],
                  ["วิทยาการคอมพิวเตอร์", "สาขาวิชาสาธารณสุขศาสตร์"]),      # required ขาดไปหนึ่ง
             case("T7", ["วิทยาการคอมพิวเตอร์"], []),                      # เคสนี้จะล้ม HTTP 500
             case("T8", [], [], kind="control"),                          # ควบคุม ไม่มีเฉลย
             case("R1", [], [], kind="api_robustness", st="api",
                  omits_required=["interests"], expect_http_not_5xx=True),
             case("R2", [], [], kind="api_robustness", st="api",
                  omits_required=["subjects", "interests", "skills", "goals"],
                  expect_http_not_5xx=True),
         ]}

# บทของเซิร์ฟเวอร์จำลอง: รหัสสถานะที่จะตอบในแต่ละเคส
REPLY_STATUS = {"T1": 200, "T2": 200, "T3": 200, "T4": 200, "T5": 200, "T6": 200,
                "T7": 500, "T8": 200, "R1": 422, "R2": 500}
_order: list[str] = []


class FakeResponse:
    def __init__(self, payload, status=200):
        self._p, self.status_code = payload, status

    def json(self):
        if self._p is None:
            raise json.JSONDecodeError("no json", "", 0)
        return self._p


class FakeClient:
    """แทน httpx.Client — ตอบ /site/courses และ /recommend-major ตามบทที่เขียนไว้"""

    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def get(self, url):
        assert url == "/site/courses", url
        return FakeResponse({"courses": COURSES})

    def post(self, url, json=None):
        assert url == "/recommend-major", url
        cid = _order.pop(0)
        st = REPLY_STATUS[cid]
        if st != 200:
            return FakeResponse({"detail": "จำลองความล้มเหลว"}, st)
        card = lambda c, pct, ok: {"courseId": c, "matchScore": pct,
                                   "why": {"no_evidence": not ok}}
        return FakeResponse({"primary": card("c-cs", 60, True),
                             "alternatives": [card("c-it", 50, False),
                                              card("c-ma", 40, True)],
                             "profileText": "ทดสอบ"})


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def run(cases_doc, which):
    tmp = Path(tempfile.mkdtemp())
    cf, of = tmp / "cases.json", tmp / "out.json"
    cf.write_text(json.dumps(cases_doc, ensure_ascii=False), encoding="utf-8")
    _order[:] = [c["id"] for c in cases_doc["cases"]
                 if which == "all" or c["set"] == which]
    real = ev.httpx.Client
    ev.httpx.Client = FakeClient
    try:
        code = ev.main(["--cases", str(cf), "--set", which, "--out", str(of),
                        "--api", "http://127.0.0.1:9000"])
    finally:
        ev.httpx.Client = real
    return code, json.loads(of.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    code, out = run(CASES, "all")
    rec = {r["id"]: r for r in out["records"]}
    prob = {p["id"]: p for p in out["problems"]}
    check(0, "รันจบโดยไม่ error", code == 0, code)

    # ── 1. สามตัวชี้วัดถามคนละคำถาม ──────────────────────────────────
    check(1, "อันดับ 1 อยู่ในกลุ่มที่ยอมรับได้ → top1 ผ่าน",
          rec["T1"]["top1_acceptable"] is True and rec["T1"]["hit@3"] is True)
    check(1, "อันดับ 1 ไม่อยู่ในกลุ่ม แต่ติด 3 อันดับแรก → top1 ไม่ผ่าน hit@3 ผ่าน",
          rec["T2"]["top1_acceptable"] is False and rec["T2"]["hit@3"] is True)
    check(1, "กลุ่มที่ยอมรับได้มีหลายสาขา ไม่บังคับลำดับระหว่างกัน",
          rec["T3"]["top1_acceptable"] is True, rec["T3"]["ranked"])
    check(1, "ไม่มีสาขาที่ยอมรับได้เลยใน 3 อันดับแรก → ไม่ผ่านทั้งสองตัว",
          rec["T4"]["top1_acceptable"] is False and rec["T4"]["hit@3"] is False)

    # ── 2. required เป็นตัวชี้วัดแยก และต้องครบทุกสาขา ───────────────
    check(2, "required ครบทุกสาขาใน 3 อันดับแรก → ผ่าน",
          rec["T5"]["required_all_in_top3"] is True)
    check(2, "required ขาดไปหนึ่งสาขา → ไม่ผ่าน",
          rec["T6"]["required_all_in_top3"] is False, rec["T6"]["ranked"])
    check(2, "เคสที่ไม่ได้ตั้ง required ต้องไม่ถูกนับ (None ไม่ใช่ False)",
          rec["T1"]["required_all_in_top3"] is None)
    check(2, "เคสควบคุมต้องไม่ถูกนับในทุกตัวชี้วัด",
          all(rec["T8"][k] is None
              for k in ("top1_acceptable", "hit@3", "required_all_in_top3")))

    # ── 3. ความล้มเหลวต้องไม่หายไปเงียบ ๆ ────────────────────────────
    check(3, "เคสที่ตอบ HTTP 500 ต้องโผล่ในรายการ problems", "T7" in prob, sorted(prob))
    check(3, "เคสที่ล้มต้องไม่ถูกนับเป็นผลลัพธ์", "T7" not in rec, sorted(rec))
    check(3, "รายการ problems บอกสาเหตุไว้", "500" in prob["T7"]["reason"], prob["T7"])

    # ── 4. ชุด api วัดคนละอย่าง และไม่ปนกับตัวชี้วัดการแนะนำ ─────────
    check(4, "เคส api ที่ตอบ 4xx ถือว่าผ่าน (ไม่ใช่ 5xx)",
          rec["R1"]["not_5xx"] is True and rec["R1"]["http_status"] == 422)
    check(4, "เคส api ที่ตอบ 5xx ถือว่าไม่ผ่าน แต่ยังอยู่ในผล ไม่ใช่ problems",
          rec["R2"]["not_5xx"] is False and "R2" not in prob)
    check(4, "เคส api ไม่มีตัวชี้วัดการแนะนำติดมาด้วย",
          "top1_acceptable" not in rec["R1"] and "hit@3" not in rec["R1"])

    # ── 5. ของเดิมที่ยังต้องถูกต้อง ──────────────────────────────────
    check(5, "ชื่อที่ขึ้นต้นด้วย 'สาขาวิชา' เทียบกับเฉลยได้",
          rec["T4"]["acceptable_programmes"] == ["สาขาวิชาสาธารณสุขศาสตร์"]
          and "สาธารณสุขศาสตร์" not in rec["T4"]["ranked"][:3], rec["T4"]["ranked"])
    check(5, "ตัดหลักสูตรบัณฑิตศึกษาออกก่อนส่ง",
          all("ปริญญาโท" not in " ".join(r.get("ranked") or []) for r in rec.values()))
    check(5, "เก็บสถานะว่าคำอธิบายผ่านด่านตรวจหลักฐานหรือไม่",
          rec["T1"]["grounded"] == [True, False, True], rec["T1"]["grounded"])
    check(5, "คำนวณช่องว่างอันดับ 1 ถึง 3", rec["T1"]["gap_1_to_3"] == 20)

    # ── 6. เลือกชุดได้ และตัวหารแยกตามชุด ───────────────────────────
    _, only_api = run(CASES, "api")
    check(6, "เลือกชุด api ได้เคสเฉพาะของชุดนั้น",
          {r["id"] for r in only_api["records"]} == {"R1", "R2"},
          [r["id"] for r in only_api["records"]])

    # ── 7. กันยิงเว็บจริง ────────────────────────────────────────────
    check(7, "ยิงเว็บจริงโดยไม่ใส่ธงยืนยัน ต้องถูกปฏิเสธ",
          ev.main(["--api", "https://stpnru-advisor.duckdns.org/api"]) == 2)

    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
