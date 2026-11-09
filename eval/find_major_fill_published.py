"""
ทดลองเติมเฉพาะวัตถุประสงค์/อาชีพ **ที่ผ่านการตรวจและเผยแพร่แล้ว** เข้าชุดจัดอันดับ

    python -m eval.find_major_fill_published --step build
    python -m eval.find_major_fill_published --step verify
    python -m eval.find_major_fill_published --step tune
    python -m eval.find_major_fill_published --step api --cases image,A14,A05,A09

ต่างจาก `find_major_corpus_lab.py` อย่างไร
-----------------------------------------
ห้องทดลองชุดก่อนวัดหกแขนเพื่อหาว่าอะไรมีผล รอบนี้เอาแขนเดียวที่ **ไม่ต้องรออนุมัติอะไร**
มาทำให้ตรวจย้อนกลับได้จริง จึงเพิ่มสามอย่างที่ชุดก่อนไม่มี

1. **ที่มาครบทุกรายการ** — ชื่อไฟล์ หน้าเริ่ม-หน้าจบ document_id publication_id ผู้ตรวจ
   และลำดับในชุด · รายการที่หลักฐานไม่ครบ **ไม่ถูกเติม** แต่ถูกรายงาน
2. **ไม่ข้ามฉบับ** — ตรวจว่าเอกสารต้นทางของรายการเป็นเอกสารของหลักสูตรฉบับนั้นจริง
   ถ้าอ้างข้ามฉบับ จะไม่เติมและรายงาน · ไม่คัดลอกรายการของฉบับเก่าไปให้ฉบับใหม่
3. **ตรวจวงจรข้อมูล** (`--step verify`) — ถ้าข้อมูลที่เผยแพร่ถูกแก้ ถอน หรือเผยแพร่ใหม่
   ขั้นนี้ต้องเห็น ไม่ใช้ของเก่าค้างเงียบ ๆ

ข้อที่ยึดไว้
    - **ไม่ใช้รายการสถานะ candidate** และไม่เปลี่ยนสถานะอนุมัติแทนผู้ตรวจ
    - ไม่แก้สูตร ไม่แก้แบบสอบถาม ไม่แก้เฉลย
    - ไม่ลบหรือแก้ `course_chunks` — คลังที่แชตใช้ค้นหาเป็นชุดเดิมทั้งหมด
    - ใช้ embedding จากแคชเมื่อข้อความซ้ำ
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name, degree_level_of
from app.services.llm_client import get_llm_connector
from app.services.offered import is_offered
from app.services.program_match import (CHUNKS_PER_COURSE, _TITLE_WEIGHT, _UNDERGRAD_ONLY,
                                        _collapse_editions, _cosine, build_match_query,
                                        score_all_programs)
from app.services.web_compat import canonical_labels, label_of

HERE = Path(__file__).parent
CACHE_PATH = HERE / ".embed_cache.json"
CASES_PATH = HERE / "find_major_cases.json"
TUNE_OUT = HERE / "fill_published_tune.json"
BUILD_OUT = HERE / "fill_published_build.json"
VERIFY_OUT = HERE / "fill_published_verify.json"

# คำนำหน้าที่ใส่ให้ข้อความสั้นมีบริบทพอจะเทียบได้ — ถ้อยคำเดียวกับหัวข้อในเล่ม มคอ.2
PREFIX = {"career": "อาชีพที่สามารถประกอบได้ ",
          "objective": "วัตถุประสงค์ของหลักสูตร "}


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


class Embedder:
    def __init__(self, connector):
        self.connector = connector
        self.cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) \
            if CACHE_PATH.exists() else {}
        self.hits = self.misses = 0

    def __call__(self, s: str) -> list[float]:
        key = sha(s)
        if key in self.cache:
            self.hits += 1
            return self.cache[key]
        self.misses += 1
        self.cache[key] = self.connector.embed(s)
        return self.cache[key]

    def save(self):
        CACHE_PATH.write_text(json.dumps(self.cache), encoding="utf-8")
        print(f"แคช embedding: ใช้ซ้ำ {self.hits} ครั้ง เรียกใหม่ {self.misses} ครั้ง")


# ── อ่านรายการที่เผยแพร่แล้ว พร้อมที่มา ─────────────────────────────
_LIVE_SQL = f"""
    select l.publication_id::text, l.course_id::text, l.course_title, l.item_type, l.seq,
           l.text, l.document_id::text, l.source_filename, l.page_start, l.page_end,
           l.reviewed_by,
           d.course_id::text as doc_course_id
    from mko.v_live_list_items l
    join courses c on c.id = l.course_id
    left join course_documents d on d.id = l.document_id
    where {_UNDERGRAD_ONLY} and l.item_type in ('objective', 'career')
    order by l.course_title, l.item_type, l.seq
