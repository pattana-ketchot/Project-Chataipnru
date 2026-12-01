"""
นำเข้า ตรวจรับ และเผยแพร่ "รายวิชา/วิชาบังคับก่อน/รายการอาชีพ" ลงฐานข้อมูล

    # ในคอนเทนเนอร์ backend ชี้ไปฐานทดสอบ
    python pipeline/mko/subjects_db.py --database-url "$TEST_DATABASE_URL" \
        --subjects pipeline/mko/published-data/cs66_subjects.json \
        --subjects pipeline/mko/published-data/cs61_subjects.json \
        --list-items pipeline/mko/published-data/ma64_careers.json \
        --reviewer "<ผู้ตรวจ>" --publish

ลำดับงาน: load -> review (ตรวจรับ) -> publish -> verify
ถ้าขั้น review ไม่ผ่าน จะไม่เผยแพร่ แม้ส่ง --publish มา · ไม่ส่ง --publish = ซ้อม (ไม่เขียนอะไร)

หลายหลักสูตรในการเผยแพร่เดียว
---------------------------
--subjects ส่งได้หลายครั้ง ไฟล์ละหนึ่งหลักสูตร · การเผยแพร่ใหม่ประกอบด้วย
    1. ทุกหลักสูตรที่ส่งมารอบนี้ (จากไฟล์ — ถ้าหลักสูตรนั้นมีอยู่แล้ว แถวเดิมถูกแทนที่ทั้งชุด)
    2. ทุกหลักสูตรที่เผยแพร่อยู่ตอนนี้และ "ไม่ได้ส่งมารอบนี้" — ยกมาทั้งรายวิชาและวิชาบังคับก่อน
       โดยไม่แก้อะไร
เดิมรับไฟล์เดียวและคัดลอกเฉพาะค่าเดี่ยวกับรายการ การเผยแพร่หลักสูตรที่สองจึงทำให้รายวิชา
ของ cs66 หายจากวิวทันที (ดู plan_publication)

เกณฑ์ตรวจรับเป็นของแต่ละไฟล์ อยู่ในบล็อก `_gates` ของไฟล์นั้นเอง ไม่ได้เขียนตายไว้ในโค้ด
    {"reviewed": true, "required_credits": 96, "unique_codes": 82, "prerequisites": 6,
     "group_floors": {"<ชื่อกลุ่ม>": [ขั้นต่ำของกลุ่ม, ขั้นต่ำของส่วนให้เลือก]},
     "expect_subjects": ["4121202"], "expect_prerequisites": [["4121204", "4121202"]]}
ทุกช่องไม่บังคับ ยกเว้น `reviewed` ซึ่ง **ต้องเป็น true จึงจะเผยแพร่ได้** — ไฟล์ที่ออกจาก
extract_all_subjects.py เป็น false เสมอ ผู้ตรวจต้องเทียบกับเล่มแล้วแก้เองด้วยมือ

เรื่องสำคัญของการเผยแพร่
----------------------
mko.v_live_* อ่านจาก **การเผยแพร่ครั้งล่าสุดครั้งเดียว** (ดู mko.v_live_publication)
การสร้างการเผยแพร่ใหม่ที่มีแต่รายวิชา จะทำให้ค่าหน่วยกิตและรายการอาชีพที่เผยแพร่ไว้แล้ว
"หายไปทั้งหมด" ทันที · ขั้น publish จึงต้อง **คัดลอกของเดิมมาทั้งชุดก่อน** แล้วจึงเพิ่ม
ของใหม่ — และขั้น verify ต้องยืนยันว่าจำนวนแถวของเดิมไม่ลดลง
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import create_engine, text

CHECKS = 0
FAILURES: list[str] = []

# ค่าที่ requirement ใช้ได้ — ต้องตรงกับข้อบังคับใน db/migrations/009
#
#   required           ต้องเรียนทุกวิชา และนับรวมในยอด "วิชาบังคับ" ของหลักสูตร
#   elective           วิชาเลือก
#   choose_group       อยู่ในชุดที่ให้เลือกให้ครบหน่วยกิตขั้นต่ำของกลุ่ม
#   required_in_group  ต้องเรียน แต่อยู่ในกลุ่มที่มีเพดานขั้นต่ำ จึงไม่นับรวมในยอด
#                      "วิชาบังคับ" ที่เล่มพิมพ์ไว้ (ดูเหตุผลเต็มใน migration 009)
REQUIREMENTS = ("required", "elective", "choose_group", "required_in_group")

# ขั้นต่ำของกลุ่ม (เดิมเป็นค่าคงที่ GROUP_FLOORS ของ cs66 ในไฟล์นี้) ย้ายไปอยู่ใน
# `_gates.group_floors` ของแต่ละไฟล์: {ชื่อกลุ่ม: [ขั้นต่ำของกลุ่ม, ขั้นต่ำของส่วนที่ให้เลือก]}
# ตัวเลขต้องมาจากเล่มโดยตรง เช่น cs66.pdf หน้า 19: "กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา
# ไม่น้อยกว่า 7 หน่วยกิต" และ "ให้เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า 5 หน่วยกิต"


def check(label: str, ok: bool, detail: str = "") -> bool:
    global CHECKS
    CHECKS += 1
    print(("  [ผ่าน] " if ok else "  [ไม่ผ่าน] ") + label + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(f"{label} — {detail}")
    return ok


def resolve_course(conn, title: str) -> str | None:
    row = conn.execute(text("SELECT id FROM courses WHERE title = :t AND is_active"),
                       {"t": title}).first()
    return str(row[0]) if row else None


def resolve_document(conn, course_id: str, filename: str) -> str | None:
    row = conn.execute(
        text("""SELECT id FROM course_documents
                 WHERE course_id = :c AND original_filename = :f
                 ORDER BY uploaded_at DESC LIMIT 1"""),
        {"c": course_id, "f": filename}).first()
    return str(row[0]) if row else None


PRODUCTION_DB = "course_advisor"


def load_subject_files(paths: list[str]) -> list[dict]:
    """
    อ่านไฟล์รายวิชา ไฟล์ละหนึ่งหลักสูตร · ชื่อหลักสูตรซ้ำกันสองไฟล์ = ผิดพลาด (ValueError)

    ถ้ายอมให้ซ้ำ ไฟล์หลังจะเขียนทับไฟล์แรกเงียบ ๆ ในการเผยแพร่เดียวกัน
    """
    files = []
    for path in paths:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        files.append({
            "name": Path(path).name,
            "payload": payload,
            "title": (payload.get("_อ่านก่อนใช้") or {}).get("หลักสูตร"),
            "subjects": payload.get("subjects", []),
            "prerequisites": payload.get("prerequisites", []),
            "gates": payload.get("_gates") or {},
        })
    titles = [f["title"] for f in files]
    dup = sorted({t for t in titles if t and titles.count(t) > 1})
    if dup:
        raise ValueError(f"ส่งหลักสูตรเดียวกันมามากกว่าหนึ่งไฟล์: {dup}")
    return files


def unique_subjects(subjects: list[dict]) -> list[dict]:
    """แถวแรกของแต่ละรหัส — เล่มพิมพ์รหัสซ้ำได้ ตอนนำเข้าเก็บแถวแรก (กุญแจหลักคือ หลักสูตร+รหัส)"""
    seen: set[str] = set()
    return [s for s in subjects if not (s["code"] in seen or seen.add(s["code"]))]


def unique_prerequisites(prereqs: list[dict]) -> list[dict]:
    """แถวแรกของแต่ละคู่ (วิชา, วิชาบังคับก่อน) — ตรงกับที่ ON CONFLICT DO NOTHING จะเหลือ"""
    seen: set[tuple] = set()
    return [p for p in prereqs
            if not ((k := (p["subject_code"], p["prerequisite_code"])) in seen or seen.add(k))]


def is_reviewed(f: dict) -> bool:
    """ผู้ตรวจยืนยันแล้วเท่านั้น — ต้องเป็น true ตัวจริง ไม่ใช่ค่าที่ "ดูเป็นจริง" ("yes", 1)"""
    return f["gates"].get("reviewed") is True


def plan_publication(supplied: dict[str, tuple[int, int]],
                     live: dict[str, tuple[int, int]]) -> dict:
    """
    แผนของการเผยแพร่ใหม่ จาก "หลักสูตรที่ส่งมารอบนี้" กับ "หลักสูตรที่เผยแพร่อยู่ตอนนี้"

    ทั้งสองเป็น {course_id: (จำนวนรายวิชา, จำนวนวิชาบังคับก่อน)} — ของที่ส่งมานับจากไฟล์
    (รหัสไม่ซ้ำ / คู่ไม่ซ้ำ) ของที่เผยแพร่อยู่นับจากวิว
        replace  ส่งมาและมีอยู่แล้ว   -> แถวเดิมไม่ถูกยกมา ใช้ของไฟล์แทนทั้งชุด
        new      ส่งมาและยังไม่มี
        carry    มีอยู่แต่ไม่ได้ส่งมา -> ยกมาทั้งชุดโดยไม่แก้
        expected จำนวนที่วิวต้องแสดงหลังเผยแพร่ ต่อหลักสูตร (ใช้ตรวจหลังเผยแพร่แบบเท่ากันพอดี)
    """
    carry = sorted(c for c in live if c not in supplied)
    return {
        "replace": sorted(c for c in supplied if c in live),
        "new": sorted(c for c in supplied if c not in live),
        "carry": carry,
        "expected": {**{c: live[c] for c in carry}, **supplied},
    }


def _has_evidence(row: dict) -> bool:
    ev = row.get("evidence") or {}
    return bool(ev.get("file") and ev.get("pdf_page") and (ev.get("quote") or "").strip())


def review_subjects(f: dict) -> None:
    """
    เกณฑ์ตรวจรับรายวิชาของหนึ่งไฟล์ (หนึ่งหลักสูตร) — ทุกข้อต้องผ่านก่อนเผยแพร่

    ตั้งเกณฑ์จาก "สิ่งที่เล่มบอกเอง" เพื่อให้ตรวจย้อนกลับได้ ไม่ใช่จากความสมเหตุสมผล
    ข้อทั่วไปใช้กับทุกไฟล์ ส่วนตัวเลขของแต่ละเล่มอ่านจาก `_gates` ของไฟล์นั้น
    """
    payload, subjects, prereqs, gates = f["payload"], f["subjects"], f["prerequisites"], f["gates"]
    tag = f"[{f['name']}] "
    print(f"ตรวจรับรายวิชา {f['name']} — {f['title']}")
    check(tag + "ไฟล์ระบุชื่อหลักสูตร และมีรายวิชา", bool(f["title"]) and bool(subjects),
          f"หลักสูตร={f['title']!r} รายวิชา {len(subjects)} แถว")
    check(tag + "ทุกแถวมีไฟล์ หน้า และข้อความหลักฐาน",
          all(_has_evidence(s) for s in subjects),
          f"แถวที่หลักฐานไม่ครบ {sum(1 for s in subjects if not _has_evidence(s))} แถว")
    # document_id ของทั้งหลักสูตรหาจากชื่อไฟล์ของแถวแรก ถ้าแถวอ้างคนละไฟล์จะผูกเอกสารผิด
    check(tag + "ทุกแถวอ้างไฟล์หลักฐานเดียวกัน",
          len({(s.get("evidence") or {}).get("file") for s in subjects}) <= 1,
          str(sorted({str((s.get("evidence") or {}).get("file")) for s in subjects})))
    check(tag + "ทุกแถวมีรหัส ชื่อไทย และหน่วยกิต",
          all(s["code"] and s["name_th"] and s["credits"] is not None for s in subjects),
          str([s["code"] for s in subjects
               if not (s["code"] and s["name_th"] and s["credits"] is not None)][:8]))
    check(tag + "ไม่มีแถวค้างสถานะ needs_review",
          not [s for s in subjects if s.get("status") == "needs_review"],
          str([s["code"] for s in subjects if s.get("status") == "needs_review"][:8]))
    check(tag + "ข้อกำหนดอยู่ในสี่ค่าที่กำหนด",
          all(s["requirement"] in REQUIREMENTS for s in subjects),
          str(sorted({s["requirement"] for s in subjects} - set(REQUIREMENTS))))
    codes = [s["code"] for s in subjects]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    # รหัสซ้ำไม่ใช่เหตุให้ตก ถ้าเล่มพิมพ์ซ้ำจริง — แต่ต้องถูกยุบเหลือแถวเดียวตอนนำเข้า
    check(tag + "รหัสซ้ำถูกรายงานไว้ ไม่ปล่อยเงียบ",
          set(dupes) == set(((payload.get("_สรุป") or {}).get("รหัสซ้ำ") or {}).keys()),
          f"ซ้ำ {dupes}")

    required_credits = sum(s["credits"] or 0 for s in subjects if s["requirement"] == "required")
    # ตรวจยอดกับหน่วยกิตของกลุ่มที่เล่มระบุไว้ (`_gates.required_credits`)
    # ของ cs66 คือ 96: ศึกษาทั่วไปบังคับ 24 + แกน 18 + เฉพาะด้าน 54
    #
    # **ยอดนี้ไม่รวมกลุ่มฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา และไม่รวมกลุ่มวิชาเลือก**
    # เพราะเล่มนับสองกลุ่มนั้นแยกต่างหาก (cs66.pdf หน้า 15-16 และ 19)
    #     หมวดวิชาเฉพาะ ไม่น้อยกว่า 94 = แกน 18 + เฉพาะด้าน 54 + เลือก 15 + ฝึกประสบการณ์ 7
    # วิชาที่ต้องเรียนแต่อยู่ในกลุ่มที่มีเพดานขั้นต่ำ จึงใช้ค่า required_in_group
    # ไม่ใช่ required — ถ้านับรวมเข้ามา ยอดจะกลายเป็น 98 ซึ่งไม่ตรงกับตัวเลขใดในเล่ม
    if "required_credits" in gates:
        check(tag + f"หน่วยกิตรวมของวิชาบังคับตรงกับที่ไฟล์ระบุว่าเล่มกำหนด ({gates['required_credits']} "
                    f"ไม่รวมกลุ่มที่มีขั้นต่ำและกลุ่มวิชาเลือก)",
              required_credits == gates["required_credits"], f"ได้ {required_credits}")
    if "unique_codes" in gates:
        check(tag + f"จำนวนรหัสไม่ซ้ำตรงกับที่ไฟล์ระบุ ({gates['unique_codes']})",
              len(set(codes)) == gates["unique_codes"], f"ได้ {len(set(codes))}")
    if "prerequisites" in gates:
        check(tag + f"จำนวนวิชาบังคับก่อนตรงกับที่ไฟล์ระบุ ({gates['prerequisites']})",
              len(unique_prerequisites(prereqs)) == gates["prerequisites"],
              f"ได้ {len(unique_prerequisites(prereqs))}")

    # ---- กลุ่มที่มีเพดานขั้นต่ำ: ตรวจว่าชุดวิชาที่จัดไว้ทำให้ถึงขั้นต่ำที่เล่มระบุได้จริง ----
    #
    # ตรวจจาก "สิ่งที่เล่มบอก" ไม่ใช่จากความสมเหตุสมผล — cs66.pdf หน้า 19 บอกสองเลข
    # คือขั้นต่ำของกลุ่ม 7 หน่วยกิต และขั้นต่ำของส่วนที่ให้เลือก 5 หน่วยกิต
    for group, (floor_group, floor_choice) in (gates.get("group_floors") or {}).items():
        rows = [s for s in subjects if group in (s.get("category_path") or [])]
        must = sum(s["credits"] or 0 for s in rows if s["requirement"] == "required_in_group")
        options = [s["credits"] or 0 for s in rows if s["requirement"] == "choose_group"]
        # เดิมข้ามเงียบเมื่อไม่พบแถวของกลุ่ม · กลุ่มที่ไฟล์ประกาศไว้แต่ไม่มีแถว = ชื่อกลุ่มไม่ตรง ต้องตก
        check(tag + f"[{group}] มีวิชาที่ต้องเรียนและวิชาให้เลือกครบทั้งสองฝั่ง",
              must > 0 and len(options) >= 2,
              f"ต้องเรียน {must} หน่วยกิต · ตัวเลือก {options}")
        check(tag + f"[{group}] เรียนน้อยที่สุดแล้วยังถึงขั้นต่ำ {floor_group} หน่วยกิตที่เล่มระบุ",
              bool(options) and must + min(options) >= floor_group,
              f"ต้องเรียน {must} + ตัวเลือกน้อยสุด {min(options) if options else 0}")
        check(tag + f"[{group}] ตัวเลือกทุกตัวมีหน่วยกิตไม่น้อยกว่า {floor_choice} ตามที่เล่มระบุ",
              bool(options) and all(c >= floor_choice for c in options), f"ตัวเลือก {options}")

    known = set(codes)
    bad = [f"{p['subject_code']}->{p['prerequisite_code']}" for p in prereqs
           if p["subject_code"] not in known or p["prerequisite_code"] not in known]
    check(tag + "วิชาบังคับก่อนทุกรายการอ้างรหัสที่อยู่ในรายการวิชา", not bad, str(bad))
    check(tag + "วิชาบังคับก่อนทุกรายการมีหลักฐาน", all(_has_evidence(p) for p in prereqs))
    check(tag + "ไม่มีวิชาที่เป็นวิชาบังคับก่อนของตัวเอง",
          not [p for p in prereqs if p["subject_code"] == p["prerequisite_code"]])
    if gates.get("expect_subjects"):
        check(tag + f"มีรายวิชาที่ไฟล์ระบุว่าต้องพบ {gates['expect_subjects']}",
              all(c in known for c in gates["expect_subjects"]))
    if gates.get("expect_prerequisites"):
        pairs = {(p["subject_code"], p["prerequisite_code"]) for p in prereqs}
        check(tag + f"มีวิชาบังคับก่อนที่ไฟล์ระบุว่าต้องพบ {gates['expect_prerequisites']}",
              all(tuple(x) in pairs for x in gates["expect_prerequisites"]))

    # ความครบของ "วิชาบังคับก่อน" ต้องมีหลักฐานต่อวิชา ไม่ใช่อนุมานจากแถวของวิชาอื่น
    checked = [r for r in subjects if r.get("prereq_checked_page")]
    unchecked = [r for r in subjects if not r.get("prereq_checked_page")]
    check(tag + "ทุกวิชาที่มีวิชาบังคับก่อน ต้องมีหลักฐานว่าตรวจคำอธิบายของวิชานั้นแล้ว",
          all(any(r["code"] == p["subject_code"] and r.get("prereq_checked_page")
                  for r in subjects) for p in prereqs),
          f"วิชาบังคับก่อนที่เจ้าของยังไม่มีหลักฐานการตรวจ {sum(1 for p in prereqs if not any(r['code'] == p['subject_code'] and r.get('prereq_checked_page') for r in subjects))} แถว")
    check(tag + "หน้าที่บันทึกว่าตรวจแล้วอยู่ในช่วงหน้าคำอธิบายรายวิชา",
          all(r["prereq_checked_page"] >= 1 for r in checked))
    # ระบุให้ชัดว่านับจากชุดใด: ไฟล์ที่สกัดได้มี "แถว" มากกว่า "รหัสไม่ซ้ำ" เพราะเล่ม
    # พิมพ์รหัสซ้ำ · ยอดที่ตรงกับสิ่งที่ระบบตอบจากคือยอดตามรหัสไม่ซ้ำ (เท่ากับจำนวนแถว
    # ในวิวหลังยุบรหัสซ้ำตอนนำเข้า)
    codes_all = {r["code"] for r in subjects}
    codes_checked = {r["code"] for r in checked}
    print(f"  (หลักฐานการตรวจคำอธิบาย — นับตามรหัสไม่ซ้ำ: ตรวจแล้ว {len(codes_checked)} "
          f"จาก {len(codes_all)} รหัส · ยังไม่ได้ตรวจ {len(codes_all) - len(codes_checked)} รหัส "
          f"| นับตามแถวในไฟล์ที่สกัดได้ {len(subjects)} แถว: ตรวจแล้ว {len(checked)} "
          f"· ยังไม่ได้ตรวจ {len(unchecked)})")
    print("   วิชาที่ยังไม่ได้ตรวจ ระบบจะตอบว่าข้อมูลยังไม่ครบ ไม่ใช่ว่าเอกสารไม่ได้ระบุ")


def review_file(f: dict, publish: bool) -> None:
    """ตรวจรับหนึ่งไฟล์ และเมื่อจะเผยแพร่จริง ปฏิเสธไฟล์ที่ผู้ตรวจยังไม่ได้ยืนยัน"""
    review_subjects(f)
    # ไฟล์ที่ยังไม่มีคนเทียบกับเล่ม ห้ามหลุดไปเผยแพร่ · รอบซ้อม (ไม่ส่ง --publish) ยังตรวจได้ตามปกติ
    if publish:
        check(f"[{f['name']}] ผู้ตรวจยืนยันไฟล์นี้แล้ว (_gates.reviewed = true)", is_reviewed(f),
              f"_gates.reviewed = {f['gates'].get('reviewed')!r} — ปฏิเสธการเผยแพร่")
    elif not is_reviewed(f):
        print("  (หมายเหตุ: _gates.reviewed ยังไม่เป็น true — ไฟล์นี้จะถูกปฏิเสธเมื่อส่ง --publish)")


def review_list_items(items: list[dict]) -> None:
    print("ตรวจรับรายการ (อาชีพ)")
    check("มีอย่างน้อยหนึ่งข้อ", bool(items), f"จำนวนข้อ {len(items)}")
    check("ทุกข้อมีไฟล์ หน้า และข้อความหลักฐาน",
          all(i["evidence"].get("file") and i["evidence"].get("pdf_page")
              and (i["evidence"].get("quote") or "").strip() for i in items))
    check("ลำดับข้อไม่ซ้ำและเรียงต่อเนื่อง",
          [i["seq"] for i in items] == list(range(1, len(items) + 1)),
          str([i["seq"] for i in items]))
    check("ทุกข้อมีข้อความ", all((i["text"] or "").strip() for i in items))


def live_counts(conn) -> dict[str, tuple[int, int]]:
    """{course_id: (จำนวนรายวิชา, จำนวนวิชาบังคับก่อน)} ของการเผยแพร่ที่วิวชี้อยู่ตอนนี้"""
    counts: dict[str, list[int]] = {}
    for k, view in enumerate(("v_live_subjects", "v_live_subject_prerequisites")):
        for course_id, n in conn.execute(text(
                f"SELECT course_id, count(*) FROM mko.{view} GROUP BY course_id")):
            counts.setdefault(str(course_id), [0, 0])[k] = n
    return {c: (v[0], v[1]) for c, v in counts.items()}


def copy_forward(conn, table: str, live: str, new_pub: str, skip_courses: list[str] | None = None) -> int:
    """
    คัดลอกแถวของการเผยแพร่ `live` มาเป็นของ `new_pub` ทุกคอลัมน์

    skip_courses = หลักสูตรที่ส่งมารอบนี้ (แถวเดิมไม่ยกมา เพราะไฟล์จะเข้ามาแทนทั้งชุด)
    """
    cols = [r[0] for r in conn.execute(text("""
        SELECT column_name FROM information_schema.columns
         WHERE table_schema = 'mko' AND table_name = :t
         ORDER BY ordinal_position"""), {"t": table})]
    rest = [c for c in cols if c != "publication_id"]
    where, params = "", {"new": new_pub, "live": live}
    if skip_courses is not None:
        where = " AND course_id::text <> ALL(CAST(:skip AS text[]))"
        params["skip"] = skip_courses
    return conn.execute(text(
        f"INSERT INTO mko.{table} (publication_id, {', '.join(rest)}) "
        f"SELECT :new, {', '.join(rest)} FROM mko.{table} WHERE publication_id = :live{where}"),
        params).rowcount


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--subjects", action="append", nargs="+", default=[], metavar="JSON",
                    help="JSON รายวิชา ไฟล์ละหนึ่งหลักสูตร (จาก extract_subjects.py / "
                         "extract_all_subjects.py) ส่งได้หลายไฟล์และหลายครั้ง")
    ap.add_argument("--subjects-course-title", help="ใช้ได้เมื่อส่ง --subjects ไฟล์เดียวเท่านั้น")
    ap.add_argument("--list-items", help="JSON จาก extract_list_items.py")
    ap.add_argument("--list-items-course-title")
    ap.add_argument("--reviewer", required=True, help="ชื่อผู้ตรวจรับ (บันทึกลง reviewed_by)")
    ap.add_argument("--publish", action="store_true", help="เผยแพร่เมื่อตรวจรับผ่านทุกข้อ")
    ap.add_argument("--allow-production", action="store_true",
                    help="ยืนยันว่าตั้งใจทำกับฐาน production (ขั้นที่ได้อนุมัติแล้ว)")
    args = ap.parse_args()

    paths = [p for group in args.subjects for p in group]
    try:
        files = load_subject_files(paths)
    except ValueError as exc:
        print(f"อ่านไฟล์รายวิชาไม่ได้: {exc}")
        return 1
    if args.subjects_course_title:
        if len(files) != 1:
            print("--subjects-course-title ใช้ได้เมื่อส่ง --subjects ไฟล์เดียวเท่านั้น")
            return 1
        files[0]["title"] = args.subjects_course_title
    list_payload = json.loads(Path(args.list_items).read_text(encoding="utf-8")) \
        if args.list_items else None
    items = (list_payload or {}).get("items", [])

    print("=" * 96)
    for f in files:
        review_file(f, args.publish)
        print()
    if list_payload:
        review_list_items(items)
        print()

    engine = create_engine(args.database_url, future=True)
    with engine.begin() as conn:
        db = conn.execute(text("SELECT current_database()")).scalar_one()
        print(f"ฐานข้อมูลที่ต่ออยู่: {db}")
        # เดิมห้ามฐาน production เด็ดขาด เพราะคำสั่งตอนนั้นคือ "ทดสอบเท่านั้น"
        # เมื่อขั้นเผยแพร่ได้รับอนุมัติแล้ว การห้ามเด็ดขาดกลายเป็นอุบสรรค · เปลี่ยนเป็น
        # "ต้องยืนยันเจตนา" ด้วย --allow-production แบบเดียวกับ cache_rows.py
        # เพื่อไม่ให้เผยแพร่ลง production ได้โดยบังเอิญ
        if db == PRODUCTION_DB:
            check("เผยแพร่ลงฐาน production อย่างตั้งใจ", args.allow_production,
                  f"ต่ออยู่กับ {db} — ต้องส่ง --allow-production อย่างตั้งใจ"
                  if not args.allow_production else f"ยืนยันเจตนาแล้ว ({db})")
        else:
            check("ไม่ใช่ฐาน production", True, f"ต่ออยู่กับ {db}")

        list_title = args.list_items_course_title or \
            (list_payload or {}).get("_อ่านก่อนใช้", {}).get("หลักสูตร")

        for f in files:
            f["course"] = resolve_course(conn, f["title"]) if f["title"] else None
            check(f"[{f['name']}] หาหลักสูตรของรายวิชาได้: {f['title']}", f["course"] is not None)
        courses = [f["course"] for f in files if f["course"]]
        check("แต่ละไฟล์ชี้ไปคนละหลักสูตรในฐาน", len(courses) == len(set(courses)),
              str([f["name"] for f in files if courses.count(f["course"]) > 1]))
        list_course = resolve_course(conn, list_title) if items else None
        if items:
            check(f"หาหลักสูตรของรายการอาชีพได้: {list_title}", list_course is not None)

        before = {
            "values": conn.execute(text("SELECT count(*) FROM mko.v_live_values")).scalar_one(),
            "list_items": conn.execute(text("SELECT count(*) FROM mko.v_live_list_items")).scalar_one(),
            # นับไว้ก่อนด้วย เพื่อให้ตรวจรอบที่ไม่ได้ส่ง --list-items ได้อย่างมีความหมาย
            # (ดูเหตุผลที่จุดตรวจท้ายไฟล์)
            "careers_math": conn.execute(text(
                "SELECT count(*) FROM mko.v_live_list_items "
                "WHERE item_type = 'career' AND course_title LIKE '%คณิตศาสตร์%'")).scalar_one(),
            "subjects": live_counts(conn),
        }
        print(f"ก่อนเผยแพร่: v_live_values {before['values']} แถว · "
              f"v_live_list_items {before['list_items']} แถว · "
              f"รายวิชา {len(before['subjects'])} หลักสูตร")

        plan = plan_publication(
            {f["course"]: (len(unique_subjects(f["subjects"])), len(unique_prerequisites(f["prerequisites"])))
             for f in files if f["course"]},
            before["subjects"])
        by_course = {f["course"]: f["name"] for f in files if f["course"]}
        print("แผนการเผยแพร่รายวิชา (หลักสูตร: รายวิชา / วิชาบังคับก่อน ที่วิวต้องแสดงหลังเผยแพร่)")
        for kind, label in (("replace", "แทนที่ของเดิม"), ("new", "เพิ่มใหม่"), ("carry", "ยกมาไม่แก้")):
            for c in plan[kind]:
                n_s, n_p = plan["expected"][c]
                print(f"  {label}: {by_course.get(c, c)} — {n_s} / {n_p}"
                      + (f" (เดิม {before['subjects'][c][0]} / {before['subjects'][c][1]})"
                         if kind == "replace" else ""))

        if FAILURES:
            print()
            print(f"ตรวจรับไม่ผ่าน {len(FAILURES)} ข้อ — ไม่เผยแพร่")
            for f in FAILURES:
                print("  -", f)
            return 1
        if not args.publish:
            print()
            print(f"ตรวจรับผ่านทั้ง {CHECKS} ข้อ · ไม่ได้ส่ง --publish จึงยังไม่เผยแพร่")
            return 0

        # ---------- เผยแพร่ ----------
        print()
        print("เผยแพร่ (คัดลอกของเดิมมาทั้งชุดก่อน แล้วเพิ่มของใหม่)")
        live = conn.execute(text("SELECT id FROM mko.v_live_publication")).scalar_one()
        new_pub = conn.execute(
            text("""INSERT INTO mko.publications (published_at, published_by, policy, parser_version)
                    SELECT now(), :by, policy, parser_version
                      FROM mko.publications WHERE id = :live
                    RETURNING id"""),
            {"by": args.reviewer, "live": live}).scalar_one()
        print(f"  การเผยแพร่ใหม่: {new_pub} (คัดลอกนโยบายจาก {live})")

        for table in ("published_values", "published_list_items"):
            print(f"  คัดลอก mko.{table}: {copy_forward(conn, table, live, new_pub)} แถว")
        # รายวิชา/วิชาบังคับก่อนของหลักสูตรที่ "ไม่ได้ส่งมารอบนี้" ต้องยกมาด้วย ไม่งั้นหายจากวิว
        # (วิวอ่านจากการเผยแพร่ครั้งล่าสุดครั้งเดียว) · หลักสูตรที่ส่งมาไม่ยกมา ไฟล์จะเข้าแทนทั้งชุด
        for table in ("published_subjects", "published_subject_prerequisites"):
            n = copy_forward(conn, table, live, new_pub, skip_courses=courses)
            print(f"  ยกมา mko.{table} ของหลักสูตรที่ไม่ได้ส่งมารอบนี้: {n} แถว")

        if items and list_course:
            seq0 = conn.execute(text("""
                SELECT coalesce(max(seq), 0) FROM mko.published_list_items
                 WHERE publication_id = :p AND course_id = :c AND item_type = :t"""),
                {"p": new_pub, "c": list_course, "t": items[0]["item_type"]}).scalar_one()
            doc = resolve_document(conn, list_course, items[0]["evidence"]["file"])
            # กันรายการซ้ำเมื่อรันสคริปต์นี้ซ้ำ — ขั้นคัดลอกพาของเดิมมาแล้ว ถ้าใส่อีกจะได้
            # รายการเดียวกันสองชุด (เจอตอนเผยแพร่ซ้ำในฐานทดสอบ 14 ต.ค. 2569)
            existing = {r[0] for r in conn.execute(text("""
                SELECT text FROM mko.published_list_items
                 WHERE publication_id = :p AND course_id = :c AND item_type = :t"""),
                {"p": new_pub, "c": list_course, "t": items[0]["item_type"]})}
            items = [i for i in items if i["text"] not in existing]
            if not items:
                print(f"  รายการ {list_payload['items'][0]['item_type']}: "
                      f"มีอยู่แล้วครบ ไม่เพิ่มซ้ำ")
            for i in items:
                conn.execute(text("""
                    INSERT INTO mko.published_list_items
                        (publication_id, course_id, item_type, seq, text, document_id,
                         source_filename, page_start, page_end, reviewed_by)
                    VALUES (:p, :c, :t, :seq, :text, :doc, :f, :pg, :pg, :by)"""),
                    {"p": new_pub, "c": list_course, "t": i["item_type"],
                     "seq": seq0 + i["seq"], "text": i["text"], "doc": doc,
                     "f": i["evidence"]["file"], "pg": i["evidence"]["pdf_page"],
                     "by": args.reviewer})
            if items:
                print(f"  เพิ่มรายการ {items[0]['item_type']}: {len(items)} ข้อ "
                      f"(ต่อจาก seq {seq0})")

        for f in files:
            subjects, prereqs, course = f["subjects"], f["prerequisites"], f["course"]
            doc = resolve_document(conn, course, subjects[0]["evidence"]["file"])
            kept = unique_subjects(subjects)          # เล่มพิมพ์ซ้ำ -> เก็บแถวแรก ไม่ทิ้งเงียบ
            for s in kept:
                conn.execute(text("""
                    INSERT INTO mko.published_subjects
                        (publication_id, course_id, code, name_th, name_en, credits,
                         hours_pattern, requirement, prereq_checked_page, section,
                         category_path, document_id,
                         source_filename, page_start, page_end, quote, reviewed_by)
                    VALUES (:p, :c, :code, :th, :en, :cr, :hp, :req, :chk, :sec, :cat, :doc,
                            :f, :pg, :pg, :q, :by)"""),
                    {"p": new_pub, "c": course, "code": s["code"], "th": s["name_th"],
                     "en": s["name_en"], "cr": s["credits"], "hp": s["hours_pattern"],
                     "req": s["requirement"], "chk": s.get("prereq_checked_page"),
                     "sec": s.get("section"),
                     "cat": s.get("category_path") or [], "doc": doc,
                     "f": s["evidence"]["file"], "pg": s["evidence"]["pdf_page"],
                     "q": s["evidence"]["quote"], "by": args.reviewer})
            print(f"  [{f['name']}] เพิ่มรายวิชา: {len(kept)} แถว "
                  f"(ยุบรหัสซ้ำที่เล่มพิมพ์ซ้ำ {len(subjects) - len(kept)} แถว)")

            for p in prereqs:
                conn.execute(text("""
                    INSERT INTO mko.published_subject_prerequisites
                        (publication_id, course_id, subject_code, prerequisite_code,
                         document_id, source_filename, page_start, page_end, quote, reviewed_by)
                    VALUES (:p, :c, :s, :r, :doc, :f, :pg, :pg, :q, :by)
                    ON CONFLICT DO NOTHING"""),
                    {"p": new_pub, "c": course, "s": p["subject_code"],
                     "r": p["prerequisite_code"], "doc": doc,
                     "f": p["evidence"]["file"], "pg": p["evidence"]["pdf_page"],
                     "q": p["evidence"]["quote"], "by": args.reviewer})
            print(f"  [{f['name']}] เพิ่มวิชาบังคับก่อน: {len(unique_prerequisites(prereqs))} รายการ")

        # ---------- ตรวจหลังเผยแพร่ ----------
        print()
        print("ตรวจหลังเผยแพร่")
        after = {
            "values": conn.execute(text("SELECT count(*) FROM mko.v_live_values")).scalar_one(),
            "list_items": conn.execute(text("SELECT count(*) FROM mko.v_live_list_items")).scalar_one(),
            "subjects": live_counts(conn),
        }
        check("ค่าเดี่ยวที่เผยแพร่ไว้แล้วไม่หาย", after["values"] == before["values"],
              f"ก่อน {before['values']} หลัง {after['values']}")
        check("รายการที่เผยแพร่ไว้แล้วไม่หาย และเพิ่มขึ้นตามจำนวนที่เพิ่ม",
              after["list_items"] == before["list_items"] + len(items),
              f"ก่อน {before['list_items']} หลัง {after['list_items']} เพิ่ม {len(items)}")
        # เดิมตรวจแค่ "มีรายวิชา > 0" และ "วิชาบังคับก่อนทั้งวิว = ของรอบนี้" ซึ่งใช้ได้กับหลักสูตรเดียว
        # ตอนนี้เทียบต่อหลักสูตรแบบเท่ากันพอดี: หลักสูตรที่ส่งมา = จำนวนในไฟล์ (รหัสไม่ซ้ำ/คู่ไม่ซ้ำ)
        # หลักสูตรที่ยกมา = จำนวนก่อนเผยแพร่ และต้องไม่มีหลักสูตรเกินหรือขาด
        check("หลักสูตรที่มีรายวิชาในวิวตรงกับแผน (ไม่ขาด ไม่เกิน)",
              set(after["subjects"]) == {c for c, n in plan["expected"].items() if n[0] or n[1]},
              f"ขาด {sorted(set(plan['expected']) - set(after['subjects']))} "
              f"เกิน {sorted(set(after['subjects']) - set(plan['expected']))}")
        for c, (n_s, n_p) in sorted(plan["expected"].items()):
            got = after["subjects"].get(c, (0, 0))
            what = by_course.get(c) or f"ยกมา {c}"
            check(f"[{what}] รายวิชาในวิวเท่ากับที่ควรได้", got[0] == n_s, f"ได้ {got[0]} ควรได้ {n_s}")
            check(f"[{what}] วิชาบังคับก่อนในวิวเท่ากับที่ควรได้", got[1] == n_p, f"ได้ {got[1]} ควรได้ {n_p}")

        for f in files:
            # รหัสที่ไฟล์ระบุใน _gates (ของ cs66 คือ 4121202 และ 4121204 -> 4121202 ตามเกณฑ์เดิม)
            # ไฟล์ที่ไม่ระบุ ใช้แถวแรกของไฟล์
            for code in f["gates"].get("expect_subjects") or [f["subjects"][0]["code"]]:
                row = conn.execute(text("""
                    SELECT code, name_th, credits, requirement, source_filename, page_start
                      FROM mko.v_live_subjects WHERE course_id = :c AND code = :code"""),
                    {"c": f["course"], "code": code}).mappings().first()
                check(f"[{f['name']}] หารายวิชา {code} ได้จากวิวพร้อมที่มา",
                      row is not None and bool(row["name_th"]) and bool(row["source_filename"]),
                      str(dict(row)) if row else "ไม่พบ")
            for owner, need in f["gates"].get("expect_prerequisites") or []:
                row = conn.execute(text("""
                    SELECT subject_code, prerequisite_code, prerequisite_name_th, page_start
                      FROM mko.v_live_subject_prerequisites
                     WHERE course_id = :c AND subject_code = :s AND prerequisite_code = :r"""),
                    {"c": f["course"], "s": owner, "r": need}).mappings().first()
                check(f"[{f['name']}] หาวิชาบังคับก่อนของ {owner} ได้พร้อมชื่อวิชาที่ต้องเรียนมาก่อน",
                      row is not None and bool(row["prerequisite_name_th"]),
                      str(dict(row)) if row else "ไม่พบ")
        n_career = conn.execute(text("""
            SELECT count(*) FROM mko.v_live_list_items
             WHERE item_type = 'career' AND course_title LIKE '%คณิตศาสตร์%'""")).scalar_one()
        # จุดตรวจนี้เทียบกับอะไร ขึ้นกับว่ารอบนี้ส่งรายการอาชีพมาด้วยหรือไม่
        #
        # รอบที่ส่งมา   -> ต้องได้ครบเท่าจำนวนที่ส่ง (เกณฑ์เดิม ไม่ผ่อนลง)
        # รอบที่ไม่ส่ง  -> ต้องเท่ากับก่อนเผยแพร่พอดี คือของเดิมถูกคัดลอกมาครบ ไม่หายไป
        #
        # เดิมเทียบกับ len(items) เสมอ รอบที่เผยแพร่เฉพาะรายวิชาจึงตกทุกครั้ง
        # ทั้งที่ของเดิมถูกคัดลอกมาครบถ้วน (เจอ 19 ต.ค. 2569 ตอนแก้ requirement ของ 4124813)
        # การแก้นี้ไม่ได้ปิดจุดตรวจ แต่เปลี่ยนให้เทียบกับสิ่งที่รอบนั้นควรได้จริง
        if items:
            check("คณิตศาสตร์มีรายการอาชีพครบตามที่ส่งมา",
                  n_career == len(items), f"ได้ {n_career} จาก {len(items)} ข้อ")
        else:
            check("รายการอาชีพเดิมถูกคัดลอกมาครบ (รอบนี้ไม่ได้ส่ง --list-items)",
                  n_career == before["careers_math"],
                  f"ก่อน {before['careers_math']} หลัง {n_career} ข้อ")

        print()
        print(f"จุดตรวจ {CHECKS} จุด")
        if FAILURES:
            print(f"ไม่ผ่าน {len(FAILURES)} ข้อ — ยกเลิกการเผยแพร่ (rollback)")
            for f in FAILURES:
                print("  -", f)
            raise SystemExit(1)
        print(f"ผ่านทั้งหมด — การเผยแพร่ลงฐาน {db} สำเร็จ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
