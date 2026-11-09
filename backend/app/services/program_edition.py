"""
เลือก "ฉบับหลักสูตรที่ตรวจยืนยันไว้" ก่อนคิดคะแนนแนะนำสาขา

ปัญหาที่แก้
-----------
เดิมการแนะนำสาขาให้คะแนนเอกสารทุกฉบับที่มีในคลัง แล้วค่อยยุบให้เหลือฉบับเดียวด้วย
เกณฑ์ "คะแนนสูงสุด" (`program_match._collapse_editions`) ผลคือฉบับเก่าชนะฉบับใหม่ได้
เมื่อข้อความของฉบับเก่าใกล้กับคำตอบของผู้ใช้มากกว่า และวัตถุประสงค์กับอาชีพที่เผยแพร่
ซึ่งผูกกับ `course_id` ของฉบับใดฉบับหนึ่ง ก็ไม่เข้าการคิดคะแนนเลย

ชั้นนี้ย้ายการเลือกฉบับมา **ก่อน** การคิดคะแนน และเลือกจากหลักฐานที่บันทึกไว้
ไม่ใช่จากคะแนน การจัดอันดับจึงเป็นการแข่งกันระหว่างสาขา ไม่ใช่ระหว่างฉบับของสาขาเดียวกัน

สิ่งที่ชั้นนี้ **ไม่** ทำ
    · ไม่แก้สูตรคะแนนและไม่แตะน้ำหนัก
    · ไม่ลบหรือซ่อนเอกสารฉบับเก่า — การตอบคำถามในแชทที่อ้างปียังค้นได้เหมือนเดิม
    · ไม่เดาปีล่าสุดเมื่อไม่มีหลักฐาน · สาขานั้นจะไม่เข้าการจัดอันดับ และรายงานเหตุผลไว้
    · ไม่สร้างสถานะอนุมัติแทนผู้ตรวจ — ไฟล์รายการบันทึกเพียงหลักฐานที่ตรวจได้

ชื่อเรียกที่ใช้ตลอดโมดูลนี้คือ "ฉบับที่ตรวจยืนยันไว้สำหรับการแนะนำ" ไม่ใช่
"ฉบับรับสมัครปัจจุบัน" เพราะหลักฐานที่มีคือไฟล์ที่เว็บคณะเผยแพร่ ซึ่งไม่ใช่ประกาศ
รับสมัครและไม่ใช่หลักฐานว่าฉบับนั้นใช้สอนอยู่
"""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import TypedDict

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

logger = logging.getLogger("course_advisor")

# ── ชั้นหลักฐานของการเลือกฉบับ ──
#
# เรียงจากหนักแน่นที่สุดลงมา สองชั้นแรกใช้จัดอันดับได้ ชั้นสุดท้ายใช้ไม่ได้
EDITION_EVIDENCE_ANNOUNCEMENT = "announcement"   # ประกาศของคณะหรือมหาวิทยาลัย
EDITION_EVIDENCE_FACULTY_SITE = "faculty_site"   # ไฟล์ที่เว็บคณะเผยแพร่ ตรงด้วย sha256
EDITION_EVIDENCE_ONLY_EDITION = "only_edition"   # มีฉบับเดียวในคลัง ไม่มีอะไรให้เลือก
EDITION_EVIDENCE_UNKNOWN = "unknown"             # มีหลายฉบับ แต่ยังไม่รู้ว่าฉบับไหน

_USABLE_EVIDENCE = frozenset({
    EDITION_EVIDENCE_ANNOUNCEMENT,
    EDITION_EVIDENCE_FACULTY_SITE,
    EDITION_EVIDENCE_ONLY_EDITION,
})
_ALL_EVIDENCE = _USABLE_EVIDENCE | {EDITION_EVIDENCE_UNKNOWN}

_KNOWN_DEGREE_LEVELS = frozenset({"bachelor", "master", "doctoral"})

