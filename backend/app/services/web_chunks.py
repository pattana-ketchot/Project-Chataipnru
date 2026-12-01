"""
ชิ้นข้อความของหน้าเว็บคณะที่แชตค้นได้ (web.page_chunks — migration 014)

รุ่นนี้มีแหล่งเดียวคือข่าว SCI Connect ที่ระบบดึงมาเก็บใน web.external_news อยู่แล้ว
`refresh()` ทำให้ web.page_chunks เป็นสำเนาของข่าวชุดปัจจุบัน: แบ่งข้อความ ทำ embedding
ด้วยโมเดลตัวเดียวกับที่แชตใช้แปลงคำถาม แล้วเขียนลงตาราง

ไม่ดึงเว็บเอง — ข้อความมาจากแถวของ web.external_news ที่งานดึงข่าวอ่านมาจาก URL จริง
`source_url` จึงเป็น URL ที่ข้อความนั้นถูกอ่านมา ไม่ใช่ค่าที่ประกอบขึ้นภายหลัง

ดูการออกแบบใน docs/WEBSITE_SOURCE_DESIGN_2569-11-30.md
"""
from __future__ import annotations

import hashlib
import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings

logger = logging.getLogger("course_advisor")

SOURCE_KIND = "sci_connect"
# หน้าเว็บที่ยอมให้เป็นที่มาได้ต้องอยู่บนเว็บคณะเท่านั้น (ด่านเดียวกับ routes/web_compat.py)
FACULTY_URL_PREFIX = "https://sci.pnru.ac.th/"

# ค่าเดียวกับตัวแบ่งเอกสารหลักสูตร (pipeline/chunker.py) — คัดค่ามาเพราะ image ของ
# backend ไม่ได้คัดลอก pipeline เข้าไป
CHUNK_SIZE_CHARS = 1000
CHUNK_OVERLAP_CHARS = 150
# ระยะที่ยอมถอยหลังเพื่อหาช่องว่างตัดให้พอดีคำ ไม่เจอก็ตัดตรง ๆ (ข้อความไทยอาจไม่มีช่องว่าง)
_BREAK_SEARCH_WINDOW = 120


def enabled() -> bool:
    """สวิตช์ WEB_SOURCES — ค่าอื่นนอกจาก on (รวมค่าที่พิมพ์ผิด) คือปิด"""
    return (get_settings().web_sources or "").strip().lower() == "on"


def split_text(content: str, size: int = CHUNK_SIZE_CHARS,
               overlap: int = CHUNK_OVERLAP_CHARS) -> list[str]:
    """แบ่งข้อความยาวเป็นชิ้นราว `size` ตัวอักษร ซ้อนกัน `overlap` · ข้อความสั้นได้ชิ้นเดียว"""
    content = (content or "").strip()
    if not content:
        return []
    if len(content) <= size:
        return [content]
    pieces: list[str] = []
    start = 0
    while True:
        end = min(start + size, len(content))
        if end < len(content):
            cut = content.rfind(" ", max(end - _BREAK_SEARCH_WINDOW, start + 1), end)
            if cut > start:
                end = cut
        pieces.append(content[start:end].strip())
        if end >= len(content):
            break
        # max(...) กันวนไม่จบเมื่อผู้เรียกส่ง overlap ใหญ่เกินชิ้น
        start = max(end - overlap, start + 1)
    return [p for p in pieces if p]


def page_text(title: str, published_text: str | None, description: str | None) -> str:
    """ข้อความทั้งหน้าของข่าวหนึ่งรายการ — ชื่อข่าว วันที่ตามที่เว็บแสดง แล้วเนื้อความ"""
    parts = [(title or "").strip()]
    if (published_text or "").strip():
        parts.append(f"เผยแพร่ {published_text.strip()}")
    if (description or "").strip():
        parts.append(description.strip())
    return "\n".join(p for p in parts if p)


