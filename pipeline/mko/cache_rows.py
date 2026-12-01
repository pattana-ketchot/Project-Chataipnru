"""
นับหรือลบแถวแคชคำตอบของ "คำถามในชุดทดสอบ" โดยใช้ฟังก์ชันของแอปเอง

    # นับอย่างเดียว (ไม่เปลี่ยนข้อมูล)
    python pipeline/mko/cache_rows.py --database-url "$URL" --suite eval/suite30.json
    # ลบ (ต้องส่ง --delete และถ้าเป็นฐาน production ต้องส่ง --allow-production ด้วย)
    python pipeline/mko/cache_rows.py --database-url "$URL" --suite … --delete --allow-production

ทำไมต้องเป็นสคริปต์ Python ไม่ใช่ SQL ใน shell
---------------------------------------------
`question_key` **ไม่ใช่ md5** · โค้ดจริงใน services/answer_cache.py ตัดช่องว่างและ
วรรคตอน (รวม zero-width space) แล้วแปลงเป็นตัวพิมพ์เล็ก การเขียนสูตรนี้ซ้ำใน SQL
มีโอกาสคลาดจากของจริงแล้ว "ลบไม่ตรงแถว" โดยยังรายงานว่าสำเร็จ — รอบแรกของสคริปต์
`suite37_cacheoff.sh` เดาว่าเป็น md5 ซึ่งผิด จึงเปลี่ยนมาเรียกฟังก์ชันเดียวกับที่
ระบบใช้ตอนอ่าน/เขียนแคช

และเลี่ยงปัญหา `\\copy` ของ psql ที่ผสมกับ SQL ใน `-c` เดียวกันไม่ได้
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.services.answer_cache import question_key  # noqa: E402

PRODUCTION_DB = "course_advisor"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--skip-id", action="append", default=["n1-05", "n1-06"])
    ap.add_argument("--delete", action="store_true", help="ลบแถวที่ตรงกับคำถามในชุด")
    ap.add_argument("--allow-production", action="store_true",
                    help="ยืนยันว่าตั้งใจทำกับฐาน production")
    args = ap.parse_args()

    suite = json.loads(Path(args.suite).read_text(encoding="utf-8"))
    questions = [q["q"] for g in suite["groups"] for q in g["questions"]
                 if q["id"] not in set(args.skip_id)]
    keys = sorted({k for q in questions if (k := question_key(q))})
    print(f"คำถามในชุดที่เลือกมา {len(questions)} ข้อ · กุญแจแคชไม่ซ้ำ {len(keys)} ค่า")
    if not keys:
        print("** ไม่ได้กุญแจแคชเลย — หยุด (ผิดปกติ)")
        return 1

    engine = create_engine(args.database_url, future=True)
    with engine.begin() as conn:
        db = conn.execute(text("SELECT current_database()")).scalar_one()
        print(f"ฐานข้อมูล: {db}")
        if db == PRODUCTION_DB and args.delete and not args.allow_production:
            print(f"** หยุด ** จะลบแถวในฐาน {db} ต้องส่ง --allow-production อย่างตั้งใจ")
            return 2

        total = conn.execute(text("SELECT count(*) FROM chat_answer_cache")).scalar_one()
        rows = conn.execute(text("""
            SELECT question_key, corpus_version, status, hits
              FROM chat_answer_cache WHERE question_key = ANY(:keys)
             ORDER BY question_key
        """), {"keys": keys}).mappings().all()
        print(f"แถวแคชทั้งตาราง {total} แถว · ตรงกับคำถามในชุด {len(rows)} แถว")
        for r in rows[:12]:
            print(f"  {r['question_key'][:52]}… | {r['corpus_version'][:12]} | "
                  f"{r['status']} | hits={r['hits']}")
        if len(rows) > 12:
            print(f"  … อีก {len(rows) - 12} แถว")

        if not args.delete:
            print("โหมดนับอย่างเดียว — ไม่ได้เปลี่ยนข้อมูล")
            return 0

        n = conn.execute(text("DELETE FROM chat_answer_cache WHERE question_key = ANY(:keys)"),
                         {"keys": keys}).rowcount
        left = conn.execute(text("""
            SELECT count(*) FROM chat_answer_cache WHERE question_key = ANY(:keys)
        """), {"keys": keys}).scalar_one()
        after_total = conn.execute(text("SELECT count(*) FROM chat_answer_cache")).scalar_one()
        print(f"ลบแล้ว {n} แถว · เหลือที่ตรงกับคำถามในชุด {left} แถว · "
              f"ทั้งตารางเหลือ {after_total} แถว")
        if left != 0:
            print("** ยังเหลือแถวที่ตรงกับคำถามในชุด — หยุด")
            return 1
        if after_total != total - n:
            print("** ยอดทั้งตารางไม่สอดคล้องกับจำนวนที่ลบ — หยุด")
            return 1
    print("สำเร็จ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
