"""
ยิง /recommend-major จริงบนฐานทดสอบ เฉพาะสี่เคส แล้วเก็บหลักฐานให้ตรวจย้อนกลับได้

    python -m eval.find_major_fill_published_api --arm baseline
    python -m eval.find_major_fill_published_api --arm fill_published

รันคนละรอบเพราะธง FINDMAJOR_FILL_PUBLISHED อ่านตอนโปรเซสเริ่ม จะเปลี่ยนกลางรอบไม่ได้

สิ่งที่เก็บ
    - response เต็มของ API **ผ่านตัวกรองข้อมูลลับแล้ว**
    - คะแนนทุกสาขาก่อนคัดสามอันดับแรก (คำนวณด้วยฟังก์ชันเดิมของระบบ ไม่ใช่เดาจาก response)
    - เวลาจริงแยกขั้น embedding / จัดอันดับ / เขียนเหตุผล (วัดในโปรเซสของเซิร์ฟเวอร์)
    - ผลตรวจว่าข้อความเหตุผลกับที่มาที่แสดงรองรับกันจริง
      โดยใช้ `quote_is_supported` ตัวเดียวกับที่ระบบใช้ ไม่ใช่เกณฑ์ที่คิดขึ้นใหม่

ไม่บังคับให้สาขาใดชนะ · ไม่เขียนเหตุผลทดแทนเมื่อโมเดลบอกว่าไม่มีหลักฐาน
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx
from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.answer_evidence import quote_is_supported
from app.services.course_scope import _distinctive_name
from app.services.llm_client import get_llm_connector
from app.services.program_match import _UNDERGRAD_ONLY, build_match_query

from eval.find_major_fill_published import Embedder, answers_of, card_names, rank
from eval.find_major_gened_cut import score_pool as pool_with_cut
from eval.find_major_gened_cut2 import score_pool as pool_v2

HERE = Path(__file__).parent
CASES_PATH = HERE / "find_major_cases.json"
TIMING_LOG = HERE / "api_timings.jsonl"
REJECT_LOG = HERE / "rationale_reject.jsonl"
BASE_URL = "http://127.0.0.1:8000"

# โปรไฟล์จากภาพที่ผู้ใช้ส่งมา — รูปแบบเดียวกับที่หน้าเว็บส่งจริง
IMAGE_CASE = {
    "id": "image", "name": "เคสจากภาพ: ศิลปะ / ออกแบบ / ทำงานเป็นทีม / ฟรีแลนซ์",
    "answers": {
        "track": "art-cal", "gender": "ไม่ต้องการระบุ",
        "subjects": ["ศิลปะ"],
        "interests": ["การออกแบบและสื่อสร้างสรรค์"],
        "skills": ["การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น"],
        "goals": ["ฟรีแลนซ์"],
        "environment": "ทำงานที่ไหนก็ได้",
    },
    # เคสนี้ไม่มีเฉลยร่าง เพราะไม่ได้อยู่ในชุดทดสอบ — ใช้ดูพฤติกรรมเท่านั้น
    "acceptable_programmes": [], "required_programmes": [],
}

_SECRET = re.compile(r"key|token|secret|password|authorization|credential|cookie", re.I)


def sanitise(obj):
    """ตัดค่าที่อาจเป็นข้อมูลลับออกตามชื่อคีย์ — เกณฑ์เดียวกับตัวรันชุดทดสอบเดิม"""
    if isinstance(obj, dict):
        return {k: ("<ตัดออก>" if _SECRET.search(k) else sanitise(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitise(v) for v in obj]
    return obj


# ข้อความสำรองของระบบ — คัดลอกค่าจริงจาก web_compat.py เพื่อระบุว่าใบนี้โมเดลเขียนหรือไม่
NO_REASON = ("ระบบจัดอันดับจากความใกล้เคียงกับเนื้อหาในเอกสารหลักสูตรแล้ว"
             " แต่ยังเขียนคำอธิบายประกอบให้ไม่ได้ในขณะนี้")
NO_EVIDENCE_REASON = ("เอกสารหลักสูตรของสาขานี้ไม่ได้ระบุข้อมูลที่เชื่อมโยงกับ"
                      "สิ่งที่คุณเลือกไว้โดยตรง")

_NON_TEXT = re.compile(r"[^ก-๙A-Za-z0-9]+")
_NGRAM = 8


def shingles(s: str) -> set[str]:
    """
    ชุด n-gram ตัวอักษรของข้อความ

    ภาษาไทยไม่เว้นวรรคระหว่างคำ การตัดด้วยช่องว่างจึงได้ "คำ" เดียวทั้งประโยค
    แล้ววัดความเชื่อมโยงไม่ได้เลย (รุ่นแรกของไฟล์นี้วัดได้ 0/1 ทุกใบ ซึ่งไม่ได้
    แปลว่าเหตุผลลอย แต่แปลว่าเครื่องมือวัดผิด) จึงใช้ n-gram ตัวอักษรแทน
    """
    t = _NON_TEXT.sub("", s or "")
    return {t[i:i + _NGRAM] for i in range(max(0, len(t) - _NGRAM + 1))}
# ข้อความในเครื่องหมายคำพูด ทั้งแบบโค้งและแบบตรง
_QUOTED = re.compile("[“\"]([^”\"]{8,})[”\"]")


def check_reasons(cards: list[dict], title_of, full_text_of) -> list[dict]:
    """
    แยกสามอย่างออกจากกัน

        ranking    = สาขาที่ได้อันดับ (ถูกผิดเทียบเฉลยทำในขั้น tune ไม่ตัดสินที่นี่)
        generation = โมเดลเขียนเหตุผลให้จริงไหม — อ่านจากธง `reason_from_model`
                     ที่ระบบคำนวณเอง ไม่ใช่เดาจากว่ามีข้อความอยู่หรือไม่
        checking   = ข้อความที่ได้มีหลักฐานในที่มาที่แสดงรองรับไหม

    เรื่อง checking ต้องระวังว่าจะสรุปเกินเครื่องมือ · ระบบตรวจคำพูดอ้างอิงด้วย
    `quote_is_supported` **ภายในตัวมันเอง** ก่อนรับข้อความ ใบที่ผ่านมาถึงเราแล้ว
    จึงผ่านด่านนั้นไปแล้ว และเหตุผลที่โมเดลเขียนมักไม่ยกคำพูดในเครื่องหมายคำพูด
    จึงตรวจซ้ำด้วยเกณฑ์คำพูดไม่ได้ · ที่ทำได้คือวัด **สัดส่วนคำเนื้อหาในเหตุผลที่
    พบในข้อความต้นทางที่แสดง** ซึ่งเป็น "สัญญาณ" ไม่ใช่คำตัดสิน เพราะโมเดลเรียบเรียง
    ใหม่ได้โดยไม่ผิด · รายงานเป็นตัวเลขพร้อมบอกว่าเป็นสัญญาณ
    """
    out = []
    for c in cards:
        why = c.get("why") or {}
        reason = c.get("reason") or ""
        sources = why.get("evidence") or []
        # ใช้ "ข้อความเต็ม" ของชิ้นหลักฐานจากฐาน ไม่ใช่ excerpt ใน response ซึ่งถูกตัดสั้น
        # ถ้าวัดกับ excerpt จะได้ผลลบลวง เพราะท่อนที่โมเดลอ้างอาจอยู่ส่วนที่ถูกตัดไป
        pool, foreign = full_text_of(c.get("courseId"), sources)
        quotes = re.findall(_QUOTED, reason)
        r_sh = shingles(reason)
        shared = r_sh & shingles(pool)
        verdict = {
            "course_id": c.get("courseId"),
            "programme": title_of(c.get("courseId")),
            "match_score": c.get("matchScore"),
            "reason": reason,
            "reason_from_model": why.get("reason_from_model"),
            "no_evidence": why.get("no_evidence"),
            "content_similarity": why.get("content_similarity"),
            "title_similarity": why.get("title_similarity"),
            "chunks_used": why.get("chunks_used"),
            "n_sources": len(sources),
            "source_files": sorted({s.get("file") for s in sources
                                    if isinstance(s, dict) and s.get("file")}),
            "source_pages": [s.get("page") for s in sources if isinstance(s, dict)],
            "published_layer_sources": [s.get("layer") for s in sources
                                        if isinstance(s, dict) and s.get("layer")],
            "quotes_found": len(quotes),
            "quotes_supported": sum(1 for q in quotes if quote_is_supported(q, pool)),
            "ngram_total": len(r_sh),
            "ngram_in_sources": len(shared),
            "ngram_overlap": round(len(shared) / len(r_sh), 3) if r_sh else None,
            # ชิ้นหลักฐานที่หาไม่พบในเอกสารของหลักสูตรใบนี้ — ต้องเป็น 0 เสมอ
            "sources_not_from_this_programme": foreign,
        }
        if why.get("no_evidence"):
            verdict["note"] = ("ระบบใช้ข้อความสำรองเพราะตรวจแล้วไม่มีหลักฐานรองรับ"
                               " — เป็นผลของขั้นตรวจคำอธิบาย ไม่ใช่ข้อผิดพลาดการจัดอันดับ")
        elif why.get("reason_from_model") is False:
            verdict["note"] = ("ระบบใช้ข้อความสำรองเพราะเขียนคำอธิบายไม่สำเร็จ"
                               " — เป็นผลของขั้นสร้างคำอธิบาย ไม่ใช่ข้อผิดพลาดการจัดอันดับ")
        elif foreign:
            verdict["note"] = ("** มีชิ้นหลักฐานที่ไม่ใช่เอกสารของหลักสูตรใบนี้ "
                               f"{foreign} — ข้อผิดพลาดเชิงโครงสร้าง **")
        elif quotes and verdict["quotes_supported"] < verdict["quotes_found"]:
            verdict["note"] = ("** มีคำพูดอ้างอิงที่หาไม่พบในที่มาที่แสดง"
                               " — ข้อผิดพลาดขั้นตรวจคำอธิบาย **")
        else:
            verdict["note"] = (f"โมเดลเขียนเอง · ที่มาเป็นเอกสารของหลักสูตรนี้ทั้งหมด"
                               f" · n-gram ที่พบในข้อความต้นทางเต็ม"
                               f" {verdict['ngram_overlap']} (เป็นสัญญาณ ไม่ใช่คำตัดสิน"
                               f" — โมเดลเรียบเรียงใหม่ได้โดยไม่ผิด)")
        out.append(verdict)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True,
                    choices=["baseline", "fill_published", "gened_cut",
                             "fill_published+gened_cut", "gened_cut2",
                             "fill_published+gened_cut2",
                             "fill_reviewed_only+gened_cut2",
                             "fill_reviewed_only+gened_cut4"],
                    help="ชื่อแขน — ต้องตั้งธง FINDMAJOR_* ของคอนเทนเนอร์ให้ตรงกันเอง")
    # ขั้นเขียนเหตุผลเรียกโมเดลภาษา ผลจึงไม่คงที่ — สังเกตแล้วว่าเคสเดียวกันเคยได้ทั้ง
    # ข้อความจากโมเดลและข้อความสำรอง จึงต้องรายงานเป็นอัตรา ไม่ใช่ผลรันครั้งเดียว
    ap.add_argument("--repeat", type=int, default=3,
                    help="จำนวนรอบที่ยิงแต่ละเคส (เฉพาะเคสที่ระบุ ไม่ใช่ทั้งชุด)")
    ap.add_argument("--cases", default="image,A14,A05,A09",
                    help="รายชื่อเคสคั่นด้วยคอมมา · 'image' คือโปรไฟล์จากภาพ")
    args = ap.parse_args()

    allcases = {c["id"]: c for c in
                json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]}
    wanted = [x.strip() for x in args.cases.split(",") if x.strip()]
    picked = [IMAGE_CASE if i == "image" else allcases[i] for i in wanted]
    print(f"เคสที่ยิง: {wanted} · {args.repeat} รอบต่อเคส")

    if TIMING_LOG.exists():
        TIMING_LOG.unlink()
    if REJECT_LOG.exists():
        REJECT_LOG.unlink()

    embed = Embedder(get_llm_connector())
    with httpx.Client(timeout=120) as cl:
        site_courses = [{"id": c["id"], "title": c.get("title") or "",
                         "level": c.get("level") or ""}
                        for c in cl.get(f"{BASE_URL}/site/courses").json()["courses"]]
    print(f"การ์ดที่ส่งไปกับคำขอ {len(site_courses)} ใบ (เท่าที่หน้าเว็บมี)")
    results = []
    with SessionLocal() as db:
        shown = card_names(db)
        # เวกเตอร์ชื่อหลักสูตร สำหรับคำนวณอันดับซ้ำเทียบกับที่ API คืนมา
        titles = {r.id: embed(_distinctive_name(r.title)) for r in db.execute(
            text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}
        # การ์ดใน response มีแต่ courseId — แปลงเป็นชื่อที่ผู้ใช้เห็น ด้วยตารางการ์ดเอง
        _card_title = {r.id: _distinctive_name(r.title) for r in db.execute(
            text("select id::text as id, title from web.site_courses"
                 " where is_published")).all()}

        def title_of(cid):
            return _card_title.get(str(cid), f"(ไม่รู้จัก {str(cid)[:8]})")

        # การ์ด -> เล่มในคลัง **ทุกฉบับของสาขานั้น**
        #
        # ต้องเป็นทุกฉบับ ไม่ใช่ฉบับที่การ์ดผูกไว้ฉบับเดียว เพราะ `_collapse_editions`
        # เก็บฉบับที่ได้คะแนนสูงกว่า หลักฐานจึงอาจมาจากอีกฉบับของสาขาเดียวกันได้
        # โดยไม่ผิด (วัดแล้ว: การ์ดวิทยาการคอมพิวเตอร์แสดงที่มาจาก cs61.pdf ขณะที่
        # การ์ดเองไม่มี course_id ผูกไว้เลย) ถ้าจำกัดฉบับเดียวจะได้ผลบวกลวงว่า
        # "หลักฐานข้ามสาขา" ซึ่งไม่จริง
        _by_name: dict[str, set[str]] = {}
        for r in db.execute(text(f"select id::text as cid, title from courses c"
                                 f" where {_UNDERGRAD_ONLY}")).all():
            _by_name.setdefault(_distinctive_name(r.title), set()).add(r.cid)

        def full_text_of(card_id, sources):
            """
            ข้อความเต็มของชิ้นหลักฐานที่การ์ดนี้แสดง + ชิ้นที่ไม่ใช่เอกสารของสาขานี้

            ค้นด้วย (ชื่อไฟล์, เลขหน้า) เพราะ response ไม่ได้ส่ง chunk_id มา · ขอบเขต
            การค้นคือเอกสารของ **ทุกฉบับของสาขานี้** ชิ้นที่หาไม่พบจึงหมายถึงหลักฐาน
            ข้ามสาขาจริง ซึ่งต้องไม่เกิดขึ้น
            """
            name = _card_title.get(str(card_id))
            ids = sorted(_by_name.get(name, set()))
            texts, foreign = [], []
            for src in sources:
                if not isinstance(src, dict) or not src.get("file"):
                    continue
                rows = db.execute(text("""
                    select ch.content from course_chunks ch
                    join course_documents d on d.id = ch.document_id
                    where ch.course_id = any(cast(:ids as uuid[]))
                      and d.original_filename = :fn and ch.page_number = :pg
                """), {"ids": ids, "fn": src["file"], "pg": src.get("page")}).all()
                if not rows:
                    rows = db.execute(text("""
                        select content from exp.fill_published
                        where course_id = any(cast(:ids as uuid[]))
                          and source_filename = :fn and page_start = :pg
                    """), {"ids": ids, "fn": src["file"], "pg": src.get("page")}).all()
                if rows:
                    texts += [r[0] for r in rows]
                else:
                    foreign.append(f"{src['file']} น.{src.get('page')}")
            return "\n".join(texts), foreign

        for case, round_no in [(c, n) for c in picked
                               for n in range(1, args.repeat + 1)]:
            # รูปคำขอเดียวกับที่หน้าเว็บส่งจริง: answers + รายการการ์ดทั้งหมดที่หน้าเว็บมี
            # (route บังคับ courses อย่างน้อยหนึ่งใบ และใช้มันจับคู่กับเล่มในคลัง)
            payload = {"answers": case["answers"], "courses": site_courses}
            t0 = time.perf_counter()
            with httpx.Client(timeout=300) as cl:
                resp = cl.post(f"{BASE_URL}/recommend-major", json=payload)
            wall = round(time.perf_counter() - t0, 3)
            body = resp.json() if resp.status_code == 200 else {"error": resp.text[:400]}

            # คะแนนทุกสาขาก่อนคัดเลือก — ใช้ฟังก์ชันเดิมของระบบ ไม่อ่านย้อนจาก response
            answers = answers_of(case["answers"])
            qtext = build_match_query(answers)
            vec = embed(qtext)
            # กองชิ้นข้อความต้องตรงกับธงที่ตั้งให้คอนเทนเนอร์ ไม่งั้นเทียบกับ API ไม่ได้
            # ต้องตรงกับธงที่ตั้งให้คอนเทนเนอร์ ไม่งั้นเทียบกับ API ไม่ได้
            if "gened_cut" in args.arm and args.arm[-1] in "24":
                scored = rank(vec, pool_v2(db, vec, f"exp.gened_cut{args.arm[-1]}",
                                           "reviewed_only" if "reviewed_only" in args.arm
                                           else ("fill" in args.arm)), titles)
            else:
                scored = rank(vec, pool_with_cut(db, vec, "gened_cut" in args.arm,
                                                 "fill_published" in args.arm), titles)
            offline_order = [shown(s["title"]) for s in scored]

            cards = [c for c in [body.get("primary")] + (body.get("alternatives") or [])
                     if isinstance(c, dict)]
            api_order = [title_of(c.get("courseId")) for c in cards]
            results.append({
                "id": case["id"], "round": round_no, "name": case["name"],
                "http_status": resp.status_code, "wall_seconds": wall,
                "query_text": qtext,
                "api_order": api_order,
                "offline_all_scores": [
                    {"name": shown(s["title"]), "score": round(s["score"], 4),
                     "content": round(s["content_similarity"], 4),
                     "title": round(s["title_similarity"], 4)} for s in scored],
                # ต้องมีการ์ดจริงก่อน ไม่ใช่เทียบลิสต์ว่างกับลิสต์ว่างแล้วถือว่าผ่าน
                "offline_top3_matches_api": bool(api_order)
                and offline_order[:len(api_order)] == api_order,
                "reason_checks": check_reasons(cards, title_of, full_text_of),
                "response": sanitise(body),
                "expect_draft": {"acceptable": case.get("acceptable_programmes"),
                                 "required": case.get("required_programmes")},
            })
            print(f"\n=== {case['id']} · {case['name'][:48]} ({args.arm}) ===")
            print(f"  HTTP {resp.status_code} · เวลารวมฝั่งผู้เรียก {wall}s")
            print(f"  อันดับจาก API      {' > '.join(api_order) or '(ไม่มีการ์ด)'}")
            print(f"  อันดับคำนวณซ้ำ      {' > '.join(offline_order[:3])}")
            ok = results[-1]["offline_top3_matches_api"]
            print(f"  ตรงกัน: {'ใช่' if ok else ('** ไม่มีการ์ดจาก API — ยังตรวจไม่ได้ **' if not api_order else '** ไม่ตรง **')}")
            if resp.status_code != 200:
                print(f"  เนื้อหาข้อผิดพลาด: {str(body)[:300]}")
            for v in results[-1]["reason_checks"]:
                print(f"    {str(v['programme'])[:44]:46s} {v['match_score']}%"
                      f" · ที่มา {v['n_sources']} ชิ้น {v['source_files']} น.{v['source_pages']}")
                print(f"      เหตุผล: {v['reason'][:110]}")
                print(f"      จากโมเดล={v['reason_from_model']} ไม่มีหลักฐาน={v['no_evidence']}"
                      f" · คำพูดอ้างอิง {v['quotes_supported']}/{v['quotes_found']}"
                      f" · n-gram ที่พบในที่มา {v['ngram_in_sources']}/{v['ngram_total']}"
                      f" ({v['ngram_overlap']})")
                print(f"      {v['note']}")
                if v["published_layer_sources"]:
                    print(f"      ชิ้นจากชั้นข้อมูลที่ตรวจรับแล้ว: {v['published_layer_sources']}")

    timings = [json.loads(x) for x in
               TIMING_LOG.read_text(encoding="utf-8").splitlines()] \
        if TIMING_LOG.exists() else []
    print(f"\n=== เวลาจริงแยกขั้น (วัดในโปรเซสเซิร์ฟเวอร์) {args.arm} ===")
    for case, rec in zip(picked, timings):
        print(f"  {case['id']:6s} รวม {rec['total']:6.2f}s"
              f" · embedding {rec['embed']:5.2f}s"
              f" · จัดอันดับ {rec['rank']:5.2f}s"
              f" · เขียนเหตุผล {rec['rationale']:6.2f}s"
              f" · อื่น {rec['other']:5.2f}s"
              f" · ธงเติมข้อมูล={rec['fill_published']}")

    rejects = ([json.loads(x) for x in
                REJECT_LOG.read_text(encoding="utf-8").splitlines()]
               if REJECT_LOG.exists() else [])
    print(f"\n=== สาเหตุที่คำอธิบายถูกปฏิเสธ ({len(rejects)} ใบที่สังเกตได้) ===")
    from collections import Counter
    for k, n in Counter(r.get("verdict", "(ไม่มีข้อมูล)") for r in rejects).most_common():
        print(f"  {k:46s} {n}")
    for r in rejects:
        if r.get("verdict") in (None, "ผ่านทั้งสองด่าน"):
            continue
        print(f"\n{str(r.get('programme'))[:50]:52s} → {r.get('verdict')}")
        if r.get("quote_raw"):
            print(f"    ข้อความอ้างอิงที่โมเดลยกมา: {r['quote_raw'][:160]}")
        if r.get("reason_raw"):
            print(f"    เหตุผลดิบ: {r['reason_raw'][:200]}")

    out = HERE / f"fill_published_api_{args.arm.replace('+', '_')}.json"
    out.write_text(json.dumps({
        "arm": args.arm,
        "note": "ยิง API จริงบนฐานทดสอบ · response กรองข้อมูลลับแล้ว"
                " · เรียกผลว่าความสอดคล้องกับเฉลยร่างของทีมพัฒนา",
        "stage_timings": timings, "rationale_rejects": rejects,
        "cases": results,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    embed.save()
    print(f"\nบันทึกลง {out.name}")


if __name__ == "__main__":
    main()
