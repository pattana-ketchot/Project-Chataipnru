"""
ข้อมูลหน้าเว็บจาก schema web — Phase 4 ขั้นที่หน้าเว็บเลิกคุยกับ Supabase

    GET /site/courses        รายการหลักสูตรที่เผยแพร่
    GET /site/courses/{id}   หลักสูตรเดียว

ทำไมต้องมีเส้นทางนี้
-------------------
หน้าเว็บเป็น SPA ที่เรียก `supabase.from('courses').select()` จากในเบราว์เซอร์โดยตรง
ซึ่งทำได้เพราะ Supabase แปลงตารางเป็น REST API ให้ เมื่อย้ายข้อมูลมาที่ PostgreSQL ของเรา
เบราว์เซอร์ต่อฐานข้อมูลตรง ๆ ไม่ได้ จึงต้องมีชั้นนี้มาแทน

ชื่อฟิลด์ที่คืนไปใช้ชื่อของปลายทาง (`logo_url` ไม่ใช่ `logo`) หน้าเว็บมีที่แปลงชื่อ
อยู่ที่เดียวคือ src/lib/siteCourses.js การคงชื่อเก่าไว้เพื่อให้แก้น้อยลงจะลากหนี้เดิม
ต่อไปอีกนาน

ไม่ต้องเข้าสู่ระบบ เพราะเป็นข้อมูลที่เปิดให้นักเรียนทั่วไปดูอยู่แล้ว — เหมือนที่
policy ของต้นทางเปิดให้ทุกคนอ่าน `courses`

คืนเฉพาะแถวที่ `is_published` เพราะต้นทางไม่มีธงนี้ (ทุกแถวถือว่าเผยแพร่) แต่ปลายทางมี
และการกรองย้ายจาก RLS มาอยู่ที่นี่แล้ว — ถ้าลืมกรอง ของที่ยังไม่พร้อมจะหลุดออกสาธารณะ
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import feedback_rate_limiter
from app.db.session import get_db
from app.services import llm_usage, missed_questions

router = APIRouter(prefix="/site", tags=["site"])
logger = logging.getLogger("course_advisor")

# course_id คือสิ่งที่การรวมฐานข้อมูลให้มา — เชื่อมหลักสูตรที่แสดงบนเว็บเข้ากับหลักสูตร
# ที่ AI ตอบจากเอกสาร หน้าเว็บใช้มันเรียก /course-facts และ /documents ได้ตรง ๆ
# โดยไม่ต้องเทียบชื่อข้ามฐานอีก
# created_at มีไว้ให้แถบหลักสูตรหน้าแรกเรียงตามลำดับที่เพิ่มเข้ามา ซึ่งเป็นพฤติกรรมเดิม
_COLUMNS = "id, course_id, title, title_en, description, logo_url, careers, detail, created_at, updated_at"


def _row(row) -> dict:
    out = dict(row)
    out["id"] = str(out["id"])
    out["course_id"] = str(out["course_id"]) if out["course_id"] else None
    # careers เป็น TEXT[] ที่อาจเป็น NULL — หน้าเว็บคาดว่าเป็นรายการเสมอ จะได้ไม่ต้องกัน null ทุกที่
    out["careers"] = list(out["careers"] or [])
    for key in ("created_at", "updated_at"):
        out[key] = out[key].isoformat() if out[key] else None
    return out


@router.get("/courses")
def list_courses(db: Session = Depends(get_db)) -> dict:
    """
    รายการหลักสูตรทั้งหมดที่เผยแพร่ เรียงตามชื่อไทย

    คืนทั้งก้อนครั้งเดียวเพราะมี 12 แถว การแบ่งหน้าไม่คุ้มความซับซ้อน
    ถ้าวันหนึ่งมีหลักสูตรหลักร้อย ค่อยเพิ่ม limit/offset ตอนนั้น
    """
    try:
        rows = db.execute(
            text(f"select {_COLUMNS} from web.site_courses where is_published order by title")
        ).mappings().all()
    except Exception:  # noqa: BLE001
        # ยังไม่ได้นำข้อมูลเข้า หรือ schema web ยังไม่มี — บอกให้ชัดว่าอ่านไม่ได้
        # **ห้ามคืนรายการว่างเงียบ ๆ** เพราะหน้าเว็บจะดูเหมือน "ไม่มีหลักสูตร" ทั้งที่อ่านไม่ได้
        logger.exception("อ่าน web.site_courses ไม่สำเร็จ")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "ยังอ่านข้อมูลหลักสูตรไม่ได้ในขณะนี้") from None
    return {"courses": [_row(r) for r in rows]}


@router.get("/courses/{course_id}")
def get_course(course_id: str, db: Session = Depends(get_db)) -> dict:
    """
    หลักสูตรเดียวตามรหัส

    รหัสที่ใช้คือรหัสเดิมจากต้นทาง (ขั้นนำข้อมูลเข้าคงรหัสไว้) ลิงก์ /courses/<id>
    ที่คนเคยบันทึกไว้จึงยังเปิดได้เหมือนเดิมหลังย้าย
    """
    try:
        key = uuid.UUID(course_id)
    except ValueError:
        # ไม่ใช่รหัสที่เป็นไปได้ — ตอบ 404 เหมือนหาไม่เจอ ไม่ใช่ 500
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ไม่พบหลักสูตรนี้") from None

    try:
        row = db.execute(
            text(f"select {_COLUMNS} from web.site_courses where id = :id and is_published"),
            {"id": str(key)},
        ).mappings().first()
    except Exception:  # noqa: BLE001
        logger.exception("อ่าน web.site_courses รายตัวไม่สำเร็จ")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "ยังอ่านข้อมูลหลักสูตรไม่ได้ในขณะนี้") from None

    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ไม่พบหลักสูตรนี้")
    return _row(row)


# ── ข่าวของคณะที่ทีมเขียนเอง ─────────────────────────────────────────

_NEWS_COLUMNS = "id, title, description, category, published_on, image_url, created_at"


@router.get("/news")
def list_news(limit: int = 20, db: Session = Depends(get_db)) -> dict:
    """
    ข่าวที่เผยแพร่แล้วเท่านั้น

    ที่ต้นทาง การกรองนี้เป็น RLS policy `USING (status = 'published')` เมื่อย้ายมาที่นี่
    มันกลายเป็นเงื่อนไขในโค้ด — ลืมเมื่อไรข่าวร่างหลุดออกสาธารณะทันที
    """
    try:
        rows = db.execute(
            text(f"select {_NEWS_COLUMNS} from web.news where status = 'published'"
                 " order by published_on desc nulls last, created_at desc limit :n"),
            {"n": max(1, min(limit, 100))},
        ).mappings().all()
    except Exception:  # noqa: BLE001
        logger.exception("อ่าน web.news ไม่สำเร็จ")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "ยังอ่านข่าวไม่ได้ในขณะนี้") from None

    out = []
    for row in rows:
        item = dict(row)
        item["id"] = str(item["id"])
        item["published_on"] = item["published_on"].isoformat() if item["published_on"] else None
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        out.append(item)
    return {"news": out}


# ── ข่าว SCI Connect ที่ดึงมาจากเว็บต้นทางอัตโนมัติ ──────────────────

_EXTERNAL_COLUMNS = ("slug, title, description, image_url, published_text, detail_url,"
                     " facebook_url, published_at")


@router.get("/external-news")
def list_external_news(limit: int = 15, db: Session = Depends(get_db)) -> dict:
    try:
        rows = db.execute(
            text(f"select {_EXTERNAL_COLUMNS} from web.external_news"
                 " order by published_at desc nulls last, synced_at desc limit :n"),
            {"n": max(1, min(limit, 100))},
        ).mappings().all()
    except Exception:  # noqa: BLE001
        logger.exception("อ่าน web.external_news ไม่สำเร็จ")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "ยังอ่านข่าวไม่ได้ในขณะนี้") from None
    return {"news": [_external_row(r) for r in rows]}


@router.get("/external-news/{slug}")
def get_external_news(slug: str, db: Session = Depends(get_db)) -> dict:
    try:
        row = db.execute(
            text(f"select {_EXTERNAL_COLUMNS} from web.external_news where slug = :slug"),
            {"slug": slug},
        ).mappings().first()
    except Exception:  # noqa: BLE001
        logger.exception("อ่าน web.external_news รายตัวไม่สำเร็จ")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "ยังอ่านข่าวไม่ได้ในขณะนี้") from None

    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ไม่พบข่าวนี้")
    return _external_row(row)


def _external_row(row) -> dict:
    item = dict(row)
    item["published_at"] = item["published_at"].isoformat() if item["published_at"] else None
    return item


# =====================================================================
# ผู้ใช้ให้คะแนนคำตอบของหน้าแชต — POST /site/answer-feedback
#
# ทำไมต้องมี
# ---------
# ทุกวันนี้เรารู้ว่าระบบตอบดีแค่ไหนจากชุดประเมินที่เราเขียนเองเท่านั้น (eval/) ซึ่งวัด
# คำถามที่ "เราคิดว่าเด็กจะถาม" ไม่ใช่คำถามที่เด็กถามจริง · ปุ่มสองปุ่มในหน้าแชตคือ
# ทางเดียวที่ผู้ใช้บอกเราได้โดยไม่ต้องพิมพ์อะไรเลย
#
# สิ่งที่เส้นทางนี้ไม่เก็บ
# ---------------------
# ไม่เก็บคำตอบ ไม่เก็บว่าใครกด ไม่เก็บ IP ไม่เก็บเวลาที่ละเอียดกว่าระดับวัน
# ข้อความคำถามเก็บเฉพาะเมื่อผู้ใช้กดว่าไม่ช่วย ลงตารางแยก (services/missed_questions.py)
# เก็บแค่ (วัน, ชื่อเหตุการณ์, จำนวนครั้ง) จึงไม่มีข้อมูลส่วนบุคคลเลย — หลักเดียวกับ
# ตัวนับที่มีอยู่แล้ว (db/migrations/008_llm_usage_counter.sql)
#
# ทำไมใช้ตารางนับเดิม ไม่สร้างตารางใหม่
# -----------------------------------
# ตัวนับเดิมมีทุกอย่างที่ต้องใช้อยู่แล้ว — คีย์เป็น (วัน, เหตุการณ์) เขียนแบบ UPSERT
# จากเธรดเบื้องหลัง ไม่เขียนฐานข้อมูลในเส้นทางที่ผู้ใช้กำลังรอ และกลืนข้อผิดพลาด
# ของตัวเองทั้งหมด · การเพิ่มเหตุการณ์ชุดใหม่จึง **ไม่ต้องรัน migration เลย**
# ซึ่งแปลว่าการปล่อยไม่ต้องแตะฐานข้อมูลของ production
#
# ราคาที่จ่าย: ตาราง llm_usage_daily ไม่ได้มีแต่เรื่องโมเดลอีกแล้ว คนอ่านตัวเลข
# ต้องกรองด้วยชื่อเหตุการณ์ (ซึ่งเอกสารของตัวนับก็บอกไว้แล้วว่าห้ามรวมทุกเหตุการณ์)
# ถ้าวันหนึ่งอยากแยกตามสาขาหรืออยากเก็บข้อความคำถามที่ถูกกดว่าไม่ช่วย ต้องมีตารางของ
# ตัวเอง (migration ใหม่) ไม่ควรดันต่อในตารางนี้
#
# ชื่อเหตุการณ์ที่นับ — ชุดปิด สี่ค่า ไม่มีค่าจากผู้ใช้ปนอยู่ในชื่อเลย
#
#     feedback:up_cited     กดว่าช่วยได้   · คำตอบนั้นอ้างเอกสาร
#     feedback:up_uncited   กดว่าช่วยได้   · คำตอบนั้นไม่มีเอกสารอ้าง
#     feedback:down_cited   กดว่าไม่ช่วย   · คำตอบนั้นอ้างเอกสาร
#     feedback:down_uncited กดว่าไม่ช่วย   · คำตอบนั้นไม่มีเอกสารอ้าง
#
# ที่แยก cited/uncited เพราะสองกรณีนี้นำไปสู่คนละข้อสรุป — คำตอบที่อ้างเอกสารแล้ว
# ยังถูกกดว่าไม่ช่วย คือปัญหาที่การเติมเอกสารแก้ไม่ได้ ต้องไปดูวิธีเรียบเรียงคำตอบ
# ส่วนคำตอบที่ไม่มีเอกสารอ้างแล้วถูกกดว่าไม่ช่วย คือช่องว่างของคลังความรู้
#
# ชื่อเหล่านี้ถูกล็อกด้วยชุดทดสอบ (backend/tests/test_answer_feedback.py) เพราะถ้า
# เปลี่ยนชื่อแล้วลืมแก้ query ที่ใช้อ่าน ตัวเลขจะดูเหมือนตกเป็นศูนย์ทั้งที่ยังมีคนกด
# =====================================================================
_FEEDBACK_EVENTS = {
    (True, True): "feedback:up_cited",
    (True, False): "feedback:up_uncited",
    (False, True): "feedback:down_cited",
    (False, False): "feedback:down_uncited",
}

# เหตุผลสำเร็จรูปที่ผู้ใช้เลือกได้หลังกดว่าไม่ช่วย — ชุดปิด ไม่มีข้อความอิสระ
#
# ตั้งใจไม่รับข้อความที่ผู้ใช้พิมพ์ในรอบนี้ เพราะการเก็บข้อความทำให้ระบบกลายเป็น
# ที่เก็บข้อมูลของคนอื่น (ต้องมีอายุข้อมูล ต้องมีคนอ่านจริง ต้องกำหนดสิทธิ์การอ่าน)
# ซึ่งยังไม่มีหลักฐานว่าจำเป็น · ถ้า "other" ถูกเลือกเยอะผิดสังเกตค่อยทบทวนใหม่
#
# แต่ละข้อนำไปสู่คนละการแก้ จึงไม่ยุบรวมกัน
#   off_topic ระบบเข้าใจคำถามผิด · wrong ข้อมูลในคลังผิดหรือเก่า
#   no_source คลังความรู้ไม่มีเรื่องนั้น · unclear วิธีเรียบเรียงคำตอบ
_FEEDBACK_REASONS = ("off_topic", "wrong", "no_source", "unclear", "other")


def feedback_event(helpful: bool, cited: bool) -> str:
    """ชื่อเหตุการณ์ของการกดหนึ่งครั้ง — แยกออกมาเพื่อให้ชุดทดสอบตรวจได้ไม่ต้องยิง HTTP"""
    return _FEEDBACK_EVENTS[(bool(helpful), bool(cited))]


def feedback_reason_event(reason: str) -> str:
    """ชื่อเหตุการณ์ของเหตุผลหนึ่งข้อ · ขึ้นต้นด้วย feedback:why_ เพื่อให้แยกจากยอดกด"""
    return f"feedback:why_{reason}"


class AnswerFeedbackIn(BaseModel):
    """
    helpful: กดนิ้วโป้งขึ้นหรือลง · cited: คำตอบใบนั้นอ้างเอกสารหรือไม่
    reason: เหตุผลที่เลือกหลังกดว่าไม่ช่วย (ไม่บังคับ)

    ไม่มีช่องสำหรับข้อความอิสระ และไม่รับช่องเกินมาเป็นข้อมูลแถม — pydantic ตัดช่องที่
    ไม่ได้ประกาศทิ้งอยู่แล้ว ถ้าฝั่งหน้าเว็บเผลอส่งคำถามมาด้วย มันจะไม่ถูกบันทึกที่ใดเลย
    """

    helpful: bool
    cited: bool = False
    reason: str | None = None
    # คำถามที่นำไปสู่คำตอบนี้ — ใช้เฉพาะตอนกดว่าไม่ช่วย เพื่อให้ผู้ดูแลรู้ว่าพลาดเรื่องอะไร
    question: str | None = None


@router.post("/answer-feedback", status_code=status.HTTP_204_NO_CONTENT)
def record_answer_feedback(
    payload: AnswerFeedbackIn,
    _: None = Depends(feedback_rate_limiter),
) -> Response:
    """
    รับคะแนนหนึ่งครั้ง — ไม่ต้องเข้าสู่ระบบ เพราะหน้าแชตเปิดให้นักเรียนทั่วไปใช้อยู่แล้ว

    มี `reason` มาด้วย = คำขอนี้คือ "การเลือกเหตุผล" ซึ่งเป็นคำขอที่สองของการกดครั้งเดิม
    จึงนับเฉพาะเหตุผล **ไม่นับยอดไม่ช่วยซ้ำ** ไม่งั้นคนที่อุตส่าห์บอกเหตุผลจะถูกนับสองครั้ง
    แล้วสัดส่วนที่ช่วยได้จะต่ำกว่าความจริงโดยอัตโนมัติ

    เหตุผลที่ไม่รู้จักถูกข้ามเงียบ ๆ ไม่ใช่ตอบ 422 — ของเก่าที่ยังค้างในเบราว์เซอร์ของผู้ใช้
    ไม่ควรเห็นข้อผิดพลาด และชื่อเหตุการณ์ต้องมาจากชุดปิดของเราเสมอ ไม่ใช่จากผู้เรียก

    คืน 204 ไม่มีเนื้อหา เพราะฝั่งหน้าเว็บขึ้นคำขอบคุณทันทีที่กดโดยไม่รอผล
    และ llm_usage.record() เป็นการบวกเลขในหน่วยความจำ ไม่ได้เขียนฐานข้อมูลตรงนี้
    """
    if payload.reason is not None:
        if payload.reason in _FEEDBACK_REASONS:
            llm_usage.record(feedback_reason_event(payload.reason))
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    llm_usage.record(feedback_event(payload.helpful, payload.cited))
    if not payload.helpful:
        missed_questions.record("thumbs_down", payload.question)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
