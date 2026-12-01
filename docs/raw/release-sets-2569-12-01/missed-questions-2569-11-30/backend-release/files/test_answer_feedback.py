"""
ทดสอบเส้นทางรับคะแนนคำตอบของหน้าแชต (api/routes/site.py + api/deps.py)

    cd backend && python tests/test_answer_feedback.py

ไม่ต่อฐานข้อมูล ไม่เรียกโมเดล ไม่ยิง HTTP จริง — เรียกฟังก์ชันของเส้นทางตรง ๆ
และสลับตัวนับเป็นตัวจำลอง

สิ่งที่ต้องพิสูจน์ เรียงตามความสำคัญ
----------------------------------
1. ชื่อเหตุการณ์ทั้งสี่ต้องตรงกับที่เอกสารและ query ที่ใช้อ่านตัวเลขใช้ — ถ้าเปลี่ยนชื่อ
   แล้วลืมแก้ที่อ่าน ตัวเลขจะดูเหมือนตกเป็นศูนย์ทั้งที่ยังมีคนกด
2. ข้อมูลที่บันทึกต้องมีแค่ชื่อเหตุการณ์ ไม่มีคำถาม คำตอบ หรือ IP ติดไปด้วย
3. ตัวจำกัดอัตราของปุ่มนี้ต้อง **ไม่ใช้ถังเดียวกับโควตาคำถาม** ไม่งั้นคนที่กดให้คะแนน
   จะถามได้น้อยลง ซึ่งเป็นการลงโทษพฤติกรรมที่เราอยากได้
4. กดถี่ผิดปกติต้องได้ 429 ไม่ใช่ปล่อยให้ปั่นตัวเลขได้ไม่จำกัด
"""
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("JWT_SECRET", "ชุดทดสอบไม่ได้ออก token")

from fastapi import HTTPException  # noqa: E402

from app.api import deps  # noqa: E402
from app.api.routes import site  # noqa: E402

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  [ผ่าน] {label}")
    else:
        print(f"  [ไม่ผ่าน] {label}" + (f" — {detail}" if detail else ""))
        FAILURES.append(label)


def fake_request(ip: str) -> SimpleNamespace:
    """คำขอจำลองเท่าที่ _client_ip ใช้ — header ว่าง แล้วอ่าน IP จาก client"""
    return SimpleNamespace(headers={}, client=SimpleNamespace(host=ip))


# ---------------------------------------------------------------------
# 1. ชื่อเหตุการณ์
# ---------------------------------------------------------------------
def test_event_names() -> None:
    print("\nชื่อเหตุการณ์ทั้งสี่")
    check("ช่วยได้ + อ้างเอกสาร", site.feedback_event(True, True) == "feedback:up_cited")
    check("ช่วยได้ + ไม่อ้างเอกสาร", site.feedback_event(True, False) == "feedback:up_uncited")
    check("ไม่ช่วย + อ้างเอกสาร", site.feedback_event(False, True) == "feedback:down_cited")
    check("ไม่ช่วย + ไม่อ้างเอกสาร", site.feedback_event(False, False) == "feedback:down_uncited")

    names = set(site._FEEDBACK_EVENTS.values())
    check("เป็นชุดปิดสี่ค่า ไม่มีค่าจากผู้ใช้ปนในชื่อ", len(names) == 4, f"ได้ {names}")
    check(
        "ทุกชื่อขึ้นต้นด้วย feedback: เพื่อให้กรองออกจากเหตุการณ์ของโมเดลได้",
        all(n.startswith("feedback:") for n in names),
    )
    check(
        "ชื่อไม่ยาวเกินเพดานของตัวนับ",
        all(len(n) <= 60 for n in names),
        "ตัวนับตัดชื่อที่ยาวเกิน 60 ตัวอักษร ทำให้คีย์ชนกันได้",
    )