def version_part(db: Session) -> str:
    """
    ส่วนที่ต่อท้ายกุญแจรุ่นของแคชคำตอบเมื่อ WEB_SOURCES=on

    ข่าวเข้าใหม่หรือถูกลบต้องทำให้คำตอบที่เก็บไว้ (รวมคำตอบว่า "นอกขอบเขต") หมดอายุ
    ไม่งั้นคำถามข่าวที่เคยถูกปฏิเสธจะได้คำตอบเดิมจากแคชไปเรื่อย ๆ · ตารางยังไม่มีก็คืน
    ค่าคงที่ ไม่ทำให้คำถามล้ม (SAVEPOINT เหตุผลเดียวกับ vector_search.search_web_chunks)
    """
    try:
        with db.begin_nested():
            row = db.execute(
                text("SELECT count(*), coalesce(max(created_at), 'epoch') "
                     "FROM web.page_chunks WHERE is_active")
            ).one()
        return f"/w{row[0]}@{row[1].isoformat()}"
    except Exception:  # noqa: BLE001
        return "/w-"


def refresh(db: Session, embed=None) -> dict:
    """
    ทำให้ web.page_chunks ตรงกับข่าวชุดปัจจุบันใน web.external_news · คืนจำนวนที่ทำ

        ข้อความเท่าเดิม (sha256 ตรง)   ข้าม ไม่ทำ embedding ซ้ำ
        ข้อความเปลี่ยนหรือเป็นข่าวใหม่   แทนชิ้นของ URL นั้นทั้งชุด
        URL ที่ไม่อยู่ในข่าวแล้ว          ลบชิ้นทิ้ง (ข่าวที่เกิน 15 รายการถูกลบจากต้นทางของเรา)

    ทำ embedding ให้ครบทั้งหน้าก่อนแตะตาราง และ commit ทีละหน้า — โมเดลล่มกลางทาง
    หน้าที่ทำเสร็จแล้วยังอยู่ หน้าที่ล้มยังเป็นชิ้นชุดเดิม รอบหน้าทำต่อได้เอง

    `embed` รับข้อความคืนเวกเตอร์ · ไม่ส่งมา = ตัวเดียวกับที่แชตใช้แปลงคำถาม
    (connector.embed ของ get_llm_connector) เวกเตอร์ของข่าวกับของคำถามจึงมาจากโมเดลเดียวกัน
    """
    if embed is None:
        from app.services.llm_client import get_llm_connector

        embed = get_llm_connector().embed

    news = db.execute(text(
        "select title, description, detail_url, published_text, published_at, synced_at "
        "from web.external_news"
    )).mappings().all()
    have = {r["source_url"]: r["content_sha256"] for r in db.execute(
        text("select distinct source_url, content_sha256 from web.page_chunks "
             "where source_kind = :kind"),
        {"kind": SOURCE_KIND},
    ).mappings().all()}

    counts = {"news": len(news), "unchanged": 0, "pages_written": 0, "chunks_written": 0,
              "pages_deleted": 0, "skipped": 0, "failed": 0}
    keep: set[str] = set()
    for item in news:
        url = (item["detail_url"] or "").strip()
        title = (item["title"] or "").strip()
        if not url.startswith(FACULTY_URL_PREFIX) or not title:
            counts["skipped"] += 1
            continue
        keep.add(url)
        body = page_text(title, item["published_text"], item["description"])
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if have.get(url) == digest:
            counts["unchanged"] += 1
            continue
        try:
            pieces = split_text(body)
            vectors = [embed(piece) for piece in pieces]
            db.execute(text("delete from web.page_chunks where source_url = :url"), {"url": url})
            for index, (piece, vector) in enumerate(zip(pieces, vectors)):
                db.execute(
                    text("""insert into web.page_chunks
                            (source_kind, source_url, page_title, published_text, published_at,
                             fetched_at, content_sha256, chunk_index, content, embedding)
                            values (:kind, :url, :title, :published_text, :published_at,
                                    coalesce(:fetched_at, now()), :sha, :index, :content,
                                    cast(:embedding as vector))"""),
                    {"kind": SOURCE_KIND, "url": url, "title": title,
                     "published_text": item["published_text"],
                     "published_at": item["published_at"],
                     # เวลาที่งานดึงข่าวอ่านข้อความนี้จาก URL จริง ไม่ใช่เวลาที่ทำ embedding
                     "fetched_at": item["synced_at"],
                     "sha": digest, "index": index, "content": piece,
                     "embedding": str(list(vector))},
                )
            db.commit()
        except Exception:  # noqa: BLE001 — หน้าเดียวล้มต้องไม่พาหน้าอื่นล้ม
            db.rollback()
            counts["failed"] += 1
            logger.warning("ทำชิ้นข้อความของข่าวไม่สำเร็จ: %s", url, exc_info=True)
            continue
        counts["pages_written"] += 1
        counts["chunks_written"] += len(pieces)

    stale = [url for url in have if url not in keep]
    if stale:
        db.execute(
            text("delete from web.page_chunks where source_kind = :kind and source_url = any(:urls)"),
            {"kind": SOURCE_KIND, "urls": stale},
        )
        db.commit()
        counts["pages_deleted"] = len(stale)
    return counts


