"""
คิวรอตรวจข้อมูลหลักสูตรจากเว็บคณะ — ขั้น B/C/H ตาม SITE_SYNC_SURVEY_2569-10-30.md

    python -m pipeline.web.site_sync propose  --input ผลอ่าน.json --database-url ...
    python -m pipeline.web.site_sync stage    --input ผลอ่าน.json --database-url ...

ขอบเขตของรอบนี้
---------------
สร้าง "ฉบับรอตรวจ" กับ "รายการเสนอจับคู่" เท่านั้น · ไม่แก้ข้อมูลที่เผยแพร่
ไม่มีหน้าจอ ไม่มีงานตั้งเวลา ไม่โหลด PDF/รูป ไม่เรียก AI
ฟังก์ชันอนุมัติและย้อนคืนเขียนไว้พร้อมใช้ แต่ต้องเรียกโดยคนที่ระบุชื่อเสมอ

กติกาที่ยึดไว้
--------------
* missing (อ่านไม่เจอ) ไม่ใช่คำสั่งลบ — สร้างรายการให้คนเห็นได้ แต่ฐานข้อมูลห้ามอนุมัติ
  และสร้างก็ต่อเมื่อ "ของเดิมมีค่าอยู่" เท่านั้น ถ้าไม่มีทั้งสองฝั่งก็ไม่ใช่เรื่อง
* empty (ต้นทางเว้นว่างจริง) เป็นการเปลี่ยนแปลงที่คนอนุมัติได้ถ้าตั้งใจ
* การผูกสาขาเป็นการตัดสินใจของคน โมดูลนี้ "เสนอ" ได้อย่างเดียว ไม่เขียน site_course_links เอง
* ปีหลักสูตรไม่อยู่ในช่องที่ sync — ต้องยืนยันจากเนื้อ PDF ในขั้นถัดไป
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

FOUND, EMPTY, MISSING = "found", "empty", "missing"

# ── ช่องของต้นทาง → ช่องของ web.site_courses ────────────────────────────
#
# ที่เลือกชื่อแบบนี้เพราะ
#   tuition_source_text  ค่าเล่าเรียนบนเว็บคณะเป็นข้อความอิสระ บางสาขาไม่มีตัวเลขเลย
#                        ส่วน detail.tuition_per_semester ที่เผยแพร่อยู่เป็นตัวเลขที่คนคัดมาแล้ว
#                        จึงไม่เอาข้อความดิบไปทับของที่คัดแล้ว แต่เก็บแยกไว้ให้คนเทียบ
#   philosophy / duration  ยังไม่มีช่องเดิมในระบบ ถือเป็นช่องใหม่
FIELD_MAP = {
    "title": "title",
    "description": "description",
    "careers": "careers",
    "qualifications": "detail.qualifications",
    "level_th": "detail.level",
    "lecturers": "detail.faculty",
    "documents": "detail.source_documents",
    "philosophy": "detail.philosophy",
    "duration": "detail.duration",
    "tuition": "detail.tuition_source_text",
}

TOP_LEVEL = {"title", "description", "careers"}

# careers เป็นคอลัมน์ text[] ของ PostgreSQL ไม่ใช่ jsonb — ต้องส่งเป็นลิสต์ตรง ๆ ไม่ใช่สตริง JSON
ARRAY_COLUMNS = {"careers"}


def to_site_shape(field_key: str, value):
    """
    แปลงค่าที่อ่านจากเว็บคณะให้เป็น "รูปแบบเดียวกับที่หน้าเว็บใช้อยู่"

    ทำไมต้องแปลงตรงนี้ ไม่ใช่ตอนอนุมัติ
    -----------------------------------
    ถ้าเก็บรูปแบบของต้นทางไว้ในคิว แล้วค่อยแปลงตอนเขียน คนที่กดตรวจจะเห็นคนละรูปแบบ
    กับของที่เผยแพร่ เทียบเก่า–ใหม่ไม่ได้ และการเทียบว่า "เปลี่ยนไหม" จะเพี้ยน
    เพราะเทียบคนละโครงสร้าง · แปลงตั้งแต่ตอนอ่านจึงทำให้สามอย่างตรงกันหมด
    คือค่าที่เก็บ ค่าที่แสดงให้ตรวจ และค่าที่เขียนลงจริง

    คณาจารย์ของหน้าเว็บใช้คีย์ name / email / image / image_path / positionTh
    ส่วนตัวอ่านคืน name / position / email / image_url — ต้องย้ายชื่อคีย์ให้ตรง
    image_path ปล่อยเป็น None เพราะรอบนี้ยังไม่โหลดรูปมาเก็บเอง รูปจึงชี้ไปเว็บคณะตรง ๆ
    """
    if value is None:
        return None
    if field_key == "detail.faculty":
        return [{"name": p.get("name"),
                 "email": p.get("email"),
                 "image": p.get("image_url"),
                 "image_path": None,          # ยังไม่ได้โหลดรูปมาเก็บเอง
                 "positionTh": p.get("position")} for p in value]
    if field_key == "detail.source_documents":
        # เอกสารของหน้าเว็บใช้คีย์ url / name — ตัวอ่านคืน url / label
        return [{"url": d.get("url"), "name": d.get("label")} for d in value]
    return value


def canon(value) -> str:
    """ลายนิ้วมือของค่าหนึ่งค่า — เรียงคีย์ให้คงที่ เพื่อให้ค่าเดิมได้ hash เดิมเสมอ"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def value_hash(value) -> str:
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def change_hash(field_key: str, old, new, new_status: str) -> str:
    """ลายนิ้วมือของ 'การเปลี่ยนแปลงหนึ่งอัน' — ใช้กันคิวซ้ำเมื่อรันข้อมูลเดิมอีกรอบ"""
    return hashlib.sha256(
        canon([field_key, new_status, old, new]).encode("utf-8")).hexdigest()


