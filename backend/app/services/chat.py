"""
สนทนาถาม-ตอบหลายเทิร์นเกี่ยวกับหลักสูตร (/chat)

ต่างจาก services/rag.py ที่ทำหน้าที่จัดอันดับหลักสูตรแบบครั้งเดียวจบและบังคับ
ผลลัพธ์เป็น JSON — ไฟล์นี้ตอบเป็นภาษาคน จำบทสนทนาได้ และตอบคำถามต่อเนื่องได้

ลำดับการทำงานต่อหนึ่งเทิร์น:
  1. โหลดประวัติของ session (และตรวจว่า session เป็นของผู้ใช้คนนี้จริง)
  2. เขียนคำถามใหม่ให้สมบูรณ์ด้วย LLM ถ้ามีประวัติอยู่แล้ว (query condensation)
  3. embed คำถามที่เขียนใหม่ -> vector search
  4. ถ้าคะแนนความใกล้เคียงสูงสุดต่ำกว่าเกณฑ์ = คำถามอยู่นอกขอบเขต
     ตอบข้อความมาตรฐานกลับไปโดยไม่เรียก LLM
  5. ถ้าผ่านเกณฑ์ ส่ง context + ประวัติ + คำถาม ให้ LLM ตอบ
  6. บันทึกทั้งข้อความผู้ใช้และคำตอบลง chat_messages
"""
import json
import logging
import os
import re
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field as dc_field, replace

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.chat import ChatMessage, ChatSession
from app.schemas.chat import ChatReply, ChatCitation
from app.services.chat_history import user_first
from app.services.comparison_evidence import (
    MISSING_PROGRAMME,
    SUPPORTED,
    comparison_support,
    describe_evidence,
    is_garbled,
    programme_evidence,
)
from app.services.follow_up import explicit_programmes, rewrite_keeps_explicit, swap_follow_up
from app.services.course_scope import (
    _distinctive_name,
    degree_level_label,
    ambiguous_degree_level,
    missing_degree_level,
    missing_edition_year,
    more_specific_unknown_name,
    programmes_named,
    requested_degree_level,
    resolve_scope,
    resolve_scopes,
    without_programme_names,
)
from app.services.answer_cache import corpus_version, lookup as cache_lookup, store as cache_store
from app.services.llm_client import (answer_model_label, get_llm_connector,
                                     no_fallback_kwargs)
from app.services.program_list import asks_for_program_list, program_list_answer
from app.services.program_names import english_name
from app.services.query_expansion import expand_query, thai_only_query
from app.services.small_talk import match_small_talk
from app.services.answer_claims import CONTENT_CLAIMS
from app.services.answer_claims import supported_by as supported_by_claims
from app.services.answer_claims import verify as verify_claims
from app.services.answer_evidence import MAX_SOURCES, list_items, supporting
from app.services.structured_shadow import (SERVED_RAG, SERVED_STRUCTURED, admission_gap,
                                           structured_answer)
from app.services.subjects import answer_subject_question
from app.services.structured_shadow import submit as shadow_submit
from app.services.tuition import answer as tuition_answer, find_program as find_tuition_program, is_tuition_question
from app.services import web_chunks
from app.services.vector_search import search_similar_chunks, search_web_chunks

from llm.connector import (ChatMessage as LLMMessage, LLMConnectionError,  # noqa: E402
                           apply_budget, reset_budget,
                           start_budget)  # (sys.path ตั้งโดย llm_client)
from llm.prompts import (  # noqa: E402
    CHAT_COMPARISON_RULES,
    CHAT_FACULTY_NEWS_NOTE,
    CHAT_SYSTEM_PROMPT,
    CONDENSE_SYSTEM_PROMPT,
    GROUNDING_CHECK_SYSTEM_PROMPT,
    GROUNDING_COMPARISON_SYSTEM_PROMPT,
    NO_EVIDENCE_MARKER,
    NOT_FOUND_REPLY,
    NOT_FOUND_REPLY_EN,
    OUT_OF_SCOPE_REPLY,
    OUT_OF_SCOPE_REPLY_EN,
    RECOMMEND_INTENT_SYSTEM_PROMPT,
    SCOPE_CHECK_FACULTY_NEWS_NOTE,
    SCOPE_CHECK_SYSTEM_PROMPT,
    build_chat_prompt,
    build_recommend_intent_prompt,
    build_condense_prompt,
    build_grounding_check_prompt,
    build_scope_check_prompt,
)

# เกณฑ์คัดกรองชั้นแรก — ใช้ตัดเฉพาะคำถามที่ "ไม่มีอะไรในคลังใกล้เคียงเลย"
#
# เดิมใช้เกณฑ์เดียวที่ 0.58 ตัดสินว่าอยู่นอกขอบเขตหรือไม่ ซึ่งผิดหลักการ เพราะ
# คะแนนความใกล้เคียงตอบได้แค่ว่า "คลังมีข้อความคล้ายคำถามนี้ไหม" ไม่ใช่ "คำถามนี้
# เกี่ยวกับมหาวิทยาลัยไหม" — คนละเรื่องกัน คำถามที่เกี่ยวกับหลักสูตรจริงแต่เอกสาร
# ไม่ครอบคลุม (เช่น อัตราการได้งานของบัณฑิต) จึงได้คะแนนกลางๆ แล้วถูกเหมาว่า
# นอกเรื่อง ทั้งที่ควรตอบว่า "ไม่มีข้อมูลนี้ในเอกสาร"
#
# วัดจากชุดประเมิน 14 คำถาม:
#   ตอบได้จากเอกสาร      0.708 - 0.771
#   ในเรื่องแต่ไม่มีข้อมูล  0.539 - 0.634
#   นอกเรื่อง             0.441 - 0.517
# ช่องว่างระหว่างสองกลุ่มหลังกว้างเพียง 0.022 ซึ่งแคบเกินกว่าจะวางเกณฑ์ให้เชื่อถือ
# ได้จากตัวอย่างเท่านี้ จึงลดบทบาทของตัวเลขลงเหลือแค่ทางลัดสำหรับกรณีที่ชัดเจนมาก
# แล้วให้ _gate() เป็นคนตัดสินจริงในช่วงที่ก้ำกึ่ง
# ใช้ชื่อเดียวกับ routes/chat.py และ services/web_compat.py เพื่อให้บรรทัดเวลาของคำขอ
# ไปอยู่กับ log ของระบบตัวเดียวกัน ไม่ต้องตั้งค่า logger แยก
logger = logging.getLogger("course_advisor")

OFF_TOPIC_THRESHOLD = 0.50

# ขอบบนของช่วงที่คะแนนแยกไม่ออกว่านอกเรื่องหรือแค่เอกสารไม่ครอบคลุม
# เหนือค่านี้ถือว่าอยู่ในเรื่องแน่นอน (คำถามที่ตอบได้จริงทั้งหมดในชุดประเมินได้
# 0.708 ขึ้นไป) จึงข้ามการตรวจหัวข้อไปตรวจแค่ว่าเอกสารตอบได้ไหม
AMBIGUOUS_UNTIL = 0.65

# จำนวนข้อความย้อนหลังที่ส่งเข้า prompt — มากกว่านี้ทำให้ prompt ยาวและช้าขึ้น
# โดยได้บริบทเพิ่มไม่มาก เพราะคำถามมักอ้างถึงไม่กี่เทิร์นล่าสุด
HISTORY_LIMIT = 6

# จำนวนเอกสารที่ส่งเข้าโมเดล — ตัวกำหนดความเร็วที่แท้จริงของระบบนี้
#
# บนเซิร์ฟเวอร์ที่ไม่มีการ์ดจอ การอ่านพรอมต์เข้าโมเดลช้ากว่าการเขียนคำตอบมาก
# เมื่อคิดรวมทั้งเทิร์น เพราะพรอมต์ยาวกว่าคำตอบหลายเท่า วัดบนเครื่องจริง:
#
#   อ่านพรอมต์   40 โทเคน/วินาที   6 chunk = 3,649 โทเคน = 92 วินาที
#   เขียนคำตอบ  6.5 โทเคน/วินาที   คำตอบทั่วไป 130 โทเคน = 20 วินาที
#
# และเนื้อหาชุดนี้ถูกส่งเข้าโมเดลสองรอบต่อหนึ่งคำถาม (ตรวจว่าเอกสารตอบได้ไหม
# แล้วจึงเขียนคำตอบ) ทุก chunk ที่ตัดออกจึงประหยัดเวลาสองเท่าของตัวมันเอง
#
# เคยลดเหลือ 3 ตอนที่ยังใช้โมเดลในเครื่องเป็นตัวหลัก แล้วชุดประเมินตกจาก 109 เหลือ
# 99 ทันที ข้อที่ตกทั้งสิบข้อเป็นอาการเดียวกันหมด: ตอบว่า "ไม่พบข้อมูลในเอกสาร"
# ทั้งที่มีอยู่จริง โดยคะแนนค้นหาอยู่กลางๆ (0.55-0.71) ล้วนเป็นคำถามที่คำตอบกระจาย
# อยู่หลายหน้า เช่น รายวิชาบังคับ จำนวนหน่วยกิตรวม และอาชีพหลังจบ — เอกสารสามชิ้น
# ไม่พอให้ด่านตรวจมั่นใจว่าตอบได้
#
# กลับมาที่ 6 เมื่อย้ายไปใช้ Gemini เป็นตัวหลัก เพราะเหตุผลที่เคยลดหมดไปแล้ว:
# คอขวดคือ CPU อ่านพรอมต์ที่ 40 โทเคน/วินาที ซึ่งไม่ใช่ปัญหาของผู้ให้บริการที่อ่าน
# พรอมต์ได้ในเสี้ยววินาที
#
# แล้วขยับเป็น 8 เพราะเจอกรณีที่คำตอบหลุดขอบไปอย่างเฉียดฉิว: คำถามเรื่องวิชาบังคับ
# ของวิทยาการคอมพิวเตอร์ 2561 ต้องใช้เนื้อหาหน้า 19 (หมวดวิชาเฉพาะ 94 หน่วยกิต)
# ซึ่งได้ 0.563 ขณะที่อันดับ 6 ได้ 0.565 — ห่างกัน 0.002 ระบบจึงส่งเข้าไปแต่หน้า 20
# ที่เป็นวิชาศึกษาทั่วไป แล้วด่านตรวจปฏิเสธอย่างถูกต้องเพราะเอกสารที่ให้ไปตอบไม่ได้จริง
#
# เกิดจากธรรมชาติของเอกสาร: ตารางรายวิชายาวข้ามหน้า เนื้อหาที่ต้องอ่านคู่กันจึงถูก
# ตัดเป็นคนละชิ้นและได้คะแนนใกล้เคียงกันมาก การเผื่อช่วงให้กว้างขึ้นอีกนิดจึงคุ้มกว่า
# การไปปรับเกณฑ์ของด่านตรวจ ซึ่งเสี่ยงทำให้ระบบยอมตอบทั้งที่เอกสารไม่มีคำตอบ
#
# ตั้งค่าผ่าน .env ได้ (CHAT_TOP_K) เพื่อให้วัดผลค่าอื่นได้โดยไม่ต้อง build ใหม่ทุกครั้ง
# ค่าที่ใช้จริงต้องมาจากการวัดกับชุดประเมินเสมอ ไม่ใช่จากความรู้สึกว่ามากไว้ก่อนดีกว่า
TOP_K_CHUNKS = int(os.getenv("CHAT_TOP_K", "8"))

# เพดานความยาวคำตอบมาจาก connector ที่ใช้อยู่ (connector.answer_token_cap)
# ไม่ได้ตั้งไว้ตรงนี้ เพราะแต่ละเจ้าต้องใช้ค่าไม่เท่ากัน — โมเดลตระกูล Gemini 3
# ใช้โทเคนไปกับการคิดในใจก่อนเขียนคำตอบ และนับรวมในเพดานเดียวกัน


def _load_session(db: Session, user_id: uuid.UUID, session_id: uuid.UUID | None) -> ChatSession:
    if session_id is None:
        session = ChatSession(user_id=user_id)
        db.add(session)
        # commit ทันที ไม่ใช่แค่ flush เพราะโหมดสตรีมบันทึกข้อความด้วย session
        # ฐานข้อมูลคนละตัวกับที่สร้างแถวนี้ ถ้ายังไม่ commit แถวบทสนทนาจะยังไม่มีจริง
        # สำหรับ connection อื่น แล้วการบันทึกข้อความจะติด foreign key
        db.commit()
        db.refresh(session)
        return session

    session = db.get(ChatSession, session_id)
    # SECURITY: ต้องเช็คว่า session เป็นของผู้ใช้ที่เรียกมาจริง ไม่งั้นใครก็เดา
    # session_id เพื่ออ่านบทสนทนาของคนอื่นได้ — คืน 404 เหมือนกรณีไม่พบ เพื่อไม่
    # บอกผู้โจมตีว่า id นี้มีอยู่จริงแต่เป็นของคนอื่น
    if session is None or session.user_id != user_id:
        raise ValueError("ไม่พบบทสนทนานี้")
    return session


def _load_history(db: Session, session_id: uuid.UUID) -> list[ChatMessage]:
    """
    ดึงข้อความล่าสุดมาใส่ prompt

    เรียงย้อนหลังก่อนแล้วค่อยกลับด้าน เพราะต้องการ "ล่าสุด HISTORY_LIMIT ข้อความ"
    ไม่ใช่ข้อความแรกๆ ตัวช่วย user_first() จึงต้องกลับด้านตามไปด้วย เพื่อให้ผลที่
    กลับด้านแล้วได้คำถามมาก่อนคำตอบในคู่ที่บันทึกเวลาเดียวกัน (ดูเหตุผลใน
    chat_history.user_first)
    """
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc(), user_first().desc())
        .limit(HISTORY_LIMIT)
    ).all()
    return list(reversed(rows))  # เรียงเก่า -> ใหม่ ก่อนส่งเข้า prompt


def _format_history_for_condense(
    history: list[ChatMessage], programme: str | None = None, explicit: list[str] | None = None
) -> str:
    """
    ส่งเฉพาะคำถามของผู้ใช้เข้า prompt เขียนคำถามใหม่ ไม่ส่งคำตอบของผู้ช่วย

    จากการทดสอบ: ถ้าใส่คำตอบของผู้ช่วยลงไปด้วย โมเดลจะลอกเนื้อความยาวๆ จาก
    คำตอบเก่ามาต่อกับคำถามใหม่ ทำให้ query ที่ได้ยาวผิดปกติและความหมายเพี้ยน

    แต่ถ้าส่งเฉพาะคำถามของผู้ใช้อย่างเดียว ชื่อสาขาหลุดหน้าต่างได้ง่าย: ผู้ใช้เอ่ยชื่อครั้ง
    เดียวตอนต้น ("อยากเรียน วิทคอม") แล้วถามต่ออีกหลายข้อโดยไม่เอ่ยซ้ำ พอเลยหกข้อความ
    ล่าสุด คำถามที่เหลือในหน้าต่างไม่มีชื่อสาขาเลย โมเดลจึงคืนคำถามเดิมทุกรอบ (วัดแล้ว 3/3)
    จึงแนบชื่อสาขาที่กำลังคุยกันไว้ด้วย ซึ่งหาจากบทสนทนาแบบไม่ใช้โมเดล (_context_programme)
    ไม่ใช่ส่งคำตอบของผู้ช่วยทั้งก้อน
    """
    users = [m.content for m in history if m.role == "user"]
    lines = "\n".join(f"- {q}" for q in users) if users else "(ไม่มี)"
    if programme:
        lines = f"(หลักสูตรที่กำลังคุยกันล่าสุด: {programme})\n{lines}"
    if explicit:
        # คำถามล่าสุดเอ่ยชื่อหลักสูตรเอง บางชื่อเป็นชื่อศาสตร์ที่มีรายวิชาชื่อเดียวกัน โมเดลเคยอ่านเป็นรายวิชาของหลักสูตร
        # ก่อนหน้า (ดู services/follow_up.py) จึงบอกให้ชัดว่าคำนั้นคือหลักสูตรที่ถาม ผลที่ยังเปลี่ยนหลักสูตรถูกทิ้งอีกชั้น
        lines = (
            f"{lines}\n(คำถามล่าสุดระบุชื่อหลักสูตรเอง: {', '.join(explicit)} — คำนี้คือชื่อหลักสูตร ไม่ใช่ชื่อรายวิชา "
            "คำถามที่เขียนใหม่ต้องถามถึงหลักสูตรนี้ ถ้าคำถามล่าสุดอ้างถึงเรื่องที่ถามก่อนหน้า ให้คงเรื่องนั้นไว้แล้วเปลี่ยนเฉพาะหลักสูตร)"
        )
    return lines


def _condense(
    connector, history: list[ChatMessage], message: str, programme: str | None = None,
    explicit: list[str] | None = None,
) -> str:
    """เขียนคำถามใหม่ให้สมบูรณ์ คืนคำถามเดิมถ้าทำไม่สำเร็จ"""
    try:
        raw = connector.chat(
            [
                LLMMessage(role="system", content=CONDENSE_SYSTEM_PROMPT),
                LLMMessage(
                    role="user",
                    content=build_condense_prompt(_format_history_for_condense(history, programme, explicit), message),
                ),
            ],
            temperature=0.0,
            json_mode=True,
        )
        rewritten = (json.loads(raw).get("query") or "").strip()
    except (LLMConnectionError, json.JSONDecodeError, AttributeError, TypeError):
        # ขั้นตอนนี้เป็นแค่ตัวช่วย ล้มแล้วไม่ควรทำให้ทั้งเทิร์นพัง
        return message

    # กันผลลัพธ์ที่ยาวผิดปกติ ซึ่งแปลว่าโมเดลเขียนคำอธิบายหรือคำตอบมาแทนคำถาม
    if not rewritten or len(rewritten) > 200:
        return message
    return rewritten


def _is_web(chunk) -> bool:
    """ชิ้นนี้มาจากหน้าเว็บคณะ (vector_search.WebChunk) ไม่ใช่จากเล่มเอกสารหลักสูตร"""
    return bool(getattr(chunk, "is_web", False))


def _format_chunks(chunks) -> str:
    """
    จัดเนื้อหาที่ค้นเจอให้โมเดลอ่าน พร้อมกำกับชื่อภาษาอังกฤษของหลักสูตรไว้ในหัวข้อ

    ใส่ชื่อภาษาอังกฤษจากตารางที่ตรวจแล้ว ไม่ปล่อยให้โมเดลไปหยิบจากเนื้อหาเอง เพราะ
    เอกสารเล่มหนึ่งเอ่ยชื่อภาษาอังกฤษของหลักสูตรอื่นปนอยู่ด้วย (ดู services/program_names.py)
    """
    parts = []
    for c in chunks:
        if _is_web(c):
            # ชิ้นจากหน้าเว็บคณะไม่มีหลักสูตรและไม่มีเลขหน้า — ติดป้ายตามจริง ไม่ปลอมเป็นหน้าเอกสาร
            head = f"[เว็บไซต์คณะ: {c.course_title}"
            if c.published_text:
                head += f" | เผยแพร่ {c.published_text}"
            parts.append(f"{head}]\n{c.content}")
            continue
        en = english_name(c.course_title)
        head = f"[หลักสูตร: {c.course_title}"
        if en:
            head += f" | ชื่อภาษาอังกฤษ: {en}"
        parts.append(f"{head} | หน้า {c.page_number}]\n{c.content}")
    return "\n\n".join(parts)


def _with_note(note: str, content_block: str) -> str:
    """ต่อสรุปหลักฐานของคำถามหลายหลักสูตรไว้หน้าเนื้อหา ให้ด่านตรวจเอกสารและขั้นเขียนคำตอบเห็นสรุปเดียวกัน"""
    return f"{note}\n\n{content_block}" if note else content_block