# ---------------------------------------------------------------------
# 2. สิ่งที่ถูกบันทึก
# ---------------------------------------------------------------------
def test_records_only_the_event() -> None:
    print("\nสิ่งที่เส้นทางบันทึก")
    recorded: list[str] = []
    original = site.llm_usage.record
    site.llm_usage.record = recorded.append
    try:
        payload = site.AnswerFeedbackIn(helpful=False, cited=True)
        response = site.record_answer_feedback(payload, None)
        check("บันทึกหนึ่งครั้งต่อการกดหนึ่งครั้ง", recorded == ["feedback:down_cited"], f"ได้ {recorded}")
        check("ตอบ 204 ไม่มีเนื้อหา", response.status_code == 204)
        check("ไม่มีเนื้อหาติดกลับไป", not response.body)
    finally:
        site.llm_usage.record = original


def test_payload_drops_extra_fields() -> None:
    print("\nช่องเกินที่ส่งมาต้องไม่ถูกเก็บ")
    # ช่องคำถามมีได้ตั้งแต่ migration 013 — ใช้เฉพาะตอนกดว่าไม่ช่วย (ดู test_missed_questions.py)
    # ช่องอื่นที่ระบุตัวผู้ใช้ เช่น ip ต้องไม่มีที่เก็บในระบบเลย
    payload = site.AnswerFeedbackIn.model_validate(
        {"helpful": True, "cited": False, "question": "ค่าเทอมเท่าไหร่", "ip": "1.2.3.4"}
    )
    fields = set(payload.model_dump().keys())
    check("เหลือแค่ helpful cited reason และ question", fields == {"helpful", "cited", "reason", "question"}, f"ได้ {fields}")
    check("ไม่มีช่อง ip ติดมา", not hasattr(payload, "ip"))
    check("ไม่ส่งเหตุผลมา = ไม่มีเหตุผล", payload.reason is None, f"ได้ {payload.reason}")

    check("cited ไม่ส่งมาถือว่าไม่อ้างเอกสาร", site.AnswerFeedbackIn(helpful=True).cited is False)


# ---------------------------------------------------------------------
# 3-4. ตัวจำกัดอัตรา
# ---------------------------------------------------------------------
def test_rate_limit_is_separate_bucket() -> None:
    print("\nตัวจำกัดอัตราแยกถังจากโควตาคำถาม")
    ip = "203.0.113.77"
    deps._feedback_bucket.pop(ip, None)
    deps._ip_bucket.pop(ip, None)

    for _ in range(25):
        deps.feedback_rate_limiter(fake_request(ip))

    check("กด 25 ครั้งแล้วโควตาคำถามยังไม่ถูกใช้", len(deps._ip_bucket.get(ip, [])) == 0)
    try:
        deps.web_rate_limiter(fake_request(ip))
        check("ยังถามคำถามได้ตามปกติหลังกดให้คะแนนหลายครั้ง", True)
    except HTTPException as exc:
        check("ยังถามคำถามได้ตามปกติหลังกดให้คะแนนหลายครั้ง", False, f"ได้ {exc.status_code}")

    deps._feedback_bucket.pop(ip, None)
    deps._ip_bucket.pop(ip, None)


def test_rate_limit_blocks_flooding() -> None:
    print("\nกดถี่ผิดปกติต้องถูกปฏิเสธ")
    ip = "203.0.113.78"
    deps._feedback_bucket.pop(ip, None)

    allowed_per_minute = dict(deps._FEEDBACK_LIMITS)[60.0]
    for _ in range(allowed_per_minute):
        deps.feedback_rate_limiter(fake_request(ip))

    try:
        deps.feedback_rate_limiter(fake_request(ip))
        check(f"ครั้งที่ {allowed_per_minute + 1} ในหนึ่งนาทีต้องได้ 429", False, "ไม่ถูกปฏิเสธ")
    except HTTPException as exc:
        check(f"ครั้งที่ {allowed_per_minute + 1} ในหนึ่งนาทีต้องได้ 429", exc.status_code == 429,
              f"ได้ {exc.status_code}")

    other = "203.0.113.79"
    deps._feedback_bucket.pop(other, None)
    try:
        deps.feedback_rate_limiter(fake_request(other))
        check("IP อื่นไม่โดนผลพลอยได้", True)
    except HTTPException as exc:
        check("IP อื่นไม่โดนผลพลอยได้", False, f"ได้ {exc.status_code}")

    deps._feedback_bucket.pop(ip, None)
    deps._feedback_bucket.pop(other, None)


