"""
งานตั้งเวลาดึงข้อมูลหลักสูตรจากเว็บคณะ — ขั้น E ตาม SITE_SYNC_SURVEY_2569-10-30.md

    docker compose ... exec -T backend python -m app.jobs.sync_programs --dry-run
    docker compose ... exec -T backend python -m app.jobs.sync_programs

ตั้งเวลาด้วย cron ของเซิร์ฟเวอร์ ไม่ต้องมีบริการภายนอก (รูปแบบเดียวกับ sync_sci_news)

    # ตรวจข้อมูลหลักสูตรทุกวันตีสาม
    0 3 * * * cd /home/ubuntu/course-advisor-system && docker compose exec -T backend \
        python -m app.jobs.sync_programs >> /home/ubuntu/logs/sync_programs.log 2>&1

สิ่งที่งานนี้ทำและไม่ทำ
----------------------
ทำ      ดึงหน้าเว็บคณะ เทียบกับข้อมูลที่เผยแพร่ แล้วใส่ "คิวรอตรวจ"
ไม่ทำ   ไม่เผยแพร่ข้อมูลเอง · ไม่ลบอะไรของเรา · ไม่โหลด PDF/รูป · ไม่เรียก AI
        การเผยแพร่เกิดจากคนกดอนุมัติในหน้าแอดมินเท่านั้น

--dry-run จะดึงจริงแล้วรายงานว่าจะเพิ่มกี่รายการ โดยไม่เขียนฐานข้อมูล
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from app.db.session import SessionLocal
from app.services import site_sync

logger = logging.getLogger("app.jobs.sync_programs")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ดึงข้อมูลหลักสูตรจากเว็บคณะเข้าคิวรอตรวจ")
    ap.add_argument("--dry-run", action="store_true",
                    help="ดึงจริงแต่ไม่เขียนฐานข้อมูล")
    ap.add_argument("--delay", type=float, default=1.5,
                    help="เว้นจังหวะระหว่างคำขอ (วินาที)")
    ap.add_argument("--json", action="store_true", help="พิมพ์ผลเป็น JSON")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    db = SessionLocal()
    try:
        if args.dry_run:
            # ย้อนธุรกรรมทิ้งตอนจบ แถวที่ใส่ไปจึงไม่เหลืออยู่จริง
            result = site_sync.run_sync(db, "cron(dry-run)", delay=args.delay)
            db.rollback()
            result["dry_run"] = True
        else:
            result = site_sync.run_sync(db, "cron", delay=args.delay)
    finally:
        db.close()

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    elif not result["ok"]:
        logger.error("หยุดโดยไม่แก้ข้อมูล: %s", result["reason"])
    else:
        logger.info("อ่านสำเร็จ %s หน้า · ล้มเหลว %s หน้า · เข้าคิวใหม่ %s · ข้าม %s",
                    result["pages_ok"], result["pages_failed"],
                    result["inserted"], result["skipped"])
        for m in result["missing_sources"]:
            logger.warning("สาขาที่ผูกไว้หายจากหน้ารายการของเว็บคณะ: id=%s "
                           "— ไม่ได้ลบข้อมูลของเรา ต้องให้คนตรวจ", m["source_program_id"])
        for f in result["failed"]:
            logger.warning("หน้า id=%s อ่านไม่สำเร็จ (%s) — ข้ามไป ไม่กระทบข้อมูลเดิม",
                           f["source_program_id"], f["status"])

    # ดึงไม่สำเร็จให้ออกด้วยรหัสไม่ศูนย์ เพื่อให้ cron แจ้งเตือนได้
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
