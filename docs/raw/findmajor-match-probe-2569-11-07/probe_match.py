# -*- coding: utf-8 -*-
"""
ตรวจการจับคู่การ์ดบนหน้าเว็บกับหลักสูตรในคลัง ด้วยโค้ดรุ่นเดียวกับ production
อ่านอย่างเดียว · ไม่เรียก embedding และไม่เรียก Gemini

รันในคอนเทนเนอร์ที่ใช้อิมเมจเดียวกับ production โดยชี้ DATABASE_URL ไปฐานทดสอบ
"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.api.routes.web_compat import _rank_key
from app.services.web_compat import match_by_title, normalise_title
from app.services.course_scope import degree_levels_of, degree_of_title, degree_level_of
from app.services.offered import is_offered

db = SessionLocal()

# ── 1. การ์ดจริงจาก web.site_courses (เหมือนที่ /site/courses ส่งให้หน้าเว็บ) ──
rows = db.execute(text("""
    select id::text, title, course_id::text, detail->>'level' as level
    from web.site_courses where is_published order by title
""")).all()
cards = [{"id": r[0], "title": r[1], "course_id": r[2], "level": r[3] or ""} for r in rows]
undergrad = [c for c in cards if c["level"] not in ("ปริญญาโท", "ปริญญาเอก")]

print(f"การ์ดที่เผยแพร่ทั้งหมด {len(cards)} ใบ · ระดับปริญญาตรี {len(undergrad)} ใบ")
print()

# ── 2. เรียกฟังก์ชันจับคู่ตัวจริง ──────────────────────────────────────
sent = [{"id": c["id"], "title": c["title"], "level": c["level"]} for c in undergrad]
matched, unmatched = match_by_title(db, sent)
by_card = {}
for item, course in matched:
    by_card[item["id"]] = course

print("=" * 118)
print(f"{'ชื่อการ์ดบนเว็บ':40s} | {'ระดับ':10s} | {'จับคู่ได้กับเอกสาร':46s} | วิธี")
print("=" * 118)
result = []
for c in undergrad:
    course = by_card.get(c["id"])
    if course is None:
        how = "** unmatched **"
        corpus_title = "-"
        corpus_id = None
    else:
        corpus_title = course.title
        corpus_id = str(course.id)
        how = "เทียบชื่อ (normalise_title)"
    print(f"{c['title'][:38]:40s} | {c['level'][:8]:10s} | {corpus_title[:44]:46s} | {how}")
    result.append({
        "card_id": c["id"], "card_title": c["title"], "card_level": c["level"],
        "card_course_id": c["course_id"],
        "corpus_id": corpus_id, "corpus_title": corpus_title if course else None,
        "matched": course is not None,
        "card_key": normalise_title(c["title"]),
        "corpus_key": normalise_title(course.title) if course else None,
        "offered": is_offered(course.title) if course else None,
    })

print()
print(f"จับคู่ไม่ได้ {len(unmatched)} ใบ:", [u["title"] for u in unmatched] or "ไม่มี")

# ── 3. เส้นทางประกอบผลของ /recommend-major ใช้คีย์อะไร ─────────────────
print()
print("=" * 118)
print("เส้นทางประกอบผล /recommend-major (web_compat.py:782-792)")
print("  back = {_rank_key(course.title): item['id'] for item, course in matched}")
print("  โดย item = การ์ดที่ส่งมา (dict) · course = แถวหลักสูตรในคลัง (ORM)")
print()
back = {_rank_key(course.title): item["id"] for item, course in matched}
print(f"  คีย์ใน back ทั้งหมด {len(back)} คีย์ — มาจาก 'ชื่อเอกสารในคลัง' ทั้งหมด")
for k, v in sorted(back.items(), key=lambda kv: str(kv[0])):
    print(f"    {str(k[0])[:52]:54s} | ระดับ {k[1]}")

# ── 4. คลังมีหลักสูตรอะไรบ้างที่ "ไม่มีการ์ดใดชี้ถึง" ───────────────────
corpus = db.execute(text("""
    select id::text, title from courses
    where is_active and title not like '%มหาบัณฑิต%' and title not like '%ดุษฎีบัณฑิต%'
    order by title
""")).all()
have = {str(c.id) for c in by_card.values()}
print()
print("=" * 118)
print("หลักสูตรในคลัง (ป.ตรี ใช้งานอยู่) ที่ไม่มีการ์ดใดจับคู่ถึง และยังอยู่ในรายการเปิดรับสมัคร")
orphan = []
for cid, title in corpus:
    if cid not in have and is_offered(title):
        print(f"  {title}")
        orphan.append({"id": cid, "title": title, "key": normalise_title(title)})
if not orphan:
    print("  ไม่มี")

# ── 5. ความสัมพันธ์ course_id ที่เว็บเก็บไว้ ───────────────────────────
print()
print("=" * 118)
print("ความสัมพันธ์ web.site_courses.course_id -> courses.id")
linked = ok = bad = 0
link_report = []
for c in undergrad:
    if not c["course_id"]:
        link_report.append((c["title"], None, "ไม่ได้เชื่อมไว้"))
        continue
    linked += 1
    row = db.execute(text("select title, is_active from courses where id = :i"),
                     {"i": c["course_id"]}).first()
    if row is None:
        bad += 1
        link_report.append((c["title"], c["course_id"], "** ชี้ไปหลักสูตรที่ไม่มีอยู่ **"))
    else:
        ok += 1
        link_report.append((c["title"], row[0], f"ใช้งาน={row[1]}"))
for title, target, note in link_report:
    print(f"  {title[:40]:42s} -> {str(target)[:46]:48s} | {note}")
print(f"\n  เชื่อมไว้ {linked}/{len(undergrad)} ใบ · ชี้ถูก {ok} · ชี้ผิด {bad}")

json.dump({"cards": result, "unmatched": [u["title"] for u in unmatched],
           "orphan_courses": orphan},
          open("/app/eval/match_probe.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("\nเก็บผลไว้ที่ /app/eval/match_probe.json")
db.close()
