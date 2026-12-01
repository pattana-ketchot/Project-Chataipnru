"""
ค่าเทอม — ข้อมูลที่ไม่ได้อยู่ในเอกสาร มคอ.2

ทำไมต้องแยกออกมาจากคลังเอกสาร
-----------------------------
คำถาม "ค่าเทอมเท่าไหร่" เป็นคำถามที่ผู้ใช้ถามบ่อยที่สุดข้อหนึ่งแต่เอกสาร มคอ.2 ไม่มี
คำตอบ ระบบจึงตอบว่าไม่พบข้อมูลมาตลอด ซึ่งถูกต้องแต่ไม่ช่วยอะไร

ที่แย่กว่านั้นคือครั้งหนึ่งระบบไปหยิบตัวเลข "ค่าใช้จ่ายต่อปีต่อหัว 22,000 บาท" จาก
เอกสารมาตอบ ซึ่งเป็นงบประมาณที่มหาวิทยาลัยใช้ต่อนักศึกษาหนึ่งคน **ไม่ใช่ค่าเทอมที่
นักศึกษาจ่าย** ตัวเลขจริงคือ 12,000 บาท คำตอบนั้นจึงผิดทั้งที่อ้างอิงเอกสารจริง —
เป็นตัวอย่างว่าการอ้างอิงเอกสารได้ไม่ได้แปลว่าคำตอบถูกเสมอไป

ข้อมูลชุดนี้มาจากประกาศของคณะซึ่งเป็นคนละแหล่งกับ มคอ.2 จึงเก็บแยกและระบุที่มา
กำกับทุกครั้งที่นำไปตอบ ผู้ใช้จะได้รู้ว่าข้อมูลส่วนไหนมาจากไหน

ทำไมตอบจากตารางตรงๆ ไม่ผ่านโมเดล
--------------------------------
ค่าเทอมเป็นตัวเลขที่ผิดไม่ได้ การให้โมเดลอ่านแล้วเรียบเรียงใหม่เปิดช่องให้ตัวเลข
เพี้ยนโดยไม่จำเป็น ในเมื่อข้อมูลเป็นตารางที่จับคู่ได้ตรงๆ อยู่แล้ว

ระบุสาขาจากรายชื่อหลักสูตรก่อน แล้วค่อยหาค่าเทอมทีละสาขา
------------------------------------------------------
เดิมหาสาขาจากแถวในตารางค่าเทอมเท่านั้น สาขาที่เปิดสอนแต่ไม่มีในประกาศ (การประกอบอาหารและการบริการอาหาร
สาธารณสุขศาสตร์) จึงเหมือนไม่ได้ถูกเอ่ยถึง ผู้ใช้ถามชื่อสาขาตรงๆ แล้วถูกขอให้ระบุสาขา และคำถามเทียบสองสาขา
ที่มีราคาแค่สาขาเดียวถูกนับเป็นสาขาเดียว จึงแยกผลการระบุสาขาเป็น ไม่ระบุ / สาขาเดียว / หลายสาขา / คำกว้างที่
หมายถึงได้หลายสาขา / บัณฑิตศึกษา แล้วค่อยหาราคาของแต่ละสาขา สาขาที่ไม่มีราคาบอกตรงๆ ไม่ประมาณให้
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.services.offered import offered_graduate, offered_undergraduate
from app.services.query_expansion import ALIASES, BROAD_TERMS, _alias_present, expand_query

_DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "tuition.json"

# คำที่บ่งชี้ว่าผู้ใช้ถามเรื่องค่าเทอม — ตรวจก่อนค้นเอกสารเพื่อลัดไปตอบจากตาราง
_TUITION_WORDS = (
    "ค่าเทอม", "ค่าเล่าเรียน", "ค่าธรรมเนียมการศึกษา", "ค่าหน่วยกิต", "เทอมละ", "จ่ายเท่าไหร่", "แพงไหม",
    # คำอังกฤษด้วย ไม่งั้นคำถามภาษาอังกฤษจะไม่ลัดมาที่ตารางค่าเทอม แต่ไปค้นเอกสาร
    # มคอ.2 ซึ่งไม่มีค่าเทอมอยู่เลย แล้วได้คำตอบว่าไม่พบข้อมูล
    "tuition", "tuition fee", "how much does it cost",
)

# คำที่บอกว่าผู้ใช้ต้องการค่าเทอมหลายสาขาพร้อมกัน — เป็นคำบอกชนิดของคำขอ ไม่ใช่ชื่อสาขา
_ALL_WORDS = ("ทุกสาขา", "ทุกหลักสูตร", "ทั้งคณะ", "แต่ละสาขา", "แต่ละหลักสูตร", "สาขาอื่น",
              "all programs", "all programmes", "all majors", "every program", "each program")
_COMPARE_WORDS = ("เปรียบเทียบ", "เทียบ", "compare", "comparison")
_CHEAPEST_WORDS = ("ถูกที่สุด", "ถูกสุด", "ต่ำที่สุด", "ต่ำสุด", "น้อยที่สุด", "ถูกกว่า", "cheapest", "lowest", "cheaper")
_PRICIEST_WORDS = ("แพงที่สุด", "แพงสุด", "สูงที่สุด", "สูงสุด", "มากที่สุด", "แพงกว่า",
                   "most expensive", "highest", "more expensive")
# ประกาศค่าเทอมที่มีเป็นอัตราของหลักสูตรปริญญาตรีทั้งหมด (ช่อง degree เป็น วท.บ. ศศ.บ. พทป.บ.)
_GRADUATE_WORDS = ("ปริญญาโท", "ปริญญาเอก", "มหาบัณฑิต", "ดุษฎีบัณฑิต", "บัณฑิตศึกษา",
                   "master", "doctoral", "phd", "ph.d")


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(_DATA_FILE.read_text(encoding="utf-8"))


def is_tuition_question(text: str) -> bool:
    return any(w in text for w in _TUITION_WORDS)


def _normalise(name: str) -> str:
    """
    ตัดคำห่อและช่องว่างออกเพื่อให้เทียบชื่อสาขาข้ามสองแหล่งข้อมูลได้

    ระบุชื่อปริญญาเป็นคำเต็มทีละคำ ไม่ใช้รูปแบบทั่วไปอย่าง [ก-๙]*บัณฑิต เพราะมันจับ
    แบบตะกละจนกลืนชื่อสาขาไปด้วย: "หลักสูตรการแพทย์แผนไทยประยุกต์บัณฑิต" เหลือสตริง
    ว่างทั้งหมด เนื่องจากชื่อสาขากับชื่อปริญญาเป็นคำเดียวกันในหลักสูตรนี้

    ชื่อปริญญาที่ยาวกว่าต้องมาก่อน "บัณฑิต" ในรายการ เพราะ regex เลือกตัวแรกที่ตรง
    ถ้าปล่อยให้ "บัณฑิต" ชนะ จะเหลือรากของชื่อปริญญาติดมาแล้วเชื่อมกับชื่อสาขาเป็น
    คำเดียว เจอจริงกับสาธารณสุขศาสตร์: ได้ "สาธารณสุขศาสตรสาธารณสุขศาสตร์" ซึ่งไม่
    ตรงกับชื่อที่หน้าเว็บส่งมา หน้ารายละเอียดจึงว่างเปล่าทั้งหน้า
    """
    name = re.sub(r"\s*\(.*?\)\s*", "", name)
    stripped = re.sub(
        r"(หลักสูตร|สาขาวิชา|สาขา"
        r"|วิทยาศาสตรมหาบัณฑิต|ปรัชญาดุษฎีบัณฑิต"
        r"|วิทยาศาสตรบัณฑิต|ศิลปศาสตรบัณฑิต|สาธารณสุขศาสตรบัณฑิต"
        r"|บัณฑิต)",
        "",
        name,
    ).replace(" ", "").strip()
    if stripped:
        return stripped
    # ตัดจนไม่เหลืออะไรเลย แปลว่าชื่อสาขากับชื่อปริญญาเป็นคำเดียวกัน เก็บชื่อเดิมไว้
    # ดีกว่าคืนสตริงว่าง ซึ่งจะไปตรงกับทุกอย่างหรือไม่ตรงกับอะไรเลยแล้วแต่ผู้เรียก
    return re.sub(r"(หลักสูตร|สาขาวิชา|สาขา)", "", name).replace(" ", "").strip()


def _variants(name: str, aliases: list[str] | None = None) -> list[str]:
    """
    รูปแบบของชื่อสาขาที่ผู้ใช้อาจพิมพ์จริง

    คนไม่พิมพ์คำนำหน้าอย่าง "การ" ที่อยู่ในชื่อทางการ เช่น ตารางเขียนว่า
    "การแพทย์แผนไทยประยุกต์" แต่ผู้ใช้พิมพ์ "แพทย์แผนไทยประยุกต์" ซึ่งไม่ใช่
    สตริงย่อยของกันและกัน จึงต้องเทียบทั้งสองแบบ

    aliases คือชื่อใหม่ของสาขาที่คณะปรับปรุงหลักสูตรแล้วเปลี่ยนชื่อ ตารางค่าเทอมยัง
    ใช้ชื่อเดิมอยู่ ขณะที่คลังเอกสารใช้ชื่อใหม่ ถ้าไม่ผูกไว้จะกลายเป็นคนละสาขากัน
    ทั้งที่เป็นหลักสูตรเดียวกันที่ปรับปรุงมา
    """
    aliases = aliases or []
    out: list[str] = []
    for raw in [name, *aliases]:
        base = _normalise(raw)
        out.append(base)
        for prefix in ("การ", "วิทยาการ", "เทคโนโลยี", "วิทยาศาสตร์"):
            if base.startswith(prefix) and len(base) > len(prefix) + 3:
                out.append(base[len(prefix):])
    return out


def find_program(text: str, expand: bool = True) -> dict | None:
    """
    หาแถวในตารางค่าเทอมที่ข้อความถามถึง คืน None ถ้าไม่มีแถวที่ตรง

    เทียบชื่อยาวก่อนเสมอ เพราะชื่อสั้นบางชื่อเป็นส่วนหนึ่งของชื่อยาว เช่น
    "วิทยาศาสตร์และเทคโนโลยีการอาหาร" มีคำว่า "วิทยาศาสตร์" อยู่ข้างใน

    expand=True สำหรับข้อความที่ผู้ใช้พิมพ์ เพื่อให้ "ไอที" หรือ "วิทคอม" ใช้ได้
    expand=False สำหรับชื่อหลักสูตรเต็มจากฐานข้อมูล ดูเหตุผลใน fee_for()
    """
    target = _normalise(expand_query(text) if expand else text)
    for item in sorted(_data()["programs"], key=lambda p: len(p["name"]), reverse=True):
        if any(v in target for v in _variants(item["name"], item.get("aliases"))):
            return item
    return None


def fee_for(course_title: str) -> dict | None:
    """
    หาค่าเทอมจากชื่อหลักสูตรเต็มในฐานข้อมูล ใช้โดยตารางเปรียบเทียบ

    ปิดการขยายคำย่อไว้โดยตั้งใจ ตารางคำย่อออกแบบมาเพื่อเพิ่มโอกาสค้นเจอตอนผู้ใช้
    พิมพ์สั้นๆ มันจึงเติมชื่อหลักสูตรเต็มเข้าไปในข้อความ ซึ่งพังทันทีเมื่อใช้กับชื่อ
    ที่เจาะจงอยู่แล้ว — "วิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม" ถูกจับคู่กับ
    "การจัดการสิ่งแวดล้อมและทรัพยากรธรรมชาติ" ซึ่งเป็นคนละหลักสูตรและค่าเทอมคนละตัว
    """
    return find_program(course_title, expand=False)


def describe(item: dict) -> str:
    """แปลงหนึ่งแถวเป็นข้อความสั้นสำหรับใส่ในตารางเปรียบเทียบ"""
    parts = [f"ภาคปกติ {item['regular']:,} บาท"]
    parts.append(f"ภาคเสาร์-อาทิตย์ {item['weekend']:,} บาท" if item["weekend"] else "ไม่เปิดรับภาคเสาร์-อาทิตย์")
    return " · ".join(parts)


# --------------------------------------------------------------------------------------------
# ระบุสาขาที่ถาม
# --------------------------------------------------------------------------------------------


@dataclass
class Resolution:
    """ผลการระบุสาขาจากคำถาม"""

    programmes: list[str] = field(default_factory=list)  # ชื่อที่คณะใช้ปัจจุบัน ไม่ซ้ำ ตามลำดับที่พบ
    broad_term: str | None = None  # คำกว้างที่เจอเมื่อระบุสาขาไม่ได้เลย
    candidates: tuple[str, ...] = ()  # สาขาที่คำกว้างนั้นอาจหมายถึง
    graduate: bool = False  # ถามหลักสูตรบัณฑิตศึกษา


@lru_cache(maxsize=1)
def _catalogue() -> tuple[str, ...]:
    """รายชื่อหลักสูตรกลาง: สาขาที่คณะเปิดสอน รวมชื่อทุกแถวในประกาศทั้งชื่อเดิมและชื่อใหม่ เรียงชื่อยาวก่อน"""
    names = set(offered_undergraduate()) | set(offered_graduate())
    for row in _data()["programs"]:
        names.add(row["name"])
        names.update(row.get("aliases", []))
    return tuple(sorted(names, key=len, reverse=True))


def _row(name: str) -> dict | None:
    """แถวค่าเทอมของสาขานี้ (เทียบกับชื่อในประกาศหรือชื่อใหม่ของแถว) คืน None ถ้าประกาศไม่มีสาขานี้"""
    key = _normalise(name)
    return next((row for row in _data()["programs"]
                 if key in {_normalise(n) for n in [row["name"], *row.get("aliases", [])]}), None)


def _current_name(name: str) -> str:
    """ชื่อที่คณะเปิดสอนอยู่ ถ้าผู้ใช้เรียกด้วยชื่อเดิมในประกาศ ให้แสดงด้วยชื่อที่ใช้ปัจจุบัน"""
    offered = offered_undergraduate() | offered_graduate()
    if name in offered:
        return name
    row = _row(name)
    if row:
        for n in [*row.get("aliases", []), row["name"]]:
            if n in offered:
                return n
    return name


def resolve(text: str) -> Resolution:
    """
    สาขาที่ข้อความถามถึง จากรายชื่อหลักสูตรกลาง ชื่อเต็มก่อนคำย่อ

    ตัดชื่อที่เจอแล้วออกจากข้อความก่อนหาต่อ ไม่งั้นคำย่อ "เกษตร" ในชื่อหลักสูตรบัณฑิตศึกษา
    "การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน" จะถูกนับเป็นสาขาปริญญาตรีด้วย
    คำกว้างใน BROAD_TERMS ไม่นำมาระบุสาขา ใช้เฉพาะเมื่อไม่พบสาขาใดเลย เพื่อเสนอตัวเลือกให้ยืนยัน
    """
    lowered = text.lower()
    found: list[str] = []
    for name in _catalogue():
        if name.lower() in lowered:
            found.append(name)
            lowered = lowered.replace(name.lower(), " ")
    for alias, full in sorted(ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if alias in BROAD_TERMS or not _alias_present(alias, lowered):
            continue
        hits = [n for n in _catalogue() if n in full and n not in found]
        if hits:
            found.extend(hits)
            lowered = re.sub(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", " ", lowered)

    programmes = list(dict.fromkeys(_current_name(n) for n in found))
    graduate = any(w in text.lower() for w in _GRADUATE_WORDS) or any(n in offered_graduate() for n in programmes)
    result = Resolution(programmes=programmes, graduate=graduate)
    if not programmes:
        for term in sorted(BROAD_TERMS, key=len, reverse=True):
            if term in lowered:
                result.broad_term, result.candidates = term, BROAD_TERMS[term]
                break
    return result


def _has(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(w in lowered for w in words)


def _wants_many(question: str, resolution: Resolution) -> bool:
    if len(resolution.programmes) >= 2:
        return True
    if _has(question, (*_ALL_WORDS, *_COMPARE_WORDS, *_CHEAPEST_WORDS, *_PRICIEST_WORDS)):
        return True
    return not resolution.programmes and "ทั้งหมด" in question


def asks_about_many(question: str) -> bool:
    """
    คำถามค่าเทอมนี้ต้องการหลายสาขาหรือไม่ — เอ่ยตั้งแต่สองสาขา ขอทุกสาขา ขอเปรียบเทียบ หรือถามว่าสาขาไหนถูก/แพงสุด

    "ทั้งหมด" ลอยๆ นับเป็นทุกสาขาเฉพาะเมื่อไม่ได้เอ่ยสาขาใด เพราะ "ค่าเทอมทั้งหมดของวิทคอม" หมายถึงสาขาเดียว
    """
    return _wants_many(question, resolve(question))


def ranks_programmes(question: str) -> bool:
    """ถามว่าสาขาไหนค่าเทอมถูก/แพงที่สุด — ใช้ตัดสินคำถามต่อสั้นๆ เช่น "แล้วถูกที่สุดล่ะ" หลังคำตอบจากตารางค่าเทอม"""
    return _has(question, (*_CHEAPEST_WORDS, *_PRICIEST_WORDS))


# คำเชื่อม คำลงท้าย และคำถามทั่วไปของคำถามค่าเทอม ไม่ใช่ชื่อสาขา ใช้ดูว่าข้อความเหลือคำอื่นอีกไหม
_FOLLOWUP_FILLER = (
    "แล้ว", "ล่ะ", "ละ", "ของ", "เท่าไหร่", "เท่าไร", "กี่บาท", "บาท", "ครับ", "ค่ะ", "คะ", "นะ", "หน่อย", "ขอ",
    "อยากรู้", "อยากทราบ", "บอก", "ช่วย", "ด้วย", "ภาคการศึกษา", "ภาคปกติ", "ภาค", "ปกติ", "เสาร์", "อาทิตย์",
    "สาขา", "หลักสูตร", "นี้", "นั้น", "ดังกล่าว", "ที่", "ต่อ", "เทอม", "ประมาณ", "จ่าย", "ไหม", "มั้ย", "แพง",
    "ตลอด", "รวม", "ทั้งหมด", "ปี", "ต้อง", "เรียน", "คือ", "อะไร",
    "how", "much", "does", "is", "the", "for", "this", "that", "programme", "program", "what", "about", "and",
)


def is_bare_followup(question: str) -> bool:
    """
    คำถามค่าเทอมที่ไม่มีคำอื่นนอกจากคำถามค่าเทอม เช่น "แล้วค่าเทอมล่ะ" "ค่าเทอมสาขานี้เท่าไหร่" — ใช้สาขาจากบทสนทนาได้

    ข้อความที่เหลือคำอื่น เช่น "แล้วค่าเทอมวิศวกรรมโยธาล่ะ" ผู้ใช้ระบุสิ่งใหม่มา ถ้าคณะไม่มีสาขานั้น ห้ามยืมสาขาเดิม
    จากบทสนทนามาตอบ ถ้ารายการคำเชื่อมไม่ครบ ผลที่ได้คือถามให้ระบุสาขา ไม่ใช่ตอบราคาของสาขาอื่น
    """
    resolution = resolve(question)
    if resolution.programmes or resolution.broad_term or resolution.graduate or _wants_many(question, resolution):
        return False
    rest = question.lower()
    for word in sorted((*_TUITION_WORDS, *_FOLLOWUP_FILLER), key=len, reverse=True):
        rest = rest.replace(word, " ")
    # นับตัวอักษรไทยด้วยช่วงรหัส ไม่ใช้ \W เพราะ \W ตัดสระบน-ล่างและวรรณยุกต์ทิ้ง "ทุก" จึงนับได้แค่ 2 ตัว
    return sum(1 for ch in rest if ch.isalpha() or "฀" <= ch <= "๿") < 3


def compares_discussed(question: str) -> bool:
    """ขอเปรียบเทียบโดยไม่เอ่ยชื่อสาขาและไม่ได้ขอทุกสาขา เช่น "เทียบสองสาขาที่คุยกันเมื่อกี้" ต้องเอาสาขาจากบทสนทนา"""
    return _has(question, _COMPARE_WORDS) and not _has(question, _ALL_WORDS) and not resolve(question).programmes


# --------------------------------------------------------------------------------------------
# ประกอบคำตอบ
# --------------------------------------------------------------------------------------------


def tuition_source_line() -> str:
    """ชื่อแหล่งที่มาที่คำตอบค่าเทอมทุกคำตอบมี ใช้รู้ว่าข้อความของผู้ช่วยในบทสนทนามาจากตารางค่าเทอม"""
    return _data()["_source"]


def _thai(text: str) -> bool:
    return any("฀" <= ch <= "๿" for ch in text)


def _per_term(row: dict, thai: bool) -> str:
    if thai:
        weekend = f"ภาคเสาร์-อาทิตย์ {row['weekend']:,} บาทต่อภาคการศึกษา" if row["weekend"] else "ไม่เปิดรับภาคเสาร์-อาทิตย์"
        return f"ภาคปกติ {row['regular']:,} บาทต่อภาคการศึกษา · {weekend}"
    weekend = f"weekend programme {row['weekend']:,} baht per semester" if row["weekend"] else "no weekend programme"
    return f"regular programme {row['regular']:,} baht per semester · {weekend}"


def _one_answer(name: str, thai: bool) -> str:
    row = _row(name)
    if row is None:
        if thai:
            return (f"สาขา{name} ไม่มีข้อมูลค่าเทอมในประกาศค่าเทอมที่ระบบมี จึงไม่ระบุราคา "
                    "แนะนำให้สอบถามคณะโดยตรง")
        return (f"The faculty tuition announcement the system has does not list a fee for {name}, "
                "so no price is given. Please ask the faculty directly.")
    if not thai:
        return f"{name} ({row['degree']}): {_per_term(row, thai)}"
    lines = [f"สาขา{name} ({row['degree']}) ค่าเทอม{_per_term(row, thai)}"]
    if name != row["name"]:
        lines.append(f"(ประกาศค่าเทอมยังใช้ชื่อเดิมว่า \"{row['name']}\" ซึ่งเป็นหลักสูตรเดียวกันที่ปรับปรุงมา)")
    if name not in offered_undergraduate():
        lines.append("สาขานี้ไม่ปรากฏบนหน้าหลักสูตรของคณะแล้ว")
    if row["regular"] >= 20000:
        # ค่าเทอมที่สูงกว่าสาขาอื่นเท่าตัวควรบอกให้ชัด ไม่ให้ผู้ใช้เข้าใจว่าพิมพ์ผิด
        lines.append("สาขานี้มีค่าเทอมสูงกว่าสาขาอื่นในคณะซึ่งส่วนใหญ่อยู่ที่ 12,000 บาท")
    return "\n".join(lines)


def _graduate_answer(resolution: Resolution, thai: bool) -> str:
    names = ", ".join(resolution.programmes)
    if thai:
        which = f" ({names})" if names else ""
        return ("ประกาศค่าเทอมที่ระบบมีเป็นอัตราของหลักสูตรปริญญาตรีเท่านั้น ไม่มีค่าเทอมของหลักสูตรบัณฑิตศึกษา"
                f"{which} จึงไม่ระบุราคา แนะนำให้สอบถามคณะโดยตรง")
    which = f" ({names})" if names else ""
    return ("The tuition announcement the system has covers bachelor's programmes only. It has no fee for "
            f"graduate programmes{which}, so no price is given. Please ask the faculty directly.")


def _ambiguous_answer(resolution: Resolution, thai: bool) -> str:
    options = ", ".join(resolution.candidates)
    if thai:
        return (f"คำว่า \"{resolution.broad_term}\" อาจหมายถึงได้หลายสาขา: {options} "
                "ต้องการค่าเทอมของสาขาไหนครับ")
    return f"\"{resolution.broad_term}\" could mean several programmes: {options}. Which one do you mean?"


def _extreme_lines(known: list[tuple[str, dict]], total: int, pick, label: str, thai: bool) -> list[str]:
    """ราคาต่ำสุด/สูงสุดในกลุ่มที่มีข้อมูล แยกภาคปกติกับภาคเสาร์-อาทิตย์ และบอกสาขาที่ราคาเท่ากันทุกสาขา"""
    if not known:
        return ["ไม่มีสาขาที่มีข้อมูลค่าเทอมให้เทียบ" if thai else "No programme here has a listed fee to compare.", ""]
    regular = pick(row["regular"] for _, row in known)
    regular_names = [n for n, row in known if row["regular"] == regular]
    weekend_rows = [(n, row) for n, row in known if row["weekend"]]
    if thai:
        lines = [f"เทียบเฉพาะสาขาที่มีข้อมูลค่าเทอม ({len(known)} จาก {total} สาขา)",
                 f"- ภาคปกติ{label}: {regular:,} บาทต่อภาคการศึกษา — {', '.join(regular_names)}"]
    else:
        lines = [f"Compared only among programmes with a listed fee ({len(known)} of {total})",
                 f"- regular programme {label}: {regular:,} baht per semester — {', '.join(regular_names)}"]
    if weekend_rows:
        weekend = pick(row["weekend"] for _, row in weekend_rows)
        weekend_names = [n for n, row in weekend_rows if row["weekend"] == weekend]
        lines.append(
            f"- ภาคเสาร์-อาทิตย์{label}: {weekend:,} บาทต่อภาคการศึกษา — {', '.join(weekend_names)} "
            f"(เปิดภาคเสาร์-อาทิตย์ {len(weekend_rows)} สาขา)" if thai else
            f"- weekend programme {label}: {weekend:,} baht per semester — {', '.join(weekend_names)} "
            f"({len(weekend_rows)} programmes run on weekends)"
        )
    else:
        lines.append("- ภาคเสาร์-อาทิตย์: ไม่มีสาขาที่เปิดรับในกลุ่มนี้" if thai else "- weekend programme: none in this group")
    return [*lines, ""]


def _many_answer(question: str, resolution: Resolution, thai: bool) -> str:
    """
    ค่าเทอมหลายสาขาเป็นรายการเรียงจากน้อยไปมาก

    สาขาที่ระบุชื่อมา: แสดงครบทุกสาขาที่ถาม สาขาที่ไม่มีในประกาศบอกว่าไม่มีข้อมูล ไม่ตัดทิ้งและไม่ยืมราคาสาขาอื่น
    ทุกสาขา: ใช้รายการหลักสูตรที่คณะเปิดสอน ไม่ใช่ทุกแถวในประกาศ เพราะประกาศยังมีสาขาที่ไม่ปรากฏบนหน้าหลักสูตร
    ของคณะ และหนึ่งในนั้น (คหกรรมศาสตร์ 11,000 บาท) ถูกที่สุดในประกาศ ถ้านำมาเทียบ คำตอบ "สาขาไหนถูกที่สุด"
    จะชี้ไปสาขาที่สมัครไม่ได้
    """
    named = len(resolution.programmes) >= 2
    names = resolution.programmes if named else sorted(offered_undergraduate())
    known = sorted(((n, _row(n)) for n in names if _row(n)), key=lambda r: (r[1]["regular"], r[0]))
    unknown = [n for n in names if _row(n) is None]

    lines: list[str] = []
    if _has(question, _CHEAPEST_WORDS):
        lines += _extreme_lines(known, len(names), min, "ต่ำที่สุด" if thai else "lowest", thai)
    if _has(question, _PRICIEST_WORDS):
        lines += _extreme_lines(known, len(names), max, "สูงที่สุด" if thai else "highest", thai)
    if thai:
        lines.append(("ค่าเทอมของสาขาที่ถาม" if named else "ค่าเทอมหลักสูตรปริญญาตรีที่คณะเปิดสอน")
                     + " (บาทต่อภาคการศึกษา เรียงจากน้อยไปมาก)")
    else:
        lines.append(("Tuition for the programmes asked" if named else "Tuition for the faculty's bachelor's programmes")
                     + " (baht per semester, lowest first)")
    for name, row in known:
        if thai:
            line = f"- {name}: {describe(row)}"
            if name != row["name"]:
                line += f" (ประกาศใช้ชื่อเดิมว่า {row['name']})"
            if name not in offered_undergraduate():
                line += " — ไม่ปรากฏบนหน้าหลักสูตรของคณะแล้ว"
        else:
            line = f"- {name}: {_per_term(row, thai)}"
        lines.append(line)
    for name in unknown:
        lines.append(f"- {name}: ไม่มีข้อมูลค่าเทอมในประกาศ" if thai else f"- {name}: no fee listed in the announcement")
    if not named:
        graduate = ", ".join(sorted(offered_graduate()))
        not_compared = [row["name"] for row in _data()["programs"] if _current_name(row["name"]) not in offered_undergraduate()]
        if thai:
            lines.append(f"\nหลักสูตรบัณฑิตศึกษา ({graduate}) ไม่มีในประกาศค่าเทอมซึ่งเป็นอัตราปริญญาตรี")
            lines.append(f"ประกาศค่าเทอมยังมี {', '.join(not_compared)} ซึ่งไม่ปรากฏบนหน้าหลักสูตรของคณะแล้ว จึงไม่ได้นำมาเทียบ")
        else:
            lines.append(f"\nThe graduate programme ({graduate}) is not in this bachelor's fee announcement.")
            lines.append(f"The announcement also lists {', '.join(not_compared)}, which the faculty no longer lists, so they are not compared.")
    return "\n".join(lines)


def answer(question: str) -> str:
    """
    ตอบคำถามค่าเทอม ระบุที่มาเสมอเพราะเป็นข้อมูลคนละแหล่งกับที่ระบบใช้ตอบเรื่องอื่น

    ถ้าระบุสาขาไม่ได้ จะไม่เดาให้ แต่บอกวิธีถามใหม่ให้ชัดขึ้น เพราะค่าเทอมต่างกัน
    ระหว่างสาขาจริง (11,000 ถึง 30,000) การตอบค่ากลางๆ ไปจึงทำให้เข้าใจผิด
    """
    data = _data()
    thai = _thai(question)
    tail = (f"\n\nที่มา: {data['_source']} — {data['_disclaimer']}" if thai
            else f"\n\nSource: {data['_source']} (the faculty's tuition announcement) — {data['_disclaimer']}")
    resolution = resolve(question)

    if resolution.graduate:
        return _graduate_answer(resolution, thai) + tail
    if resolution.broad_term and not _has(question, _ALL_WORDS):
        return _ambiguous_answer(resolution, thai) + tail
    if _wants_many(question, resolution):
        return _many_answer(question, resolution, thai) + tail
    if resolution.programmes:
        return _one_answer(resolution.programmes[0], thai) + tail
    # ชื่อที่ไม่อยู่ในรายชื่อกลางแต่ตรงกับรูปชื่อในตาราง เช่น "แพทย์แผนไทยประยุกต์" (ไม่มีคำว่า "การ")
    if (item := find_program(question)) is not None:
        return _one_answer(_current_name(item["name"]), thai) + tail

    # ช่วงราคาและตัวอย่างมาจากสาขาที่คณะเปิดสอนและมีราคาในประกาศ เดิมเขียนตัวเลขตายตัว 11,000 ซึ่งเป็นราคาของ
    # สาขาที่ไม่ปรากฏบนหน้าหลักสูตรแล้ว และยกตัวอย่างด้วยชื่อเดิมในประกาศ
    offered = sorted(offered_undergraduate())
    fees = [row["regular"] for n in offered if (row := _row(n))]
    names = ", ".join(offered[:4])
    named_other = not is_bare_followup(question)
    if not thai:
        head = "The programme asked about is not in the faculty's programme list. " if named_other else ""
        return (f"{head}Tuition differs by programme ({min(fees):,} to {max(fees):,} baht per semester for regular study). "
                f"Please name the programme, for example {names}." + tail)
    head = "ไม่พบสาขาที่ถามในรายชื่อหลักสูตรของคณะ จึงไม่มีข้อมูลค่าเทอมให้ " if named_other else ""
    return (
        f"{head}ค่าเทอมของแต่ละสาขาไม่เท่ากันครับ (ภาคปกติตั้งแต่ {min(fees):,} ถึง {max(fees):,} บาทต่อภาคการศึกษา) "
        f"ลองระบุชื่อสาขาที่สนใจมาด้วย เช่น {names} หรือสาขาอื่นในคณะ" + tail
    )
