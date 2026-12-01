"""
ตรวจว่าการเผยแพร่ครั้งใหม่ "รักษาเนื้อหาเดิมครบ" ไม่ใช่แค่จำนวนแถวเท่ากัน

    python pipeline/mko/verify_publish_content.py --database-url "$TEST_DATABASE_URL" \
        --subjects pipeline/mko/published-data/cs66_subjects.json \
        --subjects pipeline/mko/published-data/cs61_subjects.json

ทำไมนับแถวไม่พอ
--------------
ขั้นเผยแพร่คัดลอกแถวของการเผยแพร่ก่อนหน้ามาทั้งชุดแล้วเพิ่มของใหม่ · ถ้าคัดลอกผิดคอลัมน์
สลับค่า หรือทำ quote/เลขหน้าหาย จำนวนแถวยังเท่าเดิมทุกแถว แต่คำตอบที่ผู้ใช้ได้จะเปลี่ยน
โดยไม่มีสัญญาณเตือน · ชุดนี้จึงเทียบ **ทุกค่าในทุกแถว** ของสองการเผยแพร่ล่าสุด

เทียบอะไร
    published_values      ต้องเหมือนกันทุกแถวทุกคอลัมน์ (ไม่ควรมีค่าเดี่ยวเพิ่มรอบนี้)
    published_list_items  ชุดเดิมต้องอยู่ครบไม่เปลี่ยนค่า และส่วนที่เพิ่มต้องเป็นรายการ
                          ที่ตั้งใจเพิ่มเท่านั้น
    รายวิชา/วิชาบังคับก่อน ตรวจ "ต่อหลักสูตร" (การเผยแพร่หนึ่งครั้งมีได้หลายหลักสูตร)
                          --subjects = ไฟล์ที่ส่งเข้า subjects_db.py รอบนั้น (ส่งซ้ำได้) ถ้าให้มา
                          หลักสูตรในไฟล์ต้องมีจำนวนแถว/ยอดบังคับตรงไฟล์ และหลักสูตรที่ไม่อยู่ในไฟล์
                          (ยกมาจากการเผยแพร่ก่อนหน้า) ต้องเหมือนเดิมทุกแถวทุกคอลัมน์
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


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    print(("  [ผ่าน] " if ok else "  [ไม่ผ่าน] ") + label + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(f"{label} — {detail}")


VALUE_COLS = ["course_id", "field_key", "value_text", "value_int",
              "document_id", "source_filename", "page_start", "page_end", "quote", "reviewed_by"]
ITEM_COLS = ["course_id", "item_type", "seq", "text",
             "document_id", "source_filename", "page_start", "page_end", "reviewed_by"]
SUBJECT_COLS = ["course_id", "code", "name_th", "name_en", "credits", "hours_pattern", "requirement",
                "prereq_checked_page", "section", "category_path", "document_id", "source_filename",
                "page_start", "page_end", "quote", "reviewed_by"]
PREREQ_COLS = ["course_id", "subject_code", "prerequisite_code", "document_id", "source_filename",
               "page_start", "page_end", "quote", "reviewed_by"]
# ต้องตรงกับข้อบังคับใน db/migrations/009 และ REQUIREMENTS ใน subjects_db.py
REQUIREMENTS = {"required", "elective", "choose_group", "required_in_group"}


def rows(conn, table: str, cols: list[str], pub: str) -> set[tuple]:
    sql = f"SELECT {', '.join(cols)} FROM mko.{table} WHERE publication_id = :p"
    return {tuple(str(v) if v is not None else None for v in r)
            for r in conn.execute(text(sql), {"p": pub}).all()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--subjects", action="append", nargs="+", default=[], metavar="JSON",
                    help="ไฟล์รายวิชาที่ส่งเข้าการเผยแพร่ครั้งล่าสุด (ส่งได้หลายไฟล์) — ใช้เทียบต่อหลักสูตร")
    args = ap.parse_args()
    supplied = {}                       # ชื่อหลักสูตร -> เนื้อไฟล์
    for path in (p for group in args.subjects for p in group):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        supplied[payload["_อ่านก่อนใช้"]["หลักสูตร"]] = payload

    engine = create_engine(args.database_url, future=True)
    with engine.connect() as conn:
        db = conn.execute(text("SELECT current_database()")).scalar_one()
        print(f"ฐานข้อมูล: {db}")
        # ขั้นนี้อ่านอย่างเดียว ไม่เขียนอะไร จึงไม่มีเหตุต้องห้ามฐาน production
        # เดิมตกทันทีเมื่อต่อ production ทำให้ตรวจเนื้อหาหลังเผยแพร่จริงไม่ได้เลย
        check("ระบุฐานที่ตรวจได้ชัด", bool(db), f"ต่ออยู่กับ {db}")

        pubs = conn.execute(text("""
            SELECT id, published_at, published_by FROM mko.publications
             ORDER BY published_at DESC LIMIT 2
        """)).mappings().all()
        check("มีการเผยแพร่อย่างน้อยสองครั้งให้เทียบ", len(pubs) == 2, f"พบ {len(pubs)}")
        if len(pubs) != 2:
            return 1
        new_pub, old_pub = str(pubs[0]["id"]), str(pubs[1]["id"])
        print(f"  ใหม่: {new_pub} ({pubs[0]['published_at']})")
        print(f"  เดิม: {old_pub} ({pubs[1]['published_at']})")
        live = conn.execute(text("SELECT id FROM mko.v_live_publication")).scalar_one()
        check("วิว v_live_* ชี้การเผยแพร่ครั้งใหม่", str(live) == new_pub, str(live))

        print()
        print("ค่าเดี่ยว (published_values) — ต้องเหมือนกันทุกแถวทุกคอลัมน์")
        old_v, new_v = rows(conn, "published_values", VALUE_COLS, old_pub), \
            rows(conn, "published_values", VALUE_COLS, new_pub)
        lost, added = old_v - new_v, new_v - old_v
        check("ไม่มีแถวหาย", not lost, f"หาย {len(lost)} แถว เช่น {list(lost)[:1]}")
        check("ไม่มีแถวงอก", not added, f"งอก {len(added)} แถว เช่น {list(added)[:1]}")
        check("จำนวนแถวเท่าเดิม", len(old_v) == len(new_v), f"{len(old_v)} -> {len(new_v)}")

        print()
        print("รายการ (published_list_items) — ชุดเดิมต้องอยู่ครบและไม่เปลี่ยนค่า")
        old_i, new_i = rows(conn, "published_list_items", ITEM_COLS, old_pub), \
            rows(conn, "published_list_items", ITEM_COLS, new_pub)
        lost, added = old_i - new_i, new_i - old_i
        check("ไม่มีรายการเดิมหายหรือเปลี่ยนค่า", not lost,
              f"หาย/เปลี่ยน {len(lost)} แถว เช่น {list(lost)[:1]}")
        print(f"  รายการที่เพิ่มรอบนี้ {len(added)} แถว:")
        for r in sorted(added, key=lambda x: (x[1], int(x[2]))):
            print(f"    {r[1]} seq {r[2]} | {r[3][:58]} | {r[5]} หน้า {r[6]}")
        check("ของที่เพิ่มเป็นรายการอาชีพเท่านั้น",
              all(r[1] == "career" for r in added), str({r[1] for r in added}))
        check("ของที่เพิ่มมีไฟล์และหน้าครบ",
              all(r[5] and r[6] for r in added),
              f"แถวที่ขาดไฟล์หรือหน้า {sum(1 for r in added if not (r[5] and r[6]))} แถว")

        print()
        print("รายวิชาและวิชาบังคับก่อน — ตรวจต่อหลักสูตร")
        n_s = conn.execute(text("SELECT count(*) FROM mko.v_live_subjects")).scalar_one()
        n_p = conn.execute(text("SELECT count(*) FROM mko.v_live_subject_prerequisites")).scalar_one()
        check("รายวิชาปรากฏในวิว", n_s > 0, f"{n_s} แถว")
        check("วิชาบังคับก่อนปรากฏในวิว", n_p > 0, f"{n_p} แถว")
        check("ทุกรายวิชามีไฟล์ หน้า และข้อความหลักฐาน",
              conn.execute(text("""
                  SELECT count(*) FROM mko.v_live_subjects
                   WHERE source_filename IS NULL OR page_start IS NULL
                      OR quote IS NULL OR btrim(quote) = ''
              """)).scalar_one() == 0)
        check("ทุกวิชาบังคับก่อนอ้างวิชาที่อยู่ในรายการของหลักสูตรเดียวกัน",
              conn.execute(text("""
                  SELECT count(*) FROM mko.v_live_subject_prerequisites r
                   WHERE NOT EXISTS (SELECT 1 FROM mko.v_live_subjects s
                                      WHERE s.course_id = r.course_id AND s.code = r.subject_code)
                      OR NOT EXISTS (SELECT 1 FROM mko.v_live_subjects s
                                      WHERE s.course_id = r.course_id AND s.code = r.prerequisite_code)
              """)).scalar_one() == 0)

        # เดิมตรวจทั้งวิวรวมกัน: "ข้อกำหนดครบสามค่า" และ "ยอดบังคับ = 96" ซึ่งเป็นของ cs66 หลักสูตรเดียว
        # พอมีหลายหลักสูตร ยอดรวมทั้งวิวไม่มีความหมาย และบางหลักสูตรไม่มีกลุ่มให้เลือก จึงแยกต่อหลักสูตร
        per_course = conn.execute(text("""
            SELECT s.course_id, s.course_title, count(*) AS subjects,
                   coalesce(sum(s.credits) FILTER (WHERE s.requirement = 'required'), 0) AS required_credits,
                   array_agg(DISTINCT s.requirement) AS requirements,
                   (SELECT count(*) FROM mko.v_live_subject_prerequisites r
                     WHERE r.course_id = s.course_id) AS prerequisites
              FROM mko.v_live_subjects s
             GROUP BY s.course_id, s.course_title
             ORDER BY s.course_title
        """)).mappings().all()
        old_s = rows(conn, "published_subjects", SUBJECT_COLS, old_pub)
        new_s = rows(conn, "published_subjects", SUBJECT_COLS, new_pub)
        old_p = rows(conn, "published_subject_prerequisites", PREREQ_COLS, old_pub)
        new_p = rows(conn, "published_subject_prerequisites", PREREQ_COLS, new_pub)
        live_titles = {c["course_title"] for c in per_course}
        for title in supplied:
            check(f"[{title}] หลักสูตรในไฟล์ที่ส่งมาปรากฏในวิว", title in live_titles)
        for c in per_course:
            tag, cid = f"[{c['course_title']}] ", str(c["course_id"])
            print(f"  {c['course_title']}: รายวิชา {c['subjects']} · วิชาบังคับก่อน {c['prerequisites']} · "
                  f"หน่วยกิตวิชาบังคับ {c['required_credits']} · ข้อกำหนด {sorted(c['requirements'])}")
            check(tag + "ข้อกำหนดอยู่ในสี่ค่าที่กำหนด",
                  set(c["requirements"]) <= REQUIREMENTS, str(sorted(c["requirements"])))
            payload = supplied.get(c["course_title"])
            if payload:
                # หลักสูตรที่ส่งมารอบนี้: เทียบกับไฟล์ (นับรหัสไม่ซ้ำ/คู่ไม่ซ้ำ แบบเดียวกับตอนนำเข้า)
                codes = {x["code"] for x in payload["subjects"]}
                pairs = {(x["subject_code"], x["prerequisite_code"]) for x in payload["prerequisites"]}
                check(tag + "จำนวนรายวิชาเท่ากับรหัสไม่ซ้ำในไฟล์", c["subjects"] == len(codes),
                      f"วิว {c['subjects']} ไฟล์ {len(codes)}")
                check(tag + "จำนวนวิชาบังคับก่อนเท่ากับในไฟล์", c["prerequisites"] == len(pairs),
                      f"วิว {c['prerequisites']} ไฟล์ {len(pairs)}")
                want = (payload.get("_gates") or {}).get("required_credits")
                if want is not None:
                    # ของ cs66 คือ 96 = 24+18+54 ตามที่เล่มระบุ (เกณฑ์เดิมของสคริปต์นี้ ย้ายไปอยู่ในไฟล์)
                    check(tag + f"หน่วยกิตรวมของวิชาบังคับตรงกับที่ไฟล์ระบุว่าเล่มกำหนด ({want})",
                          int(c["required_credits"]) == want, f"ได้ {c['required_credits']}")
            elif any(r[0] == cid for r in old_s):
                # หลักสูตรที่ยกมาจากการเผยแพร่ก่อนหน้า: ต้องเหมือนเดิมทุกแถวทุกคอลัมน์
                # (ถ้าไม่ได้ส่ง --subjects มา สคริปต์ไม่รู้ว่าหลักสูตรไหนถูกส่งใหม่ จึงถือว่ายกมาทั้งหมด —
                # หลักสูตรที่ตั้งใจแทนที่จะตกข้อนี้ ให้ส่ง --subjects ของรอบนั้นมาด้วย)
                check(tag + "รายวิชาที่ยกมาเหมือนการเผยแพร่ก่อนหน้าทุกค่า",
                      {r for r in old_s if r[0] == cid} == {r for r in new_s if r[0] == cid},
                      f"เดิม {sum(1 for r in old_s if r[0] == cid)} ใหม่ {sum(1 for r in new_s if r[0] == cid)} แถว")
                check(tag + "วิชาบังคับก่อนที่ยกมาเหมือนการเผยแพร่ก่อนหน้าทุกค่า",
                      {r for r in old_p if r[0] == cid} == {r for r in new_p if r[0] == cid})
            else:
                check(tag + "หลักสูตรใหม่ในการเผยแพร่นี้มีไฟล์ให้เทียบ", False,
                      "ไม่มีในการเผยแพร่ก่อนหน้า และไม่ได้ส่ง --subjects ของหลักสูตรนี้มา")
        gone = {r[0] for r in old_s} - {r[0] for r in new_s}
        check("ไม่มีหลักสูตรที่เคยมีรายวิชาแล้วหายไปจากการเผยแพร่ใหม่", not gone, str(sorted(gone)))

    print()
    print(f"จุดตรวจ {CHECKS} จุด")
    if FAILURES:
        print(f"ไม่ผ่าน {len(FAILURES)} ข้อ")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("ผ่านทั้งหมด — การเผยแพร่รักษาเนื้อหาเดิมครบทุกค่า")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