def _retrieve(db: Session, connector, question: str):
    """
    ค้นเนื้อหาที่เกี่ยวข้อง โดยจำกัดขอบเขตไว้ที่หลักสูตรเดียวถ้าระบุได้จากคำถาม

    เมื่อรู้แล้วว่าถามถึงหลักสูตรใด ชื่อหลักสูตรในคำถามกลายเป็นตัวรบกวนการจัดอันดับ
    เพราะไปแมตช์กับทุก chunk ที่เอ่ยชื่อนั้น (รวมภาคผนวกที่เป็นตารางประเมิน ซึ่งพูดชื่อ
    หลักสูตรซ้ำแทบทุกบรรทัด) จึงตัดชื่อออกแล้วค้นด้วยส่วนที่เป็นคำถามจริง

    วัดกับคำถาม "สาขาวิชาเทคโนโลยีการจัดการสุขภาพ เรียนจบทำอาชีพไหนได้บ้าง":
    chunk ที่มีรายชื่ออาชีพจริงเคยอยู่อันดับแย่กว่า 200 ของทั้งคลัง เมื่อจำกัดขอบเขต
    และตัดชื่อออกแล้วขึ้นมาอยู่อันดับ 3

    คำถามที่เอ่ยถึงหลายหลักสูตร (เช่น เปรียบเทียบสองสาขา) ค้นแยกทีละหลักสูตรโดยแบ่งจำนวนชิ้นเท่าๆ กัน
    ถ้าค้นรวมกันในครั้งเดียว หลักสูตรแรกที่เจอกินที่ทั้งหมด (เคยได้ 25 ต่อ 0 ชิ้น) อีกหลักสูตรไม่มีหลักฐาน
    เหลือให้เทียบ (ดู course_scope.resolve_scopes) และวางหลักฐานรายด้านของแต่ละหลักสูตร (ปรัชญา วัตถุประสงค์ อาชีพ
    โครงสร้างหลักสูตร พร้อมปีของฉบับที่มา) ไว้ก่อนชิ้นที่ค้นเจอของหลักสูตรนั้น เพราะคำค้นหลังตัดชื่อแทบไม่มีเรื่องให้ค้น
    ชิ้นที่ได้จึงไม่มีข้อเท็จจริงที่ใช้เทียบ (ดู comparison_evidence.programme_evidence) จัดเป็นกลุ่มตามหลักสูตรเพื่อให้
    โมเดลแยกได้ว่าข้อเท็จจริงเป็นของใคร ชิ้นที่เป็นสารบัญหรืออ่านไม่ออกถูกตัดทิ้ง
    """
    scopes = resolve_scopes(db, question)
    if len(scopes) >= 2:
        from app.services.program_match import _looks_like_table_of_contents

        vector = connector.embed(scopes[0].search_text)
        per_programme = -(-TOP_K_CHUNKS // len(scopes))
        chunks = []
        for scope in scopes:
            found = [
                c for c in search_similar_chunks(db, vector, top_k=per_programme, course_ids=scope.course_ids)
                if not is_garbled(c.content) and not _looks_like_table_of_contents(c.content)
            ]
            evidence = programme_evidence(db, scope.course_ids, score=found[0].score if found else 0.0)
            evidence_ids = {c.chunk_id for c in evidence}
            found = [c for c in found if c.chunk_id not in evidence_ids]
            # หลักฐานรายด้านมาก่อน ชิ้นที่ค้นเจอเติมจนเต็มงบของหลักสูตรนั้น แต่ไม่น้อยกว่าครึ่งงบ เพราะชิ้นที่ค้นเจอคือหลักฐาน
            # ของเรื่องที่ถามเจาะจง เช่น รายวิชาที่เกี่ยวข้อง ซึ่งหัวข้อตามแบบ มคอ.2 ไม่ครอบคลุม
            keep = max(per_programme - len(evidence), per_programme // 2)
            chunks += evidence + found[:keep]
        return chunks
    scope = resolve_scope(db, question)
    if scope is None:
        vector = connector.embed(expand_query(question))
        chunks = search_similar_chunks(db, vector, top_k=TOP_K_CHUNKS)
        # ข่าวของคณะจากหน้าเว็บ — เฉพาะคำถามที่ระบุสาขาไม่ได้ และเฉพาะเมื่อเปิดสวิตช์
        # (ปิดอยู่ = ไม่ query เพิ่ม ผลเท่าเดิมทุกชิ้น) ใช้เวกเตอร์ตัวเดียวกับที่ค้นเอกสาร
        # รวมแล้วเรียงตามคะแนนและตัดที่จำนวนเดิม ชิ้นแรกจึงเป็นคะแนนสูงสุดของทั้งสองแหล่ง
        # ซึ่งผู้เรียกใช้เป็น best_score (chunks[0].score) ของด่านขอบเขต
        if web_chunks.enabled() and (web := search_web_chunks(db, vector, top_k=TOP_K_CHUNKS)):
            chunks = sorted([*chunks, *web], key=lambda c: c.score, reverse=True)[:TOP_K_CHUNKS]
        return chunks
    return search_similar_chunks(
        db,
        connector.embed(scope.search_text),
        top_k=TOP_K_CHUNKS,
        course_ids=scope.course_ids,
    )


def _ask_json_flag(connector, system: str, user: str, key: str) -> bool:
    """
    ถามคำถามปิดหนึ่งข้อแล้วอ่านค่า boolean จาก JSON

    fail-open: ถ้าเรียกไม่สำเร็จหรืออ่านค่าไม่ได้ให้ถือว่า true เพราะการปิดกั้น
    คำถามที่ตอบได้จริงทำให้ระบบดูใช้งานไม่ได้ ซึ่งเสียหายกว่าการปล่อยผ่านแล้วให้
    ชั้นถัดไปช่วยคุมต่อ
    """
    try:
        raw = connector.chat(
            [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)],
            temperature=0.0,
            json_mode=True,
        )
        return bool(json.loads(raw).get(key, True))
    except (LLMConnectionError, json.JSONDecodeError, AttributeError, TypeError):
        return True


def _is_about_scope(connector, question: str) -> bool:
    """คำถามนี้เป็นเรื่องของมหาวิทยาลัยหรือไม่ (ไม่เกี่ยวกับว่าเอกสารมีคำตอบไหม)"""
    # ข่าวและประกาศของคณะนับว่าอยู่ในเรื่องเฉพาะเมื่อระบบมีข่าวให้ค้น (WEB_SOURCES=on)
    # ปิดสวิตช์แล้วพรอมต์เท่าเดิมทุกตัวอักษร
    system = SCOPE_CHECK_SYSTEM_PROMPT
    if web_chunks.enabled():
        system += SCOPE_CHECK_FACULTY_NEWS_NOTE
    return _ask_json_flag(connector, system, build_scope_check_prompt(question), "about_scope")


# ชื่อเฉพาะของหลักสูตรทุกเล่มในคลัง อ่านครั้งเดียวต่อโปรเซส
_PROGRAM_NAMES: list[str] | None = None


def _names_a_program(db: Session, question: str) -> bool:
    """
    คำถามนี้เอ่ยชื่อหลักสูตรที่มีอยู่จริงในคลังหรือไม่

    ใช้ลัดการถามโมเดลว่าคำถามอยู่ในขอบเขตไหม เพราะถ้าผู้ใช้เอ่ยชื่อหลักสูตรของคณะ
    มาตรงๆ คำถามนั้นอยู่ในขอบเขตแน่นอน ไม่มีกรณีที่ต้องตีความ

    ที่ต้องมีเพราะตัวคัดกรองที่เป็นโมเดลตัดสินผิดกับชื่อสาขาที่พ้องกับชื่อศาสตร์
    ทั่วไป วัดได้กับคำถามจริง: "สาขาสาธารณสุขศาสตร์มีวิชาบังคับอะไรบ้าง" ถูกตอบว่า
    อยู่นอกขอบเขต ทั้งที่ถามถึงหลักสูตรของคณะตรงๆ — โมเดลอ่านคำว่าสาธารณสุขเป็น
    เรื่องสุขภาพ ไม่ใช่เรื่องมหาวิทยาลัย ส่วนคำถามเดียวกันที่ขึ้นต้นด้วยคำว่า
    "หลักสูตร" กลับผ่าน ความต่างระดับนี้ไม่ควรเป็นตัวตัดสินว่าผู้ใช้จะได้คำตอบไหม

    เทียบแบบตรงตัวพอ เพราะผู้ใช้ที่ถามถึงสาขาหนึ่งมักพิมพ์ชื่อสาขานั้นตามที่เห็น
    ในหน้าเว็บ และการเดาชื่อที่พิมพ์ผิดจะทำให้ด่านนี้กว้างเกินจนไม่กรองอะไรเลย
    """
    return any(name in question for name in _program_names(db))


def _program_names(db: Session) -> list[str]:
    """ชื่อเฉพาะของหลักสูตรทุกเล่มในคลัง อ่านจากฐานข้อมูลครั้งเดียวต่อโปรเซส"""
    global _PROGRAM_NAMES
    if _PROGRAM_NAMES is None:
        rows = db.execute(text("SELECT title FROM courses WHERE is_active")).all()
        # ชื่อสั้นๆ ตัดทิ้ง เพราะเสี่ยงไปตรงกับคำทั่วไปในประโยคที่ไม่ได้พูดถึงหลักสูตร
        _PROGRAM_NAMES = sorted({n for r in rows if len(n := _distinctive_name(r.title)) >= 6})
    return _PROGRAM_NAMES


def _can_answer_from(connector, chunks, question: str, comparison: bool = False, note: str = "") -> bool:
    """
    เนื้อหาที่ค้นเจอมีข้อเท็จจริงตอบคำถามนี้ได้จริงไหม

    comparison=True ใช้เกณฑ์ของคำถามที่เอ่ยถึงหลายหลักสูตร ด่านปกติตีการเปรียบเทียบทุกแบบว่าเป็นการอนุมาน
    เพราะไม่มีเอกสารเล่มไหนเขียนเปรียบเทียบกับหลักสูตรอื่นไว้ (ตัวเลขที่วัดอยู่ใน prompts.GROUNDING_COMPARISON_
    SYSTEM_PROMPT) คำถามหลักสูตรเดียวยังใช้เกณฑ์เดิมทุกประการ
    """
    return _grounding_verdict(connector, chunks, question, comparison, note)[0]


def _grounding_verdict(
    connector, chunks, question: str, comparison: bool = False, note: str = ""
) -> tuple[bool, str]:
    """
    ผลตัดสินของด่านตรวจเอกสารพร้อมเหตุผลที่โมเดลให้ คืน (ตอบได้ไหม, เหตุผล)

    ให้เขียนเหตุผลก่อนตัดสิน เดิมให้ตอบแค่ true/false ผลกับคำถามและหลักฐานชุดเดียวกันพลิกไปมา และเหตุผล
    ทำให้ย้อนดูได้ว่าตัดสินจากข้อเท็จจริงไหน วัดก่อน-หลังด้วยคำถาม หลักฐาน และโมเดล (gemini-3.1-flash-lite)
    ชุดเดียวกัน 15 กรณี แล้วอ่านเหตุผลเทียบหลักฐานทีละข้อ
        ควรตอบและหลักฐานมีครบ         ตอบแค่ผลตัดสิน 12/15    เขียนเหตุผลก่อน 15/15
        ผ่านทั้งที่หลักฐานไม่มี          ตอบแค่ผลตัดสิน 3 ครั้ง   เขียนเหตุผลก่อน 0 ครั้ง
        ไม่มีข้อมูล นอกเรื่อง คนละสาขา/ปี  18/18 ทั้งสองแบบ
    กรณีที่ผ่านทั้งที่ไม่มีหลักฐาน: เปรียบเทียบอาชีพของสองหลักสูตร แต่หลักฐานไม่มีรายชื่ออาชีพของหลักสูตรหนึ่ง

    ล้มหรืออ่านผลไม่ได้ให้ถือว่าตอบได้เหมือนเดิม (ดู _ask_json_flag)
    """
    try:
        raw = connector.chat(
            [
                LLMMessage(
                    role="system",
                    content=GROUNDING_COMPARISON_SYSTEM_PROMPT if comparison else GROUNDING_CHECK_SYSTEM_PROMPT,
                ),
                LLMMessage(role="user", content=build_grounding_check_prompt(_with_note(note, _format_chunks(chunks)), question)),
            ],
            temperature=0.0,
            json_mode=True,
        )
        data = json.loads(raw)
        return bool(data.get("can_answer", True)), str(data.get("reason") or "")
    except (LLMConnectionError, json.JSONDecodeError, AttributeError, TypeError):
        return True, ""


def _compares_programmes(db: Session, question: str) -> bool:
    """คำถามนี้เอ่ยถึงหลักสูตรตั้งแต่สองหลักสูตรขึ้นไปหรือไม่ ใช้เลือกเกณฑ์ของด่านตรวจเอกสาร"""
    return len(resolve_scopes(db, question)) >= 2


@dataclass
class PriorTurn:
    """
    ข้อความก่อนหน้าที่ผู้เรียกส่งมาเอง แทนการอ่านจากฐานข้อมูล

    หน้าเว็บส่งบทสนทนาทั้งก้อนมาทุกครั้งและไม่ได้เก็บ session_id ไว้ ถ้าไม่มีทางนี้
    ประวัติที่ส่งมาจะถูกทิ้งทั้งหมด แล้วคำถามต่อเนื่องอย่าง "แล้วจบไปทำงานอะไรได้บ้าง"
    จะกลายเป็นคำถามลอยๆ ที่ไม่รู้ว่าถามถึงสาขาไหน

    ใช้ชนิดข้อมูลของตัวเองแทน ChatMessage ของฐานข้อมูล เพราะข้อความเหล่านี้ไม่ได้
    ผูกกับแถวใดในตาราง และไม่ควรถูกบันทึกซ้ำทุกครั้งที่ผู้ใช้ถามคำถามใหม่
    """

    role: str
    content: str


@dataclass
class Prepared:
    """
    ผลของทุกขั้นก่อนลงมือเขียนคำตอบ

    แยกออกมาเพื่อให้โหมด "รอจนจบ" กับโหมด "ทยอยส่ง" เดินตรรกะเดียวกันทั้งหมด
    ตั้งแต่การค้น การตัดสินขอบเขต ไปจนถึงการตรวจว่าเอกสารตอบได้ไหม ต่างกันแค่
    ขั้นสุดท้ายว่าจะรอข้อความทั้งก้อนหรือส่งทีละส่วน ถ้าปล่อยให้สองโหมดมีตรรกะ
    ของตัวเอง ผลประเมินกับสิ่งที่ผู้ใช้เห็นจริงจะค่อยๆ ห่างกันโดยไม่มีใครรู้
    """

    session_id: uuid.UUID
    status: str
    search_query: str
    best_score: float
    citations: list[ChatCitation]
    # ถ้าไม่ใช่ None คือได้คำตอบแล้วโดยไม่ต้องให้โมเดลเขียน (ทักทาย/นอกขอบเขต/ไม่พบข้อมูล)
    canned: str | None
    # ข้อความที่จะส่งให้โมเดลเขียนคำตอบ — ว่างเมื่อ canned ไม่ใช่ None
    messages: list[LLMMessage]
    # False = ห้ามตกไปใช้โมเดลสำรอง ดูเหตุผลใน _asks_for_a_number()
    allow_fallback: bool = True
    # False = ห้ามเก็บคำตอบนี้ลงแคช (หยิบมาจากแคชเอง หรือคำถามพึ่งบทสนทนาก่อนหน้า)
    cacheable: bool = True
    # สภาพคลังเอกสารตอนตอบ ใช้ผูกแถวในแคชไว้กับคลังรุ่นที่ใช้ตอบจริง
    corpus_version: str = ""
    # คำถามที่ตีความแล้ว และคำถามนี้มีบทสนทนาก่อนหน้าหรือไม่ — ใช้เฉพาะบันทึกผลโหมด shadow
    # คำตอบสำเร็จรูปที่คืนก่อนถึงขั้นตีความจะเป็นค่าว่าง แล้วโหมด shadow ใช้ข้อความของผู้ใช้แทน
    interpreted: str = ""
    has_history: bool = False
    # connector ที่ขั้นก่อนหน้าใช้ — ขั้นเขียนคำตอบต้องใช้ตัวเดียวกัน
    #
    # ผู้ดูแลเปลี่ยนผู้ให้บริการได้ระหว่างที่คำขอยังทำงาน (ดู services/ai_settings.py)
    # ถ้าขั้นเขียนคำตอบไปขอ connector ใหม่เอง คำขอเดียวจะใช้เจ้าหนึ่งตรวจหลักฐาน
    # แล้วใช้อีกเจ้าเขียนคำตอบ — คำตอบถูกเขียนบนคำตัดสินของโมเดลอื่น
    # เจอจริงตอนทดสอบ 28 ต.ค. 2569: เริ่มด้วย ollama สลับเป็น gemini กลางคำขอ
    # แล้วคำตอบรายงานว่ามาจาก gemini
    #
    # None สำหรับเส้นทางที่ตอบด้วยข้อความสำเร็จรูป ซึ่งไม่มีขั้นเขียนคำตอบ
    connector: object | None = None
    # คำตอบนี้มาจากไหน: SERVED_RAG (ระบบเดิม) หรือ SERVED_STRUCTURED (ฐานข้อมูลหลักสูตร ในโหมด STRUCTURED_ANSWERS=on)
    served_source: str = SERVED_RAG
    # เอกสารต้นฉบับของคำตอบ {"document_id": ..., "page_start": ...} มีเฉพาะคำตอบจากฐานข้อมูล
    # ที่อ้างถึงฉบับเดียว ใช้บอกที่มาให้หน้าเว็บทำปุ่มเปิดเอกสาร ไม่มีผลกับข้อความคำตอบ
    source: dict | None = None
    # ที่มาของทุกฉบับที่คำตอบจากฐานข้อมูลอ้างถึง — ช่องนี้ว่างสำหรับคำตอบสาย RAG
    #
    # คำตอบสาย RAG มีที่มาของตัวเองเหมือนกัน แต่คัดหลังรู้ข้อความคำตอบทั้งหมด
    # (ดู _with_rag_sources) จึงไม่ได้อยู่ใน Prepared นี้ แต่อยู่ใน ChatReply.sources และ
    # เหตุการณ์ sources ของสตรีมแทน
    sources: list[dict] = dc_field(default_factory=list)
    # เวลาที่ใช้ในแต่ละขั้นของ prepare_answer — ผู้เรียกนำไปรวมกับเวลาขั้นเขียนคำตอบ
    # แล้วพิมพ์บรรทัดเดียวต่อหนึ่งคำขอ · None เมื่อคำตอบออกจากด่านต้น ๆ ที่ไม่ได้จับเวลา
    stages: "_Stages | None" = None
    # ชิ้นเอกสารที่การค้นหยิบมา พร้อมเนื้อหา — เก็บไว้เพื่อคัดว่าชิ้นไหนรองรับคำตอบที่เขียนออกมาจริง
    # ต่างจาก citations ที่เป็น "รายการที่ค้นได้" ทั้งหมด ดูเหตุผลใน services/answer_evidence.py
    retrieved: tuple = ()



class _Stages:
    """
    จับเวลารายขั้นของหนึ่งคำขอ แล้วให้ผู้เรียกพิมพ์บรรทัดเดียวตอนจบ

    มีไว้หาคอขวดจากของจริง · 13 ต.ค. 2569 มีคำขอหนึ่งใช้เวลา 408 วินาที แล้วพบว่า
    138 วินาทีของช่วงนั้นไม่มี log บรรทัดใดเลย จึงชี้สาเหตุไม่ได้ — ขั้นที่อยู่
    ระหว่างสองคำขอ embeddings ไม่มีใครบันทึกเวลาไว้

    ใช้ perf_counter ซึ่งไม่ขึ้นกับการปรับเวลาของระบบ และเก็บเฉพาะตัวเลข
    ไม่เก็บเนื้อหาคำถามหรือคำตอบไว้ในตัวเอง
    """

    __slots__ = ("_t0", "_last", "_rows")

    def __init__(self) -> None:
        now = time.perf_counter()
        self._t0 = now
        self._last = now
        self._rows: list[tuple[str, float]] = []

    def mark(self, name: str) -> None:
        now = time.perf_counter()
        self._rows.append((name, (now - self._last) * 1000))
        self._last = now

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self._t0) * 1000

    def parts(self) -> str:
        # ตัดขั้นที่เร็วกว่า 1 มิลลิวินาทีออก เพื่อให้บรรทัดอ่านง่ายและเห็นตัวที่ช้าจริง
        return " ".join(f"{n}={ms:.0f}ms" for n, ms in self._rows if ms >= 1.0)


# คำที่บ่งชี้ว่าผู้ใช้ถามหาตัวเลขเจาะจง ไม่ใช่คำอธิบายกว้างๆ
_NUMERIC_WORDS = (
    "กี่หน่วยกิต", "จำนวนหน่วยกิต", "กี่ปี", "กี่เทอม", "กี่ภาคการศึกษา",
    "กี่วิชา", "กี่รายวิชา", "กี่ชั่วโมง", "กี่คน", "เท่าไหร่", "เท่าไร",
)


def written_in_thai(text: str) -> bool:
    """
    ข้อความนี้เขียนด้วยอักษรไทยหรือไม่ ใช้เลือกภาษาของข้อความที่ตอบจากโค้ดโดยตรง

    ตรวจจากตัวอักษรไทยแม้แต่ตัวเดียว ไม่ได้นับสัดส่วน เพราะคนไทยพิมพ์คำอังกฤษปนไทย
    เป็นปกติ ("comsci ล่ะ", "เรียน AI ไหม") ซึ่งควรได้คำตอบภาษาไทย ส่วนคำถามที่เป็น
    อังกฤษล้วนจะไม่มีอักษรไทยเลยจึงแยกออกจากกันได้ชัด
    """
    return any("฀" <= ch <= "๿" for ch in text)


# ผลของการจำแนกเจตนาเมื่อ "ขอคำแนะนำ แต่ยังไม่ได้บอกความสนใจ"
#
# ต้องเป็นสถานะที่สามแยกจาก None (ไม่ใช่การขอคำแนะนำ) และจากข้อความความสนใจ เพราะสอง
# กรณีนี้ต้องตอบคนละแบบ: อันหนึ่งไหลไปทางค้นเอกสาร อีกอันต้องถามกลับ ไม่ใช่ไปจับคู่สาขา
NO_PREFERENCE = object()

