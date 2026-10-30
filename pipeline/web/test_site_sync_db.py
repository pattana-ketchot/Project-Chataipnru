"""
ทดสอบคิวรอตรวจกับฐานข้อมูลจริง — รันบนฐานทดสอบเท่านั้น

    python -m pipeline.web.test_site_sync_db --database-url postgresql://.../course_advisor_test

กติกาความปลอดภัยของสคริปต์นี้
-----------------------------
* ปฏิเสธการรันถ้าชื่อฐานข้อมูลไม่ได้ลงท้ายด้วย _test
* แตะหลักสูตรเดียว (ตัวแรกที่เจอ) และคืนค่าเดิมกลับให้ครบตอนจบ พร้อมตรวจว่าคืนแล้วจริง
* ลบเฉพาะแถวในตารางคิว/ประวัติที่สคริปต์นี้สร้างเอง
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import psycopg  # noqa: E402

from pipeline.web.site_sync import (  # noqa: E402
    Change, approve, canon, changes_for, load_courses, revert, stage_changes, value_hash,
)

ACTOR = "test-runner@example.com"
SRC_ID = "999999"   # เลข id สมมติ ไม่ชนกับของจริงบนเว็บคณะ
URL = "https://sci.pnru.ac.th/program_detail.php?id=999999"

# ตารางคิวกับประวัติเป็นของที่ "เพิ่มอย่างเดียว" สคริปต์นี้จึงไม่ลบแถวที่สร้างไว้
# แต่ใส่รหัสประจำรอบลงใน change_hash แทน เพื่อให้รันซ้ำได้โดยไม่ชน unique index
RUN = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def page_for(pid: str, philosophy: str) -> dict:
    return {
        "source_program_id": pid, "source_url": URL, "status": "ok",
        "fetched_at": None, "parsed_at": "2026-10-30T10:00:00+00:00",
        "source": "replay", "http_status": None, "notes": [],
        "fields": {"philosophy": {"status": "found", "value": philosophy, "note": None}},
    }


def restore(conn, course_id, before_detail):
    """
    คืนค่าหลักสูตรที่ยืมมาทดสอบกลับเป็นเดิม

    ไม่ลบแถวในคิวและประวัติ เพราะสองตารางนั้นออกแบบให้เพิ่มอย่างเดียว และ role ที่ใช้จริง
    ก็ไม่มีสิทธิ์ลบ — การทดสอบจึงต้องอยู่ในขอบเขตสิทธิ์เดียวกับของจริง
    """
    conn.rollback()   # เผื่อถูกเรียกตอนธุรกรรมก่อนหน้าพัง จะได้คืนค่าได้จริง
    with conn.cursor() as cur:
        cur.execute("update web.site_courses set detail = %s::jsonb where id = %s",
                    (canon(before_detail), course_id))
        cur.execute("""update web.site_course_links set unlinked_at = clock_timestamp(),
                       unlinked_by = %s where source_program_id = %s and unlinked_at is null""",
                    (ACTOR, SRC_ID))
    conn.commit()


def run(url: str) -> int:
    name = urlparse(url).path.lstrip("/")
    if not name.endswith("_test"):
        raise SystemExit(f"ปฏิเสธ: ฐานข้อมูล {name!r} ไม่ได้ลงท้ายด้วย _test")

    with psycopg.connect(url) as conn:
        courses = load_courses(conn)
        course = courses[0]
        course_id = str(course["id"])
        before_detail = course["detail"] or {}
        print(f"ใช้หลักสูตร {course['title']!r} ({course_id}) · ช่องที่ทดสอบ detail.philosophy\n")

        try:
            restore(conn, course_id, before_detail)

            # ผูกสาขาแบบที่ "คน" ยืนยัน — สคริปต์นี้ทำแทนเพื่อทดสอบขั้นถัดไปเท่านั้น
            with conn.cursor() as cur:
                cur.execute("""insert into web.site_course_links
                                 (source_program_id, site_course_id, level_th, confirmed_by, note)
                               values (%s, %s, %s, %s, 'สร้างโดยสคริปต์ทดสอบ')""",
                            (SRC_ID, course_id, (before_detail or {}).get("level"), ACTOR))
            conn.commit()
            links = {SRC_ID: course_id}

            # ── 1. รันซ้ำด้วยข้อมูลเดิมต้องไม่เกิดคิวซ้ำ ──────────────────
            fresh = dict(before_detail)
            page = page_for(SRC_ID, f"ปรัชญาใหม่จากเว็บคณะ {RUN}")
            ch1 = changes_for(page, {**course, "detail": fresh})
            r1 = stage_changes(conn, ch1, links)
            r2 = stage_changes(conn, changes_for(page, {**course, "detail": fresh}), links)
            check(1, "รอบแรกเข้าคิว", r1["inserted"] == 1, r1)
            check(1, "รอบสองด้วยข้อมูลเดิม ไม่เพิ่มคิวซ้ำ",
                  r2["inserted"] == 0 and r2["skipped"] == 1, r2)

            with conn.cursor() as cur:
                cur.execute("""select id, old_value, new_value, fetched_at, parsed_at, evidence
                               from web.site_course_staging
                               where source_program_id = %s and status = 'pending'
                                 and field_key = 'detail.philosophy' and new_status = 'found'
                                 and change_hash = %s""",
                            (SRC_ID, ch1[0].change_hash))
                rows = cur.fetchall()
            check(1, "มีรายการรอตรวจแถวเดียว", len(rows) == 1, len(rows))
            staging_id, old_v, new_v, fetched_at, parsed_at, evidence = rows[0]
            check(1, "เก็บค่าเดิมและค่าใหม่ไว้ทั้งคู่",
                  new_v == f"ปรัชญาใหม่จากเว็บคณะ {RUN}", (old_v, new_v))
            check(1, "ผลจากการอ่านไฟล์ซ้ำ ไม่มีเวลาโหลดจริง",
                  fetched_at is None and parsed_at is not None, (fetched_at, parsed_at))
            check(1, "หลักฐานไม่อ้างว่าเว็บตอบ 200",
                  evidence.get("http_status") is None and evidence.get("mode") == "replay", evidence)

            # ── 2. ข้อมูลที่เผยแพร่ต้องยังไม่ถูกแตะ ───────────────────────
            with conn.cursor() as cur:
                cur.execute("select detail from web.site_courses where id = %s", (course_id,))
                now_detail = cur.fetchone()[0] or {}
            check(2, "ระหว่างรอตรวจ ข้อมูลที่เผยแพร่ไม่เปลี่ยน",
                  now_detail.get("philosophy") == (before_detail or {}).get("philosophy"),
                  now_detail.get("philosophy"))

            # ── 3. อ่านไม่เจอ ห้ามอนุมัติ ────────────────────────────────
            miss = Change(SRC_ID, "detail.philosophy", "missing", None,
                          (before_detail or {}).get("philosophy"),
                          "philosophy" not in (before_detail or {}),
                          value_hash((before_detail or {}).get("philosophy")),
                          f"hash-missing-{RUN}", URL, None, "2026-10-30T10:00:00+00:00", {})
            stage_changes(conn, [miss], links)
            with conn.cursor() as cur:
                cur.execute("""select id from web.site_course_staging
                               where source_program_id = %s and change_hash = %s""",
                            (SRC_ID, f"hash-missing-{RUN}"))
                miss_id = str(cur.fetchone()[0])
            res = approve(conn, miss_id, ACTOR)
            check(3, "อนุมัติรายการ missing ไม่ได้", res["ok"] is False, res)
            blocked = False
            try:
                with conn.cursor() as cur:
                    cur.execute("""update web.site_course_staging set status='approved',
                                   decided_by=%s where id=%s""", (ACTOR, miss_id))
                conn.commit()
            except psycopg.errors.CheckViolation:
                conn.rollback()
                blocked = True
            check(3, "ต่อให้แก้สถานะตรง ๆ ฐานข้อมูลก็ไม่ยอม", blocked)

            # ── 4. แอดมินแก้ข้อมูลระหว่างรอตรวจ = ขัดแย้ง ────────────────
            with conn.cursor() as cur:
                cur.execute("""update web.site_courses
                               set detail = jsonb_set(coalesce(detail,'{}'::jsonb),
                                   '{philosophy}', %s::jsonb, true) where id = %s""",
                            (canon("แอดมินพิมพ์เองระหว่างรอตรวจ"), course_id))
            conn.commit()
            res = approve(conn, str(staging_id), ACTOR)
            check(4, "ตรวจเจอความขัดแย้ง ไม่เขียนทับ", res["ok"] is False, res)
            check(4, "บอกครบสามค่า", set(res["conflict"]) ==
                  {"value_when_fetched", "value_now", "value_proposed"}, res.get("conflict"))
            with conn.cursor() as cur:
                cur.execute("select detail->>'philosophy' from web.site_courses where id=%s",
                            (course_id,))
                check(4, "ค่าที่แอดมินพิมพ์ยังอยู่ครบ",
                      cur.fetchone()[0] == "แอดมินพิมพ์เองระหว่างรอตรวจ")
                cur.execute("select status from web.site_course_staging where id=%s", (staging_id,))
                check(4, "รายการถูกตั้งเป็น conflict", cur.fetchone()[0] == "conflict")

            # ── 5. อนุมัติตามปกติ แล้วย้อนคืนได้ ─────────────────────────
            cur_val = "แอดมินพิมพ์เองระหว่างรอตรวจ"
            ok_change = Change(SRC_ID, "detail.philosophy", "found", "ปรัชญาที่อนุมัติ",
                               cur_val, False, value_hash(cur_val), f"hash-approve-{RUN}",
                               URL, None, "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [ok_change], links)
            with conn.cursor() as cur:
                cur.execute("""select id from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-approve-{RUN}"))
                ok_id = str(cur.fetchone()[0])
            res = approve(conn, ok_id, ACTOR)
            check(5, "อนุมัติสำเร็จ", res["ok"] is True, res)
            with conn.cursor() as cur:
                cur.execute("select detail->>'philosophy' from web.site_courses where id=%s",
                            (course_id,))
                check(5, "ค่าใหม่ถูกเผยแพร่", cur.fetchone()[0] == "ปรัชญาที่อนุมัติ")
                cur.execute("""select before_value, after_value, actor, action
                               from web.site_course_history where id = %s""", (res["history_id"],))
                h = cur.fetchone()
                check(5, "ประวัติเก็บค่าก่อน-หลังและชื่อผู้อนุมัติ",
                      h[0] == cur_val and h[1] == "ปรัชญาที่อนุมัติ" and h[2] == ACTOR
                      and h[3] == "approve", h)

            res = revert(conn, res["history_id"], ACTOR)
            check(6, "ย้อนคืนสำเร็จ", res["ok"] is True, res)
            with conn.cursor() as cur:
                cur.execute("select detail->>'philosophy' from web.site_courses where id=%s",
                            (course_id,))
                check(6, "ค่ากลับไปเป็นก่อนอนุมัติ", cur.fetchone()[0] == cur_val)
                cur.execute("""select count(*) from web.site_course_history
                               where site_course_id=%s and action='revert'""", (course_id,))
                check(6, "การย้อนคืนถูกบันทึกเป็นประวัติอีกแถว", cur.fetchone()[0] >= 1)

            # ── 7. รายการที่ถูกปฏิเสธ ห้ามกลับเข้าคิวรอบหน้า ─────────────
            rej = Change(SRC_ID, "detail.philosophy", "found", "ค่าที่จะถูกปฏิเสธ",
                         cur_val, False, value_hash(cur_val), f"hash-reject-{RUN}",
                         URL, None, "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [rej], links)
            with conn.cursor() as cur:
                cur.execute("""update web.site_course_staging
                               set status='rejected', decided_by=%s, decided_at=clock_timestamp()
                               where source_program_id=%s and change_hash=%s""",
                            (ACTOR, SRC_ID, f"hash-reject-{RUN}"))
            conn.commit()
            again = stage_changes(conn, [rej], links)
            check(7, "รันซ้ำแล้วรายการที่ปฏิเสธไปไม่กลับเข้าคิว",
                  again["inserted"] == 0 and again["skipped"] == 1, again)
            with conn.cursor() as cur:
                cur.execute("""select count(*) from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-reject-{RUN}"))
                check(7, "ยังมีแถวเดียวเหมือนเดิม", cur.fetchone()[0] == 1)

            # รายการที่เป็น conflict ก็เหมือนกัน (ข้อ 4 ตั้งสถานะไว้แล้ว)
            same_as_conflict = Change(SRC_ID, "detail.philosophy", "found",
                                      f"ปรัชญาใหม่จากเว็บคณะ {RUN}",
                                      ch1[0].old_value, ch1[0].old_absent,
                                      ch1[0].old_value_hash,
                                      ch1[0].change_hash, URL, None,
                                      "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            again2 = stage_changes(conn, [same_as_conflict], links)
            check(7, "รายการที่ขัดแย้งก็ไม่กลับเข้าคิวซ้ำ", again2["inserted"] == 0, again2)

            # ── 8. ย้อนคืนต้องตรวจความขัดแย้งก่อน ────────────────────────
            ok2 = Change(SRC_ID, "detail.philosophy", "found", "ค่าที่อนุมัติรอบสอง",
                         cur_val, False, value_hash(cur_val), f"hash-approve2-{RUN}",
                         URL, None, "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [ok2], links)
            with conn.cursor() as cur:
                cur.execute("""select id from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-approve2-{RUN}"))
                ok2_id = str(cur.fetchone()[0])
            res2 = approve(conn, ok2_id, ACTOR)
            check(8, "อนุมัติรอบสองสำเร็จ", res2["ok"] is True, res2)

            with conn.cursor() as cur:  # มีคนมาแก้ทับหลังอนุมัติ
                cur.execute("""update web.site_courses
                               set detail = jsonb_set(coalesce(detail,'{}'::jsonb),
                                   '{philosophy}', %s::jsonb, true) where id = %s""",
                            (canon("แอดมินแก้ทับหลังอนุมัติ"), course_id))
            conn.commit()
            bad = revert(conn, res2["history_id"], ACTOR)
            check(8, "ย้อนคืนทับของใหม่ไม่ได้", bad["ok"] is False, bad)
            check(8, "บอกครบสามค่าเหมือนตอนอนุมัติ", set(bad["conflict"]) ==
                  {"value_after_approve", "value_now", "value_to_restore"}, bad.get("conflict"))
            with conn.cursor() as cur:
                cur.execute("select detail->>'philosophy' from web.site_courses where id=%s",
                            (course_id,))
                check(8, "ค่าที่แก้ทับยังอยู่ครบ",
                      cur.fetchone()[0] == "แอดมินแก้ทับหลังอนุมัติ")

            # ── 9. ประวัติแก้ไม่ได้ ──────────────────────────────────────
            blocked_update = blocked_delete = False
            try:
                with conn.cursor() as cur:
                    cur.execute("update web.site_course_history set actor='คนอื่น' where id=%s",
                                (res2["history_id"],))
                conn.commit()
            except Exception:
                conn.rollback()
                blocked_update = True
            try:
                with conn.cursor() as cur:
                    cur.execute("delete from web.site_course_history where id=%s",
                                (res2["history_id"],))
                conn.commit()
            except Exception:
                conn.rollback()
                blocked_delete = True
            check(9, "แก้แถวประวัติไม่ได้", blocked_update)
            check(9, "ลบแถวประวัติไม่ได้", blocked_delete)
            with conn.cursor() as cur:
                cur.execute("select actor from web.site_course_history where id=%s",
                            (res2["history_id"],))
                check(9, "ชื่อผู้ทำในประวัติยังเป็นคนเดิม", cur.fetchone()[0] == ACTOR)

            # ── 10. careers เป็น text[] ไม่ใช่ jsonb ─────────────────────
            with conn.cursor() as cur:
                cur.execute("select careers from web.site_courses where id=%s", (course_id,))
                careers_before = cur.fetchone()[0]
            new_careers = list(careers_before or []) + [f"อาชีพทดสอบ {RUN}"]
            cch = Change(SRC_ID, "careers", "found", new_careers, careers_before,
                         False, value_hash(careers_before), f"hash-careers-{RUN}", URL, None,
                         "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [cch], links)
            with conn.cursor() as cur:
                cur.execute("""select id from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-careers-{RUN}"))
                c_id = str(cur.fetchone()[0])
            rc = approve(conn, c_id, ACTOR)
            check(10, "อนุมัติช่อง careers สำเร็จ", rc["ok"] is True, rc)
            with conn.cursor() as cur:
                cur.execute("""select pg_typeof(careers)::text, careers
                               from web.site_courses where id=%s""", (course_id,))
                typ, val = cur.fetchone()
                check(10, "ชนิดคอลัมน์ยังเป็น text[] ไม่ได้กลายเป็นข้อความ JSON",
                      typ == "text[]", typ)
                check(10, "ค่าที่เขียนเป็นลิสต์จริง อ่านกลับมาได้ครบ",
                      val == new_careers, val)
            rv = revert(conn, rc["history_id"], ACTOR)
            check(10, "ย้อนคืน careers ได้", rv["ok"] is True, rv)
            with conn.cursor() as cur:
                cur.execute("select careers from web.site_courses where id=%s", (course_id,))
                check(10, "careers กลับเป็นค่าเดิม", cur.fetchone()[0] == careers_before)

            # ── 11. ช่องที่ "เดิมไม่มี" ต้องย้อนคืนด้วยการลบคีย์ ไม่ใช่เขียน null ──
            key = f"ชื่อช่องใหม่ {RUN}"
            fk = f"detail.{key}"
            with conn.cursor() as cur:   # ยืนยันว่าเดิมไม่มีคีย์นี้จริง
                cur.execute("select detail ? %s from web.site_courses where id=%s",
                            (key, course_id))
                check(11, "ก่อนเริ่ม ช่องนี้ยังไม่มีในข้อมูล", cur.fetchone()[0] is False)
            newfield = Change(SRC_ID, fk, "found", "ค่าของช่องใหม่", None, True,
                              value_hash(None), f"hash-newfield-{RUN}", URL, None,
                              "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [newfield], links)
            with conn.cursor() as cur:
                cur.execute("""select id, old_absent from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-newfield-{RUN}"))
                nf_id, nf_absent = cur.fetchone()
            check(11, "คิวจำไว้ว่าเดิมไม่มีช่องนี้", nf_absent is True, nf_absent)

            rn = approve(conn, str(nf_id), ACTOR)
            check(11, "อนุมัติช่องใหม่สำเร็จ", rn["ok"] is True, rn)
            with conn.cursor() as cur:
                cur.execute("select detail->>%s from web.site_courses where id=%s",
                            (key, course_id))
                check(11, "ช่องใหม่ถูกเขียนลงไป", cur.fetchone()[0] == "ค่าของช่องใหม่")
                cur.execute("""select before_absent, after_absent
                               from web.site_course_history where id=%s""", (rn["history_id"],))
                check(11, "ประวัติจำไว้ว่าก่อนหน้าไม่มีช่องนี้", cur.fetchone() == (True, False))

            rr = revert(conn, rn["history_id"], ACTOR)
            check(11, "ย้อนคืนสำเร็จ", rr["ok"] is True, rr)
            with conn.cursor() as cur:
                cur.execute("select detail ? %s from web.site_courses where id=%s",
                            (key, course_id))
                check(11, "ย้อนคืนแล้ว **คีย์หายไปจริง** ไม่ได้เหลือ null ค้างไว้",
                      cur.fetchone()[0] is False)

            # ช่องที่ "มีอยู่แต่ค่าเป็น null" ต้องย้อนกลับไปเป็น null ไม่ใช่ลบคีย์
            nkey = f"ช่องค่าว่าง {RUN}"
            nfk = f"detail.{nkey}"
            with conn.cursor() as cur:
                cur.execute("""update web.site_courses
                               set detail = jsonb_set(coalesce(detail,'{}'::jsonb), %s,
                                   'null'::jsonb, true) where id=%s""",
                            ("{" + nkey + "}", course_id))
            conn.commit()
            nullfield = Change(SRC_ID, nfk, "found", "ค่าที่เขียนทับ null", None, False,
                               value_hash(None), f"hash-nullfield-{RUN}", URL, None,
                               "2026-10-30T10:00:00+00:00", {"mode": "replay"})
            stage_changes(conn, [nullfield], links)
            with conn.cursor() as cur:
                cur.execute("""select id from web.site_course_staging
                               where source_program_id=%s and change_hash=%s""",
                            (SRC_ID, f"hash-nullfield-{RUN}"))
                nl_id = str(cur.fetchone()[0])
            rl = approve(conn, nl_id, ACTOR)
            check(11, "อนุมัติช่องที่เดิมเป็น null สำเร็จ", rl["ok"] is True, rl)
            rl2 = revert(conn, rl["history_id"], ACTOR)
            check(11, "ย้อนคืนสำเร็จ", rl2["ok"] is True, rl2)
            with conn.cursor() as cur:
                cur.execute("""select detail ? %s, detail->%s = 'null'::jsonb
                               from web.site_courses where id=%s""", (nkey, nkey, course_id))
                has_key, is_null = cur.fetchone()
                check(11, "ช่องนี้ยังอยู่และกลับเป็น null ไม่ได้ถูกลบทิ้ง",
                      has_key is True and is_null is True, (has_key, is_null))

        finally:
            restore(conn, course_id, before_detail)
            with conn.cursor() as cur:
                cur.execute("select detail from web.site_courses where id=%s", (course_id,))
                after = cur.fetchone()[0] or {}
            same = canon(after) == canon(before_detail or {})
            print(f"\nคืนค่าฐานทดสอบกลับเป็นเดิม: {'เรียบร้อย' if same else 'ไม่ตรง — ต้องดูด้วยมือ'}")
            if not same:
                return 1
    print("\nผ่านทั้งหมด")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    return run(ap.parse_args(argv).database_url)


if __name__ == "__main__":
    raise SystemExit(main())
