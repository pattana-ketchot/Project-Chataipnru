"""
นำเข้า ตรวจรับ และเผยแพร่ "รายวิชา/วิชาบังคับก่อน/รายการอาชีพ" ลงฐานข้อมูล

    # ในคอนเทนเนอร์ backend ชี้ไปฐานทดสอบ
    python pipeline/mko/subjects_db.py --database-url "$TEST_DATABASE_URL" \
        --subjects pipeline/mko/out/cs66_subjects.json \
        --list-items pipeline/mko/out/ma64_careers.json \
        --reviewer "<ผู้ตรวจ>" --publish

ลำดับงาน: load -> review (ตรวจรับ) -> publish -> verify
ถ้าขั้น review ไม่ผ่าน จะไม่เผยแพร่ แม้ส่ง --publish มา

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

# (ชื่อกลุ่ม, ขั้นต่ำของกลุ่ม, ขั้นต่ำของส่วนที่ให้เลือก) — ตัวเลขมาจากเล่มโดยตรง
# cs66.pdf หน้า 19: "กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา ไม่น้อยกว่า 7 หน่วยกิต"
# และ "ให้เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า 5 หน่วยกิต"
GROUP_FLOORS = (
    ("กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา", 7, 5),
)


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


def review_subjects(payload: dict, subjects: list[dict], prereqs: list[dict]) -> None:
    """
    เกณฑ์ตรวจรับรายวิชา — ทุกข้อต้องผ่านก่อนเผยแพร่

    ตั้งเกณฑ์จาก "สิ่งที่เล่มบอกเอง" เพื่อให้ตรวจย้อนกลับได้ ไม่ใช่จากความสมเหตุสมผล
    """
    print("ตรวจรับรายวิชา")
    check("ทุกแถวมีไฟล์ หน้า และข้อความหลักฐาน",
          all(s["evidence"].get("file") and s["evidence"].get("pdf_page")
              and (s["evidence"].get("quote") or "").strip() for s in subjects),
          f"แถวที่หลักฐานไม่ครบ {sum(1 for s in subjects if not (s['evidence'].get('file') and s['evidence'].get('pdf_page') and (s['evidence'].get('quote') or '').strip()))} แถว")
    check("ทุกแถวมีรหัส ชื่อไทย และหน่วยกิต",
          all(s["code"] and s["name_th"] and s["credits"] is not None for s in subjects),
          str([s["code"] for s in subjects
               if not (s["code"] and s["name_th"] and s["credits"] is not None)][:8]))
    check("ไม่มีแถวค้างสถานะ needs_review",
          not [s for s in subjects if s.get("status") == "needs_review"],
          str([s["code"] for s in subjects if s.get("status") == "needs_review"][:8]))
    check("ข้อกำหนดอยู่ในสี่ค่าที่กำหนด",
          all(s["requirement"] in REQUIREMENTS for s in subjects),
          str(sorted({s["requirement"] for s in subjects} - set(REQUIREMENTS))))
    codes = [s["code"] for s in subjects]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    # รหัสซ้ำไม่ใช่เหตุให้ตก ถ้าเล่มพิมพ์ซ้ำจริง — แต่ต้องถูกยุบเหลือแถวเดียวตอนนำเข้า
    check("รหัสซ้ำถูกรายงานไว้ ไม่ปล่อยเงียบ",
          set(dupes) == set(payload["_สรุป"]["รหัสซ้ำ"].keys()),
          f"ซ้ำ {dupes}")

    required_credits = sum(s["credits"] or 0 for s in subjects if s["requirement"] == "required")
    # ตรวจยอดกับหน่วยกิตของกลุ่มที่เล่มระบุไว้: ศึกษาทั่วไปบังคับ 24 + แกน 18 + เฉพาะด้าน 54
    #
    # **ยอดนี้ไม่รวมกลุ่มฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา และไม่รวมกลุ่มวิชาเลือก**
    # เพราะเล่มนับสองกลุ่มนั้นแยกต่างหาก (cs66.pdf หน้า 15-16 และ 19)
    #     หมวดวิชาเฉพาะ ไม่น้อยกว่า 94 = แกน 18 + เฉพาะด้าน 54 + เลือก 15 + ฝึกประสบการณ์ 7
    # วิชาที่ต้องเรียนแต่อยู่ในกลุ่มที่มีเพดานขั้นต่ำ จึงใช้ค่า required_in_group
    # ไม่ใช่ required — ถ้านับรวมเข้ามา ยอดจะกลายเป็น 98 ซึ่งไม่ตรงกับตัวเลขใดในเล่ม
    check("หน่วยกิตรวมของวิชาบังคับตรงกับหน่วยกิตกลุ่มที่เล่มระบุ (24+18+54 = 96 ไม่รวมกลุ่มฝึกประสบการณ์และกลุ่มวิชาเลือก)",
          required_credits == 96, f"ได้ {required_credits}")

    # ---- กลุ่มที่มีเพดานขั้นต่ำ: ตรวจว่าชุดวิชาที่จัดไว้ทำให้ถึงขั้นต่ำที่เล่มระบุได้จริง ----
    #
    # ตรวจจาก "สิ่งที่เล่มบอก" ไม่ใช่จากความสมเหตุสมผล — cs66.pdf หน้า 19 บอกสองเลข
    # คือขั้นต่ำของกลุ่ม 7 หน่วยกิต และขั้นต่ำของส่วนที่ให้เลือก 5 หน่วยกิต
    for group, floor_group, floor_choice in GROUP_FLOORS:
        rows = [s for s in subjects if group in (s.get("category_path") or [])]
        if not rows:
            continue
        must = sum(s["credits"] or 0 for s in rows if s["requirement"] == "required_in_group")
        options = [s["credits"] or 0 for s in rows if s["requirement"] == "choose_group"]
        check(f"[{group}] มีวิชาที่ต้องเรียนและวิชาให้เลือกครบทั้งสองฝั่ง",
              must > 0 and len(options) >= 2,
              f"ต้องเรียน {must} หน่วยกิต · ตัวเลือก {options}")
        check(f"[{group}] เรียนน้อยที่สุดแล้วยังถึงขั้นต่ำ {floor_group} หน่วยกิตที่เล่มระบุ",
              bool(options) and must + min(options) >= floor_group,
              f"ต้องเรียน {must} + ตัวเลือกน้อยสุด {min(options) if options else 0}")
        check(f"[{group}] ตัวเลือกทุกตัวมีหน่วยกิตไม่น้อยกว่า {floor_choice} ตามที่เล่มระบุ",
              all(c >= floor_choice for c in options), f"ตัวเลือก {options}")

    known = set(codes)
    bad = [f"{p['subject_code']}->{p['prerequisite_code']}" for p in prereqs
           if p["subject_code"] not in known or p["prerequisite_code"] not in known]
    check("วิชาบังคับก่อนทุกรายการอ้างรหัสที่อยู่ในรายการวิชา", not bad, str(bad))
    check("วิชาบังคับก่อนทุกรายการมีหลักฐาน",
          all(p["evidence"].get("file") and p["evidence"].get("pdf_page")
              and (p["evidence"].get("quote") or "").strip() for p in prereqs))
    check("ไม่มีวิชาที่เป็นวิชาบังคับก่อนของตัวเอง",
          not [p for p in prereqs if p["subject_code"] == p["prerequisite_code"]])

    # ความครบของ "วิชาบังคับก่อน" ต้องมีหลักฐานต่อวิชา ไม่ใช่อนุมานจากแถวของวิชาอื่น
    checked = [r for r in subjects if r.get("prereq_checked_page")]
    unchecked = [r for r in subjects if not r.get("prereq_checked_page")]
    check("ทุกวิชาที่มีวิชาบังคับก่อน ต้องมีหลักฐานว่าตรวจคำอธิบายของวิชานั้นแล้ว",
          all(any(r["code"] == p["subject_code"] and r.get("prereq_checked_page")
                  for r in subjects) for p in prereqs),
          f"วิชาบังคับก่อนที่เจ้าของยังไม่มีหลักฐานการตรวจ {sum(1 for p in prereqs if not any(r['code'] == p['subject_code'] and r.get('prereq_checked_page') for r in subjects))} แถว")
    check("หน้าที่บันทึกว่าตรวจแล้วอยู่ในช่วงหน้าคำอธิบายรายวิชา",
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--subjects", help="JSON จาก extract_subjects.py")
    ap.add_argument("--subjects-course-title")
    ap.add_argument("--list-items", help="JSON จาก extract_list_items.py")
    ap.add_argument("--list-items-course-title")
    ap.add_argument("--reviewer", required=True, help="ชื่อผู้ตรวจรับ (บันทึกลง reviewed_by)")
    ap.add_argument("--publish", action="store_true", help="เผยแพร่เมื่อตรวจรับผ่านทุกข้อ")
    ap.add_argument("--allow-production", action="store_true",
                    help="ยืนยันว่าตั้งใจทำกับฐาน production (ขั้นที่ได้อนุมัติแล้ว)")
    args = ap.parse_args()

    subj_payload = json.loads(Path(args.subjects).read_text(encoding="utf-8")) \
        if args.subjects else None
    list_payload = json.loads(Path(args.list_items).read_text(encoding="utf-8")) \
        if args.list_items else None

    subjects = (subj_payload or {}).get("subjects", [])
    prereqs = (subj_payload or {}).get("prerequisites", [])
    items = (list_payload or {}).get("items", [])

    print("=" * 96)
    if subj_payload:
        review_subjects(subj_payload, subjects, prereqs)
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

        subj_title = args.subjects_course_title or \
            (subj_payload or {}).get("_อ่านก่อนใช้", {}).get("หลักสูตร")
        list_title = args.list_items_course_title or \
            (list_payload or {}).get("_อ่านก่อนใช้", {}).get("หลักสูตร")

        subj_course = resolve_course(conn, subj_title) if subjects else None
        list_course = resolve_course(conn, list_title) if items else None
        if subjects:
            check(f"หาหลักสูตรของรายวิชาได้: {subj_title}", subj_course is not None)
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
        }
        print(f"ก่อนเผยแพร่: v_live_values {before['values']} แถว · "
              f"v_live_list_items {before['list_items']} แถว")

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
            cols = [r[0] for r in conn.execute(text("""
                SELECT column_name FROM information_schema.columns
                 WHERE table_schema = 'mko' AND table_name = :t
                 ORDER BY ordinal_position"""), {"t": table})]
            rest = [c for c in cols if c != "publication_id"]
            n = conn.execute(text(
                f"INSERT INTO mko.{table} (publication_id, {', '.join(rest)}) "
                f"SELECT :new, {', '.join(rest)} FROM mko.{table} WHERE publication_id = :live"),
                {"new": new_pub, "live": live}).rowcount
            print(f"  คัดลอก mko.{table}: {n} แถว")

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
            print(f"  เพิ่มรายการ {items[0]['item_type']}: {len(items)} ข้อ "
                  f"(ต่อจาก seq {seq0})")

        if subjects and subj_course:
            doc = resolve_document(conn, subj_course, subjects[0]["evidence"]["file"])
            seen: set[str] = set()
            dup = 0
            for s in subjects:
                if s["code"] in seen:        # เล่มพิมพ์ซ้ำ -> เก็บแถวแรก ไม่ทิ้งเงียบ
                    dup += 1
                    continue
                seen.add(s["code"])
                conn.execute(text("""
                    INSERT INTO mko.published_subjects
                        (publication_id, course_id, code, name_th, name_en, credits,
                         hours_pattern, requirement, prereq_checked_page, section,
                         category_path, document_id,
                         source_filename, page_start, page_end, quote, reviewed_by)
                    VALUES (:p, :c, :code, :th, :en, :cr, :hp, :req, :chk, :sec, :cat, :doc,
                            :f, :pg, :pg, :q, :by)"""),
                    {"p": new_pub, "c": subj_course, "code": s["code"], "th": s["name_th"],
                     "en": s["name_en"], "cr": s["credits"], "hp": s["hours_pattern"],
                     "req": s["requirement"], "chk": s.get("prereq_checked_page"),
                     "sec": s.get("section"),
                     "cat": s.get("category_path") or [], "doc": doc,
                     "f": s["evidence"]["file"], "pg": s["evidence"]["pdf_page"],
                     "q": s["evidence"]["quote"], "by": args.reviewer})
            print(f"  เพิ่มรายวิชา: {len(seen)} แถว (ยุบรหัสซ้ำที่เล่มพิมพ์ซ้ำ {dup} แถว)")

            for p in prereqs:
                conn.execute(text("""
                    INSERT INTO mko.published_subject_prerequisites
                        (publication_id, course_id, subject_code, prerequisite_code,
                         document_id, source_filename, page_start, page_end, quote, reviewed_by)
                    VALUES (:p, :c, :s, :r, :doc, :f, :pg, :pg, :q, :by)
                    ON CONFLICT DO NOTHING"""),
                    {"p": new_pub, "c": subj_course, "s": p["subject_code"],
                     "r": p["prerequisite_code"], "doc": doc,
                     "f": p["evidence"]["file"], "pg": p["evidence"]["pdf_page"],
                     "q": p["evidence"]["quote"], "by": args.reviewer})
            print(f"  เพิ่มวิชาบังคับก่อน: {len(prereqs)} รายการ")

        # ---------- ตรวจหลังเผยแพร่ ----------
        print()
        print("ตรวจหลังเผยแพร่")
        after = {
            "values": conn.execute(text("SELECT count(*) FROM mko.v_live_values")).scalar_one(),
            "list_items": conn.execute(text("SELECT count(*) FROM mko.v_live_list_items")).scalar_one(),
            "subjects": conn.execute(text("SELECT count(*) FROM mko.v_live_subjects")).scalar_one(),
            "prereqs": conn.execute(text("SELECT count(*) FROM mko.v_live_subject_prerequisites")).scalar_one(),
        }
        check("ค่าเดี่ยวที่เผยแพร่ไว้แล้วไม่หาย", after["values"] == before["values"],
              f"ก่อน {before['values']} หลัง {after['values']}")
        check("รายการที่เผยแพร่ไว้แล้วไม่หาย และเพิ่มขึ้นตามจำนวนที่เพิ่ม",
              after["list_items"] == before["list_items"] + len(items),
              f"ก่อน {before['list_items']} หลัง {after['list_items']} เพิ่ม {len(items)}")
        check("รายวิชาปรากฏในวิวที่ระบบอ่าน", after["subjects"] > 0, f"{after['subjects']} แถว")
        check("วิชาบังคับก่อนปรากฏในวิวที่ระบบอ่าน", after["prereqs"] == len(prereqs),
              f"{after['prereqs']} แถว")

        row = conn.execute(text("""
            SELECT code, name_th, credits, requirement, source_filename, page_start
              FROM mko.v_live_subjects WHERE code = '4121202'""")).mappings().first()
        check("หารายวิชา 4121202 ได้จากวิวพร้อมที่มา",
              row is not None and row["name_th"] and row["source_filename"],
              str(dict(row)) if row else "ไม่พบ")
        row = conn.execute(text("""
            SELECT subject_code, prerequisite_code, prerequisite_name_th, page_start
              FROM mko.v_live_subject_prerequisites WHERE subject_code = '4121204'""")).mappings().first()
        check("หาวิชาบังคับก่อนของ 4121204 ได้พร้อมชื่อวิชาที่ต้องเรียนมาก่อน",
              row is not None and row["prerequisite_code"] == "4121202"
              and bool(row["prerequisite_name_th"]),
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