def _recommendation_intent(db: Session, connector, message: str) -> str | object | None:
    """
    ข้อความนี้ขอให้ช่วยเลือกสาขาจากความสนใจหรือไม่ คืน "ส่วนที่บอกความสนใจ" ถ้าใช่ มิฉะนั้น None

    ทำไมต้องแยกเส้นทางแนะนำออกมา
    ---------------------------
    ด่านตรวจ _can_answer_from() ถามโมเดลว่า "เนื้อหาที่ค้นเจอมีข้อเท็จจริงตอบคำถามนี้
    ได้จริงไหม" ซึ่งเป็นคำถามที่ถูกต้องสำหรับคำถามเชิงข้อเท็จจริง แต่ผิดสำหรับคำถามขอ
    คำแนะนำ เพราะไม่มีเอกสารเล่มไหนเขียนว่า "หลักสูตรนี้เหมาะกับคนชอบคอมพิวเตอร์"
    คำถามแบบนี้จึงต้องไปที่ระบบจับคู่สาขา ซึ่งคิดคะแนนกับทุกหลักสูตรที่เปิดสอน

    ทำไมตัดสินจากความหมาย ไม่ใช่รายการคำ
    ------------------------------------
    เดิมใช้รายการคำ ("เหมาะกับ" "แนะนำสาขา" "เรียนอะไรดี") วัดกับหน้าเว็บจริง ข้อความเล่า
    ความสนใจห้าแบบที่นักเรียนพิมพ์กันจริงไม่เข้าเส้นทางแนะนำเลยสักข้อ สี่ข้อไปทางค้นเอกสาร
    แล้วได้ข้อมูลของสาขาเดียวที่ค้นเจอก่อน ("สนใจสุขภาพและอยากทำงานช่วยคน" ได้เทคโนโลยีการ
    จัดการสุขภาพ ซึ่งคณะไม่ได้เปิดรับแล้ว) อีกข้อ ("ชอบเทคโนโลยีและระบบในองค์กร") ถูกปฏิเสธว่า
    ถามนอกเรื่อง รายการคำไม่มีวันครบ เพราะคนเล่าความสนใจได้ไม่จำกัดรูปแบบ

    ด่านที่ไม่ใช้โมเดล
    ----------------
    ข้อความที่เอ่ยชื่อสาขาและถามข้อเท็จจริงของสาขานั้น ("คณิตศาสตร์เรียนกี่หน่วยกิต") และข้อความ
    ที่อ้างถึงสาขาที่คุยกันอยู่ ("สาขานี้") ไม่ใช่การขอคำแนะนำแน่นอน จึงตัดสินได้เลยโดยไม่เรียกโมเดล ประหยัดโควตากับคำถามข้อมูลซึ่งเป็น
    คำถามส่วนใหญ่ของระบบ และทำให้คำถามกลุ่มนี้ไม่มีทางถูกพาไปเส้นทางแนะนำเพราะโมเดลพลาด

    เมื่อตัดสินไม่ได้
    ---------------
    โมเดลล่มหรืออ่าน JSON ไม่ได้ ให้ถือว่าไม่ใช่ แล้วปล่อยไปทางค้นเอกสารตามเดิม ต่างจากด่าน
    ขอบเขตที่ปล่อยผ่าน เพราะที่นี่การตอบว่าใช่คือการเปลี่ยนเส้นทางของคำตอบทั้งหมด

    ส่วนที่บอกความสนใจต้องอยู่ในข้อความเดิมจริง ถ้าโมเดลเขียนเรียบเรียงใหม่หรือเติมอะไรมา
    ให้ใช้ข้อความเดิมทั้งหมดแทน ไม่เอาถ้อยคำที่ผู้ใช้ไม่ได้พูดไปจับคู่สาขา
    """
    if _REFERENCE.search(message):
        # "สาขานี้เหมาะไหม" ถามเรื่องสาขาที่คุยกันอยู่ ถ้าให้โมเดลตัดสิน อาชีพที่อยากเป็นในประโยค
        # อาจทำให้ถูกพาไปแนะนำสาขาใหม่ แล้วเสียบริบทที่ _resolve_reference แก้ไว้
        return None
    if programmes_named(message, _program_names(db), from_assistant=False) and any(
        w in message for w in (*_PROGRAM_SPECIFIC_WORDS, *_NUMERIC_WORDS)
    ):
        return None
    try:
        raw = connector.chat(
            [
                LLMMessage(role="system", content=RECOMMEND_INTENT_SYSTEM_PROMPT),
                LLMMessage(role="user", content=build_recommend_intent_prompt(message)),
            ],
            temperature=0.0,
            json_mode=True,
        )
        data = json.loads(raw)
    except (LLMConnectionError, json.JSONDecodeError, AttributeError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("recommendation") is not True:
        return None
    interest = str(data.get("interest") or "").strip()
    if not interest:
        # ขอคำแนะนำจริง แต่ยังไม่ได้บอกว่าชอบอะไร — คนละเรื่องกับ "ไม่ใช่การขอคำแนะนำ"
        #
        # เดิมกรณีนี้ถูกแทนด้วยข้อความทั้งประโยคแล้วส่งไปจับคู่ต่อ ผลคือ "เรียนไรดี" ได้
        # สามสาขาที่อธิบายไม่ได้ว่าเกี่ยวตรงไหน — ทั้งสามบรรทัดใต้ชื่อเขียนเองว่าเอกสาร
        # ไม่ได้ระบุความเชื่อมโยงไว้ (log จริง 2026-09-17 19:57Z) การจับคู่จากข้อความที่
        # ไม่มีความสนใจอยู่เลยให้อันดับที่ไม่มีความหมาย
        #
        # วัดกับพรอมต์และโมเดลของระบบจริง (docs/CHAT_RECOMMENDATION_CLARIFICATION_VALIDATION.md)
        #     "เรียนไรดี"                    -> interest ""
        #     "แนะนำสาขาหน่อย"                -> interest ""
        #     "ชอบเขียนโปรแกรม เรียนอะไรดี"   -> interest "ชอบเขียนโปรแกรม"
        # สัญญาณนี้จึงแยกสองกรณีออกจากกันได้เอง ไม่ต้องใช้รายการคำซึ่งไม่มีวันครบ
        return NO_PREFERENCE
    if re.sub(r"\s+", "", interest) not in re.sub(r"\s+", "", message):
        # โมเดลเรียบเรียงใหม่หรือเติมคำที่ผู้ใช้ไม่ได้พูด ใช้ข้อความเดิมแทน ไม่เอาถ้อยคำที่แต่งขึ้นไปจับคู่
        return message
    # ความสนใจที่มีแค่ชื่อสาขา แปลว่าผู้ใช้เลือกสาขาไว้แล้ว ต้องการข้อมูลของสาขานั้น ไม่ใช่ให้ช่วยเลือก
    # วัดบนระบบจริง "อยากเรียน วิทคอม" ถูกตีเป็นขอคำแนะนำ 1 ใน 2 รอบ โดยคัดความสนใจมาได้แค่
    # "วิทคอม" ถ้าปล่อยไป ผู้ใช้ที่ระบุสาขามาชัดจะได้รายชื่อสาขาอื่นแทนข้อมูลที่ถาม
    if not re.search(r"\w", without_programme_names(interest, _program_names(db))):
        return None
    return interest


# คำที่บอกว่าคำถามต้องการข้อเท็จจริง "ของสาขาใดสาขาหนึ่ง" ไม่ใช่ภาพรวมของคณะ
_PROGRAM_SPECIFIC_WORDS = (
    "ทำอาชีพอะไร", "ทำงานอะไรได้", "ประกอบอาชีพ", "อาชีพอะไร", "จบไปทำอะไร",
    "เรียนอะไรบ้าง", "เรียนเกี่ยวกับอะไร", "มีวิชาอะไร", "วิชาบังคับ", "รายวิชา",
    "กี่หน่วยกิต", "จำนวนหน่วยกิต", "คุณสมบัติผู้สมัคร", "รับสมัครคุณสมบัติ",
)


# รูปแบบการเอ่ยชื่อสาขา ใช้แยก "ระบุชื่อมาแล้ว" ออกจาก "ไม่ได้ระบุ"
_NAMES_SOMETHING = re.compile(r"(?:สาขาวิชา|สาขา|หลักสูตร)\s*([ก-๙A-Za-z][^\s?]{1,40})")

# คำที่ตามหลัง "สาขา" แล้วแปลว่ายังไม่ได้ระบุชื่อ เป็นการถามลอยๆ
_QUESTION_WORDS = ("ไหน", "อะไร", "ใด", "นี้", "นั้น", "ที่", "ต่างๆ", "ทั้งหมด")

# คำที่บอกว่าชื่อสาขาจบตรงนี้แล้ว ส่วนที่เหลือเป็นตัวคำถาม
#
# ภาษาไทยไม่เว้นวรรคระหว่างคำ การตัดที่ช่องว่างจึงได้ทั้งประโยคติดมา ทำให้ข้อความ
# ที่ตอบกลับกลายเป็น "ไม่มีสาขาคอมพิวเตอร์ธุรกิจเรียนกี่หน่วยกิต" ซึ่งอ่านไม่รู้เรื่อง
_NAME_ENDS_AT = ("เรียน", "กี่", "มีกี่", "จบ", "คือ", "ต้อง", "ใช้", "ค่า", "สอน",
                 "เปิด", "อะไร", "ไหม", "หรือ", "ยัง", "ทำงาน", "รับ")


# คำนำหน้าที่ต้องปอกออกจากหัวชื่อ ก่อนเอาชื่อไปต่อท้าย "คณะ...ไม่มีสาขา"
#
# ที่ต้องมีเพราะรูปแบบการเอ่ยชื่อจับคำแรกที่เจอ พอผู้ใช้พิมพ์ว่า "โครงสร้างหลักสูตร
# ของสาขาวิชาคอมพิวเตอร์ธุรกิจ..." คำที่จับได้คือ "หลักสูตร" ส่วนที่เหลือจึงเป็น
# "ของสาขาวิชาคอมพิวเตอร์ธุรกิจ" ทั้งดุ้น คำตอบที่ออกมาคือ "ไม่มีสาขาของสาขาวิชา
# คอมพิวเตอร์ธุรกิจ" ซึ่งซ้ำคำจนอ่านแล้วสะดุด
#
# ปอกซ้ำจนไม่มีอะไรให้ปอก เพราะคำพวกนี้ซ้อนกันได้หลายชั้น ("ของสาขาวิชา")
_NAME_PREFIXES = ("ของ", "สาขาวิชา", "สาขา", "หลักสูตร", "วิชา", "ใน", "ที่")


def _trim_program_name(named: str) -> str:
    """ตัดคำนำหน้าและส่วนที่เป็นคำถามออกจากชื่อที่ผู้ใช้เอ่ย ให้เหลือเฉพาะชื่อสาขา"""
    cut = len(named)
    for marker in _NAME_ENDS_AT:
        at = named.find(marker)
        if 0 < at < cut:
            cut = at
    name = named[:cut].strip(" ฯๆ")

    changed = True
    while changed:
        changed = False
        for prefix in _NAME_PREFIXES:
            if not name.startswith(prefix):
                continue
            rest = name[len(prefix):].strip(" ฯๆ")
            # ปอกได้ต่อเมื่อสิ่งที่เหลือเป็นชื่อจริง ไม่ใช่คำนำหน้าอีกคำหรือค่าว่าง
            # ไม่งั้น "สาขาวิชา" ล้วนๆ จะถูกปอกเหลือ "วิชา" แล้วได้ประโยคว่า
            # "คณะ...ไม่มีสาขาวิชา" ซึ่งอ่านแล้วไม่ได้ความอะไรเลย
            if rest and rest not in _NAME_PREFIXES:
                name = rest
                changed = True
                break
    return name


def _names_an_unknown_program(db: Session, message: str) -> str | None:
    """
    ผู้ใช้เอ่ยชื่อสาขาที่คณะไม่มีหรือไม่ คืนชื่อที่เอ่ยถ้าใช่

    ต้องแยกจากกรณี "ไม่ได้ระบุสาขา" เพราะสองอย่างนี้ต้องตอบคนละแบบ ผู้ที่พิมพ์ว่า
    "สาขาคอมพิวเตอร์ธุรกิจเรียนกี่หน่วยกิต" ระบุมาแล้ว การถามกลับว่า "สนใจสาขาไหน"
    จึงไม่ตอบคำถามเขาเลย และทำให้เข้าใจว่าระบบอ่านคำถามไม่ออก ทั้งที่ความจริงคือ
    คณะไม่มีสาขานั้น
    """
    m = _NAMES_SOMETHING.search(message)
    if not m:
        return None
    named = m.group(1)
    if named.startswith(_QUESTION_WORDS):
        return None
    if _names_a_program(db, message):
        return None
    trimmed = _trim_program_name(named)
    # ชื่อที่สั้นเกินไปหลังตัดแปลว่าจับได้ไม่ใช่ชื่อจริง ปล่อยให้ด่านถัดไปจัดการ
    return trimmed if len(trimmed) >= 4 else None


def _needs_a_program_named(db: Session, message: str) -> bool:
    """
    คำถามนี้ถามข้อเท็จจริงของสาขาหนึ่ง แต่ไม่ได้บอกว่าสาขาไหน ใช่หรือไม่

    ที่ต้องมีเพราะปุ่มคำถามแนะนำบนหน้าแชทมีข้อความว่า "เรียนจบแล้วทำอาชีพอะไรได้บ้าง"
    ซึ่งไม่ได้ระบุสาขา ระบบเดิมไม่ได้บอกว่าไม่รู้ว่าถามถึงสาขาไหน แต่ไปค้นเจอเอกสารของ
    สาขาใดสาขาหนึ่งแล้วตอบด้วยอาชีพของสาขานั้นราวกับเป็นคำตอบของคำถาม วัดจากระบบจริง:
    ผู้ใช้ได้รายชื่ออาชีพของสาขาเทคโนโลยีผลิตภัณฑ์ชีวภาพฯ ทั้งที่ไม่เคยเอ่ยถึงสาขานั้น

    การถามกลับตรงไปตรงมากว่า เพราะผู้ใช้ที่ได้คำตอบของสาขาที่ตัวเองไม่ได้ถาม ไม่มีทาง
    รู้เลยว่าระบบเลือกสาขานั้นมาให้เอง เขาจะเข้าใจว่านั่นคืออาชีพของคณะโดยรวม

    ใช้กับข้อความแรกของบทสนทนาเท่านั้น ถ้าคุยกันมาก่อนแล้ว คำว่า "สายนี้" หรือ
    "หลักสูตรนี้" อ้างถึงสิ่งที่คุยกันไว้ ซึ่งขั้นเขียนคำถามใหม่จัดการอยู่แล้ว
    """
    if not any(w in message for w in _PROGRAM_SPECIFIC_WORDS):
        return False
    # นับชื่อย่อด้วย เดิมใช้ _names_a_program ซึ่งรู้จักแค่ชื่อเต็ม "วิทคอมเรียนกี่หน่วยกิต" "comsci มีวิชาอะไรบ้าง"
    # จึงถูกถามกลับว่าสาขาไหน ทั้งที่ขั้นค้นเอกสารรู้อยู่แล้วว่าเป็นวิทยาการคอมพิวเตอร์ (พบตอนทดสอบก่อน deploy)
    return not programmes_named(message, _program_names(db), from_assistant=False)


def _ask_which_program(db: Session, thai: bool) -> str:
    """ถามกลับว่าหมายถึงสาขาไหน พร้อมรายชื่อให้เลือก"""
    listing = program_list_answer(db, thai)
    if not listing:
        return ""
    head = (
        "คำถามนี้ตอบได้ต่างกันไปในแต่ละสาขา ขอทราบก่อนครับว่าสนใจสาขาไหน"
        if thai
        else "The answer differs by programme. Which one did you mean?"
    )
    # ตัดบรรทัดชวนถามต่อของรายการออก เพราะตรงนี้เป็นการถามกลับอยู่แล้ว
    body = listing.split("\n\nถามรายละเอียด")[0].split("\n\nAsk about any")[0]
    return f"{head}\n\n{body}"


# คำที่อ้างถึงสาขาที่เพิ่งคุยกัน เช่น "สาขานี้" "หลักสูตรนี้" "สาขาดังกล่าว"
#
# เป็นกลุ่มคำชี้เฉพาะในภาษา ไม่ใช่รายชื่อสาขาหรือคำถาม จึงครอบคลุมได้ด้วยรูปแบบเดียว
# กลุ่มแรกเก็บคำนำหน้าไว้ใช้แทนที่ ("สาขานี้" -> "สาขา<ชื่อ>") รูปภาษาอังกฤษไม่มีกลุ่มนี้
_REFERENCE = re.compile(
    r"(สาขา|หลักสูตร)(?:วิชา)?\s*(?:นี้|นั้น|ดังกล่าว|ที่ว่า|เดียวกัน)"
    r"|\b(?:this|that|the same)\s+(?:programme|program|major|course)\b",
    re.IGNORECASE,
)


def _context_programme(db: Session, history: list) -> str | None:
    """
    สาขาที่บทสนทนากำลังคุยอยู่ หาจากข้อความล่าสุดย้อนขึ้นไป คืน None ถ้าไม่มีหรือกำกวม

    ทำไมต้องมี
    ---------
    บทสนทนาจริงบนหน้าเว็บ: "อยากเรียน วิทคอม" แล้วถามต่อเรื่องวิชา AI, Cybersecurity และ
    อาชีพ โดยไม่เอ่ยชื่อซ้ำ แล้วถาม "ถ้าอยากเป็น Web Developer สาขานี้เหมาะไหม" ได้คำตอบเรื่อง
    เทคโนโลยีสารสนเทศ ตามรอยแล้ว ชื่อสาขาหลุดจากหกข้อความล่าสุดที่ขั้นเขียนคำถามใหม่เห็น
    ขั้นนั้นจึงคืนคำถามเดิม 3/3 รอบ แล้วการค้นทั้งคลังเจอหน้าอาชีพของเทคโนโลยีสารสนเทศที่มีคำว่า
    Web Developer ก่อน ระบบไม่เคยจำว่ากำลังคุยถึงสาขาไหน รู้ได้เฉพาะเมื่อชื่อยังอยู่ในหน้าต่าง

    ดูทั้งข้อความผู้ใช้และคำตอบของผู้ช่วย เพราะคำตอบของผู้ช่วยเอ่ยชื่อหลักสูตรทุกครั้ง แม้ผู้ใช้
    จะไม่เอ่ยซ้ำ ข้อความแรกที่เอ่ยถึงสาขาเดียวคือคำตอบ ถ้าข้อความนั้นเอ่ยหลายสาขา เช่น
    คำแนะนำสาขาหรือรายชื่อสาขา ถือว่ากำกวมและหยุดตรงนั้น ไม่ย้อนไปหยิบสาขาที่เก่ากว่า เพราะ
    "สาขานี้" หลังรายการหลายสาขาไม่ได้หมายถึงสาขาที่คุยกันก่อนหน้านั้น
    """
    names = _program_names(db)
    for turn in reversed(history):
        found = programmes_named(turn.content, names, from_assistant=turn.role == "assistant")
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            return None
    return None


def _context_edition(db: Session, history: list, name: str) -> str:
    """
    ชื่อหลักสูตรที่คุยอยู่ **พร้อมปีฉบับและระดับปริญญา** ที่บทสนทนาระบุไว้ (ไม่เรียกโมเดล)

    ทำไมต้องมี
    ---------
    `_context_programme()` คืนเฉพาะ "ชื่อสาขา" ไม่เก็บปี คำถาม "สาขานี้เรียนกี่หน่วยกิต"
    หลังคุยเรื่องฉบับ 2561 จึงได้คำถามที่ไม่มีปี แล้วได้คำตอบคลุมทุกฉบับของสาขานั้น
    (ทั้ง 2566 และ 2561) ซึ่งไม่ผิดตัวเลขแต่ไม่เจาะจงเท่าบริบทที่คุยกันอยู่ — พิสูจน์แล้ว
    ว่าเป็นพฤติกรรมเดิมของ production ด้วย (probe_ref_year.py 14 ต.ค. 2569)

    ชื่อสาขาเดียวกันมีได้หลายระดับปริญญา (โท/เอก ปีเดียวกัน) จึงต้องพาระดับไปด้วย
    ไม่งั้นชั้นข้อมูลจะเห็นสองเล่มแล้วตอบว่ากำกวม

    อ่านจากข้อความล่าสุดที่เอ่ยชื่อนั้น ย้อนขึ้นไป · ถ้าข้อความนั้นเอ่ยหลายปีถือว่า
    ไม่ชัด (เช่นคำตอบที่คลุมสองฉบับ) แล้วคืนชื่อเปล่าตามพฤติกรรมเดิม
    """
    parts = [name]
    for turn in reversed(history):
        if name not in turn.content:
            continue
        years = {int(m.group(0)) for m in re.finditer(r"(?<!\d)25\d{2}(?!\d)", turn.content)}
        if len(years) == 1:
            parts.append(f"พ.ศ. {years.pop()}")
        if (level := requested_degree_level(turn.content)) is not None:
            parts.append(f"ระดับ{degree_level_label(level)}")
        break
    # เว้นวรรคท้ายเมื่อมีส่วนขยาย เพื่อไม่ให้ปีติดกับคำถามที่ตามมา ("2561เรียนกี่หน่วยกิต")
    return " ".join(parts) + (" " if len(parts) > 1 else "")


def _resolve_reference(message: str, programme: str) -> str:
    """แทนคำอ้างอิงด้วยชื่อสาขา ถ้าไม่มีคำอ้างอิงแบบที่แทนได้ ให้ต่อชื่อสาขาไว้ท้ายคำถาม"""
    m = _REFERENCE.search(message)
    if m and m.group(1):
        return f"{message[:m.start()]}{m.group(1)}{programme}{message[m.end():]}"
    return f"{message} (หลักสูตร{programme})"


# คำนำหน้าคำถามต่อยอดหลังแนะนำสาขา
#
# เป็นทั้งข้อความที่ผู้ใช้เห็น และเครื่องหมายที่เทิร์นถัดไปใช้รู้ว่าข้อความของผู้ใช้คือ
# คำตอบของคำถามนี้ ไม่ใช่คำถามใหม่ (ดู _refinement_of_recommendation) ถ้าแก้ถ้อยคำ
# ตรงนี้ บทสนทนาที่ค้างอยู่บนหน้าเว็บของผู้ใช้จะไม่ถูกจับเป็นคำตอบต่อยอดอีก
_FOLLOW_UP_LEAD = "เพื่อให้แนะนำได้ตรงขึ้น"

# คำถามต่อยอดเป็นข้อความคงที่ ไม่ให้โมเดลแต่งตัวเลือกให้
#
# ลองให้โมเดลเขียนคำถามที่มีตัวเลือกเจาะจงจากเนื้อหาของสาขาที่แนะนำ เช่น "สนใจงานพัฒนา
# ซอฟต์แวร์ หรือการออกแบบระบบสารสนเทศมากกว่ากัน" วัดกับระบบจริงแล้วใช้ไม่ได้ทั้งสองแบบ
#
#   ให้แต่งคำถามทั้งประโยค
#       ได้คำถามจริง 1 จาก 6 รอบ ที่เหลือโมเดลเลือกตอบว่าเนื้อหาไม่พอ และการเพิ่มเนื้อหา
#       จาก 1,500 เป็น 3,000 หรือ 6,000 ตัวอักษรไม่ช่วยเลย
#   ให้คัดวลีจากเอกสารแบบตรงตัว แล้วโค้ดตรวจกับเอกสารและประกอบคำถามเอง
#       ผ่านการตรวจ 1 จาก 4 รอบ และคำถามที่ประกอบได้อ่านแล้วสะดุด เช่น "สนใจนักวิชาการ
#       ส่งเสริมสุขภาพ หรือดูแลสุขภาพของประชาชนได้อย่างมีมาตรฐานมากกว่ากัน"
#
# ทั้งสองแบบยังเพิ่มการเรียกโมเดลอีกหนึ่งครั้งทุกคำแนะนำ ซึ่งส่วนใหญ่จบที่คำถามทั่วไปอยู่ดี
#
# ส่วนที่ทำให้รอบถัดไปแนะนำได้ตรงขึ้นจริงคือการเอาคำตอบของผู้ใช้ไปจับคู่ใหม่ ซึ่งใช้ได้กับ
# คำตอบที่พิมพ์อิสระ วัดแล้ว: ตอบว่าชอบเขียนโปรแกรมได้วิทยาการคอมพิวเตอร์ ตอบว่าชอบดูแล
# ระบบในองค์กรได้เทคโนโลยีสารสนเทศ คำถามคงที่จึงให้ประโยชน์ส่วนนั้นครบ โดยไม่มีความเสี่ยง
# เรื่องตัวเลือกที่ไม่มีอยู่ในเอกสาร
_FOLLOW_UP_QUESTION = "บอกเพิ่มได้ไหมครับว่าชอบงานแบบไหนหรือวิชาอะไรเป็นพิเศษ"

# คำถามต่อยอดเมื่อแนะนำได้สาขาเดียว
#
# เดิมไม่ถามต่อเลยเมื่อได้สาขาเดียว ผู้ตรวจอีกคนทักว่า "ชอบทำงานด้านบริการ" ได้การประกอบ
# อาหารและการบริการอาหารสาขาเดียวแล้วจบ ผู้ใช้อาจเข้าใจว่าชอบงานบริการแปลว่าต้องเรียนอาหาร
# ทั้งที่ไม่ได้บอกเลยว่าชอบอาหาร คำว่างานบริการกว้างกว่าสาขานั้นมาก
#
# ถามทุกครั้งที่ได้สาขาเดียว ไม่พยายามเดาว่าความสนใจไหน "กว้าง" เพราะการเดาต้องใช้รายการคำ
# ซึ่งไม่มีวันครบ หรือให้โมเดลตัดสิน ซึ่งวัดแล้วว่าคำตัดสินของโมเดลในขั้นแนะนำสาขาไม่นิ่ง ถ้าเดา
# พลาดก็กลับไปเป็นอาการเดิม ส่วนการถามกับความสนใจที่ชัดอยู่แล้ว เช่น "ชอบคำนวณ" ได้คณิตศาสตร์
# เสียแค่หนึ่งประโยค
_FOLLOW_UP_QUESTION_SINGLE = "ถ้าสิ่งที่คุณสนใจกว้างกว่าสาขานี้ บอกเพิ่มได้ไหมครับว่าชอบงานแบบไหนหรือวิชาอะไรเป็นพิเศษ"


# คำถามกลับเมื่อผู้ใช้ขอให้ช่วยเลือกสาขาแต่ยังไม่ได้บอกความสนใจใดเลย (ดู NO_PREFERENCE)
#
# ขึ้นต้นด้วย _FOLLOW_UP_LEAD ตัวเดียวกับคำถามต่อยอดหลังแนะนำสาขา เพื่อให้เทิร์นถัดไปที่ผู้ใช้ตอบว่า
# "ชอบเขียนโปรแกรม" ถูกจับเป็นคำตอบต่อยอด (_refinement_of_recommendation) แล้วนำไปจับคู่ได้ทันที
# ด้วยเส้นทางเดิม ไม่ต้องมีกลไกใหม่
#
# ถามสี่หัวข้อที่ระบบใช้จับคู่จริง (วิชาที่ชอบ ความสนใจ ความถนัด อาชีพ) และบอกทางออกให้คนที่ยัง
# ตอบไม่ได้ว่าขอดูรายชื่อสาขาทั้งหมดก่อนก็ได้ ซึ่งระบบตอบได้อยู่แล้ว (asks_for_program_list)
_NO_PREFERENCE_REPLY = (
    f"{_FOLLOW_UP_LEAD} บอกผมเพิ่มได้ไหมครับว่าชอบวิชาอะไร สนใจด้านไหน ถนัดอะไร "
    "หรืออยากทำงานแบบไหนในอนาคต แล้วผมจะช่วยดูให้ว่าสาขาไหนใกล้เคียงบ้าง "
    "ถ้ายังไม่แน่ใจ จะขอดูรายชื่อสาขาทั้งหมดของคณะก่อนก็ได้ครับ"
)


def _recommendation_header(count: int, refinement: bool) -> str:
    """
    ประโยคนำของคำแนะนำ

    ไม่ใช้คำว่า "ใกล้เคียงที่สุด" เพราะผู้ใช้มักบอกมาแค่ประโยคเดียว เช่น "ชอบทำงานกับ
    คอมพิวเตอร์" ข้อมูลเท่านี้พอบอกได้ว่าสาขาไหนเกี่ยวข้อง แต่ไม่พอจะยืนยันว่าสาขาไหน
    เหมาะที่สุด คำว่าที่สุดจึงสรุปแรงเกินกว่าสิ่งที่ผู้ใช้ให้มา

    ไม่ใส่หัวข้อความสนใจลงในประโยค เช่น "สาขาที่เกี่ยวข้องกับคอมพิวเตอร์" เพราะต้องดึง
    หัวข้อออกจากประโยคภาษาไทยที่ไม่เว้นวรรค ซึ่งตัดพลาดได้ง่ายและได้ประโยคที่อ่านไม่รู้เรื่อง
    (เคยเจอแบบเดียวกันกับชื่อสาขา: "ไม่มีสาขาของสาขาวิชาคอมพิวเตอร์ธุรกิจ")
    """
    lead = "เมื่อรวมกับที่บอกเพิ่มมา" if refinement else "จากความสนใจที่บอกมา"
    return f"{lead} สาขาในคณะที่เกี่ยวข้อง{' ได้แก่' if count > 1 else 'คือ'}"


def _refinement_of_recommendation(db: Session, history: list, message: str) -> str | None:
    """
    ข้อความนี้เป็นคำตอบของคำถามต่อยอดที่ระบบเพิ่งถามไปหรือไม่ คืนความสนใจที่รวมกันแล้วถ้าใช่

    ทำไมต้องมี
    ---------
    ถ้าถามต่อได้แต่เอาคำตอบไปใช้ไม่ได้ การถามต่อทำให้แย่กว่าไม่ถาม วัดจากระบบจริงก่อน
    เพิ่มส่วนนี้: แนะนำสาขาให้ "คนชอบทำงานกับคอมพิวเตอร์" แล้วผู้ใช้ตอบว่า "ชอบเขียน
    โปรแกรมมากกว่า" ได้คำตอบว่า "ไม่พบข้อมูลนี้ในเอกสารหลักสูตร" เพราะข้อความนั้นไม่มีคำ
    ขอคำแนะนำ จึงไหลไปทางค้นเอกสาร ซึ่งไม่มีเล่มไหนตอบประโยคนี้ได้

    รวมความสนใจเดิมกับคำตอบใหม่แล้วจับคู่ใหม่ ไม่ใช้คำตอบใหม่อย่างเดียว เพราะคำตอบสั้นๆ
    อย่าง "ด้านข้อมูลมากกว่า" ขาดบริบทว่าหมายถึงงานด้านคอมพิวเตอร์

    ไม่ถือเป็นคำตอบต่อยอดเมื่อผู้ใช้เปลี่ยนไปถามข้อเท็จจริง เช่นเอ่ยชื่อสาขาหรือถามจำนวน
    หน่วยกิต เพราะนั่นคือคำถามใหม่ที่ต้องตอบจากเอกสาร
    """
    if len(history) < 2:
        return None
    last = history[-1]
    if last.role != "assistant" or _FOLLOW_UP_LEAD not in last.content:
        return None
    asked = next((m.content for m in reversed(history[:-1]) if m.role == "user"), "")
    if not asked.strip():
        return None
    if any(w in message for w in (*_PROGRAM_SPECIFIC_WORDS, *_NUMERIC_WORDS)):
        return None
    if _names_a_program(db, message):
        return None
    return f"{asked.strip()} {message.strip()}"


# ข้อความแทนเหตุผลเมื่อขั้นเขียนเหตุผลไม่ได้ให้ข้อความที่ใช้ได้มา
#
# แยกสองกรณีออกจากกัน เพราะบอกผู้ใช้คนละเรื่อง และการสลับกันคือการรายงานความล้มเหลว
# ของระบบว่าเป็นข้อเท็จจริงของคณะ
#   เหตุผลว่าง        = ขั้นเขียนเหตุผลล้ม (โมเดลตอบไม่ครบ คีย์ไม่ตรง อ่าน JSON ไม่ออก)
#                       ยังไม่มีใครดูเอกสารของสาขานี้เลย จึงไม่รู้ว่ารองรับหรือไม่
#   [[ไม่มีข้อมูลรองรับ]] = โมเดลดูเอกสารแล้วและตัดสินว่าไม่มีข้อความที่เชื่อมโยงตรงๆ
#                       **หรือ** ชั้นตรวจหลักฐานลดชั้นเหตุผลนั้นลงมา เพราะข้อความอ้างอิง
#                       ไม่อยู่ในเอกสารของหลักสูตรนั้น หรือเหตุผลมีข้ออ้างที่เอกสารไม่รองรับ
#                       (ดู program_match._verified_rationales) ซึ่งเป็นคำตอบจริง ไม่ใช่ความล้มเหลว
# ทั้งสองข้อความไม่กล่าวอ้างอะไรเกินกว่าที่ระบบรู้ และคงที่เสมอสำหรับอินพุตเดียวกัน
_RATIONALE_UNAVAILABLE = "ตอนนี้ระบบยังเขียนคำอธิบายประกอบให้ไม่ได้ ถามรายละเอียดของสาขานี้ต่อได้เลยครับ"
_RATIONALE_NO_EVIDENCE = ("เอกสารหลักสูตรของสาขานี้ไม่ได้ระบุไว้ตรงๆ ว่าเชื่อมโยงกับสิ่งที่คุณบอกอย่างไร "
                          "สาขานี้มาจากความใกล้เคียงของเนื้อหาโดยรวม")


def _rationale_line(rationale: str) -> str:
    """ข้อความใต้ชื่อสาขา — ใช้ของโมเดลถ้าใช้ได้ ไม่งั้นใช้ข้อความคงที่ตามสาเหตุ"""
    text = (rationale or "").strip()
    if not text:
        return _RATIONALE_UNAVAILABLE
    if NO_EVIDENCE_MARKER in text:
        return _RATIONALE_NO_EVIDENCE
    return text


def _recommendation_reply(
    db: Session, message: str, refinement: bool = False, interest: str | None = None,
) -> str | None:
    """
    ตอบคำถามขอคำแนะนำด้วยผลจากระบบจับคู่สาขา คืน None ถ้าจัดอันดับไม่ได้

    บอกที่มาของอันดับไว้ในคำตอบเสมอ และไม่ชูอันดับ 1 ราวกับมั่นใจ
    refinement=True คือรอบที่ผู้ใช้ตอบคำถามต่อยอดกลับมาแล้ว (ดู _refinement_of_recommendation)
    """
    from app.services.program_match import confidence_of, match_programs

    try:
        # ขอมาสามอันดับแรกเท่านั้น ห้ามขอเผื่อแล้วให้อันดับล่างขึ้นมาแทนที่ตัวที่ถูกกรองออก
        #
        # เคยลองขอมาหกแล้วกรอง ผลคือสาขาอันดับ 2 และ 3 ที่เกี่ยวข้องจริงถูกกรองออกเพราะ
        # เขียนเหตุผลไม่ได้ แล้วอันดับ 4-6 ที่เกี่ยวข้องน้อยกว่าเลื่อนขึ้นมาแทน — คำถาม
        # "ชอบทำงานกับคอมพิวเตอร์" ได้เทคโนโลยีผลิตภัณฑ์ชีวภาพกับการประกอบอาหารขึ้นมา
        # แทนเทคโนโลยีสารสนเทศกับคอมพิวเตอร์แอนิเมชัน เพราะสองสาขานั้นบังเอิญมีวิชา
        # คอมพิวเตอร์อยู่หนึ่งวิชาให้อ้างถึงได้
        #
        # การกรองมีไว้ "ตัดออก" ไม่ใช่ "เปิดที่ให้ตัวที่แย่กว่า" ถ้าอันดับ 2 อธิบายไม่ได้
        # คำตอบที่ถูกคือแสดงสาขาเดียว ไม่ใช่ไปหยิบอันดับ 4 มาเติม
        #
        # รอบตอบคำถามต่อยอดส่งข้อความรวมทั้งประโยคให้ขั้นเขียนเหตุผล ส่วนคำถามแรกส่งเฉพาะความสนใจ
        # ที่ตัดคำขอออก (program_match._interest_of) เพราะวัดแล้วสองกรณีให้ผลกลับกัน ตรึงอันดับกับ
        # หลักฐานไว้ แล้วเรียกขั้นเขียนเหตุผลที่ temperature 0 สลับเทียบ
        #
        #     คำถามแรก "สาขาไหนเหมาะกับคนชอบทำงานกับคอมพิวเตอร์"
        #         ส่งทั้งประโยค ปฏิเสธทุกสาขา 6/30      ส่งเฉพาะความสนใจ 0/30
        #     ตอบต่อยอด "ชอบเขียนโปรแกรมมากกว่า"
        #         ส่งทั้งประโยค ปฏิเสธทุกสาขา 4/12      ส่งเฉพาะความสนใจ 12/12
        #
        # คำตอบต่อยอดเป็นการเลือกเทียบ ("มากกว่า") ซึ่งอ่านรู้เรื่องก็ต่อเมื่อเห็นคำถามเดิมด้วย
        # ถ้าตัดคำถามทิ้ง โมเดลเห็นแค่ความชอบลอยๆ แล้วตัดสินว่าวิทยาการคอมพิวเตอร์ไม่มีหลักฐาน
        # ทุกรอบ ทั้งที่เอกสารระบุอาชีพนักเขียนโปรแกรมไว้ตรงๆ
        #
        # 4/12 ยังสูง รอบต่อยอดจึงยังพลาดได้บ่อย เมื่อพลาดผู้ใช้จะได้ข้อความว่ายังหาสาขาที่ตรงกว่าเดิมไม่ได้และสาขา
        # ที่แนะนำไปยังเป็นตัวเลือกอยู่ ไม่ใช่ข้อความว่าไม่พบสาขา
        matches = match_programs(
            # interest คือส่วนที่บอกความสนใจซึ่ง _recommendation_intent คัดมาจากข้อความ
            db, {"extra": interest or message}, limit=3, relevant_only=True,
            profile_text=message if refinement else None,
        )
    except (ValueError, LLMConnectionError):
        return None
    if not matches:
        return None

    # รายชื่อสาขาที่แสดงคือสาขาที่ระบบจัดอันดับมา ไม่ตัดออกตามผลของขั้นเขียนเหตุผล
    #
    # เดิมตรงนี้ตัดสาขาที่ "เหตุผลว่าง" หรือ "[[ไม่มีข้อมูลรองรับ]]" ออกจากคำตอบ ผลคือรายชื่อ
    # สาขาที่ผู้ใช้เห็นขึ้นกับขั้นเขียนเหตุผล ซึ่งเป็นการเรียกโมเดลและไม่นิ่ง ทั้งที่การจัดอันดับ
    # เป็นการคำนวณจากเวกเตอร์ที่ให้ผลเดิมทุกครั้ง
    #
    # วัดจาก log จริงของคำถาม "สาขาไหนเหมาะกับคนชอบทำงานกับคอมพิวเตอร์" (mko.shadow_answers,
    # ทุกแถว has_history=false, ห่างกันไม่ถึงนาที) คำถามเดียวกันให้ผลสี่แบบ
    #     ไม่มีสาขาเลย / วิทยาการคอมพิวเตอร์ / +เทคโนโลยีสารสนเทศ / +คอมพิวเตอร์แอนิเมชัน
    # ทั้งที่อันดับที่คำนวณได้คือวิทยาการคอมพิวเตอร์ .561 แอนิเมชัน .542 เทคโนโลยีสารสนเทศ .528
    # เหมือนกันทุกรอบ ผู้ใช้สองคนที่ถามเหมือนกันจึงได้คำตอบคนละชุด
    #
    # ขั้นเขียนเหตุผลยังมีผลกับ "ข้อความ" ใต้ชื่อสาขาเหมือนเดิม แต่ไม่มีผลกับ "รายชื่อ" อีกต่อไป
    # เมื่อเขียนไม่ได้หรือบอกว่าเอกสารไม่ได้ระบุไว้ ใช้ข้อความคงที่แทน ซึ่งไม่ได้เพิ่มข้อเท็จจริง
    # ใดที่เอกสารไม่ได้เขียนไว้ และบอกตรงๆ ว่าที่มาของสาขานี้คือความใกล้เคียงของเนื้อหา
    ranked = matches

    # แสดงเป็นลำดับอย่างเดียว ไม่แสดงเปอร์เซ็นต์
    #
    # ตัวเลขอย่าง "71%" ในบทสนทนาชวนให้อ่านว่าเป็นความน่าจะเป็นที่จะเรียนได้ดีหรือมีความสุข
    # ซึ่งไม่ใช่สิ่งที่มันวัด มันคือระดับความใกล้เคียงระหว่างสิ่งที่ผู้ใช้บอกกับเนื้อหาใน
    # เอกสาร การบอกลำดับสื่อสิ่งที่ระบบรู้จริงได้ครบโดยไม่ชวนให้ตีความเกินเลย
    #
    # ค่าดิบกับเปอร์เซ็นต์ยังส่งออกทาง API และแสดงบนหน้าแบบสอบถามซึ่งอธิบายที่มาไว้
    # ผู้ตรวจสอบจึงยังย้อนดูได้ว่าอันดับมาจากอะไร
    lines = [_recommendation_header(len(matches), refinement)]
    for i, m in enumerate(matches, 1):
        name = _distinctive_name(m.title)
        lines.append(f"{i}. {name}")
        lines.append(f"   {_rationale_line(m.rationale)}")

    # ถามต่อหนึ่งครั้งหลังคำแนะนำรอบแรกเสมอ
    #
    #   หลายสาขา  ให้ผู้ใช้ช่วยแยกว่าสาขาไหนตรงกับเขา
    #   สาขาเดียว  ความสนใจที่บอกมาอาจกว้างกว่าสาขานี้ (ดู _FOLLOW_UP_QUESTION_SINGLE)
    #
    # เดิมตรงนี้เป็นประโยค "คะแนนของหลายสาขาใกล้เคียงกันมาก แนะนำให้ดูทุกสาขาประกอบกัน"
    # ซึ่งบอกปัญหาแต่ไม่ช่วยให้ผู้ใช้ไปต่อได้ และยังขึ้นผิดกรณีด้วย เพราะตัววัดความมั่นใจ
    # ตัดสินว่า "ต่ำ" ทุกครั้งที่มีไม่ถึงสามรายการ ผู้ใช้ที่ได้สาขาเดียวจึงเห็นประโยคว่า
    # หลายสาขาใกล้เคียงกันใต้รายการที่มีสาขาเดียว
    #
    # ถามแค่ครั้งเดียว รอบที่ผู้ใช้ตอบกลับมาแล้วไม่ถามซ้ำ ไม่งั้นผู้ใช้ที่ตอบว่า "ไม่แน่ใจ"
    # จะวนอยู่กับคำถามเดิมไม่รู้จบ รอบนั้นจึงใช้ประโยคเตือนแทนเมื่อคะแนนยังเกาะกลุ่มกัน
    # และวัดความมั่นใจจากอันดับก่อนกรอง ซึ่งมีครบสามรายการให้เทียบได้จริง
    follow_up = None
    if not refinement:
        follow_up = _FOLLOW_UP_QUESTION if len(matches) >= 2 else _FOLLOW_UP_QUESTION_SINGLE
    elif len(matches) >= 2 and confidence_of(ranked) == "low":
        lines.append("")
        lines.append("สาขาเหล่านี้คะแนนใกล้เคียงกันมาก แนะนำให้ดูรายละเอียดของแต่ละสาขาประกอบกันครับ")

    basis = ("คำแนะนำนี้พิจารณาจากความใกล้เคียงระหว่างความสนใจที่คุณระบุกับข้อมูลใน"
             "เอกสารหลักสูตรของแต่ละสาขา")
    lines.append("")
    if follow_up:
        lines += [basis, "", f"{_FOLLOW_UP_LEAD} {follow_up}"]
    else:
        lines.append(f"{basis} ถามรายละเอียดของสาขาไหนต่อได้เลยครับ")
    return "\n".join(lines)


def _asks_for_a_number(text: str) -> bool:
    """
    คำถามนี้ต้องการตัวเลขที่ผิดไม่ได้หรือไม่

    เหลือไว้เป็นตัวบอกเจตนาของคำถาม ส่วนการตัดสินใจว่าจะใช้โมเดลสำรองไหม ตอนนี้
    ครอบคลุมกว่านั้น — ดูหมายเหตุด้านล่าง

    ที่มาเดิม: ตอนรันชุดประเมิน 113 ข้อ คำถาม "หลักสูตรการแพทย์แผนไทยประยุกต์
    พ.ศ. 2565 ต้องเรียนทั้งหมดกี่หน่วยกิต" ตกไปที่โมเดลสำรองแล้วตอบว่า 180 หน่วยกิต
    ทั้งที่เอกสารเขียนไว้ 147 — เลข 180 ในเอกสารนั้นเป็นเลขหน้า เป็นยอดเงินค่าลงทะเบียน
    และเป็นชั่วโมงฝึกปฏิบัติ ไม่มีที่ไหนเป็นหน่วยกิตเลย

    ชุดประเมินนับข้อนั้นว่า "ผ่าน" เพราะมันวัดแค่ว่ายอมตอบหรือปฏิเสธ ไม่ได้ตรวจว่า
    ตัวเลขถูกไหม ความผิดพลาดแบบนี้จึงมองไม่เห็นจากคะแนนรวม

    ทำไมตอนนี้ห้ามใช้ตัวสำรองกับ "ทุก" คำตอบที่อ้างอิงเอกสาร ไม่ใช่แค่คำถามที่ขอตัวเลข:
    วัดได้อีกครั้งตอนโควตาของเจ้าหลักหมดกลางชุดประเมิน คำถาม "หลักสูตรแอนิเมชันและ
    มัลติมีเดียมีรายวิชาสำคัญอะไรบ้าง" ตกไปที่ตัวสำรองแล้วได้รายชื่อวิชาที่ขึ้นต้นว่า
    "มักจะรวมถึง" ซึ่งเป็นการเดาจากความรู้ทั่วไป ไม่ได้อ่านจากเอกสารที่ส่งให้เลย
    รายชื่อวิชาที่แต่งขึ้นไม่ใช่ตัวเลข ตัวกรองเดิมจึงปล่อยผ่าน

    บทเรียนคือขอบเขตของ "คำถามที่ผิดไม่ได้" กว้างกว่าที่คิด และการไล่แจกแจงชนิดคำถาม
    ทีละแบบจะรั่วเสมอ ระบบนี้มีไว้เพื่อตอบตามเอกสาร ถ้าตัวที่เชื่อถือได้ตอบไม่ได้
    การบอกว่ายังตอบไม่ได้ตอนนี้ตรงไปตรงมากว่าการให้คำตอบที่ไม่มีใครตรวจได้

    แลกมาด้วย: ช่วงที่เจ้าหลักล่ม ระบบจะตอบคำถามเรื่องหลักสูตรไม่ได้เลย แทนที่จะตอบ
    แบบเสี่ยงผิด — ยอมรับข้อนี้เพราะผู้ใช้คือนักเรียนที่กำลังตัดสินใจเลือกที่เรียน
    """
    return any(w in text for w in _NUMERIC_WORDS)


# คำที่บ่งว่าข้อความนี้ขอคำแนะนำหรือให้ระบบช่วยตัดสิน ไม่ใช่ถามข้อเท็จจริงล้วน
#
# ใช้กันด่านตอบจากฐานข้อมูลที่ย้ายขึ้นมาก่อนด่านขอคำแนะนำ — ข้อความที่มีคำเหล่านี้ปนอยู่
# ต้องไหลไปด่าน 0.72 ตามเดิม ไม่ว่าจะมีคำถามข้อเท็จจริงปนอยู่ด้วยหรือไม่ เพื่อไม่ให้
# คำถามผสมได้คำตอบแค่ส่วนข้อเท็จจริงแล้วส่วนคำแนะนำหายไป
_ADVICE_WORDS = re.compile(
    r"แนะนำ|เหมาะ|ควรเรียน|ควรเลือก|ควรจะ|เรียนอะไรดี|เรียนไหนดี|อันไหนดี|ดีไหม|ดีมั้ย|ดีกว่า"
    r"|ช่วยเลือก|ช่วยตัดสิน|ตัดสินใจ|สนใจ|ชอบ|อยากทำงาน|อยากเป็น|ถนัด|ไม่ถนัด"
    r"|recommend|suggest|which.*better|should i"
)


def _asks_for_advice(message: str) -> bool:
    """ข้อความนี้ขอคำแนะนำหรือให้ช่วยตัดสินด้วยหรือไม่ (รวมคำถามผสมข้อเท็จจริง+คำแนะนำ)"""
    return _ADVICE_WORDS.search(message.lower()) is not None


def _blank(session_id: uuid.UUID, query: str, version: str, history: list) -> Prepared:
    """Prepared เปล่าที่ยังไม่มีคำตอบ ใช้เป็นฐานให้ด่านที่ตอบได้เองเติมค่าทับ"""
    return Prepared(
        session_id=session_id,
        status="not_found",
        search_query=query,
        best_score=0.0,
        citations=[],
        canned=None,
        messages=[],
        corpus_version=version,
        interpreted=query,
        has_history=bool(history),
    )


def _structured_prepared(p: Prepared, served, query: str) -> Prepared:
    """ประกอบ Prepared จากคำตอบที่ฐานข้อมูลหลักสูตรให้มา — ใช้ร่วมกันทั้งด่านเร็วและด่านท้าย"""
    # แนบที่มาเมื่อรู้เอกสารแน่นอนเท่านั้น ไม่รู้ก็ปล่อยเป็น None ห้ามเดา
    source = ({"document_id": served.document_id, "page_start": served.page_start}
              if served.document_id else None)
    return replace(p, status="answered", citations=[], canned=served.answer, messages=[],
                   allow_fallback=False, cacheable=False, served_source=SERVED_STRUCTURED,
                   source=source, sources=list(served.sources), search_query=query,
                   interpreted=query)


def _structured_fast(db: Session, p: Prepared, query: str) -> Prepared | None:
    """
    ตอบจากข้อมูลหลักสูตรที่เผยแพร่แล้ว **ก่อน** ขั้นค้นเอกสารและก่อนเรียกโมเดลทุกตัว
    คืน None เมื่อตอบไม่ได้ แล้วผู้เรียกไปเส้นทาง RAG เดิมทุกขั้น

    ทำไมต้องมาก่อน
    --------------
    เดิม `_with_structured()` ถูกเรียกหลัง prepare_answer() ทำงานจบทั้งหมด คำตอบสำเร็จรูป
    จึงต้องรอขั้นค้นเอกสาร ขั้นเขียนคำถามใหม่ และด่านตรวจว่าเอกสารตอบได้ (ซึ่งเรียกโมเดล)
    เสร็จก่อน แล้วงานทั้งหมดนั้นถูกโยนทิ้ง · วัดเมื่อ 13 ต.ค. 2569: ขั้นที่ถูกข้ามได้
    รวม 248 มิลลิวินาที แต่ขั้นเรียกโมเดลที่ตามมาใช้เวลาถึง 408 วินาทีในคำขอหนึ่ง
    เพราะ Gemini ตอบ 503 แล้วตกไปใช้โมเดลในเครื่องที่ timeout 120 วินาทีต่อครั้ง

    เงื่อนไข "คำถามมีข้อมูลครบในตัวเอง"
    ---------------------------------
    ไม่ได้ตรวจด้วยรายการคำ แต่ใช้ผลของ detect() เอง: `structured_answer()` ตอบได้ก็เมื่อ
    หา **หลักสูตร** และ **เรื่องที่ถาม** ได้จากข้อความที่ส่งเข้าไปโดยตรง ถ้าข้อความพึ่ง
    บทสนทนาก่อนหน้า (เช่น "แล้วปี 2566 ล่ะ" ที่ไม่มีคำว่าหน่วยกิต) detect จะหาเรื่องที่ถาม
    ไม่ได้ ฟังก์ชันนี้จึงคืน None แล้วคำถามไปเข้าขั้นตีความตามเดิม ก่อนถูก `_with_structured()`
    รับช่วงที่ปลายทาง — บริบทคำถามต่อเนื่องจึงไม่เสีย

    ข้อความที่ส่งเข้าไปคือ `query` ไม่ใช่ข้อความดิบ เพราะถึงจุดนี้ขั้นแทนคำอ้างอิง ("สาขานี้")
    และขั้นประกอบคำถามต่อเนื่องด้วยโค้ด (swap_follow_up) ทำงานไปแล้ว ทั้งสองขั้นไม่เรียกโมเดล
    คำถามต่อเนื่องที่โค้ดตีความได้เองจึงได้ความเร็วนี้ด้วย

    สิ่งที่ยังเหมือนเดิมทุกอย่าง
    -------------------------
    อ่านเฉพาะ view ของข้อมูลที่ผ่านการตรวจและเผยแพร่แล้ว · ด่านตรวจก่อนหน้านี้ทั้งหมด
    (คำทักทาย รายการหลักสูตร ค่าเทอม คำขอคำแนะนำ สาขาที่คณะไม่มี คำถามที่ยังไม่บอกสาขา)
    ทำงานตามลำดับเดิมก่อนมาถึงที่นี่ · การบันทึกบทสนทนาอยู่ที่ผู้เรียกไม่ได้แตะ ·
    คำว่า "ไม่น้อยกว่า" กับ source/sources มาจากตัวเดียวกับด่านท้าย · โหมด
    STRUCTURED_ANSWERS=off ทำให้ structured_answer() คืน None ทุกครั้ง ด่านนี้จึงเงียบสนิท
    """
    served = structured_answer(question=query, interpreted=None)
    if served is None:
        return None
    return _structured_prepared(p, served, query)


def _with_structured(p: Prepared, message: str) -> Prepared:
    """
    โหมด STRUCTURED_ANSWERS=on: แทนคำตอบด้วยคำตอบจากฐานข้อมูลหลักสูตรเมื่อ structured_reply ให้มา
    โหมดอื่น หรือไม่มีคำตอบที่ใช้ได้ (field ไม่อยู่ในรายการ, ไม่มีข้อมูล, route rag, ข้อผิดพลาด) คืน p เดิมทุกประการ

    ตัดสินหลัง prepare_answer เพราะคำถามต่อเนื่องต้องใช้คำถามที่ตีความแล้ว (ตัวเดียวกับที่โหมด shadow ใช้)
    คำตอบจากฐานข้อมูลเป็นคำตอบสำเร็จรูป จึงไม่เรียกโมเดลเขียนคำตอบ ไม่แนบรายการอ้างอิงจากการค้นเอกสาร (ที่มาอยู่ในตัวคำตอบ)
    และไม่เก็บลงแคช — แคชไม่รู้โหมด ถ้าเก็บไว้ การย้อนกลับเป็น shadow จะยังตอบข้อความจากฐานข้อมูลจากแคชต่อไป
    """
    # ด่านเร็วใน prepare_answer ตอบไปแล้ว ไม่ต้องถามฐานซ้ำและห้ามทับค่าที่ได้มา
    if p.served_source == SERVED_STRUCTURED:
        return p
    served = structured_answer(question=message, interpreted=p.interpreted)
    if served is None:
        return p
    # ด่านนี้คงคำถามที่ค้นและคำถามที่ตีความไว้ตามเดิม เพราะมันผ่านขั้นค้นเอกสารมาแล้ว
    return replace(_structured_prepared(p, served, p.search_query),
                   interpreted=p.interpreted, best_score=p.best_score)


def _log_timing(route: str, outer: "_Stages", p: "Prepared | None", question: str,
                outcome: str = "ok") -> None:
    """
    พิมพ์เวลาที่ใช้ของหนึ่งคำขอเป็นบรรทัดเดียว เพื่อให้หาคอขวดจาก log ได้

    ตัดคำถามไว้ 60 ตัวอักษรเพื่อให้ไล่ย้อนได้ว่าบรรทัดนี้คือคำขอไหน — ข้อความคำถาม
    ถูกเก็บลงตาราง chat_messages อยู่แล้ว การใส่ไว้ที่นี่จึงไม่ได้เปิดเผยอะไรเพิ่ม
    **ไม่มีคำตอบ ไม่มี token ไม่มี key** อยู่ในบรรทัดนี้

    outcome บอกว่าคำขอจบแบบไหน — ต้องพิมพ์บรรทัดนี้แม้ขั้นเขียนคำตอบล้ม เพราะคำขอที่ล้ม
    คือคำขอที่อยากรู้เวลามากที่สุด · 13 ต.ค. 2569 คำถามวิชาบังคับใช้เวลา 54.5 วินาที
    แล้วไม่มีบรรทัด timing เลย เพราะโมเดลโยน LLMConnectionError ก่อนถึงบรรทัดนี้
    """
    # ห้ามให้บรรทัด log กลบข้อผิดพลาดเดิม — ฟังก์ชันนี้ถูกเรียกใน finally ถ้ามันโยน
    # ข้อยกเว้นออกมาเอง ข้อยกเว้นจริงที่กำลังเดินทางอยู่จะถูกแทนที่ แล้วผู้ใช้จะเห็น
    # ข้อผิดพลาดของเครื่องมือวัดแทนข้อผิดพลาดของระบบ ซึ่งไล่ปัญหาต่อไม่ได้เลย
    try:
        # p เป็น None ได้เมื่อ prepare_answer ล้มก่อนคืนค่า — ยังต้องพิมพ์เวลารวมให้เห็น
        inner = (p.stages.parts() if p is not None and p.stages is not None
                 else "ไม่ได้จับเวลารายขั้น")
        logger.info(
            "timing %s total=%.0fms %s | %s | source=%s status=%s outcome=%s q=%r",
            route, outer.elapsed_ms(), outer.parts(), inner,
            p.served_source if p is not None else "-",
            p.status if p is not None else "-",
            outcome, question[:60],
        )
    except Exception:  # noqa: BLE001 — การวัดเวลาล้มไม่ควรทำให้คำขอล้ม
        pass


def _persist(db: Session, session_id: uuid.UUID, question: str, reply: str) -> None:
    db.add(ChatMessage(session_id=session_id, role="user", content=question))
    db.add(ChatMessage(session_id=session_id, role="assistant", content=reply))
    db.commit()


def _tuition_question(db: Session, connector, history: list, message: str) -> str:
    """
    คำถามค่าเทอมที่ตีความจากบทสนทนาแล้ว ใช้ค้นในตารางประกาศค่าเทอม

    คำถามที่มีคำว่าค่าเทอมแต่ไม่บอกสาขา เช่น ถาม "วิทคอมเรียนกี่หน่วยกิต" แล้วต่อด้วย "แล้วค่าเทอมล่ะ"
    เดิมถูกตอบด้วยช่วงค่าเทอมรวมทุกสาขาแล้วขอให้ระบุสาขา ทั้งที่บทสนทนาบอกอยู่แล้ว หาสาขาจากบทสนทนา
    ด้วยกติกาเดียวกับคำว่า "สาขานี้" (ไม่เรียกโมเดล)

    ถ้าบทสนทนาไม่ได้คุยถึงสาขาเดียว (ไม่มี หรือหลังคำแนะนำหลายสาขา) ใช้ข้อความเดิม ตารางจะขอให้ระบุสาขา
    ไม่ให้ขั้นเขียนคำถามใหม่ตีความ เพราะทดสอบก่อน deploy แล้วมันเลือกสาขาแรกในรายการเอง: แนะนำ
    วิทยาการคอมพิวเตอร์ แอนิเมชัน และเทคโนโลยีสารสนเทศ แล้วถาม "ค่าเทอมเท่าไหร่" ได้ค่าเทอมของ
    วิทยาการคอมพิวเตอร์ ซึ่งเป็นการเดา
    """
    if not history or find_tuition_program(message) is not None:
        return message
    if programme := _context_programme(db, history):
        return f"{message} {programme}"
    return message


def _tuition_reply(session_id: uuid.UUID, question: str) -> Prepared:
    return Prepared(
        session_id=session_id,
        status="answered",
        search_query=question,
        best_score=0.0,
        citations=[],
        canned=tuition_answer(question),
        messages=[],
        cacheable=False,  # ตอบจากตารางค่าเทอม ไม่ได้เรียกโมเดลเขียนคำตอบ
    )


# คำที่ใช้ต่อประโยคเมื่อผู้ใช้ถามหลายเรื่องในข้อความเดียว
#
# ใช้เฉพาะในด่านค่าเทอม เพื่อแยก "ส่วนที่ถามค่าเทอม" ออกจาก "ส่วนที่ถามเรื่องอื่น"
# ไม่ได้นำไปตัดประโยคในเส้นทางอื่น เพราะคำว่า "แล้ว" อยู่กลางคำถามปกติได้ เช่น
# "จบวิทยาการคอมพิวเตอร์แล้วทำงานอะไรได้บ้าง" — ข้อความแบบนั้นไม่มีคำว่าค่าเทอม
# จึงไม่เคยมาถึงโค้ดนี้
_CLAUSE_JOINERS = re.compile(r"\s*(?:แล้ว|และ|กับ|ส่วน|อีกอย่าง|[?,·\n])\s*")

# ส่วนที่เหลือนับว่า "เป็นคำถาม" จริงหรือเป็นแค่คำลงท้าย เช่น "ขอบคุณครับ"
_ASKS_SOMETHING = re.compile(r"กี่|เท่าไ|อะไร|ไหน|ใด|อย่างไร|ยังไง|ไหม|มั้ย|บ้าง")

_PART_NOT_ANSWERED = ("ส่วนคำถามที่ว่า “{}” ยังตอบจากข้อมูลที่ตรวจแล้วไม่ได้ครับ "
                      "ถามแยกอีกครั้งได้ เดี๋ยวผมค้นจากเอกสารหลักสูตรให้")


def _tuition_and_other_parts(message: str) -> tuple[list[str], list[str]]:
    """แยกประโยคย่อยเป็น (ประโยคที่ถามค่าเทอม, ประโยคที่ถามเรื่องอื่น)"""
    clauses = [c.strip() for c in _CLAUSE_JOINERS.split(message) if c.strip()]
    fee = [c for c in clauses if is_tuition_question(c)]
    rest = [c for c in clauses if not is_tuition_question(c)]
    return fee, rest


def _plus_other_part(db: Session, p_fee: Prepared, message: str) -> Prepared:
    """
    ถามค่าเทอม "และ" เรื่องอื่นในข้อความเดียว ต้องตอบให้ครบทั้งสองส่วน

    ที่ต้องมี: ด่านค่าเทอมอยู่ก่อนด่านอื่นทั้งหมด คำถาม "วิทคอมเรียนกี่หน่วยกิต
    แล้วค่าเทอมเท่าไหร่" จึงได้คำตอบเรื่องค่าเทอมอย่างเดียว ส่วนคำถามหน่วยกิตหายไป
    เงียบ ๆ โดยผู้ใช้ไม่รู้ว่าถูกข้าม — วัดเจอจากการตรวจทางตอบเร็ว 14 ต.ค. 2569

    ถ้าตอบส่วนที่เหลือจากข้อมูลที่เผยแพร่แล้วไม่ได้ ก็ยังบอกผู้ใช้ว่าส่วนไหนยังไม่ได้ตอบ
    ไม่ปล่อยให้เข้าใจว่าตอบครบแล้ว · ไม่เรียกโมเดลเพิ่มทั้งสองกรณี
    """
    fee_clauses, rest_clauses = _tuition_and_other_parts(message)
    rest = " ".join(rest_clauses)
    if not rest or not _ASKS_SOMETHING.search(rest):
        return p_fee

    # ชื่อหลักสูตรอาจอยู่ในประโยคค่าเทอม ("ค่าเทอมวิทคอมเท่าไหร่ แล้วเรียนกี่หน่วยกิต")
    # ส่วนที่เหลือจึงไม่มีชื่อให้ชั้นข้อมูลจับ ต้องเติมให้ด้วยกติกาเดียวกับคำว่า "สาขานี้"
    names = _program_names(db)
    asked = rest
    if not programmes_named(rest, names, from_assistant=False):
        found = programmes_named(message, names, from_assistant=False)
        if len(found) == 1:
            asked = f"{rest} (หลักสูตร{found[0]})"

    served = structured_answer(question=asked, interpreted=None)
    if served is None:
        note = _PART_NOT_ANSWERED.format(rest)
        return replace(p_fee, canned=f"{p_fee.canned}\n\n{note}")

    # เรียงตามลำดับที่ผู้ใช้ถาม ไม่สลับให้อ่านสะดุด
    fee_first = bool(fee_clauses) and message.find(fee_clauses[0]) < message.find(rest_clauses[0])
    parts = [p_fee.canned, served.answer] if fee_first else [served.answer, p_fee.canned]
    return replace(p_fee, canned="\n\n".join(parts), sources=list(served.sources))


def prepare_answer(
    db: Session,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None,
    message: str,
    prior: list[PriorTurn] | None = None,
    connector=None,
) -> Prepared:
    """connector=None คือใช้ค่าที่ผู้ดูแลตั้งไว้ · ส่งมาเองเมื่อผู้ใช้เลือกโมเดลเอง"""
    stages = _Stages()
    connector = connector or get_llm_connector()
    session = _load_session(db, user_id, session_id)
    # prior มาจากผู้เรียกที่เก็บบทสนทนาไว้เอง (หน้าเว็บ) ส่วนผู้เรียกที่ใช้ session_id
    # ให้อ่านจากฐานข้อมูลตามเดิม
    history = list(prior[-HISTORY_LIMIT:]) if prior else _load_history(db, session.id)

    # ผูกแคชไว้กับโมเดลที่จะเขียนคำตอบ ไม่งั้นสลับโมเดลแล้วคำถามเดิมได้คำตอบเดิม
    version = corpus_version(db, TOP_K_CHUNKS, answer_model_label(connector))
    if web_chunks.enabled():
        # ข่าวเข้า/ออกต้องทำให้คำตอบที่เก็บไว้หมดอายุ (ดู web_chunks.version_part)
        version += web_chunks.version_part(db)
    stages.mark("corpus_version")

    # --- 0. คำทักทาย/ขอบคุณ/ถามตัวตน -> ตอบทันทีโดยไม่ค้นเอกสารและไม่เรียก LLM ---
    if (canned := match_small_talk(message)) is not None:
        return Prepared(
            session_id=session.id,
            status="small_talk",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=canned,
            messages=[],
            cacheable=False,  # ตอบจากตารางคำทักทาย ไม่ได้เรียกโมเดลอยู่แล้ว
        )

    # --- 0.4 คำถามว่าคณะเปิดสอนอะไรบ้าง -> ตอบจากรายการหลักสูตรในฐานข้อมูล ---
    #
    # ไม่มี มคอ.2 เล่มไหนแจกแจงหลักสูตรทั้งคณะ การค้นด้วยความใกล้เคียงจึงได้เนื้อหาของ
    # สาขาใดสาขาหนึ่งมาแล้วถูกตัดสินว่าตอบไม่ได้ ทั้งที่นี่เป็นข้อมูลที่ระบบรู้แน่นอน
    # ที่สุด เพราะเป็นรายการของตัวเอง (ดูเหตุผลเต็มใน services/program_list.py)
    if asks_for_program_list(message) and (listing := program_list_answer(db, written_in_thai(message))):
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=listing,
            messages=[],
            cacheable=False,  # ประกอบจากฐานข้อมูลตรงๆ เร็วอยู่แล้วและเปลี่ยนตามคลังทันที
        )

    # --- 0.45 คำถามว่าคณะมีข่าวอะไรบ้าง -> ตอบจากรายการข่าวในฐานข้อมูล (เฉพาะ WEB_SOURCES=on) ---
    if (web_chunks.enabled() and written_in_thai(message) and web_chunks.asks_for_news_list(message)
            and (news := web_chunks.news_list_answer(db))):
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=news[0],
            messages=[],
            cacheable=False,  # รายการข่าวเปลี่ยนทุกครั้งที่ดึงข่าว
            sources=news[1],
        )

    # --- 0.5 คำถามค่าเทอม -> ตอบจากตารางประกาศของคณะ ไม่ค้นเอกสาร มคอ.2 ---
    #
    # เอกสาร มคอ.2 ไม่มีค่าเทอม มีแต่งบประมาณที่มหาวิทยาลัยใช้ต่อนักศึกษาหนึ่งคน
    # (ราว 22,000 บาท) ซึ่งเคยถูกหยิบมาตอบแทนค่าเทอมจริง (12,000 บาท) มาแล้ว
    # การลัดมาตอบจากตารางจึงกันความเข้าใจผิดนั้นตั้งแต่ต้นทาง ดูเหตุผลเต็มใน
    # services/tuition.py
    #
    # คำถามค่าเทอมที่ไม่บอกสาขาในบทสนทนา ต้องหาสาขาจากบทสนทนาก่อน และห้ามไหลไปค้นเอกสาร
    # (ดู _tuition_question)
    if is_tuition_question(message):
        fee = _tuition_reply(session.id, _tuition_question(db, connector, history, message))
        return _plus_other_part(db, fee, message)

    # --- 0.7 ผู้ใช้ตอบคำถามต่อยอดหลังแนะนำสาขา -> จับคู่ใหม่ด้วยความสนใจที่รวมกันแล้ว ---
    #
    # ต้องมาก่อนด่านตรวจว่าเป็นการขอคำแนะนำ เพราะคำตอบต่อยอดอย่าง "ชอบเขียนโปรแกรมมากกว่า"
    # ก็เป็นการเล่าความสนใจเหมือนกัน ถ้าตรวจอันนั้นก่อน ประโยคนี้จะถูกนำไปแนะนำใหม่ตามลำพัง
    # เสียบริบทของคำถามแรก ซึ่งวัดแล้วว่าทำให้ปฏิเสธทุกสาขา 12/12 รอบ
    if (refined := _refinement_of_recommendation(db, history, message)) and (
        advice := _recommendation_reply(db, refined, refinement=True)
    ):
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=refined,
            best_score=0.0,
            citations=[],
            canned=advice,
            messages=[],
            cacheable=False,  # ขึ้นกับบทสนทนาก่อนหน้า
        )

    # --- 0.715 ระบุระดับปริญญาที่หลักสูตรนั้นไม่มี -> บอกตรง ๆ ไม่เดาเล่มอื่นมาตอบ ---
    #
    # ต้องมาก่อนทุกด่านที่เลือกเล่ม เพราะการเดาเล่มคนละระดับคือคำตอบที่ผิดโดยไม่มีสัญญาณเตือน
    # วัดเจอเมื่อ 13 ต.ค. 2569: ถามปริญญาโทได้คำตอบของปริญญาตรี (130 แทน 36 หน่วยกิต)
    if (gap := missing_degree_level(db, message)) is not None:
        programme, level = gap
        thai_q = written_in_thai(message)
        # พูดในขอบเขตที่ระบบรู้จริง — "ยังไม่พบในข้อมูลของระบบ" ไม่ใช่ "มหาวิทยาลัยไม่มี"
        # ฐานข้อมูลนี้เก็บเฉพาะเล่ม มคอ.2 ที่นำเข้าและตรวจรับแล้วของคณะวิทยาศาสตร์และ
        # เทคโนโลยี การสรุปแทนมหาวิทยาลัยทั้งแห่งจากข้อมูลเท่านี้เป็นการพูดเกินที่รู้
        say = (f"ยังไม่พบหลักสูตร{programme}ระดับ{degree_level_label(level)}"
               f"ในข้อมูลของระบบครับ กรุณาตรวจชื่อหลักสูตรและระดับที่ต้องการอีกครั้ง "
               f"หรือสอบถามฝ่ายวิชาการของคณะโดยตรง"
               if thai_q else
               f"{programme} at {level} level is not in this system's data yet.")
        return replace(_blank(session.id, message, version, history),
                       status="answered", canned=say, cacheable=False, stages=stages)

    # --- 0.7155 มีหลายระดับปริญญาแต่ไม่ได้บอกว่าระดับไหน -> ถามกลับ ไม่เดาให้ ---
    #
    # ต่างจาก 0.715 ตรงที่นั่นคือ "ขอระดับที่ไม่มี" ส่วนนี่คือ "ไม่ขอทั้งที่มีให้เลือก"
    #
    # ถ้าไม่ถาม ขอบเขตจะเหลือทั้งสองเล่มแล้วส่งต่อให้เส้นทางเอกสาร ซึ่งอาจเอาตัวเลข
    # ของสองระดับมาปนกัน (โท 36 หน่วยกิต / เอก 48 หน่วยกิต) หรือหยิบเล่มเดียวมาตอบ
    # โดยไม่บอกว่าระดับไหน — ผู้อ่านแยกไม่ออกว่าได้คำตอบของระดับที่ถามหรือเปล่า
    #
    # วัดเมื่อ 27 ต.ค. 2569: ถาม "การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน
    # เรียนกี่หน่วยกิต" ขอบเขตเหลือทั้งเล่มโทและเอก และ structured_intent คืนเหตุผล
    # multiple_degree_levels แล้วตกไปเส้นทางเอกสารโดยไม่มีใครบอกผู้ใช้
    if (amb := ambiguous_degree_level(db, message)) is not None:
        programme, levels = amb
        thai_q = written_in_thai(message)
        names = [degree_level_label(lv) for lv in levels]
        joined_th = " และ ".join(names)
        say = (f"หลักสูตร{programme} มีทั้งระดับ{joined_th} "
               f"ช่วยระบุระดับที่ต้องการด้วยครับ จะได้ตอบจากเล่มที่ถูกระดับ"
               if thai_q else
               f"{programme} is offered at more than one level ({', '.join(levels)}). "
               f"Please say which level you mean.")
        return replace(_blank(session.id, message, version, history),
                       status="answered", canned=say, cacheable=False, stages=stages)

    # --- 0.716 ระบุปีฉบับที่ยังไม่มีในข้อมูล -> บอกปีที่มี ไม่เดาฉบับอื่นมาตอบ ---
    #
    # เดิมคำถาม "หลักสูตรคณิตศาสตร์ พ.ศ. 2554 เรียนกี่หน่วยกิต" ได้ status=no_data
    # แล้วตกไปเส้นทางเอกสาร ซึ่งปลอดภัย (ไม่เอาปีอื่นมาตอบ) แต่ต้องพึ่งโมเดลทั้งหมด
    # ทั้งที่ระบบรู้แน่นอนว่ามีฉบับปีใดอยู่ — ตรวจทางตอบเร็ว 14 ต.ค. 2569
    #
    # ถ้อยคำต้องไม่สรุปว่ามหาวิทยาลัยไม่มีหลักสูตรนั้น เพราะสิ่งที่ระบบรู้คือ
    # "ยังไม่มีเล่มฉบับปีนั้นในข้อมูลที่ตรวจรับแล้ว" เท่านั้น
    if (miss := missing_edition_year(db, message)) is not None:
        programme, asked_year, have = miss
        years = ", ".join(f"พ.ศ. {y}" for y in have)
        say = (f"ยังไม่พบหลักสูตร{programme} ฉบับ พ.ศ. {asked_year} ในข้อมูลของระบบครับ "
               f"ฉบับที่มีข้อมูลตรวจรับแล้วคือ {years} "
               f"ถามฉบับใดฉบับหนึ่งได้เลย หรือสอบถามฝ่ายวิชาการของคณะสำหรับฉบับอื่น"
               if written_in_thai(message) else
               f"Edition {asked_year} of {programme} is not in this system's data yet. "
               f"Available: {years}.")
        return replace(_blank(session.id, message, version, history),
                       status="answered", canned=say, cacheable=False, stages=stages)

    # --- 0.717 คำถามต่อเนื่อง: ตีความด้วยโค้ดก่อนถึงด่านที่เรียกโมเดล ---
    #
    # ย้ายขึ้นมาจากตำแหน่งเดิม (หลังด่าน 0.72) เพราะทั้งสองขั้นนี้ไม่เรียกโมเดลเลย
    # แต่เดิมคำถามต่อเนื่องต้องผ่านด่าน 0.72 ซึ่งเรียกโมเดลหนึ่งครั้งก่อน · วัดเมื่อ
    # 14 ต.ค. 2569: "แล้วปี 2566 ล่ะ" ตอบถูกแต่ใช้เวลา 30.18 วินาทีเต็มเพดาน
    # เพราะเสียเวลาไปกับโมเดลที่ล่มอยู่ ทั้งที่คำตอบอยู่ในฐานข้อมูล
    #
    # 0.9 แทนคำอ้างถึงสาขาที่กำลังคุย ("สาขานี้" "หลักสูตรนี้") ด้วยชื่อ ปี และระดับ
    #     ปริญญาที่บทสนทนาระบุไว้ ถ้าอ้างถึงแต่หาสาขาไม่ได้หรือกำกวม ให้ถามกลับ ไม่เดา
    # 0.85 คำถามที่เปลี่ยนแค่หลักสูตรหรือปี ("แล้ว X ล่ะ") ประกอบคำถามใหม่จากคำถามก่อนหน้า
    #     ด้วยโค้ด เรื่องที่ถามคงเดิม เปลี่ยนเฉพาะสิ่งที่ผู้ใช้ระบุใหม่ (ดู services/follow_up.py)
    own_scope = resolve_scope(db, message) is not None
    context_programme = _context_programme(db, history) if history and not own_scope else None
    query = message
    swapped = swap_follow_up(db, history, message, context_programme) if history else None
    if swapped:
        if is_tuition_question(swapped):
            return _plus_other_part(db, _tuition_reply(session.id, swapped), swapped)
        query = swapped
    elif not own_scope and _REFERENCE.search(message):
        if context_programme:
            query = _resolve_reference(message, _context_edition(db, history, context_programme))
        elif ask := _ask_which_program(db, written_in_thai(message)):
            return replace(_blank(session.id, message, version, history),
                           status="answered", canned=ask, cacheable=False, stages=stages)

    # --- 0.718 ฐานข้อมูลหลักสูตรตอบคำถามข้อเท็จจริงนี้ได้เลยไหม -> ตอบก่อนเรียกโมเดลตัวแรก ---
    #
    # ย้ายขึ้นมาก่อนด่าน 0.72 ตามที่เจ้าของโครงการอนุมัติเมื่อ 13 ต.ค. 2569 · เหตุผล:
    # ด่าน 0.72 เรียกโมเดลหนึ่งครั้งเมื่อตัดสินเองไม่ได้ วัดได้ว่าคำถามที่ฐานข้อมูลตอบได้
    # ในระดับมิลลิวินาที ต้องใช้เวลา 30 วินาทีเต็มเพดานเมื่อผู้ให้บริการโมเดลล่ม
    #
    # **ไม่คว้าคำถามขอคำแนะนำไป** เพราะกันไว้สองชั้น
    #   1. _asks_for_advice() — ข้อความที่มีคำขอคำแนะนำปนอยู่ ไม่เข้าด่านนี้เลย
    #      ครอบทั้งคำถามขอคำแนะนำล้วน และคำถามผสมข้อเท็จจริงกับคำแนะนำ
    #   2. structured_answer() ตอบได้ก็เมื่อหาหลักสูตรและหัวข้อได้จากข้อความโดยตรง
    #      ข้อความเล่าความสนใจลอย ๆ จึงไม่เข้าเงื่อนไขอยู่แล้ว
    # คำถามผสมจะไหลไปด่าน 0.72 ตามเดิม เพื่อให้ส่วนคำแนะนำได้รับการจัดการครบ
    #
    # ใช้ `query` (คำถามที่ผ่านขั้นตีความคำถามต่อเนื่องแล้ว) ไม่ใช่ข้อความดิบ
    # คำถามต่อเนื่องจึงได้ความเร็วนี้ด้วย ส่วนการกันคำถามขอคำแนะนำยังดูจากข้อความดิบ
    # เพราะนั่นคือถ้อยคำที่ผู้ใช้พิมพ์มาจริง
    if not _asks_for_advice(message) and (
        early := _structured_fast(db, _blank(session.id, query, version, history), query)
    ) is not None:
        stages.mark("structured_fast_early")
        return replace(early, stages=stages)

    # --- 0.7183 คำถามเทียบที่เอ่ยชื่อเจาะจงกว่าที่ระบบมี -> บอกว่ายังไม่พบ ไม่สรุปแทนคณะ ---
    #
    # เช่น "คณิตศาสตร์ กับ คณิตศาสตร์ประยุกต์ ต่างกันไหม" (ชุด 37 ข้อ a1-04)
    # ดูเหตุผลเต็มใน course_scope.more_specific_unknown_name()
    if (unknown_side := more_specific_unknown_name(db, query)) is not None:
        say = (f"ยังไม่พบหลักสูตร{unknown_side} ในข้อมูลของระบบครับ "
               f"จึงยังเทียบให้ไม่ได้ · ระบบมีข้อมูลของหลักสูตรที่คณะเปิดสอนตามรายการ "
               f"ซึ่งถามแยกได้ หรือสอบถามฝ่ายวิชาการของคณะสำหรับหลักสูตรอื่น"
               if written_in_thai(query) else
               f"{unknown_side} is not in this system's data yet, so it cannot be compared.")
        return replace(_blank(session.id, query, version, history),
                       status="answered", canned=say, cacheable=False, stages=stages)

    # --- 0.7184 คำถามคุณสมบัติผู้เข้าศึกษาที่ฐานยังไม่มีข้อมูลที่ตรวจรับ -> ระบุชัด ไม่ตอบจากภาคผนวก ---
    #
    # ด่าน 0.718 ตอบไปแล้วถ้าฐานมีข้อมูล (admission อยู่ใน USER_FACING_FIELDS ตั้งแต่ 14 ต.ค. 2569)
    # ที่เหลือมาถึงตรงนี้คือ "ระบุหลักสูตรได้ แต่ไม่มีข้อมูลที่ผ่านการตรวจ" ซึ่งถ้าปล่อยไปเส้นทาง
    # เอกสาร คำตอบจะมาจากภาคผนวกข้อบังคับของมหาวิทยาลัยที่เย็บไว้ท้ายเล่ม มคอ.2 แทนคุณสมบัติ
    # ของหลักสูตร (ดูเหตุผลเต็มใน structured_shadow.admission_gap)
    if (gap := admission_gap(db, query)) is not None:
        stages.mark("admission_gap")
        return replace(_blank(session.id, query, version, history),
                       status="answered", canned=gap, cacheable=False, stages=stages)

    # --- 0.7185 คำถามรายวิชา -> ตอบจากข้อมูลรายวิชาที่ตรวจรับและเผยแพร่แล้ว ---
    #
    # แยกจากด่าน 0.718 เพราะชั้นข้อมูลเดิม (structured_intent) กันคำว่า "วิชา" ออกไว้
    # โดยเจตนา — ตอนนั้นยังไม่มีข้อมูลรายวิชาในระบบ การตอบจึงเป็นการเดา
    #
    # ตอบไม่ได้ก็คืน None แล้วไหลไปเส้นทางเอกสารตามเดิมทุกขั้น · ถ้าฐานยังไม่ได้รัน
    # migration 002 (ยังไม่มีวิว) ด่านนี้เงียบสนิท จึง deploy โค้ดก่อนเผยแพร่ข้อมูลได้
    if (subject := answer_subject_question(db, query)) is not None:
        stages.mark("subjects")
        return replace(_blank(session.id, query, version, history),
                       status="answered", canned=subject.text, cacheable=False,
                       sources=list(subject.sources), stages=stages)

    # --- 0.719 เคยตอบคำถามนี้ไปแล้วไหม -> ใช้คำตอบเดิม ไม่ต้องเรียกโมเดลใหม่ ---
    #
    # **อยู่หลังด่านที่ตอบจากข้อมูลที่ตรวจรับแล้วโดยเจตนา** แคชเก็บข้อความที่โมเดล
    # เขียนไว้เมื่อก่อน ส่วนด่านข้างบนประกอบคำตอบใหม่จาก view ของข้อมูลที่เผยแพร่แล้ว
    # ถ้าอ่านแคชก่อน คำตอบเก่าจะทับข้อมูลปัจจุบันได้ เช่นเมื่อมีการเผยแพร่ฉบับใหม่
    # หรือแก้ค่าที่ตรวจรับแล้ว ทั้งที่ corpus_version ผูกกับ "คลังเอกสาร" อย่างเดียว
    # จึงไม่เปลี่ยนเมื่อข้อมูลที่สกัดไว้เปลี่ยน — ตรวจทางตอบเร็ว 14 ต.ค. 2569
    #
    # ใช้แคชเฉพาะข้อความแรกของบทสนทนา เพราะคำถามที่มีบทสนทนานำหน้าตีความได้ก็ต่อเมื่อ
    # อ่านบริบทก่อนหน้าด้วย คำว่า "แล้วค่าเทอมล่ะ" หมายถึงคนละสาขากันได้ในสองบทสนทนา
    # การเทียบจากตัวคำถามอย่างเดียวจึงหยิบคำตอบผิดมาให้
    #
    # หน้าเว็บส่งคำถามมาโดยไม่มี session_id ทุกครั้ง ข้อความจากหน้าเว็บจึงเข้าเงื่อนไข
    # นี้เสมอ ซึ่งเป็นทางที่ผู้ใช้จริงเกือบทั้งหมดเข้ามา
    if not history and (hit := cache_lookup(db, message, version)) is not None:
        stages.mark("cache_hit")
        return Prepared(
            stages=stages,
            session_id=session.id,
            status=hit["status"],
            search_query=message,
            # คืนค่าตามความหมายเดิมของ top_score คือ "คะแนนความใกล้ของชิ้นที่ใกล้สุด"
            # เดิมส่ง 0.0 ทุกครั้งที่หยิบจากแคช ผู้อ่านจึงเข้าใจว่าคำตอบไม่มีหลักฐานเลย
            # ทั้งที่ citations ที่เก็บไว้มีคะแนน 0.5-0.7 — พบเมื่อ 14 ต.ค. 2569 ตอนตรวจห้าข้อสาย RAG
            # จึงคืนค่าสูงสุดของชิ้นที่เก็บไว้ ความหมายเดิม ไม่ได้เปลี่ยนนิยามของค่านี้
            best_score=round(max((float(c.get("score") or 0.0) for c in hit["citations"]), default=0.0), 4),
            citations=[ChatCitation(**c) for c in hit["citations"]],
            # ที่มาที่ยืนยันแล้วตอนคำตอบนี้ถูกสร้างครั้งแรก — คำตอบจากแคชไม่มีชิ้นเอกสาร
            # ให้คิดที่มาใหม่ได้ ถ้าไม่หยิบของที่เก็บไว้มาใช้ ผู้ใช้จะไม่มีปุ่มเปิดเอกสาร
            # แถวที่เก็บไว้ก่อนการแก้นี้ได้รายการว่าง และต้องไม่เดาย้อนหลัง
            sources=list(hit.get("sources") or []),
            # ฉบับแรกใส่ช่อง source ด้วย เพราะ /chat-web อ่าน **ช่องนี้** ไปทำ header
            # ของปุ่มเปิดเอกสาร (ดู routes/web_compat.py::_source_headers)
            #
            # ไม่ใช่ของซ้ำซ้อน — `sources` คือทุกฉบับที่คำตอบอ้างถึง ส่วน `source` คือฉบับเดียว
            # ที่ช่องทาง header รองรับ · คำตอบสดจากฐานข้อมูลหลักสูตรตั้งสองช่องนี้มาคู่กันอยู่แล้ว
            # คำตอบจากแคชจึงต้องตั้งเหมือนกัน ไม่งั้นที่มาที่อุตส่าห์เก็บไว้ไปไม่ถึงหน้าเว็บ
            # และผู้ใช้ที่ได้คำตอบจากแคชก็ยังไม่มีปุ่มเหมือนเดิม
            source=(list(hit.get("sources") or []) or [None])[0],
            canned=hit["reply"],
            messages=[],
            cacheable=False,  # หยิบมาจากแคชอยู่แล้ว ไม่ต้องเขียนกลับ
        )

    # --- 0.72 ขอคำแนะนำว่าควรเรียนสาขาไหนจากความสนใจ -> ใช้ระบบจับคู่สาขา ไม่ใช่ถาม-ตอบเอกสาร ---
    # ตัดสินจากความหมาย (ดู _recommendation_intent) ถ้าจัดอันดับไม่สำเร็จก็ปล่อยให้ไหลไปทางปกติ
    interest = _recommendation_intent(db, connector, message)

    # --- 0.71 ขอคำแนะนำแต่ยังไม่ได้บอกความสนใจ -> ถามกลับ ไม่จับคู่สาขา ---
    # ไม่เรียก match_programs เลย เพราะข้อความที่ไม่มีความสนใจอยู่ให้อันดับที่อธิบายไม่ได้
    # และยังเปลืองการแปลงเวกเตอร์กับการเรียกโมเดลเขียนเหตุผลหนึ่งครั้งโดยเปล่าประโยชน์
    if interest is NO_PREFERENCE:
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=_NO_PREFERENCE_REPLY,
            messages=[],
            cacheable=False,  # เป็นคำถามกลับ ไม่ใช่ข้อเท็จจริงจากเอกสาร
        )

    if interest and (advice := _recommendation_reply(db, message, interest=interest)):
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=interest,
            best_score=0.0,
            citations=[],
            canned=advice,
            messages=[],
            # ไม่เก็บลงแคช เพราะคำตอบนี้ขึ้นกับว่าขั้นเขียนเหตุผลสำเร็จหรือไม่ ซึ่งเป็น
            # สภาพชั่วคราวของระบบ ไม่ใช่ข้อเท็จจริงจากเอกสาร ถ้าเก็บไว้ตอนที่โมเดล
            # เขียนไม่ได้ ทุกคนที่ถามคำถามเดียวกันจะได้คำตอบที่ด้อยกว่าความจริงต่อไป
            # จนกว่าคลังเอกสารจะเปลี่ยน — เจอมาแล้วตอนโควตาหมดกลางการทดสอบ
            cacheable=False,
        )

    # --- 0.75 เอ่ยชื่อสาขาที่คณะไม่มี -> บอกตรงๆ ไม่ใช่ถามกลับว่าสาขาไหน ---
    if (unknown := _names_an_unknown_program(db, message)) and (
        listing := program_list_answer(db, written_in_thai(message))
    ):
        head = (
            f"ยังไม่พบสาขา{unknown} ในข้อมูลของระบบครับ "
            "สาขาที่มีข้อมูลอยู่มีดังนี้"
            if written_in_thai(message)
            else f"{unknown} is not in this system's data yet. "
            "These are the programmes it does have:"
        )
        body = listing.split("\n\n", 1)[1] if "\n\n" in listing else listing
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=f"{head}\n\n{body}",
            messages=[],
            cacheable=False,
        )

    # --- 0.8 คำถามเจาะจงสาขาแต่ไม่ได้บอกว่าสาขาไหน -> ถามกลับ ไม่เดาเอง ---
    if not history and _needs_a_program_named(db, message) and (
        ask := _ask_which_program(db, written_in_thai(message))
    ):
        return Prepared(
            session_id=session.id,
            status="answered",
            search_query=message,
            best_score=0.0,
            citations=[],
            canned=ask,
            messages=[],
            cacheable=False,
        )

    stages.mark("gates")

    # --- 0.95 ฐานข้อมูลหลักสูตรตอบได้เลยไหม -> ตอบก่อนค้นเอกสารและก่อนเรียกโมเดล ---
    # ดูเหตุผลและเงื่อนไขทั้งหมดใน _structured_fast() · ตอบไม่ได้ก็ไหลไปทาง RAG ตามเดิม
    if (fast := _structured_fast(db, _blank(session.id, query, version, history), query)) is not None:
        stages.mark("structured_fast")
        return replace(fast, stages=stages)
    stages.mark("structured_miss")

    # --- 1. ค้นด้วยคำถามดิบก่อน (หรือคำถามที่แทนคำอ้างอิงแล้ว) ---
    # ใช้ข้อความดิบก่อน เพราะเป็นสิ่งที่ผู้ใช้พิมพ์จริงและเป็นฐานที่ใช้สอบเทียบ
    # OFF_TOPIC_THRESHOLD ไว้
    chunks = _retrieve(db, connector, query)
    stages.mark("retrieve1")
    best_score = chunks[0].score if chunks else 0.0
    search_query = query
    # คำถามที่ตีความแล้ว — ทุกขั้นหลังจากนี้ (ด่านขอบเขต ด่านตรวจเอกสาร ขั้นเขียนคำตอบ) ต้องใช้ตัวเดียวกัน
    #
    # เดิมด่านตรวจใช้ search_query แต่ขั้นเขียนคำตอบใช้ query เจอจริง: ถาม "ค่าเทอมเท่าไหร่" แล้วต่อด้วย
    # "ของ comsci" ขั้นค้นและด่านตรวจใช้คำถามที่เขียนใหม่ว่า "ค่าเทอมหลักสูตรวิทยาการคอมพิวเตอร์เท่าไหร่"
    # แต่ขั้นเขียนคำตอบได้ "ของ comsci" ตามลำพัง จึงตอบภาพรวมหลักสูตรแทนค่าเทอม
    #
    # แยกจาก search_query เพราะคำถามภาษาอังกฤษค้นด้วยคำไทยล้วนได้ (ขั้น 2.5) ซึ่งเป็นแค่คำค้น
    # ถ้าส่งให้ขั้นเขียนคำตอบ โมเดลจะเห็นคำถามเป็นภาษาไทยแล้วตอบผิดภาษา
    interpreted = query

    # --- 2. ถ้ามีประวัติ ลองเขียนคำถามใหม่แล้วค้นซ้ำ ---
    # คำถามต่อเนื่องอย่าง "แล้วกี่หน่วยกิต" คะแนนดิบจะต่ำเพราะขาดบริบท จึงให้
    # คะแนนที่ดีกว่าระหว่างสองแบบเป็นตัวตัดสิน คำถามนอกเรื่องจะได้คะแนนต่ำทั้งคู่
    #
    # ยกเว้นเมื่อคำถามที่เขียนใหม่ได้ขอบเขตสาขามาแต่คำถามดิบไม่มี ให้ใช้คำถามที่เขียนใหม่เลย
    # ไม่เทียบคะแนน เพราะคะแนนจากการค้นเฉพาะสาขาเดียวกับค้นทั้งคลังเทียบกันไม่ได้ ค้นทั้งคลัง
    # มีตัวเลือกมากกว่าจึงได้คะแนนสูงกว่าเกือบเสมอ แม้จะเป็นเนื้อหาของสาขาอื่น — อาการเดียวกับ
    # ที่ทำให้ "สาขานี้" ได้คำตอบของเทคโนโลยีสารสนเทศ
    if history and query == message:
        # ผู้ใช้เอ่ยชื่อหลักสูตรเอง: บอกขั้นเขียนคำถามใหม่ทั้งหลักสูตรที่คุยก่อนหน้าและหลักสูตรที่ระบุ แล้วทิ้งผลที่เปลี่ยนชุด
        # หลักสูตรที่ผู้ใช้ระบุ ไม่ว่าคะแนนค้นหาจะสูงกว่าเท่าไร เพราะคะแนนต่างขอบเขตเทียบกันไม่ได้
        # (docs/MKO_PHASE2_SHADOW_EVAL.md ข้อ 4)
        explicit = explicit_programmes(db, message)
        previous = context_programme or (_context_programme(db, history) if explicit else None)
        rewritten = _condense(connector, history, message, previous, explicit=explicit)
        stages.mark("condense")
        if rewritten != message and not rewrite_keeps_explicit(db, message, rewritten):
            rewritten = message
        if rewritten != message:
            # ถามต่อเรื่องค่าเทอมโดยไม่มีคำว่าค่าเทอม เช่น "ค่าเทอมเท่าไหร่" แล้วต่อด้วย "ของ comsci"
            # ขั้นค่าเทอม (0.5) ตรวจแค่ข้อความดิบจึงไม่เห็น เดิมข้อความนี้ไปค้นเอกสาร มคอ.2 ซึ่งไม่มีค่าเทอม
            # และด่านตรวจเอกสารยังปล่อยผ่านด้วย "ค่าลงทะเบียนเหมาจ่าย 24,000 บาทต่อคนต่อปี" จากเอกสาร
            # ซึ่งไม่ใช่ประกาศค่าเทอมของคณะ จึงส่งไปตารางค่าเทอมทันทีที่ตีความแล้วเป็นคำถามค่าเทอม
            if is_tuition_question(rewritten):
                return _tuition_reply(session.id, rewritten)
            alt = _retrieve(db, connector, rewritten)
            stages.mark("retrieve2")
            alt_score = alt[0].score if alt else 0.0
            gained_scope = not own_scope and resolve_scope(db, rewritten) is not None
            if gained_scope or alt_score > best_score:
                chunks, best_score, search_query = alt, alt_score, rewritten
                interpreted = rewritten

    # --- 2.5 คำถามภาษาอังกฤษ: ลองค้นด้วยคำไทยที่แปลได้ แล้วเลือกอันที่ดีกว่า ---
    # เอกสารเป็นภาษาไทยล้วน การเติมคำไทยต่อท้ายคำถามอังกฤษยังไม่พอเพราะถ้อยคำอังกฤษ
    # กินสัดส่วนส่วนใหญ่ของเวกเตอร์ (ดูตัวเลขที่วัดไว้ใน query_expansion.thai_only_query)
    if not written_in_thai(message) and (thai_query := thai_only_query(message)):
        alt = _retrieve(db, connector, thai_query)
        stages.mark("retrieve_thai")
        alt_score = alt[0].score if alt else 0.0
        if alt_score > best_score:
            chunks, best_score, search_query = alt, alt_score, thai_query

    # --- 3. ตัดสินว่าจะตอบ ปฏิเสธ หรือบอกว่าไม่มีข้อมูล ---
    citations: list[ChatCitation] = []
    status: str
    # ข้อความสำเร็จรูปด้านล่างไม่ผ่านโมเดล จึงต้องเลือกภาษาเองจากคำถามของผู้ใช้
    thai = written_in_thai(message)
    out_of_scope = OUT_OF_SCOPE_REPLY if thai else OUT_OF_SCOPE_REPLY_EN
    not_found = NOT_FOUND_REPLY if thai else NOT_FOUND_REPLY_EN
    # ผู้ใช้เอ่ยชื่อหลักสูตรของคณะมาเอง คำถามจึงอยู่ในขอบเขตแน่นอน ไม่ว่าคะแนนค้นหา
    # จะต่ำแค่ไหน คะแนนต่ำในกรณีนี้แปลว่า "เอกสารไม่มีเรื่องที่ถาม" ไม่ใช่ "ถามนอกเรื่อง"
    # ซึ่งต้องตอบคนละแบบ — เจอจริงกับหลักสูตรสาธารณสุขศาสตร์ที่คลังมีแต่ข้อมูลจากหน้าเว็บ
    # ไม่มีรายวิชา ผู้ใช้ถามถึงวิชาบังคับแล้วถูกตอบว่าถามนอกเรื่อง
    names_program = _names_a_program(db, interpreted) or _names_a_program(db, search_query)
    # คำถามที่เอ่ยถึงหลายหลักสูตรใช้เกณฑ์เดียวกันทั้งด่านตรวจเอกสารและขั้นเขียนคำตอบ พร้อมสรุปหลักฐานรายด้านชุดเดียวกัน
    comparison = _compares_programmes(db, interpreted)
    evidence_note = describe_evidence(chunks) if comparison else ""
    # คำถามหลายหลักสูตร: "มีเรื่องที่ถามของทุกหลักสูตรไหม" ตัดสินจากหลักฐานด้วยโค้ดก่อน ผลเดิมทุกครั้ง ไม่ให้ด่านตรวจที่เป็นโมเดล
    # สุ่มผ่าน/ไม่ผ่านกับหลักฐานชุดเดียวกัน ส่วนที่โค้ดตัดสินไม่ได้จึงใช้ด่านตรวจที่เป็นโมเดลตามเดิม (ดู comparison_evidence)
    support = (
        comparison_support(interpreted, [s.matched_name for s in resolve_scopes(db, interpreted)], chunks)
        if comparison else None
    )
    if support is not None and (support_line := support.note_line()):
        evidence_note = f"{evidence_note}\n{support_line}" if evidence_note else support_line
    if best_score < OFF_TOPIC_THRESHOLD and not names_program:
        # ต่ำขนาดนี้คือไม่มีอะไรในคลังใกล้เคียงเลย ตัดจบโดยไม่ต้องเสียเวลาเรียก LLM
        reply_text, status = out_of_scope, "out_of_scope"
    # ช่วงก้ำกึ่ง: คะแนนแยกไม่ออกว่า "นอกเรื่อง" หรือ "ในเรื่องแต่เอกสารไม่ครอบคลุม"
    # จึงถามเรื่องหัวข้อเพิ่มอีกหนึ่งคำถาม เฉพาะในช่วงนี้เท่านั้น เพื่อไม่ให้คำถาม
    # ที่คะแนนสูงอยู่แล้ว (ซึ่งอยู่ในเรื่องแน่นอน) ต้องเสียเวลาเรียก LLM เพิ่ม
    elif (
        best_score < AMBIGUOUS_UNTIL
        and not names_program
        and not _is_about_scope(connector, interpreted)
    ):
        reply_text, status = out_of_scope, "out_of_scope"
    elif support is not None and support.decision == MISSING_PROGRAMME:
        # มีหลักสูตรที่ไม่มีเนื้อหาที่ใช้ได้เลย เปรียบเทียบไม่ได้แน่นอน
        reply_text, status = not_found, "not_found"
    elif not (support is not None and support.decision == SUPPORTED) and not _can_answer_from(
        connector, chunks, interpreted, comparison=comparison, note=evidence_note
    ):
        reply_text, status = not_found, "not_found"
    else:
        status = "answered"

    # ด่านตัดสินนี้รวมขั้นที่เรียกโมเดลไว้สองตัว (_is_about_scope และ _can_answer_from)
    stages.mark("decide")
    # ผลค้นรอบนี้มีชิ้นจากหน้าเว็บคณะหรือไม่ (เป็นจริงได้เฉพาะเมื่อ WEB_SOURCES=on)
    has_web = any(_is_web(c) for c in chunks)

    messages: list[LLMMessage] = []
    if status == "answered":
        reply_text = None
        system_prompt = f"{CHAT_SYSTEM_PROMPT}\n\n{CHAT_COMPARISON_RULES}" if comparison else CHAT_SYSTEM_PROMPT
        if has_web:
            system_prompt = f"{system_prompt}\n\n{CHAT_FACULTY_NEWS_NOTE}"
        messages = [LLMMessage(role="system", content=system_prompt)]
        for m in history:
            messages.append(LLMMessage(role=m.role, content=m.content))
        messages.append(
            # คำถามที่ตีความแล้วตัวเดียวกับที่ด่านตรวจใช้ ("สาขานี้" ถูกแทนด้วยชื่อสาขาแล้ว หรือคำถามที่เขียนใหม่)
            LLMMessage(role="user", content=build_chat_prompt(_with_note(evidence_note, _format_chunks(chunks)), interpreted))
        )
        citations = [
            ChatCitation(
                chunk_id=c.chunk_id,
                course_id=c.course_id,
                course_title=c.course_title,
                page_number=c.page_number,
                score=c.score,
            )
            # citations เป็นของเล่มเอกสารเท่านั้น (course_id บังคับ) ชิ้นจากหน้าเว็บไม่เข้ารายการนี้
            for c in chunks if not _is_web(c)
        ]

    return Prepared(
        session_id=session.id,
        status=status,
        search_query=search_query,
        best_score=round(best_score, 4),
        citations=citations,
        retrieved=tuple(chunks) if status == "answered" else (),
        canned=reply_text,
        messages=messages,
        # คำตอบที่อ้างอิงเอกสารห้ามตกไปใช้โมเดลสำรอง ดูเหตุผลใน _asks_for_a_number()
        allow_fallback=status != "answered",
        # คำตอบที่ผลค้นมีชิ้นจากหน้าเว็บไม่เก็บแคช ทุกสถานะ — หน้าเว็บเปลี่ยนได้ และที่มา
        # ชนิดเว็บต้องคัดจากชิ้นที่ค้นได้ของคำถามนั้นจริงทุกครั้ง ไม่อ่านกลับจากข้อความที่เก็บไว้
        cacheable=not history and not has_web,
        corpus_version=version,
        stages=stages,
        interpreted=interpreted,
        has_history=bool(history),
        connector=connector,
    )


