"""
ทางสำรองการจับคู่การ์ดกับเอกสาร เมื่อชื่อบนการ์ดไม่ตรงกับชื่อในเล่ม มคอ.2

    python -m tests.test_match_by_link

ต้องมี DATABASE_URL ชี้ไปฐานที่มี schema web และคลังเอกสาร (ใช้ฐานทดสอบ)
**ไม่เรียก embedding และไม่เรียก Gemini** — ขั้นจัดอันดับถูกแทนด้วยผลจำลอง

อาการที่ชุดนี้คุมไว้ (ตรวจพบ 7 พ.ย. 2569)
----------------------------------------
การ์ด "เทคโนโลยีการเกษตรสมัยใหม่" คู่กับเล่ม "…สาขาวิชา**การจัดการ**เทคโนโลยีการเกษตร
สมัยใหม่…" เทียบชื่อแล้วได้คนละคีย์ จึงจับคู่ไม่ได้ และเส้นทางแนะนำสาขาจะข้ามการ์ดที่
จับคู่ไม่ได้ทิ้งเงียบ ๆ ผลคือสาขานี้ **ไม่ติด 3 อันดับแรกเลยสักเคสใน 26 โปรไฟล์**
ไม่ว่าคะแนนจะเป็นเท่าไร

ชุดนี้ไม่พิสูจน์ว่าสาขานี้ "ควรได้อันดับดี" — พิสูจน์แค่ว่ามันไม่ถูกข้ามอีกแล้ว

ข้อมูลทดสอบทั้งหมดสร้างใน savepoint แล้วย้อนกลับ **ฐานข้อมูลไม่ถูกเปลี่ยนถาวร**
"""
from __future__ import annotations

import logging
import sys
import uuid

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text
from sqlalchemy.exc import DataError, ProgrammingError

from app.api.routes import web_compat as route
from app.api.routes.web_compat import _BEST_FOR_ROW, _PROS_ROWS, _rank_key
from app.db.session import SessionLocal
from app.services import web_compat as wc
from app.services.course_scope import degree_level_of, degree_of_title
from app.services.program_match import ProgramMatch
from app.services.web_compat import match_by_title

CARD = "เทคโนโลยีการเกษตรสมัยใหม่"
DOC = "การจัดการเทคโนโลยีการเกษตรสมัยใหม่"
# หลักสูตรที่ยังใช้งานอยู่ในคลัง แต่ไม่อยู่ในรายการที่คณะเปิดรับสมัครแล้ว
CLOSED = "เทคโนโลยีการจัดการสุขภาพ"

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  [ผ่าน] {label}" + (f" — {detail}" if detail else ""))
    else:
        FAILURES.append(f"{label} — {detail}")
        print(f"  [ตก]  {label} — {detail}")


class CapturedLogs(logging.Handler):
    """เก็บข้อความ log ของช่วงที่กำลังตรวจ เพื่อดูว่าบันทึกอะไรและ**ไม่ได้**บันทึกอะไร"""

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def capture_logs():
    """ใช้เป็น context manager — คืนตัวเก็บข้อความของ logger ของระบบ"""
    from contextlib import contextmanager

    @contextmanager
    def _capture():
        handler = CapturedLogs()
        target = logging.getLogger("course_advisor")
        target.addHandler(handler)
        try:
            yield handler
        finally:
            target.removeHandler(handler)

    return _capture()


def cards(db) -> list[dict]:
    """การ์ดจริงจาก web.site_courses กรองบัณฑิตศึกษาออกเหมือนที่หน้าเว็บทำ"""
    rows = db.execute(text("""
        select id::text, title, detail->>'level' as level
        from web.site_courses where is_published order by title
    """)).all()
    return [{"id": r[0], "title": r[1], "level": r[2] or ""}
            for r in rows if (r[2] or "") not in ("ปริญญาโท", "ปริญญาเอก")]


def run(db, sent):
    matched, unmatched = match_by_title(db, sent)
    return ({item["id"]: course for item, course in matched},
            {item["id"] for item in unmatched})


