"""
ทดสอบเส้นทาง /site-sync ผ่าน HTTP จริง — บนฐานทดสอบเท่านั้น

    python -m tests.test_site_sync_api --database-url postgresql+psycopg://.../course_advisor_test

ยิงผ่านแอป FastAPI ของจริงด้วย TestClient ไม่ได้เรียกฟังก์ชันบริการตรง ๆ
จึงครอบคลุมทั้งการตรวจสิทธิ์ การแปลงชนิดข้อมูล และรหัสสถานะ HTTP

ความปลอดภัย
-----------
* ปฏิเสธการรันถ้าชื่อฐานข้อมูลไม่ได้ลงท้ายด้วย _test
* แตะหลักสูตรเดียวและคืนค่าเดิมกลับตอนจบ พร้อมตรวจว่าคืนแล้วจริง
* ใช้ source_program_id สมมติ (999998) ไม่ชนกับของจริงบนเว็บคณะ
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.api.deps import rate_limiter, require_admin
from app.api.routes import site_sync as routes
from app.db.session import get_db

SRC_ID = "999998"
URL = "https://sci.pnru.ac.th/program_detail.php?id=999998"
ACTOR = "api-test@example.com"
RUN = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


class FakeAdmin:
    email = ACTOR
    role = "admin"


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def stage_row(db, course_id, field_key, new_value, old_value, old_absent, tag,
              new_status="found"):
    """ใส่แถวรอตรวจแบบเดียวกับที่งาน batch ใส่ — ทดสอบเส้นทาง ไม่ใช่ทดสอบตัวใส่"""
    from app.services.site_sync import canon, value_hash
    return db.execute(text("""
        insert into web.site_course_staging
            (source_program_id, site_course_id, field_key, new_status, new_value,
             old_value, old_absent, old_value_hash, change_hash, source_url,
             fetched_at, parsed_at, evidence)
        values (:src, :cid, :fk, :st, cast(:nv as jsonb), cast(:ov as jsonb), :abs,
                :oh, :ch, :url, null, clock_timestamp(), cast(:ev as jsonb))
        returning id"""),
        {"src": SRC_ID, "cid": course_id, "fk": field_key, "st": new_status,
         "nv": canon(new_value), "ov": canon(old_value), "abs": old_absent,
         "oh": value_hash(old_value), "ch": f"{tag}-{RUN}", "url": URL,
         "ev": json.dumps({"mode": "replay", "http_status": None})}).scalar_one()


def run(url: str) -> int:
    name = urlparse(url).path.lstrip("/")
    if not name.endswith("_test"):
        raise SystemExit(f"ปฏิเสธ: ฐานข้อมูล {name!r} ไม่ได้ลงท้ายด้วย _test")

    engine = create_engine(url, future=True)
    Session = sessionmaker(bind=engine, future=True)

    app = FastAPI()
    app.include_router(routes.router)

    def _db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[require_admin] = lambda: FakeAdmin()
    app.dependency_overrides[rate_limiter] = lambda: None

    # แอปอีกตัวที่ไม่ override สิทธิ์ ไว้ทดสอบว่าเส้นทางปิดจริง
    guarded = FastAPI()
    guarded.include_router(routes.router)
    guarded.dependency_overrides[get_db] = _db

    db = Session()
    course = db.execute(text("""select id, title, detail from web.site_courses
                                order by id limit 1""")).mappings().first()
    course_id, before_detail = course["id"], course["detail"] or {}
    print(f"ใช้หลักสูตร {course['title']!r} ({course_id})\n")

    # อ่านสภาพจริงของช่องที่จะทดสอบ แทนการสมมติว่าไม่มี
    # ฐานทดสอบเป็นของใช้ร่วมกัน อาจมีค่าค้างจากงานอื่นอยู่ก่อนแล้ว
    phil_absent = "philosophy" not in before_detail
    phil_value = before_detail.get("philosophy")

    # TestClient ของ FastAPI ยิงผ่านชั้น ASGI จริงทั้งเส้น (เส้นทาง · dependency · ตัวแปลงข้อมูล)
    client = TestClient(app)
    guard = TestClient(guarded, raise_server_exceptions=False)

    try:
        # ── 1. อ่านคิว ────────────────────────────────────────────────
        sid = stage_row(db, None, "detail.philosophy", f"ค่าใหม่ {RUN}",
                        phil_value, phil_absent, "api-a")
        db.commit()
        r = client.get("/site-sync/pending")
        check(1, "อ่านคิวได้", r.status_code == 200, r.text[:200])
        body = r.json()
        mine = [i for i in body["items"] if str(i["id"]) == str(sid)]
        check(1, "เห็นรายการที่เพิ่งใส่", len(mine) == 1, body["total"])
        item = mine[0]
        check(1, "ส่ง URL ต้นทางและเวลาที่อ่านมาด้วย",
              item["source_url"] == URL and item["parsed_at"] is not None, item)
        check(1, "ผลจากการอ่านซ้ำไม่มีเวลาโหลดจริง", item["fetched_at"] is None, item)
        check(1, "ธง old_absent ตรงกับสภาพจริงของข้อมูล",
              item["old_absent"] is phil_absent, (item["old_absent"], phil_absent))

        # ── 2. ยังไม่ผูกสาขา อนุมัติไม่ได้ ────────────────────────────
        r = client.post(f"/site-sync/{sid}/approve", json={})
        check(2, "ยังไม่ผูกสาขา อนุมัติไม่ได้ (409)", r.status_code == 409, r.text[:200])

        # ── 3. ยืนยันการผูก แล้วรายการในคิวถูกผูกตาม ─────────────────
        r = client.post("/site-sync/links", json={
            "source_program_id": SRC_ID, "site_course_id": str(course_id),
            "level_th": "ปริญญาตรี", "note": "ทดสอบ"})
        check(3, "ยืนยันการผูกได้", r.status_code == 200, r.text[:200])
        r = client.get("/site-sync/links")
        check(3, "เห็นการผูกในรายการ",
              any(x["source_program_id"] == SRC_ID for x in r.json()), r.text[:200])
        r = client.get(f"/site-sync/{sid}")
        check(3, "รายการในคิวถูกผูกปลายทางให้แล้ว",
              str(r.json()["site_course_id"]) == str(course_id), r.text[:200])

        # ── 4. อนุมัติ ────────────────────────────────────────────────
        r = client.post(f"/site-sync/{sid}/approve", json={"note": "ผ่าน"})
        check(4, "อนุมัติสำเร็จ", r.status_code == 200, r.text[:200])
        history_id = r.json()["history_id"]
        row = db.execute(text("select detail->>'philosophy' from web.site_courses where id=:i"),
                         {"i": course_id}).scalar_one()
        check(4, "ค่าใหม่ถูกเผยแพร่", row == f"ค่าใหม่ {RUN}", row)
        r = client.post(f"/site-sync/{sid}/approve", json={})
        check(4, "อนุมัติซ้ำไม่ได้ (409)", r.status_code == 409, r.text[:200])

        r = client.get(f"/site-sync/history/{course_id}")
        h = [x for x in r.json() if str(x["id"]) == history_id]
        check(4, "ประวัติจำสภาพก่อนหน้าและชื่อผู้อนุมัติไว้",
              h and h[0]["before_absent"] is phil_absent and h[0]["actor"] == ACTOR, h[:1])

        # ── 5. ย้อนคืน: เดิมไม่มีช่อง ต้องลบคีย์ทิ้ง ─────────────────
        r = client.post(f"/site-sync/history/{history_id}/revert", json={})
        check(5, "ย้อนคืนสำเร็จ", r.status_code == 200, r.text[:200])
        has_key, val = db.execute(text("""select detail ? 'philosophy',
                                                 detail->>'philosophy'
                                          from web.site_courses where id=:i"""),
                                  {"i": course_id}).first()
        if phil_absent:
            check(5, "เดิมไม่มีคีย์ ย้อนแล้วคีย์หายไปจริง ไม่เหลือ null ค้าง",
                  has_key is False, has_key)
        else:
            check(5, "เดิมมีค่า ย้อนแล้วได้ค่าเดิมกลับมา", val == phil_value, val)
        r = client.post(f"/site-sync/history/{history_id}/revert", json={})
        check(5, "ย้อนซ้ำไม่ได้เพราะค่าปัจจุบันไม่ตรงแล้ว (409)",
              r.status_code == 409, r.text[:200])

        # ── 6. ความขัดแย้ง ───────────────────────────────────────────
        sid2 = stage_row(db, course_id, "detail.philosophy", "ค่าที่เสนอ",
                         phil_value, phil_absent, "api-b")
        db.commit()
        db.execute(text("""update web.site_courses
                           set detail = jsonb_set(coalesce(detail,'{}'::jsonb),
                               '{philosophy}', cast(:v as jsonb), true) where id=:i"""),
                   {"v": json.dumps("แอดมินพิมพ์เอง", ensure_ascii=False), "i": course_id})
        db.commit()
        r = client.post(f"/site-sync/{sid2}/approve", json={})
        check(6, "ตรวจเจอความขัดแย้ง (409)", r.status_code == 409, r.text[:200])
        detail_body = r.json()["detail"]
        check(6, "บอกครบสามค่า", set(detail_body["conflict"]) ==
              {"value_when_fetched", "value_now", "value_proposed"}, detail_body)
        st = db.execute(text("select status from web.site_course_staging where id=:i"),
                        {"i": sid2}).scalar_one()
        check(6, "รายการถูกตั้งเป็น conflict", st == "conflict", st)
        now = db.execute(text("select detail->>'philosophy' from web.site_courses where id=:i"),
                         {"i": course_id}).scalar_one()
        check(6, "ค่าที่แอดมินพิมพ์ยังอยู่ครบ", now == "แอดมินพิมพ์เอง", now)

        # ── 7. ปฏิเสธ ────────────────────────────────────────────────
        sid3 = stage_row(db, course_id, "detail.philosophy", "ค่าที่จะปฏิเสธ",
                         "แอดมินพิมพ์เอง", False, "api-c")
        db.commit()
        r = client.post(f"/site-sync/{sid3}/reject", json={"note": "ไม่เอา"})
        check(7, "ปฏิเสธสำเร็จ", r.status_code == 200, r.text[:200])
        r = client.post(f"/site-sync/{sid3}/approve", json={})
        check(7, "ปฏิเสธแล้วอนุมัติไม่ได้ (409)", r.status_code == 409, r.text[:200])
        now = db.execute(text("select detail->>'philosophy' from web.site_courses where id=:i"),
                         {"i": course_id}).scalar_one()
        check(7, "การปฏิเสธไม่แตะข้อมูลที่เผยแพร่", now == "แอดมินพิมพ์เอง", now)

        # ── 8. อ่านไม่เจอ ไม่ใช่คำสั่งลบ ─────────────────────────────
        sid4 = stage_row(db, course_id, "detail.philosophy", None, "แอดมินพิมพ์เอง",
                         False, "api-d", new_status="missing")
        db.commit()
        r = client.post(f"/site-sync/{sid4}/approve", json={})
        check(8, "อนุมัติรายการ missing ไม่ได้ (409)", r.status_code == 409, r.text[:200])
        check(8, "บอกเหตุผลชัดว่าไม่ใช่คำสั่งลบ",
              "ไม่ใช่คำสั่งลบ" in r.text, r.text[:200])

        # ── 9. ช่องที่มีค่า null ต้องย้อนกลับเป็น null ไม่ใช่ลบทิ้ง ──
        key = f"ช่องว่าง {RUN}"
        db.execute(text("""update web.site_courses
                           set detail = jsonb_set(coalesce(detail,'{}'::jsonb),
                               array[:k], 'null'::jsonb, true) where id=:i"""),
                   {"k": key, "i": course_id})
        db.commit()
        sid5 = stage_row(db, course_id, f"detail.{key}", "มีค่าแล้ว", None, False, "api-e")
        db.commit()
        r = client.post(f"/site-sync/{sid5}/approve", json={})
        check(9, "อนุมัติช่องที่เดิมเป็น null ได้", r.status_code == 200, r.text[:200])
        hid = r.json()["history_id"]
        r = client.post(f"/site-sync/history/{hid}/revert", json={})
        check(9, "ย้อนคืนได้", r.status_code == 200, r.text[:200])
        has_key, is_null = db.execute(text("""select detail ? :k, detail->:k = 'null'::jsonb
                                              from web.site_courses where id=:i"""),
                                      {"k": key, "i": course_id}).first()
        check(9, "ช่องยังอยู่และกลับเป็น null ไม่ได้ถูกลบ",
              has_key is True and is_null is True, (has_key, is_null))

        # ── 10. เส้นทางปิดสำหรับคนที่ไม่ได้ล็อกอิน ───────────────────
        for path, method in (("/site-sync/pending", "get"),
                             (f"/site-sync/{sid2}/approve", "post"),
                             ("/site-sync/links", "post")):
            resp = (guard.get(path) if method == "get" else guard.post(path, json={}))
            check(10, f"{method.upper()} {path} ต้องไม่ให้ผ่าน",
                  resp.status_code in (401, 403), resp.status_code)

    finally:
        db.rollback()
        db.execute(text("update web.site_courses set detail = cast(:d as jsonb) where id=:i"),
                   {"d": json.dumps(before_detail, ensure_ascii=False), "i": course_id})
        db.execute(text("""update web.site_course_links set unlinked_at = clock_timestamp(),
                           unlinked_by = :a where source_program_id = :s
                             and unlinked_at is null"""), {"a": ACTOR, "s": SRC_ID})
        db.commit()
        after = db.execute(text("select detail from web.site_courses where id=:i"),
                           {"i": course_id}).scalar_one() or {}
        same = json.dumps(after, sort_keys=True) == json.dumps(before_detail, sort_keys=True)
        print(f"\nคืนค่าฐานทดสอบกลับเป็นเดิม: {'เรียบร้อย' if same else 'ไม่ตรง — ต้องดูด้วยมือ'}")
        client.close()
        guard.close()
        db.close()
        if not same:
            return 1

    print("\nผ่านทั้งหมด")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    return run(ap.parse_args(argv).database_url)


if __name__ == "__main__":
    sys.exit(main())
