"""
ตรวจการเลือก "ฉบับปีหลักสูตร" ของเส้นทางแนะนำสาขา — ตารางจับคู่ทุกสาขาที่แสดงบนเว็บ

    python -m eval.find_major_edition_audit

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่เปลี่ยนข้อมูล · ไม่แตะ production

แยกสองความหมายที่ปนกันง่าย
    "ไม่มีข้อมูล"   = มีการจับคู่สำเร็จ แต่ชั้นข้อมูลนั้นว่าง (เช่น ยังไม่เผยแพร่อาชีพ)
    "จับคู่ไม่ได้"   = ไม่มีความสัมพันธ์ให้เดินไปถึงข้อมูลนั้นเลย (เช่น การ์ดไม่ผูก course_id)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import select, text

from app.models.course import Course
from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name, degree_level_of, degree_of_title
from app.services.offered import is_offered, offered_undergraduate
from app.services.web_compat import match_by_title, normalise_title

HERE = Path(__file__).parent
OUT = HERE / "edition_audit.json"
_YEAR = re.compile(r"25\d{2}")

NO_DATA = "ไม่มีข้อมูล"
NO_MATCH = "จับคู่ไม่ได้"


def edition_of(title: str) -> str:
    m = _YEAR.search(title or "")
    return m.group(0) if m else "ไม่ระบุปีในชื่อ"


def main() -> None:
    with SessionLocal() as db:
        # 1) การ์ดที่เว็บแสดงจริง
        cards = db.execute(text("""
            select id::text as card_id, title, course_id::text as linked_course_id
            from web.site_courses where is_published order by title
        """)).mappings().all()

        # 2) เอกสารทุกฉบับในคลัง แยกตามชื่อแยกแยะ + ระดับปริญญา
        editions: dict[tuple[str, str | None], list[Course]] = {}
        for c in db.scalars(select(Course).where(Course.is_active)).all():
            key = (_distinctive_name(c.title), degree_level_of(degree_of_title(c.title)))
            editions.setdefault(key, []).append(c)
        for v in editions.values():
            v.sort(key=lambda c: edition_of(c.title))

        # 3) ฉบับที่ match_by_title เลือก — ใช้ตัวจริงของระบบ ไม่เขียนกฎซ้ำ
        sent = [{"id": c["card_id"], "title": c["title"], "level": ""} for c in cards]
        matched, unmatched = match_by_title(db, sent)
        picked_by_card = {item["id"]: course for item, course in matched}
        unmatched_ids = {u.get("id") for u in unmatched}

        # 4) ฉบับที่มีวัตถุประสงค์/อาชีพเผยแพร่แล้ว (ผูกด้วย course_id เท่านั้น)
        live: dict[str, dict[str, int]] = {}
        for r in db.execute(text("""
                select course_id::text as cid, item_type, count(*) as n
                from mko.v_live_list_items group by course_id, item_type""")).all():
            live.setdefault(r.cid, {})[r.item_type] = r.n

        # 5) ข้อมูลใน mko.curricula ที่อาจบอกปีหรือสถานะฉบับ
        cur = {}
        for r in db.execute(text("""
                select course_id::text as cid, edition_year_be, revision_type, status,
                       total_credits, published_at
                from mko.curricula where course_id is not null""")).mappings().all():
            cur.setdefault(r["cid"], []).append(dict(r))

        rows = []
        for c in cards:
            name = _distinctive_name(c["title"])
            level = degree_level_of(degree_of_title(c["title"])) \
                or degree_level_of(c["title"]) or "ไม่ระบุในชื่อการ์ด"
            # เอกสารของสาขานี้ — ลองทั้งระดับที่อ่านได้และ bachelor เป็นค่าตั้งต้นของการ์ด
            # หาเอกสารของสาขานี้ด้วยสามทาง เรียงตามความน่าเชื่อถือ
            #   ก. ชื่อแยกแยะ + ระดับ (ทางที่ match_by_title ใช้)
            #   ข. ชื่อแยกแยะอย่างเดียว (เผื่อการ์ดไม่บอกระดับ)
            #   ค. course_id ที่การ์ดผูกไว้ (ทางที่แพตช์จับคู่สาขาใช้)
            # แยกให้ชัดว่าแถวนั้น "ไม่มีเอกสาร" หรือ "มีเอกสารแต่ชื่อเทียบไม่ติด"
            by_name_level = editions.get(
                (name, level if level != "ไม่ระบุในชื่อการ์ด" else "bachelor"), [])
            by_name = [c2 for (n2, _l), lst in editions.items() if n2 == name
                       for c2 in lst]
            by_link = []
            if c["linked_course_id"]:
                by_link = [c2 for lst in editions.values() for c2 in lst
                           if str(c2.id) == c["linked_course_id"]]
            docs = by_name_level or by_name or by_link
            name_path = ("ตรง" if (by_name_level or by_name)
                         else (NO_MATCH + " (ชื่อ)" if by_link else NO_DATA))
            picked = picked_by_card.get(c["card_id"])

            # ฉบับที่มีรายการเผยแพร่
            with_live = []
            for d in docs:
                got = live.get(str(d.id)) or {}
                if got:
                    with_live.append((edition_of(d.title), got))

            rows.append({
                "card_title": c["title"],
                "distinctive_name": name,
                "degree_level_from_card": level,
                "linked_course_id": c["linked_course_id"] or NO_MATCH,
                "document_editions": [edition_of(d.title) for d in docs] or [NO_DATA],
                "document_titles": [d.title for d in docs],
                "name_path_to_documents": name_path,
                "link_path_to_documents": ("ตรง" if by_link else
                                           (NO_MATCH + " (ไม่ผูก course_id)"
                                            if not c["linked_course_id"] else NO_DATA)),
                "document_course_ids": [str(d.id)[:8] for d in docs],
                "edition_match_by_title_picks":
                    edition_of(picked.title) if picked else
                    (NO_MATCH if c["card_id"] in unmatched_ids else NO_DATA),
                "edition_used_for_ranking": "ฉบับที่ได้คะแนนสูงสุด — ขึ้นกับคำถาม",
                "published_items_editions":
                    [{"edition": e, **g} for e, g in with_live] or [NO_DATA],
                "mko_curricula": cur.get(c["linked_course_id"] or "", []) or [NO_MATCH],
                "is_offered_by_name": is_offered(c["title"]),
            })

    print(f"การ์ดที่เว็บแสดง {len(rows)} ใบ · รายการที่ถือว่าเปิดรับ (ชื่อ) "
          f"{len(offered_undergraduate())} ชื่อ")
    print(f"การ์ดที่ match_by_title จับคู่ไม่ได้ {len(unmatched_ids)} ใบ")

    print("\n" + "=" * 118)
    hdr = (f"{'การ์ด':34s} {'ระดับ':10s} {'course_id ผูก':14s} {'ฉบับที่มีเอกสาร':16s} {'ทางชื่อ':17s}"
           f" {'ฉบับที่จับคู่เลือก':14s} ฉบับที่มีรายการเผยแพร่")
    print(hdr)
    print("=" * 118)
    for r in rows:
        pub = ", ".join(
            f"{p['edition']}({'o' if p.get('objective') else '-'}"
            f"/{'c' if p.get('career') else '-'})"
            if isinstance(p, dict) and "edition" in p else str(p)
            for p in r["published_items_editions"])
        print(f"{r['card_title'][:34]:34s} {r['degree_level_from_card'][:10]:10s}"
              f" {r['linked_course_id'][:12]:14s}"
              f" {','.join(r['document_editions'])[:16]:16s}"
              f" {r['name_path_to_documents'][:16]:17s}"
              f" {r['edition_match_by_title_picks'][:14]:14s} {pub}")

    print("\n=== ฉบับที่จับคู่เลือก เทียบ ฉบับที่มีรายการเผยแพร่ ===")
    for r in rows:
        pubs = [p["edition"] for p in r["published_items_editions"]
                if isinstance(p, dict) and "edition" in p]
        picked = r["edition_match_by_title_picks"]
        if not pubs:
            verdict = "ไม่มีรายการเผยแพร่เลย"
        elif picked in pubs:
            verdict = "ตรงกัน"
        else:
            verdict = f"** ต่างฉบับ — จับคู่เลือก {picked} แต่ข้อมูลอยู่ {pubs} **"
        print(f"  {r['distinctive_name'][:40]:42s} {verdict}")

    print("\n=== mko.curricula มีข้อมูลปี/สถานะฉบับไหม ===")
    any_year = False
    for r in rows:
        for cu in r["mko_curricula"]:
            if isinstance(cu, dict):
                if cu.get("edition_year_be") is not None:
                    any_year = True
                print(f"  {r['distinctive_name'][:34]:36s} ปี={cu.get('edition_year_be')}"
                      f" ชนิดการปรับปรุง={cu.get('revision_type')} สถานะ={cu.get('status')}"
                      f" หน่วยกิต={cu.get('total_credits')}")
    print(f"  → มีค่า edition_year_be ที่ไม่ว่างไหม: {'มี' if any_year else '**ไม่มีเลย**'}")

    OUT.write_text(json.dumps({
        "note": "ตารางจับคู่ฉบับปีหลักสูตรของเส้นทางแนะนำสาขา · อ่านอย่างเดียว",
        "cards": len(rows), "unmatched_cards": sorted(x for x in unmatched_ids if x),
        "rows": rows}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
