"""
วัดผลนโยบาย "ฉบับที่ตรวจยืนยันไว้" กับชุดปรับค่า 24 เคส และเคสในรูป

    python -m eval.find_major_edition_measure

อ่านอย่างเดียว · ใช้ embedding จากแคช · **ไม่เรียก Gemini และไม่เรียก embedding ของจริง**
การจัดอันดับที่วัดคือขั้นให้คะแนนเท่านั้น ขั้นเขียนเหตุผลไม่เกี่ยวและไม่ถูกเรียก

แขนที่เทียบ
    baseline                       คลังทุกฉบับ ยุบด้วยคะแนนสูงสุด (พฤติกรรมที่ใช้อยู่)
    edition                        จำกัดเฉพาะฉบับที่ตรวจยืนยันไว้ ก่อนคิดคะแนน
    edition+gened_cut4+fill        รวมกับสองการเปลี่ยนแปลงของรอบก่อน เพื่อดูว่าผลซ้อนกันไหม

เรียกผลว่า "ความสอดคล้องกับเฉลยร่างของทีมพัฒนา" ไม่ใช่ความถูกต้องที่รับรองแล้ว
เฉลยร่างไม่ได้ถูกแก้ในรอบนี้ (eval/find_major_cases.json ไม่เปลี่ยน)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.offered import is_offered
from app.services.program_edition import recommendation_scope
from app.services.program_match import (CHUNKS_PER_COURSE, _UNDERGRAD_ONLY,
                                        build_match_query, score_all_programs)

from eval.find_major_gened_cut2 import (IMAGE_CASE, _YEAR, answers_of, cached, rank)

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"
OUT = HERE / "edition_measure.json"
CUT_TABLE = "exp.gened_cut4"

# แขน: (จำกัดฉบับตามนโยบายไหม, ตารางตัดศึกษาทั่วไป, เติมรายการที่เผยแพร่ไหม)
ARMS: dict[str, tuple[bool, str | None, str | bool]] = {
    "baseline": (False, None, False),
    "edition": (True, None, False),
    "edition+gened_cut4+fill_reviewed_only": (True, CUT_TABLE, "reviewed_only"),
}


def score_pool(db, vec, only_course_ids, cut_table: str | None, fill):
    """
    ให้คะแนนจากคลังที่ประกอบขึ้นตามแขน — โครงเดียวกับ score_all_programs ของระบบ

    only_course_ids คือการเลือกฉบับของนโยบาย ใส่ที่ชั้นในสุดก่อนคิดคะแนน
    ไม่ใช่กรองผลที่คิดเสร็จแล้ว เพราะการกรองทีหลังไม่เปลี่ยนว่า "ฉบับไหนถูกเทียบ"
    """
    scope = "and ch.course_id = any(:ids)" if only_course_ids is not None else ""
    pub_scope = "and f.course_id = any(:ids)" if only_course_ids is not None else ""
    src = f"""
        select ch.course_id, ch.id::text as chunk_id, ch.embedding
        from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY} {scope}
        {f"and not exists (select 1 from {cut_table} g"
         f" where g.chunk_id = ch.id and g.cut)" if cut_table else ""}
    """
    if fill:
        reviewed = ("and (f.reviewed_by like 'human:%' or f.reviewed_by like 'auto:%')"
                    if fill == "reviewed_only" else "")
        src += f"""
        union all
        select f.course_id, 'pub:' || f.id::text, f.embedding
        from exp.fill_published f join courses c on c.id = f.course_id
        where {_UNDERGRAD_ONLY} {reviewed} {pub_scope}
        """
    params: dict[str, object] = {"q": str(vec), "k": CHUNKS_PER_COURSE}
    if only_course_ids is not None:
        params["ids"] = list(only_course_ids)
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
    """), params).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids),
             "sims": [float(x) for x in r.sims]} for r in rows]