@dataclass
class Change:
    source_program_id: str
    field_key: str
    new_status: str
    new_value: object
    old_value: object
    old_absent: bool
    old_value_hash: str
    change_hash: str
    source_url: str
    fetched_at: str | None
    parsed_at: str | None
    evidence: dict = field(default_factory=dict)


# ── อ่านค่าที่เผยแพร่อยู่ ────────────────────────────────────────────────
def published_value(course: dict, field_key: str):
    """ค่าปัจจุบันของช่องหนึ่งใน web.site_courses · ไม่มีช่องนั้น = None"""
    if field_key in TOP_LEVEL:
        return course.get(field_key)
    assert field_key.startswith("detail."), field_key
    detail = course.get("detail") or {}
    return detail.get(field_key.split(".", 1)[1])


def published_absent(course: dict | None, field_key: str) -> bool:
    """
    ช่องนี้ "ไม่มีอยู่" ในข้อมูลที่เผยแพร่หรือเปล่า

    ต่างจากการมีช่องแต่ค่าเป็น null — ทั้งสองอย่างอ่านค่าออกมาได้ None เหมือนกัน
    แต่ตอนย้อนคืนต้องทำคนละอย่าง: ไม่มีช่อง = ลบคีย์ทิ้ง · มีช่องเป็น null = เขียน null กลับ
    คอลัมน์บนสุดของตารางมีอยู่เสมอ จึงไม่มีวันเป็น absent
    """
    if course is None:
        return True
    if field_key in TOP_LEVEL:
        return False
    return field_key.split(".", 1)[1] not in (course.get("detail") or {})


def snapshot(page: dict) -> dict:
    """แปลงผลอ่านหนึ่งหน้าเป็น {field_key: (status, value)} ตามชื่อช่องของเรา"""
    out = {}
    for src_key, field_key in FIELD_MAP.items():
        f = (page.get("fields") or {}).get(src_key)
        if f is None:
            continue
        out[field_key] = (f["status"], to_site_shape(field_key, f.get("value")))
    return out


