"""
สกัดรายวิชาของทุกหลักสูตรในตารางจับคู่ไฟล์ (ยกเว้น cs66) พร้อมด่านตรวจ แล้วเขียนรายงาน

    python pipeline/mko/extract_all_subjects.py \
        --samples D:/workspace/course-advisor-system/samples
    python pipeline/mko/extract_all_subjects.py --samples <โฟลเดอร์> --only it66 atm
    python pipeline/mko/extract_all_subjects.py --samples <โฟลเดอร์> --rows atm 19-20

ผลลัพธ์: published-data/<ชื่อไฟล์ในฐาน>_subjects.json ต่อหลักสูตร และ EXTRACTION_REPORT.md
สคริปต์นี้ **ไม่เผยแพร่อะไรเลย** ทุกไฟล์ออกมาพร้อม `_gates.reviewed = false`
ซึ่ง subjects_db.py --publish จะปฏิเสธจนกว่าผู้ตรวจเทียบกับเล่มแล้วแก้เป็น true เอง

ทำไมไม่ใช้ parse_listing ของ extract_subjects.py
-----------------------------------------------
ตัวนั้นอ่านข้อความตาม "ลำดับในสตรีมของ PDF" ซึ่งใช้ได้กับ cs66 แต่เล่มอื่นลำดับในสตรีม
ไม่ตรงกับที่ตาเห็น: ตัวเลขหน่วยกิตของหัวข้อกลุ่มหลุดไปอยู่คนละบรรทัด และชื่อวิชาที่ยาว
ถูกตัดท่อน (วัดกับ animation64 หน้า 22: 0040101 ได้ชื่อไม่ครบ) ที่นี่จึงประกอบ "บรรทัด
ตามที่ตาเห็น" จากพิกัดของตัวอักษร (page_rows) แล้วแกะจากบรรทัดนั้น รหัสวิชาที่อยู่บรรทัด
เดียวกับชื่อ หรืออยู่บรรทัดของตัวเอง จึงผ่านตัวแกะตัวเดียวกัน (parse_listing ในไฟล์นี้)
extract_subjects.py ไม่ถูกแก้ เพื่อให้ผลของ cs66 ที่เผยแพร่แล้วสร้างซ้ำได้เหมือนเดิม

กติกาที่ถือตลอดไฟล์: ไม่เดา ไม่ซ่อมค่า
-----------------------------------
ชื่อ รหัส หน่วยกิต มาจากข้อความบนหน้าที่อ้างเท่านั้น การปรับข้อความมีสามอย่างและทำกับ
ทั้งหน้าแบบเดียวกันก่อนแกะ (ดู THAI_PUA, _line_cells, normalise)
    1. อักขระ Private Use U+F700–F71A ของฟอนต์ไทย -> สระ/วรรณยุกต์มาตรฐาน
    2. ช่องว่างทุกชนิดยุบเป็นช่องว่างเดียว อักขระความกว้างศูนย์ถูกตัด
    3. สระอำที่ฟอนต์วางเป็น "นิคหิต + า": ํา -> ำ และ **ช่องว่างความกว้างศูนย์** ที่อยู่
       ระหว่างพยัญชนะกับ า -> ำ (ฟอนต์แม็ปนิคหิตเป็น U+0020 ที่ไม่กินที่ วัดทั้ง 19 เล่ม:
       ช่องว่างความกว้างศูนย์เกือบทั้งหมดอยู่ในรูปนี้ ส่วนช่องว่างปกติหน้า า แทบไม่มี)
       ช่องว่างปกติหน้า า ไม่ถูกแตะ และแถวที่ยังมีรูปนั้นจะตกด่าน G1
สิ่งที่แกะไม่ได้ชัดจะเป็น needs_review พร้อมเหตุผล — ไม่มีการเติมค่าให้ดูครบ
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
DATA = HERE / "published-data"
SKIP = {"cs66.pdf"}          # เผยแพร่แล้ว และมีแถวที่ผู้ตรวจจัดประเภทด้วยมือ ห้ามเขียนทับ

# ---------------------------------------------------------------- ข้อความ

# ตารางมาตรฐานของฟอนต์ไทยบน Windows (รูปเยื้องซ้าย/ลดระดับของสระบนและวรรณยุกต์)
# ตรงกับ pipeline/clean.py ทุกตัวที่พบในคลัง (F701–F717) · F700 F711 F718–F71A ไม่พบ
# ในเล่มใดเลย ใส่ตามตารางมาตรฐานไว้ให้ครบ
THAI_PUA = {
    0xF700: "ฐ", 0xF701: "ิ", 0xF702: "ี", 0xF703: "ึ", 0xF704: "ื",
    0xF705: "่", 0xF706: "้", 0xF707: "๊", 0xF708: "๋", 0xF709: "์",
    0xF70A: "่", 0xF70B: "้", 0xF70C: "๊", 0xF70D: "๋", 0xF70E: "์",
    0xF70F: "ญ", 0xF710: "ั", 0xF711: "ํ", 0xF712: "็",
    0xF713: "่", 0xF714: "้", 0xF715: "๊", 0xF716: "๋", 0xF717: "์",
    0xF718: "ุ", 0xF719: "ู", 0xF71A: "ฺ",
}
_ZERO_WIDTH = re.compile("[\u200b-\u200d\u2060\ufeff\u00ad]")
_PRIVATE = re.compile("[\ue000-\uf8ff\ufffd]")       # PUA ที่เหลือ (ฟอนต์สัญลักษณ์) และ U+FFFD
_THAI = re.compile("[ก-ฮ]")
_LATIN = re.compile("[A-Za-z]")
# ำ ในตำแหน่งที่ภาษาไทยไม่มี = ฟอนต์เข้ารหัส า เป็น ำ (ma64: "กำรจัดกำรศึกษำ")
# หรือช่องว่างหน้า า ที่ไม่ได้มาจากนิคหิต — ชื่อที่อยู่บนหน้าแบบนี้เชื่อไม่ได้
_BAD_AM = re.compile("กำร|วิชำ|ภำษ|ศำสตร์|ศึกษำ|[ก-ฮ] า|ำ[ะ-ูๅ็-๎]")


def map_pua(s: str) -> str:
    return s.translate(THAI_PUA)


def normalise(s: str) -> str:
    """ข้อความที่ใช้แกะและเก็บ: แปลง PUA ยุบช่องว่างทุกชนิด และรวม ํ+า เป็น ำ"""
    s = _ZERO_WIDTH.sub("", map_pua(s))
    s = re.sub(r"ํ([่-๋]?)า", r"\1ำ", s)
    return re.sub(r"\s+", " ", s).strip()        # \s ของ Python รวม NBSP และช่องว่างยูนิโค้ดทุกชนิด


def squeeze(s: str) -> str:
    """รูปที่ใช้เทียบข้อความยกมา: ตัดช่องว่าง "ทุกชนิด" ไม่ใช่แค่ช่องว่างธรรมดา"""
    return re.sub(r"\s+", "", _ZERO_WIDTH.sub("", s))


def fold(s: str) -> str:
    """รูปที่ใช้เทียบกับ page.get_text() ดิบ ซึ่งนิคหิตหายไปแล้ว (ำ/า แยกไม่ได้ในข้อความดิบ)"""
    return squeeze(normalise(s)).replace("ำ", "า")


# ---------------------------------------------------------------- บรรทัดตามที่ตาเห็น

@dataclass
class Row:
    page: int
    y: float
    cells: list[str]
    x0: float = 0.0
    height: float = 842.0

    @property
    def text(self) -> str:
        return " ".join(self.cells)


def _is_base(ch: str) -> bool:
    return "ก" <= ch <= "ฮ" or "่" <= ch <= "๋"


def _line_cells(chars: list[dict], size: float) -> list[str]:
    """
    ตัวอักษรของหนึ่งบรรทัด -> ช่องข้อความ (แบ่งเมื่อเว้นระยะกว้างแบบคอลัมน์)

    จุดที่ต้องทำระดับตัวอักษร: นิคหิตของสระอำถูกฟอนต์แม็ปเป็นช่องว่าง "กว้างศูนย์"
    ถ้าปล่อยให้เป็นช่องว่างธรรมดา "จำนวน" จะกลายเป็น "จ านวน" และแยกจากช่องว่างจริงไม่ได้อีก
    """
    out, buf, prev_x1 = [], "", None
    pending_am = False
    for i, c in enumerate(chars):
        ch = map_pua(c["c"])
        x0, _, x1, _ = c["bbox"]
        if ch.isspace() and x1 - x0 < 0.5 and buf and _is_base(buf[-1]) \
                and i + 1 < len(chars) and chars[i + 1]["c"] == "า":
            pending_am = True
            prev_x1 = x1
            continue
        if pending_am:
            ch, pending_am = "ำ", False
        if prev_x1 is not None and x0 - prev_x1 > 0.75 * size and buf.strip():
            out.append(buf)
            buf = ""
        buf += ch
        prev_x1 = x1
    out.append(buf)
    cells = []
    for part in out:
        cells += [normalise(p) for p in re.split(r"\s{3,}", part)]
    return [c for c in cells if c]


def page_rows(page) -> list[Row]:
    """บรรทัดของหน้าเรียงบนลงล่าง แต่ละบรรทัดคือช่องข้อความเรียงซ้ายไปขวา"""
    return page_text(page)[0]


def page_text(page) -> tuple[list[Row], list[str]]:
    """(บรรทัดตามที่ตาเห็น, ช่องข้อความตามลำดับในสตรีมของ PDF) — ข้อความชุดเดียวกัน เรียงสองแบบ"""
    import pymupdf
    frags = []                                   # (เส้นฐาน y, x0, ขนาดตัวอักษร, ช่อง)
    for block in page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines", []):
            chars = [c for s in line["spans"] for c in s["chars"]]
            if not chars:
                continue
            size = max(s["size"] for s in line["spans"])
            cells = _line_cells(chars, size)
            if cells:
                first = next(c for c in chars if not c["c"].isspace())
                frags.append((first["origin"][1], first["bbox"][0], size, cells))
    stream = [c for f in frags for c in f[3]]
    frags.sort(key=lambda f: (f[0], f[1]))
    rows: list[list] = []
    for f in frags:
        if rows and abs(f[0] - rows[-1][0][0]) < 0.3 * max(f[2], rows[-1][0][2]):
            rows[-1].append(f)
        else:
            rows.append([f])
    height = page.rect.height
    return [Row(page.number + 1, r[0][0], [c for f in sorted(r, key=lambda f: f[1]) for c in f[3]],
                min(f[1] for f in r), height) for r in rows], stream


def stream_quote(stream: list[str], code: str, name: str, hours: str) -> str | None:
    """
    ข้อความยกมาตามลำดับในสตรีม: ตั้งแต่ช่องที่ขึ้นต้นด้วยรหัส จนครบชื่อไทยและหน่วยกิต

    ใช้เมื่อได้ เพราะเป็นลำดับเดียวกับ page.get_text() ที่ผู้ตรวจใช้ค้น (และเป็นรูปเดียวกับ
    cs66_subjects.json) · ถ้าระหว่างทางมีรหัสวิชาอื่นแทรก แปลว่าสตรีมเรียงเป็นคอลัมน์ ใช้ไม่ได้
    """
    for i, cell in enumerate(stream):
        if not cell.startswith(code):
            continue
        for j in range(i, min(i + 8, len(stream))):
            if j > i and ANY_CODE.search(stream[j]):
                break
            quote = " ".join(stream[i:j + 1])
            if squeeze(name) in squeeze(quote) and hours in squeeze(quote):
                return quote
    return None


_FURNITURE = re.compile(r"มคอ\.?\s*2|มหาวิทยาลัยราชภัฏ|^[\d\s|–-]+$")


def drop_furniture(rows: list[Row]) -> list[Row]:
    """ตัดหัว/ท้ายกระดาษ ("มคอ. 2", ชื่อคณะ, เลขหน้า) — เฉพาะที่อยู่ขอบบน/ล่างของหน้าจริง"""
    return [r for r in rows
            if not ((r.y < 0.09 * r.height or r.y > 0.87 * r.height) and _FURNITURE.search(r.text))]


# ---------------------------------------------------------------- หาช่วงหน้าจากหัวข้อ

_NUM = r"(?:\d+(?:\.\d+)*[.)]?)"
_HEADS = {"listing": "รายวิชา", "plan": "แผนการศึกษา", "desc": "คำอธิบายรายวิชา"}
# หัวข้อถัดจากคำอธิบายรายวิชา: "3.2 ชื่อ-สกุล … ของอาจารย์" · "3.2 อาจารย์ผู้สอน" · หรือ "หมวดที่ 4"
_DESC_END = re.compile(r"^(?:หมวดที่4|3\.2\)?(?:ชื่อ|อาจารย์)|" + _NUM + r"?ชื่อ.{0,60}อาจารย์)")


def hkey(s: str) -> str:
    """รูปที่ใช้เทียบ "หัวข้อ" เท่านั้น (พับ ำ→า เพราะบางเล่มหัวข้อพิมพ์ด้วยฟอนต์ที่สลับสองตัวนี้)"""
    return squeeze(s).replace("ำ", "า")


def locate_sections(rows: list[Row]) -> tuple[dict | None, list[str]]:
    """
    ตำแหน่ง (ดัชนีใน rows) ของหัวข้อ รายวิชา / แผนการศึกษา / คำอธิบายรายวิชา / จุดจบคำอธิบาย

    ต้องเจอหัวข้อละ "หนึ่งที่" และเรียงตามลำดับ ไม่งั้นคืน None พร้อมเหตุผล — ไม่เลือกให้เอง
    หัวข้อที่มีเลขกำกับ ("3.1.3 รายวิชา") ชนะคำลอย ๆ ("รายวิชา" ที่เป็นหัวตารางในหมวด 4)
    """
    why: list[str] = []
    found: dict[str, int] = {}
    for kind, word in _HEADS.items():
        numbered = [i for i, r in enumerate(rows) if re.fullmatch(_NUM + hkey(word), hkey(r.text))]
        bare = [i for i, r in enumerate(rows) if hkey(r.text) == hkey(word)]
        cands = numbered or bare
        label = "มีเลขกำกับ" if numbered else "ไม่มีเลขกำกับ"
        if len(cands) != 1:
            pages = [rows[i].page for i in cands]
            return None, why + [f"หัวข้อ \"{word}\" ({label}) พบ {len(cands)} ที่ หน้า {pages[:8]} "
                                f"— ต้องพบที่เดียว"]
        found[kind] = cands[0]
        why.append(f"{kind}: \"{rows[cands[0]].text}\" หน้า {rows[cands[0]].page} ({label} พบที่เดียว)")
    if not found["listing"] < found["plan"] < found["desc"]:
        return None, why + ["ลำดับหัวข้อไม่ใช่ รายวิชา -> แผนการศึกษา -> คำอธิบายรายวิชา"]
    end = next((i for i in range(found["desc"] + 1, len(rows))
                if _DESC_END.match(hkey(rows[i].text))), None)
    if end is None:
        return None, why + ["หาจุดสิ้นสุดของคำอธิบายรายวิชาไม่ได้ (ไม่พบ \"3.2 ชื่อ…/อาจารย์…\" หรือ \"หมวดที่ 4\")"]
    found["desc_end"] = end
    why.append(f"desc_end: \"{rows[end].text[:50]}\" หน้า {rows[end].page}")
    return found, why


# ---------------------------------------------------------------- แกะหน้ารายการ

CODE_AT = re.compile(r"^(\d{7})(?!\d)\s*(.*)$")
ANY_CODE = re.compile(r"(?<!\d)(\d{7})(?!\d)")
# 3(2-2-5) · 3(0-135) · 5(450) · ยอมช่องว่างและขีดยาวข้างใน แต่ไม่ยอมรูปอื่น (เช่น "6 (16 สัปดาห์)")
CREDITS = re.compile(r"(?<![\d.])(\d{1,2})\s*\(\s*\d+(?:\s*[-–]\s*\d+){0,2}\s*\)")
HEADER = re.compile(r"^\(?(\d{1,2}(?:\.\d{1,2})*)\s*[.)]?\s*([ก-ฮเ-ไ].*)$")
# หัวข้อกลุ่มที่เล่มไม่ใส่เลขกำกับ (ds2564 หน้า 19 "กลุ่มวิชาสิ่งทอและเครื่องนุ่งห่ม")
UNNUMBERED = re.compile(r"^(กลุ่มวิชา|กลุ่มที่\s*\d|แขนงวิชา)")
UNITS = re.compile(r"(?:จำนวน|ให้เรียน|เรียน)?\s*(ไม่น้อยกว่า|อย่างน้อย)?\s*(\d+)\s*หน่วยกิต")
UNITS_ONLY = re.compile(r"^(ไม่น้อยกว่า|อย่างน้อย)?\s*(\d+)\s*หน่วยกิต$")
TABLE_HEAD = re.compile(r"^(รหัสวิชา|ชื่อวิชา|น\s*\(ท)")
NOTE = re.compile(r"^(หมายเหตุ|\*|ให้|และให้|เลือก|โดย|ทั้งนี้|นักศึกษา|มุ่งให้|แบ่งเป็น)|หน่วยกิต|รายวิชา")
SECTIONS = (("ศึกษาทั่วไป", "หมวดวิชาศึกษาทั่วไป"), ("เลือกเสรี", "หมวดวิชาเลือกเสรี"),
            ("เฉพาะ", "หมวดวิชาเฉพาะ"))


def parse_header(text: str) -> dict | None:
    """
    หัวข้อกลุ่มในหน้ารายการ: "1. หมวดวิชาศึกษาทั่วไป ไม่น้อยกว่า 30 หน่วยกิต" · "1.1 กลุ่มวิชาบังคับ
    24 หน่วยกิต" · "2) กลุ่มพัฒนาความเป็นมนุษย์ 8 หน่วยกิต" · "2.2.3) กลุ่ม…" · "กลุ่มวิชา…" (ไม่มีเลข)

    คืน number (None ถ้าไม่มีเลข), name, credits (None ถ้าบรรทัดไม่ได้ระบุ), minimum (มี ไม่น้อยกว่า)
    """
    if CODE_AT.match(text) or UNITS_ONLY.match(text):
        return None
    m = HEADER.match(text)
    if m:
        number, raw = m.group(1), m.group(2).strip()
    elif UNNUMBERED.match(text) and not CREDITS.search(text):
        number, raw = None, text
    else:
        return None
    u = UNITS.search(raw)
    name = (raw[:u.start()] if u else raw)
    name = re.sub(r"\s*(ไม่น้อยกว่า|อย่างน้อย|จำนวน)\s*$", "", name).strip(" :|")
    if not name or name == "หน่วยกิต" or name.startswith("ให้"):
        return None                                  # "2.3.2 ให้เลือกศึกษา…ต่อไปนี้" (ht61) คือข้อความกำกับ ไม่ใช่กลุ่ม
    return {"number": number, "dotted": bool(number) and "." in number, "name": name,
            "credits": int(u.group(2)) if u else None,
            "minimum": bool(re.search(r"ไม่น้อยกว่า|อย่างน้อย", raw))}


def section_of(name: str) -> str | None:
    """ชื่อหมวดมาตรฐานจากหัวข้อ "หมวด…" ในหน้า — ไม่ดูจากรหัสวิชา"""
    return next((std for key, std in SECTIONS if key in name), None)


@dataclass
class Group:
    number: str | None
    name: str
    credits: int | None
    minimum: bool
    page: int
    depth: int
    parent: "Group | None" = None
    children: list = field(default_factory=list)
    rows: list = field(default_factory=list)          # แถวรายวิชาที่อยู่ใต้หัวข้อนี้โดยตรง
    name_parts: list = field(default_factory=list)    # ชื่อหัวข้อที่ขึ้นบรรทัดใหม่ (ยังไม่ได้ต่อ)
    name_problem: str | None = None
    split_at: int | None = None                       # แถวตั้งแต่ลำดับนี้อยู่หลังข้อความ "ให้เลือก…ต่อไปนี้"
    note: str | None = None
    note_floor: int | None = None
    choose_all: bool = False                          # อยู่ใต้หัวข้อที่มีข้อความ "ให้เลือก…ต่อไปนี้" มาก่อน
    unknown: str | None = None                        # ข้อความที่จัดประเภทไม่ได้ซึ่งอยู่ก่อนแถวถัด ๆ ไป

    def path(self) -> list[str]:
        return (self.parent.path() if self.parent else []) + [self.name]

    def all_rows(self) -> list[dict]:
        return self.rows + [r for c in self.children for r in c.all_rows()]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def _split_credits(text: str) -> tuple[str, str | None, int | None]:
    """ตัดหน่วยกิตออกจากข้อความ คืน (ที่เหลือ, รูปที่พิมพ์ เช่น 3(2-2-5), จำนวนหน่วยกิต)"""
    m = CREDITS.search(text)
    if not m:
        return text, None, None
    rest = (text[:m.start()] + " " + text[m.end():]).strip()
    return re.sub(r"\s+", " ", rest), squeeze(m.group(0)).replace("–", "-"), int(m.group(1))


def parse_listing(rows: list[Row]) -> tuple[list[dict], list[Group], list[str]]:
    """
    รายวิชาจากบรรทัดของช่วงหน้ารายการ · คืน (รายวิชา, หัวข้อระดับบนสุด, ปัญหาระดับหน้ารายการ)

    รับได้ทั้งรหัสอยู่บรรทัดเดียวกับชื่อ ("0010102 ภาษาไทยเพื่อการสื่อสาร 3(3-0-6)") และรหัส
    อยู่บรรทัดของตัวเองแล้วชื่อ/หน่วยกิตตามมา · ชื่อที่ขึ้นบรรทัดใหม่ถูกเก็บเป็นท่อน ๆ ไว้ก่อน
    การต่อท่อนทำใน finish_names ซึ่งต้องมีหลักฐานจากที่อื่นในเล่ม

    บรรทัดที่ไม่รู้ว่าคืออะไรไม่ถูกทิ้งเงียบ: ถ้ามีหน่วยกิตแต่ไม่มีรหัสเจ็ดหลัก (attm หน้า 18 พิมพ์
    รหัสหกหลัก) จะเป็นปัญหาระดับหน้ารายการ · ถ้าเป็นข้อความไทยลอยหลังรายการที่ครบแล้ว อาจเป็น
    หัวข้อกลุ่มที่ไม่เข้ารูป แถวถัดไปจนถึงหัวข้อถัดไปจึงถูกทำเครื่องหมายให้คนดู
    """
    subjects: list[dict] = []
    roots: list[Group] = []
    problems: list[str] = []
    stack: list[Group] = []
    dotted_depth = numbered_depth = 0
    cur: dict | None = None
    state = "start"                       # start | header | entry | note
    alt_next = False
    last_page = None

    for row in rows:
        text = row.text
        if TABLE_HEAD.match(text):
            continue
        new_page = last_page is not None and row.page != last_page
        last_page = row.page
        g = stack[-1] if stack else None
        if len(ANY_CODE.findall(text)) > (1 if CODE_AT.match(text) else 0):
            # รหัสวิชาที่ไม่ได้อยู่ต้นบรรทัด = รายการสองคอลัมน์ หรือบรรทัดที่เหลื่อมกัน แถวนั้นจะตกหล่น
            problems.append(f"หน้า {row.page}: มีรหัสวิชาที่ไม่ได้อยู่ต้นบรรทัด แกะไม่ได้: \"{text[:80]}\"")

        u = UNITS_ONLY.match(text)
        if u and state == "header" and g.credits is None:
            g.credits, g.minimum = int(u.group(2)), g.minimum or bool(u.group(1))
            continue

        head = parse_header(text)
        if head:
            cur, alt_next = None, False
            if head["name"].startswith("หมวด"):
                depth = 0
            elif head["number"] is None:
                depth = numbered_depth + 1               # หัวข้อไม่มีเลข = ลูกของหัวข้อมีเลขตัวล่าสุด
            elif head["dotted"]:
                depth = head["number"].count(".")
            else:
                # "1)" "(2)" ไม่บอกระดับในตัวเอง (bio2568 ใช้ "(1)" ซ้อนกันสองชั้น) ระดับจึงมาจาก
                # ความต่อเนื่องของเลข: ต่อจากหัวข้อระดับไหน = พี่น้องระดับนั้น · เริ่ม 1 ใหม่ = ลูก
                n = int(head["number"])
                levels = [k for k in range(len(stack) - 1, dotted_depth, -1)
                          if stack[k].number and "." not in stack[k].number
                          and int(stack[k].number) + 1 == n]
                if levels:
                    depth = levels[0]
                    if len(levels) > 1:
                        problems.append(f"หน้า {row.page}: หัวข้อ \"{text[:50]}\" ต่อเลขได้มากกว่าหนึ่งระดับ "
                                        f"จัดเป็นระดับลึกสุด — ต้องดูโครงหัวข้อ")
                else:
                    depth = (numbered_depth if n == 1 else dotted_depth) + 1
                    if n != 1:
                        problems.append(f"หน้า {row.page}: หัวข้อ \"{text[:50]}\" เลขไม่ต่อจากหัวข้อก่อนหน้า "
                                        f"จัดระดับไม่ได้แน่ชัด")
            depth = min(depth, len(stack))               # ระดับที่ไม่มีพ่อ -> ต่อใต้ระดับที่มีจริง
            if head["number"] is not None:
                numbered_depth = depth
                if head["dotted"] or depth == 0:
                    dotted_depth = depth
            parent = stack[depth - 1] if depth else None
            g = Group(head["number"], head["name"], head["credits"], head["minimum"], row.page,
                      depth, parent, name_parts=[head["name"]],
                      choose_all=bool(parent and (parent.choose_all or parent.split_at is not None)))
            (parent.children if parent else roots).append(g)
            stack = stack[:depth] + [g]
            state = "header"
            continue

        m = CODE_AT.match(text)
        if m:
            cur = {"code": m.group(1), "page": row.page, "parts": [], "hours": None,
                   "credits": None, "quote": [text], "problems": [], "group": g, "alt": alt_next}
            alt_next = False
            subjects.append(cur)
            if g is None:
                cur["problems"].append("รายวิชาอยู่ก่อนหัวข้อหมวด/กลุ่มใด ๆ")
            else:
                g.rows.append(cur)
                if g.unknown:
                    cur["problems"].append(f"อยู่หลังข้อความที่จัดประเภทไม่ได้ (อาจเป็นหัวข้อกลุ่ม): \"{g.unknown[:60]}\"")
            _take(cur, [CODE_AT.match(row.cells[0]).group(2)] + row.cells[1:], code_row=True)
            state = "entry"
            continue

        if text == "หรือ" and state == "entry":
            cur["alt"] = alt_next = True                 # "ก หรือ ข" = ให้เลือกอย่างใดอย่างหนึ่ง
            cur, state = None, "note"
            continue

        has_thai = bool(_THAI.search(text))
        is_note = bool(NOTE.search(text)) and not CREDITS.search(text)
        if state == "entry" and new_page and not is_note:
            # ท่อนที่เหลือของรายการอยู่อีกหน้า อ้างหน้าเดียวไม่ได้
            cur["problems"].append("รายการคร่อมหน้า มีข้อความต่อเนื่องอยู่หน้าถัดไป")
            cur, state = None, "note"
        if state == "entry" and not is_note:
            ended = any(k == "en" for k, _ in cur["parts"]) and cur["hours"]
            if not (has_thai and ended):
                cur["quote"].append(text)
                _take(cur, row.cells, code_row=False)
                continue
            # ข้อความไทยหลังรายการที่ครบแล้ว และไม่ใช่หมายเหตุ/หัวข้อที่รู้จัก
            if g is not None:
                g.unknown = text
            problems.append(f"หน้า {row.page}: ข้อความที่จัดประเภทไม่ได้หลังรายวิชา {cur['code']}: \"{text[:80]}\"")
            cur, state = None, "note"
            continue
        if CREDITS.search(text):
            problems.append(f"หน้า {row.page}: บรรทัดมีหน่วยกิตแต่ไม่มีรหัสวิชาเจ็ดหลักนำหน้า "
                            f"แกะเป็นรายวิชาไม่ได้: \"{text[:80]}\"")
            continue
        if state == "header" and has_thai and not NOTE.search(text) and len(text) <= 60:
            g.name_parts.append(text)                    # ชื่อหัวข้อขึ้นบรรทัดใหม่
            continue
        if g is not None and has_thai:
            _group_note(g, text)
        cur, state = None, "note"

    return subjects, roots, problems


def _group_note(g: Group, text: str) -> None:
    """ข้อความ "ให้เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า N หน่วยกิต" แบ่งกลุ่มเป็นส่วนต้องเรียนกับส่วนให้เลือก"""
    if "เลือก" in text and "ต่อไปนี้" in text and g.split_at is None:
        g.split_at, g.note = len(g.rows), text
        u = UNITS.search(text)
        g.note_floor = int(u.group(2)) if u else None
    elif g.note is None and "เลือก" in text:
        g.note = text


def _take(cur: dict, cells: list[str], code_row: bool) -> None:
    """เก็บช่องข้อความของหนึ่งบรรทัดเข้ารายการ: หน่วยกิต ท่อนชื่อไทย ท่อนชื่ออังกฤษ"""
    for cell in cells:
        rest, hours, credits = _split_credits(cell)
        if hours:
            if cur["hours"]:
                cur["problems"].append(f"พบหน่วยกิตสองค่าในรายการเดียว ({cur['hours']} และ {hours})")
            else:
                cur["hours"], cur["credits"] = hours, credits
        if not rest:
            continue
        kind = "th" if _THAI.search(rest) else ("en" if _LATIN.search(rest) else "other")
        if kind == "other":
            cur["problems"].append(f"มีข้อความที่ไม่ใช่ชื่อวิชา: \"{rest}\"")
            continue
        if kind == "th" and any(k == "en" for k, _ in cur["parts"]):
            cur["problems"].append("มีข้อความไทยต่อท้ายชื่ออังกฤษ (บรรทัดในเล่มอาจเหลื่อมกัน)")
        if code_row and kind == "en" and not cur["parts"]:
            cur["problems"].append("บรรทัดรหัสวิชาไม่มีชื่อไทย (บรรทัดในเล่มอาจเหลื่อมกัน)")
        cur["parts"].append((kind, rest))


def _space_at(text: str, n: int) -> bool | None:
    """หลังอักขระที่ไม่ใช่ช่องว่างตัวที่ n ของ text เป็นช่องว่างหรือไม่ (None = text จบพอดี)"""
    seen = 0
    for i, ch in enumerate(text):
        seen += not ch.isspace()
        if seen == n:
            return text[i + 1].isspace() if i + 1 < len(text) else None
    return None


def join_wrapped(parts: list[str], occurrences: list[tuple[str, str, int]]) -> tuple[str | None, str]:
    """
    ต่อชื่อไทยที่ขึ้นบรรทัดใหม่ โดยใช้ที่อื่นในเล่มที่พิมพ์ชื่อของรหัสเดียวกันเป็นหลักฐานของรอยต่อ

    ภาษาไทยไม่เว้นวรรคระหว่างคำ รอยขึ้นบรรทัดใหม่จึงอาจมีหรือไม่มีช่องว่างก็ได้ และช่องว่างท้ายบรรทัด
    ใน PDF ก็ไม่ใช่หลักฐาน (วัดแล้วขัดกับชื่อที่พิมพ์บรรทัดเดียว) ตัวอักษรทุกตัวมาจากหน้ารายการ
    ส่วน "มีช่องว่างที่รอยต่อหรือไม่" ต้องเห็นจากที่ที่ชื่อนี้ไม่ได้ขึ้นบรรทัดใหม่ตรงจุดเดียวกัน
    (occurrences = [(บรรทัดชื่อ, บรรทัดถัดไป, หน้า)] ของรหัสนี้ในแผนการศึกษา/คำอธิบายรายวิชา)
    คืน (ชื่อ หรือ None ถ้าไม่มีหลักฐาน/หลักฐานขัดกัน, คำอธิบาย)
    """
    full = "".join(squeeze(p) for p in parts)
    name, used, at = parts[0], set(), 0
    for a, b in zip(parts, parts[1:]):
        at += len(squeeze(a))
        votes: dict[bool, int] = {}
        for line1, line2, page in occurrences:
            n1 = len(squeeze(line1))
            if not squeeze(line1 + line2).startswith(full) or at == n1:
                continue                                 # คนละชื่อ หรือขึ้นบรรทัดใหม่ตรงจุดเดียวกัน
            space = _space_at(line1, at) if at < n1 else _space_at(line2, at - n1)
            if space is not None:
                votes.setdefault(space, page)
        if len(votes) != 1:
            why = "หลักฐานขัดกันเอง" if votes else "ไม่พบที่อื่นในเล่มที่พิมพ์รอยต่อนี้ในบรรทัดเดียว"
            return None, f"ชื่อไทยขึ้นบรรทัดใหม่ ({' / '.join(parts)}) ยืนยันรอยต่อไม่ได้: {why}"
        (space, page), = votes.items()
        used.add(page)
        name += (" " if space else "") + b
    return name, f"รอยต่อยืนยันจากหน้า {sorted(used)}"


def finish_names(subjects: list[dict], occurrences: dict[str, list]) -> None:
    """ประกอบชื่อจากท่อน และเก็บปัญหาของแต่ละแถว (แถวที่มีปัญหา = needs_review)"""
    for s in subjects:
        th = [t for k, t in s["parts"] if k == "th"]
        en = [t for k, t in s["parts"] if k == "en"]
        problems = s["problems"]
        s["name_th"] = s["name_en"] = s["joined"] = None
        if not th:
            problems.append("แกะชื่อไทยไม่ได้")
        elif len(th) == 1:
            s["name_th"] = th[0]
        else:
            s["name_th"], why = join_wrapped(th, occurrences.get(s["code"], []))
            if s["name_th"]:
                s["joined"] = why
            else:
                problems.append(why)
        if en:
            s["name_en"] = " ".join(en)             # อังกฤษตัดบรรทัดที่ช่องว่างเสมอ
        if s["credits"] is None:
            problems.append("แกะหน่วยกิตไม่ได้")
        if s["name_th"]:
            if _PRIVATE.search(s["name_th"]):
                problems.append("ชื่อไทยยังมีอักขระ Private Use/อักขระแทนที่")
            if _BAD_AM.search(s["name_th"]):
                problems.append("ชื่อไทยมีสระอำ/ช่องว่างหน้า า ในตำแหน่งที่เป็นไปไม่ได้")
            if s["name_en"] is None and re.search(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}\s*$", s["name_th"]):
                problems.append("ชื่อไทยและชื่ออังกฤษอยู่ช่องเดียวกัน แยกไม่ได้แน่ชัด")
        if s["name_en"] and _PRIVATE.search(s["name_en"]):
            problems.append("ชื่ออังกฤษยังมีอักขระ Private Use/อักขระแทนที่")
        g = s["group"]
        while g is not None:
            if g.name_problem:
                problems.append(g.name_problem)
            g = g.parent


def finish_groups(roots: list[Group], seen_headers: dict[str, str]) -> None:
    """ชื่อหัวข้อที่ขึ้นบรรทัดใหม่: ใช้ได้เมื่อหัวข้อเดียวกันถูกพิมพ์ในบรรทัดเดียวที่อื่นในเล่ม"""
    for root in roots:
        for g in root.walk():
            if len(g.name_parts) > 1:
                hit = seen_headers.get(squeeze("".join(g.name_parts)))
                g.name = hit or " ".join(g.name_parts)
                if not hit:
                    g.name_problem = (f"ชื่อหัวข้อกลุ่มขึ้นบรรทัดใหม่ ({' / '.join(g.name_parts)}) หน้า {g.page} "
                                      f"และไม่พบหัวข้อนี้พิมพ์ในบรรทัดเดียวที่อื่นในเล่ม")


def requirement_of(s: dict) -> tuple[str, str | None]:
    """
    ข้อกำหนดของวิชาจากถ้อยคำในเล่ม · คืน (ค่า, ข้อความในเล่มที่ใช้ตัดสิน ถ้าไม่ใช่กรณีทั่วไป)

    ต่างจาก extract_subjects.requirement_of ตรงที่ไม่เหมาว่ากลุ่มฝึกประสบการณ์/สหกิจเป็น
    choose_group ทั้งกลุ่ม — cs66 ต้องแก้ 4124813 ด้วยมือเพราะกติกานั้น ที่นี่ตัดสินจากข้อความ
        อยู่ใต้หัวข้อที่มีคำว่า "เลือก"                       -> elective
        อยู่ติดกับบรรทัด "หรือ" (ก หรือ ข)                    -> choose_group
        อยู่หลังข้อความ "ให้เลือก…ต่อไปนี้" ในกลุ่มเดียวกัน   -> choose_group
        อยู่ในกลุ่มเดียวกันแต่ก่อนข้อความนั้น/ไม่ติด "หรือ"   -> required_in_group
        นอกนั้น                                              -> required (แล้วให้ด่าน G5 จับยอด)
    """
    g: Group | None = s["group"]
    if g is None:
        return "required", None
    if any("เลือก" in n for n in g.path()):
        return "elective", None
    if s["alt"]:
        return "choose_group", "เล่มคั่นวิชานี้กับวิชาข้างเคียงด้วยบรรทัด \"หรือ\""
    if g.split_at is not None:
        after = g.rows.index(s) >= g.split_at
        return ("choose_group" if after else "required_in_group",
                f"\"{g.note}\" — วิชานี้อยู่{'หลัง' if after else 'ก่อน'}ข้อความนี้ในกลุ่ม")
    if any(r["alt"] for r in g.rows):
        return "required_in_group", "อยู่กลุ่มเดียวกับวิชาที่เล่มคั่นด้วย \"หรือ\" แต่ตัววิชานี้ไม่ได้ถูกคั่น"
    if g.choose_all:
        p = g.parent
        while p.split_at is None:
            p = p.parent
        return "choose_group", f"หัวข้อแม่มีข้อความ \"{p.note}\" อยู่ก่อนกลุ่มนี้"
    return "required", None


# ---------------------------------------------------------------- คำอธิบายรายวิชา / วิชาบังคับก่อน

# "วิชาบังคับก่อน :" · "รายวิชาบังคับก่อน:" · "รายวิชาที่ต้องเรียนก่อน:" (en60/en65 ใช้ถ้อยคำหลังนี้)
PREREQ = re.compile(r"(?:ราย)?วิชา(?:บังคับก่อน|ที่ต้องเรียนก่อน)\s*[:：]?\s*")
# ถ้อยคำอื่นที่อาจเป็นเงื่อนไขก่อนเรียน แต่ตัวแกะนี้ไม่ได้แกะ — เจอเมื่อไร ห้ามสรุปว่า "ไม่มี"
PREREQ_OTHER = re.compile(r"ต้องเรียน\S{0,20}ก่อน|เรียนมาก่อน|ต้อง(?:สอบ)?ผ่าน|เคยเรียน|เรียนควบคู่|"
                          r"บังคับร่วม|[Pp]re-?requisite|บังคับก่อน")


def parse_descriptions(rows: list[Row], names: dict[str, str]) -> tuple[dict[str, dict], list[dict], list[str]]:
    """
    บล็อกคำอธิบายของแต่ละวิชา และวิชาบังคับก่อน · คืน (บล็อกตามรหัส, วิชาบังคับก่อน, บันทึก)

    บล็อกเริ่มที่บรรทัดซึ่งขึ้นต้นด้วยรหัสวิชาและมีหน่วยกิตในบรรทัดเดียวกัน เจ้าของเงื่อนไข
    คือบล็อกที่มีบรรทัด "วิชาบังคับก่อน" อยู่ข้างใน · ออกแถวเฉพาะเมื่อข้อความเป็นรายการรหัส
    ล้วน ("รหัส ชื่อ [และ รหัส ชื่อ]") ถ้ามี "หรือ" มีเงื่อนไขอื่นพ่วง หรือไม่มีรหัส จะไม่ออกแถว
    และ **ไม่ถือว่าตรวจวิชานั้นแล้ว** (checked = None) เพราะผู้ตอบจะแปล "ตรวจแล้วไม่มีแถว"
    ว่า "เอกสารไม่ได้ระบุวิชาบังคับก่อน" ซึ่งผิด
    """
    blocks: dict[str, dict] = {}
    order: list[dict] = []
    for i, row in enumerate(rows):
        m = CODE_AT.match(row.text)
        if order and order[-1]["end"] is None and ((m and CREDITS.search(row.text)) or parse_header(row.text)):
            order[-1]["end"] = i                 # บล็อกจบที่วิชาถัดไป หรือหัวข้อกลุ่มถัดไป
        if m and CREDITS.search(row.text):
            order.append({"code": m.group(1), "page": row.page, "start": i, "end": None})

    prereqs: list[dict] = []
    notes: list[str] = []
    for b in order:
        body = rows[b["start"]:b["end"]]             # end = None คือถึงท้ายช่วงคำอธิบาย
        b["checked"] = b["page"]
        stated = [k for k, r in enumerate(body) if PREREQ.search(r.text)]
        other = [r for k, r in enumerate(body) if PREREQ_OTHER.search(PREREQ.sub("", r.text))
                 and not (stated and re.search(r"[Pp]re-?requisite", r.text))]
        pairs, problem, quote_rows = [], None, []
        head = squeeze(_split_credits(CODE_AT.match(body[0].text).group(2))[0])
        nxt = squeeze(body[1].text) if len(body) > 1 else ""
        want = squeeze(names.get(b["code"], ""))
        if want and not (want == head or (want.startswith(head) and (head + nxt).startswith(want))):
            # cos66: รหัส 4132126 ในหน้ารายการกับในคำอธิบายเป็นคนละวิชา — ถือว่ายังไม่ได้ตรวจ
            problem = (f"ชื่อที่หัวคำอธิบายไม่ตรงกับชื่อในหน้ารายการ (\"{body[0].text[:70]}\") "
                       f"จึงไม่ยืนยันว่าเป็นคำอธิบายของวิชาเดียวกัน")
        elif len(stated) > 1:
            problem = "มีข้อความวิชาบังคับก่อนมากกว่าหนึ่งที่ในคำอธิบายเดียว"
        elif stated:
            k = stated[0]
            codes, problem, used = _plain_codes(body, k, names)
            quote_rows = [r for r in body[:k + used] if r.page == body[k].page]   # ติดกันบนหน้าเดียว
            if not problem:
                pairs = [(b["code"], c) for c in codes]
        if not problem and other:
            problem = f"มีถ้อยคำเงื่อนไขก่อนเรียนแบบอื่นที่ไม่ได้แกะ: \"{other[0].text[:80]}\""
        if problem:
            b["checked"] = None
            notes.append(f"{b['code']} หน้า {body[stated[0]].page if stated else b['page']}: {problem}"
                         + (f" — \"{' '.join(r.text for r in body[stated[0]:stated[0] + 3])[:200]}\""
                            if stated else ""))
        for owner, code in pairs:
            prereqs.append({"subject_code": owner, "prerequisite_code": code,
                            "evidence": {"file": None, "pdf_page": body[stated[0]].page,
                                         "quote": " ".join(r.text for r in quote_rows)[-300:]},
                            "status": "candidate"})
        if b["code"] in blocks:
            if blocks[b["code"]].get("pairs") != pairs:
                notes.append(f"{b['code']}: มีคำอธิบายสองที่ (หน้า {blocks[b['code']]['page']} และ "
                             f"{b['page']}) และเงื่อนไขไม่ตรงกัน")
                blocks[b["code"]]["checked"] = None
            prereqs[:] = prereqs[:len(prereqs) - len(pairs)]      # ไม่ออกแถวซ้ำจากบล็อกที่สอง
            continue
        b["pairs"] = pairs
        blocks[b["code"]] = b
    return blocks, prereqs, notes


def _plain_codes(body: list[Row], k: int, names: dict[str, str]) -> tuple[list[str], str | None, int]:
    """
    รหัสในข้อความวิชาบังคับก่อนที่เริ่มบรรทัด k · คืน (รหัส, ปัญหาถ้าไม่ใช่รายการล้วน, จำนวนบรรทัดที่ใช้)

    ใช้ชื่อวิชาจากหน้ารายการเป็นตัวบอกขอบเขต: หลังรหัสต้องตามด้วยชื่อของรหัสนั้น (ข้ามบรรทัดได้)
    สิ่งที่ตามหลังชื่อต้องเป็น จบบรรทัด หรือ "และ"/"," ตามด้วยรหัสถัดไป เท่านั้น
    """
    text = PREREQ.split(body[k].text, 1)[1]
    tail = [r.text for r in body[k + 1:k + 4]]
    if not ANY_CODE.search(text):
        if re.fullmatch(r"(ไม่มี|-|–|none|None)?\.?", text.strip()):
            return [], None, 1
        return [], "ระบุวิชาบังคับก่อนโดยไม่มีรหัสวิชาเจ็ดหลัก", 1
    codes, used = [], 1
    stream = squeeze(text)
    while True:
        m = re.match(r"(\d{7})(?!\d)", stream)
        if not m:
            return codes, ("มีเงื่อนไขอื่นต่อท้ายรหัสวิชา ไม่ใช่รายการรหัสล้วน" if codes
                           else "ข้อความวิชาบังคับก่อนไม่ได้ขึ้นต้นด้วยรหัสวิชาเจ็ดหลัก"), used
        code, stream = m.group(1), stream[7:]
        name = squeeze(names.get(code, ""))
        if not name:
            # รหัสนอกรายการ: ไม่รู้ขอบเขตชื่อ ยอมได้เฉพาะเมื่อทั้งบรรทัดไม่มีคำเชื่อม/รหัสอื่น
            if "หรือ" in stream or ANY_CODE.search(stream):
                return codes + [code], "รหัสอยู่นอกรายการวิชาและมีข้อความต่อท้ายที่แกะไม่ได้", used
            return codes + [code], None, used
        while not stream.startswith(name) and name.startswith(stream) and used <= len(tail) \
                and not CODE_AT.match(tail[used - 1]):
            stream += squeeze(tail[used - 1])        # ชื่อขึ้นบรรทัดใหม่
            used += 1
        if not stream.startswith(name):
            return codes + [code], f"ชื่อหลังรหัส {code} ไม่ตรงกับชื่อในหน้ารายการ จึงหาขอบเขตข้อความไม่ได้", used
        codes.append(code)
        stream = stream[len(name):]
        if not stream:
            nxt = tail[used - 1] if used <= len(tail) else ""
            if re.match(r"(หรือ|และ|,)", nxt) or (CODE_AT.match(nxt) and not CREDITS.search(nxt)):
                return codes, "รายการวิชาบังคับก่อนต่อไปอีกบรรทัดโดยไม่อยู่ในรูปรายการล้วน", used
            return codes, None, used
        if stream.startswith("หรือ"):
            return codes, "เชื่อมด้วย \"หรือ\" (เป็นทางเลือก โครงข้อมูลเก็บไม่ได้)", used
        m = re.match(r"(และ|,)", stream)
        if not m:
            return codes, "มีเงื่อนไขอื่นต่อท้ายรหัสวิชา ไม่ใช่รายการรหัสล้วน", used
        stream = stream[m.end():]
        if not stream and used <= len(tail):
            stream = squeeze(tail[used - 1])         # "… และ" แล้วรหัสถัดไปอยู่บรรทัดใหม่
            used += 1


# ---------------------------------------------------------------- ด่านตรวจ

REQS = ("required", "elective", "choose_group", "required_in_group")
PASS, FAIL, SKIPPED = "ผ่าน", "ไม่ผ่าน", "ไม่ได้ประเมิน"


def credit_sum(rows: list[dict]) -> int:
    """หน่วยกิตรวมนับรหัสละครั้ง (เล่มพิมพ์รหัสซ้ำได้)"""
    return sum({r["code"]: r["credits"] or 0 for r in rows}.values())


def gate_structure(roots: list[Group]) -> tuple[str, list[str]]:
    """
    G5: หัวข้อที่ระบุหน่วยกิตและรายวิชาใต้หัวข้อเป็น required ทั้งหมด — ยอดรวมต้องตรงกับหัวข้อ

    ที่เข้มกว่าโจทย์หนึ่งข้อ: หัวข้อที่เขียน "ไม่น้อยกว่า N" ก็ตรวจด้วย ถ้ารายวิชาที่จัดเป็น
    required ทั้งหมดรวมแล้ว "ไม่เท่ากับ N" ถือว่าไม่ผ่าน เพราะแปลได้สองทางคือจัดประเภทผิด
    (จริง ๆ เป็นกลุ่มให้เลือก) หรือแกะแถวไม่ครบ ซึ่งทั้งสองทางต้องให้คนดู
    """
    lines, bad, checked = [], 0, 0

    def walk(g: Group):
        nonlocal bad, checked
        rows = g.all_rows()
        label = f"{' > '.join(g.path())} (หน้า {g.page})"
        if g.credits is not None and rows:
            if any(r["status"] != "candidate" for r in rows):
                lines.append(f"- ไม่ได้ตรวจ: {label} — มีแถว needs_review")
            elif all(r["requirement"] == "required" for r in rows):
                checked += 1
                total = credit_sum(rows)
                ok = total == g.credits
                bad += not ok
                kind = "ไม่น้อยกว่า " if g.minimum else ""
                lines.append(f"- {'ตรง' if ok else '**ไม่ตรง**'}: {label} หัวข้อระบุ {kind}{g.credits} "
                             f"· รายวิชาบังคับ {len({r['code'] for r in rows})} วิชารวม {total}")
        for c in g.children:
            walk(c)

    for g in roots:
        walk(g)
    if bad:
        return FAIL, lines
    if not checked:
        return SKIPPED, lines + ["- ไม่มีหัวข้อใดที่ระบุหน่วยกิตและมีรายวิชาเป็น required ทั้งหมด"]
    return PASS, lines


def gate_total(roots: list[Group], verified: int) -> tuple[str, list[str]]:
    """G7: บังคับ + ขั้นต่ำของกลุ่มเลือก/กลุ่มให้เลือก + ขั้นต่ำเลือกเสรี = หน่วยกิตรวมที่ตรวจแล้ว"""
    terms: list[tuple[str, int | None, str]] = []

    def walk(g: Group):
        label = " > ".join(g.path())
        rows = g.all_rows()
        if "เลือก" in g.name:
            terms.append((label, g.credits, "ขั้นต่ำที่หัวข้อระบุ (กลุ่มเลือก)"))
        elif g.children:
            if g.rows:
                terms.append((label, credit_sum(g.rows), "รายวิชาบังคับใต้หัวข้อโดยตรง"))
            for c in g.children:
                walk(c)
        elif not rows:
            terms.append((label, g.credits, "หัวข้อไม่มีรายวิชา ใช้ตัวเลขที่หัวข้อระบุ"))
        elif any(r["status"] != "candidate" for r in rows):
            terms.append((label, None, "มีแถว needs_review"))
        elif all(r["requirement"] == "required" for r in rows):
            terms.append((label, credit_sum(rows), "รวมรายวิชาบังคับ"))
        elif g.credits is None and g.split_at and g.note_floor is not None:
            must = credit_sum([r for r in rows if r["requirement"] == "required_in_group"])
            terms.append((label, must + g.note_floor,
                          f"ต้องเรียน {must} + ขั้นต่ำของส่วนให้เลือก {g.note_floor} ตามข้อความในกลุ่ม"))
        else:
            terms.append((label, g.credits, "ขั้นต่ำที่หัวข้อระบุ (กลุ่มที่มีส่วนให้เลือก)"))

    for g in roots:
        walk(g)
    lines = [f"- {label}: {value if value is not None else '?'} ({how})" for label, value, how in terms]
    sections = {section_of(g.name) for g in roots}
    if any(v is None for _, v, _ in terms) or not terms:
        return SKIPPED, lines + ["- อ่านหน่วยกิตของบางหัวข้อไม่ได้ จึงไม่รวมยอด"]
    if "หมวดวิชาเลือกเสรี" not in sections:
        return SKIPPED, lines + ["- ไม่พบหัวข้อหมวดวิชาเลือกเสรีในหน้ารายการ จึงไม่รู้ขั้นต่ำของหมวดนั้น"]
    total = sum(v for _, v, _ in terms)
    lines.append(f"- รวม {' + '.join(str(v) for _, v, _ in terms)} = {total} · "
                 f"หน่วยกิตรวมที่ตรวจแล้วในตารางจับคู่ไฟล์ = {verified}")
    return (PASS if total == verified else FAIL), lines


def run_gates(cur: dict) -> dict:
    """ด่าน G1–G8 ของหนึ่งหลักสูตร · cur มี subjects, prerequisites, roots, plan, pages, verified"""
    subjects, prereqs = cur["subjects"], cur["prerequisites"]
    gates: dict[str, tuple[str, list[str]]] = {}

    bad = [f"- {s['code']} หน้า {s['evidence']['pdf_page']}: {s.get('reason')}"
           for s in subjects if s["status"] == "needs_review"]
    bad += [f"- {s['code']}: ชื่อไทย/หน่วยกิตไม่ผ่านเกณฑ์อักขระ" for s in subjects
            if s["status"] != "needs_review"
            and not (s["code"] and s["name_th"] and _THAI.search(s["name_th"])
                     and not _PRIVATE.search(s["name_th"]) and s["credits"] is not None)]
    bad += [f"- {p}" for p in cur["listing_problems"]]
    gates["G1"] = (FAIL if bad or not subjects else PASS,
                   bad or ([] if subjects else ["- ไม่มีรายวิชาเลย"]))

    lines, n_stream = [], 0
    for s in subjects + prereqs:
        ev = s["evidence"]
        page = cur["pages"].get(ev["pdf_page"], {})
        q = squeeze(ev["quote"] or "")
        key = s.get("code") or f"{s['subject_code']}->{s['prerequisite_code']}"
        if not q or (q not in page.get("rows", "") and q not in page.get("stream", "")):
            lines.append(f"- {key}: ข้อความยกมาไม่อยู่บนหน้า {ev['pdf_page']}")
            continue
        n_stream += fold(ev["quote"]) in page.get("raw", "")
        inside = [s["code"], s["name_th"] or "\0", s["hours_pattern"] or "\0"] if "code" in s \
            else [s["prerequisite_code"]]
        if not all(squeeze(x) in q for x in inside):
            lines.append(f"- {key}: รหัส/ชื่อไทย/หน่วยกิตไม่อยู่ในข้อความยกมา"
                         + (" — ชื่อไทยพิมพ์สองบรรทัดและมีคอลัมน์หน่วยกิตคั่นกลาง ข้อความที่ติดกันบนหน้าจึง"
                            "ไม่มีชื่อเต็ม ด่านนี้ตามตัวอักษรผ่านไม่ได้สำหรับแถวแบบนี้ (ไม่ได้ผ่อนด่าน)"
                            if s.get("_หมายเหตุชื่อ") else ""))
        elif not all(fold(x) in page["raw"] for x in inside):
            lines.append(f"- {key}: รหัส/ชื่อไทย/หน่วยกิตไม่พบใน page.get_text() ดิบของหน้า {ev['pdf_page']}")
    info = [f"- ข้อความยกมาที่ค้นเจอตรง ๆ ใน page.get_text() ดิบ (ตัดช่องว่าง พับ ำ→า): {n_stream}/"
            f"{len(subjects) + len(prereqs)} · ที่เหลือเรียงตามบรรทัดที่ตาเห็น ต้องเทียบกับ page_rows()"]
    gates["G2"] = (FAIL if lines else PASS, lines + info)

    by_code: dict[str, list[dict]] = {}
    for s in subjects:
        by_code.setdefault(s["code"], []).append(s)
    lines, fail = [], False
    for code, rows in by_code.items():
        if len(rows) < 2:
            continue
        same = len({(squeeze(r["name_th"] or ""), r["credits"]) for r in rows}) == 1
        same_req = len({r["requirement"] for r in rows}) == 1
        where = ", ".join(f"หน้า {r['evidence']['pdf_page']} [{' > '.join(r['category_path'])}]" for r in rows)
        if not same:
            fail = True
            lines.append(f"- **{code} ซ้ำและชื่อ/หน่วยกิตไม่ตรงกัน**: {where}")
        elif not same_req:
            fail = True
            lines.append(f"- **{code} ซ้ำและข้อกำหนดต่างกัน** ({[r['requirement'] for r in rows]}) — "
                         f"ตอนนำเข้าเก็บได้แถวเดียว: {where}")
        else:
            lines.append(f"- {code} ซ้ำตรงกันทุกค่า: {where}")
    gates["G3"] = (FAIL if fail else PASS, lines)

    known = {std for _, std in SECTIONS}
    bad = [f"- {s['code']} หน้า {s['evidence']['pdf_page']}: section={s['section']} path={s['category_path']}"
           for s in subjects if s["section"] not in known or not s["category_path"]
           or any(_PRIVATE.search(n) or _BAD_AM.search(n) for n in s["category_path"])]
    gates["G4"] = (FAIL if bad else PASS, bad)

    gates["G5"] = gate_structure(cur["roots"])

    plan = cur["plan"]                                   # รหัส -> (หน้า, ข้อความบรรทัด)
    must = {s["code"] for s in subjects if s["requirement"] != "elective"}
    elective = {s["code"] for s in subjects} - must
    lines = [f"- รหัสในแผนการศึกษา {len(plan)} · จัดเป็นบังคับ/ต้องเรียนในกลุ่ม/ให้เลือกในกลุ่ม {len(must)}"]
    for code in sorted(must - set(plan)):
        s = by_code[code][0]
        lines.append(f"- **ไม่อยู่ในแผน**: {code} {s['name_th']} ({s['requirement']}, รายการหน้า "
                     f"{s['evidence']['pdf_page']})")
    for code in sorted(set(plan) - must):
        kind = "จัดเป็น elective" if code in elective else "ไม่อยู่ในหน้ารายการ"
        lines.append(f"- **อยู่ในแผนแต่{kind}**: {code} — แผนหน้า {plan[code][0]}: \"{plan[code][1][:90]}\"")
    gates["G6"] = (PASS if must == set(plan) and plan else FAIL,
                   lines if plan else lines + ["- ไม่พบรหัสวิชาในช่วงหน้าแผนการศึกษา"])

    gates["G7"] = gate_total(cur["roots"], cur["verified"])

    codes = set(by_code)
    bad = [f"- {p['subject_code']} -> {p['prerequisite_code']} (หน้า {p['evidence']['pdf_page']}): "
           + ("อ้างตัวเอง" if p["subject_code"] == p["prerequisite_code"] else "รหัสไม่อยู่ในหน้ารายการ")
           for p in prereqs
           if p["subject_code"] == p["prerequisite_code"]
           or p["subject_code"] not in codes or p["prerequisite_code"] not in codes]
    gates["G8"] = (FAIL if bad else PASS, bad)
    return gates


def is_ready(gates: dict) -> bool:
    return all(gates[g][0] == PASS for g in ("G1", "G2", "G3", "G4", "G6", "G8")) \
        and all(gates[g][0] in (PASS, SKIPPED) for g in ("G5", "G7"))


# ---------------------------------------------------------------- หนึ่งหลักสูตร

def extract_one(pdf: Path, db_name: str, title: str, verified: int) -> dict:
    import pymupdf
    doc = pymupdf.open(pdf)
    texts = [page_text(p) for p in doc]
    per_page = [t[0] for t in texts]
    raw = {p.number + 1: fold(p.get_text()) for p in doc}
    doc.close()
    rows = [r for page in per_page for r in drop_furniture(page)]
    cur: dict = {"db_name": db_name, "title": title, "verified": verified, "page_count": len(per_page),
                 "subjects": [], "prerequisites": [], "roots": [], "plan": {}, "pages": {},
                 "listing_problems": [], "prereq_notes": [], "ranges": None}
    found, why = locate_sections(rows)
    cur["why"] = why
    if not found:
        cur["blocked"] = why[-1]
        return cur

    listing = rows[found["listing"] + 1:found["plan"]]
    plan = rows[found["plan"] + 1:found["desc"]]
    desc = rows[found["desc"] + 1:found["desc_end"]]
    cur["ranges"] = {k: f"{part[0].page}-{part[-1].page}" if part else "-"
                     for k, part in (("listing", listing), ("plan", plan), ("desc", desc))}
    for n in {r.page for r in listing + desc}:
        cur["pages"][n] = {"rows": squeeze(" ".join(r.text for r in per_page[n - 1])),
                           "stream": squeeze(" ".join(texts[n - 1][1])), "raw": raw[n]}

    subjects, roots, listing_problems = parse_listing(listing)
    # ที่อื่นในเล่มที่พิมพ์ชื่อของรหัสเดียวกัน (แผนการศึกษา/หัวคำอธิบาย) และหัวข้อกลุ่มเดียวกัน
    occurrences: dict[str, list] = {}
    others = plan + desc
    for i, r in enumerate(others):
        m = ANY_CODE.search(r.text)
        if m and len(ANY_CODE.findall(r.text)) == 1:
            nxt = others[i + 1].text if i + 1 < len(others) and not ANY_CODE.search(others[i + 1].text) else ""
            occurrences.setdefault(m.group(1), []).append(
                (_split_credits(r.text[m.end():])[0], _split_credits(nxt)[0], r.page))
    seen_headers = {}
    for r in rows[:found["listing"]] + desc:
        head = parse_header(r.text)
        if head:
            seen_headers.setdefault(squeeze(head["name"]), head["name"])
    finish_groups(roots, seen_headers)
    finish_names(subjects, occurrences)

    names = {s["code"]: s["name_th"] for s in subjects if s["name_th"]}
    blocks, prereqs, prereq_notes = parse_descriptions(desc, names)
    for row in plan:
        for code in ANY_CODE.findall(row.text):
            cur["plan"].setdefault(code, (row.page, row.text))

    out = []
    for s in subjects:
        g: Group | None = s["group"]
        path = g.path() if g else []
        section = section_of(path[0]) if path and path[0].startswith("หมวด") else None
        requirement, basis = requirement_of(s)
        # ลำดับในสตรีมก่อน (ค้นใน page.get_text() ได้ตรง ๆ) ไม่ได้จึงใช้บรรทัดตามที่ตาเห็น
        quote = None
        if s["name_th"] and s["hours"]:
            quote = stream_quote(texts[s["page"] - 1][1], s["code"], s["name_th"], s["hours"])
        quote = quote or " ".join(s["quote"])
        row = {"code": s["code"], "name_th": s["name_th"], "name_en": s["name_en"],
               "credits": s["credits"], "hours_pattern": s["hours"],
               "section": section or "ไม่ทราบหมวด",
               "category_path": path[1:] if section else path,
               "requirement": requirement,
               "evidence": {"file": db_name, "pdf_page": s["page"], "quote": quote[:300]},
               "status": "needs_review" if s["problems"] else "candidate"}
        if s["problems"]:
            row["reason"] = " · ".join(s["problems"])
        block = blocks.get(s["code"])
        row["prereq_checked_page"] = block["checked"] if block else None
        if s["joined"]:
            row["_หมายเหตุชื่อ"] = (f"ชื่อไทยขึ้นบรรทัดใหม่ในหน้า {s['page']} "
                                    f"({' / '.join(t for k, t in s['parts'] if k == 'th')}) · {s['joined']}")
        if basis:
            row["_หมายเหตุการจัดประเภท"] = f"กลุ่มเริ่มหน้า {g.page}: {basis}"
        s.update(row)                                 # ให้ Group.rows เห็นค่าที่ตัดสินแล้ว (ด่าน G5/G7)
        out.append(row)
    for p in prereqs:
        p["evidence"]["file"] = db_name
    cur.update(subjects=out, prerequisites=prereqs, roots=roots,
               listing_problems=listing_problems, prereq_notes=prereq_notes, blocks=blocks)
    cur["name_diff"] = name_differences(cur, occurrences, {b["page"] for b in blocks.values()})
    listed = {s["code"] for s in out}
    cur["unlisted"] = [f"{b['code']} (คำอธิบายหน้า {b['page']})" for b in blocks.values()
                       if b["code"] not in listed]
    return cur


def payload_of(cur: dict, gates: dict) -> dict:
    """JSON ตามโครงของ cs66_subjects.json + บล็อก _gates ให้ subjects_db.py ใช้ยืนยัน"""
    subjects, prereqs = cur["subjects"], cur["prerequisites"]
    seen: dict[str, int] = {}
    for s in subjects:
        seen[s["code"]] = seen.get(s["code"], 0) + 1
    known = set(seen)
    checked = {s["code"] for s in subjects if s.get("prereq_checked_page")}
    floors = {}

    def walk(g: Group):
        if g.split_at is not None and g.credits is not None and g.note_floor is not None \
                and "เลือก" not in " ".join(g.path()):
            floors[g.name] = [g.credits, g.note_floor]
        for c in g.children:
            walk(c)

    for g in cur["roots"]:
        walk(g)
    ready = is_ready(gates)
    return {
        "_อ่านก่อนใช้": {
            "ที่มา": cur["db_name"],
            "หน้ารายการวิชา": cur["ranges"]["listing"],
            "หน้าแผนการศึกษา": cur["ranges"]["plan"],
            "หน้าคำอธิบายรายวิชา": cur["ranges"]["desc"],
            "หลักสูตร": cur["title"],
            "สถานะ": "พร้อมให้ผู้ตรวจเทียบกับเล่ม" if ready else "ยังไม่พร้อม — ดู EXTRACTION_REPORT.md",
            "กติกา": "ทุกแถวมีไฟล์ หน้า และข้อความหลักฐาน · แถวที่แกะไม่ครบเป็น needs_review",
            "requirement": "required = บังคับ · elective = อยู่ใต้หัวข้อที่มีคำว่า เลือก · "
                           "required_in_group/choose_group = ก่อน/หลังข้อความ \"ให้เลือกรายวิชาต่อไปนี้\" ในกลุ่ม",
            "section": "มาจากหัวข้อ \"หมวด…\" ที่รายวิชาอยู่ใต้ในหน้ารายการ ไม่ได้ดูจากรหัสวิชา",
            "ข้อความ": "แปลงอักขระ Private Use ของฟอนต์ไทย ยุบช่องว่าง และคืนสระอำจากนิคหิตความกว้างศูนย์ "
                       "ดูหัวไฟล์ extract_all_subjects.py",
        },
        "_gates": {
            "reviewed": False,
            "required_credits": credit_sum([s for s in subjects if s["requirement"] == "required"]),
            "unique_codes": len(known),
            "prerequisites": len({(p["subject_code"], p["prerequisite_code"]) for p in prereqs}),
            "group_floors": floors,
            "expect_subjects": [s["code"] for s in subjects[:1]],
            "expect_prerequisites": [[p["subject_code"], p["prerequisite_code"]] for p in prereqs[:1]],
        },
        "_ผลด่านสกัด": {**{g: v[0] for g, v in gates.items()}, "พร้อมให้ตรวจ": ready},
        "subjects": subjects,
        "prerequisites": prereqs,
        "_สรุป": {
            "จำนวนรายวิชา": len(subjects),
            "รหัสไม่ซ้ำ": len(known),
            "รหัสซ้ำ": {k: v for k, v in seen.items() if v > 1},
            "ต้องตรวจมือ": [s["code"] for s in subjects if s["status"] == "needs_review"],
            "จำนวนวิชาบังคับก่อน": len(prereqs),
            "วิชาที่ตรวจคำอธิบายแล้ว (รหัสไม่ซ้ำ)": len(checked),
            "วิชาที่ยังไม่ได้ตรวจคำอธิบาย (รหัสไม่ซ้ำ)": len(known - checked),
            "วิชาบังคับก่อนที่ไม่ได้ออกแถว": cur["prereq_notes"],
            "แยกตามข้อกำหนด": {k: sum(1 for s in subjects if s["requirement"] == k) for k in REQS},
            "แยกตามหมวด": {x: sum(1 for s in subjects if s["section"] == x)
                            for x in sorted({s["section"] for s in subjects})},
            "หน่วยกิตรวมของวิชาบังคับ": credit_sum([s for s in subjects if s["requirement"] == "required"]),
        },
    }


# ---------------------------------------------------------------- รายงาน

def report_of(results: list[tuple[dict, dict | None]]) -> str:
    out = ["# รายงานการสกัดรายวิชาจากเล่ม มคอ.2", "",
           "สร้างโดย `pipeline/mko/extract_all_subjects.py` — **ยังไม่มีไฟล์ใดถูกเผยแพร่** ทุกไฟล์มี "
           "`_gates.reviewed = false` ผู้ตรวจต้องเทียบกับเล่มก่อนแล้วจึงแก้เป็น `true` เอง", "",
           "\"พร้อมให้ตรวจ\" = G1–G4, G6, G8 ผ่าน และ G5, G7 ผ่านหรือไม่ได้ประเมินโดยมีเหตุผล · "
           "ไม่ได้แปลว่าถูกต้องแล้ว", "",
           "| หลักสูตร (ไฟล์ในฐาน) | หน้ารายการ / แผน / คำอธิบาย | รายวิชา (รหัสไม่ซ้ำ) | หน่วยกิตบังคับ | "
           "วิชาบังคับก่อน | G1 | G2 | G3 | G4 | G5 | G6 | G7 | G8 | สถานะ | เหตุผลหลัก |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    mark = {PASS: "ผ่าน", FAIL: "**ตก**", SKIPPED: "ไม่ประเมิน"}
    for cur, gates in results:
        if gates is None:
            out.append(f"| {cur['db_name']} | - | - | - | - | - | - | - | - | - | - | - | - | "
                       f"**ยังไม่พร้อม** | {cur['blocked']} |")
            continue
        s = cur["subjects"]
        failed = [g for g, v in gates.items() if v[0] == FAIL]
        lines = gates[failed[0]][1] if failed else []
        top = "-" if is_ready(gates) else f"{failed[0]}: " + next(
            (x for x in lines if "**" in x), (lines or ["-"])[0]).lstrip("- ").replace("**", "")[:110]
        r = cur["ranges"]
        out.append(f"| {cur['db_name']} | {r['listing']} / {r['plan']} / {r['desc']} | "
                   f"{len(s)} ({len({x['code'] for x in s})}) | "
                   f"{credit_sum([x for x in s if x['requirement'] == 'required'])} | "
                   f"{len(cur['prerequisites'])} | "
                   + " | ".join(mark[gates[g][0]] for g in sorted(gates))
                   + f" | {'พร้อมให้ตรวจ' if is_ready(gates) else '**ยังไม่พร้อม**'} | {top} |")
    out += ["", "ด่าน: G1 แถวครบและอักขระสะอาด · G2 ข้อความยกมาอยู่บนหน้าที่อ้าง · G3 รหัสซ้ำ · "
            "G4 หมวด/กลุ่ม · G5 ยอดกลุ่มบังคับตรงหัวข้อ · G6 เทียบแผนการศึกษา · G7 หน่วยกิตรวม · "
            "G8 วิชาบังคับก่อน", "",
            "สิ่งที่ต้องรู้ก่อนอ่านผลด่าน",
            "- ข้อความทุกหน้าถูกปรับแบบเดียวกันก่อนแกะ: แปลงอักขระ Private Use ของฟอนต์ไทย ยุบช่องว่างทุกชนิด "
            "และคืนสระอำจาก \"นิคหิตที่ฟอนต์แม็ปเป็นช่องว่างกว้างศูนย์\" (ตัดสินจากความกว้างของตัวอักษรใน PDF "
            "ไม่ใช่จากรูปคำ) · `page.get_text()` ดิบจึงเห็น \"จ านวน\" ในขณะที่ค่าที่เก็บคือ \"จำนวน\"",
            "- G2 ตรวจสองชั้น: ข้อความยกมาต้องเป็นข้อความติดกันบนหน้า (ลำดับในสตรีมของ PDF หรือลำดับบรรทัดที่ตาเห็น "
            "จาก `page_rows()`) และรหัส/ชื่อไทย/หน่วยกิตต้องพบใน `page.get_text()` ดิบของหน้านั้นด้วย "
            "(เทียบแบบตัดช่องว่างและพับ ำ→า เพราะข้อความดิบไม่มีนิคหิต)",
            "- G5 เข้มกว่าที่กำหนดหนึ่งข้อ: หัวข้อที่เขียน \"ไม่น้อยกว่า N\" และรายวิชาใต้หัวข้อเป็น required ทั้งหมด "
            "ก็ต้องรวมได้ N พอดี ไม่งั้นตก",
            "- G6 ไม่มีการ \"อธิบายแทน\": ผลต่างทุกรายการทำให้ด่านตก และพิมพ์ข้อความของบรรทัดในแผนไว้ให้ผู้ตรวจตัดสิน "
            "(ที่พบเกือบทั้งหมดคือเล่มพิมพ์รหัสในแผนการศึกษาไม่ตรงกับหน้ารายการ)",
            "- วิชาบังคับก่อนอ่านจาก \"วิชาบังคับก่อน\" / \"รายวิชาบังคับก่อน\" / \"รายวิชาที่ต้องเรียนก่อน\" · "
            "ข้อความที่มี \"หรือ\" มีเงื่อนไขอื่นพ่วง ไม่มีรหัสเจ็ดหลัก หรือหัวคำอธิบายชื่อไม่ตรงกับหน้ารายการ "
            "จะไม่ออกแถว และวิชานั้นได้ `prereq_checked_page = null` (ระบบจะตอบว่ายังสรุปไม่ได้)",
            ""]
    names = {"G1": "ไม่มี needs_review ทุกแถวมีรหัส ชื่อไทยสะอาด หน่วยกิต",
             "G2": "ข้อความยกมาอยู่บนหน้าที่อ้าง และมีรหัส ชื่อไทย หน่วยกิตอยู่ข้างใน",
             "G3": "รหัสซ้ำ", "G4": "ทุกแถวมีหมวดที่รู้จักและกลุ่ม",
             "G5": "ยอดหน่วยกิตของกลุ่มบังคับตรงกับหัวข้อ",
             "G6": "เทียบกับแผนการศึกษา", "G7": "หน่วยกิตรวมทั้งหลักสูตร",
             "G8": "วิชาบังคับก่อนอ้างรหัสในรายการ และไม่อ้างตัวเอง"}
    for cur, gates in results:
        out += [f"## {cur['db_name']} — {cur['title']}", ""]
        out += ["การเลือกช่วงหน้า (จากหัวข้อในเล่ม):"] + [f"- {w}" for w in cur["why"]] + [""]
        if gates is None:
            out += [f"**ยังไม่พร้อม:** {cur['blocked']} — ไม่ได้สกัด และไม่ได้เขียนไฟล์ JSON", ""]
            continue
        s = cur["subjects"]
        by_req = {k: sum(1 for x in s if x["requirement"] == k) for k in REQS}
        out += [f"สถานะ: **{'พร้อมให้ผู้ตรวจเทียบกับเล่ม' if is_ready(gates) else 'ยังไม่พร้อม'}** · "
                f"รายวิชา {len(s)} แถว · แยกตามข้อกำหนด {by_req} · "
                f"มีหน้าคำอธิบายของตัวเอง {sum(1 for x in s if x['prereq_checked_page'])} แถว", ""]
        out += ["โครงหัวข้อที่อ่านได้จากหน้ารายการ (หน่วยกิตที่หัวข้อระบุ · จำนวนแถวใต้หัวข้อโดยตรง):"]
        for root in cur["roots"]:
            for g in root.walk():
                reqs = sorted({r["requirement"] for r in g.rows})
                out.append(f"{'  ' * g.depth}- {g.number or '·'} {g.name} "
                           f"[{'ไม่น้อยกว่า ' if g.minimum else ''}{g.credits if g.credits is not None else '-'}] "
                           f"หน้า {g.page}" + (f" · {len(g.rows)} แถว {reqs}" if g.rows else "")
                           + (f" · หมายเหตุ: \"{g.note[:70]}\"" if g.note else ""))
        out.append("")
        for g in sorted(gates):
            status, lines = gates[g]
            out.append(f"**{g} {names[g]}: {status}**")
            out += lines[:60] + ([f"- … อีก {len(lines) - 60} รายการ (ดูในไฟล์ JSON)"] if len(lines) > 60 else [])
            out.append("")
        if cur["prereq_notes"]:
            out += ["วิชาบังคับก่อนที่ **ไม่ได้ออกแถว** (วิชาเหล่านี้ถูกตั้ง prereq_checked_page = null "
                    "ระบบจะตอบว่ายังสรุปไม่ได้ ไม่ใช่ว่าไม่มี):"]
            out += [f"- {n}" for n in cur["prereq_notes"]] + [""]
        joined = [x for x in s if x.get("_หมายเหตุชื่อ")]
        if joined:
            out += ["ชื่อไทยที่ขึ้นบรรทัดใหม่ในหน้ารายการ (ใช้รูปที่พิมพ์บรรทัดเดียวจากหน้าอื่น — ควรดูก่อน):"]
            out += [f"- {x['code']} {x['name_th']} — {x['_หมายเหตุชื่อ']}" for x in joined] + [""]
        if cur.get("unlisted"):
            out += ["รหัสที่มีคำอธิบายรายวิชาแต่ **ไม่อยู่ในหน้ารายการ** (ไม่ใช่ด่าน — อาจเป็นแถวที่แกะตก "
                    "หรือเล่มพิมพ์รหัสไม่ตรงกัน): " + ", ".join(cur["unlisted"][:40]), ""]
        diff = cur.get("name_diff") or []
        if diff:
            out += ["ชื่อในหน้ารายการไม่ตรงกับหัวคำอธิบายรายวิชาของรหัสเดียวกัน (ไม่ใช่ด่าน — ให้ดูว่าเล่มพิมพ์"
                    "ต่างกันเอง หรือแกะผิด):"] + [f"- {d}" for d in diff] + [""]
    return "\n".join(out) + "\n"


def name_differences(cur: dict, occurrences: dict[str, list], desc_pages: set[int]) -> list[str]:
    """ชื่อในหน้ารายการเทียบกับชื่อที่หัวคำอธิบายของรหัสเดียวกัน — สัญญาณชื่อถูกตัดท่อนหรือเล่มพิมพ์ไม่ตรงกัน"""
    out = []
    for s in cur["subjects"]:
        name = squeeze(s["name_th"] or "")
        heads = [(a, b, page) for a, b, page in occurrences.get(s["code"], []) if page in desc_pages]
        if not name or not heads:
            continue
        line1, line2, page = heads[0]
        k1, k2 = squeeze(line1), squeeze(line1 + line2)
        if not (name == k1 or (name.startswith(k1) and k2.startswith(name))):
            out.append(f"{s['code']} รายการหน้า {s['evidence']['pdf_page']}: \"{s['name_th']}\" · "
                       f"คำอธิบายหน้า {page}: \"{line1}\"" + (f" / \"{line2}\"" if line2 else ""))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", required=True, help="โฟลเดอร์ที่มีไฟล์ PDF ตามคอลัมน์ samples_filename")
    ap.add_argument("--map", default=str(DATA / "curriculum_pdf_map.tsv"))
    ap.add_argument("--out-dir", default=str(DATA))
    ap.add_argument("--only", nargs="*", help="ชื่อไฟล์ในฐาน (ไม่ต้องมี .pdf) — ไม่เขียนรายงานรวม")
    ap.add_argument("--rows", nargs=2, metavar=("NAME", "PAGES"),
                    help="พิมพ์บรรทัดที่ตัวแกะเห็นของหน้าที่ระบุ เช่น atm 19-20 แล้วจบ")
    args = ap.parse_args()

    with open(args.map, encoding="utf-8", newline="") as f:
        table = list(csv.DictReader(f, delimiter="\t"))
    if args.rows:
        import pymupdf
        entry = next(t for t in table if t["db_original_filename"] == args.rows[0] + ".pdf")
        doc = pymupdf.open(Path(args.samples) / entry["samples_filename"])
        a, _, b = args.rows[1].partition("-")
        for n in range(int(a), int(b or a) + 1):
            print(f"--- {args.rows[0]} หน้า {n}")
            for r in page_rows(doc[n - 1]):
                print(f"{r.y:6.0f} " + " | ".join(r.cells))
        return 0

    results = []
    for t in table:
        name = t["db_original_filename"]
        if name in SKIP or (args.only and name[:-4] not in args.only):
            continue
        cur = extract_one(Path(args.samples) / t["samples_filename"], name, t["course_title"],
                          int(t["verified_total_credits"]))
        if int(t["page_count"]) != cur["page_count"]:
            cur["blocked"] = f"จำนวนหน้า {cur['page_count']} ไม่ตรงกับตารางจับคู่ไฟล์ ({t['page_count']})"
        if cur.get("blocked"):
            results.append((cur, None))
            print(f"{name}: ยังไม่พร้อม — {cur['blocked']}")
            continue
        gates = run_gates(cur)
        out = Path(args.out_dir) / f"{name[:-4]}_subjects.json"
        out.write_text(json.dumps(payload_of(cur, gates), ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        results.append((cur, gates))
        print(f"{name}: {'พร้อมให้ตรวจ' if is_ready(gates) else 'ยังไม่พร้อม'} · รายวิชา {len(cur['subjects'])} · "
              + " ".join(f"{g}={v[0]}" for g, v in sorted(gates.items())) + f" -> {out.name}")
    if not args.only:
        (Path(args.out_dir) / "EXTRACTION_REPORT.md").write_text(
            report_of(results), encoding="utf-8", newline="\n")
        print(f"รายงาน: {Path(args.out_dir) / 'EXTRACTION_REPORT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