# ── เหตุผลที่สาขาหนึ่งไม่เข้าการจัดอันดับ ──
#
# แยกจาก "สาขาปิดรับสมัคร" (services/offered.py) และจาก "คะแนนไม่ถึง" โดยเจตนา
# ทั้งสามอย่างนี้ต้องบอกผู้ใช้ไม่เหมือนกัน การรวมเป็นข้อความเดียวทำให้ปัญหาข้อมูล
# ดูเหมือนผลการจัดอันดับ แล้วไม่มีใครไปแก้ต้นเหตุ
GAP_NO_ENTRY = "ยังไม่มีรายการฉบับที่ตรวจยืนยันของสาขานี้"
GAP_EVIDENCE_UNKNOWN = "มีหลายฉบับแต่ยังไม่มีหลักฐานว่าฉบับไหนใช้แนะนำ"
GAP_COURSE_MISSING = "รายการชี้ไปที่หลักสูตรที่ไม่มีในคลังหรือถูกปิดใช้งาน"
GAP_EDITION_MISMATCH = "ปีในรายการไม่ตรงกับปีของเอกสารที่รายการชี้ไป"
GAP_LEVEL_MISMATCH = "ระดับปริญญาในรายการไม่ตรงกับระดับของเอกสารที่รายการชี้ไป"
GAP_NO_TEXT = "ฉบับที่กำหนดยังไม่มีข้อความในคลัง จึงคิดคะแนนไม่ได้"
GAP_PROGRAMME_MISMATCH = "รายการชี้ไปที่เอกสารของสาขาอื่น"
GAP_NOT_ONLY_EDITION = "ป้าย only_edition ไม่จริง คลังมีหลายฉบับที่เปิดรับ"

# ── ความสัมพันธ์กับการ์ดบนเว็บที่ตรวจไม่ผ่าน ──
#
# แยกจาก gaps เพราะเป็นปัญหาของชั้นแสดงผล ไม่ใช่ของการให้คะแนน
CARD_ISSUE_MISSING = "ไม่มีการ์ดที่เผยแพร่ตามรหัสที่บันทึกไว้"
CARD_ISSUE_TITLE_CHANGED = "ชื่อการ์ดบนเว็บไม่ตรงกับที่บันทึกไว้"
CARD_ISSUE_LINK_ELSEWHERE = "การ์ดผูกไว้กับหลักสูตรของสาขาหรือระดับอื่น"

_DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "program_editions.json")
_YEAR_IN_TITLE = re.compile(r"25\d{2}")

# ธงเปิดใช้นโยบาย — ปิดเป็นค่าเริ่มต้น ปิดแล้วต้องได้ผลเท่าเดิมทุกค่า
_ENABLE_FLAG = "FINDMAJOR_VERIFIED_EDITION"
# รุ่นของรูปแบบไฟล์รายการ — เปลี่ยนเมื่อรูปแบบเปลี่ยนจนอ่านของเดิมไม่ได้
_SCHEMA_VERSION = 1
# ที่อยู่ไฟล์รายการ — เปลี่ยนได้เพื่อให้ชุดทดสอบชี้ไปไฟล์ตัวอย่างได้โดยไม่ต้องแก้โค้ด
_REGISTRY_PATH_VAR = "FINDMAJOR_EDITION_REGISTRY"


def registry_path() -> Path:
    """ไฟล์รายการฉบับที่จะใช้ — ค่าตั้งต้นคือไฟล์ข้อมูลของระบบ"""
    override = os.getenv(_REGISTRY_PATH_VAR)
    return Path(override) if override else _DEFAULT_REGISTRY_PATH


class EditionRegistryError(Exception):
    """ไฟล์รายการฉบับอ่านไม่ได้หรือรูปแบบไม่ถูกต้อง — ต้องดังออกมา ไม่ใช่เงียบแล้วใช้ค่าว่าง"""


class VerifiedEdition(TypedDict):
    """หนึ่งรายการในไฟล์ — เป็นข้อมูลล้วน ไม่มีพฤติกรรม จึงใช้ TypedDict ไม่ใช่คลาส"""
    programme: str
    degree_level: str
    card_id: str | None
    card_title: str | None
    course_id: str
    course_title: str
    edition_year_be: int | None
    evidence: str
    source_page_url: str | None
    source_url: str | None
    source_file: str | None
    source_sha256: str | None
    checked_on: str | None
    editions_in_corpus: list[str]


class EditionGap(TypedDict):
    """สาขาที่ไม่เข้าการจัดอันดับ พร้อมเหตุผลที่ตรวจได้"""
    programme: str
    degree_level: str
    reason: str
    editions_in_corpus: list[str]


