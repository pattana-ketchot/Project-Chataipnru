"""
เทียบไฟล์หลักสูตรที่เว็บคณะเผยแพร่กับเอกสารในคลัง และสร้างตารางจับคู่การ์ดด้วยรูปคำขอจริง

    python -m eval.find_major_edition_evidence

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่เปลี่ยนข้อมูล

ทำสองอย่างที่รอบก่อนยังไม่ครบ
    ก. เทียบ sha256 ของไฟล์จาก **ทุกหน้าหลักสูตร** ไม่ใช่เฉพาะสาขาที่มีหลายฉบับ
    ข. เรียก match_by_title ด้วย **รูปคำขอจริงของแต่ละเส้นทาง** เพราะสองเส้นทางส่ง
       ช่อง level ไม่เหมือนกัน และทางสำรอง course_id บังคับว่าต้องมี level
         /recommend-major  ส่งแถวจาก /site/courses ตรง ๆ → ไม่มีช่อง level
         /compare-courses  ส่ง level ที่หน้าเว็บคำนวณให้
       รอบก่อนวัดด้วย level="" ซึ่งตรงกับเส้นทางแนะนำสาขา แต่รายงานไม่ได้บอกว่า
       ผลนั้นผูกกับรูปคำขอแบบไหน
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.course import Course
from app.services.course_scope import degree_level_of, degree_of_title
from app.services.offered import is_offered
from app.services.web_compat import match_by_title, normalise_title

HERE = Path(__file__).parent
PAGES = HERE / "official_programme_pages.json"
OUT = HERE / "edition_evidence2.json"

_YEAR_IN_TITLE = re.compile(r"25\d{2}")

NO_DATA = "ไม่มีข้อมูล"
NO_MATCH = "จับคู่ไม่ได้"


def edition_of(title: str) -> str:
    """ปีฉบับตามชื่อเล่มในคลัง — ชื่อเล่มคือที่เดียวที่บันทึกปีไว้ (ดูหัวข้อ 4 ของรายงาน)"""
    found = _YEAR_IN_TITLE.search(title or "")
    return found.group(0) if found else "ไม่ระบุปีในชื่อ"


def corpus_documents(db) -> dict[str, dict]:
    """sha256 → เอกสารในคลัง พร้อมหลักสูตรที่เอกสารนั้นสังกัด"""
    rows = db.execute(text("""
        select d.file_sha256 as sha, d.original_filename as filename, d.course_id::text as course_id,
               c.title as course_title, c.is_active
        from course_documents d join courses c on c.id = d.course_id
        where d.file_sha256 is not null
    """)).mappings().all()
    return {r["sha"]: dict(r) for r in rows}


def official_matches(db) -> list[dict]:
    pages = json.loads(PAGES.read_text(encoding="utf-8"))
    corpus = corpus_documents(db)
    out = []
    for page in pages["pages"]:
        sha = page["sha256"]
        hit = corpus.get(sha) if sha else None
        out.append({
            "page_id": page["page_id"],
            "name_on_site": page["name_on_site"],
            "pdf_url": page["pdf_url"],
            "sha256": sha,
            "corpus_filename": hit["filename"] if hit else None,
            "corpus_course_id": hit["course_id"] if hit else None,
            "corpus_course_title": hit["course_title"] if hit else None,
            "edition": edition_of(hit["course_title"]) if hit else None,
            "verdict": ("ตรงกับเอกสารในคลัง" if hit
                        else ("ไม่มีไฟล์บนหน้าหลักสูตร" if not sha
                              else "มีไฟล์แต่ไม่ตรงกับเอกสารใดในคลัง")),
        })
    return out


def card_rows(db) -> tuple[list[dict], dict]:
    """
    ตารางจับคู่ทุกการ์ด โดยเรียก match_by_title ด้วยรูปคำขอของทั้งสองเส้นทาง

    รูปคำขออ่านจาก bundle ของหน้าเว็บที่ปล่อยใช้งานอยู่ (index-CEaz2vMx.js)
        /recommend-major  ส่งแถวจาก /site/courses ตรง ๆ **ไม่มีช่อง level**
                          และกรองการ์ดที่ detail.level เป็นโท/เอกออกก่อนส่ง
        /compare-courses  ส่ง level = detail.level ของการ์ด
    ความต่างนี้สำคัญ เพราะทางสำรอง course_id บังคับว่าการ์ดต้องบอกระดับปริญญามา
    เส้นทางแนะนำสาขาจึงใช้ทางสำรองไม่ได้เลย แม้การ์ดจะผูก course_id ไว้แล้ว
    """
    cards = db.execute(text("""
        select id::text as card_id, title, course_id::text as linked_course_id,
               coalesce(detail->>'level', '') as detail_level
        from web.site_courses where is_published order by title
    """)).mappings().all()

    editions: dict[tuple[str, str | None], list[Course]] = {}
    for course in db.scalars(select(Course).where(Course.is_active)).all():
        key = (normalise_title(course.title),
               degree_level_of(degree_of_title(course.title)))
        editions.setdefault(key, []).append(course)
    for same_key in editions.values():
        same_key.sort(key=lambda c: edition_of(c.title))

    # เส้นทางแนะนำสาขา — ไม่ส่ง level เลย และไม่ส่งการ์ดระดับโท/เอก
    graduate_levels = ("ปริญญาโท", "ปริญญาเอก")
    recommend_cards = [c for c in cards if c["detail_level"] not in graduate_levels]
    recommend_sent = [{"id": c["card_id"], "title": c["title"]} for c in recommend_cards]
    rec_matched, rec_unmatched = match_by_title(db, recommend_sent)
    rec_pick = {item["id"]: course for item, course in rec_matched}
    rec_unmatched_ids = {u["id"] for u in rec_unmatched}
    not_sent_ids = {c["card_id"] for c in cards} - {c["card_id"] for c in recommend_cards}

    # เส้นทางเปรียบเทียบ — ส่ง level จาก detail.level ตามที่หน้าเว็บทำ
    compare_sent = [{"id": c["card_id"], "title": c["title"],
                     "level": c["detail_level"]} for c in cards]
    cmp_matched, cmp_unmatched = match_by_title(db, compare_sent)
    cmp_pick = {item["id"]: course for item, course in cmp_matched}
    cmp_unmatched_ids = {u["id"] for u in cmp_unmatched}

    live: dict[str, dict[str, int]] = {}
    for row in db.execute(text("""
            select course_id::text as cid, item_type, count(*) as n
            from mko.v_live_list_items group by course_id, item_type""")).all():
        live.setdefault(row.cid, {})[row.item_type] = row.n

    chunks: dict[str, int] = {
        row.cid: row.n for row in db.execute(text("""
            select course_id::text as cid, count(*) as n
            from course_chunks group by course_id""")).all()
    }

    rows = []
    for card in cards:
        # ใช้ normalise_title ตัวเดียวกับที่ match_by_title ใช้ ไม่ใช่ _distinctive_name
        # สองตัวนี้ตัดวงเล็บไม่เหมือนกัน การ์ด "(ปริญญาโท) …" จึงให้ผลต่างกัน
        name = normalise_title(card["title"])
        by_name = [c for (n, _lvl), lst in editions.items() if n == name for c in lst]
        by_link = [c for lst in editions.values() for c in lst
                   if str(c.id) == (card["linked_course_id"] or "")]
        docs = by_name or by_link

        rec = rec_pick.get(card["card_id"])
        cmp_ = cmp_pick.get(card["card_id"])
        rows.append({
            "card_title": card["title"],
            "normalised_name": name,
            "degree_level_in_detail": card["detail_level"] or "ไม่มีในการ์ด",
            "linked_course_id": card["linked_course_id"] or NO_MATCH,
            "document_editions": [edition_of(c.title) for c in docs] or [NO_DATA],
            "name_path": "ตรง" if by_name else (NO_MATCH if by_link else NO_DATA),
            "link_path": "ตรง" if by_link else (
                NO_MATCH + " (ไม่ผูก course_id)" if not card["linked_course_id"] else NO_DATA),
            "recommend_major_result":
                edition_of(rec.title) if rec else
                ("ไม่ได้ส่งไปเส้นทางนี้" if card["card_id"] in not_sent_ids else
                 NO_MATCH if card["card_id"] in rec_unmatched_ids else NO_DATA),
            "compare_courses_result":
                edition_of(cmp_.title) if cmp_ else
                (NO_MATCH if card["card_id"] in cmp_unmatched_ids else NO_DATA),
            "published_items": [
                {"edition": edition_of(c.title), "course_id": str(c.id)[:8],
                 "chunks": chunks.get(str(c.id), 0), **(live.get(str(c.id)) or {})}
                for c in docs
            ] or [NO_DATA],
            "is_offered_by_name": is_offered(card["title"]),
        })
    return rows, {"recommend_not_sent": sorted(not_sent_ids),
                  "recommend_unmatched": sorted(rec_unmatched_ids),
                  "compare_unmatched": sorted(cmp_unmatched_ids)}


def main() -> None:
    with SessionLocal() as db:
        official = official_matches(db)
        rows, unmatched = card_rows(db)

    print("=== ไฟล์ที่เว็บคณะเผยแพร่ เทียบกับเอกสารในคลัง (sha256 ตรงกันทุกไบต์) ===")
    print(f"{'หน้า':5s} {'ชื่อบนเว็บคณะ':46s} {'ไฟล์ในคลัง':20s} {'ฉบับ':8s} ผล")
    for item in official:
        print(f"{item['page_id']:<5d} {item['name_on_site'][:44]:46s}"
              f" {(item['corpus_filename'] or '-')[:18]:20s}"
              f" {(item['edition'] or '-'):8s} {item['verdict']}")
    matched_n = sum(1 for i in official if i["corpus_filename"])
    print(f"  → ตรงกับเอกสารในคลัง {matched_n}/{len(official)} หน้า")

    print("\n=== ตารางจับคู่การ์ด แยกตามรูปคำขอของแต่ละเส้นทาง ===")
    print(f"{'การ์ด':34s} {'ทางชื่อ':10s} {'ทางลิงก์':22s} {'แนะนำสาขา':12s} {'เปรียบเทียบ':12s} ฉบับในคลัง")
    for row in rows:
        print(f"{row['card_title'][:34]:34s} {row['name_path'][:10]:10s}"
              f" {row['link_path'][:20]:22s}"
              f" {row['recommend_major_result'][:12]:12s}"
              f" {row['compare_courses_result'][:12]:12s}"
              f" {','.join(row['document_editions'])}")

    print("\n=== การ์ดที่สองเส้นทางให้ผลไม่เหมือนกัน ===")
    diff = [r for r in rows
            if r["recommend_major_result"] != r["compare_courses_result"]]
    for row in diff:
        print(f"  {row['card_title'][:40]:42s} แนะนำสาขา={row['recommend_major_result']}"
              f" · เปรียบเทียบ={row['compare_courses_result']}")
    print(f"  → ต่างกัน {len(diff)} ใบ")

    OUT.write_text(json.dumps({
        "note": "หลักฐานฉบับจากเว็บคณะ และตารางจับคู่การ์ดแยกตามรูปคำขอจริง",
        "official_pages": official,
        "cards": rows,
        "unmatched": unmatched,
    }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