def _evidence_filenames(db: Session, chunk_ids: list) -> dict:
    """ชื่อไฟล์เอกสารของชิ้นที่ถูกเลือกเป็นหลักฐาน (ดูชื่อจริงที่ผู้ใช้เปิดได้)"""
    if not chunk_ids:
        return {}
    rows = db.execute(
        text("""
            SELECT ch.id AS chunk_id, ch.document_id, d.original_filename AS file
              FROM course_chunks ch
              LEFT JOIN course_documents d ON d.id = ch.document_id
             WHERE ch.id = ANY(:ids)
        """),
        {"ids": [str(i) for i in chunk_ids]},
    ).mappings().all()
    return {str(r["chunk_id"]): r for r in rows}


# ข้อความที่ใช้เมื่อจับคู่คำตอบกับหน้าเอกสารไม่ได้ — บอกตรงๆ ว่ายังยืนยันไม่ได้
# **ห้ามเดาเลขหน้าหรือยกชื่อไฟล์ที่ไม่ได้รองรับคำตอบมาใส่** เพราะที่มาที่ชี้ผิดหน้า
# แย่กว่าไม่มีที่มา ผู้ใช้เปิดไปแล้วไม่เจอข้อความที่อ้าง
_NO_EVIDENCE_NOTE = (
    "หมายเหตุ: ระบบยังจับคู่คำตอบนี้กับหน้าเอกสารที่รองรับไม่ได้ จึงยังยืนยันคำตอบนี้"
    "กับเอกสารหลักสูตรไม่ได้ กรุณาตรวจกับเอกสารต้นฉบับก่อนนำไปใช้"
)


