"""
Vector search บน course_chunks (pgvector) — item 2 ของ requirement
("ดึงข้อมูลจาก Vector Database")

SECURITY: ใช้ SQLAlchemy expression/ORM ทั้งหมด ไม่มี string interpolation
ของ input ผู้ใช้เข้า SQL โดยตรง (ป้องกัน SQL injection)
"""
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.course import Course, CourseChunk
from app.schemas.course import SearchResultChunk

logger = logging.getLogger("course_advisor")


def search_similar_chunks(
    db: Session,
    query_embedding: list[float],
    top_k: int = 8,
    course_ids: list[uuid.UUID] | None = None,
) -> list[SearchResultChunk]:
    """
    Cosine-distance ANN search ผ่าน pgvector operator `<=>`.
    similarity = 1 - distance (ค่ายิ่งมากยิ่งใกล้เคียง)
    """
    distance = CourseChunk.embedding.cosine_distance(query_embedding)

    stmt = (
        select(CourseChunk, Course.title, distance.label("distance"))
        .join(Course, Course.id == CourseChunk.course_id)
        .where(Course.is_active.is_(True))
        .order_by(distance)
        .limit(top_k)
    )
    # จำกัดขอบเขตเมื่อระบุได้ว่าคำถามถามถึงหลักสูตรใด (ดู services/course_scope.py)
    if course_ids:
        stmt = stmt.where(CourseChunk.course_id.in_(course_ids))

    if course_ids:
        # ivfflat เลือก candidate จากดัชนีก่อนแล้วจึงกรองด้วย WHERE ผลคือเมื่อกรอง
        # ให้เหลือหลักสูตรเดียว (422 จาก 7,301 chunk) candidate ที่ดัชนีเลือกมา
        # อาจไม่มีของหลักสูตรนั้นเลย แล้วคืนผลลัพธ์ว่างโดยไม่แจ้งข้อผิดพลาด
        # — ทดสอบแล้วได้ 0 แถวทั้งที่หลักสูตรนั้นมี chunk อยู่จริง 422 ก้อน
        #
        # เมื่อกรองแล้วเหลือข้อมูลน้อย การไล่คำนวณระยะทางตรงๆ ทั้งชุดเร็วอยู่แล้ว
        # และให้ผลที่ถูกต้องแน่นอน จึงปิดการใช้ดัชนีเฉพาะกรณีนี้
        # (SET LOCAL มีผลเฉพาะใน transaction ปัจจุบัน ไม่กระทบ query อื่น)
        db.execute(text("SET LOCAL enable_indexscan = off"))
        db.execute(text("SET LOCAL enable_bitmapscan = off"))

    rows = db.execute(stmt).all()
    return [
        SearchResultChunk(
            chunk_id=chunk.id,
            course_id=chunk.course_id,
            course_title=title,
            page_number=chunk.page_number,
            content=chunk.content,
            score=round(1.0 - float(dist), 4),
        )
        for chunk, title, dist in rows
    ]


@dataclass(frozen=True)
class WebChunk:
    """
    ชิ้นข้อความจากหน้าเว็บคณะ (web.page_chunks) — รูปร่างเท่าที่ answer_evidence.Chunk
    และ chat._format_chunks ใช้

    แยกจาก SearchResultChunk เพราะหน้าเว็บไม่มีหลักสูตรและไม่มีเลขหน้า การทำให้
    course_id ของชนิดเดิมว่างได้จะกระทบทุกจุดที่เชื่อว่าช่องนั้นมีค่าเสมอ
    `course_title` คือชื่อหน้า — ใช้ชื่อช่องเดียวกันเพื่อให้ชั้นเลือกหลักฐานใช้ร่วมได้
    """

    chunk_id: uuid.UUID
    course_title: str
    content: str
    score: float
    source_url: str
    published_text: str | None = None
    course_id: None = None
    page_number: None = None
    is_web: bool = True


# เตือนครั้งเดียวต่อโปรเซส ไม่งั้น log จะมีบรรทัดนี้ทุกคำถาม
_web_search_warned = False


def search_web_chunks(db: Session, query_embedding: list[float], top_k: int = 8) -> list[WebChunk]:
    """
    ค้นชิ้นข้อความของหน้าเว็บคณะด้วยเวกเตอร์ตัวเดียวกับที่ค้นเอกสารหลักสูตร

    ตารางยังไม่มี (ยังไม่รัน migration 014) หรืออ่านไม่ได้ ให้คืนรายการว่าง — แชตต้อง
    ทำงานต่อเหมือนไม่มีแหล่งนี้ · ใช้ SAVEPOINT เพราะคำสั่งที่ล้มใน PostgreSQL ทำให้
    ทรานแซกชันทั้งก้อนใช้ต่อไม่ได้ ซึ่งจะพาคำสั่งถัดไปของคำถามเดียวกันล้มตาม
    """
    global _web_search_warned
    try:
        with db.begin_nested():
            rows = db.execute(
                text("""
                    SELECT id, page_title, content, source_url, published_text,
                           embedding <=> CAST(:q AS vector) AS distance
                      FROM web.page_chunks
                     WHERE is_active
                     ORDER BY distance
                     LIMIT :k
                """),
                {"q": str(list(query_embedding)), "k": top_k},
            ).mappings().all()
    except Exception:  # noqa: BLE001 — แหล่งเสริม ล้มแล้วต้องไม่พาคำตอบล้ม
        if not _web_search_warned:
            _web_search_warned = True
            logger.warning("ค้น web.page_chunks ไม่สำเร็จ — ข้ามแหล่งหน้าเว็บ "
                           "(ต้องรัน db/migrations/014_web_page_chunks.sql ก่อน)", exc_info=True)
        return []
    return [
        WebChunk(
            chunk_id=r["id"],
            course_title=r["page_title"],
            content=r["content"],
            score=round(1.0 - float(r["distance"]), 4),
            source_url=r["source_url"],
            published_text=r["published_text"],
        )
        for r in rows
    ]
