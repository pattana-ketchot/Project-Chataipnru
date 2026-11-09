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

_DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "program_editions.json")
_YEAR_IN_TITLE = re.compile(r"25\d{2}")

# ธงเปิดใช้นโยบาย — ปิดเป็นค่าเริ่มต้น ปิดแล้วต้องได้ผลเท่าเดิมทุกค่า
_ENABLE_FLAG = "FINDMAJOR_VERIFIED_EDITION"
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

    entries = raw.get("entries")
    if not isinstance(entries, list) or not entries:
        raise EditionRegistryError("ไฟล์รายการฉบับต้องมีช่อง entries ที่ไม่ว่าง")

    for index, entry in enumerate(entries):
        _validate_entry(entry, index)
    return entries


def _validate_entry(entry: object, index: int) -> None:
    """ตรวจรายการเดียว — ข้อความบอกตำแหน่งและสาขา เพื่อให้แก้ไฟล์ได้ทันทีโดยไม่ต้องเดา"""
    if not isinstance(entry, dict):
        raise EditionRegistryError(f"รายการที่ {index} ไม่ใช่วัตถุ")
    where = f"รายการที่ {index} ({entry.get('programme') or 'ไม่มีชื่อสาขา'})"

    for field in ("programme", "degree_level", "evidence"):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise EditionRegistryError(f"{where}: ช่อง {field} ต้องเป็นข้อความที่ไม่ว่าง")
    if entry["degree_level"] not in _KNOWN_DEGREE_LEVELS:
        raise EditionRegistryError(
            f"{where}: ระดับปริญญา {entry['degree_level']!r} ไม่อยู่ในชุดที่รู้จัก")
    if entry["evidence"] not in _ALL_EVIDENCE:
        raise EditionRegistryError(
            f"{where}: ชั้นหลักฐาน {entry['evidence']!r} ไม่อยู่ในชุดที่รู้จัก")

    if entry["evidence"] == EDITION_EVIDENCE_UNKNOWN:
        # ยังเลือกฉบับไม่ได้ จึงไม่บังคับให้มี course_id — แต่ห้ามมีค่าหลอกไว้
        if entry.get("course_id"):
            raise EditionRegistryError(
                f"{where}: หลักฐานเป็น unknown แล้วต้องไม่ระบุ course_id")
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
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise EditionRegistryError(
                    f"{where}: หลักฐาน {entry['evidence']} ต้องมีช่อง {field}")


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


def recommendation_scope(db: Session, path: Path | None = None) -> EditionScope:
    """
    แปลงไฟล์รายการฉบับเป็นขอบเขตที่การจัดอันดับใช้ได้

    ตรวจทุกรายการกับคลังจริง ไม่เชื่อไฟล์อย่างเดียว เพราะไฟล์เป็นข้อมูลที่คนแก้
    และคลังเปลี่ยนได้โดยไม่มีใครแก้ไฟล์ตาม ด่านที่ต้องผ่าน
        1. ชั้นหลักฐานต้องใช้จัดอันดับได้ (ไม่ใช่ unknown)
        2. หลักสูตรต้องมีอยู่จริงและใช้งานอยู่
        3. ระดับปริญญาของเอกสารต้องตรงกับที่รายการบอก
        4. ปีของเอกสารต้องตรงกับที่รายการบอก — **ไม่ย้ายไปฉบับอื่นให้เงียบ ๆ**
        5. ฉบับนั้นต้องมีข้อความในคลัง ไม่งั้นคิดคะแนนไม่ได้
    รายการที่ตกด่าน จะอยู่ใน gaps พร้อมเหตุผล ไม่ถูกแทนด้วยฉบับอื่น
    """
    entries = load_verified_editions(path)
    courses = _course_rows(db)

    course_ids: list[uuid.UUID] = []
    by_course_id: dict[uuid.UUID, VerifiedEdition] = {}
    gaps: list[EditionGap] = []

    def skip(entry: VerifiedEdition, reason: str) -> None:
        gaps.append({
            "programme": entry["programme"],
            "degree_level": entry["degree_level"],
            "reason": reason,
            "editions_in_corpus": list(entry.get("editions_in_corpus") or []),
        })

    for entry in entries:
        if entry["evidence"] == EDITION_EVIDENCE_UNKNOWN:
            skip(entry, GAP_EVIDENCE_UNKNOWN)
            continue

        course_id = uuid.UUID(entry["course_id"])
        course = courses.get(course_id)
        if course is None or not course["is_active"]:
            skip(entry, GAP_COURSE_MISSING)
            continue
        if _degree_level_of_course(course["title"]) != entry["degree_level"]:
            skip(entry, GAP_LEVEL_MISMATCH)
            continue
        if _year_in(course["title"]) != entry["edition_year_be"]:
            skip(entry, GAP_EDITION_MISMATCH)
            continue
        if not course["chunk_count"]:
            skip(entry, GAP_NO_TEXT)
            continue

        course_ids.append(course_id)
        by_course_id[course_id] = entry

    if gaps:
        # บันทึกชื่อสาขาและเหตุผล ซึ่งเป็นข้อมูลสาธารณะ ไม่มีคำตอบของผู้ใช้และไม่มีค่าลับ
        logger.info("นโยบายฉบับ: สาขาที่ไม่เข้าการจัดอันดับ %d รายการ — %s",
                    len(gaps), "; ".join(f"{g['programme']}: {g['reason']}" for g in gaps))
    return {"course_ids": course_ids, "by_course_id": by_course_id, "gaps": gaps}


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
