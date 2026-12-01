"""
คำถามที่ระบบตอบพลาด — เก็บข้อความคำถามไว้ให้ผู้ดูแลรู้ว่าต้องเติมข้อมูลเรื่องอะไร

เก็บเฉพาะสองกรณี: ผู้ใช้กดว่าไม่ช่วย (thumbs_down) และระบบตอบว่าไม่พบข้อมูล (not_found)
ไม่เก็บคำตอบ ไม่เก็บว่าใครถาม ไม่เก็บ IP · อายุข้อมูล 90 วัน (ดู db/migrations/013)

การบันทึกทำในเธรดเบื้องหลังและกลืนข้อผิดพลาดทั้งหมด — เป็นของเสริม ห้ามทำให้
คำตอบช้าหรือพัง และต้องทำงานต่อได้แม้ยังไม่ได้รัน migration 013
"""
from __future__ import annotations

import logging
import re
import threading

from sqlalchemy import text

from app.db.session import SessionLocal

logger = logging.getLogger("course_advisor")

KINDS = ("thumbs_down", "not_found")
MAX_CHARS = 500
RETENTION_DAYS = 90

_INSERT = text("INSERT INTO public.missed_questions (kind, question) VALUES (:kind, :question)")
_PURGE = text(
    "DELETE FROM public.missed_questions WHERE created_at < now() - make_interval(days => :days)"
)
# รวมคำถามที่ข้อความและชนิดเหมือนกันเป็นแถวเดียว — คนกดว่าไม่ช่วยซ้ำสามครั้งไม่ควรได้สามแถว
# และจำนวนครั้งบอกผู้ดูแลได้ว่าเรื่องไหนพลาดบ่อย เรียงตามครั้งล่าสุด
_RECENT = text(
    "SELECT max(created_at) AS created_at, kind, question, count(*) AS n "
    "  FROM public.missed_questions "
    " WHERE created_at >= now() - make_interval(days => :days) "
    " GROUP BY kind, question "
    " ORDER BY max(created_at) DESC LIMIT :limit"
)


def clean(question: object) -> str:
    """ยุบช่องว่างและตัดความยาว — คืนสตริงว่างเมื่อไม่มีอะไรให้เก็บ"""
    if not isinstance(question, str):
        return ""
    return re.sub(r"\s+", " ", question).strip()[:MAX_CHARS]


def _write(kind: str, question: str) -> None:
    try:
        with SessionLocal() as db:
            db.execute(_INSERT, {"kind": kind, "question": question})
            db.execute(_PURGE, {"days": RETENTION_DAYS})
            db.commit()
    except Exception:  # noqa: BLE001
        logger.debug("บันทึกคำถามที่ตอบพลาดไม่สำเร็จ", exc_info=True)


def record(kind: str, question: object) -> bool:
    """บันทึกหนึ่งคำถามแบบไม่รอผล — คืน True เมื่อส่งเข้าคิวบันทึกแล้ว"""
    cleaned = clean(question)
    if kind not in KINDS or not cleaned:
        return False
    threading.Thread(
        target=_write, args=(kind, cleaned), name="missed-question", daemon=True
    ).start()
    return True


def recent(db, days: int = 30, limit: int = 200) -> list[dict]:
    """รายการล่าสุดสำหรับหน้าแอดมิน — ใหม่สุดก่อน คำถามซ้ำรวมเป็นแถวเดียวพร้อมจำนวนครั้ง"""
    window = max(1, min(int(days), RETENTION_DAYS))
    rows = db.execute(_RECENT, {"days": window, "limit": max(1, min(int(limit), 500))})
    return [
        {
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "kind": r["kind"],
            "question": r["question"],
            "count": int(r["n"]),
        }
        for r in rows.mappings().all()
    ]