def test_route_is_registered() -> None:
    print("\nเส้นทางถูกประกาศไว้จริง")
    paths = {
        (route.path, tuple(sorted(route.methods)))
        for route in site.router.routes
        if hasattr(route, "methods")
    }
    check(
        "มี POST /site/answer-feedback",
        ("/site/answer-feedback", ("POST",)) in paths,
        f"ได้ {sorted(p for p, _ in paths)}",
    )


def test_reachable_through_the_app() -> None:
    """
    ยิงผ่านแอปจริงด้วย TestClient — ไม่ใช่แค่เรียกฟังก์ชันของเส้นทางตรง ๆ

    ที่ต้องมีข้อนี้เพราะการตรวจว่า "router มีเส้นทางนี้" ไม่ได้แปลว่าแอปต่อมันไว้จริง
    และที่สำคัญกว่าคือต้องเห็นว่า body ที่ผิดรูปถูกปฏิเสธ **ก่อน** ถึงตัวนับ ไม่งั้น
    ตัวเลขจะมีขยะปนโดยที่ไม่มีใครรู้
    """
    print("\nยิงผ่านแอปจริง")
    from fastapi.testclient import TestClient  # นำเข้าตรงนี้เพื่อไม่ให้ข้ออื่นต้องรอโหลดแอป

    from app.main import app
    from app.services import llm_usage

    recorded: list[str] = []
    original = llm_usage.record
    llm_usage.record = recorded.append
    try:
        client = TestClient(app)
        ok = client.post("/site/answer-feedback", json={"helpful": False, "cited": True})
        check("ตอบ 204", ok.status_code == 204, f"ได้ {ok.status_code}")
        check("บันทึกเหตุการณ์ที่ถูกต้อง", recorded == ["feedback:down_cited"], f"ได้ {recorded}")

        bad = client.post("/site/answer-feedback", json={"helpful": "ไม่ใช่บูลีน"})
        check("body ผิดรูปได้ 422", bad.status_code == 422, f"ได้ {bad.status_code}")
        check("body ผิดรูปต้องไม่ถูกนับ", recorded == ["feedback:down_cited"], f"ได้ {recorded}")
    finally:
        llm_usage.record = original


def test_reason_events() -> None:
    print("\nเหตุผลที่เลือกหลังกดว่าไม่ช่วย")
    recorded: list[str] = []
    original = site.llm_usage.record
    site.llm_usage.record = recorded.append
    try:
        site.record_answer_feedback(site.AnswerFeedbackIn(helpful=False, cited=False, reason="no_source"), None)
        check("นับเหตุผลด้วยชื่อของเราเอง", recorded == ["feedback:why_no_source"], f"ได้ {recorded}")
        check(
            "**ไม่นับยอดไม่ช่วยซ้ำ** ตอนส่งเหตุผล",
            "feedback:down_uncited" not in recorded,
            "การกดครั้งเดียวต้องนับครั้งเดียว ไม่งั้นสัดส่วนที่ช่วยได้จะต่ำกว่าความจริง",
        )

        recorded.clear()
        # ข้อความที่ผู้ใช้พิมพ์เองต้องไม่กลายเป็นชื่อเหตุการณ์ ไม่ว่าจะด้วยวิธีใด
        site.record_answer_feedback(
            site.AnswerFeedbackIn(helpful=False, cited=True, reason="ตอบผิดเรื่องค่าเทอม"), None)
        check("เหตุผลที่ไม่รู้จักไม่ถูกนับเลย", recorded == [], f"ได้ {recorded}")

        recorded.clear()
        out = site.record_answer_feedback(
            site.AnswerFeedbackIn(helpful=False, cited=True, reason="ไม่รู้จัก"), None)
        check("เหตุผลที่ไม่รู้จักยังตอบ 204 ไม่ใช่ข้อผิดพลาด", out.status_code == 204, f"ได้ {out.status_code}")

        recorded.clear()
        for reason in site._FEEDBACK_REASONS:
            site.record_answer_feedback(site.AnswerFeedbackIn(helpful=False, reason=reason), None)
        check("ครบทั้งห้าเหตุผล", len(recorded) == 5, f"ได้ {recorded}")
        check("ทุกชื่อขึ้นต้นด้วย feedback:why_", all(e.startswith("feedback:why_") for e in recorded))
        check("ชื่อไม่ยาวเกินเพดานของตัวนับ", all(len(e) <= 60 for e in recorded))
    finally:
        site.llm_usage.record = original


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _FakeDb:
    """ฐานข้อมูลจำลองเท่าที่ _rows() ใช้ — เก็บพารามิเตอร์ไว้ให้ตรวจด้วย"""

    def __init__(self, rows):
        self._rows = rows
        self.params = None

    def execute(self, _sql, params=None):
        self.params = params
        return _FakeResult(self._rows)