class EditionScope(TypedDict):
    """ขอบเขตที่การจัดอันดับใช้ได้ — รหัสหลักสูตรที่เลือกแล้ว และสาขาที่ตกไปพร้อมเหตุผล"""
    course_ids: list[uuid.UUID]
    by_course_id: dict[uuid.UUID, VerifiedEdition]
    gaps: list[EditionGap]
    card_issues: list[dict]


def verified_edition_enabled() -> bool:
    """นโยบายเปิดอยู่ไหม — อ่านทุกครั้ง ไม่แคช เพื่อให้เทสต์สลับค่าได้ในโปรเซสเดียว"""
    return os.getenv(_ENABLE_FLAG) == "1"


def _year_in(title: str) -> int | None:
    found = _YEAR_IN_TITLE.search(title or "")
    return int(found.group(0)) if found else None


def load_verified_editions(path: Path | None = None) -> list[VerifiedEdition]:
    """
    อ่านไฟล์รายการฉบับ และตรวจรูปแบบทุกรายการ

    ตรวจที่นี่ครั้งเดียวแทนการตรวจซ้ำตอนใช้ รายการที่รูปแบบผิดต้องทำให้ทั้งไฟล์
    ใช้ไม่ได้ ไม่ใช่ข้ามรายการนั้นเงียบ ๆ เพราะการข้ามเงียบจะกลายเป็น "สาขาหายไป
    จากผลลัพธ์" ซึ่งหาต้นเหตุยากกว่าการพังทันที
    """
    source = path or registry_path()
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EditionRegistryError(f"ไม่พบไฟล์รายการฉบับ: {source}") from exc
    except json.JSONDecodeError as exc:
        raise EditionRegistryError(f"ไฟล์รายการฉบับไม่ใช่ JSON ที่อ่านได้: {source}") from exc

    if not isinstance(raw, dict):
        raise EditionRegistryError(f"ไฟล์รายการฉบับต้องเป็นวัตถุ JSON ที่ชั้นบนสุด: {source}")
    if raw.get("schema_version") != _SCHEMA_VERSION:
        raise EditionRegistryError(
            f"ไฟล์รายการฉบับต้องมี schema_version = {_SCHEMA_VERSION}"
            f" แต่พบ {raw.get('schema_version')!r}")

    entries = raw.get("entries")
    if not isinstance(entries, list) or not entries:
        raise EditionRegistryError("ไฟล์รายการฉบับต้องมีช่อง entries ที่ไม่ว่าง")

    for index, entry in enumerate(entries):
        _validate_entry(entry, index)
    _reject_duplicate_programmes(entries)
    return entries


def _reject_duplicate_programmes(entries: list[VerifiedEdition]) -> None:
    """
    สาขาหนึ่งกับระดับปริญญาหนึ่ง มีได้รายการเดียว

    ถ้ามีสองรายการของคู่เดียวกัน ไม่ว่าจะชี้ไปฉบับเดียวกันหรือคนละฉบับ แปลว่าไฟล์
    ขัดกับตัวเอง · การเลือกรายการใดรายการหนึ่งให้คือการตัดสินใจแทนคนที่แก้ไฟล์
    """
    seen: dict[tuple[str, str], int] = {}
    for index, entry in enumerate(entries):
        key = (entry["programme"], entry["degree_level"])
        if key in seen:
            raise EditionRegistryError(
                f"รายการที่ {seen[key]} และ {index} เป็นสาขาเดียวกันและระดับเดียวกัน"
                f" ({key[0]} / {key[1]}) — ต้องเหลือรายการเดียว")
        seen[key] = index


def _require_text(entry: dict, field: str, where: str) -> None:
    if not isinstance(entry.get(field), str) or not entry[field].strip():
        raise EditionRegistryError(f"{where}: ช่อง {field} ต้องเป็นข้อความที่ไม่ว่าง")


