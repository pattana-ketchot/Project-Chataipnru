"""
ทดสอบว่าลำดับคิวรอตรวจคงที่ — บนฐานทดสอบเท่านั้น

    python -m tests.test_site_sync_pending_order --database-url postgresql+psycopg://.../course_advisor_test

ทำไมต้องมีชุดนี้
----------------
ช่องของสาขาเดียวกันถูกสร้างในรอบดึงเดียวกัน `created_at` จึงเท่ากันทุกแถว
เดิมคิวเรียงด้วย `order by created_at desc` อย่างเดียว ซึ่งไม่ได้บอก Postgres ว่า
แถวที่เท่ากันต้องเรียงอย่างไร ลำดับจึงเปลี่ยนได้เองระหว่างการเรียกสองครั้ง
ผลคือการ์ดในหน้าตรวจสลับตำแหน่ง และคนที่เล็งปุ่ม "อนุมัติช่องนี้" ไว้แล้วกด
หลังหน้าโหลดใหม่ จะกดโดนช่องอื่นโดยไม่มีอะไรบอก

ความปลอดภัย
-----------
* ปฏิเสธการรันถ้าชื่อฐานข้อมูลไม่ได้ลงท้ายด้วย _test
* ใช้ source_program_id สมมติ (999997) ไม่ชนกับของจริงบนเว็บคณะ
* ไม่แตะข้อมูลที่เผยแพร่เลย · นับแถวก่อนและหลังทุกตารางที่เกี่ยวข้อง
* ลบแถวที่ตัวเองใส่ตอนจบ แล้วตรวจว่าลบครบ
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.services import site_sync as svc

SRC_A = "999997"
SRC_B = "999996"
URL = "https://sci.pnru.ac.th/program_detail.php?id=999997"
RUN = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")

# ช่องที่ใส่ให้สองสาขา — ตั้งใจใส่สลับลำดับตัวอักษร เพื่อไม่ให้ "ลำดับที่ใส่"
# กับ "ลำดับที่ควรได้" เหมือนกันโดยบังเอิญ
FIELDS = ["title", "detail.philosophy", "careers", "detail.faculty", "description"]


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def counts(db):
    return {
        t: db.execute(text(f"select count(*) from web.{t}")).scalar()
        for t in ("site_course_staging", "site_course_history", "site_courses")
    }


def stage_row(db, src, field_key, created_at, tag):
    """ใส่แถวรอตรวจพร้อมกำหนด created_at เอง — ต้องคุมเวลาให้เท่ากันเป๊ะ"""
    return db.execute(text("""
        insert into web.site_course_staging
            (source_program_id, site_course_id, field_key, new_status, new_value,
             old_value, old_absent, old_value_hash, change_hash, source_url,
             fetched_at, parsed_at, evidence, created_at)
        values (:src, null, :fk, 'found', cast(:nv as jsonb), null, true,
                :oh, :ch, :url, null, :created, cast(:ev as jsonb), :created)
        returning id"""),
        {"src": src, "fk": field_key, "nv": svc.canon(f"ค่าใหม่ {field_key} {RUN}"),
         "oh": svc.value_hash(None), "ch": f"order-{tag}-{src}-{field_key}-{RUN}",
         "url": URL, "created": created_at,
         "ev": json.dumps({"mode": "replay", "http_status": None})}).scalar_one()


def ids_of(items, src=None):
    return [str(i["id"]) for i in items
            if src is None or i["source_program_id"] == src]


def run(url: str) -> int:
    name = urlparse(url).path.lstrip("/")
    if not name.endswith("_test"):
        raise SystemExit(f"ปฏิเสธ: ฐานข้อมูล {name!r} ไม่ได้ลงท้ายด้วย _test")

    engine = create_engine(url, future=True)
    Session = sessionmaker(bind=engine, future=True)
    db = Session()

    before = counts(db)
    mine: list[str] = []
    # เวลาเดียวกันเป๊ะสำหรับทุกช่องของทั้งสองสาขา — เลียนรอบดึงจริงหนึ่งรอบ
    same = datetime.now(timezone.utc).replace(microsecond=0)
    older = same - timedelta(hours=2)

    try:
        for fk in FIELDS:
            mine.append(str(stage_row(db, SRC_A, fk, same, "a")))
            mine.append(str(stage_row(db, SRC_B, fk, same, "b")))
        # แถวเก่ากว่าหนึ่งแถว ไว้ตรวจว่ากฎ created_at desc ยังอยู่
        old_id = str(stage_row(db, SRC_A, "detail.duration", older, "old"))
        mine.append(old_id)
        db.commit()
        print(f"ใส่แถวทดสอบ {len(mine)} แถว (เวลาเท่ากัน {len(FIELDS) * 2} แถว)\n")

        # ── 1. เรียกซ้ำสามครั้ง ได้ลำดับเดียวกันทุกครั้ง ──────────────
        runs = [ids_of(svc.pending(db, limit=200)["items"]) for _ in range(3)]
        check(1, "เรียกซ้ำสามครั้งได้ลำดับเดียวกัน",
              runs[0] == runs[1] == runs[2],
              [r[:6] for r in runs])

        # ── 2. ช่องของสาขาเดียวกันที่เวลาเท่ากัน เรียงตามชื่อช่อง ─────
        items = svc.pending(db, limit=200)["items"]
        tie = [i["field_key"] for i in items
               if i["source_program_id"] == SRC_A and i["field_key"] in FIELDS]
        check(2, "ช่องที่เวลาเท่ากันเรียงตามชื่อช่องแน่นอน",
              tie == sorted(FIELDS), tie)

        # ── 3. กฎเดิมยังอยู่ — แถวใหม่มาก่อนแถวเก่า ──────────────────
        order = ids_of(items)
        check(3, "แถวที่ใหม่กว่ายังมาก่อนแถวที่เก่ากว่า",
              order.index(mine[0]) < order.index(old_id),
              (order.index(mine[0]), order.index(old_id)))

        # ── 4. แบ่งหน้าแล้วไม่ซ้ำและไม่หาย ───────────────────────────
        total = svc.pending(db, limit=1)["total"]
        paged: list[str] = []
        for off in range(0, min(total, 40), 10):
            paged += ids_of(svc.pending(db, limit=10, offset=off)["items"])
        check(4, "แบ่งหน้าแล้วไม่มีแถวซ้ำ", len(paged) == len(set(paged)),
              f"{len(paged)} แถว ซ้ำ {len(paged) - len(set(paged))}")
        check(4, "แบ่งหน้าแล้วได้ลำดับเดียวกับการอ่านทีเดียว",
              paged == ids_of(svc.pending(db, limit=200)["items"])[:len(paged)],
              paged[:6])

        # ── 5. คุมกลุ่ม — ไม่ได้เรียงตามชื่อช่องข้ามเวลา ─────────────
        # ถ้าเผลอเรียง field_key ก่อน created_at แถวเก่าจะแทรกขึ้นมาข้างบน
        a_fields = [i["field_key"] for i in items if i["source_program_id"] == SRC_A]
        check(5, "แถวเก่าของสาขาเดียวกันอยู่ท้าย ไม่แทรกตามตัวอักษร",
              a_fields[-1] == "detail.duration", a_fields)

        # ── 6. ไม่ได้แตะข้อมูลที่เผยแพร่ ─────────────────────────────
        now = counts(db)
        check(6, "ไม่ได้แก้หลักสูตรที่เผยแพร่",
              now["site_courses"] == before["site_courses"], (before, now))
        check(6, "ไม่ได้เขียนประวัติการอนุมัติ",
              now["site_course_history"] == before["site_course_history"], (before, now))
        check(6, "คิวเพิ่มเท่าจำนวนแถวที่ใส่เอง",
              now["site_course_staging"] == before["site_course_staging"] + len(mine),
              (before, now, len(mine)))
    finally:
        db.rollback()
        db.execute(text("""delete from web.site_course_staging
                           where source_program_id in (:a, :b)"""),
                   {"a": SRC_A, "b": SRC_B})
        db.commit()
        left = db.execute(text("""select count(*) from web.site_course_staging
                                  where source_program_id in (:a, :b)"""),
                          {"a": SRC_A, "b": SRC_B}).scalar()
        after = counts(db)
        print(f"\nลบแถวทดสอบแล้ว · เหลือ {left} แถว")
        print(f"นับแถวก่อน {before} · หลัง {after}")
        if left or after != before:
            print("เตือน: สภาพฐานทดสอบไม่กลับเหมือนก่อนรัน")
        db.close()

    print("\nผ่านทุกข้อ")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    args = ap.parse_args(argv)
    return run(args.database_url)


if __name__ == "__main__":
    sys.exit(main())