def _sources_from_line(reply: str) -> list[dict]:
    """อ่านบรรทัด "ที่มา: ไฟล์ หน้า N" กลับมาเป็นรายการที่มา (ใช้กับคำตอบที่หยิบจากแคช)"""
    out: list[dict] = []
    seen: set = set()
    for line in (reply or "").split("\n"):
        # รับทุกรูปของบรรทัดที่มา รวม "ที่มา (ตรวจแล้วรองรับบางส่วน)" และ
        # "หน้าที่ใกล้เคียงคำตอบ" · บรรทัดรายการข้อที่ยังยืนยันไม่ได้ไม่มีรูป ".pdf หน้า N" จึงไม่ติดมา
        if ".pdf" not in line:
            continue
        for fname, page in re.findall(r"([A-Za-z0-9_.-]+\.pdf) หน้า (\d+)", line):
            key = (fname, int(page))
            if key in seen:
                continue
            seen.add(key)
            out.append({"file": fname, "page_start": int(page), "page_end": int(page),
                        "course_title": None, "document_id": None, "answer_coverage": None})
    return out


def _page_texts(db: Session, pairs: list[tuple]) -> dict[tuple, str]:
    """
    ข้อความทั้งหน้าของ (เอกสาร, เลขหน้า) ที่คำตอบอ้างถึง

    ใช้เป็นหน่วยหลักฐานของชั้นตรวจข้ออ้าง — ขอบเขตต้องเท่ากับที่บรรทัดที่มาบอกผู้ใช้
    (ชื่อไฟล์ + เลขหน้า) ผู้ใช้จึงเปิดไปตรวจเองได้ตรงจุด · หนึ่งหน้ามีหลายชิ้นในคลัง
    จึงต่อทุกชิ้นของหน้านั้นเข้าด้วยกัน และ **ไม่** รวมข้ามหน้าหรือข้ามเอกสาร เพราะจะทำให้
    หลักฐานของเล่มหนึ่งไปยืนยันข้ออ้างของอีกเล่มได้
    """
    wanted = {(str(d), int(pg)) for d, pg in pairs if d and pg}
    if not wanted:
        return {}
    rows = db.execute(
        text("""
            SELECT document_id, page_number, string_agg(content, ' ' ORDER BY id) AS page_text
              FROM course_chunks
             WHERE document_id = ANY(:docs) AND page_number = ANY(:pages)
             GROUP BY document_id, page_number
        """),
        {"docs": [d for d, _ in wanted], "pages": sorted({pg for _, pg in wanted})},
    ).mappings().all()
    out = {}
    for r in rows:
        key = (str(r["document_id"]), int(r["page_number"]))
        if key in wanted:
            out[key] = r["page_text"] or ""
    return out


