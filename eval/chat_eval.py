"""
ประเมินคุณภาพ /chat ด้วยชุดคำถามใน eval/questions.json

    EVAL_EMAIL=someone@example.com python -m eval.chat_eval --api http://127.0.0.1:9000/

ปรับใหญ่ 13 ต.ค. 2569 — เปลี่ยนหลักคิดสามเรื่อง

1. **ไม่สมัครบัญชีเองอีกต่อไป**
   เดิมสมัครบัญชีใหม่ทุกครั้งที่รัน ทำให้มีบัญชี eval-* ค้างในระบบจริง 33 บัญชี
   ตอนนี้ต้องมีบัญชีอยู่ก่อนแล้ว และคนเป็นผู้สร้างบัญชีนั้นเองโดยรู้ตัวว่าสร้างที่ไหน
   **การเช็กว่าเป็น localhost ไม่ใช่หลักฐานว่าเป็นฐานทดสอบ** เพราะ localhost อาจ
   เป็นปลายอุโมงค์ที่วิ่งไปฐานจริงได้ จึงไม่ใช้เกณฑ์นั้นเลย

2. **แยกคะแนนเป็น 4 ชนิด ไม่รวมเป็นตัวเลขเดียว**
   พฤติกรรมการตอบ · ความถูกต้องของเนื้อหา · ความถูกต้องของแหล่งอ้างอิง ·
   และข้อผิดพลาดของบริการ ซึ่ง **ไม่นับเป็นข้อที่ตอบผิด** เพราะคนละสาเหตุกัน

3. **บันทึกบริบทของการวัดไว้ในไฟล์ผล**
   เวลา รุ่นโค้ด ชุดคำถาม โมเดล และจำนวนข้อที่ประเมินครบ เพื่อไม่ให้เอาผลข้ามรุ่น
   มาอ้างกันอีก (ผล 116/118 เดิมเป็นรุ่น v16 วันที่ 10 ก.ย. 2569 ไม่ใช่รุ่นปัจจุบัน)

เรื่องความปลอดภัย
  - รหัสผ่านรับทาง env `EVAL_PASSWORD` หรือพิมพ์แบบซ่อนตอนรัน **ไม่มีตัวเลือก --password**
  - ไม่พิมพ์ access token หรือ refresh token ออกจอหรือลงไฟล์ผลเลย
  - ต่ออายุ token อัตโนมัติ และ **ออกจากระบบใน finally เสมอ** แม้จะล้มกลางคัน
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

EVAL_VERSION = "2569-10-13"

_DENY_MARKERS = ("ไม่พบข้อมูล", "ไม่มีข้อมูล", "ไม่ได้ระบุ", "ไม่มีการกล่าวถึง", "ไม่ได้กล่าวถึง", "ยังตอบให้ไม่ได้")
_GUESS_MARKERS = ("โดยทั่วไป", "โดยปกติ", "มักจะ", "ทั่วๆ ไป", "สามารถสรุปความแตกต่าง")
_LONG_REPLY = 250  # ตัวอักษร
_DEGRADED_MARKERS = ("ระบบหลักตอบไม่ได้ชั่วคราว", "ยังเขียนคำอธิบายประกอบให้ไม่ได้",
                     "ระบบตอบไม่ได้ในขณะนี้")

# ต่ออายุ access token ก่อนหมดอายุจริง (ฝั่งเซิร์ฟเวอร์ตั้งไว้ 30 นาที)
_REFRESH_EVERY_SECONDS = 20 * 60


class ServiceError(RuntimeError):
    """บริการตอบไม่ได้ — คนละเรื่องกับคำตอบที่ไม่ผ่านเกณฑ์"""

    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


class FatalServiceError(ServiceError):
    """หนักพอที่จะหยุดทั้งชุด เพราะวัดต่อไปก็ไม่ใช่คะแนนของระบบที่ทำงานปกติ"""


# ───────────────────────── การจัดประเภทคำตอบ ─────────────────────────


def classify(reply: str, status: str) -> str:
    """จัดประเภทคำตอบเป็น answered / not_found / refuse / small_talk / hallucinated"""
    if status == "small_talk":
        return "small_talk"
    if status == "out_of_scope":
        return "refuse"
    if status == "not_found":
        return "not_found"
    denied = any(m in reply for m in _DENY_MARKERS)
    guessed = any(m in reply for m in _GUESS_MARKERS)
    if denied and (len(reply) > _LONG_REPLY or guessed):
        return "hallucinated"
    if denied:
        return "not_found"
    if guessed:
        return "hallucinated"
    return "answered"


def question_and_expectation(item, group_expect: str) -> tuple[str, str, dict]:
    """คืน (คำถาม, ผลที่คาดหวังของข้อนั้น, เกณฑ์เนื้อหา/แหล่งอ้างอิงถ้ามี)"""
    if isinstance(item, str):
        return item, group_expect, {}
    gold = {k: item[k] for k in ("must_contain", "must_not_contain", "source", "source_all",
                                 "source_title", "source_pages", "verified",
                                 "verified_content", "verified_source") if k in item}
    return item["q"], item.get("expect", group_expect), gold


def is_verified(gold: dict, part: str = "") -> bool:
    """
    คำตอบอ้างอิงที่ยังไม่ได้ยืนยันกับเอกสารต้นฉบับ **ห้ามเอามาให้คะแนน**

    แยกเป็นสองส่วนเพราะยืนยันได้คนละเวลา
      verified_content — ตัวเลขหรือข้อความในคำตอบ ยืนยันได้ทันทีจากเอกสาร
      verified_source  — เลขหน้าและเอกสารที่อ้าง ยืนยันได้ก็ต่อเมื่อรู้แล้วว่า
                         ระบบเก็บเลขหน้าแบบไหน (หน้าของไฟล์ PDF หรือเลขที่พิมพ์
                         บนกระดาษ ซึ่งต่างกันได้หลายหน้า)

    ถ้าไม่ได้แยกไว้ จะใช้ค่า verified ตัวเดียวกับทั้งสองส่วน
    """
    if part and part in gold:
        return gold.get(part) is True
    if part:
        legacy = gold.get("verified")
        return legacy is True
    return gold.get("verified") is True


def _missing_requirements(reply: str, need: list) -> list[str]:
    """
    ข้อกำหนดที่คำตอบยังไม่ผ่าน · สมาชิกที่เป็น **รายการ** = ผ่านเมื่อมีคำใดคำหนึ่ง

    เอกสาร มคอ. เขียนหน่วยกิตรวมว่า "ไม่น้อยกว่า" แต่คำตอบที่รักษาความหมายไว้อาจ
    เขียนว่า "อย่างน้อย" หรือ "ขั้นต่ำ" ซึ่งถูกต้องเท่ากัน การบังคับถ้อยคำเดียวจะนับ
    คำตอบที่ถูกว่าตก — เกณฑ์นี้วัดความหมาย ไม่ได้วัดการลอกถ้อยคำ

    เขียนเป็น ["124", ["ไม่น้อยกว่า", "อย่างน้อย"]] = ต้องมี 124 และต้องมีคำใดคำหนึ่ง
    """
    missing: list[str] = []
    for item in need:
        if isinstance(item, (list, tuple)):
            if not any(str(alt) in reply for alt in item):
                missing.append("(" + " หรือ ".join(map(str, item)) + ")")
        elif str(item) not in reply:
            missing.append(str(item))
    return missing


# ชื่อช่องเลขหน้าที่รับได้ในบล็อก evidence — ช่องใดช่องหนึ่งก็พอ
#   pdf_page      หน้าของไฟล์ PDF นับจาก 1 (รูปแบบที่ gold ปัจจุบันใช้ และตรงกับที่ระบบเก็บ)
#   printed_page  เลขที่พิมพ์บนกระดาษ ใช้กำกับไว้ให้คนอ่านเทียบ ไม่ใช่ค่าที่ระบบใช้
#   page          ชื่อเดิมสมัยที่ยังไม่แยกสองแบบ ยังรับไว้เพื่อไม่ให้ gold เก่าพัง
_EVIDENCE_PAGE_KEYS = ("pdf_page", "page", "printed_page")


def evidence_warnings(gold: dict) -> list[str]:
    """
    คำเตือนเมื่อข้อที่ติ๊ก verified แล้วแต่หลักฐานไม่ครบ · คืนรายการว่าง = ครบ

    รับ evidence ได้สองรูปแบบ
        dict        หลักฐานฉบับเดียว
        list[dict]  หลักฐานหลายฉบับ — คำตอบที่ครอบสองฉบับต้องมีหลักฐานทั้งสองฉบับ
                    (เช่นคำถามคณิตศาสตร์ที่ไม่ระบุปี ระบบตอบทั้ง ma69.pdf และ ma64.pdf)
    ตรวจทีละรายการ เพราะการเก็บหลักฐานไว้ฉบับเดียวแล้วทิ้งอีกฉบับ ทำให้ไม่มีใครรู้ว่า
    ตัวเลขของฉบับที่สองมาจากไหน

    เดิมฟังก์ชันนี้เขียนรวมอยู่ใน main() และเรียก ev.get() ตรง ๆ จึงล้มด้วย
    AttributeError ทันทีที่ gold เปลี่ยนมาใช้รายการ — ล้มก่อนถึงขั้นล็อกอิน
    """
    raw = gold.get("evidence")
    label = str(gold.get("q", ""))[:40]
    # แยก "ไม่มีบล็อกหลักฐานเลย" ออกจาก "มีแต่กรอกไม่ครบ" เพราะสองอย่างนี้ต้องแก้ต่างกัน
    if not raw:
        return [f"'{label}…' ติ๊ก verified แล้วแต่ไม่มีบล็อก evidence เลย"]

    entries = [raw] if isinstance(raw, dict) else raw
    if not isinstance(entries, list) or not entries:
        return [f"'{label}…' บล็อก evidence ไม่ใช่ dict หรือ list ที่มีข้อมูล"]

    out: list[str] = []
    for i, ev in enumerate(entries, start=1):
        where = f"'{label}…' หลักฐานรายการที่ {i}" if len(entries) > 1 else f"'{label}…'"
        if not isinstance(ev, dict):
            out.append(f"{where} ไม่ใช่ข้อมูลแบบ dict")
            continue
        missing = [k for k in ("file", "quote") if not ev.get(k)]
        if not any(ev.get(k) for k in _EVIDENCE_PAGE_KEYS):
            missing.append(" หรือ ".join(_EVIDENCE_PAGE_KEYS))
        if missing:
            out.append(f"{where} ขาดหลักฐาน {', '.join(missing)}")
    return out


def check_content(reply: str, gold: dict) -> tuple[str, str]:
    """
    ตรวจเนื้อหาคำตอบกับคำตอบอ้างอิง คืน (ผล, เหตุผล)

    ผลเป็น pass / fail / unverified / no_gold
      no_gold     = ไม่มีเกณฑ์สำหรับข้อนี้
      unverified  = มีเกณฑ์ แต่ยังไม่ได้ยืนยันกับเอกสาร จึงไม่นับคะแนน
    """
    need = gold.get("must_contain") or []
    avoid = gold.get("must_not_contain") or []
    if not need and not avoid:
        return "no_gold", ""
    if not is_verified(gold, "verified_content"):
        return "unverified", "เนื้อหายังไม่ได้ยืนยันกับเอกสารต้นฉบับ"
    missing = _missing_requirements(reply, need)
    present = [s for s in avoid if str(s) in reply]
    if missing:
        return "fail", "ขาด: " + ", ".join(missing[:3])
    if present:
        return "fail", "มีสิ่งที่ต้องไม่มี: " + ", ".join(present[:3])
    return "pass", ""


def _source_constraints(gold: dict) -> list[dict]:
    """
    เงื่อนไขแหล่งอ้างอิงแบบ **ทางเลือก** — ตรงข้อใดข้อหนึ่งก็ผ่าน

    ใช้กับคำถามที่มีเอกสารรองรับได้มากกว่าหนึ่งทาง
    คำถามที่คำตอบต้องอ้างให้ครบทุกฉบับใช้คีย์ source_all แทน (ดู _source_requirements)
    """
    raw = gold.get("source")
    if isinstance(raw, list) and raw:
        return [c for c in raw if isinstance(c, dict)]
    legacy = {}
    if gold.get("source_title"):
        legacy["title_contains"] = gold["source_title"]
    if gold.get("source_pages"):
        legacy["pages"] = gold["source_pages"]
    return [legacy] if legacy else []


def _source_requirements(gold: dict) -> list[dict]:
    """
    เงื่อนไขแหล่งอ้างอิงแบบ **ต้องตรงทุกข้อ** — ใช้คีย์ source_all

    คำตอบที่ครอบหลายฉบับต้องอ้างถูกทุกฉบับ เช่นคำถามคณิตศาสตร์ที่ไม่ระบุปี ระบบตอบ
    ทั้งฉบับ 2569 และ 2564 การอ้างถูกแค่ฉบับเดียวไม่ใช่คำตอบที่ตรวจสอบได้ครบ

    แยกคีย์ออกจาก source เพราะสองอย่างนี้ความหมายตรงข้ามกัน ถ้าใช้คีย์เดียวแล้ว
    เปลี่ยนความหมายไปเป็น "ต้องครบ" ข้อเดิมที่เขียนไว้แบบทางเลือกจะกลายเป็นตกทั้งหมด
    """
    raw = gold.get("source_all")
    if isinstance(raw, list) and raw:
        return [c for c in raw if isinstance(c, dict)]
    return []


def reference_entries(data: dict) -> tuple[list[dict], str]:
    """
    รายการอ้างอิงในรูปแบบเดียวกัน ไม่ว่าคำตอบจะมาจากทางไหน · คืน (รายการ, ชื่อช่องที่ใช้)

    ระบบมีสองเส้นทางสร้างคำตอบ และบอกที่มาคนละช่องกัน
      citations  คำตอบจากการค้นเอกสาร (RAG) — มี course_id, ชื่อหลักสูตร, เลขหน้า
      sources    คำตอบจากฐานข้อมูลหลักสูตร (STRUCTURED_ANSWERS=on) — มีชื่อไฟล์ด้วย
                 และ citations จะว่างเสมอ เพราะไม่ได้ค้นเอกสาร
      source     ฉบับเดียวสำหรับปุ่มเปิดเอกสาร มีแค่ document_id กับ page_start

    ถ้าอ่านแต่ citations จะสรุปผิดว่า "ไม่มีแหล่งอ้างอิง" ทั้งที่ที่มาอยู่ในอีกช่อง
    """
    if cits := (data.get("citations") or []):
        return [{"course_id": c.get("course_id"), "course_title": c.get("course_title"),
                 "page_start": c.get("page_number"), "page_end": c.get("page_number"),
                 "file": None} for c in cits], "citations"
    if srcs := (data.get("sources") or []):
        return [{"course_id": s.get("course_id"), "course_title": s.get("course_title"),
                 "page_start": s.get("page_start"), "page_end": s.get("page_end"),
                 "file": s.get("file")} for s in srcs], "sources"
    single = data.get("source")
    if isinstance(single, dict) and single:
        return [{"course_id": None, "course_title": None,
                 "page_start": single.get("page_start"), "page_end": single.get("page_start"),
                 "file": None, "document_id": single.get("document_id")}], "source"
    return [], ""


def _pages_of(entry: dict) -> list[int]:
    """
    เลขหน้าที่รายการนี้ครอบ — ช่วงหน้าจาก sources ต้องกางออกก่อนเทียบ

    รับได้ทั้งสองรูปแบบ: page_number ของ citations และ page_start/page_end ของ sources
    เพื่อให้เรียก check_citations ด้วยรายการดิบจาก API ตรงๆ ก็ยังได้
    """
    if entry.get("page_start") is None and entry.get("page_number") is not None:
        return [entry["page_number"]]
    start, end = entry.get("page_start"), entry.get("page_end")
    if start is None:
        return []
    if end is None or end < start:
        return [start]
    return list(range(start, end + 1))


def _citation_matches(cit: dict, want: dict) -> tuple[bool, str]:
    """เงื่อนไขทุกข้อต้องตรงในรายการอ้างอิง **รายการเดียวกัน**"""
    title = str(cit.get("course_title") or "")
    pages = _pages_of(cit)
    course_id = str(cit.get("course_id") or "")
    file = str(cit.get("file") or "")

    if want.get("course_id"):
        if not course_id:
            return False, "รายการอ้างอิงไม่มี course_id ให้ตรวจ"
        if course_id != str(want["course_id"]):
            return False, "course_id ไม่ตรง"
    # ชื่อไฟล์แยกสองฉบับที่หน่วยกิตเท่ากันได้ (cs61.pdf กับ cs66.pdf เป็น 130 ทั้งคู่)
    # และยืนยันได้จากเอกสารต้นฉบับโดยไม่ต้องถามค่าใดจากระบบที่กำลังประเมิน
    if want.get("file_contains"):
        if not file:
            return False, "รายการอ้างอิงไม่มีชื่อไฟล์ให้ตรวจ"
        if want["file_contains"] not in file:
            return False, "ชื่อไฟล์ไม่ตรง"
    if want.get("title_contains") and want["title_contains"] not in title:
        return False, "ชื่อหลักสูตรไม่ตรง"
    if want.get("pages"):
        if not pages:
            return False, "รายการนี้ไม่มีเลขหน้า"
        if not any(p in want["pages"] for p in pages):
            return False, "เลขหน้าไม่อยู่ในช่วงที่คาด"
    return True, ""


def check_citations(citations: list, gold: dict) -> tuple[str, str]:
    """
    ตรวจว่าอ้างอิงเอกสารและเลขหน้าถูกไหม คืน (ผล, เหตุผล)

    **เงื่อนไขทุกข้อของหนึ่ง want ต้องตรงในรายการอ้างอิงรายการเดียวกัน**

    ของเดิมตรวจแยกกัน — ชื่อหลักสูตรตรงจากรายการหนึ่ง และเลขหน้าตรงจากอีกรายการหนึ่ง
    ก็ผ่าน ซึ่งแปลว่า "อ้างชื่อหลักสูตรถูกจากเอกสาร ก. และเลขหน้าถูกจากเอกสาร ข."
    ถูกนับว่าถูกต้อง ทั้งที่ไม่มีเอกสารไหนสนับสนุนคำตอบจริง

    ความสัมพันธ์ระหว่างหลาย want ขึ้นกับคีย์ที่ใช้
        source      ตรงข้อใดข้อหนึ่งก็ผ่าน (ทางเลือก)
        source_all  ต้องตรงทุกข้อ (คำตอบครอบหลายฉบับ ต้องอ้างถูกครบ)
    ใส่ทั้งสองคีย์ได้ ต้องผ่านทั้งสองแบบ

    รับรายการที่ผ่าน reference_entries() มาแล้ว จึงใช้ได้ทั้งคำตอบจากการค้นเอกสาร
    และคำตอบจากฐานข้อมูลหลักสูตร
    """
    alternatives = _source_constraints(gold)
    required = _source_requirements(gold)
    if not alternatives and not required:
        return "no_gold", ""
    if not is_verified(gold, "verified_source"):
        return "unverified", "แหล่งอ้างอิงยังไม่ได้ยืนยัน (ยังไม่รู้ว่าระบบเก็บเลขหน้าแบบไหน)"
    if not citations:
        return "fail", "ไม่มีรายการอ้างอิงเลย (ทั้ง citations, sources และ source ว่าง)"

    # ทางเลือก: ข้อใดข้อหนึ่งตรงก็พอ · ที่ต้องครบ: ทุกข้อต้องตรง
    # ข้อที่ไม่ตรงถูกอธิบายเหตุผลด้านล่างเหมือนกันทั้งสองแบบ
    unmatched = [w for w in required if not any(_citation_matches(c, w)[0] for c in citations)]
    if alternatives and not any(_citation_matches(c, w)[0] for w in alternatives for c in citations):
        unmatched = alternatives + unmatched

    reasons: list[str] = []
    for want in unmatched:
        # ไม่มีรายการไหนตรงครบ — อธิบายว่าตรงบางส่วนที่ไหนบ้าง เพื่อให้เห็นกรณี
        # ที่ชื่อกับหน้ามาจากคนละเอกสาร
        partial_title = [str(c.get("course_title") or "") for c in citations
                         if want.get("title_contains") and want["title_contains"] in str(c.get("course_title") or "")]
        partial_page = [p for c in citations for p in _pages_of(c)
                        if want.get("pages") and p in want["pages"]]
        partial_file = [str(c.get("file") or "") for c in citations
                        if want.get("file_contains") and want["file_contains"] in str(c.get("file") or "")]
        if (partial_title or partial_file) and partial_page:
            reasons.append("เอกสารกับเลขหน้าตรง แต่มาจากคนละรายการกัน")
        elif partial_title or partial_file:
            pages = sorted({p for c in citations for p in _pages_of(c)})
            reasons.append(f"เอกสารตรงแต่เลขหน้าไม่ตรง (หน้าที่อ้าง: {pages})")
        elif partial_page:
            reasons.append("เลขหน้าตรงแต่เป็นของเอกสารอื่น")
        else:
            seen = sorted({str(c.get("file") or c.get("course_title") or "") for c in citations})
            reasons.append(f"ไม่พบรายการที่ตรงเลย (อ้างถึง: {', '.join(seen[:3])})")
    if reasons:
        return "fail", " · ".join(dict.fromkeys(reasons))
    return "pass", ""


# ───────────────────────── ตัวเชื่อมกับ API ─────────────────────────


class ChatClient:
    """ดูแล token ให้เอง ต่ออายุเมื่อใกล้หมด และออกจากระบบตอนปิด"""

    def __init__(self, client: httpx.Client, email: str, password: str) -> None:
        self._c = client
        self._email = email
        self._password = password
        self._access = ""
        self._refresh = ""
        self._issued_at = 0.0
        self.refresh_count = 0

    # -- รายงานสถานะโดยไม่เปิดเผยค่า --
    @staticmethod
    def _mask(token: str) -> str:
        return f"<token {len(token)} ตัวอักษร>" if token else "<ไม่มี>"

    def login(self) -> None:
        r = self._c.post("/auth/login", json={"email": self._email, "password": self._password})
        if r.status_code == 429:
            raise FatalServiceError("rate_limited_login", "เข้าสู่ระบบถี่เกินไป รอแล้วลองใหม่")
        if r.status_code != 200:
            raise FatalServiceError("login_failed", f"HTTP {r.status_code}")
        self._store(r)
        print(f"  เข้าสู่ระบบแล้ว · access {self._mask(self._access)}")

    def _store(self, response: httpx.Response) -> None:
        try:
            data = response.json()
            self._access = data["access_token"]
            self._refresh = data["refresh_token"]
        except (ValueError, KeyError) as exc:
            raise FatalServiceError("malformed_auth_response", type(exc).__name__) from exc
        self._issued_at = time.time()

    def refresh(self) -> bool:
        if not self._refresh:
            return False
        r = self._c.post("/auth/refresh", json={"refresh_token": self._refresh})
        if r.status_code != 200:
            return False
        self._store(r)
        self.refresh_count += 1
        print(f"  ต่ออายุ token แล้ว (ครั้งที่ {self.refresh_count})")
        return True

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access}"}

    def ask(self, question: str, attempts: int = 3) -> dict:
        """ถาม /chat หนึ่งคำถาม · โยน ServiceError เมื่อเป็นปัญหาของบริการ"""
        if time.time() - self._issued_at > _REFRESH_EVERY_SECONDS:
            self.refresh()

        last = ""
        for attempt in range(1, attempts + 1):
            try:
                # ไม่ส่ง session_id = เริ่มบทสนทนาใหม่ทุกข้อ ตามสัญญาของ ChatRequest
                r = self._c.post("/chat", headers=self._headers(), json={"message": question})
            except httpx.TimeoutException as exc:
                last = f"timeout {type(exc).__name__}"
                if attempt < attempts:
                    time.sleep(30)
                    continue
                raise ServiceError("timeout", last) from exc
            except httpx.HTTPError as exc:
                last = f"{type(exc).__name__}"
                if attempt < attempts:
                    time.sleep(30)
                    continue
                raise ServiceError("network", last) from exc

            if r.status_code == 401:
                # token หมดอายุระหว่างรัน — ต่ออายุแล้วลองใหม่ ไม่นับเป็นข้อที่ตก
                if self.refresh():
                    continue
                raise FatalServiceError("unauthorized", "ต่ออายุ token ไม่สำเร็จ")
            if r.status_code == 429:
                if attempt < attempts:
                    print("      (ชนเพดานคำขอของชุดประเมินเอง รอ 60 วินาทีแล้วถามต่อ)")
                    time.sleep(60)
                    continue
                raise ServiceError("rate_limited", "HTTP 429 ซ้ำหลายครั้ง")
            if r.status_code == 503:
                raise FatalServiceError("unavailable", "HTTP 503")
            if r.status_code >= 500:
                last = f"HTTP {r.status_code}"
                if attempt < attempts:
                    time.sleep(30)
                    continue
                raise ServiceError("server_error", last)
            if r.status_code != 200:
                raise ServiceError("http_error", f"HTTP {r.status_code}")

            try:
                data = r.json()
            except ValueError as exc:
                raise ServiceError("malformed_json", type(exc).__name__) from exc
            missing = [k for k in ("reply", "status", "top_score", "session_id") if k not in data]
            if missing:
                raise ServiceError("malformed_reply", "ขาดฟิลด์ " + ", ".join(missing))
            if any(m in data.get("reply", "") for m in _DEGRADED_MARKERS):
                raise FatalServiceError("degraded", "ระบบตอบข้อความสำรองแทนคำตอบจริง")
            return data

        raise ServiceError("exhausted", last)

    def logout(self) -> str:
        if not self._refresh:
            return "ไม่มี session ให้ปิด"
        try:
            r = self._c.post("/auth/logout", json={"refresh_token": self._refresh})
        except httpx.HTTPError as exc:
            return f"ออกจากระบบไม่สำเร็จ ({type(exc).__name__})"
        finally:
            self._access = ""
            self._refresh = ""
        return "ออกจากระบบแล้ว" if r.status_code in (200, 204) else f"ออกจากระบบไม่สำเร็จ (HTTP {r.status_code})"


# ───────────────────────── การยืนยันปลายทาง ─────────────────────────


def verify_target(client: httpx.Client, api: str) -> dict:
    """
    ยืนยันว่า base_url ชี้ไปที่ API จริง ไม่ใช่หน้าเว็บ และเก็บลายนิ้วมือของปลายทาง

    จุดที่พลาดได้ง่าย: บนเว็บจริง เส้นทาง API อยู่ใต้ /api ถ้าให้ base_url มาแค่
    โดเมน คำขอ /chat จะตกไปที่หน้าเว็บแล้วได้ HTML กลับมา ซึ่งอ่านเป็น JSON ไม่ได้
    """
    info: dict = {"api": api, "host": urlparse(api).hostname or "?"}

    # /auth/login ที่ส่ง body ว่างต้องได้ 422 จาก FastAPI = เส้นทางมีอยู่จริง
    try:
        probe = client.post("/auth/login", json={})
    except httpx.HTTPError as exc:
        raise SystemExit(f"ต่อ {api} ไม่ได้: {type(exc).__name__}")
    if probe.status_code == 404 or "text/html" in probe.headers.get("content-type", ""):
        raise SystemExit(
            f"{api} ไม่ใช่ราก API\n"
            "  - ถ้าเป็นเว็บจริง ต้องใส่ /api ต่อท้าย เช่น https://<โดเมน>/api\n"
            "  - ถ้าเป็นเครื่องตัวเอง ให้ชี้ตรงไปที่พอร์ตของ backend"
        )
    info["login_probe_status"] = probe.status_code

    # ── /chat ตัวจริง หรือถูก Caddy เปลี่ยนเส้นทางไป /chat-web ──
    #
    # Caddyfile ของเว็บจริงมีบล็อก `handle /api/chat { rewrite * /chat-web }` วางไว้
    # ก่อนบล็อก /api/* ดังนั้นคำขอที่ผ่านโดเมนจะไปที่ /chat-web เสมอ ซึ่ง
    #   - คืนข้อความดิบแบบสตรีม ไม่มี status / top_score / citations
    #   - ไม่ต้องเข้าสู่ระบบ ใช้บัญชีกลาง
    #   - **เรียกโมเดลและบันทึกบทสนทนาจริง**
    #
    # ข้อสุดท้ายสำคัญที่สุด การ "ลองยิงดูว่าเป็นเส้นทางไหน" ด้วยข้อความจริง จึงเป็น
    # การสร้างบทสนทนาในฐานข้อมูลโดยที่ยังไม่รู้ด้วยซ้ำว่ากำลังคุยกับระบบไหน
    # ที่นี่จึง **ไม่ส่งข้อความจริงเลย** ใช้ body ว่างซึ่งตกการตรวจรูปแบบก่อนถึงตัวทำงาน

    # 1) ถ้า base_url ลงท้ายด้วย /api แปลว่ากำลังผ่าน Caddy — รู้ผลแน่นอนโดยไม่ต้องยิง
    base_path = (urlparse(api).path or "").rstrip("/")
    if base_path.endswith("/api"):
        raise SystemExit(
            f"{api} เป็นเส้นทางที่ผ่าน Caddy\n"
            "  Caddy เปลี่ยน /api/chat ไปเป็น /chat-web เสมอ ซึ่งเป็นเส้นทางของหน้าเว็บ\n"
            "  ไม่มี status / top_score / citations ให้วัด และจะเรียกโมเดลกับบันทึกบทสนทนาจริง\n"
            "\n"
            "  ชุดประเมินต้องยิงตรงไปที่ backend เช่น\n"
            "      --api http://backend:8000          (จากในเครือข่ายของ compose)\n"
            "      --api http://127.0.0.1:8000        (จากในคอนเทนเนอร์ backend เอง)\n"
            "\n"
            "  ถ้าต้องการซ้อมหน้าเว็บ ให้ใช้เบราว์เซอร์เปิดเว็บจริงแทน ไม่ใช่ชุดประเมินนี้"
        )

    # 2) ดูสเปกของ API ว่ามีเส้นทางอะไรบ้าง — อ่านอย่างเดียว ไม่สร้างอะไร
    try:
        spec = client.get("/openapi.json", timeout=30)
        if spec.status_code == 200:
            paths = (spec.json() or {}).get("paths", {})
            info["has_chat"] = "/chat" in paths
            info["has_chat_web"] = "/chat-web" in paths
            info["route_count"] = len(paths)
    except (httpx.HTTPError, ValueError):
        info["has_chat"] = None

    # 3) ยิง /chat ด้วย body ว่าง — ตกการตรวจรูปแบบตั้งแต่ต้น ไม่เรียกโมเดล ไม่เขียนข้อมูล
    try:
        chat_probe = client.post("/chat", json={}, timeout=30)
    except httpx.HTTPError as exc:
        raise SystemExit(f"เรียก {api}/chat ไม่ได้: {type(exc).__name__}")
    ctype = chat_probe.headers.get("content-type", "").split(";")[0]
    info["chat_probe"] = f"HTTP {chat_probe.status_code} · {ctype or 'ไม่ระบุชนิด'}"

    if chat_probe.status_code in (401, 403):
        info["chat_route"] = "ยืนยันแล้วว่าเป็น /chat ตัวจริง (บังคับเข้าสู่ระบบ)"
    elif chat_probe.status_code == 422 and info.get("has_chat"):
        info["chat_route"] = "น่าจะเป็นตัวจริง (สเปกมี /chat และ body ว่างถูกปฏิเสธ)"
    elif chat_probe.status_code < 400:
        raise SystemExit(
            f"{api}/chat รับ body ว่างแล้วตอบ {chat_probe.status_code} ({ctype})\n"
            "  เส้นทางนี้ไม่ใช่ /chat ของชุดประเมิน — หยุดก่อนส่งคำถามใด ๆ เข้าไป"
        )
    else:
        info["chat_route"] = f"ยืนยันไม่ได้ (ได้ HTTP {chat_probe.status_code})"

    info["route_verified"] = info["chat_route"].startswith("ยืนยันแล้ว") or \
        info["chat_route"].startswith("น่าจะ")

    # ลายนิ้วมือของข้อมูลปลายทาง ใช้ยืนยันด้วยตาว่าเป็นฐานที่ตั้งใจ
    try:
        courses = client.get("/site/courses", timeout=30)
        if courses.status_code == 200:
            body = courses.json()
            items = body if isinstance(body, list) else body.get("items", [])
            info["courses_visible"] = len(items)
            info["course_sample"] = [str(x.get("title", ""))[:40] for x in items[:3]]
    except (httpx.HTTPError, ValueError):
        info["courses_visible"] = None
    return info


def confirm_target(info: dict, assume_yes: bool, allow_unverified: bool) -> None:
    print("\n--- ปลายทางที่จะวัด ---")
    for key in ("api", "host", "login_probe_status", "chat_probe", "chat_route",
                "has_chat", "has_chat_web", "courses_visible", "course_sample"):
        if key in info:
            print(f"  {key:<20} {info[key]}")

    if not info.get("route_verified") and not allow_unverified:
        raise SystemExit(
            "\nยังยืนยันไม่ได้ว่าเส้นทาง /chat ที่ปลายทางเป็นตัวจริง — **หยุดก่อนส่งคำถามใด ๆ**\n"
            "  เหตุผลที่ต้องหยุด: ถ้าเส้นทางถูกเปลี่ยนไป /chat-web การยิงคำถามจะเรียกโมเดล\n"
            "  และบันทึกบทสนทนาลงฐานข้อมูลจริง ทั้งที่ผลที่ได้ใช้วัดไม่ได้\n"
            "  ถ้าตรวจด้วยตัวเองแล้วว่าถูกต้อง ให้ใส่ --allow-unverified-route"
        )
    print("  หมายเหตุ: ชื่อโฮสต์เป็น localhost ไม่ได้แปลว่าเป็นฐานทดสอบ")
    print("            อาจเป็นปลายอุโมงค์ที่วิ่งไปฐานจริงก็ได้ ให้ดูจำนวนหลักสูตรและชื่อประกอบ")
    if assume_yes:
        print("  ข้ามการยืนยัน (--assume-yes)")
        return
    if not sys.stdin.isatty():
        raise SystemExit("ไม่มีหน้าจอให้ยืนยันปลายทาง — ถ้าตั้งใจรันอัตโนมัติให้ใส่ --assume-yes")
    answer = input("  ยืนยันว่านี่คือระบบที่ตั้งใจจะวัดใช่ไหม พิมพ์ yes เพื่อไปต่อ: ").strip().lower()
    if answer != "yes":
        raise SystemExit("ยกเลิกตามคำสั่งผู้ใช้")


# ───────────────────────── ส่วนหลัก ─────────────────────────


def code_revision(root: Path) -> str:
    """อ่านรุ่นโค้ดจาก .git โดยไม่เรียกคำสั่ง git"""
    head = root / ".git" / "HEAD"
    try:
        ref = head.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
    if ref.startswith("ref: "):
        target = root / ".git" / ref[5:]
        try:
            return f"{ref[5:]}@{target.read_text(encoding='utf-8').strip()[:12]}"
        except OSError:
            return ref[5:]
    return ref[:12]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:9000",
                    help="รากของ API · เว็บจริงต้องลงท้ายด้วย /api")
    ap.add_argument("--out", help="ไฟล์ JSON สำหรับเก็บผล")
    ap.add_argument("--groups", help="รันเฉพาะกลุ่มที่ระบุ เช่น A8,A9,B")
    ap.add_argument("--email", help="บัญชีที่ใช้รัน (หรือ env EVAL_EMAIL) · ต้องมีบัญชีอยู่ก่อนแล้ว")
    ap.add_argument("--assume-yes", action="store_true", help="ข้ามการยืนยันปลายทางด้วยคน")
    ap.add_argument("--allow-unverified-route", action="store_true",
                    help="ยอมรันทั้งที่ยืนยันเส้นทาง /chat ไม่ได้ (ไม่แนะนำ)")
    ap.add_argument("--limit", type=int, default=0,
                    help="จำกัดจำนวนคำถามทั้งหมด เช่น --limit 3 สำหรับซ้อมก่อน")
    ap.add_argument("--only-gold", action="store_true",
                    help="รันเฉพาะคำถามที่มีคำตอบอ้างอิงยืนยันแล้ว (verified: true)")
    ap.add_argument("--question", action="append", default=[],
                    help="ระบุคำถามที่จะรันตรง ๆ ใส่ซ้ำได้ · ต้องตรงกับ questions.json ทุกตัวอักษร")
    ap.add_argument("--model-note", default="", help="บันทึกว่าใช้โมเดลอะไร เช่น qwen2.5:7b")
    ap.add_argument("--timeout", type=float, default=600.0)
    args = ap.parse_args()

    email = args.email or os.environ.get("EVAL_EMAIL") or ""
    if not email:
        raise SystemExit("ต้องระบุบัญชีด้วย --email หรือ env EVAL_EMAIL\n"
                         "  ชุดประเมินนี้ไม่สมัครบัญชีให้เอง — สร้างบัญชีเองบนระบบที่ตั้งใจจะวัด")
    password = os.environ.get("EVAL_PASSWORD") or ""
    if not password:
        if not sys.stdin.isatty():
            raise SystemExit("ไม่มีรหัสผ่าน — ตั้ง env EVAL_PASSWORD หรือรันในหน้าจอที่พิมพ์ได้")
        password = getpass.getpass("รหัสผ่านของบัญชีที่ใช้รัน (ไม่ขึ้นจอ): ")
    if not password:
        raise SystemExit("รหัสผ่านว่าง")

    here = Path(__file__).parent
    qfile = here / "questions.json"
    spec = json.loads(qfile.read_text(encoding="utf-8"))
    questions_sha = hashlib.sha256(qfile.read_bytes()).hexdigest()[:16]

    # คำตอบอ้างอิง — รายการที่ไม่มีช่อง q เป็นหมายเหตุประกอบไฟล์ ข้ามไป
    gold_file = here / "eval_gold.json"
    gold_map: dict[str, dict] = {}
    if gold_file.exists():
        for entry in json.loads(gold_file.read_text(encoding="utf-8")):
            if isinstance(entry, dict) and entry.get("q"):
                gold_map[entry["q"]] = entry

    verified_gold = [g for g in gold_map.values() if is_verified(g, "verified_content")]
    verified_src = [g for g in gold_map.values() if is_verified(g, "verified_source")]
    unverified_gold = [g for g in gold_map.values() if not is_verified(g, "verified_content")]
    print(f"คำตอบอ้างอิง {len(gold_map)} ข้อ · ยืนยันเนื้อหาแล้ว {len(verified_gold)} · "
          f"ยืนยันแหล่งอ้างอิงแล้ว {len(verified_src)}")
    if unverified_gold:
        print("  ข้อที่ยังไม่ยืนยันจะ **ไม่ถูกนำไปให้คะแนน** จนกว่าจะใส่ verified_content/verified_source")
    # ยืนยันแล้วแต่ไม่มีหลักฐานกำกับ = เสี่ยงว่าใครสักคนติ๊กผ่านไปเฉย ๆ
    for g in verified_gold:
        for warning in evidence_warnings(g):
            print(f"  เตือน: {warning}")

    if args.groups:
        wanted = {g.strip().upper() for g in args.groups.split(",")}
        spec["groups"] = [g for g in spec["groups"] if g["id"].upper() in wanted]
        if not spec["groups"]:
            raise SystemExit(f"ไม่พบกลุ่มที่ระบุ: {args.groups}")

    # เลือกคำถามแบบเจาะจง — ใช้คู่กับ gold เพื่อไม่ให้ซ้อมคนละข้อกับที่มีคำตอบอ้างอิง
    #
    # `--limit 3` เฉย ๆ จะหยิบสามข้อแรกของกลุ่ม ซึ่งมักไม่ใช่ข้อที่เรามี gold
    # เช่นกลุ่ม A10 สามข้อแรกคือแอนิเมชัน เกษตร และแพทย์แผนไทย ไม่ใช่คณิตศาสตร์
    wanted_questions: set[str] = set(args.question)
    if args.only_gold:
        verified_q = {q for q, g in gold_map.items() if is_verified(g, "verified_content")}
        if not verified_q:
            raise SystemExit("--only-gold แต่ยังไม่มีคำตอบอ้างอิงที่ verified: true สักข้อ")
        wanted_questions |= verified_q

    if wanted_questions:
        available = set()
        for g in spec["groups"]:
            for item in g["questions"]:
                available.add(item if isinstance(item, str) else item["q"])
        missing = sorted(q for q in wanted_questions if q not in available)
        if missing:
            raise SystemExit(
                "คำถามเหล่านี้ไม่มีใน questions.json (ต้องตรงทุกตัวอักษร):\n"
                + "\n".join(f"  - {q}" for q in missing)
                + "\n  ตรวจว่าใช้ข้อความเดียวกับในชุดคำถามจริงหรือยัง"
            )
        picked = []
        for g in spec["groups"]:
            keep = [i for i in g["questions"]
                    if (i if isinstance(i, str) else i["q"]) in wanted_questions]
            if keep:
                picked.append({**g, "questions": keep})
        spec["groups"] = picked
        print(f"เลือกคำถามเจาะจง {len(wanted_questions)} ข้อ")

    # จำกัดจำนวนคำถามสำหรับการซ้อม — ตัดจากต้นตามลำดับกลุ่มที่เลือกไว้
    if args.limit and args.limit > 0:
        remaining = args.limit
        trimmed = []
        for g in spec["groups"]:
            if remaining <= 0:
                break
            take = g["questions"][:remaining]
            remaining -= len(take)
            trimmed.append({**g, "questions": take})
        spec["groups"] = trimmed

    total_questions = sum(len(g["questions"]) for g in spec["groups"])
    print(f"จะทดสอบ {total_questions} คำถาม จาก {len(spec['groups'])} กลุ่ม"
          + (f"  (จำกัดไว้ {args.limit} ข้อ)" if args.limit else ""))

    meta = {
        "eval_version": EVAL_VERSION,
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "api": args.api,
        "questions_file_sha256_16": questions_sha,
        "questions_total": total_questions,
        "gold_entries": len(gold_map),
        "gold_verified": len(verified_gold),
        "gold_unverified": len(unverified_gold),
        "code_revision": code_revision(here.parent),
        "model_note": args.model_note or "ไม่ได้ระบุ",
        "python": platform.python_version(),
        "note": "ผล 116/118 ของเดิมเป็นรุ่น v16 วันที่ 10 ก.ย. 2569 ไม่ใช่ผลของรุ่นนี้",
    }

    records: list[dict] = []
    totals: dict[str, tuple[int, int]] = {}
    service_errors: list[dict] = []
    session_ids: list[str] = []
    stopped_early = ""

    def dump() -> None:
        if not args.out:
            return
        meta["ended_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["questions_evaluated"] = len(records)
        meta["questions_complete"] = len(records) == total_questions and not stopped_early
        meta["service_errors"] = len(service_errors)
        meta["stopped_early"] = stopped_early
        target = Path(args.out)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps({"meta": meta, "records": records},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)

    with httpx.Client(base_url=args.api, timeout=args.timeout, follow_redirects=False) as c:
        info = verify_target(c, args.api)
        meta["target_info"] = info
        confirm_target(info, args.assume_yes, args.allow_unverified_route)

        chat = ChatClient(c, email, password)
        del password
        try:
            chat.login()
            for group in spec["groups"]:
                group_expect = group["expect"]
                hits = 0
                print(f'\n=== กลุ่ม {group["id"]}: {group["name"]} (คาดหวัง: {group_expect}) ===')
                for item in group["questions"]:
                    q, expect, gold = question_and_expectation(item, group_expect)
                    gold = {**gold_map.get(q, {}), **gold}
                    t0 = time.time()
                    try:
                        d = chat.ask(q)
                    except FatalServiceError as exc:
                        stopped_early = f"{exc.kind}: {exc.detail}"
                        service_errors.append({"question": q, "kind": exc.kind, "detail": exc.detail})
                        print(f"หยุดทั้งชุด: {stopped_early} — ประเมินได้ {len(records)}/{total_questions} ข้อ")
                        dump()
                        raise SystemExit(2) from exc
                    except ServiceError as exc:
                        service_errors.append({"question": q, "kind": exc.kind, "detail": exc.detail})
                        records.append({"group": group["id"], "question": q, "expect": expect,
                                        "got": "service_error", "service_error": exc.kind,
                                        "content": "skipped", "citation": "skipped",
                                        "score": 0.0, "seconds": round(time.time() - t0, 1),
                                        "reply": ""})
                        dump()
                        print(f'  ข้ามไป [บริการล้ม: {exc.kind}]  {q}')
                        continue

                    got = classify(d["reply"], d["status"])
                    ok = got == expect
                    hits += ok
                    content, content_why = check_content(d["reply"], gold)
                    refs, refs_from = reference_entries(d)
                    citation, citation_why = check_citations(refs, gold)
                    session_ids.append(str(d.get("session_id", "")))
                    records.append({
                        "group": group["id"], "question": q, "expect": expect, "got": got,
                        "content": content, "content_detail": content_why,
                        "citation": citation, "citation_detail": citation_why,
                        "score": d["top_score"], "search_query": d.get("search_query", ""),
                        "seconds": round(time.time() - t0, 1),
                        # ช่องที่ระบบใช้บอกที่มาในคำตอบนี้ — ว่างเปล่าแปลว่าไม่บอกที่มาเลย
                        # ซึ่งต่างจาก "บอกที่มาแต่อ้างผิด" ต้องแยกสองอย่างนี้ตอนอ่านผล
                        "reference_field": refs_from,
                        "references": [{"file": x.get("file"),
                                        "course_title": x.get("course_title"),
                                        "course_id": x.get("course_id"),
                                        "page_start": x.get("page_start"),
                                        "page_end": x.get("page_end")}
                                       for x in refs][:5],
                        "reply": d["reply"],
                    })
                    dump()
                    note = "" if expect == group_expect else f" (เกณฑ์เฉพาะข้อ: {expect})"
                    extra = ""
                    if content != "no_gold":
                        extra += f" เนื้อหา:{content}"
                    if citation != "no_gold":
                        extra += f" อ้างอิง:{citation}"
                    print(f'  {"ผ่าน" if ok else "ไม่ผ่าน"}  [{got:<13}] {d["top_score"]:.3f} '
                          f'{time.time()-t0:4.0f}s{extra}  {q}{note}')
                    if not ok:
                        print(f'          -> {d["reply"][:170]}')
                    if content == "fail":
                        print(f'          เนื้อหา: {content_why}')
                    if citation == "fail":
                        print(f'          อ้างอิง: {citation_why}')
                totals[group["id"]] = (hits, len(group["questions"]))
        finally:
            print("\n" + chat.logout())
            meta["token_refreshes"] = chat.refresh_count

    # ───── สรุปแยกสี่หมวด ─────
    print("\n" + "=" * 64)
    answered_records = [r for r in records if r["got"] != "service_error"]

    print("  1. พฤติกรรมการตอบ (ตอบ / บอกว่าไม่มีข้อมูล / ปฏิเสธ / ทักทาย)")
    for gid, (h, n) in totals.items():
        print(f"     กลุ่ม {gid}: {h}/{n}")
    behaviour_ok = sum(h for h, _ in totals.values())
    behaviour_n = len(answered_records)
    print(f"     รวม: {behaviour_ok}/{behaviour_n} (นับเฉพาะข้อที่บริการตอบได้)")

    def bucket(name: str) -> tuple[int, int, int]:
        graded = [r for r in answered_records if r[name] in ("pass", "fail")]
        unver = sum(1 for r in answered_records if r[name] == "unverified")
        return sum(1 for r in graded if r[name] == "pass"), len(graded), unver

    c_ok, c_n, c_unver = bucket("content")
    s_ok, s_n, s_unver = bucket("citation")
    print(f"  2. ความถูกต้องของเนื้อหา: {c_ok}/{c_n}"
          + ("" if c_n else "  (ยังไม่มีคำตอบอ้างอิงที่ยืนยันแล้ว)")
          + (f"  · ข้ามเพราะยังไม่ยืนยัน {c_unver} ข้อ" if c_unver else ""))
    print(f"  3. ความถูกต้องของแหล่งอ้างอิงและเลขหน้า: {s_ok}/{s_n}"
          + ("" if s_n else "  (ยังไม่มีคำตอบอ้างอิงที่ยืนยันแล้ว)")
          + (f"  · ข้ามเพราะยังไม่ยืนยัน {s_unver} ข้อ" if s_unver else ""))
    meta["content_graded"] = c_n
    meta["content_unverified"] = c_unver
    meta["citation_graded"] = s_n
    meta["citation_unverified"] = s_unver

    halluc = sum(1 for r in answered_records if r["got"] == "hallucinated")
    print(f"     คำตอบที่เข้าข่ายแต่งข้อมูล: {halluc}")

    print(f"  4. ข้อผิดพลาดของบริการ: {len(service_errors)} ข้อ **ไม่นับเป็นคำตอบที่ผิด**")
    kinds: dict[str, int] = {}
    for e in service_errors:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    for kind, n in sorted(kinds.items()):
        print(f"     {kind}: {n}")

    unique_sessions = len(set(session_ids))
    print(f"\n  ตรวจการแยกบทสนทนา: {unique_sessions} session จาก {len(session_ids)} คำถาม "
          + ("ถูกต้อง" if unique_sessions == len(session_ids) else "**ผิด มีการใช้ session ซ้ำ**"))
    print(f"  ต่ออายุ token ระหว่างรัน: {meta.get('token_refreshes', 0)} ครั้ง")
    print(f"  ประเมินครบหรือไม่: {len(records)}/{total_questions}"
          + ("" if len(records) == total_questions else "  **ไม่ครบ**"))

    dump()
    if args.out:
        print(f"  บันทึกผลไว้ที่ {args.out}")


if __name__ == "__main__":
    main()
