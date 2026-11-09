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


# ── เก็บสาเหตุที่คำอธิบายถูกปฏิเสธ · **ไม่เปลี่ยนเกณฑ์ตรวจ** ──────────
#
# ห่อ `_verified_rationales` เพื่อ **สังเกต** ว่าแต่ละใบตกด่านไหน โดยปล่อยให้ของเดิม
# ตัดสินเองทั้งหมดแล้วค่อยเทียบผลลัพธ์ · ไม่แก้ค่า ไม่ลดเกณฑ์ ไม่เขียนเหตุผลทดแทน
#
# การแยกด่านทำจากการเทียบ input กับ output ของฟังก์ชันเดิม ไม่ใช่การเดา
#     โมเดลไม่คืนเหตุผล        คีย์ไม่มีใน raw หรือข้อความว่าง
#     ชื่อไม่ตรงหลักฐาน        มีข้อความ แต่คีย์หายไปจาก output (หาหลักฐานของชื่อนั้นไม่ได้)
#     โมเดลระบุเองว่าไม่มีหลักฐาน  ข้อความดิบมีเครื่องหมายนั้นมาตั้งแต่ต้น
#     quote ตรวจไม่ผ่าน       output เป็นเครื่องหมาย และ quote_is_supported() คืน False
#     claims ตรวจไม่ผ่าน      output เป็นเครื่องหมาย แต่ quote ผ่าน (เหลือด่านเดียว)
_REJECT_LOG = "/app/eval/rationale_reject.jsonl"
_SECRETY = __import__("re").compile(
    r"key|token|secret|password|authorization|credential|cookie", __import__("re").I)
_orig_verified_rationales = _verified_rationales            # noqa: F821


def _scrub(s: str, limit: int = 1200) -> str:
    """ตัดค่าที่หน้าตาเหมือนความลับออกจากข้อความดิบก่อนบันทึก"""
    out = []
    for line in (s or "").splitlines():
        out.append("<ตัดออก>" if _SECRETY.search(line) else line)
    return "\n".join(out)[:limit]


def _verified_rationales(raw, evidence):                    # noqa: F811
    result = _orig_verified_rationales(raw, evidence)
    try:
        excerpt_of = {str(e["title"]): str(e.get("excerpt") or "") for e in evidence}
        recs = []
        for title, value in (raw or {}).items():
            key = str(title)
            if isinstance(value, dict):
                reason = str(value.get("เหตุผล") or value.get("rationale") or "").strip()
                quote = str(value.get("ข้อความอ้างอิง") or value.get("quote") or "").strip()
            else:
                reason, quote = str(value).strip(), ""
            got = result.get(key)
            source = excerpt_of.get(key) or _excerpt_like(key, excerpt_of)   # noqa: F821
            if not reason:
                verdict = "โมเดลไม่คืนเหตุผล"
            elif key not in result:
                verdict = "ชื่อหลักสูตรไม่ตรงกับหลักฐานที่ส่งไป"
            elif NO_EVIDENCE_MARKER in reason:                               # noqa: F821
                verdict = "โมเดลระบุเองว่าไม่มีหลักฐาน"
            elif got == NO_EVIDENCE_MARKER:                                  # noqa: F821
                verdict = ("quote ตรวจไม่ผ่าน"
                           if not quote_is_supported(quote, source or "")    # noqa: F821
                           else "claims ตรวจไม่ผ่าน")
            else:
                verdict = "ผ่านทั้งสองด่าน"
            recs.append({"programme": key[:80], "verdict": verdict,
                         "quote_raw": _scrub(quote, 400),
                         "reason_raw": _scrub(reason),
                         "evidence_used": _scrub(source or "", 1600),
                         "evidence_titles": sorted(excerpt_of)[:8]})
        # คีย์ที่โมเดลไม่ได้พูดถึงเลย ก็ต้องนับ ไม่ใช่หายไปเงียบ ๆ
        for t in excerpt_of:
            if str(t) not in {str(k) for k in (raw or {})}:
                recs.append({"programme": str(t)[:80],
                             "verdict": "โมเดลไม่คืนเหตุผล (ไม่มีคีย์นี้ในคำตอบ)",
                             "quote_raw": "", "reason_raw": "",
                             "evidence_used": _scrub(excerpt_of[t], 1600),
                             "evidence_titles": sorted(excerpt_of)[:8]})
        with open(_REJECT_LOG, "a", encoding="utf-8") as fh:
            for r in recs:
                fh.write(_json.dumps(r, ensure_ascii=False) + "\n")
    except Exception as exc:                       # การสังเกตต้องไม่ทำให้คำขอล้ม
        try:
            with open(_REJECT_LOG, "a", encoding="utf-8") as fh:
                fh.write(_json.dumps({"error": repr(exc)[:200]}, ensure_ascii=False) + "\n")
        except Exception:
            pass
    return result


