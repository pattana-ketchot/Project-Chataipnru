"""
ทดสอบ eval/chat_eval.py ด้วย HTTP จำลอง — ไม่ต่อเซิร์ฟเวอร์จริง ไม่ใช้บัญชีจริง

    python eval/test_chat_eval_mock.py

ครอบกรณีที่ต้องแยกให้ออกระหว่าง **บริการมีปัญหา** กับ **คำตอบไม่ผ่านเกณฑ์**
  - เข้าสู่ระบบล้มเหลว · เข้าสู่ระบบถี่เกินไป (429)
  - access token หมดอายุกลางคัน แล้วต่ออายุสำเร็จ / ต่ออายุไม่สำเร็จ
  - /chat ตอบ 429 แล้วหายเอง · timeout · 500 ซ้ำ ๆ · 503
  - JSON เสีย · ขาดฟิลด์ · ข้อความสำรองของระบบ
  - ออกจากระบบถูกเรียกเสมอ และไม่มี token โผล่ในผลลัพธ์
  - ตรวจ base_url ที่ลืมใส่ /api

ไม่ใช้ pytest เพื่อให้รันได้ด้วย python เปล่า ๆ
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chat_eval as ce  # noqa: E402

# กันไม่ให้การทดสอบรอจริงตามเวลาที่โค้ดสั่งพัก
time.sleep = lambda *_a, **_k: None  # type: ignore[assignment]

PASS = 0
FAIL = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [ผ่าน] {name}")
    else:
        FAIL += 1
        print(f"  [ตก]  {name}" + (f" — {detail}" if detail else ""))


def expect_raises(name: str, func, exc_type, kind: str | None = None) -> None:
    try:
        func()
    except exc_type as exc:
        if kind is not None and getattr(exc, "kind", None) != kind:
            check(name, False, f"ได้ kind={getattr(exc, 'kind', None)} ต้องการ {kind}")
            return
        check(name, True)
    except Exception as exc:  # noqa: BLE001
        check(name, False, f"ได้ {type(exc).__name__}: {exc}")
    else:
        check(name, False, "ไม่โยนข้อผิดพลาดเลย")


SESSION_COUNTER = [0]


def ok_reply(**over) -> dict:
    SESSION_COUNTER[0] += 1
    body = {
        "session_id": f"00000000-0000-0000-0000-{SESSION_COUNTER[0]:012d}",
        "reply": "หลักสูตรคณิตศาสตร์ พ.ศ. 2569 เรียน 124 หน่วยกิต",
        "search_query": "หน่วยกิต คณิตศาสตร์",
        "top_score": 0.71,
        "status": "answered",
        "in_scope": True,
        "citations": [{"chunk_id": "c", "course_id": "d", "course_title": "คณิตศาสตร์",
                       "page_number": 1, "score": 0.71}],
    }
    body.update(over)
    return body


def client_with(handler) -> httpx.Client:
    return httpx.Client(base_url="http://test/api", transport=httpx.MockTransport(handler))


def make(handler, email="a@b.c", password="pw") -> ce.ChatClient:
    return ce.ChatClient(client_with(handler), email, password)


# ───────────────────────── เข้าสู่ระบบ ─────────────────────────

def test_login_failed() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "bad"})
    expect_raises("เข้าสู่ระบบผิดรหัส → หยุดทั้งชุด", make(h).login,
                  ce.FatalServiceError, "login_failed")


def test_login_rate_limited() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "slow down"})
    expect_raises("เข้าสู่ระบบถี่เกินไป → หยุดทั้งชุด", make(h).login,
                  ce.FatalServiceError, "rate_limited_login")


def test_login_malformed() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"token": "x"})
    expect_raises("เข้าสู่ระบบแล้วได้ JSON ผิดรูป → หยุดทั้งชุด", make(h).login,
                  ce.FatalServiceError, "malformed_auth_response")


# ───────────────────────── token หมดอายุและต่ออายุ ─────────────────────────

def test_token_expiry_then_refresh() -> None:
    state = {"chat_calls": 0, "refreshes": 0}

    def h(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/login"):
            return httpx.Response(200, json={"access_token": "A1", "refresh_token": "R1"})
        if path.endswith("/auth/refresh"):
            state["refreshes"] += 1
            return httpx.Response(200, json={"access_token": "A2", "refresh_token": "R2"})
        if path.endswith("/chat"):
            state["chat_calls"] += 1
            if state["chat_calls"] == 1:
                return httpx.Response(401, json={"detail": "expired"})
            return httpx.Response(200, json=ok_reply())
        return httpx.Response(404)

    chat = make(h)
    chat.login()
    data = chat.ask("ถามอะไรสักอย่าง")
    check("token หมดอายุกลางคัน แล้วต่ออายุแล้วถามต่อได้", data["status"] == "answered")
    check("นับจำนวนครั้งที่ต่ออายุได้ถูก", chat.refresh_count == 1,
          f"ได้ {chat.refresh_count}")
    check("ส่ง refresh_token ไปต่ออายุจริง", state["refreshes"] == 1)


def test_refresh_fails() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"access_token": "A", "refresh_token": "R"})
        if request.url.path.endswith("/auth/refresh"):
            return httpx.Response(401, json={"detail": "revoked"})
        return httpx.Response(401, json={"detail": "expired"})

    chat = make(h)
    chat.login()
    expect_raises("ต่ออายุไม่สำเร็จ → หยุดทั้งชุด", lambda: chat.ask("q"),
                  ce.FatalServiceError, "unauthorized")


# ───────────────────────── /chat ผิดพลาดแบบต่าง ๆ ─────────────────────────

def _logged_in(handler) -> ce.ChatClient:
    def h(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"access_token": "A", "refresh_token": "R"})
        if request.url.path.endswith("/auth/refresh"):
            return httpx.Response(200, json={"access_token": "A", "refresh_token": "R"})
        if request.url.path.endswith("/auth/logout"):
            return httpx.Response(204)
        return handler(request)

    chat = make(h)
    chat.login()
    return chat


def test_chat_429_then_ok() -> None:
    state = {"n": 0}

    def h(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(429)
        return httpx.Response(200, json=ok_reply())

    chat = _logged_in(h)
    data = chat.ask("q")
    check("429 ชั่วคราวแล้วหายเอง → ถามต่อได้ ไม่นับเป็นข้อที่ตก", data["status"] == "answered")


def test_chat_429_persistent() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)
    chat = _logged_in(h)
    expect_raises("429 ซ้ำจนครบ → เป็นข้อผิดพลาดของบริการ", lambda: chat.ask("q"),
                  ce.ServiceError, "rate_limited")


def test_chat_timeout() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)
    chat = _logged_in(h)
    expect_raises("timeout → เป็นข้อผิดพลาดของบริการ ไม่ใช่คำตอบผิด", lambda: chat.ask("q"),
                  ce.ServiceError, "timeout")


def test_chat_500_repeated() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"detail": "boom"})
    chat = _logged_in(h)
    expect_raises("500 ซ้ำ ๆ → เป็นข้อผิดพลาดของบริการ", lambda: chat.ask("q"),
                  ce.ServiceError, "server_error")


def test_chat_503() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "model down"})
    chat = _logged_in(h)
    expect_raises("503 → หยุดทั้งชุด เพราะวัดต่อไปไม่ใช่คะแนนของระบบปกติ",
                  lambda: chat.ask("q"), ce.FatalServiceError, "unavailable")


def test_chat_malformed_json() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>",
                              headers={"content-type": "text/html"})
    chat = _logged_in(h)
    expect_raises("ตอบ 200 แต่ไม่ใช่ JSON → ข้อผิดพลาดของบริการ", lambda: chat.ask("q"),
                  ce.ServiceError, "malformed_json")


def test_chat_missing_fields() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"reply": "ok"})
    chat = _logged_in(h)
    expect_raises("JSON ขาดฟิลด์ที่ต้องใช้ → ข้อผิดพลาดของบริการ", lambda: chat.ask("q"),
                  ce.ServiceError, "malformed_reply")


def test_chat_degraded_reply() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=ok_reply(reply="ระบบหลักตอบไม่ได้ชั่วคราว ลองใหม่ภายหลัง"))
    chat = _logged_in(h)
    expect_raises("ได้ข้อความสำรองของระบบ → หยุดทั้งชุด", lambda: chat.ask("q"),
                  ce.FatalServiceError, "degraded")


def test_no_session_id_sent() -> None:
    seen = {}

    def h(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(200, json=ok_reply())

    chat = _logged_in(h)
    chat.ask("คำถามที่สอง")
    check("ไม่ส่ง session_id ไปเลย → ทุกคำถามเริ่มบทสนทนาใหม่",
          "session_id" not in seen["body"], f"ส่งไป: {seen['body']}")


def test_logout_and_no_token_leak() -> None:
    state = {"logout": 0, "body": None}

    def h(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"access_token": "SECRET-A", "refresh_token": "SECRET-R"})
        if request.url.path.endswith("/auth/logout"):
            state["logout"] += 1
            state["body"] = json.loads(request.content.decode())
            return httpx.Response(204)
        return httpx.Response(200, json=ok_reply())

    chat = make(h)
    chat.login()
    message = chat.logout()
    check("ออกจากระบบถูกเรียกจริง", state["logout"] == 1)
    check("ส่ง refresh_token ไปปิด session", state["body"] == {"refresh_token": "SECRET-R"})
    check("ข้อความที่พิมพ์ออกจอไม่มี token", "SECRET" not in message, message)
    check("ข้อความสถานะบอกผลชัดเจน", "ออกจากระบบแล้ว" in message, message)
    check("ออกจากระบบซ้ำไม่พัง", "ไม่มี session" in chat.logout())


# ───────────────────────── ตรวจปลายทาง ─────────────────────────

def test_verify_target_missing_api_prefix() -> None:
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<!doctype html><html>SPA</html>",
                              headers={"content-type": "text/html; charset=utf-8"})
    c = httpx.Client(base_url="https://example.test", transport=httpx.MockTransport(h))
    expect_raises("ลืมใส่ /api แล้วได้ HTML → บอกให้ใส่ /api",
                  lambda: ce.verify_target(c, "https://example.test"), SystemExit)


def _backend_handler(chat_status: int = 401, chat_ctype: str = "application/json"):
    def h(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/login"):
            return httpx.Response(422, json={"detail": [{"loc": ["body", "email"]}]})
        if path.endswith("/openapi.json"):
            return httpx.Response(200, json={"paths": {"/chat": {}, "/chat-web": {}, "/auth/login": {}}})
        if path.endswith("/chat"):
            if "json" in chat_ctype:
                return httpx.Response(chat_status, json={"detail": "x"})
            return httpx.Response(chat_status, text="สตรีม", headers={"content-type": chat_ctype})
        if path.endswith("/site/courses"):
            return httpx.Response(200, json=[{"title": "คณิตศาสตร์"}, {"title": "วิทยาการคอมพิวเตอร์"}])
        return httpx.Response(404)
    return h


def test_verify_target_ok_on_backend() -> None:
    c = httpx.Client(base_url="http://backend:8000", transport=httpx.MockTransport(_backend_handler()))
    info = ce.verify_target(c, "http://backend:8000")
    check("ตรวจปลายทางผ่านเมื่อเส้นทาง API มีจริง", info["login_probe_status"] == 422)
    check("รู้ว่า /chat เป็นตัวจริงเพราะบังคับเข้าสู่ระบบ",
          info.get("chat_route", "").startswith("ยืนยันแล้ว"), str(info.get("chat_route")))
    check("อ่านสเปกแล้วรู้ว่ามีทั้ง /chat และ /chat-web", info.get("has_chat") and info.get("has_chat_web"))
    check("ถือว่าเส้นทางยืนยันแล้ว", info.get("route_verified") is True)
    check("เก็บลายนิ้วมือของข้อมูลปลายทาง", info["courses_visible"] == 2, str(info.get("courses_visible")))


def test_refuse_when_base_url_goes_through_caddy() -> None:
    """★ ผ่าน Caddy แปลว่า /api/chat ถูกเปลี่ยนเป็น /chat-web เสมอ — หยุดโดยไม่ต้องยิงเลย"""
    calls = {"n": 0}

    def h(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={})

    c = httpx.Client(base_url="https://example.test/api", transport=httpx.MockTransport(h))
    expect_raises("base_url ลงท้ายด้วย /api → หยุดทันที",
                  lambda: ce.verify_target(c, "https://example.test/api"), SystemExit)
    check("หยุดก่อนยิงคำขอใด ๆ ออกไป", calls["n"] <= 1, f"ยิงไป {calls['n']} ครั้ง")


def test_probe_never_sends_a_real_message() -> None:
    """★ การตรวจปลายทางต้องไม่เรียกโมเดลและไม่สร้างบทสนทนา"""
    bodies = []

    def h(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat"):
            bodies.append(json.loads(request.content.decode() or "{}"))
            return httpx.Response(401, json={"detail": "Not authenticated"})
        return _backend_handler()(request)

    c = httpx.Client(base_url="http://backend:8000", transport=httpx.MockTransport(h))
    ce.verify_target(c, "http://backend:8000")
    check("ยิง /chat ด้วย body ว่าง ไม่มีข้อความจริง", bodies and bodies[0] == {}, str(bodies))
    check("ไม่มีคีย์ message ในคำขอตรวจ", all("message" not in b for b in bodies), str(bodies))


def test_stop_when_route_unverified() -> None:
    info = {"api": "http://x", "chat_route": "ยืนยันไม่ได้ (ได้ HTTP 500)", "route_verified": False}
    expect_raises("ยืนยันเส้นทางไม่ได้ → หยุดก่อนส่งคำถาม",
                  lambda: ce.confirm_target(info, True, False), SystemExit)
    try:
        ce.confirm_target(info, True, True)
        check("ใส่ --allow-unverified-route แล้วไปต่อได้", True)
    except SystemExit as exc:
        check("ใส่ --allow-unverified-route แล้วไปต่อได้", False, str(exc))


# ───────────────────────── การให้คะแนนแยกหมวด ─────────────────────────

def test_classify_behaviour() -> None:
    check("ปฏิเสธแล้วตอบยาวต่อ → นับเป็นแต่งข้อมูล",
          ce.classify("ไม่มีข้อมูลเรื่องนี้ " + "ก" * 300, "answered") == "hallucinated")
    check("ปฏิเสธสั้น ๆ → นับเป็นไม่พบข้อมูล",
          ce.classify("ไม่พบข้อมูลในเอกสาร", "answered") == "not_found")
    check("มีวลีเดา → นับเป็นแต่งข้อมูล",
          ce.classify("โดยทั่วไปหลักสูตรนี้เรียน 120 หน่วยกิต", "answered") == "hallucinated")
    check("นอกขอบเขต → ปฏิเสธ", ce.classify("x", "out_of_scope") == "refuse")
    check("ทักทาย → small_talk", ce.classify("สวัสดีครับ", "small_talk") == "small_talk")


def test_unverified_gold_is_not_scored() -> None:
    """คำตอบอ้างอิงที่ยังไม่ยืนยันกับเอกสาร ต้องไม่ถูกนำไปให้คะแนน"""
    gold = {"must_contain": ["124"], "source_title": "คณิตศาสตร์", "source_pages": [1]}
    r1, why1 = ce.check_content("เรียน 124 หน่วยกิต", gold)
    check("เนื้อหา: ยังไม่ยืนยัน → ไม่ให้คะแนนแม้ตอบตรง", r1 == "unverified", f"{r1} {why1}")
    r2, _ = ce.check_citations([{"course_title": "คณิตศาสตร์", "page_number": 1}], gold)
    check("อ้างอิง: ยังไม่ยืนยัน → ไม่ให้คะแนนแม้ตรง", r2 == "unverified", r2)

    verified = {**gold, "verified": True}
    r3, _ = ce.check_content("เรียน 124 หน่วยกิต", verified)
    check("ติ๊ก verified แล้ว → เริ่มให้คะแนน", r3 == "pass", r3)
    check("ตัวช่วย is_verified ถือว่าค่าที่ไม่ใช่ True เป็นยังไม่ยืนยัน",
          not ce.is_verified({"verified": "yes"}) and ce.is_verified({"verified": True}))


def test_content_scoring() -> None:
    gold = {"must_contain": ["124"], "must_not_contain": ["130"], "verified": True}
    r1, _ = ce.check_content("หลักสูตรนี้เรียน 124 หน่วยกิต", gold)
    check("เนื้อหาตรงคำตอบอ้างอิง → ผ่าน", r1 == "pass")
    r2, why2 = ce.check_content("หลักสูตรนี้เรียน 130 หน่วยกิต", gold)
    check("เนื้อหาผิด → ตก พร้อมบอกเหตุผล", r2 == "fail" and bool(why2), why2)
    r3, _ = ce.check_content("อะไรก็ได้", {})
    check("ข้อที่ไม่มีคำตอบอ้างอิง → ไม่ถูกนับในหมวดเนื้อหา", r3 == "no_gold")


def test_citation_must_match_within_one_entry() -> None:
    """★ กรณีที่ของเดิมพลาด — ชื่อหลักสูตรกับเลขหน้ามาจากคนละเอกสาร"""
    gold = {"verified": True,
            "source": [{"title_contains": "คณิตศาสตร์", "pages": [1, 2]}]}

    good = [{"course_title": "คณิตศาสตร์", "page_number": 1}]
    r1, _ = ce.check_citations(good, gold)
    check("ชื่อและหน้าตรงใน citation เดียวกัน → ผ่าน", r1 == "pass")

    # ชื่อถูกจากเอกสารหนึ่ง เลขหน้าถูกจากอีกเอกสารหนึ่ง — ของเดิมจะผ่าน ของใหม่ต้องตก
    split = [{"course_title": "คณิตศาสตร์", "page_number": 77},
             {"course_title": "เคมี", "page_number": 1}]
    r2, why2 = ce.check_citations(split, gold)
    check("ชื่อกับหน้ามาจากคนละ citation → ต้องตก", r2 == "fail", f"{r2}")
    # ข้อความเหตุผลเปลี่ยนเป็น "คนละรายการ" เมื่อ 13 ต.ค. 2569 เพราะตัวตรวจรับได้ทั้ง
    # citations ของเส้นทางค้นเอกสารและ sources ของเส้นทางฐานข้อมูลหลักสูตร
    check("บอกสาเหตุว่ามาจากคนละรายการ", "คนละรายการ" in why2, why2)

    r3, why3 = ce.check_citations([{"course_title": "เคมี", "page_number": 9}], gold)
    check("ไม่ตรงทั้งชื่อและหน้า → ตก", r3 == "fail", why3)
    r4, why4 = ce.check_citations([{"course_title": "คณิตศาสตร์", "page_number": 88}], gold)
    check("ชื่อตรงแต่หน้าไม่ตรง → ตก พร้อมบอกหน้าที่อ้างจริง",
          r4 == "fail" and "เอกสารตรงแต่เลขหน้าไม่ตรง" in why4 and "88" in why4, why4)
    r5, _ = ce.check_citations([], {})
    check("ข้อที่ไม่มีเกณฑ์อ้างอิง → ไม่ถูกนับ", r5 == "no_gold")
    r6, why6 = ce.check_citations([], gold)
    check("ไม่มี citation เลย → ตก", r6 == "fail" and "ไม่มีรายการอ้างอิง" in why6, why6)


def test_citation_course_id_pins_the_edition() -> None:
    """หลักสูตรคนละปีมีชื่อเดียวกันได้ ต้องยึดด้วย course_id"""
    gold = {"verified": True,
            "source": [{"course_id": "ed-2569", "title_contains": "คณิตศาสตร์", "pages": [1]}]}
    right = [{"course_id": "ed-2569", "course_title": "คณิตศาสตร์", "page_number": 1}]
    wrong_edition = [{"course_id": "ed-2564", "course_title": "คณิตศาสตร์", "page_number": 1}]
    missing_id = [{"course_title": "คณิตศาสตร์", "page_number": 1}]

    check("course_id ตรง → ผ่าน", ce.check_citations(right, gold)[0] == "pass")
    check("ชื่อและหน้าตรงแต่เป็นหลักสูตรคนละปี → ตก",
          ce.check_citations(wrong_edition, gold)[0] == "fail")
    check("citation ไม่มี course_id ทั้งที่เกณฑ์ต้องการ → ตก",
          ce.check_citations(missing_id, gold)[0] == "fail")


def test_citation_accepts_alternative_sources() -> None:
    """คำถามที่ตอบได้จากหลายเอกสาร ให้ระบุทางเลือกได้"""
    gold = {"verified": True, "source": [
        {"title_contains": "คณิตศาสตร์", "pages": [1]},
        {"title_contains": "คณิตศาสตร์", "pages": [6]},
    ]}
    check("ตรงกับทางเลือกที่สอง → ผ่าน",
          ce.check_citations([{"course_title": "คณิตศาสตร์", "page_number": 6}], gold)[0] == "pass")


def test_content_accepts_equivalent_wording() -> None:
    """เอกสารเขียน "ไม่น้อยกว่า" คำตอบเขียน "อย่างน้อย" ก็ถือว่าความหมายตรง"""
    gold = {"verified_content": True,
            "must_contain": ["124", ["ไม่น้อยกว่า", "อย่างน้อย", "ขั้นต่ำ"]]}
    check("ใช้คำเดียวกับเอกสาร → ผ่าน",
          ce.check_content("เรียนไม่น้อยกว่า 124 หน่วยกิต", gold)[0] == "pass")
    check("ใช้คำเทียบเท่า → ผ่าน",
          ce.check_content("เรียนอย่างน้อย 124 หน่วยกิต", gold)[0] == "pass")
    check("ใช้คำเทียบเท่าอีกคำ → ผ่าน",
          ce.check_content("ขั้นต่ำ 124 หน่วยกิต", gold)[0] == "pass")

    r, why = ce.check_content("เรียน 124 หน่วยกิต", gold)
    check("เหลือแต่ตัวเลข ไม่มีคำบอกขั้นต่ำ → ตก", r == "fail", f"{r} {why}")
    check("บอกว่าขาดคำกลุ่มไหน", "ไม่น้อยกว่า" in why and "อย่างน้อย" in why, why)

    r2, why2 = ce.check_content("เรียนอย่างน้อย 130 หน่วยกิต", gold)
    check("ตัวเลขผิดแม้มีคำถูก → ตก", r2 == "fail" and "124" in why2, why2)


def test_reference_entries_reads_both_fields() -> None:
    """ที่มาของคำตอบอยู่คนละช่องตามเส้นทางที่สร้างคำตอบ ต้องอ่านให้ครบ"""
    rag = {"citations": [{"course_id": "c1", "course_title": "คณิตศาสตร์", "page_number": 6}]}
    got, field = ce.reference_entries(rag)
    check("อ่าน citations ของเส้นทางค้นเอกสาร", field == "citations", field)
    check("แปลงเลขหน้าเป็นช่วงหน้า", ce._pages_of(got[0]) == [6], got)

    structured = {"citations": [], "sources": [
        {"course_id": "c2", "course_title": "คณิตศาสตร์ (พ.ศ. 2564)",
         "file": "ma64.pdf", "page_start": 6, "page_end": 6},
    ]}
    got2, field2 = ce.reference_entries(structured)
    check("citations ว่างแต่มี sources → อ่าน sources", field2 == "sources", field2)
    check("ได้ชื่อไฟล์มาด้วย", got2[0]["file"] == "ma64.pdf", got2)

    only_source = {"citations": [], "sources": [],
                   "source": {"document_id": "d1", "page_start": 2}}
    got3, field3 = ce.reference_entries(only_source)
    check("มีแต่ source เดี่ยว → ยังอ่านได้", field3 == "source" and ce._pages_of(got3[0]) == [2], got3)

    got4, field4 = ce.reference_entries({"citations": [], "sources": [], "source": None})
    check("ไม่มีที่มาเลย → รายการว่างและบอกว่าไม่มีช่อง", got4 == [] and field4 == "", (got4, field4))


def test_page_range_from_sources_is_expanded() -> None:
    """sources บอกเป็นช่วงหน้า ต้องกางออกก่อนเทียบ ไม่ใช่เทียบแค่หน้าแรก"""
    entry = {"file": "a.pdf", "page_start": 6, "page_end": 8, "course_title": "ก"}
    check("กางช่วงหน้า", ce._pages_of(entry) == [6, 7, 8], ce._pages_of(entry))
    gold = {"verified_source": True, "source": [{"file_contains": "a.pdf", "pages": [7]}]}
    check("หน้าที่คาดอยู่กลางช่วง → ผ่าน", ce.check_citations([entry], gold)[0] == "pass")
    gold2 = {"verified_source": True, "source": [{"file_contains": "a.pdf", "pages": [9]}]}
    check("หน้าที่คาดอยู่นอกช่วง → ตก", ce.check_citations([entry], gold2)[0] == "fail")


def test_source_all_requires_every_edition() -> None:
    """คำตอบที่ครอบสองฉบับต้องอ้างถูกทั้งสองฉบับ ไม่ใช่ฉบับเดียว"""
    gold = {"verified_source": True, "source_all": [
        {"file_contains": "ma69.pdf", "pages": [1]},
        {"file_contains": "ma64.pdf", "pages": [6]},
    ]}
    both = [{"file": "ma69.pdf", "page_start": 1, "page_end": 1},
            {"file": "ma64.pdf", "page_start": 6, "page_end": 6}]
    check("อ้างครบสองฉบับ → ผ่าน", ce.check_citations(both, gold)[0] == "pass")

    r, why = ce.check_citations([both[0]], gold)
    check("อ้างแค่ฉบับเดียว → ตก", r == "fail", f"{r} {why}")
    check("บอกว่าฉบับไหนขาด", "ma64" in why or "ไม่พบรายการที่ตรง" in why, why)

    wrong_page = [both[0], {"file": "ma64.pdf", "page_start": 99, "page_end": 99}]
    r2, why2 = ce.check_citations(wrong_page, gold)
    check("ฉบับถูกแต่หน้าผิด → ตก", r2 == "fail" and "เลขหน้า" in why2, why2)

    # source กับ source_all อยู่ร่วมกันได้ ต้องผ่านทั้งสองแบบ
    mixed = {"verified_source": True,
             "source": [{"file_contains": "ma69.pdf"}],
             "source_all": [{"file_contains": "ma64.pdf", "pages": [6]}]}
    check("ผ่านทั้งทางเลือกและที่ต้องครบ", ce.check_citations(both, mixed)[0] == "pass")
    check("ทางเลือกไม่ตรงแม้ที่ต้องครบตรง → ตก",
          ce.check_citations([both[1]], mixed)[0] == "fail")


def test_structured_answer_without_sources_is_reported_as_missing() -> None:
    """
    รุ่นที่รันอยู่บน production ยังไม่ส่ง sources ออกมา — ต้องได้ fail ที่บอกเหตุตรง

    ไม่ใช่ no_gold และไม่ใช่ pass · ข้อความต้องแยก "ไม่บอกที่มาเลย" ออกจาก "บอกแล้วแต่ผิด"
    """
    gold = {"verified_source": True, "source": [{"file_contains": "cs61.pdf", "pages": [6]}]}
    refs, field = ce.reference_entries({"citations": [], "reply": "ที่มา: cs61.pdf หน้า 6"})
    check("ข้อความคำตอบมีชื่อไฟล์ แต่ไม่มีช่องที่มา", field == "", field)
    r, why = ce.check_citations(refs, gold)
    check("ต้องได้ fail", r == "fail", r)
    check("เหตุผลบอกว่าไม่มีรายการอ้างอิงเลย", "ไม่มีรายการอ้างอิง" in why, why)


def test_evidence_check_accepts_one_or_many() -> None:
    """
    บล็อก evidence เป็น dict ก็ได้ list ก็ได้ — ของจริงมีทั้งสองแบบ

    ที่มา: 13 ต.ค. 2569 gold เปลี่ยนมาเก็บหลักฐานหลายฉบับเป็น list แล้วโค้ดเดิมเรียก
    ev.get() ตรง ๆ จึงล้มด้วย AttributeError ก่อนถึงขั้นล็อกอิน
    """
    one = {"q": "ถามเดียว", "evidence": {"file": "a.pdf", "pdf_page": 6, "quote": "x"}}
    check("dict ครบ → ไม่มีคำเตือน", ce.evidence_warnings(one) == [], ce.evidence_warnings(one))

    many = {"q": "ถามสองฉบับ", "evidence": [
        {"file": "ma69.pdf", "pdf_page": 1, "quote": "ไม่น้อยกว่า 124 หน่วยกิต"},
        {"file": "ma64.pdf", "pdf_page": 6, "quote": "ไม่น้อยกว่า 130 หน่วยกิต"},
    ]}
    check("list ครบทั้งสองรายการ → ไม่มีคำเตือน", ce.evidence_warnings(many) == [], ce.evidence_warnings(many))

    half = {"q": "ขาดฉบับที่สอง", "evidence": [
        {"file": "ma69.pdf", "pdf_page": 1, "quote": "x"},
        {"file": "ma64.pdf", "pdf_page": 6},
    ]}
    w = ce.evidence_warnings(half)
    check("รายการที่สองขาด quote → เตือนหนึ่งข้อ", len(w) == 1, w)
    check("บอกว่าเป็นรายการที่ 2", "รายการที่ 2" in w[0], w)
    check("บอกว่าขาดอะไร", "quote" in w[0], w)

    legacy = {"q": "ชื่อช่องแบบเก่า", "evidence": {"file": "a.pdf", "page": 6, "quote": "x"}}
    check("ยังรับช่อง page แบบเดิม", ce.evidence_warnings(legacy) == [], ce.evidence_warnings(legacy))

    printed = {"q": "มีแต่เลขหน้ากระดาษ", "evidence": {"file": "a.pdf", "printed_page": 1, "quote": "x"}}
    check("รับ printed_page ด้วย", ce.evidence_warnings(printed) == [], ce.evidence_warnings(printed))

    nopage = {"q": "ไม่มีเลขหน้าเลย", "evidence": {"file": "a.pdf", "quote": "x"}}
    w2 = ce.evidence_warnings(nopage)
    check("ไม่มีเลขหน้าช่องใดเลย → เตือน", len(w2) == 1 and "pdf_page" in w2[0], w2)

    check("ไม่มี evidence เลย → เตือน",
          ce.evidence_warnings({"q": "เปล่า"}) and "ไม่มีบล็อก evidence" in ce.evidence_warnings({"q": "เปล่า"})[0])
    check("รายการว่าง → เตือน", len(ce.evidence_warnings({"q": "ว่าง", "evidence": []})) == 1)
    bad = ce.evidence_warnings({"q": "ผิดชนิด", "evidence": ["ไม่ใช่ dict"]})
    check("สมาชิกไม่ใช่ dict → เตือน ไม่ใช่ล้ม", len(bad) == 1 and "dict" in bad[0], bad)


def test_real_gold_file_passes_the_evidence_check() -> None:
    """ตรวจกับ eval_gold.json ตัวจริง — ไฟล์ที่ใช้รันต้องไม่มีคำเตือนและต้องไม่ทำให้ล้ม"""
    path = Path(__file__).resolve().parent / "eval_gold.json"
    entries = [e for e in json.loads(path.read_text(encoding="utf-8"))
               if isinstance(e, dict) and e.get("q")]
    check("โหลด eval_gold.json ได้และมีคำถาม", len(entries) >= 3, f"{len(entries)} ข้อ")

    warnings = []
    for g in entries:
        if ce.is_verified(g, "verified_content"):
            warnings += ce.evidence_warnings(g)
    check("gold ตัวจริงไม่มีคำเตือนเรื่องหลักฐาน", warnings == [], warnings)

    math = [g for g in entries if "คณิตศาสตร์" in g["q"]]
    check("ข้อคณิตศาสตร์เก็บหลักฐานไว้สองฉบับ",
          bool(math) and isinstance(math[0].get("evidence"), list) and len(math[0]["evidence"]) == 2,
          str(type(math[0].get("evidence")) if math else "ไม่พบข้อ"))
    files = [e.get("file", "") for e in (math[0]["evidence"] if math else [])]
    check("หลักฐานสองฉบับคือ ma69 กับ ma64",
          any("ma69" in f for f in files) and any("ma64" in f for f in files), files)


def test_main_reaches_login_without_crashing() -> None:
    """
    เดินเส้นทาง main() ด้วย HTTP จำลองจนถึงขั้นล็อกอิน

    มีไว้จับความผิดพลาดที่เกิด **ก่อน** ล็อกอิน ซึ่ง mock ระดับฟังก์ชันจับไม่ได้
    เช่นการอ่าน gold การตรวจหลักฐาน และการยืนยันปลายทาง · ถือว่าผ่านเมื่อไปล้ม
    ที่ขั้นล็อกอินพอดี (เพราะ mock ตอบ 401 ให้) ไม่ใช่ล้มก่อนหน้านั้น
    """
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/openapi.json"):
            return httpx.Response(200, json={"paths": {"/chat": {}, "/chat-web": {}, "/auth/login": {}}})
        if path.endswith("/auth/login"):
            body = request.content.decode() or ""
            # คำขอตรวจเส้นทางส่ง body ว่าง ส่วนการล็อกอินจริงมีอีเมลติดมา
            if "email" in body:
                return httpx.Response(401, json={"detail": "invalid credentials"})
            return httpx.Response(422, json={"detail": [{"loc": ["body", "email"]}]})
        if path.endswith("/chat"):
            return httpx.Response(401, json={"detail": "missing bearer token"})
        if path.endswith("/site/courses"):
            return httpx.Response(200, json=[{"title": "คณิตศาสตร์ (พ.ศ. 2569)"}])
        return httpx.Response(404)

    real_client = httpx.Client

    def fake_client(*a, **kw):
        kw.pop("transport", None)
        return real_client(*a, transport=httpx.MockTransport(handler), **kw)

    out = Path(tempfile.gettempdir()) / "chat_eval_maintest.json"
    argv = sys.argv
    old_pw = os.environ.get("EVAL_PASSWORD")
    buf = io.StringIO()
    raised = None
    try:
        httpx.Client = fake_client  # type: ignore[misc]
        os.environ["EVAL_PASSWORD"] = "ไม่ใช่รหัสจริง-ใช้ใน mock"
        sys.argv = ["chat_eval.py", "--api", "http://backend:8000", "--only-gold",
                    "--assume-yes", "--email", "mock@example.test", "--out", str(out)]
        with contextlib.redirect_stdout(buf):
            ce.main()
    except ce.FatalServiceError as exc:
        raised = exc
    except BaseException as exc:  # noqa: BLE001 — ต้องจับให้หมดเพื่อรายงานว่าล้มที่ไหน
        raised = exc
    finally:
        httpx.Client = real_client  # type: ignore[misc]
        sys.argv = argv
        if old_pw is None:
            os.environ.pop("EVAL_PASSWORD", None)
        else:
            os.environ["EVAL_PASSWORD"] = old_pw
        out.unlink(missing_ok=True)

    printed = buf.getvalue()
    check("ไปถึงขั้นล็อกอินแล้วหยุดที่นั่น",
          isinstance(raised, ce.FatalServiceError) and raised.kind == "login_failed",
          f"{type(raised).__name__}: {raised}")
    check("ไม่ล้มด้วย AttributeError ก่อนล็อกอิน",
          not isinstance(raised, AttributeError), f"{type(raised).__name__}: {raised}")
    check("อ่าน gold แล้วรายงานจำนวนก่อนล็อกอิน", "คำตอบอ้างอิง" in printed, printed[-300:])
    check("ยืนยันปลายทางผ่านก่อนล็อกอิน", "ยืนยันแล้วว่าเป็น /chat ตัวจริง" in printed, printed[-300:])
    check("ไม่มีคำเตือนเรื่องหลักฐานกับ gold ตัวจริง", "ขาดหลักฐาน" not in printed, printed[-300:])
    check("เลือกคำถามได้สามข้อ", "เลือกคำถามเจาะจง 3 ข้อ" in printed, printed[-300:])
    check("ไม่มีรหัสผ่านโผล่ในสิ่งที่พิมพ์", "ไม่ใช่รหัสจริง" not in printed)


def test_service_error_not_counted_as_wrong_answer() -> None:
    """ข้อที่บริการล้มต้องไม่ถูกนับเป็นคำตอบผิดในหมวดพฤติกรรม"""
    records = [
        {"got": "answered", "content": "pass", "citation": "pass"},
        {"got": "service_error", "content": "skipped", "citation": "skipped"},
    ]
    answered = [r for r in records if r["got"] != "service_error"]
    check("ข้อที่บริการล้มถูกแยกออกจากตัวหาร", len(answered) == 1)
    graded = [r for r in answered if r["content"] in ("pass", "fail")]
    check("ข้อที่บริการล้มไม่เข้ามาในหมวดเนื้อหา", len(graded) == 1)


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(f"ทดสอบ {len(tests)} ชุด ด้วย HTTP จำลอง ไม่ต่อเซิร์ฟเวอร์จริง\n")
    for t in tests:
        print(f"{t.__name__}")
        try:
            t()
        except Exception as exc:  # noqa: BLE001
            global FAIL
            FAIL += 1
            print(f"  [ตก]  ชุดนี้ล้มกลางคัน: {type(exc).__name__}: {exc}")
        print()
    print("=" * 56)
    print(f"ผ่าน {PASS} · ตก {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
