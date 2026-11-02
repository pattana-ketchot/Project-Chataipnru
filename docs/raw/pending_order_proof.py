"""พิสูจน์ว่าลำดับเดิมเปลี่ยนได้จริง — บนฐานทดสอบเท่านั้น

    python -m docs.raw.pending_order_proof --database-url postgresql+psycopg://.../course_advisor_test

เทียบคำสั่งสองแบบบนแถวชุดเดียวกัน
  เดิม : order by created_at desc              (แถวที่เวลาเท่ากันไม่มีกฎ)
  ใหม่ : order by created_at desc, source_program_id, field_key

สิ่งที่ทำระหว่างทาง: `update` แถวหนึ่งแถว (เลียนการกดอนุมัติ/ปฏิเสธ ซึ่งเป็น update)
Postgres เขียนแถวใหม่ไว้ท้ายตาราง ลำดับที่ไม่ได้ระบุกฎจึงขยับตาม
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import app.services.site_sync as svc

SRC = "999995"
RUN = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
FIELDS = ["title", "detail.philosophy", "careers", "detail.faculty", "description",
          "detail.duration", "detail.qualifications", "detail.tuition_source_text"]

OLD = """select s.id, s.field_key from web.site_course_staging s
         where s.status in ('pending','conflict') and s.source_program_id = :src
         order by s.created_at desc"""
NEW = """select s.id, s.field_key from web.site_course_staging s
         where s.status in ('pending','conflict') and s.source_program_id = :src
         order by s.created_at desc, s.source_program_id, s.field_key"""


def order(db, sql):
    return [r[1] for r in db.execute(text(sql), {"src": SRC}).all()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    args = ap.parse_args(argv)
    name = urlparse(args.database_url).path.lstrip("/")
    if not name.endswith("_test"):
        raise SystemExit(f"ปฏิเสธ: ฐานข้อมูล {name!r} ไม่ได้ลงท้ายด้วย _test")

    db = sessionmaker(bind=create_engine(args.database_url, future=True), future=True)()
    same = datetime.now(timezone.utc).replace(microsecond=0)
    try:
        ids = []
        for fk in FIELDS:
            ids.append(db.execute(text("""
                insert into web.site_course_staging
                    (source_program_id, site_course_id, field_key, new_status, new_value,
                     old_value, old_absent, old_value_hash, change_hash, source_url,
                     fetched_at, parsed_at, evidence, created_at)
                values (:src, null, :fk, 'found', cast(:nv as jsonb), null, true,
                        :oh, :ch, 'x', null, :t, cast(:ev as jsonb), :t)
                returning id"""),
                {"src": SRC, "fk": fk, "nv": svc.canon("x"), "oh": svc.value_hash(None),
                 "ch": f"proof-{fk}-{RUN}", "t": same,
                 "ev": json.dumps({"mode": "proof"})}).scalar_one())
        db.commit()

        old_1, new_1 = order(db, OLD), order(db, NEW)
        print(f"แถวทดสอบ {len(ids)} แถว created_at เท่ากันทุกแถว\n")
        print(f"เดิม ครั้งที่ 1 : {old_1}")
        print(f"ใหม่ ครั้งที่ 1 : {new_1}\n")

        # เลียนการกดปฏิเสธหนึ่งช่อง — เป็น update ไม่ใช่ delete
        db.execute(text("""update web.site_course_staging
                           set decision_note = 'proof' where id = :id"""),
                   {"id": ids[2]})
        db.commit()

        old_2, new_2 = order(db, OLD), order(db, NEW)
        print(f"หลัง update หนึ่งแถว")
        print(f"เดิม ครั้งที่ 2 : {old_2}")
        print(f"ใหม่ ครั้งที่ 2 : {new_2}\n")

        print(f"ลำดับแบบเดิมเปลี่ยนไหม : {'เปลี่ยน' if old_1 != old_2 else 'ไม่เปลี่ยน'}")
        print(f"ลำดับแบบใหม่เปลี่ยนไหม : {'เปลี่ยน' if new_1 != new_2 else 'ไม่เปลี่ยน'}")
        print(f"ลำดับแบบใหม่เป็นไปตามกฎชื่อช่อง : {new_2 == sorted(FIELDS)}")
    finally:
        db.rollback()
        db.execute(text("delete from web.site_course_staging where source_program_id = :s"),
                   {"s": SRC})
        db.commit()
        left = db.execute(text("""select count(*) from web.site_course_staging
                                  where source_program_id = :s"""), {"s": SRC}).scalar()
        print(f"\nลบแถวทดสอบแล้ว เหลือ {left} แถว")
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