def main() -> None:
    with SessionLocal() as db:
        cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
                 if c["set"] == "tune" and c["kind"] == "scored"] + [IMAGE_CASE]
        title_vectors = {r.id: cached(_distinctive_name(r.title)) for r in db.execute(
            text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}

        # ชื่อที่ผู้ใช้เห็นบนการ์ด เมื่อชื่อในเล่มไม่ตรงกับชื่อการ์ด
        alias = {}
        for row in db.execute(text("""select s.title as card, c.title as corpus
                                      from web.site_courses s join courses c on c.id = s.course_id
                                      where s.is_published""")).all():
            card_name, corpus_name = _distinctive_name(row.card), _distinctive_name(row.corpus)
            if card_name != corpus_name:
                alias[corpus_name] = card_name

        def shown(title: str) -> str:
            name = _distinctive_name(title)
            return alias.get(name, name)

        offered = {shown(r.title) for r in db.execute(
            text(f"select title from courses c where {_UNDERGRAD_ONLY}")).all()
            if is_offered(r.title)}

        scope = recommendation_scope(db)
        scope_ids = scope["course_ids"]
        editions_of = {}
        for row in db.execute(text(f"select id, title from courses c"
                                   f" where {_UNDERGRAD_ONLY}")).all():
            found = _YEAR.search(row.title)
            editions_of[row.id] = found.group(0) if found else "-"

        print(f"เคสที่วัด {len(cases)} (24 ชุดปรับค่า + เคสในรูปซึ่งไม่มีเฉลยร่าง)"
              f" · สาขาที่เปิดรับ {len(offered)} กลุ่ม")
        print(f"ขอบเขตนโยบาย {len(scope_ids)} ฉบับ · สาขาที่นโยบายกันออก"
              f" {[g['programme'][:24] for g in scope['gaps']] or 'ไม่มี'}")

        results = {}
        for arm, (use_scope, cut_table, fill) in ARMS.items():
            started = time.time()
            per_case = []
            for case in cases:
                vec = cached(build_match_query(answers_of(case["answers"])))
                scored = rank(vec, score_pool(db, vec, scope_ids if use_scope else None,
                                              cut_table, fill), title_vectors)
                names = [shown(s["title"]) for s in scored]
                top3 = names[:3]
                acceptable = case["acceptable_programmes"]
                required = case.get("required_programmes") or []
                per_case.append({
                    "id": case["id"], "name": case["name"], "order": names,
                    "editions": [editions_of[s["course_id"]] for s in scored[:5]],
                    "top1_acceptable": (bool(names and names[0] in acceptable)
                                        if acceptable else None),
                    "hit@3": (any(n in acceptable for n in top3) if acceptable else None),
                    "required_all_in_top3": (all(r in top3 for r in required)
                                             if required else None),
                    "missing_from_ranking": sorted(offered - set(names)),
                    "all_scores": [{"name": shown(s["title"]),
                                    "edition": editions_of[s["course_id"]],
                                    "score": round(s["score"], 4),
                                    "content": round(s["content_similarity"], 4),
                                    "title": round(s["title_similarity"], 4)}
                                   for s in scored],
                })
            results[arm] = {"seconds": round(time.time() - started, 1), "cases": per_case}

        # ข้อตรวจควบคุม: แขน baseline ต้องให้คะแนนเท่ากับฟังก์ชันของระบบทุกค่า
        probe = cached(build_match_query(answers_of(IMAGE_CASE["answers"])))
        same_as_system = (
            {str(s["course_id"]): round(s["score"], 6)
             for s in score_pool(db, probe, None, None, False)}
            == {str(s["course_id"]): round(s["score"], 6)
                for s in score_all_programs(db, probe)})
        # และแขนนโยบายต้องเท่ากับการเรียกฟังก์ชันของระบบด้วยขอบเขตเดียวกัน
        same_with_scope = (
            {str(s["course_id"]): round(s["score"], 6)
             for s in score_pool(db, probe, scope_ids, None, False)}
            == {str(s["course_id"]): round(s["score"], 6)
                for s in score_all_programs(db, probe, only_course_ids=scope_ids)})
        print(f"\nข้อตรวจควบคุม baseline = score_all_programs:"
              f" {'ตรงกัน' if same_as_system else '** ไม่ตรง **'}")
        print(f"ข้อตรวจควบคุม แขนนโยบาย = score_all_programs(ขอบเขต):"
              f" {'ตรงกัน' if same_with_scope else '** ไม่ตรง **'}")

        base = {x["id"]: x for x in results["baseline"]["cases"]}
        print("\n=== ความสอดคล้องกับเฉลยร่างของทีมพัฒนา ===")
        for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
            print(f"\n  {metric}")
            for arm in ARMS:
                current = {x["id"]: x for x in results[arm]["cases"]}
                scope_ids_metric = [i for i in base if current[i][metric] is not None]
                hits = sum(1 for i in scope_ids_metric if current[i][metric])
                print(f"    {arm:38s} {hits}/{len(scope_ids_metric)}"
                      f" (ตัวหาร {len(scope_ids_metric)})")
            for arm in list(ARMS)[1:]:
                current = {x["id"]: x for x in results[arm]["cases"]}
                scope_ids_metric = [i for i in base if current[i][metric] is not None]
                better = [i for i in scope_ids_metric
                          if not base[i][metric] and current[i][metric]]
                worse = [i for i in scope_ids_metric
                         if base[i][metric] and not current[i][metric]]
                print(f"    {arm:38s} ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}"
                      f" · คงเดิม {len(scope_ids_metric) - len(better) - len(worse)}")

        print("\n=== อันดับที่เปลี่ยน (ห้าอันดับแรก) ===")
        for arm in list(ARMS)[1:]:
            current = {x["id"]: x for x in results[arm]["cases"]}
            moved = [i for i in base if base[i]["order"][:5] != current[i]["order"][:5]]
            print(f"  {arm}: {len(moved)} เคส — {moved}")

        print("\n=== ฉบับที่ถูกใช้ในสามอันดับแรก ===")
        for arm in ARMS:
            pairs = {f"{c['order'][i]}({c['editions'][i]})"
                     for c in results[arm]["cases"]
                     for i in range(min(3, len(c["order"])))}
            olds = sorted(p for p in pairs if "(2561)" in p or "(2560)" in p
                          or "(2564)" in p or "(2565)" in p)
            print(f"  {arm:38s} ฉบับก่อน 2566 ที่ยังโผล่: {olds or 'ไม่มี'}")

        print("\n=== เคสในรูป (A14 คือเคสเดียวกันในชุดปรับค่า) ===")
        for arm in ARMS:
            for case_id in ("image", "A14"):
                row = next(y for y in results[arm]["cases"] if y["id"] == case_id)
                top = " > ".join(f"{n}({e})" for n, e
                                 in zip(row["order"][:3], row["editions"][:3]))
                print(f"  {arm:38s} {case_id:6s} {top}")

        missing = {m for arm in ARMS for c in results[arm]["cases"]
                   for m in c["missing_from_ranking"]}
        print(f"\nสาขาที่หลุดจากการจัดอันดับในแขนใดก็ตาม:"
              f" {sorted(missing) if missing else 'ไม่มี'}")
        for arm in ARMS:
            per_arm = {m for c in results[arm]["cases"] for m in c["missing_from_ranking"]}
            print(f"  {arm:38s} {sorted(per_arm) if per_arm else 'ไม่มี'}")

        OUT.write_text(json.dumps({
            "note": "ความสอดคล้องกับเฉลยร่างของทีมพัฒนา · นโยบายฉบับที่ตรวจยืนยันไว้"
                    " · embedding จากแคช ไม่เรียกโมเดล",
            "baseline_matches_system": same_as_system,
            "scope_arm_matches_system": same_with_scope,
            "scope_size": len(scope_ids),
            "scope_gaps": scope["gaps"],
            "results": results,
        }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"\nบันทึกผลลง {OUT.name}")


if __name__ == "__main__":
    main()
