"""
ทดลองตัด **เฉพาะ** ข้อความหมวดวิชาศึกษาทั่วไปออกจากชุดจัดอันดับ

    python -m eval.find_major_gened_cut --step cut
    python -m eval.find_major_gened_cut --step measure

คงสูตรเดิมทุกบรรทัด · ไม่เพิ่มตัวกรองประเภทอื่น (แบบประเมิน ภาคผนวก ระเบียบ สารบัญ
ประวัติอาจารย์ รายงานการประชุม **ยังอยู่ในชุดจัดอันดับทั้งหมด**) · ไม่แก้ `course_chunks`
ซึ่งเป็นคลังที่แชตใช้ค้นหา · ใช้ embedding จากแคชเท่านั้น ไม่เรียกโมเดลใด

รายการที่ตัดถูกคัดกรองอีกชั้น ไม่ได้เชื่อป้ายเดิม
-----------------------------------------------
ป้าย `gened*` มาจากกฎคำ กฎรหัสวิชา และกฎช่วงหน้า · ตรวจย้อนแล้วพบว่า **39 จาก 1,136 ชิ้น
กินรายวิชาของสาขาติดไปด้วย** ส่วนใหญ่เป็นตารางแผนการศึกษาที่พิมพ์วิชาศึกษาทั่วไปกับ
วิชาเอกไว้หน้าเดียวกัน จึงเพิ่มเงื่อนไข **คงชิ้นที่มีรหัสวิชาของคณะมากกว่ารหัสศึกษาทั่วไป**
และเก็บเหตุผลรายชิ้นลงตาราง `exp.gened_cut` ให้ตรวจย้อนกลับได้ทุกชิ้น
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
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
CUT_OUT = HERE / "gened_cut.json"
MEASURE_OUT = HERE / "gened_cut_measure.json"

_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")
_YEAR = re.compile(r"25\d{2}")

# โปรไฟล์จากภาพ — ไม่มีเฉลยร่าง ใช้ดูพฤติกรรมเท่านั้น ไม่นับเข้าตัวชี้วัด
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
        raise SystemExit(f"ไม่มีเวกเตอร์ของข้อความนี้ในแคช จึงหยุด (ห้ามเรียกโมเดล): {s[:70]!r}")
    return v


def step_cut(db) -> None:
    db.execute(text("drop table if exists exp.gened_cut"))
    db.execute(text("""
        create table exp.gened_cut (
            chunk_id    uuid primary key,
            course_id   uuid not null,
            course_name text not null,
            edition     text not null,
            filename    text,
            page_number int,
            label       text not null,
            label_rule  text not null,
            ge_codes    int not null,
            major_codes int not null,
            cut         boolean not null,
            decision    text not null
        )
    """))
    db.commit()

    rows = db.execute(text("""
        select k.chunk_id::text as cid, k.course_id::text as co, c.title,
               k.filename, k.page_number as pg, k.label_run, k.rule_run, ch.content
        from exp.chunk_class_exp k
        join courses c on c.id = k.course_id
        join course_chunks ch on ch.id = k.chunk_id
        where k.label_run like 'gened%'
    """)).mappings().all()
    print(f"ชิ้นที่ติดป้ายหมวดศึกษาทั่วไป {len(rows)} ชิ้น")

    batch, kept = [], 0
    for r in rows:
        body = r["content"] or ""
        n_ge, n_major = len(_GE_CODE.findall(body)), len(_MAJOR_CODE.findall(body))
        ym = _YEAR.search(r["title"] or "")
        if n_major > n_ge and n_major >= 1:
            cut = False
            decision = (f"คงไว้ — มีรหัสวิชาของคณะ {n_major} รหัส มากกว่ารหัสศึกษาทั่วไป"
                        f" {n_ge} รหัส จึงถือว่ามีรายวิชาของสาขาปนอยู่")
            kept += 1
        else:
            cut = True
            decision = (f"ตัดออก — {r['rule_run'][:60]} · รหัสวิชาของคณะ {n_major}"
                        f" รหัสศึกษาทั่วไป {n_ge}")
        batch.append({"c": r["cid"], "co": r["co"],
                      "n": _distinctive_name(r["title"]),
                      "e": ym.group(0) if ym else "ไม่ระบุปี",
                      "f": r["filename"], "p": r["pg"], "l": r["label_run"],
                      "lr": r["rule_run"], "g": n_ge, "m": n_major,
                      "cut": cut, "d": decision})
    for i in range(0, len(batch), 500):
        db.execute(text("""insert into exp.gened_cut values
            (cast(:c as uuid), cast(:co as uuid), :n, :e, :f, :p, :l, :lr, :g, :m, :cut, :d)"""),
                   batch[i:i + 500])
    db.commit()
    print(f"ตัดออกจริง {len(batch) - kept} ชิ้น · คงไว้เพราะมีรายวิชาของสาขาปน {kept} ชิ้น")

    print("\n=== ชิ้นที่ตัดออก แยกตามสาขาและฉบับ ===")
    for r in db.execute(text("""
            select course_name, edition, filename, count(*) filter (where cut) as ตัด,
                   count(*) filter (where not cut) as คงไว้,
                   min(page_number) as น1, max(page_number) as น2
            from exp.gened_cut group by course_name, edition, filename
            order by ตัด desc""")).all():
        print(f"  {r[0][:34]:36s} {r[1]:9s} {r[2]:18s} ตัด {r[3]:4d} คงไว้ {r[4]:3d}"
              f"  หน้า {r[5]}-{r[6]}")

    CUT_OUT.write_text(json.dumps(
        {"note": "รายการชิ้นที่ตัดออกจากชุดจัดอันดับ พร้อมเหตุผลรายชิ้น"
                 " · ตัดเฉพาะหมวดศึกษาทั่วไป ไม่ตัดประเภทอื่น",
         "cut": len(batch) - kept, "kept_due_to_major_courses": kept,
         "items": [{"chunk_id": b["c"], "programme": b["n"], "edition": b["e"],
                    "file": b["f"], "page": b["p"], "label": b["l"],
                    "ge_codes": b["g"], "major_codes": b["m"],
                    "cut": b["cut"], "decision": b["d"]} for b in batch]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกเหตุผลรายชิ้นลง {CUT_OUT.name}")


# ── สามแขน · สูตรเดิมทุกบรรทัด ต่างเฉพาะกองชิ้นข้อความ ───────────────
_CUT = ("and not exists (select 1 from exp.gened_cut g"
        " where g.chunk_id = ch.id and g.cut)")
ARMS = {"baseline": (False, False),
        "gened_cut": (True, False),
        "fill_published+gened_cut": (True, True)}


def score_pool(db, vec, cut: bool, fill: bool):
    src = f"""
        select ch.course_id, ch.id::text as chunk_id, ch.embedding
        from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY} {_CUT if cut else ""}
    """
    if fill:
        src += f"""
        union all
        select f.course_id, 'pub:' || f.id::text, f.embedding
        from exp.fill_published f join courses c on c.id = f.course_id
        where {_UNDERGRAD_ONLY}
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
               array_agg(r.chunk_id order by r.sim desc) as chunk_ids
        from ranked r join courses c on c.id = r.course_id
        where r.rn <= :k group by r.course_id, c.title order by score desc
    """), {"q": str(vec), "k": CHUNKS_PER_COURSE}).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids)} for r in rows]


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
    print(f"เคสที่วัด {len(cases)} เคส (24 เคสชุดปรับค่า + เคสในรูปซึ่งไม่มีเฉลยร่าง)"
          f" · สาขาที่เปิดรับ {len(offered)} กลุ่ม")

    out = {}
    for arm, (cut, fill) in ARMS.items():
        t0 = time.time()
        per = []
        for c in cases:
            qtext = build_match_query(answers_of(c["answers"]))
            vec = cached(qtext)
            scored = rank(vec, score_pool(db, vec, cut, fill), tvec)
            names = [shown(s["title"]) for s in scored]
            top3, acc = names[:3], c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per.append({
                "id": c["id"], "name": c["name"], "scored": bool(acc),
                "top1_acceptable": bool(names and names[0] in acc) if acc else None,
                "hit@3": (any(n in acc for n in top3)) if acc else None,
                "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                "order": names,
                "missing_from_ranking": sorted(offered - set(names)),
                "all_scores": [{"name": shown(s["title"]), "score": round(s["score"], 4),
                                "content": round(s["content_similarity"], 4),
                                "title": round(s["title_similarity"], 4)} for s in scored],
            })
        out[arm] = {"seconds": round(time.time() - t0, 1), "cases": per}
        print(f"  {arm:26s} {out[arm]['seconds']}s")

    pv = cached(build_match_query(answers_of(IMAGE_CASE["answers"])))
    same = ({str(s["course_id"]): round(s["score"], 6) for s in score_pool(db, pv, False, False)}
            == {str(s["course_id"]): round(s["score"], 6) for s in score_all_programs(db, pv)})
    print(f"\nข้อตรวจควบคุม: baseline ตรงกับ score_all_programs ของระบบ"
          f" → {'ตรงกัน' if same else '** ไม่ตรง **'}")

    base = {x["id"]: x for x in out["baseline"]["cases"]}
    print("\n=== ความสอดคล้องกับเฉลยร่างของทีม (24 เคสที่นับคะแนน) ===")
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        line = []
        for arm in ARMS:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None]
            line.append(f"{arm} {sum(1 for i in scope if cur[i][metric])}/{len(scope)}")
        print(f"  {metric:22s} " + " · ".join(line))
        for arm in list(ARMS)[1:]:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None
                     and base[i][metric] is not None]
            better = [i for i in scope if not base[i][metric] and cur[i][metric]]
            worse = [i for i in scope if base[i][metric] and not cur[i][metric]]
            print(f"      {arm:26s} ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}")

    print("\n=== อันดับที่เปลี่ยน (ห้าอันดับแรก) ===")
    for arm in list(ARMS)[1:]:
        cur = {x["id"]: x for x in out[arm]["cases"]}
        moved = [i for i in base if base[i]["order"][:5] != cur[i]["order"][:5]]
        print(f"\n  {arm}: {len(moved)} เคส — {moved}")
        for i in moved:
            print(f"    {i} {base[i]['name'][:34]}")
            print(f"       เดิม  {' > '.join(base[i]['order'][:4])}")
            print(f"       ใหม่  {' > '.join(cur[i]['order'][:4])}")

    print("\n=== เคสในรูป (ไม่มีเฉลยร่าง — ดูพฤติกรรมเท่านั้น) ===")
    for arm in ARMS:
        x = next(y for y in out[arm]["cases"] if y["id"] == "image")
        print(f"  {arm:26s} {' > '.join(x['order'][:3])}")
        for s in x["all_scores"][:3]:
            print(f"      {s['score']:.4f} เนื้อหา {s['content']:.4f}"
                  f" ชื่อ {s['title']:.4f}  {s['name'][:40]}")

    miss = {m for arm in ARMS for x in out[arm]["cases"] for m in x["missing_from_ranking"]}
    print(f"\nสาขาที่หลุดจากการจัดอันดับ: {sorted(miss) if miss else 'ไม่มี'}")

    MEASURE_OUT.write_text(json.dumps(
        {"note": "ความสอดคล้องกับเฉลยร่างของทีม ไม่ใช่ความแม่นยำที่รับรองแล้ว"
                 " · ใช้ embedding จากแคช ไม่เรียกโมเดล",
         "baseline_matches_system": same,
         "arms": {k: {"gened_cut": v[0], "fill_published": v[1]} for k, v in ARMS.items()},
         "results": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกผลลง {MEASURE_OUT.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["cut", "measure"])
    args = ap.parse_args()
    with SessionLocal() as db:
        step_cut(db) if args.step == "cut" else step_measure(db)


if __name__ == "__main__":
    main()