# ── ตัดชิ้นหมวดศึกษาทั่วไปออกจากกองจัดอันดับ (ธงแยกจาก fill) ──────────
_CUT_ON = _os.getenv("FINDMAJOR_GENED_CUT") == "1"
# ตารางกฎตัด — รุ่นที่ 2 ตัดเฉพาะชิ้นที่จำแนกได้ว่าศึกษาทั่วไปชัดเจน (ดู find_major_gened_cut2)
_CUT_TABLE = _os.getenv("FINDMAJOR_CUT_TABLE") or "exp.gened_cut2"
# ใช้เฉพาะรายการที่มีผู้ตรวจ (human: หรือ auto:) — ไม่ใช้ 5 รายการที่ป้ายไม่เข้ารูปแบบ
_REVIEWED_ONLY = _os.getenv("FINDMAJOR_FILL_REVIEWED_ONLY") == "1"
_score_before_cut = score_all_programs          # ตัวที่ผ่านการห่อจับเวลามาแล้ว


def score_all_programs(db, profile_embedding):   # noqa: F811
    # ตัวจับเวลาถูกห่อไว้ชั้นใน (`_score_before_cut`) ซึ่งสายนี้ไม่ได้เรียก
    # จึงต้องจับเวลาเองที่นี่ ไม่งั้นเวลาขั้นจัดอันดับจะเป็น 0 เมื่อเปิดธงตัด
    if not _CUT_ON:
        return _score_before_cut(db, profile_embedding)
    _t0 = _time.perf_counter()
    try:
        return _score_with_cut(db, profile_embedding)
    finally:
        _t["rank"] += _time.perf_counter() - _t0


def _score_with_cut(db, profile_embedding):
    rows = db.execute(
        text(f"""
            WITH pool AS (
                SELECT ch.course_id, ch.id AS chunk_id, ch.embedding
                  FROM course_chunks ch JOIN courses c ON c.id = ch.course_id
                 WHERE {_UNDERGRAD_ONLY}
                   AND NOT EXISTS (SELECT 1 FROM {_CUT_TABLE} g
                                    WHERE g.chunk_id = ch.id AND g.cut)
                {"UNION ALL SELECT f.course_id, f.chunk_uuid, f.embedding"
                 " FROM exp.fill_published f JOIN courses c ON c.id = f.course_id"
                 f" WHERE {_UNDERGRAD_ONLY}"
                 + (" AND (f.reviewed_by LIKE 'human:%' OR f.reviewed_by LIKE 'auto:%')"
                    if _REVIEWED_ONLY else "") if _FILL_ON else ""}
            ), ranked AS (
                SELECT pool.course_id, pool.chunk_id,
                       1 - (pool.embedding <=> CAST(:q AS vector)) AS sim,
                       row_number() OVER (PARTITION BY pool.course_id
                           ORDER BY pool.embedding <=> CAST(:q AS vector)) AS rn
                  FROM pool
            )
            SELECT r.course_id, c.title, avg(r.sim) AS score,
                   array_agg(r.chunk_id ORDER BY r.sim DESC) AS chunk_ids,
                   array_agg(r.sim ORDER BY r.sim DESC) AS sims
              FROM ranked r JOIN courses c ON c.id = r.course_id
             WHERE r.rn <= :k GROUP BY r.course_id, c.title ORDER BY score DESC
        """),
        {"q": str(profile_embedding), "k": CHUNKS_PER_COURSE},    # noqa: F821
    ).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids), "sims": [float(x) for x in r.sims]}
            for r in rows]
