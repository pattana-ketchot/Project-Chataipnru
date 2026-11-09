# ─────────────────────────────────────────────────────────────────────
# โอเวอร์เลย์ทดลอง fill_published — **ไม่ใช่โค้ดของระบบ**
#
# ไฟล์นี้ถูก "ต่อท้าย" `app/services/program_match.py` **ในคอนเทนเนอร์ทดลองเท่านั้น**
# เพื่อให้ API จริงบนฐานทดสอบใช้ชุดเนื้อหาที่เติมรายการเผยแพร่แล้วได้ · ไฟล์ของระบบใน
# repo ไม่ถูกแก้แม้บรรทัดเดียว และโอเวอร์เลย์นี้ไม่เคยถูก import โดยแอป
#
# ทำไมต้องต่อท้ายแทนการแก้ในที่: นิยามที่มาหลังทับนิยามเดิมในเนมสเปซของโมดูล และ
# `match_programs` อ้างชื่อเหล่านี้ผ่าน globals ตอนเรียก จึงได้ตัวใหม่ โดยโค้ดเดิม
# ยังอยู่ครบด้านบนให้อ่านเทียบได้
#
# **สูตรไม่เปลี่ยน** — ยังเป็นเฉลี่ยห้าชิ้นที่ใกล้ที่สุด ผสมคะแนนชื่อด้วย _TITLE_WEIGHT
# เดิม สิ่งที่เปลี่ยนคือ "ชิ้นใดมีสิทธิ์ถูกเลือกเข้าห้าชิ้นนั้น"
#
# ปิดอยู่โดยปริยาย เปิดด้วย FINDMAJOR_FILL_PUBLISHED=1 เท่านั้น
# ─────────────────────────────────────────────────────────────────────
import os as _os

_FILL_ON = _os.getenv("FINDMAJOR_FILL_PUBLISHED") == "1"

_orig_score_all_programs = score_all_programs          # noqa: F821
_orig_fetch_evidence = _fetch_evidence                  # noqa: F821
_orig_evidence_sources = _evidence_sources              # noqa: F821


def score_all_programs(db, profile_embedding):          # noqa: F811
    """เหมือนเดิมทุกบรรทัด ต่างเฉพาะการรวมรายการที่เผยแพร่แล้วเข้าไปในกองชิ้นข้อความ"""
    if not _FILL_ON:
        return _orig_score_all_programs(db, profile_embedding)
    rows = db.execute(
        text(f"""
            WITH pool AS (
                SELECT ch.course_id, ch.id AS chunk_id, ch.embedding
                  FROM course_chunks ch
                  JOIN courses c ON c.id = ch.course_id
                 WHERE {_UNDERGRAD_ONLY}
                UNION ALL
                SELECT f.course_id, f.chunk_uuid AS chunk_id, f.embedding
                  FROM exp.fill_published f
                  JOIN courses c ON c.id = f.course_id
                 WHERE {_UNDERGRAD_ONLY}
            ), ranked AS (
                SELECT pool.course_id, pool.chunk_id,
                       1 - (pool.embedding <=> CAST(:q AS vector)) AS sim,
                       row_number() OVER (
                           PARTITION BY pool.course_id
                           ORDER BY pool.embedding <=> CAST(:q AS vector)
                       ) AS rn
                  FROM pool
            )
            SELECT r.course_id,
                   c.title,
                   avg(r.sim) AS score,
                   array_agg(r.chunk_id ORDER BY r.sim DESC) AS chunk_ids,
                   array_agg(r.sim ORDER BY r.sim DESC) AS sims
              FROM ranked r
              JOIN courses c ON c.id = r.course_id
             WHERE r.rn <= :k
             GROUP BY r.course_id, c.title
             ORDER BY score DESC
        """),
        {"q": str(profile_embedding), "k": CHUNKS_PER_COURSE},   # noqa: F821
    ).all()
    return [
        {"course_id": r.course_id, "title": r.title, "score": float(r.score),
         "chunk_ids": list(r.chunk_ids), "sims": [float(x) for x in r.sims]}
        for r in rows
    ]


def _fetch_evidence(db, chunk_ids):                     # noqa: F811
    """
    ข้อความหลักฐานที่ส่งให้ขั้นเขียนเหตุผล

    ต้องรวมรายการที่เผยแพร่แล้วด้วย ไม่ใช่แค่ให้มันมีผลต่ออันดับ — ถ้าอันดับขึ้นเพราะ
    รายการเหล่านี้ แต่ขั้นเขียนเหตุผลไม่เห็นข้อความนั้น โมเดลจะอธิบายอันดับที่ตัวเอง
    ไม่มีหลักฐานรองรับ แล้วตกเกณฑ์ตรวจคำพูดอ้างอิง ซึ่งเป็นความผิดพลาดที่เกิดจาก
    การทดลองเอง ไม่ใช่จากคุณภาพข้อมูล
    """
    base = _orig_fetch_evidence(db, chunk_ids)
    if not _FILL_ON or not chunk_ids:
        return base
    rows = db.execute(
        text("""SELECT source_filename, page_start, page_end, content
                  FROM exp.fill_published WHERE chunk_uuid = ANY(:ids)"""),
        {"ids": [str(i) for i in chunk_ids]},
    ).all()
    extra = "\n\n".join(
        f"[หน้า {r.page_start}{'' if r.page_end == r.page_start else '-%d' % r.page_end}]"
        f"\n{r.content}" for r in rows)
    return "\n\n".join(x for x in (base, extra) if x)