"""


def read_live(db) -> tuple[list[dict], list[dict]]:
    """คืน (รายการที่เติมได้, รายการที่กันออกพร้อมเหตุผล) — ไม่เดา ไม่เติมที่หลักฐานไม่ครบ"""
    keep, drop = [], []
    for r in db.execute(text(_LIVE_SQL)).mappings().all():
        row = dict(r)
        body = (row["text"] or "").strip()
        level = degree_level_of(row["course_title"] or "")
        reasons = []
        if not body:
            reasons.append("ไม่มีข้อความของรายการ")
        if not row["source_filename"]:
            reasons.append("ไม่มีชื่อไฟล์ต้นทาง")
        if row["page_start"] is None or row["page_end"] is None:
            reasons.append("ไม่มีเลขหน้าต้นทาง")
        if not row["document_id"]:
            reasons.append("ไม่มี document_id ต้นทาง")
        if not row["reviewed_by"]:
            reasons.append("ไม่มีผู้ตรวจรับ")
        if level is None:
            reasons.append("ระบุระดับปริญญาจากชื่อหลักสูตรไม่ได้")
        # ห้ามอ้างเอกสารของฉบับอื่น — รายการต้องมาจากเล่มของหลักสูตรฉบับนั้นเอง
        if row["document_id"] and row["doc_course_id"] \
                and row["doc_course_id"] != row["course_id"]:
            reasons.append(f"เอกสารต้นทางเป็นของหลักสูตรอื่น ({row['doc_course_id'][:8]})")
        if row["document_id"] and not row["doc_course_id"]:
            reasons.append("หา course_id ของเอกสารต้นทางไม่ได้")

        row["degree_level"] = level
        row["body"] = body
        row["content"] = PREFIX[row["item_type"]] + body
        row["text_sha"] = sha(body)
        if reasons:
            row["reasons"] = reasons
            drop.append(row)
        else:
            keep.append(row)
    return keep, drop


def step_build(db, embed: Embedder) -> None:
    keep, drop = read_live(db)
    print(f"รายการที่เผยแพร่แล้วทั้งหมด {len(keep) + len(drop)} รายการ"
          f" · เติมได้ {len(keep)} · กันออก {len(drop)}")

    db.execute(text("drop table if exists exp.fill_published"))
    db.execute(text("""
        create table exp.fill_published (
            id              bigserial primary key,
            -- ต้องเป็น uuid เพื่อให้ UNION กับ course_chunks.id ได้ตรงชนิด และให้เส้นทาง
            -- หาที่มาของหลักฐานในเส้นทาง API ค้นด้วยคีย์เดียวกันได้
            chunk_uuid      uuid not null unique default gen_random_uuid(),
            publication_id  uuid not null,
            course_id       uuid not null,
            course_title    text not null,
            degree_level    text not null,
            item_type       text not null,
            seq             smallint not null,
            body            text not null,
            content         text not null,
            text_sha        text not null,
            embed_text_sha  text not null,
            document_id     uuid not null,
            source_filename text not null,
            page_start      int not null,
            page_end        int not null,
            reviewed_by     text not null,
            embedding       public.vector(1024),
            unique (course_id, item_type, seq)
        )
    """))
    db.commit()

    for row in keep:
        vec = embed(row["content"])
        db.execute(text("""
            insert into exp.fill_published
                (publication_id, course_id, course_title, degree_level, item_type, seq,
                 body, content, text_sha, embed_text_sha, document_id, source_filename,
                 page_start, page_end, reviewed_by, embedding)
            values (cast(:pub as uuid), cast(:cid as uuid), :title, :lvl, :it, :seq,
                    :body, :content, :tsha, :tsha, cast(:doc as uuid), :fn,
                    :ps, :pe, :rv, cast(:emb as vector))
        """), {"pub": row["publication_id"], "cid": row["course_id"],
               "title": row["course_title"], "lvl": row["degree_level"],
               "it": row["item_type"], "seq": row["seq"], "body": row["body"],
               "content": row["content"], "tsha": row["text_sha"],
               "doc": row["document_id"], "fn": row["source_filename"],
               "ps": row["page_start"], "pe": row["page_end"],
               "rv": row["reviewed_by"], "emb": str(vec)})
    db.commit()
    embed.save()

    print("\n=== รายการที่เติม แยกตามหลักสูตรและฉบับ ===")
    for r in db.execute(text("""
            select course_title, degree_level, item_type, count(*),
                   string_agg(distinct source_filename, ',') as files,
                   min(page_start) as p1, max(page_end) as p2,
                   string_agg(distinct reviewed_by, ',') as reviewers
            from exp.fill_published
            group by course_title, degree_level, item_type
            order by course_title, item_type""")).all():
        print(f"  {r[0][:50]:52s} {r[1]:12s} {r[2]:10s} {r[3]:2d} รายการ"
              f"  {r[4]:22s} น.{r[5]}-{r[6]}  ผู้ตรวจ {r[7]}")

    if drop:
        print("\n=== รายการที่ไม่เติม เพราะหลักฐานไม่ครบ ===")
        for row in drop:
            print(f"  {row['course_title'][:46]:48s} {row['item_type']:10s} seq {row['seq']:2d}"
                  f"  → {' · '.join(row['reasons'])}")
    else:
        print("\n=== รายการที่ไม่เติม: ไม่มี — ทุกรายการที่เผยแพร่มีหลักฐานครบ ===")

    print("\n=== ผู้ตรวจรับของรายการที่เติม ===")
    for r in db.execute(text("""select reviewed_by, count(*) from exp.fill_published
                                group by reviewed_by order by count(*) desc""")).all():
        kind = ("คนตรวจ" if str(r[0]).startswith("human:")
                else "ตรวจอัตโนมัติจากเอกสารที่ตรงกัน" if str(r[0]).startswith("auto:")
                else "** ค่าผู้ตรวจไม่เข้ารูปแบบที่รู้จัก **")
        print(f"  {r[0][:40]:42s} {r[1]:3d} รายการ  ({kind})")

    # หลักสูตรที่เปิดรับแต่ยังไม่มีข้อมูลเผยแพร่ — ต้องรายงาน ไม่ปล่อยให้หายเงียบ
    #
    # แยกสองอย่างให้ชัด: "ไม่มีฉบับไหนมีเลย" คือข้อมูลขาดจริง · "มีบางฉบับ" คือข้อมูลมี
    # แต่ผูกกับฉบับที่สูตรอาจไม่เลือกใช้ · **ไม่คัดลอกข้ามฉบับให้** เพราะจะเท่ากับอ้าง
    # ข้อมูลของเล่มหนึ่งเป็นของอีกเล่ม
    print("\n=== ความครอบคลุมของข้อมูลที่เผยแพร่ รายสาขาที่เปิดรับ ===")
    rows = db.execute(text(f"""
        select c.title,
               (select count(*) from exp.fill_published f
                 where f.course_id = c.id and f.item_type='objective') as nobj,
               (select count(*) from exp.fill_published f
                 where f.course_id = c.id and f.item_type='career') as ncar
        from courses c where {_UNDERGRAD_ONLY} order by c.title
    """)).all()
    groups: dict[str, list] = {}
    for r in rows:
        if is_offered(r[0]):
            groups.setdefault(_distinctive_name(r[0]), []).append(r)
    for name, items in sorted(groups.items()):
        tot_o = sum(i[1] for i in items)
        tot_c = sum(i[2] for i in items)
        detail = " · ".join(f"{i[0][-12:].strip('() ')}: วัตถุ {i[1]} อาชีพ {i[2]}"
                            for i in items) if len(items) > 1 else ""
        gap = [x for x, n in (("วัตถุประสงค์", tot_o), ("อาชีพ", tot_c)) if n == 0]
        flag = f"** ไม่มีเลย: {' และ '.join(gap)} **" if gap else "ครบทั้งสองชนิด"
        print(f"  {name[:40]:42s} วัตถุ {tot_o:2d} อาชีพ {tot_c:2d}  {flag}")
        if detail:
            print(f"      แยกฉบับ — {detail}")

    BUILD_OUT.write_text(json.dumps({
        "note": "ชุดเติมเฉพาะรายการที่ผ่านการตรวจและเผยแพร่แล้ว พร้อมที่มาเพื่อตรวจย้อนกลับ",
        "filled": [{k: v for k, v in r.items() if k != "text"} for r in keep],
        "excluded": [{k: v for k, v in r.items() if k != "text"} for r in drop],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกที่มาลง {BUILD_OUT.name}")


def step_verify(db) -> None:
    """
    ตรวจว่าชุดทดลองยังตรงกับข้อมูลที่เผยแพร่อยู่จริง

    สามอย่างที่ต้องจับได้ และจับด้วยอะไร
        แก้ข้อความ    → `text_sha` ของรายการเดิมเปลี่ยน (และ embedding ที่เก็บไว้กลายเป็นของเก่า)
        ถอนออก        → มีแถวในชุดทดลองที่ไม่มีในข้อมูลเผยแพร่แล้ว
        เผยแพร่ใหม่    → `publication_id` เปลี่ยน หรือมีรายการใหม่ที่ชุดทดลองไม่มี
    """
    live, dropped = read_live(db)
    have = {(r[0], r[1], r[2]): dict(publication_id=r[3], text_sha=r[4],
                                     embed_text_sha=r[5], has_vec=r[6])
            for r in db.execute(text("""
                select course_id::text, item_type, seq, publication_id::text,
                       text_sha, embed_text_sha, (embedding is not null)
                from exp.fill_published""")).all()}
    want = {(r["course_id"], r["item_type"], r["seq"]): r for r in live}

    added = sorted(set(want) - set(have))
    removed = sorted(set(have) - set(want))
    changed, republished, stale_vec = [], [], []
    for k in sorted(set(want) & set(have)):
        if want[k]["text_sha"] != have[k]["text_sha"]:
            changed.append(k)
        elif want[k]["publication_id"] != have[k]["publication_id"]:
            republished.append(k)
        if have[k]["text_sha"] != have[k]["embed_text_sha"] or not have[k]["has_vec"]:
            stale_vec.append(k)

    def show(title: str, keys: list, note: str) -> None:
        print(f"\n{title}: {len(keys)} รายการ")
        if keys:
            print(f"  {note}")
        for cid, it, seq in keys[:12]:
            src = want.get((cid, it, seq)) or {}
            name = src.get("course_title") or "(ถอนออกแล้ว)"
            print(f"    {name[:46]:48s} {it:10s} seq {seq}")
        if len(keys) > 12:
            print(f"    … อีก {len(keys) - 12} รายการ")

    print("=== ตรวจวงจรข้อมูล: ชุดทดลอง เทียบ ข้อมูลที่เผยแพร่ตอนนี้ ===")
    show("รายการใหม่ที่ยังไม่เข้าชุดทดลอง", added, "ต้องรัน --step build ใหม่ก่อนใช้ผล")
    show("รายการที่ถูกถอนออกแต่ยังค้างในชุดทดลอง", removed,
         "ต้องรัน --step build ใหม่ — ผลที่ได้จากชุดนี้ใช้ข้อมูลที่ถอนแล้ว")
    show("รายการที่ข้อความถูกแก้", changed, "embedding ที่เก็บไว้เป็นของข้อความเดิม")
    show("รายการที่เผยแพร่ใหม่ (ข้อความเดิม)", republished,
         "ข้อความไม่เปลี่ยน แต่รอบการเผยแพร่เปลี่ยน")
    show("รายการที่ embedding ไม่ตรงกับข้อความที่เก็บไว้", stale_vec,
         "ต้องคำนวณ embedding ใหม่")

    ok = not (added or removed or changed or republished or stale_vec)
    print(f"\nสรุป: {'ชุดทดลองตรงกับข้อมูลที่เผยแพร่ ใช้ผลได้' if ok else '** ชุดทดลองไม่ตรง ต้อง build ใหม่ก่อนใช้ผล **'}")
    print(f"รายการที่เผยแพร่แต่หลักฐานไม่ครบ (ไม่ถูกเติมตั้งแต่ต้น): {len(dropped)}")

    VERIFY_OUT.write_text(json.dumps({
        "in_sync": ok, "added": added, "removed": removed, "changed": changed,
        "republished": republished, "stale_embedding": stale_vec,
        "excluded_incomplete_evidence": len(dropped),
    }, ensure_ascii=False, indent=1), encoding="utf-8")


# ── ให้คะแนน: สูตรเดิมทุกบรรทัด ต่างเฉพาะชุดชิ้นข้อความ ─────────────
def score_pool(db, vec: list[float], with_fill: bool) -> list[dict]:
    src = f"""
        select ch.course_id, ch.id::text as chunk_id, ch.embedding
        from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY}
    """
    if with_fill:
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
        where r.rn <= :k
        group by r.course_id, c.title
        order by score desc
    """), {"q": str(vec), "k": CHUNKS_PER_COURSE}).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids)} for r in rows]