def _without_nulls(v):
    """
    ตัดคีย์ที่ค่าเป็น null ออก — ใช้ **ตอนเทียบเท่านั้น** ไม่ใช่ค่าที่เก็บหรือเขียนลงจริง

    ทำไมต้องมี: ค่าที่เผยแพร่ถูกเขียนได้จากสองทาง — การอนุมัติในหน้านี้ กับหน้าแก้
    หลักสูตรของผู้ดูแล ซึ่งตัดคีย์ที่ไม่มีค่าออกตอนบันทึก ผลคือ `image_path: null`
    หายไปจากฐาน ทั้งที่ค่าที่แท้จริงเท่ากัน ถ้าเทียบตรง ๆ ระบบจะเห็นว่า "ต่าง"
    แล้วเสนอให้แก้ช่องคณาจารย์ซ้ำทุกรอบไปเรื่อย ๆ

    ตรวจพบจริง 3 พ.ย. 2569 กับ id=26 ที่อนุมัติคณาจารย์ไปแล้วแต่ยังถูกเสนอซ้ำ

    ความต่างที่เป็นเนื้อหาจริงยังจับได้เหมือนเดิม — ถ้าฝั่งหนึ่งมีค่าจริงอีกฝั่งเป็น null
    ตัด null ทิ้งแล้วสองฝั่งก็ยังไม่เท่ากันอยู่ดี
    """
    if isinstance(v, list):
        return [_without_nulls(x) for x in v]
    if isinstance(v, dict):
        return {k: _without_nulls(x) for k, x in v.items() if x is not None}
    return v


def same_value(a, b) -> bool:
    """เท่ากันในเชิงเนื้อหาไหม — มองข้ามคีย์ที่เป็น null ซึ่งไม่ได้บอกอะไร"""
    return canon(_without_nulls(a)) == canon(_without_nulls(b))


def changes_for(page: dict, course: dict | None) -> list[Change]:
    """
    เทียบค่าที่ดึงมากับค่าที่เผยแพร่ แล้วคืนเฉพาะช่องที่ต่างกัน

    หน้าที่อ่านไม่สำเร็จหรือโครงเปลี่ยน จะไม่สร้างรายการใด ๆ เลย — ความล้มเหลวของเรา
    ต้องไม่กลายเป็นข้อเสนอให้แก้ข้อมูลของเรา
    """
    if page.get("status") != "ok":
        return []

    ev = {
        "mode": page.get("source"),
        "http_status": page.get("http_status"),
        "page_status": page.get("status"),
        "notes": page.get("notes") or [],
    }
    out: list[Change] = []
    for field_key, (status, new_value) in snapshot(page).items():
        old_value = published_value(course, field_key) if course else None

        if status == MISSING:
            # อ่านไม่เจอ และของเดิมก็ไม่มี = ไม่ใช่เรื่อง · ถ้าของเดิมมีค่าอยู่ ให้คนเห็นว่าอ่านไม่เจอ
            # แต่ฐานข้อมูลห้ามอนุมัติแถวแบบนี้ (CHECK staging_missing_never_approved)
            if old_value in (None, "", [], {}):
                continue
            new_value = None
        elif same_value(old_value, new_value):
            continue  # ไม่ขยับ ไม่ต้องให้ใครตรวจ

        out.append(Change(
            source_program_id=page["source_program_id"],
            field_key=field_key,
            new_status=status,
            new_value=new_value,
            old_value=old_value,
            old_absent=published_absent(course, field_key),
            old_value_hash=value_hash(old_value),
            change_hash=change_hash(field_key, old_value, new_value, status),
            source_url=page["source_url"],
            fetched_at=page.get("fetched_at"),
            parsed_at=page.get("parsed_at"),
            evidence=ev,
        ))
    return out


# ── เสนอการจับคู่ (ไม่ยืนยันแทนคน) ───────────────────────────────────────
_NOISE = re.compile(r"\(.*?\)|สาขาวิชา|หลักสูตร|ปริญญาตรี|ปริญญาโท|ปริญญาเอก|\s+")


