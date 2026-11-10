"""
ตัวแปลงให้หน้าเว็บของทีมออกแบบเรียกหลังบ้านนี้ได้โดยไม่ต้องแก้โค้ดหน้าเว็บ

ที่มา
-----
หน้าเว็บถูกเขียนขึ้นคู่กับหลังบ้านอีกชุดหนึ่งที่ทำงานบน Vercel + Supabase จึงเรียก
เส้นทางและใช้รูปแบบข้อมูลคนละแบบกับที่นี่ การจะเอาหน้าเว็บนั้นมาใช้จริงมีสองทาง:
แก้หน้าเว็บให้เรียกแบบเรา หรือให้เรารับแบบของหน้าเว็บ

เลือกทางหลัง เพราะหน้าเว็บยังถูกพัฒนาต่อโดยอีกคน การไปแก้ไฟล์ในนั้นทำให้โค้ดสองชุด
แตกกันแล้วรวมกลับยากขึ้นเรื่อยๆ ส่วนไฟล์นี้อยู่ฝั่งเรา แก้เองได้โดยไม่กระทบใคร

ผู้ใช้ร่วมสำหรับหน้าเว็บสาธารณะ
----------------------------
หน้าเว็บนี้ไม่มีระบบเข้าสู่ระบบสำหรับนักเรียน ทุกคนที่เปิดเว็บใช้งานได้เลย แต่ตาราง
บทสนทนาผูกกับผู้ใช้เสมอเพราะออกแบบไว้ตั้งแต่แรกให้เก็บประวัติรายคน จึงใช้บัญชีกลาง
หนึ่งบัญชีแทน

ข้อแลกเปลี่ยนที่ต้องรู้: ประวัติการสนทนาของทุกคนจะกองรวมกันในบัญชีเดียว และตัวจำกัด
อัตราการเรียกก็นับรวมกันทั้งเว็บ ยอมรับได้สำหรับการสาธิตและการใช้งานจริงระดับคณะ
แต่ถ้าจะเปิดใช้วงกว้างควรทำระบบผู้ใช้ให้หน้าเว็บนี้ก่อน
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.course import Course
from app.models.user import User
# ใช้ตัวย่อชื่อตัวเดียวกับที่ตารางค่าเทอมใช้ เพื่อให้การเทียบชื่อสาขาทั้งระบบให้ผล
# เหมือนกัน รวมถึงกรณีที่ชื่อสาขาเป็นคำเดียวกับชื่อปริญญา (การแพทย์แผนไทยประยุกต์)
from app.services.course_scope import degree_level_of, degree_of_title
from app.services.offered import is_offered
from app.services.tuition import _normalise as normalise_title

logger = logging.getLogger("course_advisor")

# อีเมลของบัญชีกลาง ไม่ได้ใช้ส่งอีเมลจริง เป็นเพียงคีย์ที่หาแถวเดิมเจอทุกครั้ง
SHARED_USER_EMAIL = "public-web@stpnru.local"


def shared_user(db: Session) -> User:
    """
    บัญชีกลางของหน้าเว็บสาธารณะ สร้างให้อัตโนมัติในการเรียกครั้งแรก

    ตั้งรหัสผ่านเป็นค่าสุ่มที่ไม่มีใครรู้และไม่เก็บไว้ที่ไหน เพราะไม่มีใครต้องเข้าสู่ระบบ
    ด้วยบัญชีนี้ — มันถูกใช้จากภายในเท่านั้น การเว้นช่องรหัสผ่านไว้ว่างจะเปิดช่องให้
    เข้าสู่ระบบด้วยบัญชีนี้ได้ถ้ามีใครเดาถูก
    """
    user = db.scalar(select(User).where(User.email == SHARED_USER_EMAIL))
    if user is None:
        user = User(
            email=SHARED_USER_EMAIL,
            password_hash=hash_password(uuid.uuid4().hex + uuid.uuid4().hex),
            full_name="ผู้ใช้เว็บไซต์",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


# ชื่อเดิมของสาขาที่คณะปรับปรุงหลักสูตรแล้วเปลี่ยนชื่อ — ฐานข้อมูลของหน้าเว็บอาจใช้
# ชื่อใดชื่อหนึ่ง ถ้าไม่ผูกไว้จะกลายเป็นคนละสาขากันทั้งที่เป็นหลักสูตรเดียวกัน
_ALIASES: list[tuple[str, str]] = [
    ("เทคโนโลยีอาหารและความเป็นผู้ประกอบการสมัยใหม่", "วิทยาศาสตร์และเทคโนโลยีการอาหาร"),
    ("เทคโนโลยีผลิตภัณฑ์ชีวภาพกับการประกอบธุรกิจ", "นวัตกรรมและเทคโนโลยีผลิตภัณฑ์"),
    ("การจัดการสิ่งแวดล้อมและทรัพยากรธรรมชาติ", "วิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม"),
]


# รหัสตัวเลือกในแบบสอบถามของหน้าเว็บ -> ข้อความที่ผู้ใช้เห็นและกดเลือกจริง
#
# ทำไมต้องแปล
# ----------
# หน้าเว็บเก็บ "รหัส" ของตัวเลือกไว้แล้วส่งรหัสนั้นมา ไม่ได้ส่งข้อความที่ผู้ใช้เห็น
# ระบบจับคู่ทำงานด้วยการแปลงคำตอบเป็นเวกเตอร์แล้ววัดความใกล้เคียงกับเนื้อหาหลักสูตร
# ซึ่งเป็นภาษาไทยล้วน คำว่า "tech" หรือ "career-growth" จึงแทบไม่มีความหมายให้วัด
# ผลคือทุกหลักสูตรได้คะแนนใกล้กันหมดจนอันดับแทบสุ่ม — อาการที่เห็นคือ 54/54/48
#
# ระวัง: รหัสกับข้อความในหน้าเว็บไม่ตรงกันหลายคู่ (id 'math' คู่กับ "วิเคราะห์ แยกแยะ
# และหาสาเหตุของปัญหา", id 'creative' คู่กับ "ชอบเขียนโค้ด พัฒนาโปรแกรม") ตารางนี้จึง
# ยึดตามข้อความที่แสดงบนปุ่มจริง ซึ่งคือสิ่งที่ผู้ใช้ตั้งใจเลือก ไม่ใช่ความหมายของรหัส
#
# และรหัสเดียวกันมีความหมายต่างกันคนละข้อ ('innovation' เป็น "สุขภาพและการแพทย์" ใน
# ข้อความสนใจ แต่เป็น "ทำงานเพื่อสังคม" ในข้อเป้าหมายอาชีพ) จึงต้องแยกตารางรายข้อ
# ห้ามรวมเป็นตารางเดียว
OPTION_LABELS: dict[str, dict[str, str]] = {
    "track": {
        "sci-math": "วิทย์-คณิต",
        "art-cal": "ศิลป์-คำนวณ",
        "art-lang": "ศิลป์-ภาษา",
        "voc": "ปวช.-ปวส.",
        "other": "อื่นๆ",
    },
    "interests": {
        "tech": "เทคโนโลยีและคอมพิวเตอร์",
        "science": "วิทยาศาสตร์และการทดลอง",
        "health": "คณิตศาสตร์และการวิเคราะห์",
        "environment": "ธุรกิจและการจัดการ",
        "food": "เกษตรและสิ่งแวดล้อม",
        "agriculture": "อาหารและโภชนาการ",
        "industry": "การออกแบบและสื่อสร้างสรรค์",
        "innovation": "สุขภาพและการแพทย์",
    },
    "skills": {
        "math": "ชอบวิเคราะห์ แยกแยะ และหาสาเหตุของปัญหา",
        "programming": "ถนัดตัวเลข การคิดคำนวณ และการแก้โจทย์ปัญหา",
        "creative": "ชอบเขียนโค้ด พัฒนาโปรแกรม",
        "teamwork": "ถนัดการเขียน เรียบเรียง และสื่อสารความคิด",
        "research": "ชอบทดลอง สังเกต และค้นหาคำตอบด้วยตนเอง",
        "practical": "ชอบคิดไอเดียใหม่ ๆ ออกแบบ สร้างสรรค์ผลงาน",
        "analysis": "ถนัดการทำงานเป็นทีม ประสานงาน และช่วยเหลือผู้อื่น",
        "communication": "ถนัดการพูด นำเสนอข้อมูลต่อหน้าคนหมู่มาก",
    },
    "goals": {
        "career-growth": "ทำงานในบริษัทขนาดใหญ่",
        "high-income": "เป็นเจ้าของธุรกิจ",
        "help-people": "สร้างสรรค์นวัตกรรม",
        "innovation": "ทำงานเพื่อสังคม",
        "international": "ฟรีแลนซ์",
        "business": "ศึกษาต่อ",
    },
    "environment": {
        "office": "ทำงานในออฟฟิศ",
        "remote": "ทำงานภาคสนาม",
        "outdoor": "ทำงานที่ไหนก็ได้",
        "flexible": "ทำงานเป็นทีม",
        "collaborative": "ทำงานเดี่ยว โฟกัสกับงาน",
    },
}


def label_of(field: str, value: str) -> str:
    """
    แปลรหัสตัวเลือกเป็นข้อความที่ผู้ใช้เห็น คืนค่าเดิมถ้าไม่รู้จัก

    คืนค่าเดิมแทนการทิ้ง เพราะหน้าเว็บอาจส่งข้อความไทยมาตรงๆ อยู่แล้วในบางข้อ
    (ข้อวิชาที่ชอบส่งเป็นชื่อวิชาภาษาไทย ไม่ได้ใช้รหัส) และถ้ามีการเพิ่มตัวเลือกใหม่
    ที่ยังไม่ได้ใส่ในตาราง การส่งรหัสดิบไปยังดีกว่าการตัดคำตอบข้อนั้นทิ้งทั้งข้อ
    """
    return OPTION_LABELS.get(field, {}).get(value, value)


def labels_of(field: str, values) -> list[str]:
    return [label_of(field, v) for v in (values or [])]


# ลำดับมาตรฐานของตัวเลือกแต่ละข้อ = ลำดับที่เขียนไว้ใน OPTION_LABELS
_LABEL_RANK: dict[str, dict[str, int]] = {
    field: {label: rank for rank, label in enumerate(table.values())}
    for field, table in OPTION_LABELS.items()
}


def canonical_labels(field: str, values) -> list[str]:
    """
    แปลคำตอบแบบเลือกได้หลายข้อเป็นข้อความ แล้วตัดตัวซ้ำและเรียงลำดับให้คงที่

    ทำไมต้องเรียง
    ------------
    หน้าเว็บเก็บตัวเลือกตามลำดับที่ผู้ใช้กด แล้วลำดับนั้นกลายเป็นลำดับคำในข้อความที่ถูก
    แปลงเป็นเวกเตอร์ เลือก "คณิตศาสตร์" ก่อน "คอมพิวเตอร์" กับกดสลับกันจึงได้ข้อความ
    ต่างกัน เวกเตอร์ต่างกัน และเปอร์เซ็นต์ของทุกสาขาขยับพร้อมกัน ทั้งที่คำตอบชุดเดียวกัน

    ลำดับที่ใช้
    ---------
    ตัวเลือกที่รู้จักเรียงตามลำดับใน OPTION_LABELS ตัวที่ไม่รู้จัก (เช่นชื่อวิชาซึ่งไม่มี
    ตาราง หรือตัวเลือกที่หน้าเว็บเพิ่มใหม่) ต่อท้ายโดยเรียงตามตัวอักษร ไม่มีคำตอบใดถูกทิ้ง

    ตัดตัวซ้ำหลังแปลแล้ว รหัสกับข้อความไทยของตัวเลือกเดียวกันจึงนับเป็นข้อเดียว
    """
    rank = _LABEL_RANK.get(field, {})
    unique = dict.fromkeys(labels_of(field, values))
    return sorted(unique, key=lambda v: (0, rank[v], "") if v in rank else (1, 0, str(v)))


def _edition_year(title: str) -> int:
    import re

    m = re.search(r"\(พ\.ศ\.\s*(\d{4})\)", title)
    return int(m.group(1)) if m else 0


def _keys_for(title: str) -> list[str]:
    base = normalise_title(title)
    keys = [base]
    for pair in _ALIASES:
        if any(normalise_title(name) == base for name in pair):
            keys.extend(normalise_title(name) for name in pair)
    return list(dict.fromkeys(keys))


# SQLSTATE ที่ยอมให้ถอยไปใช้พฤติกรรมเดิม — คือ "ฐานนี้ยังไม่มีตารางการ์ดของเว็บ"
#
# ฐานทดสอบและฐานรุ่นเดิมบางชุดไม่มี schema `web` การอ่านเสริมสองฟังก์ชันข้างล่าง
# จึงต้องยอมให้ล้มได้โดยไม่ทำให้คำขอทั้งคำขอพัง · แต่ยอมได้เฉพาะสามรหัสนี้
# ข้อผิดพลาดอื่น — SQL เขียนผิด สิทธิ์ไม่พอ การเชื่อมต่อขัดข้อง ชนิดข้อมูลไม่ตรง —
# **ต้องโยนต่อ** ไม่ใช่กลบเป็น "ไม่พบข้อมูล" เพราะสองอย่างนั้นแก้ด้วยวิธีคนละแบบ
# และการกลบทำให้ระบบตอบผิดเงียบ ๆ โดยไม่มีใครรู้ว่าเสีย
_MISSING_WEB_SCHEMA_SQLSTATES = frozenset({
    "3F000",  # invalid_schema_name — ยังไม่มี schema web
    "42P01",  # undefined_table — ไม่มีตาราง web.site_courses
    "42703",  # undefined_column — ตารางมีแต่ยังไม่มีคอลัมน์ที่ใช้
})


def _sqlstate_of(error: Exception) -> str | None:
    """
    รหัส SQLSTATE จากข้อผิดพลาดของไดรเวอร์ · คืน None ถ้าอ่านไม่ได้

    psycopg 3 เก็บไว้ที่ `sqlstate` ส่วน psycopg 2 ใช้ชื่อ `pgcode`
    อ่านทั้งสองชื่อเพื่อไม่ให้ผูกกับรุ่นของไดรเวอร์
    """
    driver_error = getattr(error, "orig", None)
    for attribute in ("sqlstate", "pgcode"):
        code = getattr(driver_error, attribute, None)
        if code:
            return str(code)
    return None


def _is_missing_web_schema(error: ProgrammingError) -> bool:
    """ข้อผิดพลาดนี้คือ "ฐานนี้ยังไม่มีตารางหรือคอลัมน์การ์ดของเว็บ" ใช่หรือไม่"""
    return _sqlstate_of(error) in _MISSING_WEB_SCHEMA_SQLSTATES


def _log_unexpected_card_read(event: str, error: ProgrammingError, scope: str) -> None:
    """
    บันทึกข้อผิดพลาดที่ไม่ได้ตั้งใจรองรับ ก่อนผู้เรียกโยนต่อ

    log เฉพาะ **ชื่อเหตุการณ์ ชนิดข้อผิดพลาด และ SQLSTATE** กับขอบเขตที่อ่าน
    (จำนวนการ์ด) ไม่ใส่คำสั่ง SQL ค่าพารามิเตอร์ สายเชื่อมต่อ หรือค่าลับใด ๆ
    เพราะ log ของเส้นทางสาธารณะนี้ถูกอ่านโดยคนที่ไม่ควรเห็นค่าเหล่านั้น
    """
    driver_error = getattr(error, "orig", None)
    logger.error("%s: อ่านตารางการ์ดของเว็บไม่สำเร็จ · ชนิด %s · SQLSTATE %s · %s",
                 event, type(driver_error or error).__name__,
                 _sqlstate_of(error) or "ไม่ทราบ", scope)


def _linked_course_id(db: Session, card_id: str) -> uuid.UUID | None:
    """
    รหัสหลักสูตรที่ "เซิร์ฟเวอร์" ผูกไว้กับการ์ดใบนี้ — อ่านจาก web.site_courses เอง

    **ไม่อ่านจาก payload ที่ผู้เรียกส่งมา** เพราะเส้นทางนี้เปิดให้หน้าเว็บสาธารณะเรียกได้
    ถ้าเชื่อ course_id ที่ส่งมา ใครก็บังคับให้ระบบหยิบเอกสารของหลักสูตรอื่นมาตอบได้

    คืน None เมื่อการ์ดไม่มีรหัสที่ใช้ได้ ไม่พบแถวที่เผยแพร่ หรือแถวนั้นไม่ได้ผูก
    หลักสูตรไว้ · และคืน None เมื่อ **ฐานนี้ไม่มีตารางการ์ดของเว็บ** (SQLSTATE
    3F000 / 42P01 / 42703 — เช่นฐานรุ่นเดิมที่ยังไม่มี schema web) ซึ่งเป็นกรณีที่
    ตกลงให้ใช้พฤติกรรมเดิมคือ "จับคู่ไม่ได้" ต่อไปได้

    **ข้อผิดพลาดอื่นถูกโยนต่อ** ไม่กลบเป็น "ไม่พบข้อมูล" — SQL เขียนผิด สิทธิ์ไม่พอ
    หรือการเชื่อมต่อขัดข้อง เป็นความเสียหายที่ต้องเห็น ไม่ใช่ผลลัพธ์ที่ใช้งานต่อได้

    **ต้องครอบด้วย savepoint** เพราะเมื่อคำสั่ง SQL ล้มใน PostgreSQL ทรานแซกชันทั้งก้อน
    จะเข้าสถานะ aborted คำสั่งถัดไปทุกคำสั่งในเซสชันเดียวกันจะล้มตามด้วย
    `InFailedSqlTransaction` ถ้าจับข้อผิดพลาดแล้วคืน None เฉย ๆ ผู้เรียกจะพังทีหลัง
    ในจุดที่ไม่เกี่ยวข้องกันเลย และหาสาเหตุยากมาก

    ใช้ savepoint แทนการ rollback ทั้งก้อน เพราะฟังก์ชันนี้เป็นเพียงการอ่านเสริม
    **ไม่มีสิทธิ์ทิ้งงานที่ผู้เรียกทำค้างไว้**
    """
    try:
        uuid.UUID(card_id)
    except (ValueError, AttributeError, TypeError):
        return None
    try:
        # begin_nested() = SAVEPOINT · ล้มแล้วย้อนกลับแค่ถึงจุดนี้
        # ทรานแซกชันของผู้เรียกยังใช้ต่อได้ตามปกติ
        with db.begin_nested():
            row = db.execute(
                text("select course_id from web.site_courses where id = :i and is_published"),
                {"i": card_id},
            ).first()
    except ProgrammingError as error:
        event = "ทางสำรองการจับคู่"
        if not _is_missing_web_schema(error):
            _log_unexpected_card_read(event, error, "อ่านความสัมพันธ์ของการ์ด 1 ใบ")
            raise
        logger.warning("%s: ฐานนี้ยังไม่มีตารางหรือคอลัมน์การ์ดของเว็บ (SQLSTATE %s)"
                       " จึงไม่มีทางสำรองให้ใช้", event, _sqlstate_of(error))
        return None
    return row[0] if row and row[0] else None


def _card_degree_levels(db: Session, card_ids: list[str]) -> dict[str, str]:
    """
    ระดับปริญญาของการ์ดตามฐานของเซิร์ฟเวอร์ — อ่านจาก `web.site_courses.detail`

    **ไม่อ่านจาก payload** ด้วยเหตุผลเดียวกับ `_linked_course_id()` คือเส้นทางนี้
    เปิดให้หน้าเว็บสาธารณะเรียก ถ้าเชื่อ `level` ที่ส่งมา ใครก็ประกาศว่าการ์ดปริญญาตรี
    เป็นปริญญาโทเพื่อให้ระบบหยิบเล่มของอีกระดับมาตอบได้

    ทำไมต้องมีฟังก์ชันนี้ (ตรวจพบ 10 พ.ย. 2569)
    ------------------------------------------
    หน้าเว็บส่ง `level` มาเฉพาะเส้นทางเปรียบเทียบ · เส้นทางแนะนำสาขาส่งแถวจาก
    `/site/courses` ตรง ๆ ซึ่งไม่มีช่องนี้ และ `WebCourse` ก็ไม่มีช่อง `detail`
    ค่าที่หน้าเว็บมีอยู่จึงถูกทิ้งที่ชั้นตรวจรูปแบบ ผลคือทางสำรองการจับคู่ (ซึ่งบังคับว่า
    ต้องรู้ระดับปริญญา) **ไม่เคยทำงานในเส้นทางแนะนำสาขาเลย** ทั้งที่ถูกเพิ่มมาเพื่อ
    เส้นทางนั้น การ์ด "เทคโนโลยีการเกษตรสมัยใหม่" จึงยังถูกข้ามทุกครั้งที่จัดอันดับ

    การ์ดที่ไม่เผยแพร่ ไม่มีรหัสนั้น หรือช่อง `detail.level` ว่าง จะไม่อยู่ในผลที่คืน
    ผู้เรียกต้องถือว่า "ไม่รู้ระดับของการ์ดใบนั้น" แล้วจึงถอยไปใช้ค่าที่ส่งมา ไม่ใช่เดาให้

    คืนตารางว่างเมื่อ **ฐานนี้ไม่มีตารางการ์ดของเว็บ** (SQLSTATE 3F000 / 42P01 / 42703)
    ซึ่งเป็นกรณีที่ตกลงให้ใช้พฤติกรรมเดิมต่อได้ · **ข้อผิดพลาดอื่นถูกโยนต่อ**
    ด้วยเหตุผลเดียวกับ `_linked_course_id()`

    อ่านทีเดียวทุกใบ ไม่ใช่ใบละคิวรี เพราะหน้าเว็บส่งการ์ดมาสิบกว่าใบต่อคำขอ
    """
    wanted = []
    for card_id in card_ids:
        try:
            uuid.UUID(card_id)
        except (ValueError, AttributeError, TypeError):
            continue
        wanted.append(card_id)
    if not wanted:
        return {}
    try:
        # savepoint ด้วยเหตุผลเดียวกับ _linked_course_id() — ดูหมายเหตุที่นั่น
        with db.begin_nested():
            rows = db.execute(
                text("select id::text, detail->>'level' from web.site_courses"
                     " where id = any(cast(:ids as uuid[])) and is_published"),
                {"ids": wanted},
            ).all()
    except ProgrammingError as error:
        event = "การจับคู่"
        if not _is_missing_web_schema(error):
            _log_unexpected_card_read(event, error,
                                      f"อ่านระดับปริญญาของการ์ด {len(wanted)} ใบ")
            raise
        logger.warning("%s: ฐานนี้ยังไม่มีตารางหรือคอลัมน์การ์ดของเว็บ (SQLSTATE %s)"
                       " จึงไม่รู้ระดับปริญญาของการ์ด %d ใบ",
                       event, _sqlstate_of(error), len(wanted))
        return {}
    levels = {}
    for card_id, raw in rows:
        level = degree_level_of(raw or "")
        if level is not None:
            levels[card_id] = level
    return levels


def _match_by_link(db: Session, item: dict, latest_by_level: dict, used: set,
                   card_levels: dict[str, str]) -> Course | None:
    """
    ทางสำรองเมื่อเทียบชื่อไม่ได้ — ใช้ความสัมพันธ์ที่ผู้ดูแลผูกไว้แล้ว

    ทำไมต้องมี
    ---------
    ชื่อบนการ์ดกับชื่อในเล่ม มคอ.2 ไม่จำเป็นต้องตรงกัน การ์ด "เทคโนโลยีการเกษตรสมัยใหม่"
    คู่กับเล่ม "…สาขาวิชา**การจัดการ**เทคโนโลยีการเกษตรสมัยใหม่…" ซึ่งเทียบชื่อแล้วคนละคีย์
    ผลคือสาขานี้ถูกข้ามทุกครั้งที่จัดอันดับ ไม่ว่าคะแนนจะสูงแค่ไหน (ตรวจพบ 7 พ.ย. 2569
    จากชุดทดสอบ 26 โปรไฟล์ ที่สาขานี้ไม่ติด 3 อันดับแรกเลยสักเคส)

    **ไม่ใช้การเทียบชื่อแบบหลวมหรือการตัดคำ** เพราะคลังนี้มี "การจัดการเทคโนโลยีการเกษตร
    และบริหารทรัพยากรชุมชน" ระดับโทและเอกอยู่ด้วย การตัดคำว่า "การจัดการ" ทิ้งจะทำให้
    สองสาขาที่คนละเรื่องกันชนกันทันที

    ด่านที่ต้องผ่านครบ ไม่งั้นถือว่าจับคู่ไม่ได้เหมือนเดิม
        1. การ์ดต้องมีรหัส และต้องไม่ระบุปีหลักสูตรมาในชื่อ (ระบุปี = ต้องได้เล่มปีนั้น)
        2. ความสัมพันธ์ต้องอ่านจากฐานของเซิร์ฟเวอร์ ไม่ใช่จาก payload
        3. หลักสูตรปลายทางต้องมีอยู่จริง ใช้งานอยู่ และอยู่ในรายการที่คณะเปิดรับ
        4. การ์ดต้องระบุระดับปริญญามา และต้องตรงกับหลักสูตรปลายทาง (ไม่ระบุ = จับคู่ไม่ได้)
        5. ต้องไม่ไปชนกับหลักสูตรที่การ์ดใบอื่นจับคู่ไปแล้ว
    ผ่านแล้วจึงเลือกฉบับด้วย **กติกาเดิม** คือฉบับล่าสุดของสาขาและระดับเดียวกันนั้น
    ไม่ยึดฉบับที่ลิงก์ชี้ตรง ๆ เพราะลิงก์ไม่ได้อัปเดตเองเมื่อมีเล่มปรับปรุงใหม่
    """
    card_id = str(item.get("id") or "").strip()
    title = str(item.get("title") or "")
    if not card_id or _edition_year(title):
        return None

    course_id = _linked_course_id(db, card_id)
    if course_id is None:
        return None
    course = db.get(Course, course_id)
    if course is None:
        logger.warning("ทางสำรองการจับคู่: การ์ด %s ผูกไว้กับหลักสูตรที่ไม่มีอยู่แล้ว", card_id)
        return None
    if not course.is_active or not is_offered(course.title):
        logger.warning("ทางสำรองการจับคู่: การ์ด %s ผูกไว้กับหลักสูตรที่ไม่ได้เปิดเสนอ (%s)",
                       card_id, course.title[:60])
        return None

    key = normalise_title(course.title)
    level = degree_level_of(degree_of_title(course.title))
    if level is None:
        return None
    # ระดับปริญญาต้องมาจากฐานของเซิร์ฟเวอร์ก่อน แล้วจึงถอยไปใช้ค่าที่ผู้เรียกส่งมา
    #
    # ถอยได้เฉพาะเมื่อเซิร์ฟเวอร์ไม่มีค่า (เช่นฐานที่ยังไม่มี schema web) เพื่อไม่ให้
    # ผู้เรียกรุ่นเดิมที่ส่ง level มาเองพัง · เมื่อเซิร์ฟเวอร์มีค่า ค่านั้นชนะเสมอ
    # ค่า level ปลอมใน payload จึงเปลี่ยนเล่มที่หยิบมาไม่ได้
    want = (card_levels.get(card_id)
            or degree_level_of(item.get("level") or "")
            or degree_level_of(title))
    if want is None:
        # **ต้องรู้ระดับปริญญาเสมอจึงจะใช้ทางสำรองได้**
        #
        # ไม่อนุมานจากการที่ "ตอนนี้คลังมีระดับเดียว" เพราะคลังโตขึ้นเรื่อย ๆ
        # วันที่มีเล่มโทของสาขาเดียวกันเข้ามา การอนุมานเดิมจะกลายเป็นการเดาผิด
        # โดยไม่มีอะไรเปลี่ยนในโค้ดให้ใครสังเกตเห็น
        logger.warning("ทางสำรองการจับคู่: ไม่รู้ระดับปริญญาของการ์ด %s", card_id)
        return None
    if want != level:
        logger.warning("ทางสำรองการจับคู่: การ์ด %s อยู่ระดับ %s แต่หลักสูตรที่ผูกไว้เป็น %s",
                       card_id, want, level)
        return None

    chosen = latest_by_level.get((key, level), course)
    if chosen.id in used:
        logger.warning("ทางสำรองการจับคู่: การ์ด %s ชี้ไปหลักสูตรที่การ์ดใบอื่นจับคู่ไปแล้ว",
                       card_id)
        return None
    logger.info("ทางสำรองการจับคู่: การ์ด %s (%s) -> %s",
                card_id, title[:40], chosen.title[:60])
    return chosen


def match_by_title(db: Session, sent: list[dict]) -> tuple[list[tuple[dict, Course]], list[dict]]:
    """
    จับคู่สาขาที่หน้าเว็บส่งมากับหลักสูตรในคลังเอกสาร โดยเทียบจากชื่อ

    เทียบด้วยชื่อ ไม่ใช่รหัส เพราะสองฐานข้อมูลใช้รหัสคนละชุดกันโดยสิ้นเชิง

    เมื่อสาขาหนึ่งมีเอกสารสองฉบับ เลือกฉบับปีล่าสุด เพราะเป็นหลักสูตรที่ใช้อยู่จริง

    **ยกเว้นผู้เรียกระบุปีมาในชื่อ** เช่น "…สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)" — กรณีนั้น
    ต้องได้เล่มปีนั้นเท่านั้น เพราะค่าบางอย่างต่างกันจริงระหว่างฉบับ (คณิตศาสตร์
    2564 = 130 หน่วยกิต · 2569 = 124 หน่วยกิต) การถอยไปใช้ฉบับล่าสุดทั้งที่ผู้เรียก
    ระบุปีไว้ ทำให้ได้ตัวเลขของอีกเล่มโดยไม่มีอะไรบอก (พบจากการตรวจ 16 ต.ค. 2569)

    ถ้าระบุปีมาแล้วไม่มีเล่มของปีนั้น จะถือว่า "จับคู่ไม่ได้" ไม่ใช่ถอยไปเล่มอื่นเงียบๆ

    **ระดับปริญญาก็ต้องตรงด้วย** คลังนี้มีสาขาที่ชื่อและปีเดียวกันแต่คนละระดับ
    (การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน พ.ศ. 2568 มีทั้งโทและเอก)
    และ normalise_title() ตัดชื่อปริญญาทิ้ง ทั้งสองเล่มจึงได้คีย์เดียวกัน
    ผู้เรียกส่งระดับมาในช่อง level หรือให้ชื่อขึ้นต้นด้วย "(ปริญญาโท)" ก็ได้
    ถ้าไม่บอกระดับทั้งที่ชื่อนั้นมีหลายระดับ จะถือว่าจับคู่ไม่ได้ แทนการเดาให้

    คืนทั้งรายการที่จับคู่ได้และไม่ได้ ผู้เรียกต้องบอกผู้ใช้ว่าสาขาไหนไม่มีเอกสาร
    ไม่ใช่เงียบๆ แล้วตอบเฉพาะที่เหลือ
    """
    latest: dict[str, Course] = {}
    by_edition: dict[tuple[str, int], Course] = {}
    # ดัชนีที่แยกระดับปริญญา — normalise_title() ตัดชื่อปริญญาทิ้ง เล่มโทกับเล่มเอก
    # ของสาขาเดียวกันจึงได้คีย์เดียวกัน ถ้าไม่มีดัชนีนี้จะเลือกเล่มเดียวให้ทั้งสองรายการ
    latest_by_level: dict[tuple[str, str], Course] = {}
    by_edition_level: dict[tuple[str, int, str], Course] = {}
    levels_of_key: dict[str, set[str]] = {}

    # ระดับปริญญาของการ์ดตามฐานของเซิร์ฟเวอร์ — อ่านครั้งเดียวสำหรับทุกรายการที่ส่งมา
    card_levels = _card_degree_levels(
        db, [str(item.get("id") or "").strip() for item in sent])

    for c in db.scalars(select(Course).where(Course.is_active)).all():
        key = normalise_title(c.title)
        year = _edition_year(c.title)
        by_edition[(key, year)] = c
        seen = latest.get(key)
        if seen is None or year > _edition_year(seen.title):
            latest[key] = c

        level = degree_level_of(degree_of_title(c.title))
        if level is not None:
            levels_of_key.setdefault(key, set()).add(level)
            by_edition_level[(key, year, level)] = c
            seen_lv = latest_by_level.get((key, level))
            if seen_lv is None or year > _edition_year(seen_lv.title):
                latest_by_level[(key, level)] = c

    matched: list[tuple[dict, Course]] = []
    unmatched: list[dict] = []
    for item in sent:
        title = item.get("title", "")
        year = _edition_year(title)
        keys = _keys_for(title)
        # ระดับปริญญาของรายการนี้ — ฐานของเซิร์ฟเวอร์ชนะก่อน แล้วจึงถอยไปใช้ช่อง level
        # ที่ผู้เรียกส่งมา และสุดท้ายอ่านจากชื่อที่ส่งมา (ชื่อบนหน้าเว็บอาจขึ้นต้นด้วย
        # "(ปริญญาโท)" ซึ่งบอกระดับอยู่ในตัว)
        #
        # ให้ฐานชนะเพราะเส้นทางนี้เปิดให้หน้าเว็บสาธารณะเรียก · ค่า level ปลอมใน payload
        # จะทำให้ระบบหยิบเล่มของอีกระดับมาตอบได้ · ผู้เรียกฝั่งเซิร์ฟเวอร์ที่ไม่มีรหัสการ์ด
        # (เช่น /course-facts ส่ง id ว่าง) ยังใช้ช่อง level ของตัวเองได้เหมือนเดิม
        want = (card_levels.get(str(item.get("id") or "").strip())
                or degree_level_of(item.get("level") or "")
                or degree_level_of(title))

        if want is not None:
            if year:
                hit = next((by_edition_level[(k, year, want)] for k in keys
                            if (k, year, want) in by_edition_level), None)
            else:
                hit = next((latest_by_level[(k, want)] for k in keys
                            if (k, want) in latest_by_level), None)
        elif any(len(levels_of_key.get(k, ())) > 1 for k in keys):
            # ชื่อนี้มีหลายระดับปริญญา แต่ผู้เรียกไม่ได้บอกว่าระดับไหน
            #
            # **ถือว่าจับคู่ไม่ได้ ไม่ใช่หยิบเล่มล่าสุดมาให้**
            # เดิมหยิบเล่มแรกที่เจอ ผลคือการเปรียบเทียบ "โท vs เอก" ได้เล่มโททั้งสองคอลัมน์
            # คือเอาเล่มเดียวมาเทียบกับตัวเอง โดยไม่มีอะไรบอกผู้ใช้ (ตรวจพบ 27 ต.ค. 2569)
            # ผู้เรียกเห็น unmatched แล้วไปบอกผู้ใช้ได้ว่าต้องระบุระดับ
            hit = None
        elif year:
            # ระบุปีมา → หาเฉพาะเล่มปีนั้น ไม่มีก็ถือว่าจับคู่ไม่ได้
            hit = next((by_edition[(k, year)] for k in keys if (k, year) in by_edition), None)
        else:
            hit = next((latest[k] for k in keys if k in latest), None)

        if hit is not None:
            matched.append((item, hit))
        else:
            unmatched.append(item)

    # ── ทางสำรอง: ใช้ความสัมพันธ์ที่ผูกไว้ เมื่อเทียบชื่อไม่ได้เท่านั้น ──
    #
    # วางไว้หลังลูปหลักโดยตั้งใจ การ์ดที่เทียบชื่อได้อยู่แล้วจึงได้ผลเหมือนเดิมทุกใบ
    if unmatched:
        used = {c.id for _, c in matched}
        still: list[dict] = []
        for item in unmatched:
            hit = _match_by_link(db, item, latest_by_level, used, card_levels)
            if hit is None:
                still.append(item)
                continue
            used.add(hit.id)
            matched.append((item, hit))
        unmatched = still

    if unmatched:
        # ปัญหานี้ซ่อนอยู่ได้นานเพราะไม่มีใครเห็น — เส้นทางแนะนำสาขาทิ้ง unmatched ไปเฉย ๆ
        # บันทึกเฉพาะรหัสและชื่อสาขา ซึ่งเป็นข้อมูลสาธารณะบนหน้าเว็บ ไม่มีคำตอบของผู้ใช้
        logger.warning("จับคู่สาขากับเอกสารไม่ได้ %d รายการ: %s", len(unmatched),
                       ", ".join(str(u.get("title") or u.get("id") or "?")[:40]
                                 for u in unmatched))
    return matched, unmatched
