"""
กฎตัดหมวดวิชาศึกษาทั่วไป **รุ่นที่ 2** — ตัดเฉพาะที่จำแนกได้ว่าชัดเจน

    python -m eval.find_major_gened_cut2 --step cut
    python -m eval.find_major_gened_cut2 --step control
    python -m eval.find_major_gened_cut2 --step measure

ทำไมต้องมีรุ่นที่ 2
------------------
การตรวจรายการตัดของรุ่นที่ 1 (`eval/cut_review.md`) พบว่ากฎยังตัดชิ้นที่ **ไม่ใช่
ศึกษาทั่วไปชัดเจน** ออกไปด้วย ซึ่งขัดกับหลักที่วางไว้ว่า "ข้อความผสมหรือยังไม่แน่ใจ
ให้คงไว้ก่อน"

    ก. 39 ชิ้นที่คงไว้     25 ผสม · 14 เนื้อหาสาขา · **0 ศึกษาทั่วไปชัดเจน**
                          → เกณฑ์คงไว้ของรุ่นที่ 1 ถูกต้อง ไม่ต้องแก้
    ข. 73 ชิ้นของ it66    44 ศึกษาทั่วไปชัดเจน · 28 ยังไม่แน่ใจ · **1 เนื้อหาสาขา**
                          → กฎช่วงหน้าตัดเนื้อหาสาขาไป 1 ชิ้น (น.114 "กลุ่มวิชาเฉพาะด้าน")
    ค. 153 ชิ้นมีคำเป้าหมาย 108 ศึกษาทั่วไปชัดเจน · 44 ยังไม่แน่ใจ · 1 ผสม

รุ่นที่ 2 จึงเปลี่ยน **เกณฑ์ตัด** จาก "ติดป้าย gened แล้วไม่มีรหัสคณะเกินรหัสศึกษาทั่วไป"
เป็น "จำแนกได้ว่า **ศึกษาทั่วไปชัดเจน** เท่านั้น" โดยใช้สัญญาณชุดเดียวกันทุกชิ้น
ไม่มีรายชื่อสาขาและไม่มี chunk_id ใดถูกระบุเป็นข้อยกเว้น

กฎจำแนก (ใช้กับทุกชิ้นด้วยเกณฑ์เดียวกัน)
    1  ชิ้นมีสัญญาณศึกษาทั่วไป **และ** สัญญาณเฉพาะสาขา   → ผสม            → คงไว้
    2  ชิ้นมีสัญญาณศึกษาทั่วไปอย่างเดียว                  → ศึกษาทั่วไปชัดเจน → **ตัด**
    3  ชิ้นมีสัญญาณเฉพาะสาขาอย่างเดียว                   → เนื้อหาสาขา      → คงไว้
    4  ชิ้นไม่มีสัญญาณใด — ดูบริบทหน้า
       4ก  หน้ามีสัญญาณศึกษาทั่วไป และ **ไม่มี** รหัสคณะ  → ศึกษาทั่วไปชัดเจน → **ตัด**
       4ข  กรณีอื่น                                      → ยังไม่แน่ใจ      → คงไว้

ข้อ 4ก จำเป็นเพราะคำแปลภาษาอังกฤษของคำอธิบายรายวิชาศึกษาทั่วไปไม่มีรหัสวิชาและไม่มี
คำไทยใดเลยในชิ้นของตัวเอง — ชิ้นที่ทำให้วิทยาการคอมพิวเตอร์ชนะคำว่า "ศิลปะ"
(`cs61.pdf` น.31 คะแนน 0.6319) เป็นชิ้นแบบนั้น

อ่านอย่างเดียวจากคลัง · ไม่แก้ `course_chunks` · ไม่เรียกโมเดล (ใช้ embedding จากแคช)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.offered import is_offered
from app.services.program_match import (CHUNKS_PER_COURSE, _TITLE_WEIGHT, _UNDERGRAD_ONLY,
                                        _collapse_editions, _cosine, build_match_query,
                                        score_all_programs)
from app.services.web_compat import canonical_labels, label_of

HERE = Path(__file__).parent
CACHE = json.loads((HERE / ".embed_cache.json").read_text(encoding="utf-8"))
CASES_PATH = HERE / "find_major_cases.json"
CUT_OUT = HERE / "gened_cut2.json"
MEASURE_OUT = HERE / "gened_cut2_measure.json"

_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")
_YEAR = re.compile(r"25\d{2}")
_WS = re.compile(r"\s+")
# ชื่อวิชาที่ดึงมาต้องเป็นอักษรไทยล้วน — ตัดเศษจากสัญลักษณ์ในฟอนต์ (private use area)
_CLEAN_NAME = re.compile(r"^[฀-๿\s\-()]+$")

GE_SECTION = ("หมวดวิชาศึกษาทั่วไป", "วิชาศึกษาทั่วไป", "General Education")
MAJOR_SECTION = ("หมวดวิชาเฉพาะ", "คำอธิบายรายวิชา", "กลุ่มวิชาเอก", "วิชาเอกบังคับ",
                 "กลุ่มวิชาพื้นฐานวิชาชีพ", "กลุ่มวิชาเฉพาะด้าน", "วิชาเอกเลือก")

IMAGE_CASE = {
    "id": "image", "name": "เคสจากภาพ: ศิลปะ / ออกแบบ / ทำงานเป็นทีม / ฟรีแลนซ์",
    "answers": {"track": "art-cal", "gender": "ไม่ต้องการระบุ", "subjects": ["ศิลปะ"],
                "interests": ["การออกแบบและสื่อสร้างสรรค์"],
                "skills": ["การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น"],
                "goals": ["ฟรีแลนซ์"], "environment": "ทำงานที่ไหนก็ได้"},
    "acceptable_programmes": [], "required_programmes": [],
}


def cached(s: str):
    v = CACHE.get(hashlib.sha256(s.encode("utf-8")).hexdigest())
    if v is None:
        raise SystemExit(f"ไม่มีเวกเตอร์ในแคช จึงหยุด (ห้ามเรียกโมเดล): {s[:70]!r}")
    return v


def norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def ge_course_names(db) -> set[str]:
    names: Counter[str] = Counter()
    for (content,) in db.execute(text("select content from course_chunks")).all():
        for m in _GE_CODE.finditer(content or ""):
            tail = norm((content or "")[m.end():m.end() + 70])
            name = re.split(r"[0-9A-Za-z(]", tail, maxsplit=1)[0].strip()
            if 8 <= len(name) <= 60 and _CLEAN_NAME.match(name):
                names[name] += 1
    return {n for n, c in names.items() if c >= 2}


def chunk_signals(body: str, ge_names: set[str]) -> dict:
    return {"ge_section": [w for w in GE_SECTION if w in body],
            "major_section": [w for w in MAJOR_SECTION if w in body],
            "ge_codes": len(_GE_CODE.findall(body)),
            "major_codes": len(_MAJOR_CODE.findall(body)),
            "ge_names": sorted({n for n in ge_names if n in body})[:5]}


def decide(sg: dict, pg: dict) -> tuple[str, bool, str]:
    """คืน (กลุ่ม, ตัดออกไหม, เหตุผล)"""
    ge = bool(sg["ge_section"]) or sg["ge_codes"] > 0 or bool(sg["ge_names"])
    major = bool(sg["major_section"]) or sg["major_codes"] > 0
    base = (f"ชิ้น: หัวข้อ GE {sg['ge_section'] or '-'} รหัส GE {sg['ge_codes']}"
            f" ชื่อวิชา GE {len(sg['ge_names'])} · หัวข้อสาขา {sg['major_section'] or '-'}"
            f" รหัสคณะ {sg['major_codes']}")
    if ge and major:
        return "ผสม", False, f"คงไว้ (กฎ 1) — {base}"
    if ge:
        return "ศึกษาทั่วไปชัดเจน", True, f"ตัดออก (กฎ 2) — {base}"
    if major:
        return "เนื้อหาสาขา", False, f"คงไว้ (กฎ 3) — {base}"
    page_ge = bool(pg["ge_section"]) or pg["ge_codes"] > 0 or bool(pg["ge_names"])
    if page_ge and pg["major_codes"] == 0 and not pg["major_section"]:
        return ("ศึกษาทั่วไปชัดเจน", True,
                f"ตัดออก (กฎ 4ก) — ชิ้นไม่มีสัญญาณใด แต่หน้านี้เป็นหน้า GE"
                f" (รหัส GE {pg['ge_codes']} ชื่อวิชา GE {len(pg['ge_names'])}"
                f" รหัสคณะ 0) · {base}")
    return ("ยังไม่แน่ใจ", False,
            f"คงไว้ (กฎ 4ข) — ชิ้นไม่มีสัญญาณใด และหน้ายังมีรหัสคณะ"
            f" {pg['major_codes']} หรือหัวข้อสาขา {pg['major_section'] or '-'} · {base}")


def step_cut(db) -> None:
    ge_names = ge_course_names(db)
    print(f"ชื่อรายวิชาศึกษาทั่วไปที่ดึงจากคลัง (กรองอักษรไทยล้วน) {len(ge_names)} ชื่อ")

    rows = db.execute(text(f"""
        select ch.id::text as cid, ch.document_id::text as did, ch.course_id::text as co,
               c.title, d.original_filename as fn, ch.page_number as pg, ch.content
        from course_chunks ch
        join courses c on c.id = ch.course_id
        left join course_documents d on d.id = ch.document_id
        where {_UNDERGRAD_ONLY}
    """)).mappings().all()
    print(f"ชิ้นข้อความของหลักสูตร ป.ตรี ทั้งหมด {len(rows)} ชิ้น")

    page_text: dict[tuple[str, int], str] = {}
    for r in rows:
        k = (r["fn"], r["pg"])
        page_text[k] = page_text.get(k, "") + (r["content"] or "")
    page_sig = {k: chunk_signals(v, ge_names) for k, v in page_text.items()}

    db.execute(text("drop table if exists exp.gened_cut2"))
    db.execute(text("""
        create table exp.gened_cut2 (
            chunk_id    uuid primary key,
            document_id uuid,
            course_id   uuid not null,
            programme   text not null,
            edition     text not null,
            filename    text,
            page_number int,
            grp         text not null,
            cut         boolean not null,
            decision    text not null
        )
    """))
    db.commit()

    batch, tally = [], Counter()
    for r in rows:
        body = r["content"] or ""
        sg = chunk_signals(body, ge_names)
        pg = page_sig.get((r["fn"], r["pg"]), chunk_signals("", ge_names))
        grp, cut, why = decide(sg, pg)
        tally[(grp, cut)] += 1
        ym = _YEAR.search(r["title"] or "")
        batch.append({"c": r["cid"], "d": r["did"], "co": r["co"],
                      "p": _distinctive_name(r["title"]),
                      "e": ym.group(0) if ym else "ไม่ระบุปี",
                      "f": r["fn"], "pg": r["pg"], "g": grp, "cut": cut, "w": why})
    for i in range(0, len(batch), 500):
        db.execute(text("""insert into exp.gened_cut2 values
            (cast(:c as uuid), cast(:d as uuid), cast(:co as uuid), :p, :e, :f, :pg,
             :g, :cut, :w)"""), batch[i:i + 500])
    db.commit()

    print("\n=== ผลจำแนกทุกชิ้น (กฎรุ่นที่ 2) ===")
    for (grp, cut), n in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {grp:22s} {'ตัดออก' if cut else 'คงไว้':8s} {n:5d}")
    n_cut = sum(n for (g, c), n in tally.items() if c)
    print(f"  รวมตัดออก {n_cut} จาก {len(batch)} ชิ้น"
          f" ({100.0 * n_cut / len(batch):.1f}%)")

    print("\n=== เทียบกับกฎรุ่นที่ 1 ===")
    for r in db.execute(text("""
            select coalesce(v1.cut, false) as cut1, v2.cut as cut2,
                   v1.chunk_id is null as not_labeled_v1, count(*)
            from exp.gened_cut2 v2
            left join exp.gened_cut v1 on v1.chunk_id = v2.chunk_id
            group by 1,2,3 order by 4 desc""")).all():
        src = "ไม่ติดป้าย gened ในรุ่น 1" if r[2] else f"รุ่น 1 {'ตัด' if r[0] else 'คงไว้'}"
        print(f"  {src:28s} → รุ่น 2 {'ตัด' if r[1] else 'คงไว้'}  {r[3]:5d}")

    CUT_OUT.write_text(json.dumps(
        {"note": "กฎตัดรุ่นที่ 2 — ตัดเฉพาะที่จำแนกได้ว่าศึกษาทั่วไปชัดเจน"
                 " · ผสม ยังไม่แน่ใจ และเนื้อหาสาขา คงไว้ทั้งหมด",
         "ge_course_names": len(ge_names),
         "tally": {f"{g}|{'ตัด' if c else 'คงไว้'}": n for (g, c), n in tally.items()},
         "items": [{"chunk_id": b["c"], "document_id": b["d"], "programme": b["p"],
                    "edition": b["e"], "file": b["f"], "page": b["pg"],
                    "group": b["g"], "cut": b["cut"], "decision": b["w"]}
                   for b in batch]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึก {CUT_OUT.name}")


def step_control(db) -> None:
    """กรณีควบคุม — ศึกษาทั่วไปจริงยังถูกตัด และวิชาเอกยังอยู่"""
    print("=== กรณีควบคุม 1: ชิ้นที่ทำให้วิทคอมชนะคำว่า 'ศิลปะ' ต้องยังถูกตัด ===")
    for r in db.execute(text("""
            select v2.page_number, v2.grp, v2.cut, left(v2.decision, 80) as why,
                   left(regexp_replace(ch.content, E'[\\n\\r\\t ]+',' ','g'), 70) as t
            from exp.gened_cut2 v2 join course_chunks ch on ch.id = v2.chunk_id
            where v2.filename = 'cs61.pdf' and v2.page_number = 31
            order by v2.chunk_id""")).all():
        print(f"  น.{r[0]} [{r[1]}] {'ตัด' if r[2] else '** คงไว้ **'} · {r[3]}")
        print(f"      {r[4]}")

    print("\n=== กรณีควบคุม 2: 39 ชิ้นที่รุ่น 1 คงไว้ ต้องยังคงไว้ ===")
    r = db.execute(text("""
        select count(*) , count(*) filter (where v2.cut) as ถูกตัดในรุ่น2
        from exp.gened_cut v1 join exp.gened_cut2 v2 on v2.chunk_id = v1.chunk_id
        where not v1.cut""")).first()
    print(f"  ทั้งหมด {r[0]} ชิ้น · ถูกตัดในรุ่น 2 {r[1]} ชิ้น"
          f"  {'ผ่าน' if r[1] == 0 else '** ไม่ผ่าน **'}")

    print("\n=== กรณีควบคุม 3: ชิ้นเนื้อหาสาขาที่รุ่น 1 ตัดผิด (it66.pdf น.114) ===")
    for r in db.execute(text("""
            select v2.page_number, v2.grp, v2.cut, left(v2.decision, 90) as why
            from exp.gened_cut2 v2
            where v2.filename = 'it66.pdf' and v2.page_number = 114""")).all():
        print(f"  น.{r[0]} [{r[1]}] {'** ยังถูกตัด **' if r[2] else 'คงไว้แล้ว'} · {r[3]}")

    print("\n=== กรณีควบคุม 4: ชิ้นที่มีรหัสวิชาศึกษาทั่วไปล้วน ต้องถูกตัดเกือบทั้งหมด ===")
    r = db.execute(text("""
        select count(*) as ทั้งหมด, count(*) filter (where v2.cut) as ตัด
        from exp.gened_cut2 v2 join course_chunks ch on ch.id = v2.chunk_id
        where ch.content ~ '(^|[^0-9])00[0-9]{5}([^0-9]|$)'
          and ch.content !~ '(^|[^0-9])[1-9][0-9]{6}([^0-9]|$)'""")).first()
    print(f"  ทั้งหมด {r[0]} ชิ้น · ถูกตัด {r[1]} ชิ้น ({100.0 * r[1] / max(r[0],1):.1f}%)")

    print("\n=== กรณีควบคุม 5: ชิ้นที่มีรหัสของคณะล้วน ต้องไม่ถูกตัดเลย ===")
    r = db.execute(text("""
        select count(*) as ทั้งหมด, count(*) filter (where v2.cut) as ตัด
        from exp.gened_cut2 v2 join course_chunks ch on ch.id = v2.chunk_id
        where ch.content ~ '(^|[^0-9])[1-9][0-9]{6}([^0-9]|$)'
          and ch.content !~ '(^|[^0-9])00[0-9]{5}([^0-9]|$)'""")).first()
    print(f"  ทั้งหมด {r[0]} ชิ้น · ถูกตัด {r[1]} ชิ้น"
          f"  {'ผ่าน' if r[1] == 0 else '** ไม่ผ่าน **'}")

    print("\n=== ความครอบคลุมรายสาขาหลังตัด (กฎรุ่นที่ 2) ===")
    for r in db.execute(text("""
            select programme, edition, count(*) as ชิ้น,
                   count(*) filter (where not cut) as เหลือ,
                   round(100.0*count(*) filter (where not cut)/count(*),1) as ร้อยละ
            from exp.gened_cut2 group by programme, edition
            order by ร้อยละ asc limit 8""")).all():
        print(f"  {r[0][:34]:36s} {r[1]:9s} {r[2]:5d} → {r[3]:5d} ({r[4]}%)")


# ── วัดอันดับ ────────────────────────────────────────────────────────
# แขนที่สี่ตัด 5 รายการที่ป้ายผู้ตรวจไม่เข้ารูปแบบที่รู้จักออก เพื่อดูว่าข้อสรุป
# พึ่งรายการเหล่านั้นหรือไม่ — ไม่นับรวมว่าเป็น human-reviewed
ARMS = {"baseline": (None, False),
        "gened_cut2": ("exp.gened_cut2", False),
        "fill_published+gened_cut2": ("exp.gened_cut2", True),
        "fill_reviewed_only+gened_cut2": ("exp.gened_cut2", "reviewed_only")}


def score_pool(db, vec, cut_table: str | None, fill: bool):
    src = f"""
        select ch.course_id, ch.id::text as chunk_id, ch.embedding
        from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY}
        {f"and not exists (select 1 from {cut_table} g where g.chunk_id = ch.id and g.cut)"
         if cut_table else ""}
    """
    if fill:
        only = ("and (f.reviewed_by like 'human:%' or f.reviewed_by like 'auto:%')"
                if fill == "reviewed_only" else "")
        src += f"""
        union all
        select f.course_id, 'pub:' || f.id::text, f.embedding
        from exp.fill_published f join courses c on c.id = f.course_id
        where {_UNDERGRAD_ONLY} {only}
        """
    rows = db.execute(text(f"""
        with pool as ({src}),
        ranked as (
            select pool.course_id, pool.chunk_id,
                   1 - (pool.embedding <=> cast(:q as vector)) as sim,
                   row_number() over (partition by pool.course_id
                       order by pool.embedding <=> cast(:q as vector)) as rn
            from pool
        )
        select r.course_id, c.title, avg(r.sim) as score,
               array_agg(r.chunk_id order by r.sim desc) as chunk_ids,
               array_agg(round(r.sim::numeric, 4) order by r.sim desc) as sims
        from ranked r join courses c on c.id = r.course_id
        where r.rn <= :k group by r.course_id, c.title order by score desc
    """), {"q": str(vec), "k": CHUNKS_PER_COURSE}).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids),
             "sims": [float(x) for x in r.sims]} for r in rows]


def rank(vec, scored, tvec):
    for s in scored:
        s["content_similarity"] = s["score"]
        s["title_similarity"] = _cosine(vec, tvec[s["course_id"]])
        s["score"] = (1 - _TITLE_WEIGHT) * s["content_similarity"] \
            + _TITLE_WEIGHT * s["title_similarity"]
    scored.sort(key=lambda s: s["score"], reverse=True)
    return _collapse_editions([s for s in scored if is_offered(s["title"])])


def answers_of(p):
    return {"study_track": label_of("track", p["track"]) if p.get("track") else None,
            "favorite_subjects": canonical_labels("subjects", p.get("subjects")),
            "interests": canonical_labels("interests", p.get("interests")),
            "aptitudes": canonical_labels("skills", p.get("skills")),
            "career_goal": canonical_labels("goals", p.get("goals")),
            "work_environment": [label_of("environment", p["environment"])]
            if p.get("environment") else []}


def step_measure(db) -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"] + [IMAGE_CASE]
    tvec = {r.id: cached(_distinctive_name(r.title)) for r in db.execute(
        text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}
    alias = {}
    for r in db.execute(text("""select s.title as card, c.title as corpus
                               from web.site_courses s join courses c on c.id = s.course_id
                               where s.is_published""")).all():
        a, b = _distinctive_name(r.card), _distinctive_name(r.corpus)
        if a != b:
            alias[b] = a

    def shown(t):
        d = _distinctive_name(t)
        return alias.get(d, d)

    offered = {shown(r.title) for r in db.execute(
        text(f"select title from courses c where {_UNDERGRAD_ONLY}")).all()
        if is_offered(r.title)}
    # ฉบับของแต่ละ course_id และไฟล์ของแต่ละชิ้น — ใช้ตรวจหลักฐานข้ามสาขา/ข้ามระดับ
    cinfo = {r.id: (_distinctive_name(r.title),
                    (_YEAR.search(r.title).group(0) if _YEAR.search(r.title) else "-"))
             for r in db.execute(text("select id, title from courses c"
                                      f" where {_UNDERGRAD_ONLY}")).all()}
    print(f"เคสที่วัด {len(cases)} (24 ชุดปรับค่า + เคสในรูปซึ่งไม่มีเฉลยร่าง)"
          f" · สาขาที่เปิดรับ {len(offered)} กลุ่ม")

    out = {}
    for arm, (cut_table, fill) in ARMS.items():
        t0 = time.time()
        per = []
        for c in cases:
            qtext = build_match_query(answers_of(c["answers"]))
            vec = cached(qtext)
            scored = rank(vec, score_pool(db, vec, cut_table, fill), tvec)
            names = [shown(s["title"]) for s in scored]
            top3, acc = names[:3], c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per.append({
                "id": c["id"], "name": c["name"],
                "top1_acceptable": bool(names and names[0] in acc) if acc else None,
                "hit@3": (any(n in acc for n in top3)) if acc else None,
                "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                "order": names,
                "missing_from_ranking": sorted(offered - set(names)),
                "all_scores": [{"name": shown(s["title"]),
                                "programme_of_chunks": cinfo[s["course_id"]][0],
                                "edition_used": cinfo[s["course_id"]][1],
                                "score": round(s["score"], 4),
                                "content": round(s["content_similarity"], 4),
                                "title": round(s["title_similarity"], 4),
                                "evidence_chunk_ids": [str(i) for i in s["chunk_ids"][:5]],
                                "evidence_sims": s["sims"][:5]} for s in scored],
            })
        out[arm] = {"seconds": round(time.time() - t0, 1), "cases": per}

    pv = cached(build_match_query(answers_of(IMAGE_CASE["answers"])))
    same = ({str(s["course_id"]): round(s["score"], 6) for s in score_pool(db, pv, None, False)}
            == {str(s["course_id"]): round(s["score"], 6) for s in score_all_programs(db, pv)})
    print(f"\nข้อตรวจควบคุม: baseline ตรงกับ score_all_programs ของระบบ"
          f" → {'ตรงกัน' if same else '** ไม่ตรง **'}")

    base = {x["id"]: x for x in out["baseline"]["cases"]}
    print("\n=== ความสอดคล้องกับเฉลยร่างของทีม ===")
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        print(f"\n  {metric}")
        for arm in ARMS:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None]
            n = sum(1 for i in scope if cur[i][metric])
            print(f"    {arm:28s} {n}/{len(scope)} เคส (ตัวหาร {len(scope)})")
        for arm in list(ARMS)[1:]:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None
                     and base[i][metric] is not None]
            better = [i for i in scope if not base[i][metric] and cur[i][metric]]
            worse = [i for i in scope if base[i][metric] and not cur[i][metric]]
            print(f"    {arm:28s} ดีขึ้น {better or 'ไม่มี'}"
                  f" · แย่ลง {worse or 'ไม่มี'}"
                  f" · คงเดิม {len(scope) - len(better) - len(worse)}")

    print("\n=== อันดับที่เปลี่ยน (ห้าอันดับแรก) ===")
    for arm in list(ARMS)[1:]:
        cur = {x["id"]: x for x in out[arm]["cases"]}
        moved = [i for i in base if base[i]["order"][:5] != cur[i]["order"][:5]]
        print(f"  {arm}: {len(moved)} เคส — {moved}")

    print("\n=== เคสกลุ่มที่ระบุไว้ในรายงานเดิม ===")
    groups = {"วิทคอม/ไอที": ["A01", "A02", "A13", "A24"], "สุขภาพ": ["A05", "A16", "A23"],
              "เครื่องสำอาง": ["A07"], "อาหาร": ["A09", "A20"],
              "สิ่งแวดล้อม/เกษตร": ["A11", "A19"], "คณิตศาสตร์": ["A04", "A15"],
              "ออกแบบ": ["A03", "A14", "image"]}
    for g, ids in groups.items():
        print(f"\n  {g}")
        for i in ids:
            if i not in base:
                continue
            line = []
            for arm in ARMS:
                cur = {x["id"]: x for x in out[arm]["cases"]}
                line.append(f"{arm.split('+')[0][:9]}: {' > '.join(cur[i]['order'][:2])}")
            print(f"    {i:6s} " + " | ".join(line))

    miss = {m for arm in ARMS for x in out[arm]["cases"] for m in x["missing_from_ranking"]}
    print(f"\nสาขาที่หลุดจากการจัดอันดับ: {sorted(miss) if miss else 'ไม่มี'}")
    cross = [(arm, x["id"], s["name"], s["programme_of_chunks"])
             for arm in ARMS for x in out[arm]["cases"] for s in x["all_scores"]
             if s["name"] != s["programme_of_chunks"]
             and s["programme_of_chunks"] != "การจัดการเทคโนโลยีการเกษตรสมัยใหม่"]
    print(f"หลักฐานข้ามสาขา: {cross[:3] if cross else 'ไม่มี'}")
    print(f"เวลา: " + " · ".join(f"{a} {out[a]['seconds']}s" for a in ARMS))

    MEASURE_OUT.write_text(json.dumps(
        {"note": "ความสอดคล้องกับเฉลยร่างของทีม ไม่ใช่ accuracy ที่รับรองแล้ว"
                 " · กฎตัดรุ่นที่ 2 · ใช้ embedding จากแคช ไม่เรียกโมเดล",
         "baseline_matches_system": same, "results": out}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"บันทึกผลลง {MEASURE_OUT.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["cut", "control", "measure"])
    a = ap.parse_args()
    with SessionLocal() as db:
        {"cut": step_cut, "control": step_control, "measure": step_measure}[a.step](db)


if __name__ == "__main__":
    main()