def norm_title(s: str | None) -> str:
    return _NOISE.sub("", s or "")


def _similar(a: str, b: str) -> float:
    """สัดส่วนตัวอักษรร่วม — พอสำหรับจัดอันดับผู้สมัคร ไม่ได้ใช้ตัดสินแทนคน"""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if short in long_:
        return 0.9
    common = sum((min(a.count(c), b.count(c)) for c in set(a)))
    return round(2 * common / (len(a) + len(b)), 3)


@dataclass
class Proposal:
    source_program_id: str
    source_title: str
    source_level: str | None
    candidates: list
    reason: str
    # ยืนยันแทนคนไม่ได้ ค่านี้เป็น True เสมอในรอบนี้
    needs_confirmation: bool = True


def propose_links(pages: list[dict], courses: list[dict]) -> list[Proposal]:
    """
    จัดอันดับหลักสูตรในระบบที่น่าจะคู่กับหน้าแต่ละหน้า

    ระดับต้องตรงกันถึงจะเป็นผู้สมัครได้ — หน้าปริญญาโทจะไม่ถูกเสนอให้คู่กับหลักสูตรตรี
    และถ้าหลักสูตรในระบบยังไม่ระบุระดับ จะเสนอได้เฉพาะเมื่อหน้าต้นทางเป็นปริญญาตรี
    (ค่าปริยายของข้อมูลเดิมในระบบ) พร้อมบอกเหตุผลไว้ให้คนตัดสิน
    """
    out = []
    for p in pages:
        if p.get("status") != "ok":
            out.append(Proposal(p["source_program_id"], "(อ่านหน้าไม่สำเร็จ)", None, [],
                                f"หน้านี้สถานะ {p.get('status')} ยังเสนอจับคู่ไม่ได้"))
            continue
        f = p["fields"]
        title = f["title"]["value"] or ""
        level = f["level_th"]["value"] or f.get("level_hint_from_index", {}).get("value")
        nt = norm_title(title)

        cands = []
        for c in courses:
            c_level = ((c.get("detail") or {}).get("level")) or None
            if level and c_level and level != c_level:
                continue
            if level and not c_level and level != "ปริญญาตรี":
                continue
            score = _similar(nt, norm_title(c.get("title")))
            if score <= 0:
                continue
            cands.append({"site_course_id": str(c["id"]), "title": c.get("title"),
                          "level": c_level, "score": score})
        cands.sort(key=lambda x: -x["score"])
        top = cands[:3]

        if not top:
            reason = "ไม่มีหลักสูตรในระบบที่ระดับตรงกัน — ต้องให้คนตัดสิน"
        elif len(top) > 1 and top[0]["score"] - top[1]["score"] < 0.08:
            reason = "คะแนนอันดับ 1 กับ 2 ใกล้กัน ถือว่ากำกวม — ต้องให้คนตัดสิน"
        else:
            reason = "มีตัวเลือกที่คะแนนนำชัด แต่ยังต้องให้คนยืนยันก่อนใช้"
        out.append(Proposal(p["source_program_id"], title, level, top, reason))
    return out


# ── ชั้นฐานข้อมูล ────────────────────────────────────────────────────────
def load_courses(conn) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute("select id, title, description, careers, detail "
                    "from web.site_courses order by id")
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_links(conn) -> dict[str, str]:
    with conn.cursor() as cur:
        cur.execute("""select source_program_id, site_course_id
                       from web.site_course_links where unlinked_at is null""")
        return {r[0]: str(r[1]) for r in cur.fetchall()}