def _validate_entry(entry: object, index: int) -> None:
    """
    ตรวจรายการเดียว — ข้อความบอกตำแหน่งและสาขา เพื่อให้แก้ไฟล์ได้ทันทีโดยไม่ต้องเดา

    ตรวจ **ทุกช่องที่โค้ดจะอ่านทีหลัง** ไม่ใช่เฉพาะช่องที่จำเป็นต่อการเลือกฉบับ
    เพราะรายการที่ผ่านด่านนี้แล้วไปพังเป็น KeyError ตอนประกอบคำตอบ จะกลายเป็น
    ข้อผิดพลาด 500 ที่ไม่มีอะไรบอกว่าต้นเหตุคือไฟล์ข้อมูล
    """
    if not isinstance(entry, dict):
        raise EditionRegistryError(f"รายการที่ {index} ไม่ใช่วัตถุ")
    where = f"รายการที่ {index} ({entry.get('programme') or 'ไม่มีชื่อสาขา'})"

    for field in ("programme", "degree_level", "evidence"):
        _require_text(entry, field, where)
    if entry["degree_level"] not in _KNOWN_DEGREE_LEVELS:
        raise EditionRegistryError(
            f"{where}: ระดับปริญญา {entry['degree_level']!r} ไม่อยู่ในชุดที่รู้จัก")
    if entry["evidence"] not in _ALL_EVIDENCE:
        raise EditionRegistryError(
            f"{where}: ชั้นหลักฐาน {entry['evidence']!r} ไม่อยู่ในชุดที่รู้จัก")

    # ช่องที่ edition_note() อ่านทุกครั้ง — ต้องมีและเป็นชนิดที่ถูก แม้ค่าจะเป็น null
    for field in ("source_url", "source_page_url", "checked_on"):
        if field not in entry:
            raise EditionRegistryError(f"{where}: ขาดช่อง {field} (edition_note ใช้ช่องนี้)")
        if entry[field] is not None and not isinstance(entry[field], str):
            raise EditionRegistryError(f"{where}: ช่อง {field} ต้องเป็นข้อความหรือ null")
    editions = entry.get("editions_in_corpus")
    if not isinstance(editions, list) or not all(isinstance(x, str) for x in editions):
        raise EditionRegistryError(
            f"{where}: ช่อง editions_in_corpus ต้องเป็นรายการของข้อความ")

    # ความสัมพันธ์กับการ์ดบนเว็บ — ไม่บังคับให้มี แต่ถ้ามีต้องครบคู่และเป็นชนิดที่ถูก
    # ห้ามมีชื่อการ์ดลอย ๆ โดยไม่มีรหัส เพราะชื่อเปลี่ยนได้และตรวจย้อนกลับไม่ได้
    has_card_id = bool(isinstance(entry.get("card_id"), str) and entry["card_id"].strip())
    has_card_title = bool(isinstance(entry.get("card_title"), str)
                          and entry["card_title"].strip())
    if has_card_id != has_card_title:
        raise EditionRegistryError(
            f"{where}: ช่อง card_id กับ card_title ต้องมีคู่กันหรือไม่มีทั้งคู่")
    if has_card_id:
        try:
            uuid.UUID(entry["card_id"])
        except ValueError as exc:
            raise EditionRegistryError(f"{where}: card_id ไม่ใช่ UUID") from exc

    if entry["evidence"] == EDITION_EVIDENCE_UNKNOWN:
        # ยังเลือกฉบับไม่ได้ จึงไม่บังคับให้มี course_id — แต่ห้ามมีค่าหลอกไว้
        # ทั้ง course_id และปี เพราะค่าที่ค้างอยู่จะดูเหมือนรายการที่เลือกฉบับแล้ว
        for field in ("course_id", "edition_year_be"):
            if entry.get(field) is not None:
                raise EditionRegistryError(
                    f"{where}: หลักฐานเป็น unknown แล้วต้องไม่ระบุ {field}")
        return

    course_id = entry.get("course_id")
    if not isinstance(course_id, str):
        raise EditionRegistryError(f"{where}: ต้องมี course_id")
    try:
        uuid.UUID(course_id)
    except ValueError as exc:
        raise EditionRegistryError(f"{where}: course_id ไม่ใช่ UUID") from exc

    year = entry.get("edition_year_be")
    if year is not None and not isinstance(year, int):
        raise EditionRegistryError(f"{where}: edition_year_be ต้องเป็นจำนวนเต็มหรือ null")

    # หลักฐานที่อ้างแหล่งภายนอกต้องมีทั้ง URL และวันที่ตรวจ ไม่งั้นตรวจย้อนไม่ได้
    if entry["evidence"] in (EDITION_EVIDENCE_ANNOUNCEMENT, EDITION_EVIDENCE_FACULTY_SITE):
        for field in ("source_url", "checked_on"):
            _require_text(entry, field, where)