def test_feedback_summary() -> None:
    print("\nสรุปคะแนนสำหรับหน้าแอดมิน")
    from datetime import date

    from app.api.routes import site_admin

    rows = [
        {"day": date(2026, 11, 10), "event": "feedback:up_cited", "n": 5},
        {"day": date(2026, 11, 10), "event": "feedback:down_uncited", "n": 2},
        {"day": date(2026, 11, 9), "event": "feedback:up_uncited", "n": 1},
        {"day": date(2026, 11, 9), "event": "feedback:down_cited", "n": 2},
        # เหตุการณ์ของโมเดลที่หลุดเข้ามา ต้องถูกข้าม ไม่ใช่ทำให้ทั้งหน้าพัง
        {"day": date(2026, 11, 9), "event": "gemini_ok", "n": 99},
    ]
    db = _FakeDb(rows)
    out = site_admin.answer_feedback(days=30, _a=None, db=db)

    check("นับฝั่งช่วยได้ถูก", out["total"]["up"] == 6, f"ได้ {out['total']['up']}")
    check("นับฝั่งไม่ช่วยถูก", out["total"]["down"] == 4, f"ได้ {out['total']['down']}")
    check("เหตุการณ์ของโมเดลไม่ถูกนับปน", out["total"]["all"] == 10, f"ได้ {out['total']['all']}")
    check("สัดส่วนรวมถูก", out["total"]["helpful_rate"] == 0.6, f"ได้ {out['total']['helpful_rate']}")
    check("แยกกลุ่มมีเอกสารอ้างถูก", out["cited"] == {"up": 5, "down": 2, "helpful_rate": round(5 / 7, 4)},
          f"ได้ {out['cited']}")
    check("แยกกลุ่มไม่มีเอกสารถูก", out["uncited"] == {"up": 1, "down": 2, "helpful_rate": round(1 / 3, 4)},
          f"ได้ {out['uncited']}")

    days = [d["day"] for d in out["daily"]]
    check("รายวันเรียงใหม่ไปเก่า และเป็นข้อความ ISO", days == ["2026-11-10", "2026-11-09"], f"ได้ {days}")
    first = out["daily"][0]
    check("รวมยอดรายวันให้แล้ว", first["up"] == 5 and first["down"] == 2, f"ได้ {first}")

    expected_events = sorted(site_admin._FEEDBACK_EVENTS + site_admin._FEEDBACK_REASON_EVENTS)
    check("ส่งชื่อเหตุการณ์ทั้งยอดกดและเหตุผลเข้า query", sorted(db.params["events"]) == expected_events,
          f"ได้ {db.params}")