def without_link(db, sent):
    """ผลแบบก่อนแก้ — ปิดทางสำรองชั่วคราวเพื่อเทียบว่าพฤติกรรมเดิมไม่เปลี่ยน"""
    original = wc._linked_course_id
    wc._linked_course_id = lambda *a, **k: None
    try:
        return run(db, sent)
    finally:
        wc._linked_course_id = original


def temp_card(db, title: str, level: str, course_id=None) -> str:
    """สร้างการ์ดชั่วคราว — ผู้เรียกต้องอยู่ใน savepoint ที่จะย้อนกลับ"""
    cid = db.execute(
        text("""insert into web.site_courses (title, course_id, detail, is_published)
                values (:t, :c, cast(:d as jsonb), true) returning id::text"""),
        {"t": title, "c": course_id, "d": f'{{"level": "{level}"}}'},
    ).scalar()
    return cid


def temp_course(db, title: str, active: bool = True) -> str:
    return db.execute(
        text("insert into courses (title, is_active) values (:t, :a) returning id::text"),
        {"t": title, "a": active},
    ).scalar()


def main(argv=None) -> int:
    with SessionLocal() as db:
        site = cards(db)
        agri = next((c for c in site if c["title"] == CARD), None)
        if agri is None:
            print(f"** ข้ามการทดสอบ: ไม่มีการ์ด {CARD} ในฐานนี้ **")
            return 0

        # ── 1. ก่อนแก้จับคู่ไม่ได้ · หลังแก้จับคู่ได้ ──────────────────
        print("1. การ์ดที่ชื่อไม่ตรงกับเล่ม")
        before_picked, before_missed = without_link(db, site)
        after_picked, after_missed = run(db, site)
        check("ก่อนแก้ การ์ดนี้จับคู่ไม่ได้", agri["id"] in before_missed)
        check("หลังแก้ การ์ดนี้จับคู่ได้", agri["id"] in after_picked)
        got = after_picked.get(agri["id"])
        check("ได้เล่มที่ถูกต้อง", got is not None and DOC in got.title,
              got.title if got else "-")
        check("เล่มที่ได้เป็นระดับปริญญาตรี",
              got is not None and degree_level_of(degree_of_title(got.title)) == "bachelor")

        # ── 2. การ์ดที่เหลือต้องได้ผลเหมือนเดิมทุกใบ ──────────────────
        print()
        print("2. การ์ดที่เทียบชื่อได้อยู่แล้ว")
        check(f"ทุกใบที่เคยจับคู่ได้ ({len(before_picked)} ใบ) ยังได้เล่มเดิมทุกใบ",
              all(before_picked[k].id == after_picked.get(k, before_picked[k]).id
                  for k in before_picked))
        check("ไม่มีการ์ดใดจับคู่ไม่ได้เหลืออยู่", not after_missed, str(sorted(after_missed)))
        check("จับคู่ได้ครบทุกการ์ดที่ส่งไป", len(after_picked) == len(site),
              f"{len(after_picked)}/{len(site)}")
        check("ไม่มีสองการ์ดชี้เล่มเดียวกัน",
              len({c.id for c in after_picked.values()}) == len(after_picked))

        # ── 3. ด่านป้องกันของทางสำรอง ────────────────────────────────
        print()
        print("3. กรณีที่ทางสำรองต้องไม่ยอมจับคู่")
        bogus = str(uuid.uuid4())
        _, missed = run(db, [{"id": bogus, "title": CARD, "level": "ปริญญาตรี"}])
        check("รหัสการ์ดที่ไม่มีอยู่จริง ไม่ผ่านทางสำรอง", missed == {bogus})

        _, missed = run(db, [{"id": "ไม่ใช่ uuid", "title": CARD, "level": "ปริญญาตรี"}])
        check("รหัสการ์ดที่ไม่ใช่ uuid ไม่ทำให้พัง และไม่ผ่านทางสำรอง", missed == {"ไม่ใช่ uuid"})

        _, missed = run(db, [{"id": "", "title": CARD, "level": "ปริญญาตรี"}])
        check("การ์ดที่ไม่มีรหัส ไม่ผ่านทางสำรอง", missed == {""})

        # ── ระดับปริญญา: ฐานของเซิร์ฟเวอร์ชนะค่าใน payload (แก้ข้อคาดหมาย 10 พ.ย. 2569) ──
        #
        # ข้อตรวจเดิมสองข้อตรงนี้คาดว่า `level` ใน payload เป็นตัวตัดสิน ซึ่งเป็นสภาพ
        # ก่อนที่การจับคู่จะอ่านระดับปริญญาจาก web.site_courses.detail ของการ์ดเอง
        # ตอนนี้ค่าจากฐานชนะเสมอ — ค่าปลอมหรือค่าว่างใน payload จึงเปลี่ยนเล่มที่
        # หยิบมาไม่ได้ ซึ่งเป็น**จุดประสงค์**ของการแก้ ไม่ใช่การถดถอย
        # ส่วนกรณี "ระดับในฐานไม่ตรงกับเล่มที่ผูกไว้ ต้องไม่จับคู่" ตรวจไว้ใน
        # tests/test_card_link_level.py ซึ่งแก้ค่า detail.level ในฐานจริงใน savepoint
        picked, missed = run(db, [{**agri, "level": "ปริญญาโท"}])
        got = picked.get(agri["id"])
        check("ระดับปริญญาปลอมใน payload ไม่มีผล — ฐานของเซิร์ฟเวอร์ชนะ",
              got is not None and DOC in got.title and not missed,
              got.title if got else "จับคู่ไม่ได้")

        picked, missed = run(db, [{**agri, "level": ""}])
        got = picked.get(agri["id"])
        check("ไม่ส่ง level มาเลย (รูปคำขอของหน้าแนะนำสาขา) ยังจับคู่ได้",
              got is not None and DOC in got.title and not missed,
              got.title if got else "จับคู่ไม่ได้")

        # ด่าน "ต้องรู้ระดับปริญญาเสมอ" ยังอยู่ — ตรวจด้วยกรณีที่**ฐานก็ไม่รู้**
        # (เช่นฐานที่ยังไม่มี schema web) แล้ว payload ก็ไม่ได้บอกมา
        original_levels = wc._card_degree_levels
        wc._card_degree_levels = lambda db_, card_ids: {}
        try:
            _, missed = run(db, [{**agri, "level": ""}])
        finally:
            wc._card_degree_levels = original_levels
        check("ไม่รู้ระดับปริญญาจากทั้งฐานและ payload ไม่ผ่านทางสำรอง (ไม่อนุมานจากคลัง)",
              missed == {agri["id"]}, "ต้องรู้ระดับเสมอ")

        _, missed = run(db, [{**agri, "title": f"{CARD} (พ.ศ. 2500)"}])
        check("ระบุปีหลักสูตรมาแล้วไม่มีเล่มปีนั้น ไม่ถอยมาใช้ทางสำรอง", missed == {agri["id"]})

        # ── 4. การ์ดสองใบชี้เล่มเดียวกัน ─────────────────────────────
        print()
        print("4. การ์ดสองใบชี้เล่มเดียวกัน")
        twin = {"id": str(uuid.uuid4()),
                "title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชา" + DOC,
                "level": "ปริญญาตรี"}
        picked, missed = run(db, [twin, agri])
        check("ใบที่เทียบชื่อได้ ยังจับคู่ได้ตามเดิม", twin["id"] in picked)
        check("ใบที่ต้องใช้ทางสำรอง ถูกตีว่าจับคู่ไม่ได้ ไม่ใช่จับซ้ำเล่มเดิม",
              agri["id"] in missed)

        # ── 5. ข้อมูลจำลองที่สร้างแล้วย้อนกลับ ───────────────────────
        print()
        print("5. กรณีที่ต้องใช้ข้อมูลจำลอง (สร้างใน savepoint แล้วย้อนกลับ)")
        sp = db.begin_nested()
        try:
            no_link = temp_card(db, "การ์ดที่ไม่ได้ผูกเล่มไว้", "ปริญญาตรี", None)
            _, missed = run(db, [{"id": no_link, "title": "ชื่อที่ไม่มีในคลังแน่ ๆ",
                                  "level": "ปริญญาตรี"}])
            check("การ์ดที่ไม่มีลิงก์ ไม่ผ่านทางสำรอง", missed == {no_link})

            dead = temp_course(db, "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาสาขาปิดแล้ว (พ.ศ. 2560)",
                               active=False)
            dead_card = temp_card(db, "สาขาปิดแล้ว", "ปริญญาตรี", dead)
            _, missed = run(db, [{"id": dead_card, "title": "สาขาปิดแล้ว", "level": "ปริญญาตรี"}])
            check("ลิงก์ชี้หลักสูตรที่ is_active = false ไม่ผ่านทางสำรอง",
                  missed == {dead_card})

            closed_id = db.execute(
                text("select id::text from courses where title like :p and is_active limit 1"),
                {"p": f"%{CLOSED}%"}).scalar()
            if closed_id:
                closed_card = temp_card(db, "สาขาที่เลิกรับสมัคร", "ปริญญาตรี", closed_id)
                _, missed = run(db, [{"id": closed_card, "title": "สาขาที่เลิกรับสมัคร",
                                      "level": "ปริญญาตรี"}])
                check("ลิงก์ชี้หลักสูตรที่ไม่ผ่าน is_offered() ไม่ผ่านทางสำรอง",
                      missed == {closed_card}, CLOSED)
            else:
                print(f"  [ข้าม] ไม่มีหลักสูตร {CLOSED} ในฐานนี้")

            # payload ส่ง course_id ปลอมมา ต้องไม่มีผลเหนือค่าที่เซิร์ฟเวอร์ผูกไว้
            other = next(c for c in site if c["id"] != agri["id"])
            other_course = after_picked[other["id"]]
            picked, _ = run(db, [{**agri, "course_id": str(other_course.id)}])
            check("course_id ที่ผู้เรียกส่งมา ไม่มีผลเหนือค่าที่เซิร์ฟเวอร์ผูกไว้",
                  agri["id"] in picked and DOC in picked[agri["id"]].title,
                  picked[agri["id"]].title if agri["id"] in picked else "-")
        finally:
            sp.rollback()

        left = db.execute(text("select count(*) from web.site_courses where title = :t"),
                          {"t": "สาขาปิดแล้ว"}).scalar()
        check("ข้อมูลจำลองถูกย้อนกลับหมด ไม่ค้างในฐาน", left == 0, str(left))

        # ── 6. SQL ล้มแล้วต้องไม่ทำให้ทรานแซกชันของผู้เรียกพัง ────────
        print()
        print("6. เมื่อคำสั่ง SQL ของทางสำรองล้ม")
        # ทำให้คำสั่งของฟังก์ชันจริงล้มจริง โดยสลับชื่อตารางในคำสั่ง SQL ชั่วคราว
        # (ผู้ใช้ฐานข้อมูลของแอปไม่มีสิทธิ์ rename ตาราง จึงจำลองที่ตัวคำสั่งแทน
        #  ฟังก์ชันที่ถูกเรียกและ savepoint ข้างในยังเป็นของจริงทั้งหมด)
        original_text = wc.text
        broken = lambda q: original_text(q.replace("web.site_courses", "web.ตารางที่ไม่มีอยู่"))

        # คุมกลุ่ม: โครงแบบเดิมที่ไม่มี savepoint ทำให้ทรานแซกชันพัง
        inner = db.begin_nested()
        try:
            db.execute(broken("select course_id from web.site_courses where id = :i"),
                       {"i": agri["id"]})
        except Exception:
            pass
        broke = False
        try:
            db.execute(text("select 1"))
        except Exception:
            broke = True
        inner.rollback()
        check("คุมกลุ่ม: ถ้าไม่กัน คำสั่งถัดไปในเซสชันเดิมใช้ไม่ได้", broke,
              "ยืนยันว่าอันตรายนี้มีจริง")

        # ของจริง: เรียก _linked_course_id ตัวจริง ที่มี savepoint อยู่ข้างใน
        wc.text = broken
        try:
            got = wc._linked_course_id(db, agri["id"])
        finally:
            wc.text = original_text
        check("ฟังก์ชันคืน None เมื่ออ่านไม่ได้", got is None)
        check("คำสั่งถัดไปในเซสชันเดิมยังทำงานได้",
              db.execute(text("select 1")).scalar() == 1)

        wc.text = broken
        try:
            picked, missed = run(db, site)
        finally:
            wc.text = original_text
        check("จับคู่ด้วยชื่อยังทำงานได้ตามปกติแม้ทางสำรองใช้ไม่ได้",
              len(picked) == len(site) - 1 and missed == {agri["id"]},
              f"จับคู่ได้ {len(picked)} ใบ")
        check("เซสชันยังใช้ต่อได้หลังจับคู่ทั้งชุด",
              db.execute(text("select count(*) from web.site_courses")).scalar() > 0)

        # ── 6.1 แยกข้อผิดพลาดที่ตั้งใจรองรับ ออกจากข้อผิดพลาดอื่น ─────
        print()
        print("6.1 ข้อผิดพลาดที่ตั้งใจรองรับ (ฐานไม่มีตารางการ์ดของเว็บ)")

        def with_sql(mangle):
            """เรียกฟังก์ชันจริงโดยบิดคำสั่ง SQL ชั่วคราว — savepoint ข้างในยังของจริง"""
            def wrapper(call):
                wc.text = lambda q: original_text(mangle(q))
                try:
                    return call()
                finally:
                    wc.text = original_text
            return wrapper

        link_call = lambda: wc._linked_course_id(db, agri["id"])
        levels_call = lambda: wc._card_degree_levels(db, [agri["id"]])

        # ตารางไม่มี (42P01) และคอลัมน์ไม่มี (42703) — สองรหัสที่ตกลงให้ถอยไปใช้
        # พฤติกรรมเดิมได้ · บิดคำสั่งของคิวรีจริงเพื่อให้ฐานโยนรหัสนั้นออกมาเอง
        no_table = with_sql(lambda q: q.replace("web.site_courses", "web.ตารางที่ไม่มีอยู่"))
        no_column = with_sql(lambda q: q.replace("course_id", "ไม่มีคอลัมน์นี้")
                             .replace("detail->>'level'", "ไม่มีคอลัมน์นี้"))

        for name, run_with, sqlstate in (("ไม่มีตาราง", no_table, "42P01"),
                                         ("ไม่มีคอลัมน์", no_column, "42703")):
            with capture_logs() as logs:
                got_id = run_with(link_call)
                got_levels = run_with(levels_call)
            check(f"{name}: _linked_course_id คืน None", got_id is None)
            check(f"{name}: _card_degree_levels คืนตารางว่าง", got_levels == {})
            check(f"{name}: เซสชันของผู้เรียกยังใช้ต่อได้",
                  db.execute(text("select 1")).scalar() == 1)
            check(f"{name}: log บอก SQLSTATE {sqlstate}",
                  any(sqlstate in message for message in logs.messages),
                  " | ".join(logs.messages)[:110])
            check(f"{name}: log ไม่มีคำสั่ง SQL ค่าพารามิเตอร์ หรือค่าลับ",
                  not any(unwanted in message for message in logs.messages
                          for unwanted in ("select", "site_courses", agri["id"],
                                           "password", "postgres://")),
                  " | ".join(logs.messages)[:110])

        # รายการ SQLSTATE ที่ยอมรับ ตรวจตรง ๆ ด้วย — รหัส 3F000 (ไม่มี schema)
        # สร้างจากคิวรีจริงได้ยาก เพราะชื่อ schema ที่ไม่มีในตำแหน่งตาราง ฐานตอบ 42P01
        class StubError:
            def __init__(self, sqlstate: str) -> None:
                self.orig = type("DriverError", (), {"sqlstate": sqlstate})()

        for sqlstate, tolerated in (("3F000", True), ("42P01", True), ("42703", True),
                                    ("42601", False), ("42501", False), ("08006", False)):
            got = wc._is_missing_web_schema(StubError(sqlstate))
            check(f"SQLSTATE {sqlstate} → {'รองรับ' if tolerated else 'ไม่รองรับ'}",
                  got is tolerated)
        check("อ่าน SQLSTATE ไม่ได้ → ไม่ถือว่าเป็นกรณีที่รองรับ",
              wc._is_missing_web_schema(RuntimeError("ไม่มี orig")) is False)

        print()
        print("6.2 ข้อผิดพลาดที่ต้องไม่ถูกกลบ")
        bad_syntax = with_sql(lambda q: q.replace("select", "select from", 1))
        bad_value = with_sql(lambda q: q.replace("where", "where 'ไม่ใช่เลข'::int = 1 and", 1))

        for name, run_with, expected, sqlstate, logged in (
                ("SQL เขียนผิด", bad_syntax, ProgrammingError, "42601", True),
                ("ชนิดข้อมูลไม่ตรง", bad_value, DataError, "22P02", False)):
            for label, call in (("_linked_course_id", link_call),
                                ("_card_degree_levels", levels_call)):
                raised = None
                with capture_logs() as logs:
                    try:
                        run_with(call)
                    except Exception as error:  # noqa: BLE001 — ต้องดูว่าโยนอะไรออกมา
                        raised = error
                check(f"{name}: {label} โยนต่อ ไม่กลบเป็นไม่พบข้อมูล",
                      isinstance(raised, expected),
                      type(raised).__name__ if raised else "ไม่โยนอะไรเลย")
                check(f"{name}: {label} SQLSTATE ที่ได้คือ {sqlstate}",
                      raised is not None and wc._sqlstate_of(raised) == sqlstate,
                      str(raised is not None and wc._sqlstate_of(raised)))
                check(f"{name}: {label} เซสชันของผู้เรียกยังใช้ต่อได้หลังโยน",
                      db.execute(text("select 1")).scalar() == 1)
                if logged:
                    # ProgrammingError ที่ไม่อยู่ในรายการที่รองรับ ต้องถูกบันทึกก่อนโยนต่อ
                    # ส่วน DataError ไม่ได้ถูกจับเลย จึงไม่มี log ของฟังก์ชันนี้ และไม่ควรมี
                    check(f"{name}: {label} บันทึก log พร้อม SQLSTATE ก่อนโยนต่อ",
                          any("SQLSTATE" in message for message in logs.messages),
                          " | ".join(logs.messages)[:110])
                    check(f"{name}: {label} log ไม่มีคำสั่ง SQL หรือค่าลับ",
                          not any(unwanted in message for message in logs.messages
                                  for unwanted in ("select", "site_courses", agri["id"],
                                                   "password", "postgres://")),
                          " | ".join(logs.messages)[:110])
                else:
                    check(f"{name}: {label} ไม่ถูกจับไว้เลย จึงไม่มี log ของฟังก์ชันนี้",
                          not logs.messages, " | ".join(logs.messages)[:110])

        raised = None
        try:
            bad_syntax(lambda: run(db, site))
        except ProgrammingError as error:
            raised = error
        check("match_by_title ทั้งชุด: SQL ผิดแล้วโยนต่อ ไม่ตอบว่าจับคู่ไม่ได้",
              raised is not None, type(raised).__name__ if raised else "ไม่โยนอะไรเลย")
        check("match_by_title ทั้งชุด: เซสชันยังใช้ต่อได้หลังโยน",
              db.execute(text("select 1")).scalar() == 1)

        # ── 7. ยิงผ่าน endpoint จริง ─────────────────────────────────
        print()
        print("7. ยิง POST /recommend-major ของจริง (จำลองเฉพาะขั้นจัดอันดับ)")
        from fastapi.testclient import TestClient

        from app.main import app

        matched, _ = match_by_title(db, site)
        course_of_card = {item["id"]: course for item, course in matched}
        order = [c["id"] for c in site]

        def fake_match_programs(db_, answers, limit=10, **kw):
            return [ProgramMatch(course_id=course_of_card[cid].id,
                                 title=course_of_card[cid].title,
                                 score=0.5, match_percent=50,
                                 rationale="เหตุผลจำลอง",
                                 evidence_chunk_ids=[], breakdown={}, evidence=[])
                    for cid in fake_match_programs.order]

        payload_courses = [{"id": c["id"], "title": c["title"], "level": c["level"]}
                           for c in site]
        body = {"answers": {"track": "sci-math", "subjects": ["คอมพิวเตอร์"],
                            "interests": ["เทคโนโลยีและคอมพิวเตอร์"],
                            "skills": ["ชอบเขียนโค้ด พัฒนาโปรแกรม"],
                            "goals": ["ทำงานในบริษัทขนาดใหญ่"], "environment": "ออฟฟิศ"},
                "courses": payload_courses}

        original_mp = route.match_programs
        route.match_programs = fake_match_programs
        seen: list[str] = []
        try:
            with TestClient(app) as client:
                # หมุนลำดับให้ครบทุกการ์ด ครั้งละ 3 ใบ เพื่อตรวจว่าทุกใบคืน id ถูก
                for start in range(0, len(order), 3):
                    fake_match_programs.order = order[start:] + order[:start]
                    res = client.post("/recommend-major", json=body)
                    if res.status_code != 200:
                        check(f"เรียก endpoint ได้ (รอบที่เริ่มด้วย {start})", False,
                              f"HTTP {res.status_code} {res.text[:120]}")
                        break
                    data = res.json()
                    ids = [data["primary"]["courseId"]] + \
                          [a["courseId"] for a in data["alternatives"]]
                    seen.extend(ids)
                    if start == 0:
                        check("อันดับ 1 คืน id การ์ดตามลำดับที่จัดมา",
                              ids[0] == order[0], f"{ids[0]} != {order[0]}")
                else:
                    check("ยิง endpoint สำเร็จทุกรอบ", True)

                # สาขาเกษตรต้องคืน id การ์ดถูกต้อง เมื่อถูกจัดเป็นอันดับ 1
                fake_match_programs.order = [agri["id"]] + [i for i in order if i != agri["id"]]
                data = client.post("/recommend-major", json=body).json()
                check("สาขาเกษตรคืน id การ์ดถูกต้องผ่าน endpoint จริง",
                      data["primary"]["courseId"] == agri["id"],
                      data["primary"]["courseId"])
        finally:
            route.match_programs = original_mp

        check("การ์ดทั้ง 12 ใบถูกคืนผ่าน endpoint ครบ",
              set(seen) == set(order), f"ได้ {len(set(seen))}/{len(order)} ใบ")

        # ── 8. endpoint เปรียบเทียบสาขา ──────────────────────────────
        print()
        print("8. ยิง POST /compare-courses ของจริง")
        original_cp = route.compare_programs
        route.compare_programs = lambda db_, ids: {
            "rows": [{"dimension": d, "values": ["ค่าจำลอง"] * len(ids)}
                     for d in _PROS_ROWS + [_BEST_FOR_ROW]],
            "summary": "สรุปจำลอง"}
        try:
            with TestClient(app) as client:
                other = next(c for c in site if c["id"] != agri["id"])
                res = client.post("/compare-courses", json={"courses": [
                    {"id": agri["id"], "title": agri["title"], "level": agri["level"]},
                    {"id": other["id"], "title": other["title"], "level": other["level"]}]})
                check("เปรียบเทียบสาขาเกษตรกับอีกสาขาได้ (ก่อนแก้จะได้ 422)",
                      res.status_code == 200, f"HTTP {res.status_code} {res.text[:120]}")
                if res.status_code == 200:
                    check("คืนครบสองสาขา", len(res.json()["courses"]) == 2)
        finally:
            route.compare_programs = original_cp

    print()
    print(f"ตรวจทั้งหมด {CHECKS} ข้อ")
    if FAILURES:
        print("ไม่ผ่าน:")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("ผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