def rank(vec: list[float], scored: list[dict], titles: dict) -> list[dict]:
    for s in scored:
        s["content_similarity"] = s["score"]
        s["title_similarity"] = _cosine(vec, titles[s["course_id"]])
        s["score"] = (1 - _TITLE_WEIGHT) * s["content_similarity"] \
            + _TITLE_WEIGHT * s["title_similarity"]
    scored.sort(key=lambda s: s["score"], reverse=True)
    scored = [s for s in scored if is_offered(s["title"])]
    return _collapse_editions(scored)


def answers_of(payload: dict) -> dict:
    return {
        "study_track": label_of("track", payload["track"]) if payload.get("track") else None,
        "favorite_subjects": canonical_labels("subjects", payload.get("subjects")),
        "interests": canonical_labels("interests", payload.get("interests")),
        "aptitudes": canonical_labels("skills", payload.get("skills")),
        "career_goal": canonical_labels("goals", payload.get("goals")),
        "work_environment": [label_of("environment", payload["environment"])]
        if payload.get("environment") else [],
    }


def card_names(db):
    """ชื่อที่เฉลยใช้คือชื่อการ์ด — แปลงผ่านความสัมพันธ์เดียวกับแพตช์จับคู่สาขา"""
    alias = {}
    for r in db.execute(text("""select s.title as card, c.title as corpus
                                from web.site_courses s join courses c on c.id = s.course_id
                                where s.is_published""")).all():
        a, b = _distinctive_name(r.card), _distinctive_name(r.corpus)
        if a != b:
            alias[b] = a
    return lambda t: alias.get(_distinctive_name(t), _distinctive_name(t))