def test_reason_summary() -> None:
    print("\nสรุปเหตุผลสำหรับหน้าแอดมิน")
    from datetime import date

    from app.api.routes import site_admin

    rows = [
        {"day": date(2026, 11, 10), "event": "feedback:down_uncited", "n": 10},
        {"day": date(2026, 11, 10), "event": "feedback:why_no_source", "n": 3},
        {"day": date(2026, 11, 9), "event": "feedback:why_no_source", "n": 1},
        {"day": date(2026, 11, 9), "event": "feedback:why_wrong", "n": 2},
        {"day": date(2026, 11, 9), "event": "feedback:why_ที่ผู้ใช้พิมพ์เอง", "n": 5},
    ]
    out = site_admin.answer_feedback(days=30, _a=None, db=_FakeDb(rows))

    items = {i["key"]: i["n"] for i in out["reasons"]["items"]}
    check("รวมเหตุผลข้ามวันถูก", items.get("no_source") == 4, f"ได้ {items}")
    check("เหตุผลที่ไม่รู้จักไม่ถูกนับ", "ที่ผู้ใช้พิมพ์เอง" not in items, f"ได้ {items}")
    check("จำนวนครั้งที่เลือกเหตุผลคือผลรวมของเหตุผลเท่านั้น", out["reasons"]["answered"] == 6,
          f"ได้ {out['reasons']['answered']}")
    check("เรียงจากมากไปน้อย", [i["key"] for i in out["reasons"]["items"]][:2] == ["no_source", "wrong"],
          f"ได้ {out['reasons']['items']}")
    check("เหตุผลที่ยังไม่มีใครเลือกยังอยู่ในรายการด้วยค่า 0", items.get("unclear") == 0, f"ได้ {items}")

    # ข้อสำคัญ: เหตุผลต้องไม่ไปโผล่ในยอดกดและตารางรายวัน
    check("ยอดไม่ช่วยไม่ถูกบวกด้วยเหตุผล", out["total"]["down"] == 10, f"ได้ {out['total']}")
    check("ตารางรายวันมีเฉพาะวันที่มีการกด", [d["day"] for d in out["daily"]] == ["2026-11-10"],
          f"ได้ {out['daily']}")


def test_feedback_summary_edges() -> None:
    print("\nกรณีไม่มีข้อมูลและช่วงเวลาที่ผิดปกติ")
    from app.api.routes import site_admin

    empty = site_admin.answer_feedback(days=30, _a=None, db=_FakeDb([]))
    check("ไม่มีใครกด -> สัดส่วนเป็น null ไม่ใช่ 0", empty["total"]["helpful_rate"] is None,
          f"ได้ {empty['total']['helpful_rate']}")
    check("ไม่มีใครกด -> รายวันว่าง", empty["daily"] == [])
    check("กลุ่มย่อยก็เป็น null เช่นกัน", empty["cited"]["helpful_rate"] is None)

    db = _FakeDb([])
    site_admin.answer_feedback(days=0, _a=None, db=db)
    check("days=0 ถูกดันขึ้นเป็นอย่างน้อย 1 วัน", db.params["days"] == 1, f"ได้ {db.params}")

    db2 = _FakeDb([])
    out = site_admin.answer_feedback(days=9999, _a=None, db=db2)
    check("days ที่ใหญ่เกินถูกจำกัดที่ 365", db2.params["days"] == 365 and out["days"] == 365,
          f"ได้ {db2.params}")


def main() -> int:
    print("=" * 70)
    print("ปุ่มให้คะแนนคำตอบของหน้าแชต")
    print("=" * 70)
    for fn in (
        test_event_names,
        test_records_only_the_event,
        test_reason_events,
        test_payload_drops_extra_fields,
        test_rate_limit_is_separate_bucket,
        test_rate_limit_blocks_flooding,
        test_route_is_registered,
        test_reachable_through_the_app,
        test_feedback_summary,
        test_reason_summary,
        test_feedback_summary_edges,
    ):
        try:
            fn()
        except Exception:
            FAILURES.append(fn.__name__)
            traceback.print_exc()

    print("\n" + "=" * 70)
    print(f"ตรวจ {CHECKS} ข้อ · ไม่ผ่าน {len(FAILURES)} ข้อ")
    if FAILURES:
        for name in FAILURES:
            print(f"  - {name}")
        return 1
    print("ผ่านทั้งหมด")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