def stage_changes(conn, changes: list[Change], links: dict[str, str]) -> dict:
    """
    เขียนฉบับรอตรวจ · แถวที่เหมือนเดิมทุกประการจะถูกข้าม ไม่สร้างคิวซ้ำ

    คืนจำนวนที่เพิ่มกับที่ข้าม ไม่แตะข้อมูลที่เผยแพร่แม้แต่แถวเดียว
    """
    inserted = skipped = 0
    with conn.cursor() as cur:
        for ch in changes:
            # เคยตัดสินไปแล้วด้วยการเปลี่ยนแปลงอันเดียวกัน ห้ามเอากลับเข้าคิวอีก
            # unique index คุมได้เฉพาะแถวที่ยัง pending ส่วนแถวที่ถูกปฏิเสธหรือขัดแย้ง
            # จะหลุดเข้ามาใหม่ทุกครั้งที่รัน ถ้าไม่เช็คตรงนี้ คนกดปฏิเสธไปก็ต้องกดซ้ำไม่จบ
            cur.execute("""select status from web.site_course_staging
                           where source_program_id = %s and field_key = %s
                             and change_hash = %s
                           order by created_at desc limit 1""",
                        (ch.source_program_id, ch.field_key, ch.change_hash))
            seen = cur.fetchone()
            if seen is not None:
                skipped += 1
                continue
            cur.execute("""
                insert into web.site_course_staging
                    (source_program_id, site_course_id, field_key, new_status, new_value,
                     old_value, old_absent, old_value_hash, change_hash, source_url,
                     fetched_at, parsed_at, evidence)
                values (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s::jsonb)
                on conflict do nothing
                returning id
            """, (ch.source_program_id, links.get(ch.source_program_id), ch.field_key,
                  ch.new_status, canon(ch.new_value), canon(ch.old_value), ch.old_absent,
                  ch.old_value_hash, ch.change_hash, ch.source_url, ch.fetched_at,
                  ch.parsed_at, canon(ch.evidence)))
            if cur.fetchone():
                inserted += 1
            else:
                skipped += 1
    conn.commit()
    return {"inserted": inserted, "skipped": skipped}


def _write_field(cur, course_id, field_key: str, value, absent: bool = False) -> None:
    """
    เขียนค่าลงช่องเดียวของ web.site_courses

    ชื่อช่องมาจาก FIELD_MAP ในไฟล์นี้เท่านั้น ไม่เคยมาจากผู้ใช้ จึงต่อสตริงได้
    ตรวจซ้ำด้วย assert ไว้กันคนแก้ FIELD_MAP แล้วเผลอใส่ชื่อแปลก ๆ
    """
    if field_key in TOP_LEVEL:
        assert field_key in ("title", "description", "careers"), field_key
        if field_key in ARRAY_COLUMNS:
            # คอลัมน์นี้เป็น text[] ของ PostgreSQL ส่งลิสต์ให้ไดรเวอร์แปลงเอง
            # ถ้าแคสต์เป็น jsonb จะได้ชนิดผิดและข้อมูลที่หน้าเว็บอ่านไม่ออก
            cur.execute("update web.site_courses set careers = %s, "
                        "updated_at = clock_timestamp() where id = %s",
                        (list(value or []), course_id))
        else:
            cur.execute(f"update web.site_courses set {field_key} = %s, "  # noqa: S608
                        "updated_at = clock_timestamp() where id = %s", (value, course_id))
        return
    assert field_key.startswith("detail."), field_key
    key = field_key.split(".", 1)[1]
    if absent:
        # เดิมไม่มีช่องนี้ ต้องลบคีย์ทิ้ง ไม่ใช่เขียน null ค้างไว้ให้หน้าเว็บเจอคีย์ว่าง
        cur.execute("""update web.site_courses
                       set detail = coalesce(detail, '{}'::jsonb) - %s,
                           updated_at = clock_timestamp()
                       where id = %s""", (key, course_id))
        return
    cur.execute("""update web.site_courses
                   set detail = jsonb_set(coalesce(detail, '{}'::jsonb), %s, %s::jsonb, true),
                       updated_at = clock_timestamp()
                   where id = %s""",
                ("{" + key + "}", canon(value), course_id))


