"""
งานตั้งเวลาดึงข้อมูลหลักสูตรจากเว็บคณะ — ขั้น E ตาม SITE_SYNC_SURVEY_2569-10-30.md

    docker compose ... exec -T backend python -m app.jobs.sync_programs --dry-run
    docker compose ... exec -T backend python -m app.jobs.sync_programs

ตั้งเวลาด้วย cron ของเซิร์ฟเวอร์ ไม่ต้องมีบริการภายนอก (รูปแบบเดียวกับ sync_sci_news)

**cron ของเครื่องนี้เดินด้วยเวลา UTC** (timedatectl = Etc/UTC และคอนเทนเนอร์ไม่ได้ตั้ง TZ)
ดังนั้น "ตีสามเวลาไทย" ต้องเขียนเป็น 20:00 UTC ของวันก่อนหน้า ไม่ใช่ 0 3 * * *
ซึ่งจะกลายเป็นสิบโมงเช้าเวลาไทย

    # ตรวจข้อมูลหลักสูตร 03:00 เวลาไทย = 20:00 UTC
    0 20 * * * /bin/bash /home/ubuntu/sync-programs.sh

สคริปต์ห่อตัวนั้นถือ flock กัน cron ชนกันเอง · ส่วนการชนกับปุ่มของผู้ดูแล (คนละโปรเซส
flock มองไม่เห็น) กันด้วย advisory lock ในฐานข้อมูล ดู site_sync._RUN_LOCK_KEY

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
        # การย้อนธุรกรรมอยู่ใน run_sync เอง — มันมี commit ของตัวเอง สั่ง rollback
        # จากตรงนี้ทีหลังจะไม่ทันแล้ว แถวในคิวจะถูกเขียนจริงทั้งที่สั่ง --dry-run
        actor = "cron(dry-run)" if args.dry_run else "cron"
        result = site_sync.run_sync(db, actor, delay=args.delay, dry_run=args.dry_run)
    finally:
        db.close()

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    elif result.get("busy"):
        logger.warning("ข้ามรอบนี้: %s", result["reason"])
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
    #
    # ยกเว้นกรณี "มีอีกรอบทำงานอยู่" — นั่นคือการข้ามตามปกติ ไม่ใช่ความผิดพลาด
    # ถ้าออกด้วยรหัสไม่ศูนย์ด้วย cron จะส่งเมลเตือนทุกครั้งที่ผู้ดูแลเผอิญกดปุ่ม
    # ตรวจข้อมูลคาบเกี่ยวกับรอบของ cron แล้วคนจะเลิกสนใจคำเตือนไปทั้งหมด
    if result.get("busy"):
        return 0
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
