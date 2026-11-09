"""
จับคู่ชื่อสาขาในเฉลยกับ "รหัสการ์ด" แล้วนับคะแนนด้วยรหัส ไม่ใช่ด้วยชื่อ

ทำไมต้องมีโมดูลนี้
-----------------
ตัววัดรอบก่อนเทียบ **ชื่อการ์ดกับชื่อในเฉลยแบบตรงตัว** ขณะที่ชื่อสองฝั่งไม่ได้เขียน
เหมือนกันทุกสาขา เช่นเฉลยเขียน "สาธารณสุขศาสตร์" แต่ชื่อการ์ดบนเว็บเขียน
"สาขาวิชาสาธารณสุขศาสตร์" สาขาเดียวกันจึงถูกนับว่าไม่ตรงเฉลย และตัวเลขต่ำกว่า
ความจริงโดยไม่มีใครเห็น เพราะชื่อทั้งสองฝั่งอ่านแล้วเข้าท่าเท่ากัน

กฎการจับคู่ที่ใช้ที่นี่
    · เทียบ **ตรงตัวเท่านั้น** ไม่มี fuzzy ไม่มีการตัดคำนำหน้า ไม่มีคะแนนความคล้าย
    · เทียบได้สองช่อง ซึ่งทั้งคู่มาจากไฟล์รายการฉบับที่ตรวจยืนยันและบันทึกไว้
         programme   ชื่อสาขาตามเล่มหลักสูตร  (เฉลยส่วนใหญ่ใช้ชื่อนี้)
         card_title  ชื่อที่ขึ้นบนหน้าเว็บ      (ใช้เมื่อชื่อการ์ดต่างจากชื่อเล่ม)
    · จำกัดระดับปริญญาเดียว — สาขาชื่อเดียวกันต่างระดับไม่ถูกรวมเป็นใบเดียวกัน
    · ชื่อหนึ่งต้องชี้ไปที่การ์ดใบเดียว ถ้าได้หลายใบหรือไม่ได้เลยให้ **หยุดคิดสรุป**
      แล้วแจ้งรายการ ไม่ตัดออกจากตัวหารเงียบ ๆ และไม่เดารหัสแทน

โมดูลนี้ไม่แตะฐานข้อมูล ไม่เรียกโมเดล และไม่ต่อเน็ต จึงทดสอบได้ด้วยข้อมูลสมมติ
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

BACHELOR = "bachelor"

# หน้าเว็บแสดงใบหลักหนึ่งใบ บวกใบทางเลือกสองใบ — นับเฉพาะสามใบที่ผู้ใช้เห็น
DISPLAY_SLOTS = 3

MATCHED_BY_PROGRAMME = "programme"
MATCHED_BY_CARD_TITLE = "card_title"


class AnswerKeyMatchError(RuntimeError):
    """ชื่อในเฉลยจับคู่การ์ดไม่ได้ หรือจับคู่ได้หลายใบ — ห้ามคิดสรุปต่อจากสภาพนี้"""


@dataclass(frozen=True)
class ProgrammeCard:
    """การ์ดสาขาหนึ่งใบ พร้อมชื่อทั้งสองแบบที่ใช้เทียบได้"""

    card_id: str
    card_title: str
    programme: str
    degree_level: str


@dataclass(frozen=True)
class NameMatch:
    """ผลจับคู่ชื่อหนึ่งชื่อ — เก็บไว้ว่าจับคู่ด้วยช่องไหน เพื่อให้ตรวจย้อนกลับได้"""

    name: str
    card_id: str
    card_title: str
    programme: str
    matched_field: str


@dataclass(frozen=True)
class CaseScore:
    """คะแนนของเคสหนึ่ง · None = เคสนี้ไม่วัดตัวชี้วัดนั้น (เฉลยไม่ได้กำหนดไว้)"""

    top1_acceptable: bool | None
    hit_at_3: bool | None
    required_all_in_top3: bool | None


def cards_from_registry(registry: dict, degree_level: str = BACHELOR,
                        ) -> list[ProgrammeCard]:
    """
    อ่านการ์ดของระดับปริญญาที่ขอ จากไฟล์รายการฉบับที่ตรวจยืนยันไว้

    รายการที่ไม่มีรหัสการ์ดคือรายการที่ยังไม่รู้ว่าการ์ดใบไหนเป็นของสาขานี้
    จึงถือเป็นข้อผิดพลาด ไม่ใช่ข้ามเงียบ ๆ เพราะถ้าข้าม ชื่อในเฉลยของสาขานั้น
    จะกลายเป็น "จับคู่ไม่ได้" ด้วยสาเหตุที่คนอ่านรายงานมองไม่เห็น
    """
    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise AnswerKeyMatchError("ไฟล์รายการฉบับไม่มีช่อง entries ที่ใช้ได้")

    cards: list[ProgrammeCard] = []
    for index, entry in enumerate(entries):
        if entry.get("degree_level") != degree_level:
            continue
        card_id = str(entry.get("card_id") or "").strip()
        card_title = str(entry.get("card_title") or "").strip()
        programme = str(entry.get("programme") or "").strip()
        if not card_id or not card_title:
            raise AnswerKeyMatchError(
                f"รายการที่ {index} ({programme or 'ไม่มีชื่อสาขา'}) ยังไม่มีรหัสการ์ด"
                " จึงเทียบคะแนนด้วยรหัสการ์ดไม่ได้")
        cards.append(ProgrammeCard(card_id=card_id, card_title=card_title,
                                   programme=programme, degree_level=degree_level))
    if not cards:
        raise AnswerKeyMatchError(f"ไม่มีรายการระดับ {degree_level} ในไฟล์รายการฉบับ")
    return cards


def match_answer_key_names(names: Iterable[str], cards: Sequence[ProgrammeCard],
                           ) -> dict[str, NameMatch]:
    """
    จับคู่ชื่อสาขาในเฉลยกับการ์ด แล้วคืนตารางชื่อ → การ์ด

    ยกข้อผิดพลาดพร้อมรายการทั้งหมดถ้ามีชื่อใดจับคู่ไม่ได้หรือกำกวม
    เพื่อให้ผู้อ่านรายงานเห็นว่าขาดอะไร ไม่ใช่เห็นตัวเลขที่คิดจากของที่เหลือ
    """
    by_programme: dict[str, list[ProgrammeCard]] = {}
    by_card_title: dict[str, list[ProgrammeCard]] = {}
    for card in cards:
        by_programme.setdefault(card.programme, []).append(card)
        by_card_title.setdefault(card.card_title, []).append(card)

    matched: dict[str, NameMatch] = {}
    missing: list[str] = []
    ambiguous: list[str] = []
    for name in sorted(set(names)):
        hits = [(MATCHED_BY_PROGRAMME, card) for card in by_programme.get(name, [])]
        hits += [(MATCHED_BY_CARD_TITLE, card) for card in by_card_title.get(name, [])
                 if card.programme != name]
        distinct_cards = {card.card_id for _, card in hits}
        if not hits:
            missing.append(name)
            continue
        if len(distinct_cards) > 1:
            ambiguous.append(f"{name} → {sorted(distinct_cards)}")
            continue
        field, card = hits[0]
        matched[name] = NameMatch(name=name, card_id=card.card_id,
                                  card_title=card.card_title,
                                  programme=card.programme, matched_field=field)

    if missing or ambiguous:
        raise AnswerKeyMatchError(
            "จับคู่ชื่อในเฉลยกับรหัสการ์ดไม่ครบ จึงยังไม่คิดสรุป"
            + (f" · ไม่พบการ์ด: {missing}" if missing else "")
            + (f" · กำกวม: {ambiguous}" if ambiguous else ""))
    return matched


def answer_key_index(cases: Iterable[dict], registry: dict,
                     sent_card_ids: Collection[str],
                     degree_level: str = BACHELOR) -> dict[str, NameMatch]:
    """
    ตารางชื่อสาขาในเฉลย → การ์ด สำหรับชุดเคสหนึ่ง

    ตรวจก่อนว่าการ์ดในไฟล์รายการฉบับเป็นชุดเดียวกับการ์ดที่ส่งไปในคำขอจริง
    ถ้าไม่ตรง ตารางนี้จะอ้างการ์ดที่หน้าเว็บไม่ได้ส่งมา หรือตกการ์ดที่ส่งมา
    แล้วตัวเลขจะเพี้ยนแบบที่ไม่มีใครเห็น
    """
    cards = cards_from_registry(registry, degree_level)
    sent = {str(card_id) for card_id in sent_card_ids}
    in_registry = {card.card_id for card in cards}
    if sent != in_registry:
        raise AnswerKeyMatchError(
            "การ์ดที่ส่งไปกับการ์ดในไฟล์รายการฉบับไม่ใช่ชุดเดียวกัน"
            f" · เฉพาะที่ส่งไป {sorted(sent - in_registry)}"
            f" · เฉพาะในรายการ {sorted(in_registry - sent)}")
    names = {name for case in cases
             for name in list(case["acceptable_programmes"])
             + list(case.get("required_programmes") or [])}
    return match_answer_key_names(names, cards)


def card_id_by_title(cards: Sequence[ProgrammeCard]) -> dict[str, str]:
    """
    ตารางชื่อการ์ด → รหัสการ์ด สำหรับกู้รหัสจากผลดิบที่บันทึกไว้เป็นชื่อ

    ถ้ามีชื่อการ์ดซ้ำกัน การกู้รหัสจากชื่อจะกำกวม — ต้องหยุด ไม่ใช่เลือกใบแรก
    """
    index: dict[str, str] = {}
    duplicated: list[str] = []
    for card in cards:
        if card.card_title in index and index[card.card_title] != card.card_id:
            duplicated.append(card.card_title)
        index[card.card_title] = card.card_id
    if duplicated:
        raise AnswerKeyMatchError(
            f"ชื่อการ์ดซ้ำกัน กู้รหัสจากชื่อไม่ได้อย่างไม่กำกวม: {sorted(set(duplicated))}")
    return index


def displayed_card_ids(titles: Iterable[str], index: dict[str, str]) -> list[str]:
    """แปลงชื่อการ์ดที่ผลดิบบันทึกไว้ กลับเป็นรหัสการ์ด · ชื่อที่ไม่รู้จักถือเป็นข้อผิดพลาด"""
    ids: list[str] = []
    unknown: list[str] = []
    for title in titles:
        if title in index:
            ids.append(index[title])
        else:
            unknown.append(title)
    if unknown:
        raise AnswerKeyMatchError(
            f"ผลดิบมีชื่อการ์ดที่ไม่อยู่ในตารางการ์ดที่ตรวจยืนยันไว้: {sorted(set(unknown))}")
    return ids


def score_case(shown_card_ids: Sequence[str], acceptable_card_ids: Collection[str],
               required_card_ids: Collection[str]) -> CaseScore:
    """
    นับคะแนนของเคสหนึ่งจากรหัสการ์ด

    ตัดเหลือเฉพาะสามใบที่ผู้ใช้เห็นก่อน แล้วเทียบด้วยเซต รายการซ้ำจึงไม่เพิ่มคะแนน
    เฉลยที่ว่างคือ "เคสนี้ไม่วัดตัวชี้วัดนั้น" คืน None เพื่อให้ผู้เรียกตัดออกจากตัวหาร
    ของตัวชี้วัดนั้นได้อย่างตั้งใจ ไม่ใช่กลายเป็นคะแนนศูนย์โดยไม่ได้ตั้งใจ
    """
    on_screen = list(shown_card_ids)[:DISPLAY_SLOTS]
    acceptable = set(acceptable_card_ids)
    required = set(required_card_ids)
    return CaseScore(
        top1_acceptable=(bool(on_screen) and on_screen[0] in acceptable
                         if acceptable else None),
        hit_at_3=(bool(acceptable & set(on_screen)) if acceptable else None),
        required_all_in_top3=(required <= set(on_screen) if required else None),
    )