def step_tune(db, embed: Embedder) -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"]
    shown = card_names(db)
    titles = {r.id: embed(_distinctive_name(r.title))
              for r in db.execute(
                  text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}
    offered = {shown(r.title) for r in
               db.execute(text(f"select title from courses c where {_UNDERGRAD_ONLY}")).all()
               if is_offered(r.title)}
    print(f"เคสชุดปรับค่าที่นับคะแนน {len(cases)} เคส · สาขาที่เปิดรับ {len(offered)} กลุ่ม")

    out = {}
    for arm, with_fill in (("baseline", False), ("fill_published", True)):
        t0 = time.time()
        per = []
        for c in cases:
            answers = answers_of(c["answers"])
            qtext = build_match_query(answers)
            vec = embed(qtext)
            scored = rank(vec, score_pool(db, vec, with_fill), titles)
            names = [shown(s["title"]) for s in scored]
            top3, acc = names[:3], c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per.append({
                "id": c["id"], "name": c["name"], "query_text": qtext,
                "top1_acceptable": bool(names and names[0] in acc),
                "hit@3": any(n in acc for n in top3),
                "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                "order": names,
                "missing_from_ranking": sorted(offered - set(names)),
                "all_scores": [{"name": shown(s["title"]), "score": round(s["score"], 4),
                                "content": round(s["content_similarity"], 4),
                                "title": round(s["title_similarity"], 4),
                                "used_published": sum(
                                    1 for i in s["chunk_ids"][:CHUNKS_PER_COURSE]
                                    if str(i).startswith("pub:"))}
                               for s in scored],
            })
        out[arm] = {"seconds": round(time.time() - t0, 1), "cases": per}

    # ── ข้อตรวจควบคุม: baseline ต้องเท่าฟังก์ชันจริงของระบบ ──
    pv = embed(build_match_query({"favorite_subjects": ["ศิลปะ"],
                                  "interests": ["การออกแบบและสื่อสร้างสรรค์"],
                                  "aptitudes": [], "career_goal": ["ฟรีแลนซ์"]}))
    same = ({str(s["course_id"]): round(s["score"], 6) for s in score_pool(db, pv, False)}
            == {str(s["course_id"]): round(s["score"], 6) for s in score_all_programs(db, pv)})
    print(f"\nข้อตรวจควบคุม: baseline ตรงกับ score_all_programs ของระบบ"
          f" → {'ตรงกัน' if same else '** ไม่ตรง **'}")

    b = {x["id"]: x for x in out["baseline"]["cases"]}
    f = {x["id"]: x for x in out["fill_published"]["cases"]}
    for metric in ("top1_acceptable", "hit@3", "required_all_in_top3"):
        scope = [cid for cid in b if b[cid][metric] is not None]
        nb = sum(1 for cid in scope if b[cid][metric])
        nf = sum(1 for cid in scope if f[cid][metric])
        better = [cid for cid in scope if not b[cid][metric] and f[cid][metric]]
        worse = [cid for cid in scope if b[cid][metric] and not f[cid][metric]]
        print(f"\n--- {metric} ---")
        print(f"  baseline {nb}/{len(scope)} → fill_published {nf}/{len(scope)}")
        print(f"  ดีขึ้น {better or 'ไม่มี'} · แย่ลง {worse or 'ไม่มี'}"
              f" · คงเดิม {len(scope) - len(better) - len(worse)} เคส")

    print("\n--- ลำดับที่เปลี่ยน (รวมเคสที่ตัวชี้วัดเท่าเดิม) ---")
    moved = 0
    for cid in b:
        if b[cid]["order"][:5] == f[cid]["order"][:5]:
            continue
        moved += 1
        print(f"  {cid} {b[cid]['name'][:38]}")
        print(f"     เดิม  {' > '.join(b[cid]['order'][:5])}")
        print(f"     ใหม่  {' > '.join(f[cid]['order'][:5])}")
    print(f"  รวม {moved} เคสที่ห้าอันดับแรกเปลี่ยน")

    miss = {m for x in out["fill_published"]["cases"] for m in x["missing_from_ranking"]}
    print(f"\nสาขาที่หลุดจากการจัดอันดับ: {sorted(miss) if miss else 'ไม่มี'}")
    print(f"เวลา: baseline {out['baseline']['seconds']}s"
          f" · fill_published {out['fill_published']['seconds']}s")

    TUNE_OUT.write_text(json.dumps({
        "note": "ความสอดคล้องกับเฉลยร่างของทีมพัฒนา — ไม่ใช่ความแม่นที่ผ่านการรับรอง",
        "baseline_matches_system": same, "arms": out,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    embed.save()
    print(f"บันทึกผลลง {TUNE_OUT.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["build", "verify", "tune"])
    args = ap.parse_args()
    embed = Embedder(get_llm_connector())
    with SessionLocal() as db:
        if args.step == "build":
            step_build(db, embed)
        elif args.step == "verify":
            step_verify(db)
        else:
            step_tune(db, embed)


if __name__ == "__main__":
    main()
