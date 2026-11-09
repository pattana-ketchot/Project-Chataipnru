"""
จับคู่นักเรียนกับสาขาที่เหมาะสม จากคำตอบแบบสอบถาม (/match)

ต่างจาก services/rag.py อย่างไร
------------------------------
`/recommend` เดิมทำงานแบบ "ค้นก่อน แล้วให้โมเดลเลือกจากที่ค้นเจอ" ซึ่งถูกต้องสำหรับ
การถาม-ตอบ แต่ผิดหลักการสำหรับการจับคู่สาขา และวัดได้ว่าให้ผลผิดจริง

ทดสอบด้วยโปรไฟล์ "สายวิทย์-คณิต ชอบเขียนโค้ด สนใจเทคโนโลยีและคอมพิวเตอร์" ผลที่ได้คือ
เทคโนโลยีผลิตภัณฑ์ชีวภาพ 65% เพียงหลักสูตรเดียว โดยวิทยาการคอมพิวเตอร์ไม่ติดอันดับเลย
สาเหตุคือค้น 12 ชิ้นจาก 7,301 ชิ้นทั้งคลัง หลักสูตรที่ไม่มีชิ้นใดติดมาจึงไม่มีทางถูกแนะนำ
แม้จะเหมาะที่สุด และเมื่อ 12 ชิ้นนั้นมาจากไม่กี่เล่ม พอตัดตัวซ้ำออกจึงเหลือหลักสูตรเดียว

วิธีที่ใช้แทน
------------
คลังมีเพียง 18 หลักสูตร จึง **ให้คะแนนทุกหลักสูตร** แทนการค้นแล้วเลือก ทุกหลักสูตรได้รับ
การพิจารณาเท่ากันเสมอ ไม่มีใครตกรอบเพราะไม่ติดการค้นหา

คะแนนของหลักสูตร = ค่าเฉลี่ยความใกล้เคียงของเนื้อหาที่ตรงที่สุด k ชิ้นในเล่มนั้น

ใช้ค่าเฉลี่ยของ k ชิ้น ไม่ใช่ชิ้นที่ดีที่สุดชิ้นเดียว เพราะชิ้นเดียวอาจตรงโดยบังเอิญ เช่น
เอกสารเทคโนโลยีชีวภาพเอ่ยคำว่า "การเขียนโปรแกรม" อยู่ย่อหน้าเดียว การเฉลี่ยหลายชิ้น
ต้องการให้ทั้งเล่มเกี่ยวข้องจริงจึงจะได้คะแนนสูง และไม่ใช้ค่าเฉลี่ยทั้งเล่มเพราะเอกสาร
มคอ.2 มีภาคผนวก บันทึกการประชุม และแบบประเมินความพึงพอใจปนอยู่มาก ซึ่งจะกดคะแนน
ของทุกหลักสูตรลงเท่าๆ กันจนแยกไม่ออก

ตัวเลขที่ส่งออกไปคำนวณจากเวกเตอร์จริงและทำซ้ำได้ ไม่ใช่ตัวเลขที่โมเดลคิดขึ้นเอง —
ต่างจาก `/recommend` เดิมที่ค่า score มาจากคำตอบของโมเดลโดยตรง

ผลวัดล่าสุด (eval/match_eval.py, 24 โปรไฟล์ที่กำหนดคำตอบไว้ล่วงหน้า)
-----------------------------------------------------------------
    อันดับ 1 ถูกต้อง   17/24
    ติด 3 อันดับแรก    23/24

ชุดทดสอบมีโปรไฟล์ควบคุมอีกหนึ่งชุดที่จงใจตอบกว้างว่า "ยังไม่รู้ว่าชอบอะไร" ซึ่งไม่มี
คำตอบถูกและไม่นับคะแนน โปรไฟล์นั้นได้อันดับ 1 ที่ 24% เทียบกับ 55-72% ของโปรไฟล์
ที่ชัดเจน ยืนยันว่าเปอร์เซ็นต์สะท้อนความมั่นใจจริง ไม่ใช่ตัวเลขที่สูงตลอดเวลา

สิ่งที่ลองแล้วไม่ได้ผล
--------------------
หลักสูตร "เทคโนโลยีผลิตภัณฑ์ชีวภาพกับการประกอบธุรกิจ" (พ.ศ. 2568) ใช้ถ้อยคำกว้าง
ครอบทั้งสุขภาพ อาหาร สิ่งแวดล้อม และธุรกิจ จึงใกล้เคียงกับเกือบทุกโปรไฟล์และขึ้นเป็น
อันดับ 1 ใน 4 จาก 7 เคสที่ตอบผิด

ลองแก้โดยหา "คะแนนที่แต่ละหลักสูตรได้จากโปรไฟล์ที่ไม่ชี้ไปทางไหนเลย" แล้วหักออกจาก
คะแนนของทุกโปรไฟล์ เพื่อให้เหลือเฉพาะความใกล้เคียงที่มากกว่าปกติ

    ก่อนหัก   17/24 อันดับ 1   23/24 ติด 3 อันดับแรก
    หลังหัก   14/24 อันดับ 1   22/24 ติด 3 อันดับแรก

แย่ลงทั้งสองตัวชี้วัด เพราะไปลงโทษหลักสูตรที่กว้างโดยธรรมชาติและถูกต้องด้วย เช่น
วิทยาการคอมพิวเตอร์และเทคโนโลยีสารสนเทศ จึงถอยกลับ บันทึกไว้เพื่อไม่ให้ใครลองซ้ำ
โดยคิดว่ายังไม่มีใครลอง
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.course_scope import _distinctive_name
from app.services.offered import is_offered
from app.services.program_edition import (
    EditionScope,
    edition_note,
    recommendation_scope,
    verified_edition_enabled,
)
from app.services.llm_client import get_llm_connector

from llm.connector import ChatMessage as LLMMessage, LLMConnectionError  # noqa: E402

from app.services.answer_claims import verify as verify_claims  # noqa: E402
from app.services.answer_evidence import quote_is_supported  # noqa: E402
from llm.prompts import (  # noqa: E402
    MATCH_RATIONALE_SYSTEM_PROMPT,
    NO_EVIDENCE_MARKER,
    build_match_rationale_prompt,
)

logger = logging.getLogger("course_advisor")

# จำนวนเนื้อหาต่อหลักสูตรที่นำมาเฉลี่ยเป็นคะแนน
CHUNKS_PER_COURSE = 5

# ช่วงความใกล้เคียงที่ใช้แปลงเป็นเปอร์เซ็นต์สำหรับแสดงผล
#
# ค่า cosine similarity ของงานนี้อยู่ราว 0.35–0.75 การเอาไปคูณร้อยตรงๆ จะได้ตัวเลข
# ที่ดูต่ำผิดความจริง (หลักสูตรที่เหมาะที่สุดได้ 62% เหมือนสอบตก) จึงยืดช่วงนี้ให้เต็ม
# 0–100 ด้วยสูตรคงที่ ไม่ใช่การเทียบกันเองในแต่ละครั้ง
#
# เลือกสูตรคงที่เพราะถ้าเทียบกันเองภายในผลลัพธ์ อันดับหนึ่งจะได้ 100% เสมอแม้โปรไฟล์
# นั้นจะไม่เข้ากับหลักสูตรใดเลย ซึ่งหลอกผู้ใช้ยิ่งกว่า
#
# ค่าดิบยังส่งออกไปในฟิลด์ score ด้วยเสมอ ผู้ตรวจสอบจึงย้อนดูได้ว่าเปอร์เซ็นต์มาจากอะไร
_PCT_FLOOR, _PCT_CEILING = 0.35, 0.72

MAX_RESULTS = 5

# ช่องว่างขั้นต่ำ (จุดเปอร์เซ็นต์) ระหว่างอันดับ 1 กับ 3 ที่ถือว่าเชื่ออันดับ 1 ได้
# ที่มาของตัวเลขอยู่ในหมายเหตุของ confidence_of()
_CONFIDENCE_GAP = 10

# น้ำหนักของความใกล้เคียงกับ "ชื่อหลักสูตร" เทียบกับความใกล้เคียงของเนื้อหา
# เหตุผลที่ต้องมีอยู่ในหมายเหตุของ match_programs()
_TITLE_WEIGHT = 0.5

# เงื่อนไข SQL คัดเฉพาะหลักสูตรที่ผู้ใช้ระบบนี้สมัครได้จริง
#
# ผู้ใช้คือนักเรียนที่กำลังเลือกที่เรียนต่อระดับปริญญาตรี แต่คลังเอกสารมีหลักสูตร
# ปริญญาโทและปริญญาเอกของคณะรวมอยู่ด้วย ถ้าไม่กันออก ระบบจะเสนอหลักสูตรปริญญาเอก
# ให้เด็ก ม.6 ได้ ซึ่งเป็นคำแนะนำที่ผิดจนใช้ไม่ได้ ไม่ใช่แค่ไม่ตรงใจ
#
# คัดจากชื่อหลักสูตรแทนการเพิ่มคอลัมน์ เพราะระดับปริญญาอยู่ในชื่อเสมอตามระเบียบการ
# ตั้งชื่อหลักสูตรของ สกอ. ("...มหาบัณฑิต" = โท, "...ดุษฎีบัณฑิต" = เอก) เอกสารที่
# เพิ่มเข้ามาทีหลังจึงถูกคัดถูกต้องเองโดยไม่ต้องไปตั้งค่าอะไรเพิ่ม
#
# หมายเหตุ: กันออกจาก "การจับคู่" เท่านั้น ถามตรงๆ ในแชทว่าคณะมีปริญญาโทอะไรบ้าง
# ยังตอบได้ตามปกติ เพราะการค้นเอกสารตอนแชทไม่ได้ใช้เงื่อนไขนี้
_UNDERGRAD_ONLY = "c.is_active AND c.title NOT LIKE '%มหาบัณฑิต%' AND c.title NOT LIKE '%ดุษฎีบัณฑิต%'"

# เวกเตอร์ของชื่อหลักสูตรทุกเล่มที่ใช้จับคู่ได้ คำนวณครั้งเดียวต่อโปรเซส
_TITLE_CACHE: dict[uuid.UUID, list[float]] | None = None


@dataclass
class ProgramMatch:
    course_id: uuid.UUID
    title: str
    score: float          # ความใกล้เคียงดิบ 0-1 คำนวณจากเวกเตอร์
    match_percent: int    # ค่าเดียวกันที่แปลงเป็นเปอร์เซ็นต์เพื่อแสดงผล
    rationale: str
    evidence_chunk_ids: list[uuid.UUID]
    # ที่มาของคะแนนใบนี้ — ค่าที่ "คำนวณจริง" ทั้งหมด ไม่มีตัวเลขใดที่โมเดลเป็นคนให้
    #
    # เปิดออกมาเพื่อให้หน้าเว็บอธิบายได้ว่าเปอร์เซ็นต์มาจากไหน · ไม่มีการคำนวณใหม่
    # ไม่มีการเรียกโมเดลเพิ่ม และสูตรกับอันดับไม่เปลี่ยนแม้แต่ค่าเดียว
    breakdown: dict = field(default_factory=dict)
    # หน้าเอกสารที่ถูกใช้เป็นหลักฐานของ **หลักสูตรใบนี้เท่านั้น**
    # ชิ้นหลักฐานถูกแบ่งตาม course_id มาตั้งแต่ชั้น SQL จึงข้ามสาขาหรือข้ามฉบับไม่ได้
    evidence: list[dict] = field(default_factory=list)


def build_profile_text(answers: dict) -> str:
    """
    ประกอบคำตอบทั้งหมดเป็นข้อความเดียว — ใช้แสดงผลและใช้เขียนเหตุผล

    เขียนเป็นประโยคที่มีคำบอกหัวข้อกำกับ ไม่ใช่การต่อคำด้วยจุลภาคเฉยๆ เพราะโมเดล
    embedding จับความหมายจากบริบท คำว่า "อาหาร" ลอยๆ ต่างจาก "สนใจด้านอาหาร"
    ในแง่ของเวกเตอร์ที่ได้
    """
    parts: list[str] = []
    if v := answers.get("study_track"):
        parts.append(f"เรียนสาย{v}")
    parts.extend(_topic_parts(answers))
    if v := answers.get("career_goal"):
        parts.append("เป้าหมายอาชีพคือ " + ", ".join(v) if isinstance(v, list) else f"เป้าหมายอาชีพคือ {v}")
    if v := answers.get("work_environment"):
        parts.append("อยากทำงานแบบ " + ", ".join(v))
    return " ".join(parts)


# คำขอให้เลือกสาขาที่นำหน้าความสนใจในข้อความแชท เช่น "สาขาไหนเหมาะกับคน..."
_REQUEST_PREFIX = re.compile(r"^(?:สาขา|หลักสูตร)(?:ไหน|อะไร|ใด)\s*เหมาะกับ(?:คนที่|คน|ผู้ที่)?\s*")


def _interest_of(text: str) -> str:
    """
    ตัดคำขอให้เลือกสาขาออก เหลือเฉพาะความสนใจ — ใช้ทั้งตอนจัดอันดับและตอนเขียนเหตุผล

    เดิมตัดเฉพาะตอนจัดอันดับ แล้ว "ตั้งใจ" เก็บข้อความเดิมทั้งประโยคไว้ให้ขั้นเขียนเหตุผล พรอมต์
    ขั้นนั้นจึงบอกโมเดลว่า "นักเรียนตอบแบบสอบถามไว้ว่า: สาขาไหนเหมาะกับคนชอบทำงานกับคอมพิวเตอร์"
    คำตอบของนักเรียนกลายเป็นคำถาม บางรอบโมเดลจึงสรุปว่าไม่มีความสนใจให้เชื่อมโยง แล้วตีทุกสาขา
    ว่าไม่มีหลักฐาน ผู้ใช้จริงได้คำตอบว่าไม่พบสาขาที่ตรง ทั้งที่อันดับและหลักฐานถูกต้องครบ

    วัดโดยตรึงอันดับและหลักฐานไว้ แล้วเรียกขั้นเขียนเหตุผลที่ temperature 0 สลับกัน 30 รอบ
        ส่งข้อความทั้งประโยค     ปฏิเสธทุกสาขา 6/30
        ส่งเฉพาะความสนใจ        ปฏิเสธทุกสาขา 0/30

    ก่อนเจอต้นเหตุนี้ลอง temperature 0 และการขอคำตัดสินซ้ำเมื่อถูกปฏิเสธทุกสาขาแล้ว ทั้งสองอย่าง
    ลดอาการได้ไม่หมด ยังเกิด 1/20 และ 2/40 รอบผ่านหน้าเว็บจริง เพราะแก้แค่ปลายเหตุ

    ถ้าข้อความทั้งหมดเป็นคำขอล้วน ไม่มีความสนใจเหลือ ให้คืนข้อความเดิม ไม่คืนค่าว่าง
    """
    stripped = _REQUEST_PREFIX.sub("", text.strip()).strip()
    return stripped or text.strip()


def _topic_parts(answers: dict) -> list[str]:
    parts: list[str] = []
    if v := answers.get("favorite_subjects"):
        parts.append("ชอบวิชา " + ", ".join(v))
    if v := answers.get("interests"):
        parts.append("สนใจด้าน " + ", ".join(v))
    if v := answers.get("aptitudes"):
        parts.append("ถนัด " + ", ".join(v))
    if v := answers.get("extra"):
        parts.append(_interest_of(v) if isinstance(v, str) else v)
    return parts


def build_match_query(answers: dict) -> str:
    """
    ข้อความที่ใช้แปลงเป็นเวกเตอร์จริง — ตัดคำตอบที่ไม่บอกว่าสนใจ "เรื่องอะไร" ออก

    เป้าหมายอาชีพ สภาพแวดล้อมการทำงาน และสายการเรียน เป็นคำที่เข้าได้กับแทบทุก
    หลักสูตร ("ทำงานเป็นทีม" "ทำงานเพื่อสังคม" "สายวิทย์-คณิต") การใส่รวมไปด้วยจึง
    เจือจางสัญญาณที่แยกแยะได้จริงจนอันดับเพี้ยน

    วัดกับโปรไฟล์ที่ระบุว่า "สนใจการนวดและการใช้สมุนไพรรักษาโรค"
        ใส่ทุกช่อง      การแพทย์แผนไทยประยุกต์ ไม่ติดแม้แต่ 9 อันดับแรก
        ตัดสองช่องออก   ขึ้นมาติด 3 อันดับแรก

    แต่ **ไม่ตัดเป้าหมายอาชีพ** แม้จะดูเป็นคำกลางๆ เพราะบางคำตอบชี้เฉพาะเจาะจงมาก
    เช่น "เป็นผู้ประกอบการ" ตรงกับสาขา "เทคโนโลยีอาหารและความเป็นผู้ประกอบการ
    สมัยใหม่" โดยตรง การตัดทิ้งทั้งหมวดเคยทำให้เคสนี้หล่นจากอันดับ 1 ไปอันดับ 3

    คำตอบที่ตัดออกไม่ได้ถูกทิ้ง ยังส่งให้โมเดลใช้เขียนเหตุผลผ่าน build_profile_text()
    เพราะมันมีความหมายกับคนอ่าน แม้จะไม่ช่วยในการจัดอันดับ
    """
    # คำขอให้เลือกสาขาถูกตัดออกใน _topic_parts แล้ว (ดู _interest_of) ทั้งเพราะมันทำให้
    # เวกเตอร์เอนเข้าชื่อสาขา และเพราะขั้นเขียนเหตุผลต้องได้ความสนใจชุดเดียวกันนี้
    parts = _topic_parts(answers)
    if v := answers.get("career_goal"):
        parts.append("เป้าหมายอาชีพคือ " + ", ".join(v) if isinstance(v, list) else f"เป้าหมายอาชีพคือ {v}")
    return " ".join(parts)


def score_all_programs(db: Session, profile_embedding: list[float],
                       only_course_ids: list[uuid.UUID] | None = None) -> list[dict]:
    """
    ให้คะแนนทุกหลักสูตรที่เปิดใช้งาน เรียงจากเหมาะที่สุด

    ทำใน SQL ครั้งเดียวแทนการวนลูปถามทีละหลักสูตร เพราะการจัดอันดับภายในแต่ละเล่ม
    ต้องใช้ window function อยู่แล้ว และการดึงเวกเตอร์ 7,301 ชิ้นออกมาคำนวณฝั่ง Python
    จะช้ากว่ามากโดยไม่ได้อะไรเพิ่ม

    only_course_ids จำกัดให้คิดคะแนนเฉพาะฉบับที่ผู้เรียกเลือกไว้แล้ว (นโยบายฉบับที่
    ตรวจยืนยันไว้ · ดู services/program_edition.py) · ค่า None คือพฤติกรรมเดิมทุกฉบับ
    รายการว่างคือ "ไม่มีฉบับไหนใช้ได้" ซึ่งต้องได้ผลว่าง ไม่ใช่ถอยไปคิดทุกฉบับ
    """
    if only_course_ids is not None and not only_course_ids:
        return []
    params: dict[str, object] = {"q": str(profile_embedding), "k": CHUNKS_PER_COURSE}
    scope_clause = ""
    if only_course_ids is not None:
        scope_clause = "AND ch.course_id = ANY(:ids)"
        params["ids"] = list(only_course_ids)
    rows = db.execute(
        text(f"""
            WITH ranked AS (
                SELECT ch.course_id,
                       ch.id AS chunk_id,
                       1 - (ch.embedding <=> CAST(:q AS vector)) AS sim,
                       row_number() OVER (
                           PARTITION BY ch.course_id
                           ORDER BY ch.embedding <=> CAST(:q AS vector)
                       ) AS rn
                FROM course_chunks ch
                JOIN courses c ON c.id = ch.course_id
                WHERE {_UNDERGRAD_ONLY} {scope_clause}
            )
            SELECT r.course_id,
                   c.title,
                   avg(r.sim) AS score,
                   array_agg(r.chunk_id ORDER BY r.sim DESC) AS chunk_ids,
                   array_agg(r.sim ORDER BY r.sim DESC) AS sims
            FROM ranked r
            JOIN courses c ON c.id = r.course_id
            WHERE r.rn <= :k
            GROUP BY r.course_id, c.title
            ORDER BY score DESC
        """),
        params,
    ).all()
    return [
        {"course_id": r.course_id, "title": r.title, "score": float(r.score),
         "chunk_ids": list(r.chunk_ids), "sims": [float(x) for x in r.sims]}
        for r in rows
    ]


def _collapse_editions(scored: list[dict]) -> list[dict]:
    """
    รวมหลักสูตรเดียวกันที่มีหลายปีการศึกษาให้เหลือรายการเดียว

    คลังนี้มี 4 หลักสูตรที่เก็บไว้สองปีการศึกษา (เช่น วิทยาการคอมพิวเตอร์ 2561 และ 2566)
    ถ้าไม่รวม ผู้ใช้จะเห็นชื่อเดียวกันสองบรรทัดติดกันในผลลัพธ์ ซึ่งดูเหมือนระบบทำงานผิด
    เก็บฉบับที่ได้คะแนนสูงกว่าไว้ เพราะเป็นฉบับที่เนื้อหาตรงกับผู้ใช้มากที่สุด
    """
    best: dict[str, dict] = {}
    for item in scored:  # เรียงคะแนนมากไปน้อยมาแล้ว ตัวแรกที่เจอจึงดีที่สุดเสมอ
        best.setdefault(_distinctive_name(item["title"]), item)
    return list(best.values())


# ระยะห่างจากคะแนนอันดับหนึ่งที่ยังถือว่า "เกี่ยวข้องพอกัน"
#
# ที่มาของค่านี้: วัดคะแนนของทุกหลักสูตรกับคำถามเจ็ดแบบที่ครอบคลุมความสนใจต่างกัน
# แล้วดูว่ากลุ่มที่เกี่ยวข้องจริงกับกลุ่มที่เหลือแยกกันตรงไหน
#
#   "ชอบทำงานกับคอมพิวเตอร์"  วิทยาการคอมพิวเตอร์ .561 แอนิเมชัน .542 เทคโนโลยีสารสนเทศ .528
#                              แล้วตกลงไปที่คณิตศาสตร์ .480  (ห่าง .048)
#   "ชอบทำงานด้านบริการ"      การประกอบอาหารและการบริการอาหาร .520
#                              แล้วตกลงไปที่เทคโนโลยีอาหาร .474  (ห่าง .046)
#   "ชอบคำนวณและตัวเลข"       คณิตศาสตร์ .565 แล้วตกลงไปที่วิทยาการคอมพิวเตอร์ .489 (ห่าง .076)
#
# ทุกคำถามมีช่องว่างหลังกลุ่มที่เกี่ยวข้องจริงเสมอ และช่องว่างนั้นกว้างกว่าระยะห่าง
# ภายในกลุ่ม ค่า .04 จึงอยู่ระหว่างสองระยะนี้ ไม่ใช่ค่าที่ปรับให้พอดีกับตัวอย่างใด
#
# ผลคือจำนวนสาขาที่แนะนำเป็นไปตามข้อมูล ไม่ใช่ตัวเลขคงที่ — คำถามที่มีหลายสาขาตอบได้
# ก็ได้หลายสาขา คำถามที่มีสาขาเดียวตรงจริงก็ได้สาขาเดียว
_RELEVANCE_MARGIN = 0.04


def _close_to_best(scored: list[dict]) -> list[dict]:
    """
    เหลือเฉพาะหลักสูตรที่คะแนนใกล้เคียงอันดับหนึ่งพอจะเรียกว่าเกี่ยวข้องเหมือนกัน

    เดิมส่งสามอันดับแรกให้เสมอ ซึ่งแปลว่าถ้ามีสาขาเดียวที่เกี่ยวข้องจริง อันดับ 2 และ 3
    จะเป็นสาขาที่บังเอิญมีคำที่ตรงกันอยู่ในเอกสาร เช่น "ชอบทำงานกับคอมพิวเตอร์" เคยได้
    การประกอบอาหารและการบริการอาหารติดมาด้วย เพราะหลักสูตรนั้นมีวิชาการใช้คอมพิวเตอร์
    ในงานบริการอาหาร — คอมพิวเตอร์เป็นเครื่องมือของหลักสูตรนั้น ไม่ใช่แก่นของมัน

    การวัดด้วยคะแนนแยกสองอย่างนี้ออกจากกันได้ เพราะหลักสูตรที่มีแก่นตรงกับคำถามจะได้
    คะแนนสูงทั้งจากเนื้อหาและจากชื่อหลักสูตร ส่วนหลักสูตรที่แค่เอ่ยถึงจะได้คะแนนจาก
    เนื้อหาบางส่วนเท่านั้น
    """
    if not scored:
        return scored
    floor = scored[0]["score"] - _RELEVANCE_MARGIN
    return [s for s in scored if s["score"] >= floor]


def confidence_of(matches: list[ProgramMatch]) -> str:
    """
    บอกว่าผลลัพธ์ชุดนี้ควรเชื่ออันดับ 1 ได้แค่ไหน คืน "high" หรือ "low"

    ใช้ช่องว่างระหว่างอันดับ 1 กับอันดับ 3 เป็นตัวชี้วัด ซึ่งวัดแล้วพบว่าแยกสองกรณี
    ออกจากกันได้จริง (eval/match_eval.py, 25 โปรไฟล์)

        ข้อที่ระบบตอบถูก   ห่างเฉลี่ย 13.9 จุด
        ข้อที่ระบบตอบผิด   ห่างเฉลี่ย  9.6 จุด

    เมื่อผลลัพธ์เกาะกลุ่มกัน โอกาสที่อันดับ 1 จะไม่ใช่คำตอบที่ผู้ใช้ต้องการสูงขึ้นชัดเจน
    หน้าเว็บจึงควรเปลี่ยนไปชวนให้ดูหลายตัวเลือกแทนการชูอันดับ 1 อย่างเดียว

    ตั้งเกณฑ์ที่ 10 จุดซึ่งอยู่ระหว่างค่าเฉลี่ยทั้งสองกลุ่ม ไม่ใช่ค่าที่ปรับให้ได้ผลสวย
    ที่สุดกับชุดทดสอบ เพราะ 25 โปรไฟล์ยังน้อยเกินกว่าจะปรับละเอียดได้อย่างมีความหมาย
    """
    if len(matches) < 3:
        return "low"
    return "high" if matches[0].match_percent - matches[2].match_percent >= _CONFIDENCE_GAP else "low"


def _to_percent(score: float) -> int:
    ratio = (score - _PCT_FLOOR) / (_PCT_CEILING - _PCT_FLOOR)
    return max(0, min(100, round(ratio * 100)))


def _fetch_evidence(db: Session, chunk_ids: list[uuid.UUID]) -> str:
    rows = db.execute(
        text("SELECT page_number, content FROM course_chunks WHERE id = ANY(:ids)"),
        {"ids": chunk_ids},
    ).all()
    return "\n\n".join(f"[หน้า {r.page_number}]\n{r.content}" for r in rows)


_DOT_LEADER = re.compile(r"[.…]{5,}")


def _looks_like_table_of_contents(content: str) -> bool:
    """
    ชิ้นนี้เป็นสารบัญหรือไม่ — สารบัญคือรายการหัวข้อที่ตามด้วยเลขหน้า จึงมีตัวเลขเป็นสัดส่วนสูง
    หรือมีจุดนำสายตาต่อกันหลายชุด

    วัดจากชิ้นที่มีหัวข้ออาชีพหรือวัตถุประสงค์ของทุกฉบับที่คณะเปิดสอน 20 ฉบับ (ชิ้นแรกสุดไม่เกิน
    หกชิ้นต่อฉบับ ซึ่งเป็นชิ้นที่ _fetch_program_core เลือกได้จริง)
        สารบัญ   สัดส่วนตัวเลข 0.30-0.58  (ชิ้นเดียวที่ต่ำกว่า 0.33 มีจุดนำ 6 ชุด)
        เนื้อหา   สัดส่วนตัวเลข 0.00-0.30  จุดนำไม่เกิน 2 ชุด
    ตัวเลขทศนิยมของหัวข้อย่อยอย่าง "8.1" ไม่นับเป็นตัวเลข รายการอาชีพที่มีเลขข้อจึงไม่ถูกตัด
    """
    tokens = content.split()
    if not tokens:
        return False
    numbers = sum(t.strip(".…").isdigit() for t in tokens)
    return len(_DOT_LEADER.findall(content)) >= 3 or numbers / len(tokens) >= 0.33


def _fetch_program_core(db: Session, course_id: uuid.UUID) -> str:
    """
    เนื้อหาแก่นของหลักสูตร (อาชีพหลังจบและวัตถุประสงค์) ใช้เป็นหลักฐานคู่กับชิ้นที่ค้นเจอ

    ต้องข้ามสารบัญ เดิมเลือกสองชิ้นแรกที่มีหัวข้อเหล่านี้ตามลำดับหน้า ซึ่งคือสารบัญหน้าต้นเล่มที่
    เอ่ยชื่อหัวข้อพร้อมเลขหน้า ฉบับที่คณะเปิดสอนราวหนึ่งในสามจึงส่งสารบัญไปเป็น "แก่นของหลักสูตร"
    และกินงบ 3,000 ตัวอักษรของหลักฐานไปเกือบสองในสาม ขั้นเขียนเหตุผลไม่เห็นวัตถุประสงค์จริงเลย
    จึงตัดสินว่าไม่มีข้อมูลรองรับ เจอบนหน้าเว็บจริง: "ผมยังไม่รู้ว่าจะเรียนสาขาอะไร แต่ชอบคอมพิวเตอร์
    ชอบแก้ปัญหา แล้วก็ชอบเขียนโปรแกรมนิดหน่อย" ได้วิทยาการคอมพิวเตอร์ 2561 เป็นสาขาเดียวที่ผ่านเกณฑ์
    แล้วถูกปฏิเสธทุกรอบ ผู้ใช้ได้คำตอบว่าไม่พบสาขาที่ตรง
    """
    return "\n\n".join(f"[หน้า {r.page_number}]\n{r.content}" for r in _core_rows(db, course_id))


def _core_rows(db: Session, course_id: uuid.UUID) -> list:
    """สองชิ้นแรกที่มีหัวข้ออาชีพหลังจบหรือวัตถุประสงค์ของหลักสูตร โดยข้ามสารบัญ"""
    rows = db.execute(
        text("""
            SELECT id, course_id, page_number, content FROM course_chunks
            WHERE course_id = :course_id
              AND (content LIKE :careers OR content LIKE :objectives)
            ORDER BY page_number, id
        """),
        {"course_id": course_id, "careers": "%อาชีพที่สามารถประกอบได้หลัง%",
         "objectives": "%วัตถุประสงค์ของหลักสูตร%"},
    ).all()
    return [r for r in rows if not _looks_like_table_of_contents(r.content)][:2]


def newest_core_chunks(db: Session, course_ids: list[uuid.UUID], score: float) -> list:
    """
    แก่นของหลักสูตร (อาชีพหลังจบและวัตถุประสงค์) ของฉบับล่าสุดในรายการ ในรูปชิ้นเอกสารที่อ้างอิงได้

    ใช้เป็นหลักฐานของคำถามที่เปรียบเทียบหลายหลักสูตร (ดู chat._retrieve) เพราะคำค้นที่เหลือหลังตัดชื่อ
    หลักสูตรออกแทบไม่มีเรื่องให้ค้น ("กับ ต่างกันอย่างไร") ชิ้นที่ค้นเจอจึงเป็นเศษ OCR วิชาศึกษาทั่วไป หรือ
    ระเบียบฝึกงาน ไม่มีรายชื่ออาชีพหรือวัตถุประสงค์ที่ใช้เทียบกันได้เลย

    score คือคะแนนที่ให้กับชิ้นเหล่านี้ ผู้เรียกส่งคะแนนสูงสุดของการค้นมา เพื่อไม่ให้คะแนนเกณฑ์ขอบเขตสูงเกินจริง
    """
    from app.schemas.course import SearchResultChunk

    if not course_ids:
        return []
    editions = db.execute(
        text("SELECT id, title FROM courses WHERE id = ANY(:ids)"), {"ids": list(course_ids)}
    ).all()
    if not editions:
        return []
    newest = max(editions, key=lambda r: int(m.group(0)) if (m := re.search(r"25\d{2}", r.title)) else 0)
    return [
        SearchResultChunk(
            chunk_id=r.id, course_id=r.course_id, course_title=newest.title,
            page_number=r.page_number, content=r.content, score=score,
        )
        for r in _core_rows(db, newest.id)
    ]


def _title_vectors(db: Session, connector) -> dict[uuid.UUID, list[float]]:
    """
    เวกเตอร์ของ "ชื่อหลักสูตร" แต่ละเล่ม คำนวณครั้งเดียวแล้วเก็บไว้ใช้ซ้ำ

    มีหลักสูตรระดับปริญญาตรีไม่กี่สิบเล่ม การคำนวณครั้งแรกจึงใช้เวลาไม่ถึงสองวินาที
    และหลังจากนั้นไม่มีค่าใช้จ่ายอีกเลยตลอดอายุของโปรเซส
    """
    global _TITLE_CACHE
    if _TITLE_CACHE is None:
        rows = db.execute(text(f"SELECT id, title FROM courses c WHERE {_UNDERGRAD_ONLY}")).all()
        _TITLE_CACHE = {r.id: connector.embed(_distinctive_name(r.title)) for r in rows}
    return _TITLE_CACHE


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def match_programs(
    db: Session,
    answers: dict,
    limit: int = MAX_RESULTS,
    relevant_only: bool = False,
    profile_text: str | None = None,
    use_verified_edition: bool = False,
) -> list[ProgramMatch]:
    """
    จัดอันดับหลักสูตรตามความใกล้เคียงกับสิ่งที่ผู้ใช้บอก

    relevant_only=True จะตัดหลักสูตรที่คะแนนห่างจากอันดับหนึ่งเกินเกณฑ์ออก ทำให้
    จำนวนที่คืนมาไม่คงที่ ใช้กับการตอบในแชทซึ่งไม่ควรเสนอสาขาที่แค่เกี่ยวข้องห่างๆ
    ส่วนหน้าแบบสอบถามยังคืนครบตามที่ขอ เพราะแสดงเปอร์เซ็นต์กำกับให้ผู้ใช้ชั่งเอง

    profile_text ใช้แทนข้อความที่สร้างจาก answers เฉพาะตอนเขียนเหตุผล การจัดอันดับยังใช้
    answers เสมอ มีไว้ให้รอบตอบคำถามต่อยอดในแชทส่งข้อความเต็มไปได้ (เหตุผลและตัวเลขที่วัด
    อยู่ใน chat._recommendation_reply)

    use_verified_edition=True จำกัดให้คิดคะแนนเฉพาะฉบับที่ตรวจยืนยันไว้
    (services/program_edition.py) · **ผู้เรียกต้องขอมาเอง** ค่าตั้งต้นคือพฤติกรรมเดิม

    ทำไมต้องให้ผู้เรียกขอ ไม่ใช่อ่านธงที่นี่
    ------------------------------------
    ฟังก์ชันนี้มีผู้เรียกสามทาง: หน้าแนะนำสาขา (`/recommend-major`), หน้าทดสอบของ
    หลังบ้าน (`/match`) และการตอบในแชท (`services/chat.py`) · การอ่านธงที่นี่ทำให้
    ธงเดียวเปลี่ยนทั้งสามทางพร้อมกัน ซึ่งรวมเส้นทางแชทที่ต้องตอบคำถามอ้างปีหลักสูตร
    เก่าได้เหมือนเดิม การจำกัดฉบับที่นั่นจะทำให้ถามถึงฉบับเก่าแล้วหาไม่เจอ
    """
    connector = get_llm_connector()
    profile_text = profile_text or build_profile_text(answers)
    query_text = build_match_query(answers)
    if not query_text.strip():
        raise ValueError("ต้องตอบอย่างน้อยหนึ่งข้อในหัวข้อวิชาที่ชอบ ความสนใจ หรือความถนัด")

    profile_vec = connector.embed(query_text)

    # นโยบาย "ฉบับที่ตรวจยืนยันไว้" — เลือกฉบับ **ก่อน** คิดคะแนน เพื่อไม่ให้ฉบับของสาขา
    # เดียวกันแข่งคะแนนกันเอง แล้วฉบับเก่าชนะเพราะข้อความบังเอิญใกล้คำตอบของผู้ใช้กว่า
    # ผู้เรียกที่ไม่ขอมา จะได้ scope เป็น None และทุกอย่างเป็นพฤติกรรมเดิม
    scope = recommendation_scope(db) if use_verified_edition else None
    scored = score_all_programs(
        db, profile_vec, only_course_ids=scope["course_ids"] if scope else None)

    # ผสมความใกล้เคียงกับ "ชื่อหลักสูตร" เข้ากับความใกล้เคียงของเนื้อหา
    #
    # เนื้อหาอย่างเดียวแยกแยะได้ไม่ดีพอ เพราะเอกสาร มคอ.2 ทุกเล่มใช้ข้อความมาตรฐาน
    # ร่วมกันมาก (ชื่อมหาวิทยาลัย ชื่อคณะ หัวข้อตามแบบฟอร์ม เกณฑ์มาตรฐานหลักสูตร)
    # คะแนนของทุกหลักสูตรจึงกระจุกอยู่ในช่วงแคบราว 0.59-0.68 จนอันดับสลับกันได้ง่าย
    # ด้วยส่วนต่างเพียง 0.005
    #
    # ชื่อหลักสูตรเป็นสัญญาณที่แยกแยะได้ดีที่สุดและสั้นจนไม่มีอะไรเจือปน นักเรียนที่
    # ตอบว่าสนใจสิ่งแวดล้อมควรถูกจับคู่กับหลักสูตรที่ชื่อมีคำว่าสิ่งแวดล้อมตั้งแต่ต้น
    titles = _title_vectors(db, connector)
    for s in scored:
        # เก็บสององค์ประกอบไว้เพื่ออธิบายที่มาของคะแนน — การผสมยังเป็นสูตรเดิมบรรทัดเดิม
        s["content_similarity"] = s["score"]
        s["title_similarity"] = _cosine(profile_vec, titles[s["course_id"]])
        s["score"] = (1 - _TITLE_WEIGHT) * s["score"] + _TITLE_WEIGHT * s["title_similarity"]
    scored.sort(key=lambda s: s["score"], reverse=True)

    # ตัดหลักสูตรที่คณะไม่ได้เปิดรับสมัครแล้วออกก่อนจัดอันดับให้ผู้ใช้เห็น
    #
    # คลังเก็บเอกสารของหลักสูตรที่เลิกรับสมัครไปแล้วไว้ด้วย ซึ่งถูกต้องสำหรับการตอบ
    # คำถามของนักศึกษาที่กำลังเรียนอยู่ แต่ผิดสำหรับการแนะนำที่เรียนให้คนที่ยังไม่ได้
    # สมัคร — เขาจะวางแผนไปสมัครในสิ่งที่ไม่มีอยู่แล้ว (ดู services/offered.py)
    scored = [s for s in scored if is_offered(s["title"])]
    # เมื่อนโยบายฉบับเปิดอยู่ ขอบเขตมีฉบับเดียวต่อสาขาอยู่แล้ว การยุบจึงไม่เปลี่ยนอะไร
    # คงไว้เป็นตัวกันพลาดกรณีไฟล์รายการมีสองฉบับของสาขาเดียวกันโดยไม่ตั้งใจ
    scored = _collapse_editions(scored)
    if relevant_only:
        scored = _close_to_best(scored)
    scored = scored[:limit]

    if scope is not None:
        _attach_edition_notes(db, scored, scope)

    # ขอเหตุผลทั้งชุดในการเรียกโมเดลครั้งเดียว ไม่ใช่หลักสูตรละครั้ง เพราะการเรียกทีละ
    # หลักสูตรทำให้ผู้ใช้รอเป็นจำนวนเท่าของหลักสูตรที่แนะนำ และเปลืองโควตาโดยไม่จำเป็น
    # ส่งเนื้อหาให้พอจะหาเหตุผลได้จริง
    #
    # เดิมส่งไปสองชิ้นต่อหลักสูตร ซึ่งน้อยเกินไปสำหรับหลักสูตรที่เกี่ยวข้องกับคำถามจริงๆ
    # แต่ชิ้นที่ได้คะแนนสูงสุดสองชิ้นแรกดันเป็นข้อความทั่วไปของเล่ม โมเดลจึงตอบว่าไม่มี
    # ข้อมูลรองรับ ทั้งที่เนื้อหาที่ต้องการอยู่ในชิ้นถัดไป ผลคือหลักสูตรที่ควรถูกแนะนำ
    # ถูกคัดออกโดยที่เอกสารมีข้อมูลรองรับอยู่
    _EVIDENCE_CHUNKS, _EVIDENCE_CHARS = 4, 3000
    evidence = [
        {
            "title": s["title"],
            "excerpt": (
                _fetch_program_core(db, s["course_id"]) + "\n\n"
                + _fetch_evidence(db, s["chunk_ids"][:_EVIDENCE_CHUNKS])
            )[:_EVIDENCE_CHARS],
        }
        for s in scored
    ]
    rationales = _generate_rationales(connector, profile_text, evidence)

    # ชื่อไฟล์กับเลขหน้าของชิ้นที่ใช้เป็นหลักฐาน — ถามครั้งเดียวสำหรับทุกใบ
    # ไม่ใช่ใบละครั้ง และไม่เรียกโมเดลเพิ่มแม้แต่ครั้งเดียว
    sources = _evidence_sources(db, [i for s in scored for i in s["chunk_ids"][:CHUNKS_PER_COURSE]])

    return [
        ProgramMatch(
            course_id=s["course_id"],
            title=s["title"],
            score=round(s["score"], 4),
            match_percent=_to_percent(s["score"]),
            rationale=_rationale_for(rationales, s["title"]),
            evidence_chunk_ids=s["chunk_ids"][:CHUNKS_PER_COURSE],
            breakdown=_breakdown_of(s),
            evidence=_evidence_of(s, sources),
        )
        for s in scored
    ]


def _attach_edition_notes(db: Session, scored: list[dict], scope: EditionScope) -> None:
    """
    ติดที่มาของฉบับให้แต่ละใบที่จะแสดง พร้อมบอกว่าข้อมูลชนิดไหนขาดในฉบับนั้น

    นับรายการที่เผยแพร่ของ **ฉบับที่ใช้คิดคะแนนเท่านั้น** การไปนับของอีกปีแล้วบอกว่า
    "มีข้อมูล" คือการอ้างข้อมูลผิดฉบับ ซึ่งเป็นสิ่งที่นโยบายนี้ตั้งใจไม่ทำ
    """
    if not scored:
        return
    counts: dict[uuid.UUID, dict[str, int]] = {}
    rows = db.execute(
        text("""SELECT course_id, item_type, count(*) AS n
                FROM mko.v_live_list_items
                WHERE course_id = ANY(:ids)
                GROUP BY course_id, item_type"""),
        {"ids": [s["course_id"] for s in scored]},
    ).all()
    for row in rows:
        counts.setdefault(row.course_id, {})[row.item_type] = row.n

    for item in scored:
        entry = scope["by_course_id"].get(item["course_id"])
        if entry is None:
            # คิดคะแนนเฉพาะรหัสในขอบเขต จึงไม่ควรเกิด — ถ้าเกิด แปลว่าขอบเขตกับผล
            # ไม่ตรงกัน ต้องเห็นใน log ไม่ใช่เงียบ
            logger.warning("นโยบายฉบับ: ไม่พบรายการฉบับของหลักสูตร %s", item["course_id"])
            continue
        got = counts.get(item["course_id"], {})
        item["edition"] = edition_note(entry, got.get("objective", 0), got.get("career", 0))


def _breakdown_of(s: dict) -> dict:
    """
    ที่มาของคะแนนใบหนึ่ง — ทุกค่าเป็นค่าที่คำนวณไปแล้ว ไม่ได้คำนวณใหม่ตรงนี้

    ค่าที่ส่งออกพอให้คำนวณย้อนกลับได้เอง:
        blended = (1 - title_weight) * content + title_weight * title
        percent = clamp((blended - floor) / (ceiling - floor) * 100)
    """
    out = {
        "content_similarity": round(s["content_similarity"], 4),
        "title_similarity": round(s["title_similarity"], 4),
        "title_weight": _TITLE_WEIGHT,
        "blended_score": round(s["score"], 4),
        "percent": _to_percent(s["score"]),
        "percent_floor": _PCT_FLOOR,
        "percent_ceiling": _PCT_CEILING,
        "chunks_used": len(s["chunk_ids"][:CHUNKS_PER_COURSE]),
    }
    # มีช่องนี้เฉพาะเมื่อนโยบายฉบับเปิดอยู่ ปิดธงแล้วรูปคำตอบจึงเหมือนเดิมทุกช่อง
    if "edition" in s:
        out["edition"] = s["edition"]
    return out


# ความยาวข้อความตัวอย่างของชิ้นเอกสารที่ส่งให้หน้าเว็บ
#
# ส่งมาเพื่อให้ผู้ใช้เห็นว่า "ส่วนที่ใช้เทียบ" มีเนื้อหาอะไรอยู่จริง ไม่ใช่เห็นแค่เลขหน้า
# กับตัวเลขความคล้ายซึ่งตรวจสอบอะไรไม่ได้เลย · ยาวพอให้รู้เรื่องแต่ไม่ยาวจนกลายเป็น
# การเสิร์ฟเนื้อหาเอกสารทั้งเล่มผ่านผลการจัดอันดับ
_EXCERPT_CHARS = 160


def _excerpt(content: str | None) -> str:
    """ข้อความต้นฉบับสั้นๆ ของชิ้นหนึ่ง — ยุบช่องว่างทุกชนิดก่อน เพราะข้อความจาก PDF
    ภาษาไทยมีขึ้นบรรทัดคั่นกลางคำจนอ่านบนหน้าเว็บไม่ออก"""
    text_ = " ".join((content or "").split())
    return text_[:_EXCERPT_CHARS] + "…" if len(text_) > _EXCERPT_CHARS else text_


def _evidence_sources(db: Session, chunk_ids: list) -> dict:
    """(ชื่อไฟล์, เลขหน้า, ข้อความ) ของชิ้นหลักฐาน — คีย์เป็น chunk_id เป็นสตริง"""
    if not chunk_ids:
        return {}
    rows = db.execute(
        text("""
            SELECT ch.id AS chunk_id, ch.page_number, ch.content,
                   d.original_filename AS file
              FROM course_chunks ch
              LEFT JOIN course_documents d ON d.id = ch.document_id
             WHERE ch.id = ANY(:ids)
        """),
        {"ids": [str(i) for i in chunk_ids]},
    ).mappings().all()
    return {
        str(r["chunk_id"]): {"file": r["file"], "page": r["page_number"],
                             "excerpt": _excerpt(r["content"])}
        for r in rows
    }


def _evidence_of(s: dict, sources: dict) -> list[dict]:
    """
    ส่วนของเอกสารที่ถูกใช้เทียบคะแนนของใบนี้ พร้อมค่าความคล้ายเชิงเวกเตอร์ของแต่ละชิ้น

    ค่า similarity คือความใกล้เคียงของเวกเตอร์ข้อความ **ไม่ใช่การยืนยันว่าเนื้อหาตรง
    กับคำตอบของผู้ใช้** จึงส่งข้อความต้นฉบับไปด้วยให้ผู้อ่านตัดสินเองได้

    ชิ้นทั้งหมดมาจาก chunk_ids ของหลักสูตรใบนี้ ซึ่งถูกแบ่งตาม course_id ตั้งแต่ใน SQL
    จึงเป็นเอกสารของสาขานี้และฉบับนี้เสมอ ข้ามสาขาหรือข้ามฉบับไม่ได้เชิงโครงสร้าง
    """
    out: list[dict] = []
    for chunk_id, sim in zip(s["chunk_ids"][:CHUNKS_PER_COURSE], s.get("sims", [])):
        source = sources.get(str(chunk_id))
        if not source or not source.get("file"):
            continue
        out.append({"file": source["file"], "page": source["page"],
                    "similarity": round(sim, 4), "excerpt": source.get("excerpt", "")})
    return out


def _verified_rationales(raw: dict, evidence: list[dict]) -> dict[str, str]:
    """
    รับเฉพาะเหตุผลที่มีข้อความอ้างอิงซึ่งอยู่ในเนื้อหาของหลักสูตรนั้นจริง

    ตรวจเมื่อ 14 ต.ค. 2569 (ข้อ a1-05): คำแนะนำอ้างว่าวิทยาการคอมพิวเตอร์สอน
    "ทั้งภาคทฤษฎีและปฏิบัติเพื่อพัฒนานวัตกรรมทางคอมพิวเตอร์" ซึ่งไม่ปรากฏใน cs66.pdf เลย
    (วลี "ภาคทฤษฎีและปฏิบัติ" อยู่ในเอกสารของเทคโนโลยีสารสนเทศ) และอ้างว่าเทคโนโลยี
    สารสนเทศเน้น "การออกแบบพัฒนาระบบสารสนเทศและคอมพิวเตอร์" ซึ่งก็ไม่ใช่ถ้อยคำในเล่มนั้น
    อาการนี้คือการยืมข้อมูลข้ามหลักสูตรและการเติมถ้อยคำเกินเอกสาร

    อนุญาตให้สรุปความได้ (ไม่บังคับให้ลอก) แต่ข้อความอ้างอิงต้องตรวจได้ · เหตุผลที่ไม่มี
    ข้อความอ้างอิงหรืออ้างแล้วไม่ตรงจะถูกทิ้ง แล้วผู้เรียกใช้ข้อความมาตรฐานแทน
    ซึ่งไม่เพิ่มข้อเท็จจริงใดที่เอกสารไม่ได้เขียนไว้
    """
    excerpt_of = {str(e["title"]): str(e.get("excerpt") or "") for e in evidence}
    out: dict[str, str] = {}
    for title, value in (raw or {}).items():
        key = str(title)
        if isinstance(value, dict):
            reason = str(value.get("เหตุผล") or value.get("rationale") or "").strip()
            quote = str(value.get("ข้อความอ้างอิง") or value.get("quote") or "").strip()
        else:
            reason, quote = str(value).strip(), ""
        if not reason:
            continue
        if NO_EVIDENCE_MARKER in reason:
            out[key] = reason
            continue
        source = excerpt_of.get(key) or _excerpt_like(key, excerpt_of)
        if source is None:
            logger.warning("เหตุผลอ้างหลักสูตรที่ไม่ได้ส่งหลักฐานไป: %r", key[:60])
            continue
        # ชั้นหนึ่ง: ข้อความที่ยกมาต้องอยู่ในเอกสารของหลักสูตรนั้นจริง
        if not quote_is_supported(quote, source):
            logger.warning("เหตุผลถูกลดชั้นเป็นการอนุมาน: ข้อความอ้างอิงไม่อยู่ในเอกสารของหลักสูตรนั้น — %r", key[:60])
            out[key] = NO_EVIDENCE_MARKER
            continue
        # ชั้นสอง: ข้ออ้างในเหตุผลเองต้องมีหลักฐานรองรับ — quote ถูกอย่างเดียวไม่พอ
        #
        # เกิดขึ้นได้จริง: ยกข้อความมาถูกหนึ่งประโยค แต่เหตุผลเติมตัวเลขหรือเงื่อนไข
        # ที่เอกสารไม่ได้เขียนไว้ ผู้อ่านจะเข้าใจว่าเอกสารระบุข้อนั้นไว้
        claims = verify_claims(reason, [source])
        if claims.unsupported:
            logger.warning("เหตุผลถูกลดชั้นเป็นการอนุมาน: มีข้ออ้างที่เอกสารไม่รองรับ (%s) — %r",
                           ", ".join(c.shown for c in claims.unsupported), key[:60])
            out[key] = NO_EVIDENCE_MARKER
            continue
        out[key] = reason
    return out


def _excerpt_like(title: str, excerpt_of: dict[str, str]) -> str | None:
    """เทียบชื่อหลักสูตรแบบหลวมเหมือน _rationale_for เพราะโมเดลเติม/ตัดคำนำหน้าได้"""
    want = _rationale_key(title)
    for k, v in excerpt_of.items():
        if _rationale_key(k) == want:
            return v
    return None


def _generate_rationales(connector, profile_text: str, evidence: list[dict]) -> dict[str, str]:
    """
    ให้โมเดลเขียนเหตุผลของแต่ละหลักสูตร คืน dict ว่างถ้าล้ม

    การจัดอันดับไม่ได้พึ่งขั้นตอนนี้เลย ถ้าโมเดลเรียกไม่ได้หรือตอบผิดรูปแบบ ผู้ใช้ยังได้
    รายการที่เรียงถูกต้องพร้อมเปอร์เซ็นต์ครบ ขาดแค่คำอธิบาย ซึ่งดีกว่าไม่ได้ผลอะไรเลย
    """
    raw = ""
    try:
        raw = connector.chat(
            [
                LLMMessage(role="system", content=MATCH_RATIONALE_SYSTEM_PROMPT),
                LLMMessage(role="user", content=build_match_rationale_prompt(profile_text, evidence)),
            ],
            # temperature 0 เพราะขั้นนี้ไม่ได้แค่เรียบเรียงคำ แต่เป็นตัวตัดสินว่าสาขาไหน
            # "มีหลักฐานรองรับ" ผลของมันจึงกำหนดว่าผู้ใช้จะเห็นสาขาไหนบ้าง
            #
            # วัดกับระบบจริงโดยตรึงอันดับ หลักฐาน และพรอมต์ไว้เหมือนกันทุกรอบ
            # คำถาม "สาขาไหนเหมาะกับคนชอบทำงานกับคอมพิวเตอร์":
            #     temperature 0.2   ปฏิเสธทุกสาขา 1/12 รอบ และปล่อยแอนิเมชันผ่าน 1/12 รอบ
            #     temperature 0     ปฏิเสธทุกสาขา 0/12 รอบ ได้ผลเดิมทุกรอบ
            # คำถามควบคุมที่คณะไม่มีสาขารองรับ ("ชอบกฎหมายและการว่าความ") ถูกปฏิเสธครบ
            # ทุกรอบทั้งสองค่า การลดความสุ่มจึงไม่ได้ทำให้ระบบยอมแนะนำง่ายขึ้น
            #
            # ผู้ใช้เจออาการนี้บนหน้าเว็บจริง: ได้คำตอบว่าไม่พบสาขาที่ตรง ทั้งที่อันดับและ
            # หลักฐานถูกต้องครบ ประวัติแชทมีคำตอบแบบนี้กับหลายคำถาม (คำนวณ บริการ ดูแล
            # สุขภาพ) ไม่ใช่เฉพาะเรื่องคอมพิวเตอร์ ต้นเหตุจึงอยู่ที่ขั้นนี้ ไม่ใช่ที่คำถามใด
            #
            # แต่ temperature 0 ไม่ได้กำจัดอาการนี้ ทดสอบผ่านหน้าเว็บจริงหลังตั้งค่านี้แล้ว
            # คำถามเดิมยังถูกปฏิเสธทุกสาขา 1/20 รอบ ต้นเหตุจริงอยู่ที่ข้อความที่ส่งเข้ามาในฐานะ
            # คำตอบของนักเรียน ซึ่งเป็นคำถามทั้งประโยค ดู _interest_of
            temperature=0.0,
            json_mode=True,
            # ต้องกำหนดเพดานเอง ไม่ปล่อยให้ใช้ค่าตั้งต้นของผู้ให้บริการ
            #
            # วัดจาก Gemini โดยตรง: ไม่ส่ง maxOutputTokens ไป ได้คำตอบยาวสุด 512 โทเคน
            # ซึ่งไม่พอสำหรับเหตุผลภาษาไทยหกหลักสูตร JSON จึงถูกตัดกลางประโยคแล้วอ่าน
            # ไม่ออก ทำให้เหตุผลหายไปทั้งชุดประมาณครึ่งหนึ่งของการเรียก
            num_predict=connector.answer_token_cap,
        )
        data = json.loads(raw)
        out = _verified_rationales(data.get("rationales", {}), evidence)
        if not out:
            # JSON ถูกต้องแต่ไม่มีเนื้อหา — คนละอาการกับเรียกโมเดลไม่ได้ และเป็นอาการ
            # ที่เคยเกิดจริงประมาณหนึ่งในสี่ของการเรียก โดยไม่มีร่องรอยอะไรทิ้งไว้เลย
            logger.warning("เขียนเหตุผลไม่สำเร็จ: คำตอบไม่มีคีย์ rationales — %r", raw[:200])
        return out
    except (LLMConnectionError, json.JSONDecodeError, AttributeError, TypeError) as e:
        # เดิมกลืนข้อยกเว้นเงียบๆ ทำให้เวลาเหตุผลหายไปทั้งชุดไล่หาสาเหตุไม่ได้เลย
        logger.warning("เขียนเหตุผลไม่สำเร็จ (%s) — %r", type(e).__name__, raw[:200])
        return {}


def _rationale_key(title: str) -> str:
    """
    ชื่อหลักสูตรในรูปที่ใช้จับคู่คำตอบของโมเดลกับรายการจริง

    ระบุชื่อปริญญาเป็นคำเต็มทีละคำ ไม่ใช้รูปแบบทั่วไปอย่าง [ก-๙]*บัณฑิต เพราะมันจับ
    แบบตะกละจนกลืนชื่อสาขาไปด้วย (เหตุผลเดียวกับใน services/tuition.py)
    """
    text = re.sub(r"\s*\(.*?\)\s*", "", title)
    text = re.sub(r"(หลักสูตร|สาขาวิชา|สาขา|วิทยาศาสตรบัณฑิต|ศิลปศาสตรบัณฑิต|บัณฑิต)", "", text)
    return text.replace(" ", "").strip()


def _rationale_for(rationales: dict[str, str], title: str) -> str:
    """
    หาเหตุผลของหลักสูตรหนึ่งจากที่โมเดลเขียนมา

    พรอมต์สั่งให้ใช้ชื่อหลักสูตรเป็นคีย์แบบตรงตัวอักษร แต่โมเดลไม่ได้ทำตามเสมอ —
    บางครั้งตัดคำว่า "หลักสูตร" หรือปีในวงเล็บออก การเทียบชื่อแบบตรงตัวอย่างเดียวจึง
    พลาดทั้งชุดในคราวเดียว ผลคือทุกหลักสูตรได้เหตุผลเป็นข้อความว่าง

    วัดจากการเรียกจริงสามรอบด้วยคำถามเดียวกัน หนึ่งรอบคืนคีย์คนละรูปแบบจนว่างทั้ง 6
    รายการ ทั้งที่การจัดอันดับและคะแนนถูกต้องครบ

    เทียบแบบตรงตัวก่อนเสมอ เพราะเมื่อสาขาหนึ่งมีเอกสารสองฉบับ ชื่อที่ตัดปีออกแล้วจะ
    ซ้ำกัน การเทียบแบบหลวมอย่างเดียวจะทำให้ทั้งสองฉบับได้เหตุผลอันเดียวกัน
    """
    if (exact := rationales.get(title)) is not None:
        return exact
    # พรอมต์คั่นแต่ละหลักสูตรด้วยหัวข้อ "### ชื่อหลักสูตร" บางครั้งโมเดลคัดลอก "### " ติดมาในคีย์
    # (เจอบนระบบจริง 1 ใน 12 ครั้ง) คีย์นั้นไม่ตรงทั้งสองแบบ เหตุผลจึงหาย ผู้ใช้ได้ข้อความว่าระบบยังเขียน
    # คำอธิบายไม่ได้ ตัดเครื่องหมายหัวข้อออกแล้วเทียบตรงตัวอีกรอบก่อนเทียบแบบหลวม เพื่อให้ฉบับต่างปี
    # ของสาขาเดียวกันยังได้เหตุผลของตัวเอง
    cleaned = {key.lstrip("#").strip(): text for key, text in rationales.items()}
    if (exact := cleaned.get(title)) is not None:
        return exact
    wanted = _rationale_key(title)
    for key, text in cleaned.items():
        if _rationale_key(key) == wanted:
            return text
    return ""
