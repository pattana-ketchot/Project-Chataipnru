"""
ทดสอบตรรกะคิวรอตรวจ — ไม่ต่อฐานข้อมูล ไม่ต่อเน็ต

    python -m pipeline.web.test_site_sync

ส่วนที่ต้องมีฐานข้อมูลจริงอยู่ใน test_site_sync_db.py (รันในคอนเทนเนอร์)
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pipeline.web.site_sync import (  # noqa: E402
    canon, changes_for, propose_links, published_value, same_value, snapshot,
    value_hash,
)

URL = "https://sci.pnru.ac.th/program_detail.php?id=2"


def page(fields: dict, status: str = "ok", pid: str = "2", source: str = "replay") -> dict:
    return {
        "source_program_id": pid, "source_url": URL, "status": status,
        "fetched_at": None if source == "replay" else "2026-10-30T00:00:00+00:00",
        "parsed_at": "2026-10-30T10:00:00+00:00", "source": source,
        "http_status": None if source == "replay" else 200,
        "notes": [], "fields": fields,
    }


def F(status, value=None, note=None):
    return {"status": status, "value": value, "note": note}


BASE_FIELDS = {
    "title": F("found", "คณิตศาสตร์"),
    "description": F("found", "คำโปรย"),
    "careers": F("found", ["ก", "ข"]),
    "qualifications": F("found", ["ม.6"]),
    "level_th": F("found", "ปริญญาตรี"),
    "lecturers": F("found", [{"name": "ก", "email": None, "position": None, "image_url": None}]),
    "documents": F("found", [{"url": "https://x/a.pdf", "label": "ดาวน์โหลด"}]),
    "philosophy": F("found", "ปรัชญา"),
    "duration": F("found", "4 years"),
    "tuition": F("found", "12,000 บาท"),
}

COURSE = {
    "id": "11111111-1111-1111-1111-111111111111",
    "title": "คณิตศาสตร์", "description": "คำโปรย", "careers": ["ก", "ข"],
    # ค่าที่ "เผยแพร่อยู่" ต้องอยู่ในรูปแบบของหน้าเว็บ ไม่ใช่รูปแบบของตัวอ่าน
    "detail": {"level": "ปริญญาตรี", "qualifications": ["ม.6"],
               "faculty": [{"name": "ก", "email": None, "image": None,
                            "image_path": None, "positionTh": None}],
               "source_documents": [{"url": "https://x/a.pdf", "name": "ดาวน์โหลด"}],
               "philosophy": "ปรัชญา", "duration": "4 years",
               "tuition_source_text": "12,000 บาท",
               "tuition_per_semester": "12,000 บาท"},
}


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def t1_no_change():
    ch = changes_for(page(BASE_FIELDS), COURSE)
    check(1, "ข้อมูลเหมือนเดิม ไม่มีรายการรอตรวจ", ch == [], [c.field_key for c in ch])


def t2_changed():
    f = dict(BASE_FIELDS, description=F("found", "คำโปรยใหม่"))
    ch = changes_for(page(f), COURSE)
    check(2, "เปลี่ยนค่าเดียว ได้รายการเดียว", len(ch) == 1, [c.field_key for c in ch])
    c = ch[0]
    check(2, "เก็บทั้งค่าเดิมและค่าใหม่",
          c.old_value == "คำโปรย" and c.new_value == "คำโปรยใหม่", (c.old_value, c.new_value))
    check(2, "ติด URL ต้นทางมาด้วย", c.source_url == URL)
    check(2, "replay ไม่มีเวลาโหลดจริง แต่มีเวลาอ่าน",
          c.fetched_at is None and c.parsed_at is not None, (c.fetched_at, c.parsed_at))
    check(2, "หลักฐานบอกว่ามาจากการอ่านซ้ำ ไม่ได้อ้าง HTTP 200",
          c.evidence["mode"] == "replay" and c.evidence["http_status"] is None, c.evidence)


def t3_missing_is_not_delete():
    """หัวใจของข้อ 3 — อ่านไม่เจอ ต้องไม่กลายเป็นคำสั่งลบ"""
    f = dict(BASE_FIELDS, philosophy=F("missing", None, "ไม่พบหัวข้อ"))
    ch = changes_for(page(f), COURSE)
    check(3, "ของเดิมมีค่า แต่อ่านไม่เจอ = มีรายการให้คนเห็น", len(ch) == 1, ch)
    c = ch[0]
    check(3, "รายการนั้นถูกทำเครื่องหมายว่า missing ไม่ใช่ค่าใหม่ว่าง",
          c.new_status == "missing" and c.new_value is None, (c.new_status, c.new_value))
    check(3, "ยังเก็บค่าเดิมไว้ให้เห็นว่ากำลังจะเสียอะไร", c.old_value == "ปรัชญา", c.old_value)

    # ของเดิมก็ไม่มี อ่านก็ไม่เจอ = ไม่ใช่เรื่อง ไม่ต้องกวนคนตรวจ
    course2 = {**COURSE, "detail": {k: v for k, v in COURSE["detail"].items() if k != "philosophy"}}
    ch2 = changes_for(page(f), course2)
    check(3, "ไม่มีทั้งสองฝั่ง = ไม่สร้างรายการ", ch2 == [], ch2)


def t4_empty_is_a_real_change():
    f = dict(BASE_FIELDS, philosophy=F("empty", ""))
    ch = changes_for(page(f), COURSE)
    check(4, "ต้นทางเว้นว่างจริง = เป็นการเปลี่ยนแปลงที่คนอนุมัติได้",
          len(ch) == 1 and ch[0].new_status == "empty", ch)


def t5_hash_stable():
    a = changes_for(page(dict(BASE_FIELDS, description=F("found", "ใหม่"))), COURSE)[0]
    b = changes_for(page(dict(BASE_FIELDS, description=F("found", "ใหม่"))), COURSE)[0]
    check(5, "ข้อมูลเดิมให้ลายนิ้วมือเดิม (กันคิวซ้ำ)", a.change_hash == b.change_hash)
    c = changes_for(page(dict(BASE_FIELDS, description=F("found", "ใหม่กว่า"))), COURSE)[0]
    check(5, "ข้อมูลต่างให้ลายนิ้วมือต่าง", a.change_hash != c.change_hash)
    check(5, "ลายนิ้วมือค่าเดิมไม่ขึ้นกับลำดับคีย์",
          value_hash({"a": 1, "b": 2}) == value_hash({"b": 2, "a": 1}))


def t6_bad_page_changes_nothing():
    for st in ("fetch_failed", "http_error", "structure_changed"):
        ch = changes_for(page(BASE_FIELDS, status=st), COURSE)
        check(6, f"หน้าสถานะ {st} ไม่สร้างรายการใด ๆ", ch == [], ch)


def t7_unlinked_course():
    ch = changes_for(page(BASE_FIELDS), None)
    check(7, "ยังไม่ผูกสาขา = ทุกช่องเป็นของใหม่ รอผูกก่อน", len(ch) == len(BASE_FIELDS), len(ch))
    check(7, "ค่าเดิมเป็นค่าว่างทั้งหมด", all(c.old_value is None for c in ch))


def t8_proposals():
    courses = [
        {"id": "a", "title": "การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน",
         "detail": {"level": "ปริญญาโท"}},
        {"id": "b", "title": "การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน",
         "detail": {"level": "ปริญญาเอก"}},
        {"id": "c", "title": "คณิตศาสตร์", "detail": {"level": "ปริญญาตรี"}},
    ]
    master = page({**BASE_FIELDS,
                   "title": F("found", "(ปริญญาโท) การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน"),
                   "level_th": F("found", "ปริญญาโท")}, pid="26")
    doctor = page({**BASE_FIELDS,
                   "title": F("found", "(ปริญญาเอก) การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน"),
                   "level_th": F("found", "ปริญญาเอก")}, pid="27")
    props = {p.source_program_id: p for p in propose_links([master, doctor], courses)}

    check(8, "หน้าโทเสนอเฉพาะหลักสูตรโท",
          [c["site_course_id"] for c in props["26"].candidates] == ["a"], props["26"].candidates)
    check(8, "หน้าเอกเสนอเฉพาะหลักสูตรเอก",
          [c["site_course_id"] for c in props["27"].candidates] == ["b"], props["27"].candidates)
    check(8, "ทุกข้อเสนอยังต้องให้คนยืนยัน",
          all(p.needs_confirmation for p in props.values()))


def t9_field_map_targets():
    s = snapshot(page(BASE_FIELDS))
    check(9, "ค่าเล่าเรียนไปช่องใหม่ ไม่ทับของที่คนคัดไว้",
          "detail.tuition_source_text" in s and "detail.tuition_per_semester" not in s, list(s))
    check(9, "อ่านค่าที่เผยแพร่จาก detail ได้",
          published_value(COURSE, "detail.level") == "ปริญญาตรี")
    check(9, "อ่านค่าที่เผยแพร่จากคอลัมน์บนสุดได้",
          published_value(COURSE, "title") == "คณิตศาสตร์")
    check(9, "canon เรียงคีย์คงที่", canon({"b": 1, "a": 2}) == '{"a":2,"b":1}')


def t10_site_shape():
    """แปลงให้ตรงรูปแบบที่หน้าเว็บใช้ ตั้งแต่ตอนเก็บเข้าคิว"""
    reader_faculty = [{"name": "ก", "position": "ผศ.", "email": "a@x.com",
                       "image_url": "https://sci.pnru.ac.th/uploads/lecturers/a.png"}]
    f = dict(BASE_FIELDS, lecturers=F("found", reader_faculty))
    s = snapshot(page(f))
    got = s["detail.faculty"][1][0]
    check(10, "คีย์คณาจารย์ตรงกับที่หน้าเว็บใช้",
          set(got) == {"name", "email", "image", "image_path", "positionTh"}, got)
    check(10, "ตำแหน่งย้ายไปคีย์ positionTh", got["positionTh"] == "ผศ.", got)
    check(10, "รูปชี้ไปเว็บคณะ เพราะยังไม่ได้โหลดมาเก็บเอง",
          got["image"].endswith("/a.png") and got["image_path"] is None, got)

    docs = snapshot(page(dict(BASE_FIELDS,
                              documents=F("found", [{"url": "u", "label": "ชื่อไฟล์"}]))))
    check(10, "เอกสารใช้คีย์ url/name ตามหน้าเว็บ",
          docs["detail.source_documents"][1] == [{"url": "u", "name": "ชื่อไฟล์"}],
          docs["detail.source_documents"][1])

    # ของที่รูปแบบตรงกันอยู่แล้วต้องไม่ถูกแปลงจนกลายเป็นว่าเปลี่ยน
    course = {**COURSE, "detail": {**COURSE["detail"],
                                   "faculty": [{"name": "ก", "email": "a@x.com",
                                                "image": "https://sci.pnru.ac.th/uploads/lecturers/a.png",
                                                "image_path": None, "positionTh": "ผศ."}]}}
    check(10, "ข้อมูลเดิมรูปแบบเว็บ เทียบแล้วไม่ขึ้นว่าเปลี่ยน",
          not [c for c in changes_for(page(f), course) if c.field_key == "detail.faculty"],
          [c.field_key for c in changes_for(page(f), course)])


def t11_null_keys_not_a_change() -> None:
    """คีย์ที่เป็น null ต่างกันไม่นับว่าเปลี่ยน — ไม่งั้นเสนอซ้ำทุกรอบ"""
    # ที่เผยแพร่อยู่ถูกเขียนโดยหน้าแก้หลักสูตร ซึ่งตัดคีย์ที่ไม่มีค่าออก
    published = [{"name": "ก", "email": "k@x", "image": "u", "positionTh": "ผศ."}]
    # ที่ตัวอ่านให้ มีคีย์ image_path ติดมาด้วยแต่เป็น null
    fresh = [{"name": "ก", "email": "k@x", "image": "u",
              "image_path": None, "positionTh": "ผศ."}]
    check(11, "ต่างแค่คีย์ที่เป็น null = ไม่ใช่การเปลี่ยน",
          same_value(published, fresh))

    # ค่าจริงที่ต่างกันต้องยังจับได้
    real = [{"name": "ก", "email": "k@x", "image": "u",
             "image_path": "/files/a.png", "positionTh": "ผศ."}]
    check(11, "ฝั่งหนึ่งมีค่าจริง อีกฝั่งไม่มี = เปลี่ยนจริง",
          not same_value(published, real))

    # กรณีจริงบน production (id=26 ใบที่ 3) — ผู้ดูแลย้ายตำแหน่งวิชาการออก
    # แล้วกรอก roleTh เอง · ต้องยังนับว่าต่าง ไม่งั้นระบบจะเขียนทับของที่คนกรอก
    hand_edited = [{"name": "จักรพงษ์ หรั่งเจริญ", "email": "chakrapong@pnru.ac.th",
                    "image": "u", "positionTh": None,
                    "roleTh": "ผู้ช่วยคณบดี (ฝ่ายวิจัย) คณะวิทยาศาสตร์"}]
    from_site = [{"name": "จักรพงษ์ หรั่งเจริญ", "email": "chakrapong@pnru.ac.th",
                  "image": "u", "image_path": None,
                  "positionTh": "ผู้ช่วยศาสาตราจารย์ ดร."}]
    check(11, "roleTh ที่ผู้ดูแลกรอกเอง ยังนับว่าต่างจากค่าต้นทาง",
          not same_value(hand_edited, from_site))


def t12_audit_three_not_reproposed() -> None:
    """สามรายการซ้ำจาก audit ต้องไม่ถูกเสนอใหม่ เมื่อตัวอ่านทำความสะอาดแล้ว"""
    from pipeline.crawl.programs import _lines  # noqa: E402

    # ของที่เผยแพร่อยู่ — สะอาด ไม่มีเครื่องหมายนำหน้า
    careers_pub = ["นักวิชาการเกษตร", "นักวิชาชีพทางการเกษตร"]
    qual_pub = ["สำเร็จการศึกษาระดับปริญญาโทหรือเทียบเท่า"]
    course = {"id": "c1", "title": "x", "description": "คำโปรย",
              "careers": careers_pub,
              "detail": {"qualifications": qual_pub, "level": "ปริญญาตรี"}}

    # ต้นทางสามแบบที่ audit เจอ
    cases = (
        ("id=26 อาชีพ (ดาว)", "careers",
         "* นักวิชาการเกษตร<br />* นักวิชาชีพทางการเกษตร", careers_pub),
        ("id=27 อาชีพ (U+F0FC)", "careers",
         " นักวิชาการเกษตร<br /> นักวิชาชีพทางการเกษตร", careers_pub),
        ("id=27 คุณสมบัติ (U+F0FC)", "qualifications",
         " สำเร็จการศึกษาระดับปริญญาโทหรือเทียบเท่า", qual_pub),
    )
    for name, field, raw, want in cases:
        got = _lines(raw)
        check(12, f"{name} — ตัวอ่านให้ค่าตรงกับที่เผยแพร่", got == want, got)

        fields = dict(BASE_FIELDS)
        fields[field] = F("found", got)
        keys = [c.field_key for c in changes_for(page(fields), course)]
        target = "careers" if field == "careers" else "detail.qualifications"
        check(12, f"{name} — ไม่ถูกเสนอให้แก้อีก", target not in keys, keys)


def main() -> int:
    print("ทดสอบตรรกะคิวรอตรวจ")
    for fn in (t1_no_change, t2_changed, t3_missing_is_not_delete, t4_empty_is_a_real_change,
               t5_hash_stable, t6_bad_page_changes_nothing, t7_unlinked_course,
               t8_proposals, t9_field_map_targets, t10_site_shape,
               t11_null_keys_not_a_change,
               t12_audit_three_not_reproposed):
        print(f"\n[{fn.__name__}] {fn.__doc__ or ''}".rstrip())
        fn()
    print("\nผ่านทั้งหมด")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