def _course_rows(db: Session) -> dict[uuid.UUID, dict]:
    """หลักสูตรที่ใช้งานอยู่ พร้อมจำนวนข้อความในคลัง — อ่านครั้งเดียวสำหรับทุกรายการ"""
    rows = db.execute(text("""
        SELECT c.id, c.title, c.is_active,
               (SELECT count(*) FROM course_chunks ch WHERE ch.course_id = c.id) AS chunk_count
        FROM courses c
    """)).all()
    return {r.id: {"title": r.title, "is_active": r.is_active,
                   "chunk_count": r.chunk_count} for r in rows}


def _degree_level_of_course(title: str) -> str | None:
    """ระดับปริญญาจากชื่อเล่ม — ใช้ตัวเดียวกับที่เส้นทางอื่นใช้ ไม่เขียนกฎซ้ำ"""
    from app.services.course_scope import degree_level_of, degree_of_title
    return degree_level_of(degree_of_title(title))


def _programme_name_of_course(title: str) -> str:
    """
    ชื่อสาขาของเล่ม ตัดชื่อปริญญาและปีออก — ใช้ `normalise_title` ตัวเดียวกับที่การจับคู่ใช้

    สำคัญว่าต้องเป็นตัวเดียวกัน ไม่ใช่ `_distinctive_name` ซึ่งตัดวงเล็บเฉพาะท้ายสตริง
    สองตัวนี้ให้ผลต่างกันกับชื่อที่มีวงเล็บกลางสตริง และความต่างนั้นเคยทำให้ตาราง
    ตรวจของรอบก่อนรายงานผิด
    """
    from app.services.web_compat import normalise_title
    return normalise_title(title)


def _offered_editions_by_programme(db: Session) -> dict[tuple[str, str | None], list[str]]:
    """
    ฉบับที่คณะยังเปิดรับ แยกตาม (ชื่อสาขา, ระดับปริญญา) — ใช้ตรวจป้าย only_edition

    นับจากคลังจริง เพราะป้าย `only_edition` ในไฟล์เป็นสิ่งที่คนเขียนไว้ตอนหนึ่ง
    วันที่เอกสารฉบับใหม่เข้าคลัง ป้ายนั้นจะกลายเป็นเท็จโดยไม่มีใครไปแก้
    """
    from app.services.offered import is_offered
    found: dict[tuple[str, str | None], list[str]] = {}
    for row in db.execute(text("SELECT title FROM courses WHERE is_active")).all():
        if not is_offered(row.title):
            continue
        key = (_programme_name_of_course(row.title), _degree_level_of_course(row.title))
        found.setdefault(key, []).append(str(_year_in(row.title) or "ไม่ระบุปี"))
    return found


def _card_relations(db: Session) -> dict[str, dict]:
    """
    การ์ดที่เผยแพร่ พร้อมชื่อและความสัมพันธ์ที่ผู้ดูแลผูกไว้ — คีย์เป็นรหัสการ์ด

    คืนพจนานุกรมว่างเมื่ออ่าน schema web ไม่ได้ ซึ่งเกิดได้ในฐานที่ยังไม่นำข้อมูลเข้า
    ผลคือ "ไม่มีข้อมูลการ์ดให้ตรวจ" ไม่ใช่ "ความสัมพันธ์ผิด" — สองอย่างนี้ต่างกัน
    """
    try:
        with db.begin_nested():
            rows = db.execute(text("""
                SELECT id::text AS card_id, title, course_id::text AS linked_course_id
                FROM web.site_courses WHERE is_published
            """)).mappings().all()
    except ProgrammingError:
        # ไม่มี schema web — ไม่ใช่ข้อผิดพลาดของไฟล์รายการ จึงไม่รายงานเป็นความสัมพันธ์ผิด
        logger.info("นโยบายฉบับ: อ่าน web.site_courses ไม่ได้ จึงไม่ตรวจความสัมพันธ์การ์ด")
        return {}
    return {r["card_id"]: dict(r) for r in rows}


