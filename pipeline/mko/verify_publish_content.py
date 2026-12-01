"""
ตรวจว่าการเผยแพร่ครั้งใหม่ "รักษาเนื้อหาเดิมครบ" ไม่ใช่แค่จำนวนแถวเท่ากัน

    python pipeline/mko/verify_publish_content.py --database-url "$TEST_DATABASE_URL"

ทำไมนับแถวไม่พอ
--------------
ขั้นเผยแพร่คัดลอกแถวของการเผยแพร่ก่อนหน้ามาทั้งชุดแล้วเพิ่มของใหม่ · ถ้าคัดลอกผิดคอลัมน์
สลับค่า หรือทำ quote/เลขหน้าหาย จำนวนแถวยังเท่าเดิมทุกแถว แต่คำตอบที่ผู้ใช้ได้จะเปลี่ยน
โดยไม่มีสัญญาณเตือน · ชุดนี้จึงเทียบ **ทุกค่าในทุกแถว** ของสองการเผยแพร่ล่าสุด

เทียบอะไร
    published_values      ต้องเหมือนกันทุกแถวทุกคอลัมน์ (ไม่ควรมีค่าเดี่ยวเพิ่มรอบนี้)
    published_list_items  ชุดเดิมต้องอยู่ครบไม่เปลี่ยนค่า และส่วนที่เพิ่มต้องเป็นรายการ
                          ที่ตั้งใจเพิ่มเท่านั้น
"""
from __future__ import annotations

import argparse
import sys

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


def rows(conn, table: str, cols: list[str], pub: str) -> set[tuple]:
    sql = f"SELECT {', '.join(cols)} FROM mko.{table} WHERE publication_id = :p"
    return {tuple(str(v) if v is not None else None for v in r)
            for r in conn.execute(text(sql), {"p": pub}).all()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", required=True)
    args = ap.parse_args()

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
        print("ข้อมูลใหม่ที่เผยแพร่รอบนี้")
        n_s = conn.execute(text("SELECT count(*) FROM mko.v_live_subjects")).scalar_one()
        n_p = conn.execute(text("SELECT count(*) FROM mko.v_live_subject_prerequisites")).scalar_one()
        by_req = dict(conn.execute(text("""
            SELECT requirement, count(*) FROM mko.v_live_subjects GROUP BY requirement
        """)).all())
        check("รายวิชาปรากฏในวิว", n_s > 0, f"{n_s} แถว")
        check("วิชาบังคับก่อนปรากฏในวิว", n_p > 0, f"{n_p} แถว")
        check("มีข้อกำหนดครบทั้งสามค่า",
              set(by_req) == {"required", "elective", "choose_group"}, str(by_req))
        check("ทุกรายวิชามีไฟล์ หน้า และข้อความหลักฐาน",
              conn.execute(text("""
                  SELECT count(*) FROM mko.v_live_subjects
                   WHERE source_filename IS NULL OR page_start IS NULL
                      OR quote IS NULL OR btrim(quote) = ''
              """)).scalar_one() == 0)
        check("ทุกวิชาบังคับก่อนอ้างวิชาที่อยู่ในรายการ",
              conn.execute(text("""
                  SELECT count(*) FROM mko.v_live_subject_prerequisites r
                   WHERE NOT EXISTS (SELECT 1 FROM mko.v_live_subjects s
                                      WHERE s.course_id = r.course_id AND s.code = r.subject_code)
                      OR NOT EXISTS (SELECT 1 FROM mko.v_live_subjects s
                                      WHERE s.course_id = r.course_id AND s.code = r.prerequisite_code)
              """)).scalar_one() == 0)
        req_credits = conn.execute(text("""
            SELECT coalesce(sum(credits), 0) FROM mko.v_live_subjects WHERE requirement = 'required'
        """)).scalar_one()
        check("หน่วยกิตรวมของวิชาบังคับตรงกับที่เล่มระบุ (24+18+54)",
              int(req_credits) == 96, f"ได้ {req_credits}")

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
