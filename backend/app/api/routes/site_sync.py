"""
/site-sync — คิวรอตรวจข้อมูลหลักสูตรที่ดึงจากเว็บคณะ และการตัดสินใจของผู้ดูแล

ทำไม prefix ไม่ใช่ /admin
-------------------------
เหตุผลเดียวกับ /crawl-review — Caddy ส่ง /api/admin/* ทั้ง prefix ไปที่บริการ webapi
ของอีกทีม คำขอจะไม่มาถึง FastAPI เลย · prefix /site-sync ตกเส้นทาง handle /api/* เดิม

ขอบเขตของเส้นทางเหล่านี้
-----------------------
อ่านคิว · ยืนยันการผูกสาขา · อนุมัติ · ปฏิเสธ · ย้อนคืน
**ไม่มีเส้นทางใดออกไปดึงเว็บคณะเอง** การดึงเป็นงานของ batch (pipeline.crawl.programs)
และการสร้างคิวเป็นงานของ pipeline.web.site_sync เส้นทางนี้ทำได้แค่ตัดสินใจกับของที่มีอยู่

ทำไมทุกเส้นทางต้องเป็นผู้ดูแล
-----------------------------
ทุกอันเปลี่ยนข้อมูลที่เผยแพร่หรือเปิดเผยค่าที่ยังไม่เผยแพร่ · ไม่มีเส้นทางสาธารณะเลย
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import rate_limiter, require_admin
from app.db.session import get_db
from app.models.user import User
from app.services import site_sync as svc

router = APIRouter(prefix="/site-sync", tags=["site-sync"],
                   dependencies=[Depends(require_admin)])

# ตัวจำกัดจำนวนคำขอใส่เฉพาะเส้นทางที่ "ตัดสินใจ" เหมือน /crawl-review
# เส้นทางที่อ่านยังกันด้วย require_admin อยู่แล้ว
_decide = [Depends(rate_limiter)]


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class LinkIn(BaseModel):
    # ชื่อผู้ยืนยันไม่รับจาก body — มาจาก JWT ที่เซิร์ฟเวอร์ถอดแล้วเท่านั้น
    source_program_id: str = Field(pattern=r"^[0-9]+$")
    site_course_id: uuid.UUID
    level_th: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)


def _fail(err: svc.SyncError) -> HTTPException:
    detail: object = err.detail
    if err.extra:
        detail = {"message": err.detail, **err.extra}
    return HTTPException(err.status_code, detail)


@router.get("/pending")
def pending(limit: int = 50, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    return svc.pending(db, min(max(limit, 1), 200), max(offset, 0))


@router.post("/run", dependencies=_decide)
def run_now(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict:
    """
    ปุ่ม "ตรวจข้อมูลล่าสุด" ของผู้ดูแล — ตรรกะเดียวกับงานตั้งเวลาทุกข้อ

    ดึงข้อมูลแล้วใส่คิวรอตรวจเท่านั้น ไม่เผยแพร่อะไรเอง และถ้าเว็บคณะล่มจะหยุด
    โดยไม่แก้ข้อมูลใด ๆ (กฎเดียวกับปุ่มดึงข่าวที่ใช้อยู่)
    """
    return svc.run_sync(db, user.email)


# ต้องประกาศก่อน /{staging_id} — ไม่งั้นเส้นทางนั้นกินคำว่า "runs" ไปเป็น uuid แล้ว 422
@router.get("/runs")
def run_history(limit: int = 20, db: Session = Depends(get_db)) -> list[dict]:
    """
    ประวัติการตรวจย้อนหลัง — ทั้งรอบของ cron และรอบที่ผู้ดูแลกดปุ่ม

    คำเตือนของงานตั้งเวลา (สาขาที่หายจากหน้ารายการ · หน้าที่อ่านไม่สำเร็จ) เดิมอยู่แค่
    ใน log บนเครื่องเซิร์ฟเวอร์ ซึ่งคนที่ต้องตรวจข้อมูลเปิดดูไม่ได้ · เส้นทางนี้คือที่ที่
    เปิดดูย้อนหลังได้จากหน้าแอดมิน
    """
    return svc.runs(db, min(max(limit, 1), 100))


@router.get("/proposals")
def proposals(db: Session = Depends(get_db)) -> list[dict]:
    """ข้อเสนอการจับคู่ของหน้าที่ยังไม่ผูก — เป็นข้อเสนอเท่านั้น ไม่ได้ผูกให้"""
    return svc.proposals(db)


@router.get("/links")
def links(db: Session = Depends(get_db)) -> list[dict]:
    return svc.links(db)


@router.post("/links", dependencies=_decide)
def confirm_link(payload: LinkIn, db: Session = Depends(get_db),
                 user: User = Depends(require_admin)) -> dict:
    try:
        return svc.confirm_link(db, payload.source_program_id, payload.site_course_id,
                                payload.level_th, user.email, payload.note)
    except svc.SyncError as e:
        raise _fail(e) from None


@router.get("/history/{course_id}")
def history(course_id: uuid.UUID, limit: int = 50, db: Session = Depends(get_db)) -> list[dict]:
    return svc.history(db, course_id, min(max(limit, 1), 200))


@router.post("/history/{history_id}/revert", dependencies=_decide)
def revert(history_id: uuid.UUID, db: Session = Depends(get_db),
           user: User = Depends(require_admin)) -> dict:
    try:
        return svc.revert(db, history_id, user.email)
    except svc.SyncError as e:
        raise _fail(e) from None


@router.get("/{staging_id}")
def detail(staging_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    try:
        return svc.detail(db, staging_id)
    except svc.SyncError as e:
        raise _fail(e) from None


@router.post("/{staging_id}/approve", dependencies=_decide)
def approve(staging_id: uuid.UUID, payload: NoteIn, db: Session = Depends(get_db),
            user: User = Depends(require_admin)) -> dict:
    try:
        return svc.approve(db, staging_id, user.email, payload.note)
    except svc.SyncError as e:
        raise _fail(e) from None


@router.post("/{staging_id}/reject", dependencies=_decide)
def reject(staging_id: uuid.UUID, payload: NoteIn, db: Session = Depends(get_db),
           user: User = Depends(require_admin)) -> dict:
    try:
        return svc.reject(db, staging_id, user.email, payload.note)
    except svc.SyncError as e:
        raise _fail(e) from None
