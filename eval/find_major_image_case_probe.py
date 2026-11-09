"""
ไล่หลักฐานของเคสในรูป (ศิลปะ / ออกแบบ / ทำงานเป็นทีม / ฟรีแลนซ์)

    python -m eval.find_major_image_case_probe

**ใช้เฉพาะ embedding ที่อยู่ในแคชแล้ว** ถ้าข้อความใดยังไม่มีในแคช จะรายงานว่า
"ยังไม่มีเวกเตอร์" แล้วข้ามไป ไม่เรียกโมเดลใหม่ · ไม่เรียก Gemini เลย
อ่านฐานทดสอบอย่างเดียว ไม่เขียนอะไรลงฐาน
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.program_match import (CHUNKS_PER_COURSE, _TITLE_WEIGHT, _UNDERGRAD_ONLY)

HERE = Path(__file__).parent
CACHE = json.loads((HERE / ".embed_cache.json").read_text(encoding="utf-8"))
OUT = HERE / "image_case_probe.json"

# ข้อความที่สูตรใช้จริงกับเคสนี้ (จาก scoringDetail.queryText ของคำตอบที่บันทึกไว้)
COMBINED = ("ชอบวิชา ศิลปะ สนใจด้าน การออกแบบและสื่อสร้างสรรค์"
            " ถนัด การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น เป้าหมายอาชีพคือ ฟรีแลนซ์")
# ข้อความรายช่อง — วัดแยกเป็น "คำถามของตัวเอง" ไม่ใช่การแบ่งคะแนนของเคสจริง
PER_FIELD = {
    "วิชาที่ชอบ": "ชอบวิชา ศิลปะ",
    "ความสนใจ": "สนใจด้าน การออกแบบและสื่อสร้างสรรค์",
    "ความถนัด": "ถนัด การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น",
    "เป้าหมายอาชีพ": "เป้าหมายอาชีพคือ ฟรีแลนซ์",
}
TARGETS = ("วิทยาการคอมพิวเตอร์", "คอมพิวเตอร์แอนิเมชันและมัลติมีเดีย")
_YEAR = re.compile(r"25\d{2}")


def cached(s: str):
    return CACHE.get(hashlib.sha256(s.encode("utf-8")).hexdigest())


def cos(a, b):
    if a is None or b is None:
        return None
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else None


def edition(title: str) -> str:
    m = _YEAR.search(title)
    return m.group(0) if m else "ไม่ระบุปี"


def course_rows(db):
    rows = db.execute(text(f"select id::text as cid, title from courses c"
                           f" where {_UNDERGRAD_ONLY}")).all()
    return [r for r in rows if _distinctive_name(r.title) in TARGETS]


# ── เหตุใดต้องใช้ window function ไม่ใช่ LIMIT ต่อหลักสูตร ─────────────
#
# `course_chunks.embedding` มีดัชนี ivfflat (lists=100) เมื่อเขียน
#     order by embedding <=> :q limit 5
# PostgreSQL จะใช้ดัชนีนั้น ซึ่งเป็นการค้นแบบ **ประมาณ** ด้วย probes ค่าเริ่มต้น = 1
# จึงสแกนเพียง 1 จาก 100 กลุ่ม ผลคือ
#     - ได้แถวน้อยกว่า LIMIT (วัดแล้ว: หลักสูตรที่มี 404 ชิ้น คืนมา 3 แถว)
#     - และแถวที่ได้อาจไม่ใช่ชิ้นที่ใกล้ที่สุดจริง
# ตัวรันรุ่นแรกของไฟล์นี้เขียนแบบนั้น จึงได้คะแนนเนื้อหาต่ำกว่าที่ระบบได้จริง
# (0.5711 เทียบ 0.6017 ของระบบ) — **เป็นข้อผิดพลาดของเครื่องมือวัด ไม่ใช่ข้อค้นพบ**
#
# `score_all_programs()` ของระบบใช้ row_number() over (partition by course_id ...)
# ซึ่งเรียงลำดับในหน่วยความจำหลังสแกนทั้งตาราง จึงได้ผล **แม่นตรง** เสมอ
# ไฟล์นี้ใช้รูปเดียวกันทุกข้อ เพื่อให้ตัวเลขเทียบกับระบบได้
def top_chunks(db, vec, cid, limit=8):
    return db.execute(text("""
        with ranked as (
            select ch.id, ch.course_id, ch.document_id, ch.content,
                   ch.page_number,
                   1 - (ch.embedding <=> cast(:q as vector)) as sim,
                   row_number() over (partition by ch.course_id
                       order by ch.embedding <=> cast(:q as vector)) as rn
            from course_chunks ch
            where ch.course_id = cast(:cid as uuid)
        )
        select d.original_filename as fn, r.page_number as pg, r.sim,
               coalesce(k.label_run, '(ไม่มีป้าย)') as label,
               regexp_replace(r.content, E'[\n\r\t ]+', ' ', 'g') as body
        from ranked r
        left join course_documents d on d.id = r.document_id
        left join exp.chunk_class_exp k on k.chunk_id = r.id
        where r.rn <= :n order by r.rn
    """), {"q": str(vec), "cid": cid, "n": limit}).mappings().all()


def content_score(db, vec, cid, exclude_gened=False) -> tuple[float, int]:
    """คะแนนเนื้อหาแบบสูตรเดิม (เฉลี่ยห้าชิ้นที่ใกล้ที่สุด) · ตัดหมวดศึกษาทั่วไปได้"""
    keep = ("and exists (select 1 from exp.chunk_class_exp k where k.chunk_id = ch.id"
            " and k.label_run not like 'gened%')") if exclude_gened else ""
    r = db.execute(text(f"""
        with ranked as (
            select 1 - (ch.embedding <=> cast(:q as vector)) as sim,
                   row_number() over (partition by ch.course_id
                       order by ch.embedding <=> cast(:q as vector)) as rn
            from course_chunks ch
            where ch.course_id = cast(:cid as uuid) {keep}
        )
        select avg(sim) as s, count(*) as n from ranked where rn <= :k
    """), {"q": str(vec), "cid": cid, "k": CHUNKS_PER_COURSE}).first()
    return (float(r[0]) if r[0] is not None else 0.0), int(r[1])


def main() -> None:
    report = {"note": "ไล่หลักฐานเคสในรูป ใช้เฉพาะ embedding ที่แคชไว้ ไม่เรียกโมเดลใหม่"}
    vec = cached(COMBINED)
    if vec is None:
        print("** ไม่มีเวกเตอร์ของข้อความรวมในแคช — รอบนี้วิเคราะห์ส่วนนี้ไม่ได้ **")
        return

    with SessionLocal() as db:
        rows = course_rows(db)
        # เวกเตอร์ของชื่อหลักสูตร (ชื่อแยกแยะ) — ใช้ของที่แคชไว้เท่านั้น
        tvec = {r.cid: cached(_distinctive_name(r.title)) for r in rows}

        print("=" * 96)
        print("1) คะแนนของสองสาขา ทุกฉบับ — ข้อความรวมที่สูตรใช้จริง")
        print(f"   คำค้น: {COMBINED}")
        detail = []
        for r in rows:
            cs, n = content_score(db, vec, r.cid)
            ts = cos(vec, tvec[r.cid])
            blended = (1 - _TITLE_WEIGHT) * cs + _TITLE_WEIGHT * ts if ts is not None else None
            detail.append({"course_id": r.cid, "name": _distinctive_name(r.title),
                           "edition": edition(r.title), "content": round(cs, 4),
                           "chunks_used": n,
                           "title": round(ts, 4) if ts is not None else None,
                           "blended": round(blended, 4) if blended is not None else None})
            print(f"   {_distinctive_name(r.title)[:38]:40s} ฉบับ {edition(r.title):9s}"
                  f" เนื้อหา {cs:.4f} ({n} ชิ้น)"
                  f" ชื่อ {'%.4f' % ts if ts is not None else '— ไม่มีเวกเตอร์ชื่อในแคช'}"
                  f" รวม {'%.4f' % blended if blended is not None else '—'}")
        report["scores"] = detail

        print()
        print("=" * 96)
        print("2) ข้อความที่ทำให้แต่ละสาขาได้คะแนนสูง (ห้าชิ้นแรกคือชิ้นที่เข้าสูตรจริง)")
        ev = {}
        for r in rows:
            name = _distinctive_name(r.title)
            print(f"\n   --- {name} ฉบับ {edition(r.title)} ({r.title[:52]}) ---")
            items = []
            for i, c in enumerate(top_chunks(db, vec, r.cid), 1):
                mark = "เข้าสูตร" if i <= CHUNKS_PER_COURSE else "        "
                print(f"   {mark} {i}. {c['sim']:.4f} {c['fn']:17s} น.{str(c['pg']):>4}"
                      f" [{c['label']}]")
                print(f"            {c['body'][:120]}")
                items.append({"rank": i, "sim": round(c["sim"], 4), "file": c["fn"],
                              "page": c["pg"], "label": c["label"],
                              "in_formula": i <= CHUNKS_PER_COURSE,
                              "text": c["body"][:300]})
            ev[f"{name}|{edition(r.title)}"] = items
        report["evidence"] = ev

        print()
        print("=" * 96)
        print("3) คะแนนรายช่องคำตอบ — **วัดแยกเป็นคำถามของตัวเอง ไม่ใช่การแบ่งคะแนนของเคสจริง**")
        print("   สูตรจริงแปลงข้อความรวมเป็นเวกเตอร์ **ก้อนเดียว** คะแนนของเคสจริงจึงไม่ใช่")
        print("   ผลบวกของคะแนนรายช่อง และแยกส่วนร่วมของแต่ละช่องออกจากกันไม่ได้")
        per = {}
        for label, q in PER_FIELD.items():
            v = cached(q)
            if v is None:
                print(f"   {label:16s} — ยังไม่มีเวกเตอร์ในแคช รอบนี้วัดไม่ได้")
                per[label] = None
                continue
            line, row = [], {}
            for r in rows:
                cs, _ = content_score(db, v, r.cid)
                ts = cos(v, tvec[r.cid])
                key = f"{_distinctive_name(r.title)[:12]} {edition(r.title)}"
                row[key] = {"content": round(cs, 4),
                            "title": round(ts, 4) if ts is not None else None}
                line.append(f"{key} เนื้อหา {cs:.4f}")
            per[label] = row
            print(f"   {label:16s} " + " · ".join(line))
        report["per_field"] = per

        print()
        print("=" * 96)
        print("4) ถ้าตัดชิ้นที่ติดป้ายหมวดศึกษาทั่วไปออก (กฎช่วงหน้าเดิม ไม่เปลี่ยนสูตร)")
        after = []
        for r in rows:
            before, nb = content_score(db, vec, r.cid)
            cs, n = content_score(db, vec, r.cid, exclude_gened=True)
            ts = cos(vec, tvec[r.cid])
            bl = (1 - _TITLE_WEIGHT) * cs + _TITLE_WEIGHT * ts if ts is not None else None
            after.append({"name": _distinctive_name(r.title), "edition": edition(r.title),
                          "content_before": round(before, 4), "content_after": round(cs, 4),
                          "blended_after": round(bl, 4) if bl is not None else None})
            print(f"   {_distinctive_name(r.title)[:38]:40s} ฉบับ {edition(r.title):9s}"
                  f" เนื้อหา {before:.4f} → {cs:.4f}"
                  f" รวม → {'%.4f' % bl if bl is not None else '—'}")
        report["without_gened"] = after

    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