def _retrieved_page_units(db: Session, retrieved) -> list:
    """
    รวมชิ้นที่ค้นได้ให้เป็น "หนึ่งหน่วยต่อหนึ่งหน้า" พร้อมข้อความทั้งหน้า

    ใช้กับการเลือกที่มาของคำตอบแบบรายการ — บรรทัดที่มาบอกผู้ใช้เป็น "ไฟล์ + เลขหน้า"
    การวัดหลักฐานจึงควรใช้ขอบเขตเดียวกัน · วัดเมื่อ 15 ต.ค. 2569: รายชื่อแคลคูลัสทั้งสี่วิชา
    อยู่ในหน้า 142 ของ ma64.pdf แต่กระจายอยู่หลายชิ้นของหน้านั้น ชิ้นที่ค้นได้จึงไม่มีชิ้นใด
    ครอบครบทั้งสี่รายการเลย

    คืน [] เมื่ออ่านข้อความทั้งหน้าไม่ได้ ให้ผู้เรียกใช้ชิ้นเดิมตามปกติ
    """
    if not retrieved:
        return []
    files = _evidence_filenames(db, [c.chunk_id for c in retrieved])
    pairs, rep = [], {}
    for c in retrieved:
        row = files.get(str(c.chunk_id))
        doc = str(row["document_id"]) if row and row["document_id"] else None
        if not doc or c.page_number is None:
            continue
        key = (doc, int(c.page_number))
        pairs.append(key)
        # ชิ้นที่คะแนนการค้นสูงสุดของหน้านั้นเป็นตัวแทน (ใช้ chunk_id เดิมในการหาไฟล์/หน้า)
        if key not in rep or c.score > rep[key].score:
            rep[key] = c
    texts = _page_texts(db, pairs)
    units = []
    for key, c in rep.items():
        text_of_page = texts.get(key)
        if not text_of_page:
            return []
        units.append(c.model_copy(update={"content": text_of_page}))
    return units


