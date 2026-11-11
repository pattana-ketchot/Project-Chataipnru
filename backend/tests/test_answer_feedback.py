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
    # ถ้าฝั่งหน้าเว็บเผลอส่งคำถามมาด้วย ต้องไม่มีที่เก็บมันในระบบเลย
    payload = site.AnswerFeedbackIn.model_validate(
        {"helpful": True, "cited": False, "question": "ค่าเทอมเท่าไหร่", "ip": "1.2.3.4"}
    )
    fields = set(payload.model_dump().keys())
    check("เหลือแค่ helpful กับ cited", fields == {"helpful", "cited"}, f"ได้ {fields}")
    check("ไม่มีช่องคำถามติดมา", not hasattr(payload, "question"))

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


def main() -> int:
    print("=" * 70)
    print("ปุ่มให้คะแนนคำตอบของหน้าแชต")
    print("=" * 70)
    for fn in (
        test_event_names,
        test_records_only_the_event,
        test_payload_drops_extra_fields,
        test_rate_limit_is_separate_bucket,
        test_rate_limit_blocks_flooding,
        test_route_is_registered,
        test_reachable_through_the_app,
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
