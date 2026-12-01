"""
ทดสอบการเก็บคำถามที่ระบบตอบพลาด (services/missed_questions.py และเส้นทางที่เรียกใช้)

    cd backend && python tests/test_missed_questions.py

ไม่ต่อฐานข้อมูล — ใช้ session จำลองที่จดคำสั่ง SQL ไว้ตรวจ
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("JWT_SECRET", "ชุดทดสอบไม่ได้ออก token")

from app.api.routes import site, site_admin  # noqa: E402
from app.services import missed_questions as mq  # noqa: E402

CHECKS = 0
FAILURES: list[str] = []
ROOT = Path(__file__).resolve().parents[2]


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  [ผ่าน] {label}")
    else:
        print(f"  [ไม่ผ่าน] {label}" + (f" — {detail}" if detail else ""))
        FAILURES.append(label)


class FakeSession:
    """จดคำสั่งที่ถูกเรียก — ใช้แทน SessionLocal() ทั้งแบบ with และแบบส่งตรง"""

    def __init__(self, rows=None, fail=False):
        self.calls: list[tuple[str, dict]] = []
        self.committed = False
        self.rolled_back = False
        self._rows = rows or []
        self._fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, stmt, params=None):
        if self._fail:
            raise RuntimeError("ยังไม่มีตาราง")
        self.calls.append((str(stmt), dict(params or {})))
        return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: self._rows))

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def run_sync(monkey_session):
    """ให้ record() เขียนทันทีในเธรดเดียวกัน เพื่อให้ตรวจผลได้โดยไม่ต้องรอ"""
    real_session, real_thread = mq.SessionLocal, mq.threading.Thread

    class Now:
        def __init__(self, target, args=(), **_):
            self._run = lambda: target(*args)

        def start(self):
            self._run()

    mq.SessionLocal = lambda: monkey_session
    mq.threading.Thread = Now
    return real_session, real_thread


def restore(saved) -> None:
    mq.SessionLocal, mq.threading.Thread = saved


def test_clean():
    print("\nทำความสะอาดข้อความก่อนเก็บ")
    check("ยุบช่องว่างและขึ้นบรรทัด", mq.clean("  ค่าเทอม \n\n เท่าไหร่  ") == "ค่าเทอม เท่าไหร่")
    check("ตัดที่ 500 ตัวอักษร", len(mq.clean("ก" * 900)) == 500)
    check("ไม่ใช่ข้อความ -> ว่าง", mq.clean(None) == "" and mq.clean(123) == "")
    check("มีแต่ช่องว่าง -> ว่าง", mq.clean("   \n ") == "")


def test_record_writes_and_purges():
    print("\nบันทึกหนึ่งคำถาม")
    db = FakeSession()
    saved = run_sync(db)
    try:
        ok = mq.record("not_found", "  หอพักมีไหม  ")
    finally:
        restore(saved)
    check("รับเข้าคิว", ok is True)
    check("เขียนสองคำสั่ง: เพิ่มแถว แล้วลบของเก่า", len(db.calls) == 2, f"ได้ {len(db.calls)}")
    check("ค่าที่เก็บผ่านการทำความสะอาด", db.calls[0][1] == {"kind": "not_found", "question": "หอพักมีไหม"})
    check("ลบของที่เก่ากว่า 90 วัน", "DELETE" in db.calls[1][0] and db.calls[1][1] == {"days": 90})
    check("commit แล้ว", db.committed)


def test_record_rejects():
    print("\nสิ่งที่ต้องไม่ถูกเก็บ")
    db = FakeSession()
    saved = run_sync(db)
    try:
        a = mq.record("answered", "คำถามปกติ")
        b = mq.record("thumbs_down", "")
        c = mq.record("thumbs_down", None)
    finally:
        restore(saved)
    check("ชนิดนอกชุดปิดไม่ถูกเก็บ", a is False)
    check("ข้อความว่างไม่ถูกเก็บ", b is False and c is False)
    check("ไม่มีคำสั่ง SQL หลุดออกไป", db.calls == [])


def test_record_swallows_db_error():
    print("\nฐานข้อมูลพัง ต้องไม่โยนข้อผิดพลาดออกมา")
    saved = run_sync(FakeSession(fail=True))
    try:
        try:
            mq.record("thumbs_down", "คำถาม")
            check("ไม่โยนข้อผิดพลาด", True)
        except Exception as exc:  # noqa: BLE001
            check("ไม่โยนข้อผิดพลาด", False, repr(exc))
    finally:
        restore(saved)


def test_feedback_route():
    print("\nเส้นทางให้คะแนน เก็บคำถามเฉพาะตอนกดว่าไม่ช่วย")
    seen: list[tuple] = []
    real_record, real_usage = site.missed_questions.record, site.llm_usage.record
    site.missed_questions.record = lambda kind, q: seen.append((kind, q)) or True
    site.llm_usage.record = lambda event: None
    try:
        site.record_answer_feedback(site.AnswerFeedbackIn(helpful=True, question="ถามอะไร"), None)
        check("กดว่าช่วยได้ -> ไม่เก็บคำถาม", seen == [], f"ได้ {seen}")
        site.record_answer_feedback(site.AnswerFeedbackIn(helpful=False, question="ถามอะไร"), None)
        check("กดว่าไม่ช่วย -> เก็บ", seen == [("thumbs_down", "ถามอะไร")], f"ได้ {seen}")
        site.record_answer_feedback(
            site.AnswerFeedbackIn(helpful=False, reason="wrong", question="ถามอะไร"), None)
        check("คำขอเลือกเหตุผล -> ไม่เก็บซ้ำ", len(seen) == 1, f"ได้ {seen}")
        site.record_answer_feedback(site.AnswerFeedbackIn(helpful=False), None)
        check("หน้าเว็บรุ่นเก่าที่ไม่ส่งคำถามยังใช้ได้", seen[-1] == ("thumbs_down", None))
    finally:
        site.missed_questions.record, site.llm_usage.record = real_record, real_usage


def test_chat_web_hook():
    print("\n/chat-web เก็บเฉพาะคำตอบที่ระบบบอกว่าไม่พบข้อมูล")
    src = (ROOT / "backend/app/api/routes/web_compat.py").read_text(encoding="utf-8")
    check("ผูกกับสถานะ not_found เท่านั้น",
          'if parsed.get("status") == "not_found":\n                missed_questions.record("not_found", message)' in src)
    check("เรียกบันทึกที่เดียวในไฟล์", src.count("missed_questions.record(") == 1)


def test_admin_route():
    print("\nเส้นทางของผู้ดูแล")
    from datetime import datetime, timezone
    rows = [{"created_at": datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc),
             "kind": "not_found", "question": "หอพักมีไหม", "n": 3}]
    out = site_admin.missed_questions_list(days=30, _a=None, db=FakeSession(rows=rows))
    check("คืนรายการ", out["available"] is True and out["items"][0]["question"] == "หอพักมีไหม")
    check("เวลาเป็น ISO", out["items"][0]["created_at"].startswith("2026-11-30T08:00"))
    check("บอกจำนวนครั้งของคำถามซ้ำ", out["items"][0]["count"] == 3, f"ได้ {out['items'][0].get('count')}")
    sql = str(mq._RECENT)
    check("รวมคำถามซ้ำด้วย GROUP BY kind, question", "GROUP BY kind, question" in sql)
    out = site_admin.missed_questions_list(days=9999, _a=None, db=FakeSession())
    check("days ถูกจำกัดที่อายุข้อมูล 90 วัน", out["days"] == 90)
    broken = FakeSession(fail=True)
    out = site_admin.missed_questions_list(days=30, _a=None, db=broken)
    check("ยังไม่มีตาราง -> ไม่พัง คืนรายการว่าง", out == {"days": 30, "available": False, "items": []})
    check("rollback หลังอ่านพลาด", broken.rolled_back)
    route = next(r for r in site_admin.router.routes if r.path.endswith("/missed-questions"))
    deps = {d.call.__name__ for d in route.dependant.dependencies}
    check("ต้องเป็นเจ้าหน้าที่จึงอ่านได้", "require_staff" in deps, f"ได้ {deps}")


def test_migration():
    print("\nmigration 013")
    sql = (ROOT / "db/migrations/013_missed_questions.sql").read_text(encoding="utf-8")
    down = (ROOT / "db/migrations/rollback/013_missed_questions_down.sql").read_text(encoding="utf-8")
    check("ชนิดเป็นชุดปิดเดียวกับโค้ด", all(f"'{k}'" in sql for k in mq.KINDS))
    check("เพดานความยาวตรงกับโค้ด", f"AND {mq.MAX_CHARS})" in sql)
    check("ไม่มีคอลัมน์ระบุตัวผู้ใช้", not any(w in sql.split("BEGIN;")[1] for w in ("user_id", "ip", "session")))
    check("ให้สิทธิ์ DELETE เพื่อล้างของเก่า", "GRANT SELECT, INSERT, DELETE ON public.missed_questions TO advisor_api" in sql)
    check("มีไฟล์ย้อน", "DROP TABLE IF EXISTS public.missed_questions" in down)


def main() -> int:
    for fn in (test_clean, test_record_writes_and_purges, test_record_rejects,
               test_record_swallows_db_error, test_feedback_route, test_chat_web_hook,
               test_admin_route, test_migration):
        try:
            fn()
        except Exception:
            FAILURES.append(fn.__name__)
            traceback.print_exc()
    print("\n" + "=" * 70)
    print(f"ตรวจ {CHECKS} ข้อ · ไม่ผ่าน {len(FAILURES)} ข้อ")
    for name in FAILURES:
        print(f"  - {name}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
