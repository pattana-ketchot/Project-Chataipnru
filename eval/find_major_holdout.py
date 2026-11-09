"""
ล็อกแนวทางแล้ววัดชุด holdout **ครั้งเดียว**

    python -m eval.find_major_holdout --step lock
    python -m eval.find_major_holdout --step run

กติกาที่ยึด
----------
* `--step lock` พิมพ์และบันทึกสิ่งที่ล็อกไว้ **ก่อน** เห็นผล holdout:
  commit, rule_version, รายการข้อมูลที่ใช้, embedding model และ hash ของชุดข้อมูล
* `--step run` วัด baseline กับแนวทางที่เลือกบน holdout · ใช้ embedding จากแคชก่อน
  ถ้าขาดจะสร้าง **เฉพาะเวกเตอร์ที่ขาด** · **ไม่เรียก Gemini เขียนเหตุผลเลย**
* เกณฑ์ตัดสินประกาศไว้ก่อนเห็นผล (ดู CRITERIA) · **ห้ามปรับกฎจากผล holdout**
  ถ้าไม่ผ่าน ต้องสร้างชุดวัดใหม่แยกจากชุดนี้ก่อน

แนวทางที่เลือก
    `fill_published` **120 รายการ** = คนตรวจ (`human:`) 89 + ตรวจอัตโนมัติ
    (`auto:documents_agree`) 31 · **ไม่รวม 5 รายการที่ไม่ทราบตัวผู้ตรวจ**
    → **ไม่เรียกทั้ง 120 รายการว่า human-reviewed**
  ร่วมกับกฎตัดหมวดศึกษาทั่วไป `gened_cut4`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.llm_client import get_llm_connector
from app.services.offered import is_offered
from app.services.program_match import _UNDERGRAD_ONLY, build_match_query, score_all_programs

from eval.find_major_gened_cut2 import answers_of, rank, score_pool

HERE = Path(__file__).parent
CACHE_PATH = HERE / ".embed_cache.json"
CASES_PATH = HERE / "find_major_cases.json"
LOCK_OUT = HERE / "holdout_lock.json"
RUN_OUT = HERE / "holdout_result.json"

RULE_TABLE = "exp.gened_cut4"
RULE_VERSION = "gened_cut4/2569-11-09"

CRITERIA = [
    "hit@3 ของแนวทางที่เลือก ไม่ต่ำกว่า baseline",
    "required_all_in_top3 ของแนวทางที่เลือก ไม่ต่ำกว่า baseline",
    "ไม่มีเคสที่ baseline ได้อันดับหนึ่งตรงเฉลยร่าง แล้วแนวทางใหม่เสียผลนั้น",
    "ทุกสาขาที่เปิดรับยังอยู่ในผู้สมัครจัดอันดับทุกเคส",
    "ไม่มีหลักฐานข้ามสาขาหรือข้ามระดับปริญญา",
]


def sha_rows(db, sql: str) -> tuple[str, int]:
    """hash ของชุดข้อมูล — เรียงให้คงที่แล้วแฮชทั้งก้อน"""
    rows = [str(r) for r in db.execute(text(sql)).all()]
    h = hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()
    return h, len(rows)


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              cwd=str(HERE.parent)).stdout.strip()
    except Exception:
        return "(ไม่ทราบ)"


def step_lock(db) -> None:
    cut_h, cut_n = sha_rows(db, f"""
        select chunk_id::text, cut from {RULE_TABLE} order by chunk_id""")
    fill_h, fill_n = sha_rows(db, """
        select chunk_uuid::text, text_sha, reviewed_by from exp.fill_published
        where reviewed_by like 'human:%' or reviewed_by like 'auto:%'
        order by chunk_uuid""")
    corpus_h, corpus_n = sha_rows(db, f"""
        select ch.id::text from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY} order by ch.id""")
    tiers = dict(db.execute(text("""
        select case when reviewed_by like 'human:%' then 'human'
                    when reviewed_by like 'auto:%' then 'auto'
                    else 'unknown' end, count(*)
        from exp.fill_published group by 1""")).all())
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    hold = [c for c in cases if c["set"] == "holdout"]
    scored = [c for c in hold if c["kind"] == "scored"]
    ctrl = [c for c in hold if c["kind"] != "scored"]

    lock = {
        "locked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "rule_version": RULE_VERSION, "rule_table": RULE_TABLE,
        "rule_rows": cut_n, "rule_sha256": cut_h,
        "fill_published_used": "เฉพาะ reviewed_by ที่เป็น human: หรือ auto:",
        "fill_rows": fill_n, "fill_sha256": fill_h,
        "fill_tiers": tiers,
        "corpus_rows": corpus_n, "corpus_sha256": corpus_h,
        "embedding_model": "bge-m3 (Ollama)",
        "gemini_calls_planned": 0,
        "holdout_cases_total": len(hold),
        "holdout_scored": len(scored), "holdout_controls": len(ctrl),
        "holdout_control_ids": [c["id"] for c in ctrl],
        "criteria": CRITERIA,
    }
    print("=== สิ่งที่ล็อกไว้ก่อนเห็นผล holdout ===")
    for k, v in lock.items():
        print(f"  {k:26s} {v}")
    print("\n=== องค์ประกอบชุด holdout จากไฟล์จริง ===")
    print(f"  เคสทั้งหมด {len(hold)} · ที่นับคะแนน (kind=scored) {len(scored)}"
          f" · โปรไฟล์ควบคุม {len(ctrl)} ({[c['id'] for c in ctrl]})")
    print(f"  **ตัวหารของคะแนนคือ {len(scored)} ไม่ใช่ {len(hold)}**")
    nreq = sum(1 for c in scored if c.get("required_programmes"))
    print(f"  เคสที่มี required_programmes {nreq} → ตัวหารของ required_all_in_top3")
    LOCK_OUT.write_text(json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nบันทึกลง {LOCK_OUT.name}")


def step_run(db) -> None:
    lock = json.loads(LOCK_OUT.read_text(encoding="utf-8"))
    print(f"ใช้ล็อกจาก {lock['locked_at']} · commit {lock['commit']}"
          f" · กฎ {lock['rule_version']}")
    # ยืนยันว่าข้อมูลยังตรงกับที่ล็อกไว้ ไม่งั้นหยุด
    cut_h, _ = sha_rows(db, f"select chunk_id::text, cut from {RULE_TABLE} order by chunk_id")
    fill_h, _ = sha_rows(db, """
        select chunk_uuid::text, text_sha, reviewed_by from exp.fill_published
        where reviewed_by like 'human:%' or reviewed_by like 'auto:%'
        order by chunk_uuid""")
    if cut_h != lock["rule_sha256"] or fill_h != lock["fill_sha256"]:
        raise SystemExit("** ข้อมูลเปลี่ยนไปจากที่ล็อกไว้ — หยุด ไม่วัด holdout **")
    print("ตรวจ hash: ชุดกฎและชุดข้อมูลตรงกับที่ล็อกไว้")

    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) \
        if CACHE_PATH.exists() else {}
    conn = get_llm_connector()
    made = [0]

    def embed(s: str):
        k = hashlib.sha256(s.encode("utf-8")).hexdigest()
        if k not in cache:
            made[0] += 1
            cache[k] = conn.embed(s)
        return cache[k]

    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "holdout" and c["kind"] == "scored"]
    tvec = {r.id: embed(_distinctive_name(r.title)) for r in db.execute(
        text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}
    alias = {}
    for r in db.execute(text("""select s.title as card, c.title as corpus
                               from web.site_courses s join courses c on c.id=s.course_id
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
    cinfo = {r.id: shown(r.title) for r in db.execute(
        text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}
    print(f"เคส holdout ที่นับคะแนน {len(cases)} · สาขาที่เปิดรับ {len(offered)}")

    arms = {"baseline": (None, False),
            "fill_reviewed_only+gened_cut4": (RULE_TABLE, "reviewed_only")}
    out = {}
    for arm, (tbl, fill) in arms.items():
        t0 = time.time()
        per = []
        for c in cases:
            vec = embed(build_match_query(answers_of(c["answers"])))
            scored = rank(vec, score_pool(db, vec, tbl, fill), tvec)
            names = [shown(s["title"]) for s in scored]
            top3, acc = names[:3], c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per.append({
                "id": c["id"], "name": c["name"],
                "top1_acceptable": bool(names and names[0] in acc),
                "hit@3": any(n in acc for n in top3),
                "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                "order": names[:5],
                "missing_from_ranking": sorted(offered - set(names)),
                "cross_programme_evidence": [
                    s["title"] for s in scored if shown(s["title"]) != cinfo[s["course_id"]]],
                "all_scores": [{"name": shown(s["title"]), "score": round(s["score"], 4),
                                "content": round(s["content_similarity"], 4),
                                "title": round(s["title_similarity"], 4)} for s in scored],
            })
        out[arm] = {"seconds": round(time.time() - t0, 1), "cases": per}
    CACHE_PATH.write_text(json.dumps(cache), encoding="utf-8")
    print(f"สร้างเวกเตอร์ใหม่ {made[0]} ชุด (embedding เท่านั้น) · เรียก Gemini 0 ครั้ง")

    pv = embed(build_match_query(answers_of(cases[0]["answers"])))
    same = ({str(s["course_id"]): round(s["score"], 6) for s in score_pool(db, pv, None, False)}
            == {str(s["course_id"]): round(s["score"], 6) for s in score_all_programs(db, pv)})
    print(f"ข้อตรวจควบคุม baseline = score_all_programs: {'ตรงกัน' if same else '** ไม่ตรง **'}")

    b = {x["id"]: x for x in out["baseline"]["cases"]}
    f = {x["id"]: x for x in out["fill_reviewed_only+gened_cut4"]["cases"]}
    print("\n=== ผล holdout · ความสอดคล้องกับเฉลยร่างของทีม ===")
    summary = {}
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        scope = [i for i in b if b[i][metric] is not None]
        nb = sum(1 for i in scope if b[i][metric])
        nf = sum(1 for i in scope if f[i][metric])
        better = [i for i in scope if not b[i][metric] and f[i][metric]]
        worse = [i for i in scope if b[i][metric] and not f[i][metric]]
        summary[metric] = {"denominator": len(scope), "baseline": nb, "chosen": nf,
                           "better": better, "worse": worse}
        print(f"\n  {metric} (ตัวหาร {len(scope)})")
        print(f"    baseline {nb}/{len(scope)} → แนวทางที่เลือก {nf}/{len(scope)}")
        print(f"    ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}"
              f" · คงเดิม {len(scope) - len(better) - len(worse)}")

    miss = {m for x in out["fill_reviewed_only+gened_cut4"]["cases"]
            for m in x["missing_from_ranking"]}
    cross = [x["id"] for x in out["fill_reviewed_only+gened_cut4"]["cases"]
             if x["cross_programme_evidence"]]
    lost_top1 = summary["top1_acceptable"]["worse"]
    results = {
        "เกณฑ์ 1 hit@3 ไม่ต่ำกว่า baseline":
            summary["hit@3"]["chosen"] >= summary["hit@3"]["baseline"],
        "เกณฑ์ 2 required_all_in_top3 ไม่ต่ำกว่า baseline":
            summary["required_all_in_top3"]["chosen"] >= summary["required_all_in_top3"]["baseline"],
        "เกณฑ์ 3 ไม่มีเคสที่เสียอันดับหนึ่งที่ baseline ทำได้": not lost_top1,
        "เกณฑ์ 4 ทุกสาขายังอยู่ในผู้สมัครจัดอันดับ": not miss,
        "เกณฑ์ 5 ไม่มีหลักฐานข้ามสาขา/ระดับปริญญา": not cross,
    }
    print("\n=== ตัดสินด้วยเกณฑ์ที่ประกาศไว้ก่อนเห็นผล ===")
    for k, v in results.items():
        print(f"  {'ผ่าน' if v else '** ไม่ผ่าน **':14s} {k}")
    if lost_top1:
        print(f"    เคสที่เสียอันดับหนึ่ง: {lost_top1}")
    if miss:
        print(f"    สาขาที่หลุด: {sorted(miss)}")
    if cross:
        print(f"    เคสที่มีหลักฐานข้ามสาขา: {cross}")
    verdict = "ผ่านทุกเกณฑ์" if all(results.values()) else "ไม่ผ่าน"
    print(f"\nผลรวม: {verdict}")

    print("\n=== รายเคส (holdout) ===")
    for i in sorted(b):
        mark = []
        for m in ("top1_acceptable", "hit@3", "required_all_in_top3"):
            if b[i][m] is None:
                continue
            if b[i][m] != f[i][m]:
                mark.append(f"{m}: {b[i][m]}→{f[i][m]}")
        print(f"  {i:5s} {b[i]['name'][:34]:36s} {', '.join(mark) or 'เท่าเดิม'}")
        if mark:
            print(f"        เดิม  {' > '.join(b[i]['order'][:3])}")
            print(f"        ใหม่  {' > '.join(f[i]['order'][:3])}")

    RUN_OUT.write_text(json.dumps(
        {"note": "ผล holdout ครั้งเดียว · ความสอดคล้องกับเฉลยร่างของทีม"
                 " ไม่ใช่ accuracy ที่รับรองแล้ว · ห้ามปรับกฎจากผลนี้",
         "lock": lock, "embeddings_created": made[0], "gemini_calls": 0,
         "baseline_matches_system": same, "summary": summary,
         "criteria_results": results, "verdict": verdict, "results": out},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกผลลง {RUN_OUT.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["lock", "run"])
    a = ap.parse_args()
    with SessionLocal() as db:
        step_lock(db) if a.step == "lock" else step_run(db)


if __name__ == "__main__":
    main()