def _drop_stray_kind(picked, web_ids: set[str]) -> tuple:
    """
    ตัดที่มาที่ติดมาเพราะคำซ้ำบังเอิญ เมื่อผลค้นมีทั้งเล่มเอกสารและหน้าเว็บ

    วัดจริง 1 ธ.ค. 2569: ถามข่าวรับสมัครนักกีฬา คำตอบมาจากข่าว (ครอบคลุม 0.43) แต่บรรทัดที่มา
    มี bio2568.pdf หน้า 159 (ครอบคลุม 0.06) ติดมาด้วย — ผู้อ่านจะเข้าใจว่าเล่มหลักสูตรพูดเรื่องนี้

    ชนิดของชิ้นที่ครอบคลุมคำตอบมากที่สุดคือชนิดหลัก ชิ้นอีกชนิดอยู่ต่อได้เมื่อครอบคลุม
    อย่างน้อยครึ่งหนึ่งของชิ้นนั้น · ฟังก์ชันนี้ตัดออกอย่างเดียว ไม่เติมและไม่สลับลำดับ
    """
    if not picked:
        return tuple(picked)
    top = max(picked, key=lambda s: s.coverage or 0)
    top_is_web = str(top.chunk_id) in web_ids
    floor = (top.coverage or 0) / 2
    return tuple(
        s for s in picked
        if (str(s.chunk_id) in web_ids) == top_is_web or (s.coverage or 0) >= floor
    )


def _web_sources(db: Session, retrieved, picked) -> tuple[list[dict], list[str]]:
    """
    ที่มาชนิดหน้าเว็บของคำตอบ — คืน (รายการที่มา, ข้อความของชิ้นนั้นไว้ให้ชั้นตรวจข้ออ้าง)

    ผู้เรียกส่ง `picked` มาเฉพาะชิ้นที่ (1) อยู่ในผลค้นของคำถามนี้ และ (2)
    answer_evidence.supporting() คัดว่ารองรับข้อความคำตอบ · ที่นี่ทำข้อ (3): URL ชื่อหน้า
    และวันที่ **อ่านจากแถวของ web.page_chunks ด้วยรหัสชิ้นเท่านั้น** ไม่อ่านจากข้อความที่
    AI เขียน และไม่ใช้ค่าที่ติดมากับผลค้น · หาแถวไม่เจอ = ไม่แสดงเป็นที่มา ไม่เดา
    """
    if not picked:
        return [], []
    try:
        # SAVEPOINT เหตุผลเดียวกับ vector_search.search_web_chunks
        with db.begin_nested():
            rows = db.execute(
                text("""
                    SELECT id, source_url, page_title, published_text, fetched_at
                      FROM web.page_chunks
                     WHERE id = ANY(:ids) AND is_active
                """),
                {"ids": [str(s.chunk_id) for s in picked]},
            ).mappings().all()
    except Exception:  # noqa: BLE001 — ที่มาเป็นของเสริม อ่านไม่ได้ต้องไม่พาคำตอบล้ม
        logger.warning("อ่านที่มาจาก web.page_chunks ไม่สำเร็จ", exc_info=True)
        return [], []
    by_id = {str(r["id"]): r for r in rows}
    content = {str(c.chunk_id): c.content for c in retrieved}
    sources: list[dict] = []
    units: list[str] = []
    seen: set = set()
    for s in picked:
        row = by_id.get(str(s.chunk_id))
        url = (row["source_url"] or "").strip() if row else ""
        if not url.startswith(web_chunks.FACULTY_URL_PREFIX):
            continue
        units.append((content.get(str(s.chunk_id)) or "") + " · " + (row["page_title"] or ""))
        if url in seen:
            continue
        seen.add(url)
        fetched = row["fetched_at"]
        sources.append({
            "type": "web",
            "url": url,
            "title": row["page_title"],
            "published_text": row["published_text"],
            "fetched_at": fetched.isoformat() if hasattr(fetched, "isoformat") else fetched,
            "answer_coverage": s.coverage,
            "document_id": None,
        })
    return sources, units