def approve(conn, staging_id: str, actor: str) -> dict:
    """
    อนุมัติทีละรายการ — เขียนค่าใหม่ลง web.site_courses พร้อมบันทึกประวัติในธุรกรรมเดียว

    ตรวจความขัดแย้งก่อนเขียนเสมอ: ถ้าค่าที่เผยแพร่ตอนนี้ไม่เท่ากับค่าเดิมที่บันทึกไว้
    ตอนสร้างรายการ แปลว่ามีคนแก้ระหว่างรอตรวจ — ไม่เขียนทับ แต่ตั้งสถานะเป็น conflict
    ให้คนดูสามค่าแล้วตัดสินเอง
    """
    with conn.cursor() as cur:
        cur.execute("""select source_program_id, site_course_id, field_key, new_status,
                              new_value, old_value, old_value_hash, status, old_absent
                       from web.site_course_staging where id = %s for update""", (staging_id,))
        row = cur.fetchone()
        if row is None:
            conn.rollback()
            return {"ok": False, "reason": "ไม่พบรายการนี้"}
        (src, course_id, field_key, new_status, new_value, old_value, old_hash,
         status, old_absent) = row

        if status != "pending":
            conn.rollback()
            return {"ok": False, "reason": f"รายการนี้สถานะ {status} ไม่ใช่ pending"}
        if new_status == MISSING:
            conn.rollback()
            return {"ok": False, "reason": "อ่านไม่เจอ ไม่ใช่คำสั่งลบ — อนุมัติไม่ได้"}
        if course_id is None:
            conn.rollback()
            return {"ok": False, "reason": "ยังไม่ได้ยืนยันการผูกสาขา"}

        cur.execute("""select title, description, careers, detail
                       from web.site_courses where id = %s for update""", (course_id,))
        c = cur.fetchone()
        if c is None:
            conn.rollback()
            return {"ok": False, "reason": "หลักสูตรปลายทางถูกลบไปแล้ว"}
        course = {"title": c[0], "description": c[1], "careers": c[2], "detail": c[3]}
        current = published_value(course, field_key)
        current_absent = published_absent(course, field_key)

        # ช่องที่เดิมไม่มี แล้วมีคนเพิ่มเข้ามาเป็น null ระหว่างรอตรวจ ถือว่าขัดแย้งเหมือนกัน
        # ถึงค่าจะอ่านออกมาเป็น None เท่ากันก็ตาม
        if value_hash(current) != old_hash or current_absent != old_absent:
            cur.execute("""update web.site_course_staging
                           set status = 'conflict' where id = %s""", (staging_id,))
            conn.commit()
            return {"ok": False, "reason": "ค่าเดิมถูกแก้ระหว่างรอตรวจ",
                    "conflict": {"value_when_fetched": old_value,
                                 "value_now": current, "value_proposed": new_value}}

        _write_field(cur, course_id, field_key, new_value)

        cur.execute("""insert into web.site_course_history
                         (site_course_id, field_key, before_value, after_value,
                          before_absent, after_absent, staging_id, action, actor)
                       values (%s, %s, %s::jsonb, %s::jsonb, %s, false, %s, 'approve', %s)
                       returning id""",
                    (course_id, field_key, canon(current), canon(new_value),
                     current_absent, staging_id, actor))
        history_id = str(cur.fetchone()[0])

        cur.execute("""update web.site_course_staging
                       set status = 'approved', decided_by = %s, decided_at = clock_timestamp()
                       where id = %s""", (actor, staging_id))
    conn.commit()
    return {"ok": True, "history_id": history_id}