# ── คำถามว่า "มีข่าวอะไรบ้าง" -> ตอบจากรายการข่าวในฐานข้อมูลตรง ๆ ───────────
#
# การค้นด้วยความใกล้เคียงหาข่าวจากคำว่า "ข่าวล่าสุด" ไม่เจอ เพราะไม่มีข่าวชิ้นไหนเขียนคำนี้
# (วัดจริง 1 ธ.ค. 2569: ได้คำตอบว่าไม่พบข้อมูล) ทั้งที่ระบบรู้รายการข่าวทั้งหมดอยู่แล้ว
# เหตุผลเดียวกับรายชื่อหลักสูตรใน services/program_list.py
_NEWS_WORDS = ("ข่าว", "ประชาสัมพันธ์")
_NEWS_LIST_HINTS = ("ล่าสุด", "อะไรบ้าง", "มีอะไร", "ใหม่", "ช่วงนี้", "ตอนนี้", "เร็วๆ นี้", "เร็ว ๆ นี้")
NEWS_LIST_LIMIT = 5


def asks_for_news_list(text_in: str) -> bool:
    return any(w in text_in for w in _NEWS_WORDS) and any(h in text_in for h in _NEWS_LIST_HINTS)


def news_list_answer(db: Session, limit: int = NEWS_LIST_LIMIT) -> tuple[str, list[dict]] | None:
    """
    (ข้อความคำตอบ, รายการที่มาชนิดเว็บ) ของข่าวล่าสุด — ไม่มีข่าวหรืออ่านไม่ได้คืน None

    ชื่อข่าว วันที่ และ URL อ่านจากแถวของ web.page_chunks ทุกค่า ไม่ผ่านโมเดล
    """
    try:
        with db.begin_nested():
            rows = db.execute(text("""
                SELECT source_url, page_title, published_text, fetched_at
                  FROM web.page_chunks
                 WHERE is_active AND chunk_index = 0
                 ORDER BY published_at DESC NULLS LAST, page_title
                 LIMIT :n"""), {"n": limit}).mappings().all()
    except Exception:  # noqa: BLE001 — ตารางยังไม่มี = ให้คำถามไหลไปทางเดิม
        logger.warning("อ่านรายการข่าวจาก web.page_chunks ไม่สำเร็จ", exc_info=True)
        return None
    rows = [r for r in rows if (r["source_url"] or "").startswith(FACULTY_URL_PREFIX)]
    if not rows:
        return None
    lines = [f"ข่าวล่าสุดจากเว็บไซต์คณะ {len(rows)} รายการ"]
    sources = []
    for i, r in enumerate(rows, 1):
        when = f" (เผยแพร่ {r['published_text']})" if r["published_text"] else ""
        lines.append(f"{i}. {r['page_title']}{when}")
        fetched = r["fetched_at"]
        sources.append({
            "type": "web", "url": r["source_url"], "title": r["page_title"],
            "published_text": r["published_text"],
            "fetched_at": fetched.isoformat() if hasattr(fetched, "isoformat") else fetched,
            "answer_coverage": None, "document_id": None,
        })
    lines.append("\nที่มา: เว็บไซต์คณะวิทยาศาสตร์และเทคโนโลยี (กดปุ่มใต้คำตอบเพื่ออ่านข่าวฉบับเต็ม)")
    return "\n".join(lines), sources
