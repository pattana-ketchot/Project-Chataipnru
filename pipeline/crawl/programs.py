"""
อ่านรายการหลักสูตรและหน้ารายละเอียดจากเว็บคณะ — ขั้น A ตาม SITE_SYNC_SURVEY_2569-10-30.md

    python -m pipeline.crawl.programs --out ผลลัพธ์.json
    python -m pipeline.crawl.programs --from-dir โฟลเดอร์html --out ผลลัพธ์.json   (ไม่ต่อเน็ต)

ขั้นนี้ทำอะไร
-------------
ดึง programs.php เอารายการสาขา แล้วตามไปอ่าน program_detail.php?id=N ทีละหน้า
คืนข้อมูลเป็นโครงสร้างเดียว พร้อม URL ต้นทางและเวลาที่ดึง

สิ่งที่ตั้งใจไม่ทำในขั้นนี้
--------------------------
ไม่เขียนฐานข้อมูล · ไม่โหลด PDF หรือรูปอาจารย์ (เก็บแต่ลิงก์) · ไม่เรียกโมเดล AI
· ไม่แตะข้อมูลที่เผยแพร่อยู่ · ไม่ตัดสินใจแทนคนว่าหน้าไหนคู่กับหลักสูตรใดในระบบ

ทำไมต้องแยก "ไม่พบช่อง" ออกจาก "ช่องว่าง"
------------------------------------------
ถ้าคืนค่าว่างเหมือนกันทั้งสองกรณี ขั้นถัดไปจะแยกไม่ออกระหว่าง "ต้นทางลบข้อมูลออกแล้ว"
กับ "เว็บคณะเปลี่ยนโครงหน้าจนเราอ่านไม่เจอ" — กรณีแรกควรเสนอให้ลบ กรณีหลังห้ามแตะอะไรเลย
ทุกช่องจึงมีสถานะกำกับสามแบบ found / empty / missing และหน้าทั้งหน้ามีสถานะของตัวเองอีกชั้น

ทำไมไม่เดาปีหลักสูตร
--------------------
หน้าเว็บคณะไม่มีปี พ.ศ. ของฉบับหลักสูตรอยู่เลย (ตรวจ 30 ต.ค. 2569) และชื่อไฟล์ PDF
เป็นค่าแฮช โมดูลนี้จึงคืน curriculum_year เป็น missing เสมอพร้อมเหตุผล ไม่เดาจากชื่อสาขา
และไม่เลือกฉบับล่าสุดให้เอง — ปีต้องมาจากการสกัดเนื้อ PDF ในขั้นถัดไป

ทำไมเก็บ level ทั้งจากหน้ารายการและหน้ารายละเอียด
--------------------------------------------------
หน้ารายการเขียนระดับไว้ในวงเล็บหน้าชื่อ เช่น "(ปริญญาโท) …" ส่วนหน้ารายละเอียดเขียนเป็น
โทเค็นอังกฤษในช่อง "ระดับ" เช่น master · สองที่นี้เป็นคนละแหล่ง ถ้าขัดกันแปลว่าต้นทาง
ไม่ตรงกันเอง ต้องให้คนดู ไม่ใช่ให้โปรแกรมเลือกข้างเอง (สาขาเดียวกันมีทั้งโทและเอกจริง)
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

logger = logging.getLogger("pipeline.crawl.programs")

INDEX_URL = "https://sci.pnru.ac.th/programs.php"

# ── สถานะของช่องข้อมูลหนึ่งช่อง ──────────────────────────────────────────
FOUND = "found"      # เจอช่องและมีเนื้อหา
EMPTY = "empty"      # เจอช่องแต่เนื้อหาว่าง — ต้นทางตั้งใจเว้นไว้
MISSING = "missing"  # ไม่เจอช่องนี้ในหน้าเลย — อาจเป็นเพราะโครงหน้าเปลี่ยน

# ── สถานะของหน้าทั้งหน้า ────────────────────────────────────────────────
PAGE_OK = "ok"
PAGE_FETCH_FAILED = "fetch_failed"          # ต่อไม่ติด / timeout / robots ไม่ให้
PAGE_HTTP_ERROR = "http_error"              # ตอบมาแต่ไม่ใช่ 200
PAGE_STRUCTURE_CHANGED = "structure_changed"  # ตอบ 200 แต่หาโครงที่รู้จักไม่เจอ

_TAGS = re.compile(r"<[^>]+>")
_BR = re.compile(r"<br\s*/?>", re.I)
_A_TAG = re.compile(r"<a\b[^>]*?href\s*=\s*[\"']([^\"'>]+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
_H3_BLOCK = re.compile(r"<h3[^>]*>(.*?)</h3>\s*(.*?)(?=<h[1-3]\b|</div>)", re.I | re.S)
_CONTENT_BLOCK = re.compile(r'<div class="content-block">(.*?)</aside>', re.I | re.S)
_LEAD_P = re.compile(r"<h2[^>]*>\s*รายละเอียดหลักสูตร\s*</h2>\s*<p[^>]*>(.*?)</p>", re.I | re.S)
_INFO_LIST = re.compile(r'<ul class="info-list">(.*?)</ul>', re.I | re.S)
_INFO_ROW = re.compile(r"<li[^>]*>\s*<span[^>]*>(.*?)</span>\s*<strong[^>]*>(.*?)</strong>\s*</li>", re.I | re.S)
_LECTURER_CARD = re.compile(r'<article[^>]*class="[^"]*lecturer-card[^"]*"[^>]*>(.*?)</article>', re.I | re.S)
_IMG_SRC = re.compile(r"<img[^>]*?src\s*=\s*[\"']([^\"'>]+)[\"']", re.I)
_H3_TEXT = re.compile(r"<h3[^>]*>(.*?)</h3>", re.I | re.S)
_P_TEXT = re.compile(r"<p[^>]*>(.*?)</p>", re.I | re.S)
_MAILTO = re.compile(r"mailto:([^\"'?>]+)", re.I)
_COVER = re.compile(r'<img[^>]*class="[^"]*detail-cover[^"]*"[^>]*?src\s*=\s*[\"\']([^\"\'>]+)', re.I)
_CARD = re.compile(r"<article\b(?![^>]*lecturer-card)[^>]*>(.*?)</article>", re.I | re.S)

# ระดับที่หน้าเว็บเขียนเป็นโทเค็นอังกฤษ → คำไทยที่ระบบเราใช้
# ไม่มีการเดา: โทเค็นที่ไม่อยู่ในตารางนี้จะคืน level_th เป็น missing พร้อมเก็บค่าดิบไว้
LEVEL_WORDS = {
    "bachelor": "ปริญญาตรี",
    "bachelors": "ปริญญาตรี",
    "master": "ปริญญาโท",
    "masters": "ปริญญาโท",
    "doctor": "ปริญญาเอก",
    "doctoral": "ปริญญาเอก",
    "doctorate": "ปริญญาเอก",
    "phd": "ปริญญาเอก",
}
# คำไทยในวงเล็บหน้าชื่อการ์ดในหน้ารายการ
LEVEL_HINTS = ("ปริญญาตรี", "ปริญญาโท", "ปริญญาเอก")


def _text(raw: str) -> str:
    """ถอดแท็กออกแล้วยุบช่องว่าง — ใช้กับทุกชิ้นข้อความที่อ่านมาจากหน้าเว็บ"""
    s = _TAGS.sub(" ", raw or "")
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
          .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"\s+", " ", s).strip()


# อักขระจากฟอนต์ไอคอนที่ "ยืนยันแล้วว่าเจอจริงบนเว็บคณะ" — ระบุทีละตัว
#
# อักขระพวกนี้อยู่ในช่วง Private Use Area (U+E000–U+F8FF) ซึ่งฟอนต์ไอคอนแนว
# Font Awesome ใช้วาดสัญลักษณ์ อ่านออกมาเป็น "ตัวอักษร" ทั้งที่ไม่ใช่ตัวหนังสือ
#
# **ไม่กวาดทั้งช่วง** เพราะช่วงเดียวกันนี้ฟอนต์ไทยรุ่นเก่าบางตัวใช้เก็บรูปสระและ
# วรรณยุกต์ ถ้าลบหมดจะกินตัวอักษรจริงของผู้ใช้ไปด้วยโดยไม่มีใครรู้
# เจอไอคอนตัวใหม่เมื่อไร เพิ่มทีละตัวพร้อมบันทึกว่าเจอที่ไหน
_ICON_BULLETS = (
    ""   # เจอที่ id=27 รายการอาชีพและคุณสมบัติ (ตรวจ 3 พ.ย. 2569)
)

# เครื่องหมายหัวข้อย่อยที่พบหน้ารายการบนเว็บคณะ
#
# ถ้าปล่อยไว้ ค่าที่ดึงมาจะไม่มีวันตรงกับค่าที่เผยแพร่ ทั้งที่เนื้อหาเหมือนกันทุกตัวอักษร
# แล้วระบบจะเสนอให้แก้ซ้ำทุกรอบ
_BULLET = re.compile("^[\\s*+\\-–—•·‣▪◦●○◆►➢" + re.escape(_ICON_BULLETS) + "]+")


def _lines(raw: str) -> list[str]:
    """
    แตกย่อหน้าที่คั่นด้วย <br> เป็นรายการบรรทัด แล้วตัดสิ่งที่ไม่ใช่เนื้อหาหน้าบรรทัดทิ้ง

    ตัดเฉพาะ **ต้นบรรทัด** เท่านั้น — เลขลำดับ และเครื่องหมายหัวข้อย่อย
    อักขระเดียวกันที่อยู่กลางข้อความไม่ถูกแตะ เพราะที่นั่นมันเป็นเนื้อหาจริง
    (เช่น "เจ้าหน้าที่ฝ่ายวิจัย–พัฒนา" ขีดกลางต้องอยู่ครบ)

    ถ้าตัดแล้วไม่เหลืออะไรเลย ให้คืนข้อความเดิม ดีกว่าทำข้อมูลหาย
    """
    out = []
    for piece in _BR.split(raw or ""):
        t = _text(piece)
        cleaned = _BULLET.sub("", t)
        cleaned = re.sub(r"^\d+[.)]\s*", "", cleaned)
        cleaned = _BULLET.sub("", cleaned).strip()
        t = cleaned or t
        if t:
            out.append(t)
    return out


@dataclass
class Field:
    """ค่าหนึ่งช่อง พร้อมสถานะว่าเจอหรือไม่ — ห้ามคืน None เปล่า ๆ แทนทั้งสองความหมาย"""
    status: str
    value: object = None
    note: str | None = None

    @classmethod
    def of_text(cls, raw: str | None, note: str | None = None) -> "Field":
        if raw is None:
            return cls(MISSING, None, note)
        t = _text(raw)
        return cls(FOUND, t, note) if t else cls(EMPTY, "", note)

    @classmethod
    def of_list(cls, items: list | None, note: str | None = None) -> "Field":
        if items is None:
            return cls(MISSING, None, note)
        return cls(FOUND, items, note) if items else cls(EMPTY, [], note)

    @classmethod
    def missing(cls, note: str) -> "Field":
        return cls(MISSING, None, note)


@dataclass
class IndexEntry:
    """หนึ่งการ์ดในหน้า programs.php"""
    source_program_id: str
    detail_url: str
    card_text: str
    level_hint: str | None  # จากวงเล็บหน้าชื่อ เช่น "(ปริญญาโท)" — None = การ์ดไม่ได้บอก


@dataclass
class ProgramPage:
    """
    ผลอ่านหนึ่งหน้ารายละเอียด

    fetched_at กับ parsed_at ไม่ใช่สิ่งเดียวกัน
    ----------------------------------------
    fetched_at  เวลาที่โหลดหน้านั้นจากเว็บคณะจริง ๆ · เป็น None เมื่ออ่านซ้ำจากไฟล์ที่เก็บไว้
                เพราะไฟล์ไม่ได้บันทึกเวลาโหลดเดิมมาด้วย การเติมเวลาปัจจุบันลงไปจะเป็นการ
                อ้างว่าเพิ่งไปโหลดมา ทั้งที่ไม่ได้ออกไปไหนเลย
    parsed_at   เวลาที่แปลง HTML เป็นข้อมูล · มีเสมอทั้งสองโหมด

    http_status มีเฉพาะตอนโหลดจริง — ผลจากการอ่านไฟล์ซ้ำไม่ควรรายงานว่าเว็บตอบ 200
    """
    source_program_id: str
    source_url: str
    fetched_at: str | None
    status: str
    parsed_at: str | None = None
    source: str = "live"      # live = โหลดจากเว็บ · replay = อ่านไฟล์ที่เก็บไว้
    http_status: int | None = None
    error: str | None = None
    fields: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


# ── อ่านหน้ารายการ ───────────────────────────────────────────────────────
def program_id_of(url: str) -> str | None:
    """ดึงเลข id จาก program_detail.php?id=N — ใช้เป็นกุญแจผูกกับหลักสูตรในระบบ"""
    q = parse_qs(urlparse(url).query)
    vals = q.get("id") or []
    return vals[0] if vals and vals[0].isdigit() else None


def parse_index(html: str, base_url: str = INDEX_URL) -> tuple[list[IndexEntry], list[str]]:
    """
    คืน (รายการสาขา, หมายเหตุ)

    หน้ารายการว่างเปล่าไม่ได้แปลว่าคณะไม่มีหลักสูตร — ผู้เรียกต้องถือว่าเป็นสัญญาณว่า
    โครงหน้าเปลี่ยน แล้วหยุด ไม่ใช่เดินหน้าลบของที่มีอยู่
    """
    notes: list[str] = []
    seen: dict[str, IndexEntry] = {}

    def add(pid: str, url: str, text: str) -> None:
        if pid in seen:
            return
        # ระดับอยู่ในวงเล็บหน้าชื่อสาขา เช่น "(ปริญญาโท) …" — อ่านจากข้อความทั้งการ์ด
        # ไม่ใช่จากข้อความของลิงก์ เพราะลิงก์เขียนว่า "รายละเอียดหลักสูตร" เหมือนกันทุกใบ
        hint = next((h for h in LEVEL_HINTS if f"({h})" in text), None)
        seen[pid] = IndexEntry(source_program_id=pid, detail_url=url,
                               card_text=text, level_hint=hint)

    # อ่านทีละการ์ดก่อน เพื่อให้ได้ข้อความรอบ ๆ ลิงก์มาด้วย
    for raw in _CARD.findall(html or ""):
        m = _A_TAG.search(raw)
        if not m:
            continue
        url = urljoin(base_url, m.group(1).strip())
        if "program_detail.php" not in url:
            continue
        pid = program_id_of(url)
        if not pid:
            notes.append(f"ลิงก์รายละเอียดไม่มีเลข id: {url}")
            continue
        add(pid, url, _text(raw))

    # ลิงก์ที่อยู่นอกการ์ด (เช่นเมนู) ยังเก็บไว้ แต่ไม่มีข้อความรอบ ๆ ให้อ่านระดับ
    for href, label in _A_TAG.findall(html or ""):
        url = urljoin(base_url, href.strip())
        if "program_detail.php" not in url:
            continue
        pid = program_id_of(url)
        if not pid:
            notes.append(f"ลิงก์รายละเอียดไม่มีเลข id: {url}")
            continue
        add(pid, url, _text(label))
    if not seen:
        notes.append("ไม่พบลิงก์ program_detail.php ในหน้ารายการเลย — โครงหน้าอาจเปลี่ยน")
    return list(seen.values()), notes


# ── อ่านหน้ารายละเอียด ───────────────────────────────────────────────────
def _sections(html: str) -> dict[str, str] | None:
    """คืนหัวข้อ h3 → เนื้อหาดิบ ของบล็อกเนื้อหา · None = ไม่พบบล็อกเนื้อหาเลย"""
    m = _CONTENT_BLOCK.search(html)
    if not m:
        return None
    body = m.group(1)
    return {_text(h): raw for h, raw in _H3_BLOCK.findall(body)}


def _info_rows(html: str) -> dict[str, str] | None:
    """คืนป้าย → ค่า ของกล่อง "ข้อมูลสำคัญ" · None = ไม่พบกล่องนี้"""
    m = _INFO_LIST.search(html)
    if not m:
        return None
    return {_text(k): v for k, v in _INFO_ROW.findall(m.group(1))}


def _lecturers(html: str) -> list[dict] | None:
    """
    คืนรายชื่ออาจารย์ · None = ไม่พบการ์ดอาจารย์เลย (คนละความหมายกับสาขาที่ไม่มีอาจารย์)

    เก็บเฉพาะที่ต้นทางเขียนไว้ ช่องที่การ์ดไม่มีจะเป็น None ไม่ใช่สตริงว่าง
    รูปเก็บเป็นลิงก์อย่างเดียว ขั้นนี้ไม่โหลดไฟล์
    """
    cards = _LECTURER_CARD.findall(html)
    if not cards:
        return None
    out = []
    for raw in cards:
        name_m = _H3_TEXT.search(raw)
        img_m = _IMG_SRC.search(raw)
        mail_m = _MAILTO.search(raw)
        # ย่อหน้าแรกของการ์ดคือตำแหน่งทางวิชาการ · การ์ดที่ไม่มี <p> คือไม่ได้ระบุตำแหน่ง
        pos_m = _P_TEXT.search(raw)
        out.append({
            "name": _text(name_m.group(1)) if name_m else None,
            "position": _text(pos_m.group(1)) if pos_m else None,
            "email": mail_m.group(1).strip() if mail_m else None,
            "image_url": img_m.group(1).strip() if img_m else None,
        })
    return out


def _documents(html: str, base_url: str) -> list[dict] | None:
    """คืนลิงก์เอกสาร PDF ที่หน้านี้ชี้ไป · None = ไม่พบลิงก์ .pdf เลย"""
    out = []
    for href, label in _A_TAG.findall(html or ""):
        url = urljoin(base_url, href.strip())
        if urlparse(url).path.lower().endswith(".pdf"):
            out.append({"url": url, "label": _text(label) or None})
    return out or None


def parse_detail(html: str, source_url: str, source_program_id: str,
                 fetched_at: str | None, level_hint: str | None = None) -> ProgramPage:
    """
    แปลงหน้ารายละเอียดหนึ่งหน้าเป็นโครงสร้างข้อมูล

    ถ้าหาโครงที่รู้จักไม่เจอทั้งสามอย่าง (หัวเรื่อง · บล็อกเนื้อหา · กล่องข้อมูลสำคัญ)
    จะคืนสถานะ structure_changed แทนที่จะคืนหน้าที่ทุกช่องว่าง เพราะสองอย่างนี้
    ต้องทำคนละแบบในขั้นถัดไป
    """
    page = ProgramPage(source_program_id=source_program_id, source_url=source_url,
                       fetched_at=fetched_at, status=PAGE_OK)

    h1 = _H1.search(html or "")
    sections = _sections(html or "")
    info = _info_rows(html or "")

    if h1 is None and sections is None and info is None:
        page.status = PAGE_STRUCTURE_CHANGED
        page.notes.append("ไม่พบทั้งหัวเรื่อง บล็อกเนื้อหา และกล่องข้อมูลสำคัญ — โครงหน้าเปลี่ยน")
        return page

    f: dict[str, Field] = {}
    f["title"] = Field.of_text(h1.group(1)) if h1 else Field.missing("ไม่พบ <h1> ในหน้า")

    lead = _LEAD_P.search(html or "")
    f["description"] = (Field.of_text(lead.group(1)) if lead
                        else Field.missing('ไม่พบย่อหน้าใต้หัวข้อ "รายละเอียดหลักสูตร"'))

    if sections is None:
        for key in ("philosophy", "careers", "qualifications"):
            f[key] = Field.missing("ไม่พบบล็อกเนื้อหาของหน้า")
    else:
        f["philosophy"] = (Field.of_text(sections["ปรัชญา"]) if "ปรัชญา" in sections
                           else Field.missing('ไม่พบหัวข้อ "ปรัชญา"'))
        careers_raw = sections.get("อาชีพที่สามารถประกอบได้")
        f["careers"] = (Field.of_list(_lines(careers_raw)) if careers_raw is not None
                        else Field.missing('ไม่พบหัวข้อ "อาชีพที่สามารถประกอบได้"'))
        qual_raw = sections.get("คุณสมบัติผู้สมัคร")
        f["qualifications"] = (Field.of_list(_lines(qual_raw)) if qual_raw is not None
                               else Field.missing('ไม่พบหัวข้อ "คุณสมบัติผู้สมัคร"'))

    if info is None:
        for key in ("level_raw", "duration", "tuition"):
            f[key] = Field.missing('ไม่พบกล่อง "ข้อมูลสำคัญ"')
        f["level_th"] = Field.missing('ไม่พบกล่อง "ข้อมูลสำคัญ"')
    else:
        f["level_raw"] = (Field.of_text(info["ระดับ"]) if "ระดับ" in info
                          else Field.missing('ไม่พบแถว "ระดับ"'))
        f["duration"] = (Field.of_text(info["ระยะเวลาเรียน"]) if "ระยะเวลาเรียน" in info
                         else Field.missing('ไม่พบแถว "ระยะเวลาเรียน"'))
        f["tuition"] = (Field.of_text(info["ค่าเล่าเรียน"]) if "ค่าเล่าเรียน" in info
                        else Field.missing('ไม่พบแถว "ค่าเล่าเรียน"'))
        raw_level = (f["level_raw"].value or "") if f["level_raw"].status == FOUND else ""
        word = LEVEL_WORDS.get(raw_level.strip().lower())
        f["level_th"] = (Field(FOUND, word) if word
                         else Field.missing(f"แปลงระดับจากคำว่า {raw_level!r} ไม่ได้ ไม่เดาให้"))

    f["documents"] = Field.of_list(_documents(html or "", source_url),
                                   note="เก็บลิงก์อย่างเดียว ยังไม่โหลดไฟล์ในขั้นนี้")
    f["lecturers"] = Field.of_list(_lecturers(html or ""),
                                   note="รูปเก็บเป็นลิงก์ ยังไม่โหลดไฟล์ในขั้นนี้")

    cover = _COVER.search(html or "")
    f["cover_image_url"] = (Field(FOUND, urljoin(source_url, cover.group(1)))
                            if cover else Field.missing("ไม่พบรูปปกของหน้า"))

    # ปีหลักสูตร: ต้นทางไม่มี — คืน missing เสมอ ไม่เดาจากชื่อและไม่เลือกฉบับล่าสุดให้
    f["curriculum_year"] = Field.missing(
        "หน้าเว็บคณะไม่ระบุปีหลักสูตร ต้องยืนยันจากเนื้อ PDF ในขั้นถัดไป")

    f["level_hint_from_index"] = (Field(FOUND, level_hint) if level_hint
                                  else Field.missing("การ์ดในหน้ารายการไม่ได้ระบุระดับในวงเล็บ"))

    # ระดับจากสองแหล่งขัดกัน = ต้นทางไม่ตรงกันเอง ต้องให้คนดู ไม่เลือกข้างเอง
    if level_hint and f["level_th"].status == FOUND and f["level_th"].value != level_hint:
        page.notes.append(
            f"ระดับไม่ตรงกัน: หน้ารายการว่า {level_hint} แต่หน้ารายละเอียดว่า {f['level_th'].value}")

    # สองช่องนี้ไม่มีเป็นเรื่องปกติ ไม่ใช่สัญญาณว่าอ่านพลาด
    #   curriculum_year        ต้นทางไม่เคยมี
    #   level_hint_from_index  ต้นทางวงเล็บระดับไว้เฉพาะหลักสูตรโท-เอก
    expected_absent = ("curriculum_year", "level_hint_from_index")
    missing = [k for k, v in f.items() if v.status == MISSING and k not in expected_absent]
    if missing:
        page.notes.append("ช่องที่อ่านไม่เจอ: " + ", ".join(sorted(missing)))

    page.fields = {k: asdict(v) for k, v in f.items()}
    return page


# ── ชั้นที่ต่อเน็ตจริง ───────────────────────────────────────────────────
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_index(client) -> tuple[str | None, list[str]]:
    """คืน (html, หมายเหตุ) · html เป็น None แปลว่าดึงไม่สำเร็จ ห้ามตีความว่าไม่มีหลักสูตร"""
    resp = client.get(INDEX_URL)
    if resp is None:
        return None, [f"ดึงหน้ารายการไม่สำเร็จ: {INDEX_URL}"]
    if resp.status_code != 200:
        return None, [f"หน้ารายการตอบ HTTP {resp.status_code}"]
    return resp.text, []


def fetch_detail(client, entry: IndexEntry, save_dir: Path | None = None) -> ProgramPage:
    """ดึงหนึ่งหน้า แล้วแปลง · ความล้มเหลวของหน้าหนึ่งไม่ทำให้ทั้งรอบล้ม"""
    fetched_at = _now()
    resp = client.get(entry.detail_url)
    if resp is None:
        return ProgramPage(entry.source_program_id, entry.detail_url, fetched_at,
                           PAGE_FETCH_FAILED, error="ดึงหน้าไม่สำเร็จ")
    if resp.status_code != 200:
        return ProgramPage(entry.source_program_id, entry.detail_url, fetched_at,
                           PAGE_HTTP_ERROR, http_status=resp.status_code,
                           error=f"ตอบ HTTP {resp.status_code}")
    if save_dir is not None:
        (save_dir / f"detail-{entry.source_program_id}.html").write_text(resp.text, encoding="utf-8")
    page = parse_detail(resp.text, entry.detail_url, entry.source_program_id,
                        fetched_at, entry.level_hint)
    page.parsed_at = _now()
    page.source = "live"
    page.http_status = resp.status_code
    return page


def collect(client, save_dir: Path | None = None) -> dict:
    """
    อ่านทั้งรายการและทุกหน้ารายละเอียด คืนผลรวมหนึ่งก้อน — ไม่เขียนอะไรลงฐานข้อมูล

    save_dir ถ้าใส่มา จะเก็บ HTML ดิบไว้ด้วยระหว่างทาง (ไว้ตรวจย้อนหลังและรันทดสอบซ้ำ)
    แต่ผลที่คืนยังมาจากการดึงจริงรอบนี้ เวลาที่บันทึกจึงเป็นเวลาที่ดึงจริง ไม่ใช่เวลาที่อ่านไฟล์
    """
    started = _now()
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
    html, notes = fetch_index(client)
    if html is None:
        return {"started_at": started, "index_url": INDEX_URL,
                "index_status": PAGE_FETCH_FAILED, "notes": notes, "programs": []}

    if save_dir is not None:
        (save_dir / "programs.html").write_text(html, encoding="utf-8")

    entries, index_notes = parse_index(html, INDEX_URL)
    notes += index_notes
    index_status = PAGE_OK if entries else PAGE_STRUCTURE_CHANGED

    pages = [fetch_detail(client, e, save_dir) for e in entries]
    return {
        "mode": "live",
        "started_at": started,
        "finished_at": _now(),
        "index_url": INDEX_URL,
        "index_status": index_status,
        "program_count": len(entries),
        "notes": notes,
        "programs": [asdict(p) for p in pages],
    }


def collect_from_dir(folder: Path) -> dict:
    """
    อ่านจากไฟล์ HTML ที่เก็บไว้ ใช้ตอนทดสอบและตอนอยากดูผลซ้ำโดยไม่รบกวนเว็บคณะ

        folder/programs.html
        folder/detail-<id>.html
    """
    started = _now()
    index_file = folder / "programs.html"
    if not index_file.exists():
        return {"started_at": started, "index_url": str(index_file),
                "index_status": PAGE_FETCH_FAILED,
                "notes": [f"ไม่พบไฟล์ {index_file}"], "programs": []}

    entries, notes = parse_index(index_file.read_text(encoding="utf-8", errors="ignore"), INDEX_URL)
    pages = []
    for e in entries:
        f = folder / f"detail-{e.source_program_id}.html"
        if not f.exists():
            pages.append(ProgramPage(e.source_program_id, e.detail_url, None,
                                     PAGE_FETCH_FAILED, parsed_at=_now(), source="replay",
                                     error=f"ไม่พบไฟล์ {f.name}"))
            continue
        # fetched_at เป็น None โดยตั้งใจ — ไฟล์ที่เก็บไว้ไม่ได้บอกว่าโหลดมาเมื่อไร
        page = parse_detail(f.read_text(encoding="utf-8", errors="ignore"),
                            e.detail_url, e.source_program_id, None, e.level_hint)
        page.parsed_at = _now()
        page.source = "replay"
        pages.append(page)
    return {
        "mode": "replay",
        "started_at": started,
        "finished_at": _now(),
        "index_url": str(index_file),
        "index_status": PAGE_OK if entries else PAGE_STRUCTURE_CHANGED,
        "program_count": len(entries),
        "notes": notes,
        "programs": [asdict(p) for p in pages],
    }


def summarise(result: dict) -> str:
    """สรุปผลสั้น ๆ ให้คนอ่าน — ไม่ใช่ข้อมูลที่เอาไปใช้ต่อ"""
    mode = {"live": "โหลดจากเว็บ", "replay": "อ่านไฟล์ที่เก็บไว้"}.get(result.get("mode"), "?")
    rows = [f"โหมด: {mode} · หน้ารายการ: {result['index_status']} · พบ {result.get('program_count', 0)} สาขา"]
    for p in result["programs"]:
        if p["status"] != PAGE_OK:
            rows.append(f"  id={p['source_program_id']:<3} {p['status']} — {p.get('error') or ''}")
            continue
        fields = p["fields"]
        title = fields["title"]["value"] or "(ไม่มีชื่อ)"
        miss = [k for k, v in fields.items() if v["status"] == MISSING
                and k not in ("curriculum_year", "level_hint_from_index")]
        lec = fields["lecturers"]
        lec_n = len(lec["value"]) if lec["status"] == FOUND else 0
        doc = fields["documents"]
        doc_n = len(doc["value"]) if doc["status"] == FOUND else 0
        level = fields["level_th"]["value"] or fields["level_raw"]["value"] or "?"
        rows.append(f"  id={p['source_program_id']:<3} {title[:38]:<38} {level:<10} "
                    f"รายการอาจารย์ {lec_n:>2} · เอกสาร {doc_n} "
                    + (f"· อ่านไม่เจอ: {','.join(miss)}" if miss else ""))
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="อ่านหลักสูตรจากเว็บคณะ (อ่านอย่างเดียว)")
    ap.add_argument("--out", type=Path, help="ไฟล์ JSON ที่จะเขียนผล")
    ap.add_argument("--from-dir", type=Path, help="อ่านจากไฟล์ HTML ที่เก็บไว้ ไม่ต่อเน็ต")
    ap.add_argument("--save-html", type=Path, help="เก็บ HTML ดิบไว้ที่โฟลเดอร์นี้ด้วย")
    ap.add_argument("--delay", type=float, default=1.5, help="เว้นจังหวะระหว่างคำขอ (วินาที)")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.from_dir:
        result = collect_from_dir(args.from_dir)
    else:
        from pipeline.crawl.http import PoliteClient  # นำเข้าตอนใช้จริงเท่านั้น
        with PoliteClient(delay=args.delay) as client:
            result = collect(client, args.save_html)

    print(summarise(result))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nเขียนผลไว้ที่ {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