def revert(conn, history_id: str, actor: str) -> dict:
    """
    ย้อนคืนค่าที่เคยอนุมัติ — เขียนค่าก่อนหน้ากลับ แล้วบันทึกเป็นประวัติอีกแถว

    ตรวจความขัดแย้งก่อนเขียนเหมือนตอนอนุมัติ: ถ้าค่าที่เผยแพร่ตอนนี้ไม่เท่ากับค่าที่
    การอนุมัติครั้งนั้นเขียนไว้ แปลว่ามีการแก้ทับไปแล้วหลังจากนั้น การย้อนคืนจะกลืน
    งานที่แก้ทีหลังโดยไม่มีใครเห็น — จึงไม่เขียน แต่คืนสามค่าให้คนตัดสิน
    """
    with conn.cursor() as cur:
        # ไม่ใส่ for update เพราะแถวประวัติแก้ไม่ได้อยู่แล้ว (trigger กันไว้) และ role ที่ใช้จริง
        # ก็ไม่มีสิทธิ์ UPDATE บนตารางนี้ การล็อกที่จำเป็นคือล็อกแถวหลักสูตรด้านล่าง
        cur.execute("""select site_course_id, field_key, before_value, after_value,
                              before_absent, after_absent
                       from web.site_course_history where id = %s""", (history_id,))
        row = cur.fetchone()
        if row is None:
            conn.rollback()
            return {"ok": False, "reason": "ไม่พบประวัติรายการนี้"}
        (course_id, field_key, before_value, after_value,
         before_absent, after_absent) = row

        cur.execute("""select title, description, careers, detail
                       from web.site_courses where id = %s for update""", (course_id,))
        c = cur.fetchone()
        if c is None:
            conn.rollback()
            return {"ok": False, "reason": "หลักสูตรปลายทางถูกลบไปแล้ว"}
        course_now = {"title": c[0], "description": c[1], "careers": c[2], "detail": c[3]}
        current = published_value(course_now, field_key)
        if (value_hash(current) != value_hash(after_value)
                or published_absent(course_now, field_key) != after_absent):
            conn.rollback()
            return {"ok": False, "reason": "ค่าถูกแก้หลังการอนุมัติ ย้อนคืนทับไม่ได้",
                    "conflict": {"value_after_approve": after_value,
                                 "value_now": current, "value_to_restore": before_value}}

        # ธง before_absent เป็นตัวบอกว่าต้อง "ลบคีย์" หรือ "เขียนค่ากลับ"
        _write_field(cur, course_id, field_key, before_value, absent=before_absent)

        cur.execute("""insert into web.site_course_history
                         (site_course_id, field_key, before_value, after_value,
                          before_absent, after_absent, action, actor)
                       values (%s, %s, %s::jsonb, %s::jsonb, %s, %s, 'revert', %s)""",
                    (course_id, field_key, canon(after_value), canon(before_value),
                     after_absent, before_absent, actor))
    conn.commit()
    return {"ok": True}


# ── บรรทัดคำสั่ง ─────────────────────────────────────────────────────────
def _load_pages(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["programs"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="คิวรอตรวจข้อมูลหลักสูตรจากเว็บคณะ")
    ap.add_argument("command", choices=["propose", "stage"])
    ap.add_argument("--input", type=Path, required=True, help="ไฟล์ผลอ่านจาก pipeline.crawl.programs")
    ap.add_argument("--database-url", default=os.environ.get("SITE_SYNC_DATABASE_URL"))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    if not args.database_url:
        raise SystemExit("ต้องระบุ --database-url หรือตั้ง SITE_SYNC_DATABASE_URL")

    import psycopg  # นำเข้าตอนใช้จริงเท่านั้น เทสต์ส่วนตรรกะจึงไม่ต้องมีไดรเวอร์

    pages = _load_pages(args.input)
    with psycopg.connect(args.database_url) as conn:
        courses = load_courses(conn)
        if args.command == "propose":
            proposals = propose_links(pages, courses)
            payload = [p.__dict__ for p in proposals]
            print(json.dumps(payload, ensure_ascii=False, indent=2)[:400] + " …")
            if args.out:
                args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
            return 0

        links = load_links(conn)
        by_id = {str(c["id"]): c for c in courses}
        allc: list[Change] = []
        for page in pages:
            course = by_id.get(links.get(page["source_program_id"], ""))
            allc += changes_for(page, course)
        result = stage_changes(conn, allc, links)
        print(f"เพิ่มเข้าคิว {result['inserted']} · ข้ามเพราะมีอยู่แล้ว {result['skipped']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