def _evidence_sources(db, chunk_ids):                   # noqa: F811
    """ที่มาของชิ้นหลักฐาน — รายการที่เผยแพร่แล้วมีไฟล์และหน้าของตัวเองอยู่แล้ว"""
    out = _orig_evidence_sources(db, chunk_ids)
    if not _FILL_ON or not chunk_ids:
        return out
    rows = db.execute(
        text("""SELECT chunk_uuid, source_filename, page_start, content,
                       item_type, reviewed_by
                  FROM exp.fill_published WHERE chunk_uuid = ANY(:ids)"""),
        {"ids": [str(i) for i in chunk_ids]},
    ).mappings().all()
    for r in rows:
        out[str(r["chunk_uuid"])] = {
            "file": r["source_filename"], "page": r["page_start"],
            "excerpt": _excerpt(r["content"]),                 # noqa: F821
            # ติดป้ายให้ตรวจย้อนกลับได้ว่าชิ้นนี้มาจากชั้นข้อมูลที่ตรวจรับแล้ว ไม่ใช่จากเล่มดิบ
            "layer": f"published:{r['item_type']}", "reviewed_by": r["reviewed_by"],
        }
    return out


# ── จับเวลาแยกขั้น เพื่อรายงานเวลาจริง ───────────────────────────────
#
# วัดจากในโปรเซสของเซิร์ฟเวอร์ ไม่ใช่ประมาณจากเวลารวมฝั่งผู้เรียก
# เขียนลงไฟล์ในโฟลเดอร์ที่ mount ไว้ เพราะต้องอ่านจากนอกโปรเซส
import json as _json
import time as _time

_STAGE_LOG = "/app/eval/api_timings.jsonl"
_t = {"embed": 0.0, "rank": 0.0, "rationale": 0.0}

_orig_get_llm_connector = get_llm_connector            # noqa: F821
_orig_generate_rationales = _generate_rationales       # noqa: F821
_orig_match_programs = match_programs                  # noqa: F821


class _TimedConnector:
    """ห่อ connector เพื่อจับเวลา embed โดยไม่เปลี่ยนพฤติกรรมใด"""

    def __init__(self, inner):
        self._inner = inner

    def embed(self, *a, **k):
        t0 = _time.perf_counter()
        try:
            return self._inner.embed(*a, **k)
        finally:
            _t["embed"] += _time.perf_counter() - t0

    def __getattr__(self, name):
        return getattr(self._inner, name)


def get_llm_connector(*a, **k):                        # noqa: F811
    return _TimedConnector(_orig_get_llm_connector(*a, **k))


def _generate_rationales(connector, profile_text, evidence):   # noqa: F811
    t0 = _time.perf_counter()
    try:
        return _orig_generate_rationales(connector, profile_text, evidence)
    finally:
        _t["rationale"] += _time.perf_counter() - t0


# เก็บเวอร์ชันที่รวมรายการเผยแพร่ไว้ **ก่อน** นิยามตัวจับเวลาทับ
# ถ้าเก็บทีหลัง จะได้ตัวจับเวลาเองและเรียกซ้ำไม่สิ้นสุด
_score_all_programs_filled = score_all_programs        # noqa: F821


def score_all_programs(db, profile_embedding):         # noqa: F811
    t0 = _time.perf_counter()
    try:
        return _score_all_programs_filled(db, profile_embedding)
    finally:
        _t["rank"] += _time.perf_counter() - t0


def match_programs(*a, **k):                           # noqa: F811
    for key in _t:
        _t[key] = 0.0
    t0 = _time.perf_counter()
    try:
        return _orig_match_programs(*a, **k)
    finally:
        rec = {"fill_published": _FILL_ON, "total": round(_time.perf_counter() - t0, 3),
               "embed": round(_t["embed"], 3), "rank": round(_t["rank"], 3),
               "rationale": round(_t["rationale"], 3)}
        rec["other"] = round(rec["total"] - rec["embed"] - rec["rank"]
                             - rec["rationale"], 3)
        try:
            with open(_STAGE_LOG, "a", encoding="utf-8") as fh:
                fh.write(_json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass
