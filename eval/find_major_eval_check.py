"""
ตรวจตรรกะการให้คะแนนของ find_major_eval.py — ไม่ต้องมีเซิร์ฟเวอร์ ไม่เรียกโมเดล

    python -m eval.find_major_eval_check

ทำไมต้องตรวจตัวชุดวัดเอง
------------------------
ชุดวัดผลเป็นเครื่องมือที่ตัวเลขทั้งหมดในรายงานจะอ้างอิง ถ้าตรรกะการนับผิด ผลที่ได้
จะผิดโดยไม่มีอะไรฟ้อง และผิดแบบที่ดูน่าเชื่อ ชุดนี้จึงป้อนคำตอบปลอมที่รู้เฉลยแน่นอน
แล้วตรวจว่าเครื่องมือนับถูก โดยเฉพาะสามจุดที่พลาดง่าย

    1. เคสที่ไม่มี expect_top ต้อง **ไม่ถูกนับ** ในตัวชี้วัดอันดับ 1 (ไม่ใช่ตัดสินว่าผิด)
    2. expect_in_top3 ที่มีหลายสาขา ต้องติดครบทุกสาขาจึงนับว่าผ่าน
    3. ชื่อที่มีคำนำหน้า "สาขาวิชา" ต้องเทียบกับเฉลยได้
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from eval import find_major_eval as ev

HERE = Path(__file__).parent

COURSES = [
    {"id": "c-cs", "title": "วิทยาการคอมพิวเตอร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-it", "title": "เทคโนโลยีสารสนเทศ", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-ph", "title": "สาขาวิชาสาธารณสุขศาสตร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-ma", "title": "คณิตศาสตร์", "detail": {"level": "ปริญญาตรี"}},
    {"id": "c-grad", "title": "(ปริญญาโท) อะไรสักอย่าง", "detail": {"level": "ปริญญาโท"}},
]

# เคสปลอมสี่แบบที่ครอบคลุมจุดที่พลาดง่าย
CASES = {
    "note": "ชุดปลอมสำหรับตรวจตรรกะ", "created": "-", "status": "-", "sets": {}, "fields": {},
    "cases": [
        {"id": "T1", "set": "tune", "kind": "scored", "name": "อันดับ 1 ถูก",
         "answers": {}, "expect_top": "วิทยาการคอมพิวเตอร์",
         "expect_in_top3": ["วิทยาการคอมพิวเตอร์"], "expect_basis": "-", "ambiguous_with": []},
        {"id": "T2", "set": "tune", "kind": "scored", "name": "อันดับ 1 ผิด แต่ติด 3 อันดับแรก",
         "answers": {}, "expect_top": "เทคโนโลยีสารสนเทศ",
         "expect_in_top3": ["เทคโนโลยีสารสนเทศ"], "expect_basis": "-", "ambiguous_with": []},
        {"id": "T3", "set": "tune", "kind": "scored", "name": "ไม่วัดอันดับ 1 · ต้องติดครบสองสาขา",
         "answers": {}, "expect_top": None,
         "expect_in_top3": ["วิทยาการคอมพิวเตอร์", "คณิตศาสตร์"],
         "expect_basis": "-", "ambiguous_with": []},
        {"id": "T4", "set": "tune", "kind": "scored", "name": "ชื่อมีคำนำหน้าสาขาวิชา",
         "answers": {}, "expect_top": "สาธารณสุขศาสตร์",
         "expect_in_top3": ["สาธารณสุขศาสตร์"], "expect_basis": "-", "ambiguous_with": []},
    ],
}

# คำตอบปลอมของหลังบ้าน: อันดับที่ระบบ "ตอบ" ในแต่ละเคส
REPLIES = {
    "T1": ["c-cs", "c-it", "c-ma"],      # ตรงเฉลย
    "T2": ["c-cs", "c-it", "c-ma"],      # IT อยู่อันดับ 2 → อันดับ 1 ผิด ติด 3 อันดับแรกถูก
    "T3": ["c-cs", "c-it", "c-ma"],      # มีทั้ง CS และคณิตศาสตร์ใน 3 อันดับแรก
    "T4": ["c-ph", "c-cs", "c-it"],      # ชื่อมีคำนำหน้า "สาขาวิชา"
}

_order: list[str] = []


class FakeResponse:
    def __init__(self, payload): self._p, self.status_code = payload, 200
    def json(self): return self._p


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
        ids = REPLIES[_order.pop(0)]
        card = lambda cid, pct, ok: {"courseId": cid, "matchScore": pct,
                                     "why": {"no_evidence": not ok}}
        return FakeResponse({
            "primary": card(ids[0], 60, True),
            "alternatives": [card(ids[1], 50, False), card(ids[2], 40, True)],
            "profileText": "ทดสอบ",
        })


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def main(argv=None) -> int:
    tmp = Path(tempfile.mkdtemp())
    cases_file, out_file = tmp / "cases.json", tmp / "out.json"
    cases_file.write_text(json.dumps(CASES, ensure_ascii=False), encoding="utf-8")

    _order[:] = [c["id"] for c in CASES["cases"]]
    real = ev.httpx.Client
    ev.httpx.Client = FakeClient
    try:
        code = ev.main(["--cases", str(cases_file), "--set", "tune",
                        "--out", str(out_file), "--api", "http://127.0.0.1:9000"])
    finally:
        ev.httpx.Client = real

    check(0, "รันจบโดยไม่ error", code == 0, code)
    rec = {r["id"]: r for r in json.loads(out_file.read_text(encoding="utf-8"))["records"]}
    check(0, "ได้ผลครบทุกเคส", len(rec) == 4, sorted(rec))

    # ── 1. อันดับ 1 ───────────────────────────────────────────────────
    check(1, "อันดับ 1 ตรงเฉลย นับว่าถูก", rec["T1"]["top1"] is True)
    check(1, "อันดับ 1 ไม่ตรงเฉลย นับว่าผิด", rec["T2"]["top1"] is False)
    check(1, "เคสที่ไม่ได้ตั้งเฉลยอันดับ 1 ต้องไม่ถูกนับ (None ไม่ใช่ False)",
          rec["T3"]["top1"] is None, rec["T3"]["top1"])

    # ── 2. ติด 3 อันดับแรก ───────────────────────────────────────────
    check(2, "อันดับ 1 ผิดแต่ยังติด 3 อันดับแรก นับว่าผ่าน", rec["T2"]["top3"] is True)
    check(2, "ต้องติดครบทุกสาขาที่ระบุไว้จึงผ่าน", rec["T3"]["top3"] is True)

    _order[:] = ["T3"]
    one = dict(CASES, cases=[dict(CASES["cases"][2],
                                  expect_in_top3=["วิทยาการคอมพิวเตอร์", "วิทยาศาสตร์เครื่องสำอาง"])])
    cases_file.write_text(json.dumps(one, ensure_ascii=False), encoding="utf-8")
    ev.httpx.Client = FakeClient
    try:
        ev.main(["--cases", str(cases_file), "--set", "tune", "--out", str(out_file),
                 "--api", "http://127.0.0.1:9000"])
    finally:
        ev.httpx.Client = real
    miss = json.loads(out_file.read_text(encoding="utf-8"))["records"][0]
    check(2, "ขาดไปสาขาหนึ่ง ต้องนับว่าไม่ผ่าน", miss["top3"] is False, miss["ranked"])

    # ── 3. ชื่อที่มีคำนำหน้า ─────────────────────────────────────────
    check(3, "ชื่อที่ขึ้นต้นด้วย 'สาขาวิชา' เทียบกับเฉลยได้", rec["T4"]["top1"] is True,
          rec["T4"]["ranked"])

    # ── 4. ข้อมูลประกอบที่เก็บมา ─────────────────────────────────────
    check(4, "ตัดหลักสูตรบัณฑิตศึกษาออกก่อนส่ง",
          all("ปริญญาโท" not in " ".join(r["ranked"]) for r in rec.values()))
    check(4, "เก็บสถานะว่าคำอธิบายผ่านด่านตรวจหลักฐานหรือไม่",
          rec["T1"]["grounded"] == [True, False, True], rec["T1"]["grounded"])
    check(4, "คำนวณช่องว่างอันดับ 1 ถึง 3", rec["T1"]["gap_1_to_3"] == 20)

    # ── 5. กันยิงเว็บจริง ────────────────────────────────────────────
    check(5, "ยิงเว็บจริงโดยไม่ใส่ธงยืนยัน ต้องถูกปฏิเสธ",
          ev.main(["--api", "https://stpnru-advisor.duckdns.org/api"]) == 2)

    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
