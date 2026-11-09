"""
ร่างรายการ "ฉบับที่ตรวจยืนยันไว้สำหรับการแนะนำ" จากหลักฐานที่เก็บมา

    python -m eval.build_edition_registry

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่เปลี่ยนข้อมูล
ผลลัพธ์เป็น **ร่าง** ที่คนต้องอ่านก่อนนำไปวางเป็นไฟล์ข้อมูลของระบบ

แหล่งหลักฐานสองชั้น เรียงตามความหนักแน่น
    ก. ไฟล์ที่เว็บคณะเผยแพร่ ตรงกับเอกสารในคลังแบบ sha256 ตรงทุกไบต์  → faculty_site
    ข. สาขานั้นมีฉบับเดียวในคลัง จึงไม่มีอะไรให้เลือก                  → only_edition
ไม่มีชั้นที่สามที่ "เดาปีล่าสุด" — สาขาที่มีหลายฉบับแต่ไม่มีหลักฐาน จะได้ unknown
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import degree_level_of, degree_of_title
from app.services.offered import is_offered
from app.services.web_compat import normalise_title

HERE = Path(__file__).parent
PAGES = HERE / "official_programme_pages.json"
OUT = HERE / "edition_registry_draft.json"

_YEAR_IN_TITLE = re.compile(r"25(\d{2})")


def edition_year_be(title: str) -> int | None:
    found = _YEAR_IN_TITLE.search(title or "")
    return int(found.group(0)) if found else None


def main() -> None:
    pages = json.loads(PAGES.read_text(encoding="utf-8"))
    by_sha = {p["sha256"]: p for p in pages["pages"] if p["sha256"]}

    with SessionLocal() as db:
        # การ์ดที่เผยแพร่ พร้อมความสัมพันธ์ที่ผู้ดูแลผูกไว้ — ใช้บันทึกชื่อการ์ดที่ต่างจาก
        # ชื่อทางการ **โดยอาศัยความสัมพันธ์ที่มีอยู่ ไม่ใช่ความคล้ายของชื่อ**
        cards = db.execute(text("""
            select id::text as card_id, title, course_id::text as linked_course_id,
                   coalesce(detail->>'level', '') as detail_level
            from web.site_courses where is_published
        """)).mappings().all()

        courses = db.execute(text("""
            select c.id::text as course_id, c.title,
                   (select count(*) from course_chunks ch
                     where ch.course_id = c.id) as chunk_count,
                   (select count(*) from mko.v_live_list_items v
                     where v.course_id = c.id and v.item_type = 'objective') as objectives,
                   (select count(*) from mko.v_live_list_items v
                     where v.course_id = c.id and v.item_type = 'career') as careers
            from courses c where c.is_active order by c.title
        """)).mappings().all()

        official_by_course = {}
        for row in db.execute(text("""
                select d.course_id::text as course_id, d.file_sha256 as sha,
                       d.original_filename as filename
                from course_documents d where d.file_sha256 is not null""")).mappings().all():
            if row["sha"] in by_sha:
                official_by_course[row["course_id"]] = {**by_sha[row["sha"]],
                                                        "corpus_filename": row["filename"]}

    # จัดกลุ่มเป็นสาขา+ระดับ เพื่อรู้ว่าสาขาไหนมีหลายฉบับให้ต้องเลือก
    groups: dict[tuple[str, str | None], list[dict]] = {}
    for course in courses:
        key = (normalise_title(course["title"]),
               degree_level_of(degree_of_title(course["title"])))
        groups.setdefault(key, []).append(dict(course))

    entries = []
    for (name, level), members in sorted(groups.items()):
        offered = [m for m in members if is_offered(m["title"])]
        if not offered:
            continue
        with_official = [m for m in offered if m["course_id"] in official_by_course]

        if len(with_official) == 1:
            chosen, evidence = with_official[0], "faculty_site"
        elif len(offered) == 1:
            chosen, evidence = offered[0], "only_edition"
        else:
            chosen, evidence = None, "unknown"

        source = official_by_course.get(chosen["course_id"]) if chosen else None
        # การ์ดของสาขานี้ — หาจากสองทางที่ตรวจยืนยันได้ ไม่เดาจากความคล้าย
        #   ก. การ์ดผูก course_id ไว้กับฉบับใดฉบับหนึ่งของสาขาและระดับนี้
        #   ข. ชื่อการ์ดตัดแล้วตรงกับชื่อทางการตัดแล้ว และระดับในการ์ดตรงกัน
        member_ids = {m["course_id"] for m in offered}
        card = next((c for c in cards if c["linked_course_id"] in member_ids), None)
        if card is None:
            card = next((c for c in cards if normalise_title(c["title"]) == name
                         and degree_level_of(c["detail_level"]) == level), None)
        entries.append({
            "programme": name,
            "degree_level": level,
            "card_id": card["card_id"] if card else None,
            "card_title": card["title"] if card else None,
            "course_id": chosen["course_id"] if chosen else None,
            "course_title": chosen["title"] if chosen else None,
            "edition_year_be": edition_year_be(chosen["title"]) if chosen else None,
            "evidence": evidence,
            "source_url": source["pdf_url"] if source else None,
            "source_page_url": (pages["page_url_pattern"].replace(
                "{page_id}", str(source["page_id"])) if source else None),
            "source_file": source["corpus_filename"] if source else None,
            "source_sha256": source["sha256"] if source else None,
            "checked_on": pages["collected_on"] if source else None,
            "editions_in_corpus": sorted(
                str(edition_year_be(m["title"]) or "ไม่ระบุปี") for m in offered),
            "chunk_count": chosen["chunk_count"] if chosen else 0,
            "published_objectives": chosen["objectives"] if chosen else 0,
            "published_careers": chosen["careers"] if chosen else 0,
        })

    print(f"{'สาขา':54s} {'ระดับ':9s} {'ฉบับ':6s} {'หลักฐาน':13s} {'ชิ้น':5s} {'วตปส':5s} อาชีพ")
    for e in entries:
        print(f"{e['programme'][:52]:54s} {(e['degree_level'] or '-')[:8]:9s}"
              f" {str(e['edition_year_be'] or '-'):6s} {e['evidence']:13s}"
              f" {e['chunk_count']:5d} {e['published_objectives']:5d}"
              f" {e['published_careers']}")

    by_evidence: dict[str, int] = {}
    for e in entries:
        by_evidence[e["evidence"]] = by_evidence.get(e["evidence"], 0) + 1
    print("\nสรุปชั้นหลักฐาน:", ", ".join(f"{k}={v}" for k, v in sorted(by_evidence.items())))
    print("สาขาที่ยังขาดวัตถุประสงค์:",
          [e["programme"][:28] for e in entries if not e["published_objectives"]])
    print("สาขาที่ยังขาดอาชีพ:",
          [e["programme"][:28] for e in entries if not e["published_careers"]])

    OUT.write_text(json.dumps({
        "note": "ร่างรายการฉบับที่ตรวจยืนยันไว้ — คนต้องอ่านก่อนนำไปใช้",
        "generated_from": [PAGES.name, "courses / course_documents / mko.v_live_list_items"],
        "entries": entries,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
