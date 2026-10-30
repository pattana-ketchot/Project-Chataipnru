"""
คิวรอตรวจข้อมูลหลักสูตรจากเว็บคณะ — ฝั่งที่ API เรียก

ทำไมโค้ดชุดนี้ไม่ใช้ร่วมกับ pipeline/web/site_sync.py
-----------------------------------------------------
สองที่รันคนละคอนเทนเนอร์และคนละไดรเวอร์ · งาน batch ที่ดึงเว็บใช้ psycopg ตรง ๆ
ส่วน backend ใช้ SQLAlchemy session เดียวกับเส้นทางอื่นทั้งระบบ · รูปแบบเดียวกับที่
crawl_review ทำอยู่แล้ว (บริการใน backend กับ pipeline/crawl/approve.py คนละตัว)
สิ่งที่ต้องตรงกันคือ "กติกา" ซึ่งถูกบังคับไว้ที่ฐานข้อมูลอีกชั้น ไม่ใช่แค่ในโค้ด

กติกาที่ชั้นนี้ยึด
-----------------
* ไม่เขียนทับโดยไม่ตรวจ — ค่าที่เผยแพร่ต้องตรงกับค่าเดิมที่บันทึกไว้ตอนสร้างรายการ
  ทั้ง "ค่า" และ "มีช่องนี้อยู่ไหม" ไม่งั้นถือว่าขัดแย้ง
* "อ่านไม่เจอ" (missing) อนุมัติไม่ได้ · "ไม่มีช่อง" ต่างจาก "ช่องเป็น null"
* ประวัติเพิ่มอย่างเดียว การย้อนคืนคือการเพิ่มแถวใหม่
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

TOP_LEVEL = {"title", "description", "careers"}
ARRAY_COLUMNS = {"careers"}


class SyncError(Exception):
    def __init__(self, status_code: int, detail: str, extra: dict | None = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.extra = extra or {}


def canon(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def value_hash(value) -> str:
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def _course_field(row, field_key: str):
    """คืน (ค่า, ไม่มีช่องนี้) ของหลักสูตรหนึ่งแถว"""
    if field_key in TOP_LEVEL:
        return getattr(row, field_key), False
    key = field_key.split(".", 1)[1]
    detail = row.detail or {}
    return detail.get(key), key not in detail


def _write_field(db: Session, course_id, field_key: str, value, absent: bool) -> None:
    if field_key in TOP_LEVEL:
        assert field_key in ("title", "description", "careers"), field_key
        if field_key in ARRAY_COLUMNS:
            db.execute(text("update web.site_courses set careers = :v, "
                            "updated_at = clock_timestamp() where id = :id"),
                       {"v": list(value or []), "id": course_id})
        else:
            db.execute(text(f"update web.site_courses set {field_key} = :v, "  # noqa: S608
                            "updated_at = clock_timestamp() where id = :id"),
                       {"v": value, "id": course_id})
        return
    key = field_key.split(".", 1)[1]
    if absent:
        # เดิมไม่มีช่องนี้ ต้องลบคีย์ทิ้ง ไม่ใช่เขียน null ค้างไว้
        db.execute(text("update web.site_courses set detail = coalesce(detail,'{}'::jsonb) - :k, "
                        "updated_at = clock_timestamp() where id = :id"),
                   {"k": key, "id": course_id})
        return
    db.execute(text("""update web.site_courses
                       set detail = jsonb_set(coalesce(detail,'{}'::jsonb),
                                              array[:k], cast(:v as jsonb), true),
                           updated_at = clock_timestamp()
                       where id = :id"""),
               {"k": key, "v": canon(value), "id": course_id})


# ── อ่าน ────────────────────────────────────────────────────────────────
def pending(db: Session, limit: int = 50, offset: int = 0) -> dict:
    total = db.execute(text("""select count(*) from web.site_course_staging
                               where status in ('pending', 'conflict')""")).scalar_one()
    rows = db.execute(text("""
        select s.id, s.source_program_id, s.site_course_id, c.title as course_title,
               s.field_key, s.new_status, s.new_value, s.old_value, s.old_absent,
               s.source_url, s.fetched_at, s.parsed_at, s.evidence, s.status, s.created_at
        from web.site_course_staging s
        left join web.site_courses c on c.id = s.site_course_id
        where s.status in ('pending', 'conflict')
        order by s.created_at desc
        limit :limit offset :offset"""), {"limit": limit, "offset": offset}).mappings().all()
    return {"total": total, "items": [dict(r) for r in rows]}


def detail(db: Session, staging_id: uuid.UUID) -> dict:
    row = db.execute(text("""
        select s.*, c.title as course_title
        from web.site_course_staging s
        left join web.site_courses c on c.id = s.site_course_id
        where s.id = :id"""), {"id": staging_id}).mappings().first()
    if row is None:
        raise SyncError(404, "ไม่พบรายการนี้")
    return dict(row)


def links(db: Session) -> list[dict]:
    rows = db.execute(text("""
        select l.id, l.source_program_id, l.site_course_id, c.title as course_title,
               l.level_th, l.confirmed_by, l.confirmed_at, l.note
        from web.site_course_links l
        join web.site_courses c on c.id = l.site_course_id
        where l.unlinked_at is null
        order by l.confirmed_at desc""")).mappings().all()
    return [dict(r) for r in rows]


def history(db: Session, course_id: uuid.UUID, limit: int = 50) -> list[dict]:
    rows = db.execute(text("""
        select id, site_course_id, field_key, before_value, after_value,
               before_absent, after_absent, action, actor, acted_at
        from web.site_course_history
        where site_course_id = :id
        order by acted_at desc limit :limit"""),
        {"id": course_id, "limit": limit}).mappings().all()
    return [dict(r) for r in rows]


# ── ข้อเสนอการจับคู่ ────────────────────────────────────────────────────
_NOISE = re.compile(r"\(.*?\)|สาขาวิชา|หลักสูตร|ปริญญาตรี|ปริญญาโท|ปริญญาเอก|\s+")


def _norm(s: str | None) -> str:
    return _NOISE.sub("", s or "")


def _similar(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if short in long_:
        return 0.9
    common = sum(min(a.count(c), b.count(c)) for c in set(a))
    return round(2 * common / (len(a) + len(b)), 3)


def proposals(db: Session) -> list[dict]:
    """
    จัดอันดับหลักสูตรที่น่าจะคู่กับหน้าเว็บแต่ละหน้าที่ยังไม่ได้ผูก

    อ่านชื่อและระดับจาก "ค่าที่รออยู่ในคิว" ไม่ได้ออกไปดึงเว็บเอง
    และไม่เขียนอะไรลงฐานข้อมูล — เป็นแค่ข้อเสนอให้คนอ่าน
    """
    rows = db.execute(text("""
        select source_program_id,
               max(new_value #>> '{}') filter (where field_key = 'title')        as title,
               max(new_value #>> '{}') filter (where field_key = 'detail.level')  as level
        from web.site_course_staging
        where status = 'pending' and site_course_id is null
        group by source_program_id
        order by source_program_id""")).mappings().all()
    courses = db.execute(text("select id, title, detail from web.site_courses")).mappings().all()

    out = []
    for r in rows:
        level = r["level"]
        nt = _norm(r["title"])
        cands = []
        for c in courses:
            c_level = (c["detail"] or {}).get("level")
            # ระดับต้องไม่ขัดกัน — หน้าปริญญาโทไม่เสนอให้คู่กับหลักสูตรตรี
            if level and c_level and level != c_level:
                continue
            score = _similar(nt, _norm(c["title"]))
            if score <= 0:
                continue
            cands.append({"site_course_id": str(c["id"]), "title": c["title"],
                          "level": c_level, "score": score})
        cands.sort(key=lambda x: -x["score"])
        top = cands[:3]
        if not top:
            reason = "ไม่มีหลักสูตรในระบบที่ระดับตรงกัน — ต้องให้คนตัดสิน"
        elif len(top) > 1 and top[0]["score"] - top[1]["score"] < 0.08:
            reason = "คะแนนอันดับ 1 กับ 2 ใกล้กัน ถือว่ากำกวม — ต้องให้คนตัดสิน"
        else:
            reason = "มีตัวเลือกที่คะแนนนำชัด แต่ยังต้องให้คนยืนยันก่อนใช้"
        out.append({"source_program_id": r["source_program_id"],
                    "source_title": r["title"], "source_level": level,
                    "candidates": top, "reason": reason, "needs_confirmation": True})
    return out


# ── ตัดสินใจ ────────────────────────────────────────────────────────────
def confirm_link(db: Session, source_program_id: str, site_course_id: uuid.UUID,
                 level_th: str | None, actor: str, note: str | None = None) -> dict:
    """
    ยืนยันการผูกหน้าเว็บคณะกับหลักสูตรในระบบ — เป็นการตัดสินใจของคนเสมอ

    ตรวจก่อนผูกสามอย่าง เพราะการผูกผิดจะพาข้อมูลของสาขาหนึ่งไปทับอีกสาขา
    และกรณีโท–เอกเป็นสาขาชื่อเดียวกันคนละหลักสูตร
    """
    course = db.execute(text("select id, title, detail from web.site_courses where id = :id"),
                        {"id": site_course_id}).mappings().first()
    if course is None:
        raise SyncError(404, "ไม่พบหลักสูตรปลายทาง")

    target_level = (course["detail"] or {}).get("level")
    source_level = level_th or db.execute(text("""
        select max(new_value #>> '{}') filter (where field_key = 'detail.level')
        from web.site_course_staging
        where source_program_id = :s and status = 'pending'"""),
        {"s": source_program_id}).scalar()

    if not source_level or not target_level:
        missing = "หน้าเว็บคณะ" if not source_level else "หลักสูตรในระบบ"
        raise SyncError(409, f"ข้อมูลระดับยังไม่พอให้ยืนยัน — {missing} ไม่ได้ระบุระดับ "
                             "กรุณาตรวจเพิ่มก่อนผูก")
    if source_level != target_level:
        raise SyncError(409, f"ระดับไม่ตรงกัน — หน้าเว็บคณะเป็น {source_level} "
                             f"แต่หลักสูตรที่เลือกเป็น {target_level}")

    dup = db.execute(text("""
        select source_program_id, site_course_id from web.site_course_links
        where unlinked_at is null and (source_program_id = :s or site_course_id = :c)"""),
        {"s": source_program_id, "c": site_course_id}).mappings().first()
    if dup is not None:
        if dup["source_program_id"] == source_program_id:
            raise SyncError(409, f"หน้า id={source_program_id} ถูกผูกไว้แล้ว "
                                 "ถ้าจะเปลี่ยนต้องยกเลิกการผูกเดิมก่อน")
        raise SyncError(409, f"หลักสูตร {course['title']!r} ถูกผูกกับหน้า "
                             f"id={dup['source_program_id']} อยู่แล้ว")
    row = db.execute(text("""
        insert into web.site_course_links
            (source_program_id, site_course_id, level_th, confirmed_by, note)
        values (:src, :cid, :lvl, :actor, :note)
        returning id, confirmed_at"""),
        {"src": source_program_id, "cid": site_course_id, "lvl": level_th,
         "actor": actor, "note": note}).mappings().first()
    # รายการในคิวที่ยังไม่มีปลายทาง ให้ผูกตามไปด้วย จะได้กดอนุมัติได้
    db.execute(text("""update web.site_course_staging set site_course_id = :cid
                       where source_program_id = :src and site_course_id is null
                         and status = 'pending'"""),
               {"cid": site_course_id, "src": source_program_id})
    db.commit()
    return dict(row)


def reject(db: Session, staging_id: uuid.UUID, actor: str, note: str | None = None) -> dict:
    row = db.execute(text("""select status from web.site_course_staging
                             where id = :id for update"""), {"id": staging_id}).first()
    if row is None:
        db.rollback()
        raise SyncError(404, "ไม่พบรายการนี้")
    if row[0] not in ("pending", "conflict"):
        db.rollback()
        raise SyncError(409, f"รายการนี้สถานะ {row[0]} ตัดสินไปแล้ว")
    db.execute(text("""update web.site_course_staging
                       set status = 'rejected', decided_by = :actor,
                           decided_at = clock_timestamp(), decision_note = :note
                       where id = :id"""),
               {"id": staging_id, "actor": actor, "note": note})
    db.commit()
    return {"status": "rejected"}


def approve(db: Session, staging_id: uuid.UUID, actor: str, note: str | None = None) -> dict:
    row = db.execute(text("""
        select site_course_id, field_key, new_status, new_value, old_value,
               old_absent, old_value_hash, status
        from web.site_course_staging where id = :id for update"""),
        {"id": staging_id}).mappings().first()
    if row is None:
        db.rollback()
        raise SyncError(404, "ไม่พบรายการนี้")
    if row["status"] != "pending":
        db.rollback()
        raise SyncError(409, f"รายการนี้สถานะ {row['status']} ไม่ใช่ pending")
    if row["new_status"] == "missing":
        db.rollback()
        raise SyncError(409, "อ่านไม่เจอ ไม่ใช่คำสั่งลบ — อนุมัติไม่ได้")
    if row["site_course_id"] is None:
        db.rollback()
        raise SyncError(409, "ยังไม่ได้ยืนยันการผูกสาขา")

    course = db.execute(text("""select title, description, careers, detail
                                from web.site_courses where id = :id for update"""),
                        {"id": row["site_course_id"]}).first()
    if course is None:
        db.rollback()
        raise SyncError(404, "หลักสูตรปลายทางถูกลบไปแล้ว")

    current, current_absent = _course_field(course, row["field_key"])
    if value_hash(current) != row["old_value_hash"] or current_absent != row["old_absent"]:
        db.execute(text("update web.site_course_staging set status='conflict' where id=:id"),
                   {"id": staging_id})
        db.commit()
        raise SyncError(409, "ค่าเดิมถูกแก้ระหว่างรอตรวจ", {
            "conflict": {"value_when_fetched": row["old_value"],
                         "value_now": current,
                         "value_proposed": row["new_value"]}})

    _write_field(db, row["site_course_id"], row["field_key"], row["new_value"], False)
    hist = db.execute(text("""
        insert into web.site_course_history
            (site_course_id, field_key, before_value, after_value,
             before_absent, after_absent, staging_id, action, actor)
        values (:cid, :fk, cast(:before as jsonb), cast(:after as jsonb),
                :babs, false, :sid, 'approve', :actor)
        returning id"""),
        {"cid": row["site_course_id"], "fk": row["field_key"], "before": canon(current),
         "after": canon(row["new_value"]), "babs": current_absent,
         "sid": staging_id, "actor": actor}).scalar_one()
    db.execute(text("""update web.site_course_staging
                       set status='approved', decided_by=:actor,
                           decided_at=clock_timestamp(), decision_note=:note
                       where id=:id"""),
               {"id": staging_id, "actor": actor, "note": note})
    db.commit()
    return {"status": "approved", "history_id": str(hist)}


def revert(db: Session, history_id: uuid.UUID, actor: str) -> dict:
    row = db.execute(text("""
        select site_course_id, field_key, before_value, after_value,
               before_absent, after_absent
        from web.site_course_history where id = :id"""),
        {"id": history_id}).mappings().first()
    if row is None:
        db.rollback()
        raise SyncError(404, "ไม่พบประวัติรายการนี้")

    course = db.execute(text("""select title, description, careers, detail
                                from web.site_courses where id = :id for update"""),
                        {"id": row["site_course_id"]}).first()
    if course is None:
        db.rollback()
        raise SyncError(404, "หลักสูตรปลายทางถูกลบไปแล้ว")

    current, current_absent = _course_field(course, row["field_key"])
    if value_hash(current) != value_hash(row["after_value"]) or current_absent != row["after_absent"]:
        db.rollback()
        raise SyncError(409, "ค่าถูกแก้หลังการอนุมัติ ย้อนคืนทับไม่ได้", {
            "conflict": {"value_after_approve": row["after_value"],
                         "value_now": current,
                         "value_to_restore": row["before_value"]}})

    _write_field(db, row["site_course_id"], row["field_key"],
                 row["before_value"], row["before_absent"])
    db.execute(text("""
        insert into web.site_course_history
            (site_course_id, field_key, before_value, after_value,
             before_absent, after_absent, action, actor)
        values (:cid, :fk, cast(:before as jsonb), cast(:after as jsonb),
                :babs, :aabs, 'revert', :actor)"""),
        {"cid": row["site_course_id"], "fk": row["field_key"],
         "before": canon(row["after_value"]), "after": canon(row["before_value"]),
         "babs": row["after_absent"], "aabs": row["before_absent"], "actor": actor})
    db.commit()
    return {"status": "reverted"}