def _with_rag_sources(db: Session, p: "Prepared", reply: str) -> tuple[str, list[dict]]:
    """
    เติมบรรทัดที่มาให้คำตอบที่มาจากการค้นเอกสาร และคืนรายการที่มาแบบมีโครงสร้าง

    แยกสองเรื่องออกจากกันตามที่ตรวจพบเมื่อ 14 ต.ค. 2569
        citations  รายการที่การค้นหยิบมา 20-25 ชิ้น ไม่ใช่สิ่งที่รองรับคำตอบ
        sources    ชิ้นที่ข้อความคำตอบอ้างถึงจริง คัดด้วย answer_evidence.supporting()

    คำตอบจากฐานข้อมูลหลักสูตร (ด่านทางเร็ว) มี p.sources ของตัวเองและเติมบรรทัดที่มา
    ไว้ในข้อความแล้ว จึงไม่แตะ
    """
    if p.status != "answered" or not p.retrieved:
        # คำตอบที่หยิบมาจากแคชไม่มีชิ้นเอกสารอยู่แล้ว จึงคิดหลักฐานใหม่ไม่ได้
        # แต่ข้อความที่เก็บไว้มีบรรทัดที่มาอยู่ อ่านกลับมาเป็นช่อง sources ได้ เพื่อให้ผู้เรียก API
        # เห็นที่มาเหมือนกันทั้งคำตอบสดและคำตอบจากแคช (ไม่ต้องเพิ่มคอลัมน์ในตารางแคช)
        if not p.sources and p.citations:
            return reply, _sources_from_line(reply)
        return reply, list(p.sources)
    # คำตอบที่ไล่รายการวัดด้วย "รายการ" ไม่ใช่ความคล้ายของข้อความรวม และวัดที่ระดับ "หน้า"
    # เพราะหน้าหนึ่งถูกตัดเป็นหลายชิ้น รายชื่อทั้งชุดจึงอาจอยู่คนละชิ้นของหน้าเดียวกัน
    # (ดูเหตุผลเต็มใน answer_evidence.list_items — ข้อ r1-05 เมื่อ 15 ต.ค. 2569)
    items = list_items(reply)
    units = p.retrieved
    if len(items) >= 2 and (pages := _retrieved_page_units(db, p.retrieved)):
        # ชิ้นจากหน้าเว็บไม่มีเลขหน้า จึงไม่ถูกรวมเป็นหน่วยหน้า — คงไว้เป็นชิ้นเดิมให้คัดได้
        units = pages + [c for c in p.retrieved if _is_web(c)]
    # เพดานจำนวนหน้าในบรรทัดที่มา — ใช้ค่าเดียวกับขั้นเลือกหน้า บวกอีกหนึ่งหน้าสำหรับ
    # หน้าที่ถูกเติมเพราะยืนยันข้ออ้างที่ค้าง (ชั้น 2.5) เพื่อไม่ให้บรรทัดที่มายาวเกินอ่าน
    _MAX_EVIDENCE_PAGES = MAX_SOURCES + 1
    units_all = units
    picked = supporting(reply, units, p.search_query or "", items=items)
    # ชิ้นจากหน้าเว็บที่ถูกคัดแยกออกไปทำที่มาชนิดเว็บ (ดู _web_sources) ส่วนที่เหลือของฟังก์ชัน
    # ซึ่งผูกกับ "เล่ม + เลขหน้า" ทุกชั้น จึงเห็นเฉพาะชิ้นของเอกสารเหมือนเดิม
    web_sources: list[dict] = []
    web_units: list[str] = []
    if (web_ids := {str(c.chunk_id) for c in p.retrieved if _is_web(c)}):
        picked = _drop_stray_kind(picked, web_ids)
        web_sources, web_units = _web_sources(
            db, p.retrieved, [s for s in picked if str(s.chunk_id) in web_ids])
        picked = tuple(s for s in picked if str(s.chunk_id) not in web_ids)
    files = _evidence_filenames(db, [s.chunk_id for s in picked])
    sources: list[dict] = []
    seen: set = set()
    for s in picked:
        row = files.get(str(s.chunk_id))
        if row is None or not row["file"]:
            continue
        key = (row["file"], s.page_number)
        if key in seen:
            continue
        seen.add(key)
        sources.append({
            "file": row["file"],
            "page_start": s.page_number,
            "page_end": s.page_number,
            "course_title": s.course_title,
            "document_id": str(row["document_id"]) if row["document_id"] else None,
            # สัดส่วนของข้อความคำตอบที่หน้านี้ครอบได้ ไม่ใช่คะแนนการค้นและไม่ใช่ความมั่นใจว่าคำตอบถูก
            "answer_coverage": s.coverage,
        })
    if not sources and not web_sources:
        return f"{reply.rstrip()}\n\n{_NO_EVIDENCE_NOTE}", []

    # ---- ชั้นที่สอง: ตรวจข้ออ้างสำคัญกับข้อความของหน้าที่เลือกไว้ ----
    #
    # การเลือกหน้าข้างบนเป็นการเทียบความคล้ายของข้อความ (lexical) ซึ่งบอกได้แค่ว่า
    # "หน้านี้ควรเอามาตรวจ" ไม่ได้ยืนยันว่าคำตอบถูก · คำตอบที่ลอกย่อหน้ามาแล้วเปลี่ยน
    # เลขหน่วยกิตจะยังคล้ายต้นฉบับเกือบทั้งหมด ถ้าติดป้ายว่า "มีที่มารองรับ" ทันที
    # ผู้ใช้จะเห็นคำตอบผิดที่ดูน่าเชื่อถือกว่าเดิม — ดู services/answer_claims.py
    # หนึ่งสมาชิก = หนึ่งหน่วยหลักฐาน (เนื้อหาของหน้านั้น + ชื่อหลักสูตรของหน้านั้น)
    #
    # เดิมส่งเนื้อหากับชื่อหลักสูตรเป็นสองสมาชิกแยกกัน และชั้นตรวจรวมทุกสมาชิกเป็นก้อนเดียว
    # ผลคือเลขหน่วยกิตของเล่มหนึ่งกับปีในชื่อของอีกเล่มช่วยกันยืนยันข้ออ้างเดียวกันได้
    # ซึ่งเป็นการยืมหลักฐานข้ามหลักสูตร/ข้ามฉบับ (ข้อบกพร่องที่ตรวจพบในรอบ 14)
    # ตรวจกับ "ข้อความทั้งหน้า" ที่บรรทัดที่มาอ้างถึง ไม่ใช่เฉพาะชิ้นที่การค้นหยิบมา
    #
    # หนึ่งหน้าถูกตัดเป็นหลายชิ้น (วัดจริง: cs66_brief.pdf หน้า 1 มีสามชิ้น) ชิ้นที่ถูกเลือก
    # อาจไม่มีข้ออ้างที่อีกชิ้นของหน้าเดียวกันมี · เมื่อบรรทัดที่มาบอกผู้ใช้ว่า "หน้า 1"
    # การตรวจจึงต้องใช้ขอบเขตเดียวกับที่ผู้ใช้เปิดไปตรวจได้ ไม่งั้นจะรายงานว่า
    # "ยังยืนยันไม่ได้" ทั้งที่หน้านั้นเขียนไว้จริง
    pages = _page_texts(db, [(x["document_id"], x["page_start"]) for x in sources])
    page_texts: list[str] = []
    units = []
    for s, x in zip(picked, sources):
        page = pages.get((x["document_id"], x["page_start"]))
        if not page:
            page = getattr(next((c for c in p.retrieved if c.chunk_id == s.chunk_id), None), "content", "") or ""
        page_texts.append(page)
        units.append(page + " · " + (s.course_title or ""))
    verdict = verify_claims(reply, units + web_units)

    # ---- ชั้นที่ 2.5: ข้ออ้างที่ยังไม่มีหน้ารองรับ ลองหาหน้าที่รองรับจากผลการค้น ----
    #
    # ขั้นเลือกหน้าข้างบนเป็นการไล่เก็บความครอบคลุมของ "ข้อความคำตอบทั้งก้อน" (greedy
    # set cover) พอครอบถึงเกณฑ์แล้วมันหยุด · เงื่อนไขที่เป็นตัวเลขสั้น ๆ อย่าง
    # "ไม่น้อยกว่า 7 หน่วยกิต" กินสัดส่วนของข้อความน้อยมาก หน้าที่มีข้อความนั้นจึงไม่เคย
    # ชนะการไล่เก็บ แม้จะเป็นหน้าเดียวที่ยืนยันข้ออ้างนั้นได้
    #
    # วัดจริง 19 ต.ค. 2569: คำถามกลุ่มฝึกประสบการณ์/สหกิจ ได้คำตอบถูกต้องครบ แต่บรรทัด
    # ที่มาอ้าง cs66_brief.pdf หน้า 31 แล้วรายงานว่า "ยังยืนยันไม่ได้: ไม่น้อยกว่า 7
    # หน่วยกิต" ทั้งที่ cs66.pdf หน้า 19 เขียนไว้ตรงตัวและอยู่ในผลการค้นรอบนั้นด้วย
    #
    # เติมหน้าโดยดูว่า "หน้านั้นยืนยันข้ออ้างที่ยังค้างได้หรือไม่" ไม่ใช่ดูว่ามาจากเล่มไหน
    # — การจัดอันดับฉบับเต็มเหนือฉบับย่อจะแก้เคสนี้ได้ก็จริง แต่ผิดหลักเมื่อข้อเท็จจริง
    # อยู่ในฉบับย่อเล่มเดียว และยังไม่ช่วยกรณีข้ออ้างค้างภายในเล่มเดียวกัน
    #
    # **ไม่ปิดข้อความเตือน** ถ้าไม่มีหน้าใดในผลการค้นยืนยันข้ออ้างที่ค้างได้
    # บรรทัด "ยังยืนยันไม่ได้" ยังขึ้นตามเดิมทุกประการ
    if verdict.unsupported and len(sources) < _MAX_EVIDENCE_PAGES:
        shown = {(x["document_id"], x["page_start"]) for x in sources}
        want = {c.shown for c in verdict.unsupported}
        # ชิ้นที่ค้นมาไม่มี document_id ติดมาด้วย ต้องหาจากตารางก่อนจึงจะเทียบกับหน้าที่
        # แสดงอยู่แล้วได้ — ถ้าเทียบด้วยเลขหน้าอย่างเดียวจะชนกันข้ามเล่ม
        cand_files = _evidence_filenames(db, [c.chunk_id for c in units_all])
        keyed = []
        for c in units_all:
            row = cand_files.get(str(c.chunk_id))
            doc = str(row["document_id"]) if row and row["document_id"] else None
            if row is None or not row["file"] or c.page_number is None:
                continue
            key = (doc, int(c.page_number))
            if key not in shown:
                keyed.append((key, c, row))
        extra_texts = _page_texts(db, [k for k, _c, _r in keyed])
        for key, cand, row in keyed:
            if len(sources) >= _MAX_EVIDENCE_PAGES:
                break
            if key in shown:
                continue
            text_of_page = extra_texts.get(key) or getattr(cand, "content", "") or ""
            if not text_of_page:
                continue
            got = {c.shown for c in verify_claims(reply, [text_of_page]).checked if c.supported}
            if not (got & want):
                continue
            shown.add(key)
            # บันทึกไว้ให้ตรวจย้อนหลังได้ว่าหน้าไหนถูกเติมเพราะยืนยันข้ออ้างใด
            logger.info("เติมหน้าที่ยืนยันข้ออ้างที่ยังค้าง: %s หน้า %s -> %s",
                        row["file"], cand.page_number, sorted(got & want))
            sources.append({
                "file": row["file"],
                "page_start": cand.page_number,
                "page_end": cand.page_number,
                "course_title": cand.course_title,
                "document_id": str(row["document_id"]) if row["document_id"] else None,
                # หน้านี้ถูกเติมเพราะยืนยันข้ออ้างที่ค้าง ไม่ได้มาจากการไล่เก็บถ้อยคำ
                "answer_coverage": None,
            })
            page_texts.append(text_of_page)
            units.append(text_of_page + " · " + (cand.course_title or ""))
            want -= got
            if not want:
                break
        verdict = verify_claims(reply, units + web_units)

    # ---- ชั้นที่สาม: หน้าที่เนื้อหาไม่รองรับข้ออ้างใดเลย ไม่ใช่ที่มาของคำตอบนี้ ----
    #
    # การเลือกหน้าเป็นการเทียบถ้อยคำ หน้าที่ซ้ำแต่ชื่อหลักสูตรหรือคำเชื่อมจึงเข้ามาได้
    # (it66.pdf หน้า 137 เมื่อ 15 ต.ค. 2569 — หน้าผลสำรวจความเห็นอาจารย์ ถูกแสดงเป็น
    # ที่มาของคำตอบโครงสร้างหลักสูตร) · การที่คำตอบ "โดยรวม" มีหลักฐานแล้วไม่ได้ทำให้
    # ทุกหน้าที่ถูกเลือกใช้อ้างได้ จึงตรวจความเกี่ยวข้องของแต่ละหน้าแยกจากกัน
    #
    # เทียบด้วย **เนื้อหาหน้าเท่านั้น** ไม่ต่อชื่อหลักสูตร เพราะชื่อเล่มติดอยู่กับทุกหน้า
    # (ดูเหตุผลใน answer_claims.supported_by) และนับเฉพาะข้ออ้างที่เป็นสาระ ไม่นับปีหรือ
    # ระดับปริญญาซึ่งเขียนซ้ำแทบทุกหน้าของเล่ม (ดู answer_claims.CONTENT_CLAIMS)
    #
    # ตัดแล้วตรวจข้ออ้างใหม่กับชุดที่เหลือ เพื่อให้สถานะที่ผู้ใช้เห็นเป็นผลของหน้าที่แสดง
    # จริง ๆ ไม่ใช่ของหน้าที่ถูกตัดออกไปแล้ว
    own = supported_by_claims(reply, page_texts)
    keep = [i for i, got in enumerate(own)
            if any(c.kind in CONTENT_CLAIMS for c in got)]
    if verdict.checked and keep and len(keep) < len(sources):
        sources = [sources[i] for i in keep]
        units = [units[i] for i in keep]
        verdict = verify_claims(reply, units + web_units)

    cite = "; ".join([
        *(f"{x['file']} หน้า {x['page_start']}" if x["page_start"] else x["file"] for x in sources),
        *(f"{w['title']} (เว็บไซต์คณะ)" for w in web_sources),
    ])
    unverified = "; ".join(c.shown for c in verdict.unsupported)
    if verdict.status in ("รองรับครบ", "ไม่มีข้ออ้างที่ตรวจได้"):
        line = f"ที่มา: {cite}"
    elif verdict.status == "รองรับบางส่วน":
        line = (f"ที่มา (ตรวจแล้วรองรับบางส่วน): {cite}"
                f"\nยังยืนยันไม่ได้จากหน้าที่อ้าง: {unverified}")
    else:
        # หน้าที่เลือกมาใกล้เคียงคำตอบ แต่ข้ออ้างที่ตรวจได้ไม่มีข้อใดตรงเลย
        # จึงห้ามเรียกว่า "ที่มา" ของคำตอบนี้
        line = (f"หน้าที่ใกล้เคียงคำตอบ (ยังยืนยันคำตอบไม่ได้): {cite}"
                f"\nยังยืนยันไม่ได้จากหน้าที่อ้าง: {unverified}")
    for x in sources:
        x["claim_status"] = verdict.status
        x["unverified_claims"] = [c.shown for c in verdict.unsupported]
    return f"{reply.rstrip()}\n\n{line}", sources + web_sources


def answer_question(
    db: Session,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None,
    message: str,
    prior: list[PriorTurn] | None = None,
) -> ChatReply:
    """ตอบแบบรอจนเขียนเสร็จแล้วส่งทีเดียว — ใช้โดยชุดประเมินและผู้เรียกที่ไม่ต้องการสตรีม"""
    outer = _Stages()
    # เพดานเวลารวมของคำขอ ครอบทุกขั้นที่ใช้โมเดล (เขียนคำถามใหม่ ด่านตรวจเอกสาร
    # ขั้นเขียนคำตอบ) รวมการลองซ้ำ การพักรอ และการไล่โมเดลสำรอง
    budget = start_budget()
    # ทุกขั้นล้มได้ (โมเดลล่ม หรือคำขอเกินเพดานเวลา) และคำขอที่ล้มคือคำขอที่อยากรู้เวลา
    # มากที่สุด จึงต้องพิมพ์บรรทัด timing ใน finally ไม่ใช่หลังทุกอย่างสำเร็จ
    p: Prepared | None = None
    outcome = "ok"
    rag_sources: list[dict] = []
    # โมเดลที่ถูกสั่งให้เขียนคำตอบนี้ — None เมื่อคำตอบนี้ไม่ได้เรียกโมเดลเลย
    answer_model: str | None = None
    try:
        p = _with_structured(prepare_answer(db, user_id, session_id, message, prior), message)
        outer.mark("prepare")
        if p.canned is not None:
            reply_text = p.canned
        else:
            # temperature ต่ำเพื่อลดการแต่งเติม — งานนี้ต้องการความตรงกับเอกสาร
            # มากกว่าความหลากหลายของสำนวน
            # ตัวเดียวกับที่ขั้นก่อนหน้าใช้ ไม่ขอใหม่ (ดู Prepared.connector)
            connector = p.connector or get_llm_connector()
            answer_model = answer_model_label(connector)
            reply_text = connector.chat(
                p.messages,
                temperature=0.1,
                num_predict=connector.answer_token_cap,
                **no_fallback_kwargs(connector, p.allow_fallback),
            ).strip()
        outer.mark("write_answer")

        # เติมที่มาที่รองรับคำตอบก่อนเก็บ/เข้าแคช เพื่อให้คำตอบที่หยิบจากแคชมีที่มาเหมือนกัน
        reply_text, rag_sources = _with_rag_sources(db, p, reply_text)

        _persist(db, p.session_id, message, reply_text)
        if p.cacheable:
            cache_store(
                db, message, p.corpus_version, p.status, reply_text,
                [c.model_dump(mode="json") for c in p.citations],
                rag_sources,
            )
        outer.mark("persist")
    except BaseException as exc:  # noqa: BLE001 — บันทึกเวลาแล้วโยนต่อตามเดิม
        outcome = f"ล้ม:{type(exc).__name__}"
        raise
    finally:
        reset_budget(budget)
        _log_timing("/chat", outer, p, message, outcome)
    # บันทึกผลของคำตอบจากข้อมูลที่มีโครงสร้าง ทำงานหลังได้คำตอบแล้วใน thread แยก ไม่เปลี่ยนคำตอบนี้
    # STRUCTURED_ANSWERS=off (ค่าตั้งต้น) ไม่ทำอะไรเลย ดู services/structured_shadow.py
    shadow_submit(question=message, interpreted=p.interpreted, has_history=p.has_history,
                  served_status=p.status, served_reply=reply_text, served_source=p.served_source)

    return ChatReply(
        session_id=p.session_id,
        reply=reply_text,
        search_query=p.search_query,
        top_score=p.best_score,
        status=p.status,
        in_scope=p.status in ("answered", "not_found"),
        citations=p.citations,
        # ที่มาของคำตอบจากฐานข้อมูลหลักสูตร ซึ่งไม่ได้มาจากการค้นเอกสารจึงไม่มี citations
        # ให้บอกที่มา — ก่อนหน้านี้ /chat ไม่ได้ส่งสองช่องนี้ออกมาเลย ทั้งที่ /chat/stream
        # ส่งอยู่แล้วใน meta ผู้ที่เรียก /chat จึงมองไม่เห็นว่าคำตอบอ้างอิงเอกสารใดหน้าใด
        source=p.source,
        # คำตอบจากฐานหลักสูตรใช้ p.sources เดิม · คำตอบจากการค้นเอกสารใช้ชิ้นที่รองรับคำตอบจริง
        sources=rag_sources,
        answer_model=answer_model,
    )


def stream_answer(
    db: Session,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None,
    message: str,
    prior: list[PriorTurn] | None = None,
    connector=None,
    budget_s: float | None = None,
) -> Iterator[str]:
    """
    ตอบแบบทยอยส่ง — ตัวนี้ทำหน้าที่เดียวคือคุมเพดานเวลาให้ครอบทุก step ของการสตรีม

    ทำไมต้องแยกเป็นสองชั้น
    --------------------
    Starlette ปั๊ม generator แบบ sync ทีละ step ผ่าน threadpool และ **แต่ละ step
    ได้บริบท (Context) สำเนาใหม่ของคำขอ** ไม่ใช่บริบทเดียวกันทั้งก้อน ผลคือ
    ค่าที่ตั้งใน ContextVar ตอน step แรกหายไปใน step ถัดไป เพดานเวลาจึงไม่ถูก
    บังคับตลอดการอ่านสตรีมจากโมเดล ซึ่งเป็นช่วงที่กินเวลาที่สุด และ token ของ
    ContextVar จาก step แรกก็ reset ใน step หลังไม่ได้ (ValueError)

    เจอจากการรันชุดทดสอบผ่าน /chat-web จริงเมื่อ 14 ต.ค. 2569: ทุกคำขอตอบเนื้อหา
    ถูกต้องแล้วต่อท้ายด้วย "ระบบตอบไม่ได้ในขณะนี้" เพราะ generator ล้มหลังส่ง
    คำตอบเสร็จ — ล้มทั้ง 19/19 คำขอ ชุดทดสอบระดับฟังก์ชันมองไม่เห็นเพราะเรียก
    prepare_answer ตรงๆ และตัวที่เลียน generator ก็รันในบริบทเดียว

    จึงเก็บ "เวลาสิ้นสุด" เป็นตัวเลขไว้ที่นี่ แล้วตั้งซ้ำก่อนทุก step ของตัวใน
    เวลาสิ้นสุดไม่ขยับเพราะเป็นค่าสัมบูรณ์ ตั้งกี่ครั้งก็ได้ผลเท่ากัน
    """
    # ตั้งครั้งแรกเพื่อให้ได้เวลาสิ้นสุด แล้วใช้ค่าเดิมนี้ตั้งซ้ำทุก step
    # budget_s มาจากตัวเลือกของผู้ใช้ · None = ค่าตั้งต้นของระบบ
    # โมเดลในเครื่องต้องได้เพดานของตัวเอง ไม่งั้นไม่มีวันตอบทัน (ดู ai_settings.PUBLIC_CHOICES)
    deadline = start_budget(budget_s)
    inner = _stream_answer_events(db, user_id, session_id, message, prior, connector)
    try:
        while True:
            apply_budget(deadline)
            try:
                event = next(inner)
            except StopIteration:
                return
            yield event
    finally:
        # ปิดตัวในก่อน เพื่อให้ finally ของมัน (บันทึกเวลา) ทำงานแม้ผู้ใช้ปิดหน้าเว็บกลางคัน
        inner.close()
        reset_budget()


def _stream_answer_events(
    db: Session,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None,
    message: str,
    prior: list[PriorTurn] | None = None,
    connector=None,
) -> Iterator[str]:
    """
    เนื้องานจริงของการสตรีม — ไม่แตะเพดานเวลา ตัวเรียก (stream_answer) ดูแลให้

    ลำดับเหตุการณ์: meta (หนึ่งครั้ง) -> token (หลายครั้ง) -> done

    ลำดับเหตุการณ์: meta (หนึ่งครั้ง) -> token (หลายครั้ง) -> done
    ฝั่งหน้าเว็บใช้ meta ตั้งค่าสถานะกับรายการอ้างอิงได้ทันทีก่อนตัวอักษรแรกมาถึง

    การบันทึกบทสนทนาต้องเปิด session ฐานข้อมูลใหม่ ไม่ใช้ตัวที่รับเข้ามา เพราะ
    FastAPI ปิด session ของ dependency ทิ้งตั้งแต่ตอนที่ route คืนค่า ซึ่งเกิดก่อน
    generator นี้ทำงานจบ ถ้าใช้ตัวเดิมจะได้ error เรื่อง session ถูกปิดไปแล้ว
    """
    outer = _Stages()
    # ขั้นเตรียมคำตอบล้มได้เอง (โมเดลล่ม เพดานเวลาหมด ฐานข้อมูลสะดุด) และคำขอที่ล้ม
    # ตรงนี้คือคำขอที่อยากรู้เวลามากที่สุด เพราะมันคือคำขอที่ผู้ใช้รอนานที่สุด
    #
    # เดิมบล็อก try/finally ที่บันทึกเวลาเริ่มหลังขั้นนี้ คำขอที่ล้มระหว่างเตรียมคำตอบ
    # จึงไม่มีบรรทัด timing เลย — ตรวจทางตอบเร็ว 14 ต.ค. 2569 พบ 7 ข้อจาก 22 ข้อ
    # ที่หายไปทั้งหมดแบบนี้ ทำให้หาสาเหตุความช้าจาก log ไม่ได้
    p: Prepared | None = None
    try:
        p = _with_structured(
            prepare_answer(db, user_id, session_id, message, prior, connector), message)
    except BaseException as exc:  # noqa: BLE001 — บันทึกเวลาแล้วโยนต่อตามเดิม
        _log_timing("/chat-web", outer, p, message, f"ล้มตอนเตรียม:{type(exc).__name__}")
        raise
    outer.mark("prepare")
    yield _sse(
        "meta",
        {
            "session_id": str(p.session_id),
            "status": p.status,
            "search_query": p.search_query,
            "top_score": p.best_score,
            "in_scope": p.status in ("answered", "not_found"),
            "citations": [c.model_dump(mode="json") for c in p.citations],
            # ที่มาของคำตอบจากฐานข้อมูลหลักสูตร (None สำหรับคำตอบอื่น) — เป็นคีย์ที่เพิ่มเข้ามา
            # ผู้อ่านเดิมที่ไม่รู้จักคีย์นี้ทำงานได้เหมือนเดิมทุกประการ
            "source": p.source,
            # ครบทุกฉบับที่คำตอบอ้างถึง ต่างจาก source ที่มีค่าเฉพาะคำตอบฉบับเดียว
            "sources": p.sources,
        },
    )

    # เหตุผลเดียวกับใน answer_question — ขั้นเขียนคำตอบล้มได้ ต้องบันทึกเวลาเสมอ
    outcome = "ok"
    # โมเดลที่ถูกสั่งให้เขียน — ออกไปกับเหตุการณ์ done เพราะ meta ส่งก่อนจะรู้ว่าใช้อะไร
    answer_model: str | None = None
    try:
        if p.canned is not None:
            yield _sse("token", {"t": p.canned})
            reply_text = p.canned
        else:
            parts: list[str] = []
            # ตัวเดียวกับที่ขั้นก่อนหน้าใช้ ไม่ขอใหม่ (ดู Prepared.connector)
            connector = p.connector or get_llm_connector()
            answer_model = answer_model_label(connector)
            for chunk in connector.chat_stream(
                p.messages,
                temperature=0.1,
                num_predict=connector.answer_token_cap,
                **no_fallback_kwargs(connector, p.allow_fallback),
            ):
                parts.append(chunk)
                yield _sse("token", {"t": chunk})
            reply_text = "".join(parts).strip()
        outer.mark("write_answer")

        with SessionLocal() as fresh:
            # คัดที่มาที่รองรับคำตอบ แล้วส่งส่วนที่เติมเป็น token ก้อนสุดท้าย
            # ทำหลังโมเดลเขียนจบ เพราะต้องรู้ข้อความคำตอบทั้งหมดก่อนจึงรู้ว่าหน้าไหนรองรับ
            # header ส่งไม่ได้แล้วเพราะ header ออกไปกับไบต์แรก จึงส่งเป็นเหตุการณ์ sources แทน
            augmented, rag_sources = _with_rag_sources(fresh, p, reply_text)
            if augmented != reply_text:
                yield _sse("token", {"t": augmented[len(reply_text.rstrip()):]})
                reply_text = augmented
            if rag_sources:
                yield _sse("sources", {"sources": rag_sources})
            _persist(fresh, p.session_id, message, reply_text)
            if p.cacheable:
                cache_store(
                    fresh, message, p.corpus_version, p.status, reply_text,
                    [c.model_dump(mode="json") for c in p.citations],
                    rag_sources,
                )
        outer.mark("persist")
    except BaseException as exc:  # noqa: BLE001 — บันทึกเวลาแล้วโยนต่อตามเดิม
        outcome = f"ล้ม:{type(exc).__name__}"
        raise
    finally:
        _log_timing("/chat-web", outer, p, message, outcome)
    # ดูหมายเหตุเดียวกันใน answer_question — ส่งหลังตัวอักษรสุดท้ายถึงผู้ใช้แล้ว ไม่หน่วงหรือเปลี่ยนคำตอบ
    shadow_submit(question=message, interpreted=p.interpreted, has_history=p.has_history,
                  served_status=p.status, served_reply=reply_text, served_source=p.served_source)
    yield _sse("done", {"answer_model": answer_model})


def _sse(event: str, data: dict) -> str:
    # ต้องแปลงเป็น JSON เสมอ เพราะรูปแบบ SSE ใช้ขึ้นบรรทัดใหม่เป็นตัวจบเหตุการณ์
    # ข้อความภาษาไทยที่มีการขึ้นบรรทัดใหม่จึงทำให้ผู้รับตีความผิดถ้าส่งดิบๆ
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
