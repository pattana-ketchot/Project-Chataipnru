"""
ห้องทดลองสูตรจัดอันดับสาขา — เทียบสูตรปัจจุบันกับแนวทางใหม่บนฐานทดสอบ

    python -m eval.find_major_formula_lab --mode probe --profile image-case
    python -m eval.find_major_formula_lab --mode compare --cases A03,A14,A06,A12

**ไม่เรียก Gemini เลย** — ขั้นเขียนคำอธิบายไม่เกี่ยวกับอันดับ
**เรียก embedding ของ Ollama เท่าที่จำเป็น** แล้วเก็บแคชลงไฟล์ รันซ้ำไม่เสียเวลาอีก

ทำไมต้องมีไฟล์นี้แยก
--------------------
ตัวรันชุดทดสอบเห็นแค่ 3 การ์ดที่ API คืนมา จึงตอบไม่ได้ว่าสาขาที่ไม่ติดอันดับ
ได้คะแนนเท่าไร และตกรอบเพราะอะไร ไฟล์นี้เรียกฟังก์ชันเดิมของระบบตามลำดับเดิม
แล้วบันทึก **คะแนนของทุกสาขาก่อนคัดเลือก** พร้อมองค์ประกอบของคะแนน

ไม่แก้โค้ดระบบ — import ฟังก์ชันเดิมมาใช้ทั้งหมด สูตรใหม่คำนวณในไฟล์นี้เท่านั้น
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.llm_client import get_llm_connector
from app.services.offered import is_offered
from app.services.program_match import (_PCT_CEILING, _PCT_FLOOR, _TITLE_WEIGHT,
                                        _collapse_editions, _cosine, score_all_programs)
from app.services.web_compat import canonical_labels, label_of

HERE = Path(__file__).parent
CACHE_PATH = HERE / ".embed_cache.json"

# ช่องคำตอบที่เข้าสูตร แยกเป็นหมวดตามที่หน้าเว็บถาม
SCORED_FIELDS = ("favorite_subjects", "interests", "aptitudes", "career_goal")
FIELD_PREFIX = {
    "favorite_subjects": "ชอบวิชา ",
    "interests": "สนใจด้าน ",
    "aptitudes": "ถนัด ",
    "career_goal": "เป้าหมายอาชีพคือ ",
}

# โปรไฟล์จากภาพที่ผู้ใช้ส่งมา — รูปแบบเดียวกับที่หน้าเว็บส่งจริง
# (สายการเรียนเป็นรหัส ช่องอื่นเป็นข้อความบนปุ่ม)
IMAGE_CASE = {
    "track": "art-cal",
    "gender": "ไม่ต้องการระบุ",
    "subjects": ["ศิลปะ"],
    "interests": ["การออกแบบและสื่อสร้างสรรค์"],
    "skills": ["การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น"],
    "goals": ["ฟรีแลนซ์"],
    "environment": "ทำงานที่ไหนก็ได้",
}


# ── แคช embedding ────────────────────────────────────────────────────
class Embedder:
    def __init__(self, connector):
        self.connector = connector
        self.cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) \
            if CACHE_PATH.exists() else {}
        self.hits = self.misses = 0

    def __call__(self, s: str) -> list[float]:
        key = hashlib.sha256(s.encode("utf-8")).hexdigest()
        if key in self.cache:
            self.hits += 1
            return self.cache[key]
        self.misses += 1
        vec = self.connector.embed(s)
        self.cache[key] = vec
        return vec

    def save(self):
        CACHE_PATH.write_text(json.dumps(self.cache), encoding="utf-8")


def answers_of(payload: dict) -> dict:
    """แปลง payload ของหน้าเว็บเป็น answers แบบที่หลังบ้านใช้ (web_compat._recommend_major)"""
    return {
        "study_track": label_of("track", payload["track"]) if payload.get("track") else None,
        "favorite_subjects": canonical_labels("subjects", payload.get("subjects")),
        "interests": canonical_labels("interests", payload.get("interests")),
        "aptitudes": canonical_labels("skills", payload.get("skills")),
        "career_goal": canonical_labels("goals", payload.get("goals")),
        "work_environment": [label_of("environment", payload["environment"])]
        if payload.get("environment") else [],
    }


def field_texts(answers: dict) -> dict[str, str]:
    """ข้อความของแต่ละหมวดที่ตอบไว้ — ใช้ถ้อยคำเดียวกับที่ build_match_query ประกอบ"""
    out = {}
    for f in SCORED_FIELDS:
        values = answers.get(f) or []
        if values:
            out[f] = FIELD_PREFIX[f] + ", ".join(values)
    return out


def combined_text(answers: dict) -> str:
    """ข้อความรวมแบบสูตรปัจจุบัน (เทียบเท่า build_match_query)"""
    return " ".join(field_texts(answers).values())


# ── ข้อมูลประกอบของแต่ละสาขา ─────────────────────────────────────────
def programme_facets(db, embed) -> dict:
    """
    วัตถุประสงค์หลักสูตรและอาชีพหลังจบ — เฉพาะที่ผ่านการตรวจและเผยแพร่แล้ว

    ใช้ชั้น mko.v_live_list_items ซึ่งทุกรายการมีไฟล์และหน้าต้นทางกำกับ
    สาขาที่ยังไม่มีข้อมูลจะไม่มีคีย์ในนี้ และสูตรใหม่ต้อง **ไม่ลงโทษ** สาขานั้น
    """
    rows = db.execute(text("""
        select course_id::text, item_type, text
        from mko.v_live_list_items where item_type in ('objective', 'career')
    """)).all()
    by_course: dict[str, dict[str, list[str]]] = {}
    for cid, kind, body in rows:
        by_course.setdefault(cid, {}).setdefault(kind, []).append(body)
    out = {}
    for cid, kinds in by_course.items():
        out[cid] = {k: [embed(t) for t in texts] for k, texts in kinds.items()}
    return out


def best_sim(vec, vectors) -> float | None:
    """ความคล้ายกับรายการที่ใกล้ที่สุดในชุดนั้น — None เมื่อสาขานี้ไม่มีข้อมูลชุดนั้น"""
    if not vectors:
        return None
    return max(_cosine(vec, v) for v in vectors)


def rank_rows(db, embed, answers: dict) -> list[dict]:
    """
    คะแนนของทุกสาขาก่อนคัดเลือก ทั้งสูตรปัจจุบันและองค์ประกอบของสูตรใหม่

    ลำดับการคัดใช้ของเดิมทุกขั้น: ตัดบัณฑิตศึกษา (อยู่ใน score_all_programs) ·
    ตัดหลักสูตรที่ปิดรับ · ยุบฉบับซ้ำ
    """
    fields = field_texts(answers)
    field_vecs = {f: embed(t) for f, t in fields.items()}
    combined_vec = embed(combined_text(answers))

    # คะแนนเนื้อหาต่อสาขา — เรียกสูตรเดิมหนึ่งครั้งต่อเวกเตอร์
    content_all = {"__combined__": {r["course_id"]: r
                                    for r in score_all_programs(db, combined_vec)}}
    for f, v in field_vecs.items():
        content_all[f] = {r["course_id"]: r for r in score_all_programs(db, v)}

    titles = {r.id: r.title for r in db.execute(text(
        "select id, title from courses where is_active"
        " and title not like '%มหาบัณฑิต%' and title not like '%ดุษฎีบัณฑิต%'")).all()}
    title_vecs = {cid: embed(_distinctive_name(t)) for cid, t in titles.items()}
    facets = programme_facets(db, embed)

    rows = []
    for cid, row in content_all["__combined__"].items():
        title = row["title"]
        tvec = title_vecs[cid]
        base_content = row["score"]
        base_title = _cosine(combined_vec, tvec)
        rows.append({
            "course_id": str(cid), "title": title,
            "distinctive": _distinctive_name(title),
            "offered": is_offered(title),
            "base_content": round(base_content, 4),
            "base_title": round(base_title, 4),
            "base_blended": round((1 - _TITLE_WEIGHT) * base_content
                                  + _TITLE_WEIGHT * base_title, 4),
            "per_field": {
                f: {
                    "content": round(content_all[f][cid]["score"], 4),
                    "title": round(_cosine(field_vecs[f], tvec), 4),
                    "objective": (lambda s: round(s, 4) if s is not None else None)(
                        best_sim(field_vecs[f], (facets.get(str(cid)) or {}).get("objective"))),
                    "career": (lambda s: round(s, 4) if s is not None else None)(
                        best_sim(field_vecs[f], (facets.get(str(cid)) or {}).get("career"))),
                } for f in fields
            },
            "chunk_ids": [str(x) for x in row["chunk_ids"][:3]],
            "has_objective": "objective" in (facets.get(str(cid)) or {}),
            "has_career": "career" in (facets.get(str(cid)) or {}),
        })

    # ใช้ตัวกรองเดิมทุกขั้น
    kept = [r for r in rows if r["offered"]]
    kept.sort(key=lambda r: r["base_blended"], reverse=True)
    collapsed = _collapse_editions([{**r, "score": r["base_blended"]} for r in kept])
    keep_ids = {r["course_id"] for r in collapsed}
    return [r for r in rows if r["course_id"] in keep_ids]


# ── สูตรใหม่ ─────────────────────────────────────────────────────────
def _stats(values: list[float]) -> tuple[float, float]:
    n = len(values)
    if n == 0:
        return 0.0, 1.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    return mean, (var ** 0.5) or 1.0


def normalise_facets(rows: list[dict], fields: list[str]) -> dict:
    """
    ปรับคะแนนแต่ละด้านให้เทียบกันได้ ก่อนนำมาผสม

    ทำไมต้องปรับ
    -----------
    คะแนนของแต่ละด้านอยู่คนละช่วงโดยธรรมชาติ วัดจากเคสจากภาพ: ข้อความวัตถุประสงค์
    ของหลักสูตรได้ความคล้ายกับ "ถนัดการทำงานเป็นทีม" ถึง 0.72 ขณะที่คะแนนเนื้อหา
    ของทุกสาขาอยู่ราว 0.57-0.59 ถ้าเอามาเฉลี่ยกันดิบ ๆ สาขาที่ "มีวัตถุประสงค์
    เผยแพร่แล้ว" จะได้เปรียบทันทีโดยไม่เกี่ยวกับความเหมาะสม ซึ่งเป็นการลงโทษ
    สาขาที่ข้อมูลยังขาดในทางกลับกัน

    วิธีแก้: เทียบแต่ละด้าน **ภายในด้านเดียวกัน** โดยหักค่าเฉลี่ยแล้วหารส่วนเบี่ยงเบน
    ของสาขาที่มีข้อมูลด้านนั้น · ผลคือทุกด้านมีค่าเฉลี่ยศูนย์ การไม่มีข้อมูลด้านหนึ่ง
    จึงไม่ได้เปรียบและไม่เสียเปรียบ
    """
    out = {}
    for f in fields:
        for facet in ("content", "title", "objective", "career"):
            vals = [r["per_field"][f][facet] for r in rows
                    if r["per_field"][f].get(facet) is not None]
            out[(f, facet)] = _stats(vals)
    return out


def candidate_score(row, weights, fields, norm=None, field_weights=None):
    """
    คะแนนของสูตรที่เสนอ

    หลักที่สูตรนี้ยึด
      1. **แยกเทียบทีละหมวดคำตอบ** แล้วค่อยรวม ไม่ยุบคำตอบทุกข้อเป็นข้อความเดียว
      2. **ไม่ลงโทษสาขาที่ข้อมูลยังขาด** — ถ่วงน้ำหนักเฉพาะด้านที่สาขานั้นมีข้อมูล
         แล้วหารด้วยผลรวมน้ำหนักที่ใช้จริง
      3. **ชื่อหลักสูตรเป็นเพียงด้านหนึ่ง** ไม่ใช่ครึ่งหนึ่งของคะแนน
      4. ไม่ใช้สถานะ "คำอธิบายไม่ผ่านด่านตรวจ" เป็นตัวลดอันดับ (ไม่ได้อ่านค่านั้นเลย)
    """
    per_field = {}
    for f in fields:
        sims = row["per_field"].get(f)
        if not sims:
            continue
        num = den = 0.0
        used = {}
        for facet, w in weights.items():
            s = sims.get(facet)
            if s is None:
                continue
            if norm is not None:
                mean, std = norm[(f, facet)]
                s = (s - mean) / std
            num += w * s
            den += w
            used[facet] = round(s, 4)
        if den == 0:
            continue
        per_field[f] = {"score": num / den, "facets": used}
    if not per_field:
        return 0.0, {}
    fw = field_weights or {}
    num = sum(fw.get(f, 1.0) * v["score"] for f, v in per_field.items())
    den = sum(fw.get(f, 1.0) for f in per_field)
    return num / den, per_field


def discriminative_weights(rows, weights, fields, norm) -> dict:
    """
    ให้น้ำหนักหมวดคำตอบตามว่ามัน "แยกสาขาออกจากกันได้แค่ไหน" ในโปรไฟล์นี้

    หมวดที่ทุกสาขาได้คะแนนพอ ๆ กันไม่ได้บอกอะไร (เช่น "ถนัดทำงานเป็นทีม" ซึ่ง
    เอกสารทุกเล่มพูดถึง) ส่วนหมวดที่คะแนนกระจายกว้างคือหมวดที่แยกได้จริง
    ใช้ส่วนเบี่ยงเบนของคะแนนรายหมวดข้ามสาขาเป็นน้ำหนัก

    **ไม่ใช่การ hardcode ว่าคำไหนต้องได้สาขาไหน** — น้ำหนักคำนวณจากข้อมูลของ
    โปรไฟล์นั้นเอง และเปลี่ยนไปตามคำตอบที่นักเรียนเลือก
    """
    out = {}
    for f in fields:
        vals = []
        for r in rows:
            s, detail = candidate_score(r, weights, [f], norm)
            if detail:
                vals.append(s)
        _, std = _stats(vals)
        out[f] = std
    return out


VARIANTS = {
    "V1 แยกหมวด (ดิบ)":        dict(facets={"content": .55, "title": .20, "objective": .15, "career": .10}, norm=False, disc=False),
    "V2 แยกหมวด + ปรับฐาน":    dict(facets={"content": .55, "title": .20, "objective": .15, "career": .10}, norm=True,  disc=False),
    "V3 + ถ่วงหมวดที่แยกได้":   dict(facets={"content": .55, "title": .20, "objective": .15, "career": .10}, norm=True,  disc=True),
    "V4 ลดน้ำหนักชื่อ":         dict(facets={"content": .60, "title": .10, "objective": .18, "career": .12}, norm=True,  disc=True),
    "V5 ไม่ใช้ชื่อเลย":         dict(facets={"content": .65, "objective": .20, "career": .15}, norm=True,  disc=True),
    # คุมกลุ่ม: เปลี่ยน "เฉพาะการแยกหมวด" โดยคงน้ำหนักเดิมของสูตรปัจจุบัน (เนื้อหา/ชื่อ 50:50)
    # ใช้แยกผลของการแยกหมวด ออกจากผลของการเปลี่ยนน้ำหนัก
    "V6 แยกหมวด น้ำหนักเดิม":   dict(facets={"content": .50, "title": .50}, norm=False, disc=False),
    "V7 แยกหมวด+ถ่วง น้ำหนักเดิม": dict(facets={"content": .50, "title": .50}, norm=True, disc=True),
    "V8 เดิม+หลักฐานเสริม":     dict(facets={"content": .40, "title": .40, "objective": .12, "career": .08}, norm=True, disc=True),
}


def rank_with(rows, spec, fields):
    norm = normalise_facets(rows, fields) if spec["norm"] else None
    fw = discriminative_weights(rows, spec["facets"], fields, norm) if spec["disc"] else None
    scored = []
    for r in rows:
        s, detail = candidate_score(r, spec["facets"], fields, norm, fw)
        scored.append((s, r, detail))
    scored.sort(key=lambda x: -x[0])
    return scored, fw


def to_percent(score: float) -> int:
    ratio = (score - _PCT_FLOOR) / (_PCT_CEILING - _PCT_FLOOR)
    return max(0, min(100, round(ratio * 100)))


# ── โหมดทำงาน ────────────────────────────────────────────────────────
def probe(db, embed, payload: dict, label: str) -> dict:
    answers = answers_of(payload)
    rows = rank_rows(db, embed, answers)
    print(f"=== โปรไฟล์: {label} ===")
    print("ข้อความที่เข้าสูตร (รวม):", combined_text(answers))
    for f, t in field_texts(answers).items():
        print(f"   {f:18s} {t}")
    print()
    rows.sort(key=lambda r: r["base_blended"], reverse=True)
    print(f"{'สาขา':44s} {'เนื้อหา':>8s} {'ชื่อ':>8s} {'ผสม':>8s} {'%':>4s}  ข้อมูลที่มี")
    for r in rows:
        have = ("วัตถุประสงค์" if r["has_objective"] else "—") + "/" + \
               ("อาชีพ" if r["has_career"] else "—")
        print(f"  {r['distinctive'][:42]:44s} {r['base_content']:8.4f} {r['base_title']:8.4f}"
              f" {r['base_blended']:8.4f} {to_percent(r['base_blended']):4d}  {have}")
    return {"label": label, "answers": answers, "rows": rows}


def compare(db, embed, cases: list[dict]) -> list[dict]:
    out = []
    for case in cases:
        answers = answers_of(case["answers"])
        rows = rank_rows(db, embed, answers)
        fields = list(field_texts(answers))
        entry = {"id": case["id"], "name": case["name"],
                 "acceptable": case["acceptable_programmes"],
                 "required": case["required_programmes"], "rank": {}, "detail": {}}
        base = sorted(rows, key=lambda r: r["base_blended"], reverse=True)
        entry["rank"]["baseline"] = [r["distinctive"] for r in base]
        entry["detail"]["baseline"] = [
            {"programme": r["distinctive"], "content": r["base_content"],
             "title": r["base_title"], "blended": r["base_blended"]} for r in base[:5]]
        for name, spec in VARIANTS.items():
            scored, fw = rank_with(rows, spec, fields)
            entry["rank"][name] = [r["distinctive"] for _, r, _ in scored]
            entry["detail"][name] = {
                "field_weights": {k: round(v, 4) for k, v in (fw or {}).items()},
                "top": [{"programme": r["distinctive"], "score": round(s, 4),
                         "per_field": {f: {"score": round(v["score"], 4), "facets": v["facets"]}
                                       for f, v in d.items()}}
                        for s, r, d in scored[:4]]}
        out.append(entry)
    return out


def matches(name: str, wanted: list[str]) -> bool:
    """เทียบชื่อสาขาแบบเดียวกับตัวรันชุดทดสอบ (เฉลยตัดคำนำหน้า 'สาขาวิชา' ออกแล้ว)"""
    return any(w == name or w in name or name in w for w in wanted)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["probe", "compare"], default="probe")
    ap.add_argument("--cases", default="")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    connector = get_llm_connector()
    embed = Embedder(connector)
    result = None
    try:
        with SessionLocal() as db:
            if args.mode == "probe":
                result = probe(db, embed, IMAGE_CASE, "เคสจากภาพ (ศิลปะ/ออกแบบ/ทีม/ฟรีแลนซ์)")
            else:
                doc = json.loads((HERE / "find_major_cases.json").read_text(encoding="utf-8"))
                want = [c.strip() for c in args.cases.split(",") if c.strip()]
                cases = [c for c in doc["cases"] if c["id"] in want]
                result = compare(db, embed, cases)
                print(f"{'เคส':6s} {'สูตร':16s} {'อันดับ 1':38s} ตรงเฉลยร่าง")
                for e in result:
                    for name, order in e["rank"].items():
                        ok = matches(order[0], e["acceptable"]) if e["acceptable"] else None
                        mark = "  —  " if ok is None else ("ตรง " if ok else "ไม่ตรง")
                        print(f"  {e['id']:6s} {name:16s} {order[0][:36]:38s} {mark}")
                    print()
    finally:
        embed.save()
        print(f"\nembedding: ใช้แคช {embed.hits} ครั้ง · เรียกใหม่ {embed.misses} ครั้ง")

    if args.out and result is not None:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
        print("เก็บผลดิบไว้ที่", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
