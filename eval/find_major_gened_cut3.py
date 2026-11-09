"""
กฎตัดหมวดวิชาศึกษาทั่วไป **รุ่นที่ 3** — รัดกฎ 4ก ให้ต้องมีหลักฐานรายวิชา GE บนหน้า

    python -m eval.find_major_gened_cut3 --step cut
    python -m eval.find_major_gened_cut3 --step control
    python -m eval.find_major_gened_cut3 --step measure

ทำไมต้องมีรุ่นที่ 3
------------------
อ่านตรวจชิ้นที่ตัดด้วยกฎ 4ก ด้วยตา 10 ชิ้น (สุ่มด้วย seed 25691109) พบ **3 ชิ้นที่
ไม่ใช่ศึกษาทั่วไป** และตัวจำแนกอัตโนมัติมองไม่เห็นเพราะใช้สัญญาณตระกูลเดียวกับกฎตัด

    animation64.pdf น.71   "กลยุทธ์การสอนที่ใช้พัฒนาการเรียนรู้ด้านคุณธรรม จริยธรรม"
                           → มคอ.2 หมวด 4 ของหลักสูตรเอง
    atm.pdf น.134          ตารางความพึงพอใจของนักศึกษา (ค่าเฉลี่ย/ค่าความเบี่ยงเบน)
    attm65.pdf น.108       "ทรัพยากรการเรียนการสอนที่มีอยู่เดิม" → มคอ.2 หมวด 6

ทั้งสามหน้ามี **รหัสวิชา GE 0 และชื่อวิชา GE 0** กฎ 4ก ของรุ่น 2 จึงยิงจาก *คำว่า*
"หมวดวิชาศึกษาทั่วไป" ที่ปรากฏบนหน้านั้นเพียงอย่างเดียว ซึ่งคำนี้โผล่ในตารางโครงสร้าง
และการอ้างอิงข้ามหมวดได้ทั่วเล่ม — **สัญญาณอ่อนเกินกว่าจะอนุมานทั้งหน้า**

รุ่นที่ 3 แก้ **กฎทั่วไปที่เป็นสาเหตุ** ข้อเดียว: กฎ 4ก ต้องมี **หลักฐานรายวิชา GE
บนหน้า** คือรหัส `00xxxxx` หรือชื่อรายวิชา GE จึงจะอนุมานได้ · ไม่นับคำหัวข้อเพียงลำพัง
กฎ 1–3 (ระดับชิ้น) ไม่เปลี่ยน เพราะคำหัวข้อในชิ้นเป็นหลักฐานของชิ้นนั้นเอง
**ไม่มีข้อยกเว้นตามสาขาหรือ chunk_id ใด**
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.offered import is_offered
from app.services.program_match import _UNDERGRAD_ONLY, build_match_query, score_all_programs

from eval.find_major_gened_cut2 import (IMAGE_CASE, _YEAR, answers_of, cached,
                                        chunk_signals, ge_course_names, rank, score_pool)

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"
CUT_OUT = HERE / "gened_cut3.json"
MEASURE_OUT = HERE / "gened_cut3_measure.json"
RULE_VERSION = "gened_cut3/2569-11-09"
TABLE = "exp.gened_cut3"


def decide(sg: dict, pg: dict) -> tuple[str, bool, str]:
    """กฎ 1–3 เหมือนรุ่น 2 · กฎ 4ก รัดให้ต้องมีหลักฐานรายวิชา GE บนหน้า"""
    ge = bool(sg["ge_section"]) or sg["ge_codes"] > 0 or bool(sg["ge_names"])
    major = bool(sg["major_section"]) or sg["major_codes"] > 0
    base = (f"ชิ้น: GE[หัวข้อ {sg['ge_section'] or '-'} รหัส {sg['ge_codes']}"
            f" ชื่อวิชา {len(sg['ge_names'])}] สาขา[หัวข้อ {sg['major_section'] or '-'}"
            f" รหัส {sg['major_codes']}]")
    if ge and major:
        return "ผสม", False, f"คงไว้ (กฎ 1) — {base}"
    if ge:
        return "ศึกษาทั่วไปชัดเจน", True, f"ตัดออก (กฎ 2) — {base}"
    if major:
        return "เนื้อหาสาขา", False, f"คงไว้ (กฎ 3) — {base}"
    # กฎ 4ก รุ่น 3: ต้องมี "หลักฐานรายวิชา GE" บนหน้า ไม่ใช่แค่คำหัวข้อ
    page_ge_course = pg["ge_codes"] > 0 or bool(pg["ge_names"])
    page_major = bool(pg["major_section"]) or pg["major_codes"] > 0
    ctx = (f"หน้า: GE[รหัส {pg['ge_codes']} ชื่อวิชา {len(pg['ge_names'])}"
           f" หัวข้อ {pg['ge_section'] or '-'}] สาขา[รหัส {pg['major_codes']}"
           f" หัวข้อ {pg['major_section'] or '-'}]")
    if page_ge_course and not page_major:
        return ("ศึกษาทั่วไปชัดเจน", True,
                f"ตัดออก (กฎ 4ก รุ่น 3) — ชิ้นไม่มีสัญญาณ แต่หน้ามีรายวิชา GE จริง"
                f" และไม่มีรหัสคณะ · {ctx}")
    return ("ยังไม่แน่ใจ", False,
            f"คงไว้ (กฎ 4ข) — ชิ้นไม่มีสัญญาณ และหน้าไม่มีหลักฐานรายวิชา GE"
            f" (คำหัวข้อเพียงลำพังไม่พอ) · {ctx}")


def step_cut(db) -> None:
    names = ge_course_names(db)
    print(f"ชื่อรายวิชา GE ที่ดึงจากคลัง {len(names)} ชื่อ · กฎ {RULE_VERSION}")
    rows = db.execute(text(f"""
        select ch.id::text as cid, ch.document_id::text as did, ch.course_id::text as co,
               c.title, d.original_filename as fn, ch.page_number as pg, ch.content
        from course_chunks ch
        join courses c on c.id = ch.course_id
        left join course_documents d on d.id = ch.document_id
        where {_UNDERGRAD_ONLY}
    """)).mappings().all()
    page_text: dict[tuple, str] = {}
    for r in rows:
        k = (r["fn"], r["pg"])
        page_text[k] = page_text.get(k, "") + (r["content"] or "")
    page_sig = {k: chunk_signals(v, names) for k, v in page_text.items()}

    db.execute(text(f"drop table if exists {TABLE}"))
    db.execute(text(f"""
        create table {TABLE} (
            chunk_id uuid primary key, document_id uuid, course_id uuid not null,
            programme text not null, edition text not null, filename text,
            page_number int, grp text not null, cut boolean not null,
            rule_version text not null, decision text not null)
    """))
    db.commit()

    batch, tally = [], Counter()
    for r in rows:
        sg = chunk_signals(r["content"] or "", names)
        pg = page_sig.get((r["fn"], r["pg"]), chunk_signals("", names))
        grp, cut, why = decide(sg, pg)
        tally[(grp, cut)] += 1
        ym = _YEAR.search(r["title"] or "")
        batch.append({"c": r["cid"], "d": r["did"], "co": r["co"],
                      "p": _distinctive_name(r["title"]),
                      "e": ym.group(0) if ym else "ไม่ระบุปี", "f": r["fn"],
                      "pg": r["pg"], "g": grp, "cut": cut,
                      "rv": RULE_VERSION, "w": why})
    for i in range(0, len(batch), 500):
        db.execute(text(f"""insert into {TABLE} values
            (cast(:c as uuid), cast(:d as uuid), cast(:co as uuid), :p, :e, :f, :pg,
             :g, :cut, :rv, :w)"""), batch[i:i + 500])
    db.commit()

    print("\n=== ผลจำแนกทุกชิ้น (กฎรุ่น 3) ===")
    for (g, c), n in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {g:22s} {'ตัดออก' if c else 'คงไว้':8s} {n:5d}")
    n_cut = sum(n for (g, c), n in tally.items() if c)
    print(f"  รวมตัดออก {n_cut} จาก {len(batch)} ({100.0 * n_cut / len(batch):.1f}%)")

    print("\n=== เทียบรุ่น 2 กับรุ่น 3 ===")
    for r in db.execute(text(f"""
            select v2.cut as cut2, v3.cut as cut3, count(*)
            from {TABLE} v3 join exp.gened_cut2 v2 on v2.chunk_id = v3.chunk_id
            group by 1,2 order by 3 desc""")).all():
        print(f"  รุ่น 2 {'ตัด' if r[0] else 'คงไว้':6s} → รุ่น 3 {'ตัด' if r[1] else 'คงไว้':6s}"
              f"  {r[2]:5d}")

    CUT_OUT.write_text(json.dumps(
        {"note": "กฎตัดรุ่น 3 — กฎ 4ก ต้องมีหลักฐานรายวิชา GE บนหน้า",
         "rule_version": RULE_VERSION,
         "tally": {f"{g}|{'ตัด' if c else 'คงไว้'}": n for (g, c), n in tally.items()},
         "items": [{"chunk_id": b["c"], "document_id": b["d"], "programme": b["p"],
                    "edition": b["e"], "file": b["f"], "page": b["pg"],
                    "group": b["g"], "cut": b["cut"], "rule_version": b["rv"],
                    "decision": b["w"]} for b in batch]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึก {CUT_OUT.name}")


def step_control(db) -> None:
    checks = []

    def show(name: str, sql: str, ok_when) -> None:
        r = db.execute(text(sql)).first()
        ok = ok_when(r)
        checks.append((name, ok, tuple(r)))
        print(f"  {'ผ่าน' if ok else '** ไม่ผ่าน **':14s} {name} → {tuple(r)}")

    print("=== กรณีควบคุมของกฎรุ่น 3 ===")
    show("1 ชิ้นที่ทำให้วิทคอมชนะคำว่าศิลปะ (cs61 น.31) ต้องถูกตัดทั้ง 3 ชิ้น",
         f"select count(*), count(*) filter (where cut) from {TABLE}"
         " where filename='cs61.pdf' and page_number=31",
         lambda r: r[0] == 3 and r[1] == 3)
    show("2 ชิ้นที่รุ่น 1 คงไว้ (39 ชิ้น) ต้องยังคงไว้",
         f"select count(*), count(*) filter (where v3.cut) from exp.gened_cut v1"
         f" join {TABLE} v3 on v3.chunk_id=v1.chunk_id where not v1.cut",
         lambda r: r[1] == 0)
    show("3 it66 น.114 (เนื้อหาสาขา) ต้องคงไว้",
         f"select count(*), count(*) filter (where cut) from {TABLE}"
         " where filename='it66.pdf' and page_number=114",
         lambda r: r[1] == 0)
    show("4 ชิ้นรหัส GE ล้วน ต้องถูกตัดเกิน 90%",
         f"select count(*), count(*) filter (where v3.cut) from {TABLE} v3"
         " join course_chunks ch on ch.id=v3.chunk_id"
         " where ch.content ~ '(^|[^0-9])00[0-9]{5}([^0-9]|$)'"
         "   and ch.content !~ '(^|[^0-9])[1-9][0-9]{6}([^0-9]|$)'",
         lambda r: r[1] / max(r[0], 1) > 0.90)
    show("5 ชิ้นรหัสคณะล้วน ต้องไม่ถูกตัดเลย",
         f"select count(*), count(*) filter (where v3.cut) from {TABLE} v3"
         " join course_chunks ch on ch.id=v3.chunk_id"
         " where ch.content ~ '(^|[^0-9])[1-9][0-9]{6}([^0-9]|$)'"
         "   and ch.content !~ '(^|[^0-9])00[0-9]{5}([^0-9]|$)'",
         lambda r: r[1] == 0)
    print("\n  — กรณีควบคุมใหม่ จากข้อผิดพลาดที่อ่านเจอจริง —")
    for fn, pg, what in (("animation64.pdf", 71, "กลยุทธ์การสอนของหลักสูตร"),
                         ("atm.pdf", 134, "ตารางความพึงพอใจ"),
                         ("attm65.pdf", 108, "ทรัพยากรการเรียนการสอน")):
        show(f"6 {fn} น.{pg} ({what}) ต้องไม่ถูกตัด",
             f"select count(*), count(*) filter (where cut) from {TABLE}"
             f" where filename='{fn}' and page_number={pg}",
             lambda r: r[1] == 0)

    print("\n=== ความครอบคลุมรายสาขาหลังตัด (น้อยสุด 6 อันดับ) ===")
    for r in db.execute(text(f"""
            select programme, edition, count(*), count(*) filter (where not cut),
                   round(100.0*count(*) filter (where not cut)/count(*),1)
            from {TABLE} group by programme, edition order by 5 asc limit 6""")).all():
        print(f"  {r[0][:34]:36s} {r[1]:9s} {r[2]:5d} → {r[3]:5d} ({r[4]}%)")
    bad = [c for c in checks if not c[1]]
    print(f"\nสรุปกรณีควบคุม: ผ่าน {len(checks) - len(bad)}/{len(checks)}"
          + (f" · ไม่ผ่าน: {[c[0] for c in bad]}" if bad else ""))


ARMS = {"baseline": (None, False),
        "gened_cut3": (TABLE, False),
        "fill_reviewed_only+gened_cut3": (TABLE, "reviewed_only")}


def step_measure(db) -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"] + [IMAGE_CASE]
    tvec = {r.id: cached(_distinctive_name(r.title)) for r in db.execute(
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
    print(f"เคสที่วัด {len(cases)} · สาขาที่เปิดรับ {len(offered)} กลุ่ม · กฎ {RULE_VERSION}")

    out = {}
    for arm, (tbl, fill) in ARMS.items():
        t0 = time.time()
        per = []
        for c in cases:
            vec = cached(build_match_query(answers_of(c["answers"])))
            scored = rank(vec, score_pool(db, vec, tbl, fill), tvec)
            names = [shown(s["title"]) for s in scored]
            top3, acc = names[:3], c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per.append({"id": c["id"], "name": c["name"], "order": names,
                        "top1_acceptable": bool(names and names[0] in acc) if acc else None,
                        "hit@3": (any(n in acc for n in top3)) if acc else None,
                        "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                        "missing_from_ranking": sorted(offered - set(names)),
                        "all_scores": [{"name": shown(s["title"]),
                                        "score": round(s["score"], 4),
                                        "content": round(s["content_similarity"], 4),
                                        "title": round(s["title_similarity"], 4)}
                                       for s in scored]})
        out[arm] = {"seconds": round(time.time() - t0, 1), "cases": per}

    pv = cached(build_match_query(answers_of(IMAGE_CASE["answers"])))
    same = ({str(s["course_id"]): round(s["score"], 6) for s in score_pool(db, pv, None, False)}
            == {str(s["course_id"]): round(s["score"], 6) for s in score_all_programs(db, pv)})
    print(f"\nข้อตรวจควบคุม baseline = score_all_programs: {'ตรงกัน' if same else '** ไม่ตรง **'}")

    base = {x["id"]: x for x in out["baseline"]["cases"]}
    print("\n=== ความสอดคล้องกับเฉลยร่างของทีม ===")
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        print(f"\n  {metric}")
        for arm in ARMS:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None]
            print(f"    {arm:32s} {sum(1 for i in scope if cur[i][metric])}/{len(scope)}"
                  f" (ตัวหาร {len(scope)})")
        for arm in list(ARMS)[1:]:
            cur = {x["id"]: x for x in out[arm]["cases"]}
            scope = [i for i in base if cur[i][metric] is not None]
            better = [i for i in scope if not base[i][metric] and cur[i][metric]]
            worse = [i for i in scope if base[i][metric] and not cur[i][metric]]
            print(f"    {arm:32s} ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}"
                  f" · คงเดิม {len(scope) - len(better) - len(worse)}")

    print("\n=== อันดับที่เปลี่ยน ===")
    for arm in list(ARMS)[1:]:
        cur = {x["id"]: x for x in out[arm]["cases"]}
        moved = [i for i in base if base[i]["order"][:5] != cur[i]["order"][:5]]
        print(f"  {arm}: {len(moved)} เคส — {moved}")
    print("\n=== เคสในรูป ===")
    for arm in ARMS:
        x = next(y for y in out[arm]["cases"] if y["id"] == "image")
        print(f"  {arm:32s} {' > '.join(x['order'][:3])}")
    miss = {m for arm in ARMS for x in out[arm]["cases"] for m in x["missing_from_ranking"]}
    print(f"\nสาขาที่หลุดจากการจัดอันดับ: {sorted(miss) if miss else 'ไม่มี'}")

    MEASURE_OUT.write_text(json.dumps(
        {"note": "ความสอดคล้องกับเฉลยร่างของทีม · กฎรุ่น 3 · ใช้ embedding จากแคช",
         "rule_version": RULE_VERSION, "baseline_matches_system": same, "results": out},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกผลลง {MEASURE_OUT.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["cut", "control", "measure"])
    a = ap.parse_args()
    with SessionLocal() as db:
        {"cut": step_cut, "control": step_control, "measure": step_measure}[a.step](db)


if __name__ == "__main__":
    main()