def _check_card_relation(entry: VerifiedEdition, cards: dict[str, dict],
                         courses: dict[uuid.UUID, dict], issues: list[dict]) -> None:
    """
    ตรวจว่าความสัมพันธ์การ์ด–ชื่อทางการที่บันทึกไว้ยังเป็นจริง

    ชื่อการ์ดกับชื่อในเล่ม มคอ.2 ต่างกันได้โดยถูกต้อง (การ์ด "เทคโนโลยีการเกษตรสมัยใหม่"
    คู่กับเล่ม "การจัดการเทคโนโลยีการเกษตรสมัยใหม่") จึงต้องบันทึกคู่นี้ไว้เป็นข้อมูล
    **ไม่อนุมานจากความคล้ายของชื่อ** เพราะคลังมี "การจัดการเทคโนโลยีการเกษตรและบริหาร
    ทรัพยากรชุมชน" อยู่ด้วย ซึ่งเป็นสาขาคนละเรื่องแต่ชื่อขึ้นต้นเหมือนกัน
    """
    card_id = entry.get("card_id")
    if not card_id:
        return
    if not cards:
        return  # อ่านข้อมูลการ์ดไม่ได้ จึงไม่มีอะไรให้ยืนยันหรือปฏิเสธ

    def note(reason: str, detail: str = "") -> None:
        issues.append({"programme": entry["programme"],
                       "degree_level": entry["degree_level"],
                       "card_id": card_id,
                       "reason": reason if not detail else f"{reason} ({detail})"})

    card = cards.get(card_id)
    if card is None:
        note(CARD_ISSUE_MISSING)
        return
    if card["title"] != entry["card_title"]:
        note(CARD_ISSUE_TITLE_CHANGED, f"ตอนนี้ชื่อ {card['title'][:40]}")
    linked = card["linked_course_id"]
    if not linked:
        return  # การ์ดยังไม่ผูก course_id — บันทึกไว้แล้วในรายงาน ไม่ใช่ความผิดพลาดใหม่
    linked_course = courses.get(uuid.UUID(linked))
    if linked_course is None:
        note(CARD_ISSUE_LINK_ELSEWHERE, "ผูกไว้กับหลักสูตรที่ไม่มีในคลัง")
        return
    same_programme = _programme_name_of_course(linked_course["title"]) == entry["programme"]
    same_level = _degree_level_of_course(linked_course["title"]) == entry["degree_level"]
    if not (same_programme and same_level):
        note(CARD_ISSUE_LINK_ELSEWHERE, linked_course["title"][:46])


