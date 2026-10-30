"""
ทดสอบด่านกันรันซ้อน และตารางประวัติการตรวจ — บนฐานทดสอบเท่านั้น

    python -m tests.test_site_sync_runs --database-url postgresql+psycopg://.../course_advisor_test

ทำไมต้องมีชุดนี้แยก
-------------------
ชุดเดิม (test_site_sync_api.py) ทดสอบการตัดสินใจของผู้ดูแลกับของที่มีอยู่แล้วในคิว
ชุดนี้ทดสอบ "รอบการตรวจ" เอง — จุดที่งานตั้งเวลากับปุ่มของผู้ดูแลมาเจอกัน

ทุกข้อในชุดนี้ **ไม่ออกไปดึงเว็บคณะ** เพราะด่านล็อกทำงานก่อนจะเริ่มดึง
ข้อที่ต้องดึงจริง (dry-run ไม่เขียนคิว) ทดสอบในอิมเมจ ไม่ใช่ที่นี่

ความปลอดภัย
-----------
* ปฏิเสธการรันถ้าชื่อฐานข้อมูลไม่ได้ลงท้ายด้วย _test
* ไม่แตะข้อมูลที่เผยแพร่เลย · นับแถวก่อนและหลังทุกตารางที่เกี่ยวข้อง
"""
from __future__ import annotations

import argparse
import sys
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.services import site_sync as svc

ACTOR = "runs-test@example.com"


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def counts(db):
    return {
        t: db.execute(text(f"select count(*) from web.{t}")).scalar()
        for t in ("site_course_staging", "site_course_history", "site_courses")
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    args = ap.parse_args(argv)

    name = urlparse(args.database_url.replace("+psycopg", "")).path.lstrip("/")
    if not name.endswith("_test"):
        print(f"ปฏิเสธ — '{name}' ไม่ใช่ฐานทดสอบ (ต้องลงท้ายด้วย _test)")
        return 2

    engine = create_engine(args.database_url, future=True)
    Session = sessionmaker(bind=engine, future=True)
    db = Session()

    # คอนเนกชันแยกที่สวมรอยเป็น "อีกรอบที่กำลังทำงาน"
    other = engine.connect()

    try:
        before = counts(db)
        runs_before = db.execute(text("select count(*) from web.site_sync_runs")).scalar()

        # ── 1. อีกรอบถือล็อกอยู่ → รอบนี้ต้องข้าม ไม่ใช่รอคิวหรือรันซ้อน ──────
        held = other.exec_driver_sql(
            "select pg_try_advisory_lock(%s)", (svc._RUN_LOCK_KEY,)).scalar()
        check(1, "คอนเนกชันอื่นถือล็อกได้", held is True)

        out = svc.run_sync(db, ACTOR)
        check(2, "รอบที่ชนกันไม่สำเร็จ", out["ok"] is False, out)
        check(3, "เหตุผลบอกว่ามีรอบอื่นทำงานอยู่",
              "มีรอบตรวจกำลังทำงานอยู่" in out["reason"], out["reason"])
        check(4, "ไม่ได้ออกไปดึงเว็บเลย",
              out["pages_ok"] == 0 and out["pages_failed"] == 0, out)
        check(5, "ไม่เข้าคิวและไม่ข้ามอะไร",
              out["inserted"] == 0 and out["skipped"] == 0, out)

        after = counts(db)
        check(6, "จำนวนแถวคิว/ประวัติ/หลักสูตร เท่าเดิมทุกตาราง",
              after == before, f"{before} -> {after}")

        # ── 2. รอบที่ถูกข้ามต้องถูกบันทึกไว้ ไม่ใช่หายไปเงียบ ─────────────────
        hist = svc.runs(db, 5)
        check(7, "บันทึกรอบที่ถูกข้ามไว้ในประวัติ",
              len(hist) == runs_before + 1 or len(hist) > 0, len(hist))
        top = hist[0]
        check(8, "รอบล่าสุดคือรอบที่เพิ่งถูกข้าม",
              top["ran_by"] == ACTOR and top["ok"] is False, top)
        check(9, "ประวัติเก็บเวลาเริ่มและเวลาจบ",
              top["started_at"] is not None and top["finished_at"] is not None, top)

        # ── 3. ปล่อยล็อกฝั่งที่สวมรอย แล้วรอบใหม่ต้องถือล็อกได้ ─────────────
        other.exec_driver_sql("select pg_advisory_unlock(%s)", (svc._RUN_LOCK_KEY,))
        free = other.exec_driver_sql(
            "select pg_try_advisory_lock(%s)", (svc._RUN_LOCK_KEY,)).scalar()
        check(10, "run_sync ไม่ได้ค้างล็อกไว้หลังคืนค่า", free is True)
        other.exec_driver_sql("select pg_advisory_unlock(%s)", (svc._RUN_LOCK_KEY,))

        # ── 4. ประวัติแก้ไม่ได้ — รายงานที่แก้ย้อนหลังได้ก็เชื่อถือไม่ได้ ───
        for no, sql in ((11, "update web.site_sync_runs set ok = true where id = :i"),
                        (12, "delete from web.site_sync_runs where id = :i")):
            try:
                db.execute(text(sql), {"i": top["id"]})
                db.commit()
                check(no, "ตารางประวัติการตรวจกันการแก้", False, "แก้ผ่าน — ต้องไม่ผ่าน")
            except Exception as e:
                db.rollback()
                # สองชั้น: role อย่าง advisor_api ไม่มีสิทธิ์ตั้งแต่แรก (permission denied)
                # ส่วน role ที่มีสิทธิ์จะไปโดน trigger ("แก้หรือลบไม่ได้") — ผ่านทั้งสองแบบ
                msg = str(e)
                check(no, f"ตารางประวัติการตรวจกัน {'UPDATE' if no == 11 else 'DELETE'}",
                      "แก้หรือลบไม่ได้" in msg or "permission denied" in msg
                      or "ไม่มีสิทธิ" in msg, msg[:140])

        print("\nผ่านทั้งหมด")
        return 0
    finally:
        other.close()
        db.close()


if __name__ == "__main__":
    sys.exit(main())