def recommendation_scope(db: Session, path: Path | None = None) -> EditionScope:
    """
    แปลงไฟล์รายการฉบับเป็นขอบเขตที่การจัดอันดับใช้ได้

    ตรวจทุกรายการกับคลังจริง ไม่เชื่อไฟล์อย่างเดียว เพราะไฟล์เป็นข้อมูลที่คนแก้
    และคลังเปลี่ยนได้โดยไม่มีใครแก้ไฟล์ตาม ด่านที่ต้องผ่าน
        1. ชั้นหลักฐานต้องใช้จัดอันดับได้ (ไม่ใช่ unknown)
        2. หลักสูตรต้องมีอยู่จริงและใช้งานอยู่
        3. **ชื่อสาขาของเอกสารต้องเป็นสาขาเดียวกับที่รายการบอก** ไม่ใช่ตรวจแค่ปีและระดับ
        4. ระดับปริญญาของเอกสารต้องตรงกับที่รายการบอก
        5. ปีของเอกสารต้องตรงกับที่รายการบอก — **ไม่ย้ายไปฉบับอื่นให้เงียบ ๆ**
        6. ป้าย only_edition ต้องจริงตามคลัง คือสาขานั้นมีฉบับที่เปิดรับเพียงฉบับเดียว
        7. ฉบับนั้นต้องมีข้อความในคลัง ไม่งั้นคิดคะแนนไม่ได้
    รายการที่ตกด่าน จะอยู่ใน gaps พร้อมเหตุผล ไม่ถูกแทนด้วยฉบับอื่น

    ความสัมพันธ์กับการ์ดบนเว็บถูกตรวจแยกไว้ใน card_issues **ไม่ทำให้สาขาตกจากการ
    จัดอันดับ** เพราะชื่อการ์ดที่เปลี่ยนไปเป็นปัญหาของชั้นแสดงผล ไม่ใช่ของการให้คะแนน
    """
    entries = load_verified_editions(path)
    courses = _course_rows(db)
    offered_editions = _offered_editions_by_programme(db)
    cards = _card_relations(db)

    course_ids: list[uuid.UUID] = []
    by_course_id: dict[uuid.UUID, VerifiedEdition] = {}
    gaps: list[EditionGap] = []
    card_issues: list[dict] = []

    def skip(entry: VerifiedEdition, reason: str, detail: str = "") -> None:
        gaps.append({
            "programme": entry["programme"],
            "degree_level": entry["degree_level"],
            "reason": reason if not detail else f"{reason} ({detail})",
            "editions_in_corpus": list(entry.get("editions_in_corpus") or []),
        })

    for entry in entries:
        _check_card_relation(entry, cards, courses, card_issues)

        if entry["evidence"] == EDITION_EVIDENCE_UNKNOWN:
            skip(entry, GAP_EVIDENCE_UNKNOWN)
            continue

        course_id = uuid.UUID(entry["course_id"])
        course = courses.get(course_id)
        if course is None or not course["is_active"]:
            skip(entry, GAP_COURSE_MISSING)
            continue
        if _programme_name_of_course(course["title"]) != entry["programme"]:
            skip(entry, GAP_PROGRAMME_MISMATCH,
                 f"เอกสารเป็นสาขา {_programme_name_of_course(course['title'])[:40]}")
            continue
        if _degree_level_of_course(course["title"]) != entry["degree_level"]:
            skip(entry, GAP_LEVEL_MISMATCH)
            continue
        if _year_in(course["title"]) != entry["edition_year_be"]:
            skip(entry, GAP_EDITION_MISMATCH)
            continue
        if entry["evidence"] == EDITION_EVIDENCE_ONLY_EDITION:
            in_corpus = offered_editions.get((entry["programme"], entry["degree_level"]), [])
            if len(in_corpus) != 1:
                skip(entry, GAP_NOT_ONLY_EDITION,
                     f"คลังมี {len(in_corpus)} ฉบับที่เปิดรับ: {sorted(in_corpus)}")
                continue
        if not course["chunk_count"]:
            skip(entry, GAP_NO_TEXT)
            continue

        course_ids.append(course_id)
        by_course_id[course_id] = entry

    if card_issues:
        logger.info("นโยบายฉบับ: ความสัมพันธ์การ์ดที่ตรวจไม่ผ่าน %d รายการ — %s",
                    len(card_issues),
                    "; ".join(f"{i['programme']}: {i['reason']}" for i in card_issues))

    if gaps:
        # บันทึกชื่อสาขาและเหตุผล ซึ่งเป็นข้อมูลสาธารณะ ไม่มีคำตอบของผู้ใช้และไม่มีค่าลับ
        logger.info("นโยบายฉบับ: สาขาที่ไม่เข้าการจัดอันดับ %d รายการ — %s",
                    len(gaps), "; ".join(f"{g['programme']}: {g['reason']}" for g in gaps))
    return {"course_ids": course_ids, "by_course_id": by_course_id, "gaps": gaps,
            "card_issues": card_issues}


def edition_note(entry: VerifiedEdition, objectives: int, careers: int) -> dict:
    """
    ที่มาของฉบับที่ใช้คิดคะแนนใบหนึ่ง สำหรับแสดงควบคู่กับคะแนน

    บอกด้วยว่าข้อมูลชนิดไหน "ขาด" ในฉบับนี้ เพื่อไม่ให้ใครเข้าใจว่าไปหยิบของอีกปีมาแทน
    """
    missing = [kind for kind, count in (("objective", objectives), ("career", careers))
               if not count]
    return {
        "year": entry["edition_year_be"],
        "evidence": entry["evidence"],
        "source_url": entry["source_url"],
        "source_page_url": entry["source_page_url"],
        "checked_on": entry["checked_on"],
        "editions_in_corpus": list(entry.get("editions_in_corpus") or []),
        "missing_published_items": missing,
    }
