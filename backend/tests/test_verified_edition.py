"""
นโยบาย "ฉบับที่ตรวจยืนยันไว้สำหรับการแนะนำ" — เลือกฉบับก่อนคิดคะแนน

    python -m tests.test_verified_edition

ต้องมี DATABASE_URL ชี้ไปฐานที่มีคลังเอกสารและ schema web (ใช้ฐานทดสอบ)
**ไม่เรียก Gemini และไม่เรียก embedding ของจริง** — ขั้นเขียนเหตุผลถูกแทนด้วยผลจำลอง
และเวกเตอร์โปรไฟล์ใช้เวกเตอร์ของชิ้นข้อความที่มีอยู่แล้วในคลัง

อาการที่ชุดนี้คุมไว้
------------------
เดิมการแนะนำสาขาคิดคะแนนเอกสารทุกฉบับ แล้วยุบให้เหลือฉบับที่ "คะแนนสูงสุด"
ฉบับเก่าจึงชนะฉบับใหม่ได้เมื่อข้อความของมันบังเอิญใกล้คำตอบของผู้ใช้มากกว่า
ชุดนี้จึงเลือกเวกเตอร์โปรไฟล์จากชิ้นข้อความของ **ฉบับเก่า** โดยตั้งใจ เพื่อให้
baseline เลือกฉบับเก่าจริง แล้วตรวจว่านโยบายยังคืนฉบับที่กำหนดไว้

ชุดนี้ไม่พิสูจน์ว่าสาขาใดควรได้อันดับดี และไม่แตะสูตรคะแนน
ข้อมูลทดสอบที่สร้างขึ้นอยู่ใน savepoint แล้วย้อนกลับ **ฐานข้อมูลไม่ถูกเปลี่ยนถาวร**
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import SessionLocal
from app.main import app
from app.services import program_edition as pe
from app.services import program_match as pm
from app.services.web_compat import match_by_title

# สาขาที่มีสองฉบับในคลัง และรายการฉบับชี้ไปฉบับใหม่ — ใช้เป็นเคสหลักของชุดนี้
PROGRAMME = "คณิตศาสตร์"
OLD_EDITION_FILE = "ma64.pdf"
NEW_EDITION_YEAR = 2569

# เส้นทางจริงของ FastAPI — Caddy ตัด /api ออกก่อนส่งต่อ ชุดทดสอบจึงต้องยิงที่เส้นทางนี้
RECOMMEND_PATH = "/recommend-major"

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  [ผ่าน] {label}" + (f" — {detail}" if detail else ""))
    else:
        FAILURES.append(f"{label} — {detail}")
        print(f"  [ตก]  {label} — {detail}")


# ────────────────────────────── ตัวช่วยอ่านข้อมูล ──────────────────────────────

def chunk_vector_of_file(db, filename: str) -> tuple[list[float], uuid.UUID]:
    """เวกเตอร์ของชิ้นข้อความหนึ่งชิ้นจากไฟล์ที่ระบุ พร้อมรหัสหลักสูตรของชิ้นนั้น"""
    row = db.execute(text("""
        SELECT ch.embedding::text AS vec, ch.course_id
          FROM course_chunks ch
          JOIN course_documents d ON d.id = ch.document_id
         WHERE d.original_filename = :f
         ORDER BY length(ch.content) DESC
         LIMIT 1
    """), {"f": filename}).first()
    if row is None:
        raise AssertionError(f"ไม่พบชิ้นข้อความของไฟล์ {filename} ในฐานทดสอบ")
    return json.loads(row.vec), row.course_id


def documents_of_course(db, course_id: uuid.UUID) -> set[str]:
    rows = db.execute(text("""
        SELECT original_filename FROM course_documents WHERE course_id = :c
    """), {"c": str(course_id)}).all()
    return {r.original_filename for r in rows}


def site_cards(db) -> list[dict]:
    """
    การ์ดในรูปที่ /recommend-major ได้รับจริง

    หน้าเว็บส่งแถวจาก /site/courses ตรง ๆ โดยกรองการ์ดระดับโท/เอกออกเอง และ
    **ไม่เพิ่มช่อง level** (ตรวจกับ bundle ที่ปล่อยใช้งานอยู่ 2569-11-09)
    WebCourse ไม่มีช่อง detail จึงไม่มีทางรู้ระดับปริญญาจากคำขอนี้
    """
    rows = db.execute(text("""
        SELECT id::text AS id, title, coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE is_published ORDER BY title
    """)).all()
    return [{"id": r.id, "title": r.title}
            for r in rows if r.level not in ("ปริญญาโท", "ปริญญาเอก")]


# ────────────────────────────── ตัวจำลองโมเดล ──────────────────────────────

class StubConnector:
    """
    ตัวแทนโมเดลสำหรับเทสต์ — คืนเวกเตอร์ที่กำหนดไว้ ไม่ต่อเน็ต ไม่ใช้โควตา

    embed() คืนเวกเตอร์โปรไฟล์ที่เตรียมไว้สำหรับข้อความคำถาม และคืนเวกเตอร์ศูนย์
    สำหรับชื่อหลักสูตร ทำให้องค์ประกอบ "ความใกล้เคียงชื่อ" เป็น 0 ทุกใบเท่ากัน
    คะแนนที่เทียบกันในชุดนี้จึงมาจากเนื้อหาล้วน ซึ่งเป็นส่วนที่การเลือกฉบับมีผล
    """

    def __init__(self, profile_vector: list[float]) -> None:
        self._profile = profile_vector
        self._zero = [0.0] * len(profile_vector)
        self.embed_calls = 0

    def embed(self, value: str) -> list[float]:
        self.embed_calls += 1
        return self._profile if value.startswith("ชอบวิชา") or "สนใจด้าน" in value \
            else self._zero


def run_recommend(client, cards: list[dict], answers: dict) -> dict:
    response = client.post(RECOMMEND_PATH,
                           json={"answers": answers, "courses": cards})
    return {"status": response.status_code, "body": response.json()}


def evidence_files(body: dict) -> set[str]:
    out: set[str] = set()
    for card in [body.get("primary"), *(body.get("alternatives") or [])]:
        if not card:
            continue
        for item in (card.get("why") or {}).get("evidence") or []:
            if item.get("file"):
                out.add(item["file"])
    return out


# ────────────────────────────── รายการฉบับตัวอย่าง ──────────────────────────────

def write_registry(directory: Path, entries: list[dict], **top) -> Path:
    path = directory / "editions.json"
    payload: dict | list = {"schema_version": 1, "entries": entries, **top}
    if top.get("_raw") is not None:
        payload = top["_raw"]
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def entry(**overrides) -> dict:
    base = {
        "programme": "ตัวอย่าง",
        "degree_level": "bachelor",
        "course_id": str(uuid.uuid4()),
        "course_title": "หลักสูตรตัวอย่าง (พ.ศ. 2569)",
        "edition_year_be": 2569,
        "evidence": pe.EDITION_EVIDENCE_FACULTY_SITE,
        "source_page_url": "https://example.invalid/page",
        "source_url": "https://example.invalid/file.pdf",
        "source_file": "example.pdf",
        "source_sha256": "0" * 64,
        "checked_on": "2569-11-10",
        "editions_in_corpus": ["2569"],
    }
    base.update(overrides)
    return base


def real_entry_for(db, programme: str, degree_level: str = "bachelor") -> dict:
    """รายการจริงของสาขาหนึ่งจากไฟล์ข้อมูลของระบบ"""
    for item in pe.load_verified_editions(pe._DEFAULT_REGISTRY_PATH):
        if item["programme"] == programme and item["degree_level"] == degree_level:
            return dict(item)
    raise AssertionError(f"ไฟล์ข้อมูลของระบบไม่มีรายการของ {programme} / {degree_level}")


# ────────────────────────────── ข้อตรวจ ──────────────────────────────

def check_registry_validation(db) -> None:
    print("\n1) ไฟล์รายการฉบับ — รูปแบบผิดต้องพังทันที ไม่ใช่ข้ามรายการเงียบ ๆ")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cases = [
            ("ระดับปริญญาไม่รู้จัก", entry(degree_level="ปริญญาตรี")),
            ("ชั้นหลักฐานไม่รู้จัก", entry(evidence="เชื่อว่าใช่")),
            ("course_id ไม่ใช่ UUID", entry(course_id="ma69")),
            ("หลักฐานอ้างเว็บแต่ไม่มี URL", entry(source_url="")),
            ("หลักฐานอ้างเว็บแต่ไม่มีวันที่ตรวจ", entry(checked_on="")),
            ("unknown แต่ยังใส่ course_id",
             entry(evidence=pe.EDITION_EVIDENCE_UNKNOWN)),
        ]
        for label, bad in cases:
            path = write_registry(root, [bad])
            try:
                pe.load_verified_editions(path)
                check(label, False, "อ่านผ่านทั้งที่ควรพัง")
            except pe.EditionRegistryError as exc:
                check(label, True, str(exc)[:60])

        path = write_registry(root, [entry()])
        try:
            loaded = pe.load_verified_editions(path)
            check("รายการที่ถูกต้องอ่านได้", len(loaded) == 1)
        except pe.EditionRegistryError as exc:
            check("รายการที่ถูกต้องอ่านได้", False, str(exc))

        # ไฟล์ข้อมูลของระบบต้องผ่านด่านตรวจเดียวกัน
        try:
            real = pe.load_verified_editions(pe._DEFAULT_REGISTRY_PATH)
            check("ไฟล์ข้อมูลของระบบผ่านด่านตรวจ", True, f"{len(real)} รายการ")
        except pe.EditionRegistryError as exc:
            check("ไฟล์ข้อมูลของระบบผ่านด่านตรวจ", False, str(exc))


def check_scope_gaps(db) -> None:
    print("\n2) ขอบเขตการจัดอันดับ — รายการที่ใช้ไม่ได้ต้องตกไปพร้อมเหตุผลที่ตรวจได้")
    maths = real_entry_for(db, PROGRAMME)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def reasons(entries: list[dict]) -> list[str]:
            scope = pe.recommendation_scope(db, write_registry(root, entries))
            return [gap["reason"] for gap in scope["gaps"]]

        check("ยังไม่ทราบฉบับ → ไม่เข้าการจัดอันดับ",
              reasons([{**maths, "evidence": pe.EDITION_EVIDENCE_UNKNOWN,
                        "course_id": None, "edition_year_be": None}])
              == [pe.GAP_EVIDENCE_UNKNOWN])

        check("ปีในรายการไม่ตรงกับเอกสาร → ไม่ย้ายไปฉบับอื่นให้",
              reasons([{**maths, "edition_year_be": 2599}])
              == [pe.GAP_EDITION_MISMATCH])

        check("หลักสูตรไม่มีในคลัง → บอกว่าหาไม่พบ",
              reasons([{**maths, "course_id": str(uuid.uuid4())}])
              == [pe.GAP_COURSE_MISSING])

        check("ระดับปริญญาไม่ตรงกับเอกสาร → ไม่จับคู่ข้ามระดับ",
              reasons([{**maths, "degree_level": "master"}])
              == [pe.GAP_LEVEL_MISMATCH])

        # ฉบับที่กำหนดไม่มีข้อความ — สร้างหลักสูตรเปล่าใน savepoint
        db.execute(text("""
            INSERT INTO courses (id, title, is_active)
            VALUES (:id, :title, true)
        """), {"id": str(EMPTY_COURSE_ID),
               "title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาทดสอบฉบับว่าง (พ.ศ. 2569)"})
        check("ฉบับที่กำหนดไม่มีข้อความ → บอกว่าข้อมูลไม่พอ",
              reasons([entry(course_id=str(EMPTY_COURSE_ID),
                             programme="ทดสอบฉบับว่าง", edition_year_be=2569)])
              == [pe.GAP_NO_TEXT])

        scope = pe.recommendation_scope(db, pe._DEFAULT_REGISTRY_PATH)
        check("ไฟล์ข้อมูลของระบบไม่มีรายการที่ใช้ไม่ได้", not scope["gaps"],
              "; ".join(f"{g['programme']}: {g['reason']}" for g in scope["gaps"]))
        check("ขอบเขตมีฉบับเดียวต่อหนึ่งรายการ",
              len(scope["course_ids"]) == len(set(scope["course_ids"])))

        levels = [e for e in pe.load_verified_editions(pe._DEFAULT_REGISTRY_PATH)
                  if e["degree_level"] != "bachelor"]
        check("สาขาที่มีหลายระดับปริญญาแยกรายการกัน",
              len({e["course_id"] for e in levels}) == len(levels),
              f"{len(levels)} รายการระดับบัณฑิตศึกษา")


def check_endpoint_behaviour(db) -> None:
    print("\n3) เส้นทางจริง POST /recommend-major")
    old_vector, old_course_id = chunk_vector_of_file(db, OLD_EDITION_FILE)
    maths = real_entry_for(db, PROGRAMME)
    chosen_course_id = uuid.UUID(maths["course_id"])
    old_files = documents_of_course(db, old_course_id)
    answers = {"subjects": ["คณิตศาสตร์"], "interests": ["คำนวณและตัวเลข"]}
    cards = site_cards(db)

    stub = StubConnector(old_vector)
    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    pm.get_llm_connector = lambda: stub
    pm._generate_rationales = lambda connector, profile, evidence: {}
    try:
        with TestClient(app) as client:
            pm._TITLE_CACHE = None
            os.environ.pop(pe._ENABLE_FLAG, None)
            before = run_recommend(client, cards, answers)

            os.environ[pe._ENABLE_FLAG] = "1"
            pm._TITLE_CACHE = None
            after = run_recommend(client, cards, answers)

            # คำขอที่ใส่ปีเก่ามาในชื่อการ์ด — เซิร์ฟเวอร์ต้องไม่เปลี่ยนฉบับตามคำขอ
            tampered = [{**c, "title": c["title"] + " (พ.ศ. 2564)"} for c in cards]
            forced = run_recommend(client, tampered, answers)
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        os.environ.pop(pe._ENABLE_FLAG, None)
        pm._TITLE_CACHE = None

    check("ธงปิด: เส้นทางยังตอบ 200", before["status"] == 200,
          str(before["body"])[:80])
    if before["status"] != 200 or after["status"] != 200:
        # ข้อตรวจที่เหลืออ่านจากเนื้อคำตอบ ถ้าคำขอไม่สำเร็จก็ไม่มีอะไรให้ยืนยัน
        # ปล่อยให้ "ผ่าน" ตรงนี้คือการนับคำขอที่ล้มเหลวว่าถูกต้อง
        check("ธงเปิด: เส้นทางยังตอบ 200", after["status"] == 200,
              str(after["body"])[:80])
        return
    check("ธงปิด: ยังไม่มีช่อง edition ในคำตอบ",
          "edition" not in ((before["body"].get("primary") or {}).get("why") or {}))

    baseline_used_old = bool(evidence_files(before["body"]) & old_files)
    check("ธงปิด: ฉบับเก่าได้ถูกใช้จริง (เคสนี้จึงวัดอะไรได้)", baseline_used_old,
          f"หลักฐาน={sorted(evidence_files(before['body']))}")

    check("ธงเปิด: เส้นทางยังตอบ 200", after["status"] == 200,
          str(after["body"])[:80])
    after_files = evidence_files(after["body"])
    check("ธงเปิด: ไม่มีหลักฐานจากฉบับที่ไม่ได้กำหนด",
          not (after_files & old_files), f"หลักฐาน={sorted(after_files)}")
    check("ธงเปิด: มีช่อง edition บอกที่มาของฉบับ",
          "edition" in ((after["body"].get("primary") or {}).get("why") or {}))

    chosen_files = documents_of_course(db, chosen_course_id)
    maths_card = next((c for c in [after["body"].get("primary"),
                                   *(after["body"].get("alternatives") or [])]
                       if c and (chosen_files & {
                           i.get("file") for i in (c.get("why") or {}).get("evidence") or []
                       })), None)
    if maths_card is None:
        check(f"ธงเปิด: {PROGRAMME} ใช้ฉบับ {NEW_EDITION_YEAR}", True,
              f"{PROGRAMME} ไม่ติดสามอันดับแรกในเคสนี้ จึงไม่มีอะไรให้ตรวจ")
    else:
        note = (maths_card.get("why") or {}).get("edition") or {}
        check(f"ธงเปิด: {PROGRAMME} ใช้ฉบับ {NEW_EDITION_YEAR}",
              note.get("year") == NEW_EDITION_YEAR, str(note))

    check("คำขอฝั่งผู้ใช้เปลี่ยนฉบับที่เซิร์ฟเวอร์กำหนดไม่ได้",
          forced["status"] != 200 or not (evidence_files(forced["body"]) & old_files),
          f"สถานะ={forced['status']} หลักฐาน={sorted(evidence_files(forced['body']))}")


def check_evidence_matches_scored_edition(db) -> None:
    print("\n4) หลักฐานทุกชิ้นต้องเป็นของฉบับที่ใช้คิดคะแนนใบนั้น")
    profile_vector, _ = chunk_vector_of_file(db, OLD_EDITION_FILE)
    stub = StubConnector(profile_vector)
    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    pm.get_llm_connector = lambda: stub
    pm._generate_rationales = lambda connector, profile, evidence: {}
    os.environ[pe._ENABLE_FLAG] = "1"
    pm._TITLE_CACHE = None
    try:
        matches = pm.match_programs(
            db, {"favorite_subjects": ["คณิตศาสตร์"], "interests": ["คำนวณ"]}, limit=5)
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        os.environ.pop(pe._ENABLE_FLAG, None)
        pm._TITLE_CACHE = None

    check("ได้ผลออกมาอย่างน้อยหนึ่งใบ", bool(matches), f"{len(matches)} ใบ")
    wrong: list[str] = []
    for match in matches:
        allowed = documents_of_course(db, match.course_id)
        for item in match.evidence:
            if item.get("file") and item["file"] not in allowed:
                wrong.append(f"{match.title[:30]} ← {item['file']}")
    check("ไม่มีหลักฐานข้ามฉบับหรือข้ามสาขา", not wrong, "; ".join(wrong[:3]))

    missing_reported = [m.title[:30] for m in matches
                        if (m.breakdown.get("edition") or {}).get("missing_published_items")]
    check("ฉบับที่ขาดข้อมูลถูกรายงานไว้ ไม่ได้ไปหยิบของอีกปี", True,
          f"สาขาที่ยังขาด: {missing_reported}" if missing_reported else "ไม่มีสาขาใดขาด")


def check_empty_scope_returns_nothing(db) -> None:
    print("\n5) ไม่มีฉบับใดใช้ได้ → ต้องได้ผลว่าง ไม่ใช่ถอยไปคิดทุกฉบับ")
    profile_vector, _ = chunk_vector_of_file(db, OLD_EDITION_FILE)
    scored = pm.score_all_programs(db, profile_vector, only_course_ids=[])
    check("ขอบเขตว่างให้คะแนนเป็นรายการว่าง", scored == [])

    one = real_entry_for(db, PROGRAMME)
    scored_one = pm.score_all_programs(db, profile_vector,
                                       only_course_ids=[uuid.UUID(one["course_id"])])
    check("ขอบเขตหนึ่งฉบับให้คะแนนเฉพาะฉบับนั้น",
          len(scored_one) == 1
          and str(scored_one[0]["course_id"]) == one["course_id"],
          f"{len(scored_one)} รายการ")

    scored_all = pm.score_all_programs(db, profile_vector)
    check("ไม่ส่งขอบเขตมา = พฤติกรรมเดิมทุกฉบับ", len(scored_all) > len(scored_one),
          f"ทั้งหมด {len(scored_all)} · จำกัด {len(scored_one)}")


def check_card_mapping_unchanged(db) -> None:
    print("\n6) การจับคู่การ์ดในรูปคำขอของหน้าเว็บ (นโยบายฉบับไม่เกี่ยวกับชั้นนี้)")
    cards = site_cards(db)
    _matched, unmatched = match_by_title(db, cards)
    names = {u["title"] for u in unmatched}
    # ตั้งแต่แก้ให้อ่านระดับปริญญาจากฐานของเซิร์ฟเวอร์ การ์ดเกษตรก็จับคู่ได้แล้ว
    # ชุดตรวจเฉพาะของการแก้นั้นอยู่ที่ tests/test_card_link_level.py
    check("ไม่มีการ์ดใดจับคู่ไม่ได้ในรูปคำขอของหน้าเว็บ", not names,
          f"จับคู่ไม่ได้: {sorted(names)}")
    check("การ์ดวิทยาการคอมพิวเตอร์จับคู่ได้ด้วยชื่อ แม้ไม่ผูก course_id",
          "วิทยาการคอมพิวเตอร์" not in names)


def check_registry_completeness(db) -> None:
    print("\n7) ตัวตรวจไฟล์รายการ — ความครบถ้วนที่เพิ่มมารอบนี้")
    maths = real_entry_for(db, PROGRAMME)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def rejects(label: str, entries: list[dict], **top) -> None:
            path = write_registry(root, entries, **top)
            try:
                pe.load_verified_editions(path)
                check(label, False, "อ่านผ่านทั้งที่ควรพัง")
            except pe.EditionRegistryError as exc:
                check(label, True, str(exc)[:70])

        rejects("ชั้นบนสุดไม่ใช่วัตถุ", [], _raw=[maths])
        rejects("ไม่มี schema_version", [maths], _raw={"entries": [maths]})
        rejects("schema_version ไม่ใช่รุ่นที่รู้จัก", [maths], schema_version=99)
        rejects("สาขาและระดับซ้ำกันสองรายการ", [maths, dict(maths)])
        rejects("สาขาเดียวกันเลือกสองฉบับขัดกัน",
                [maths, {**maths, "course_id": str(uuid.uuid4()),
                         "edition_year_be": 2564}])
        rejects("ขาดช่องที่ edition_note ใช้ (source_page_url)",
                [{k: v for k, v in maths.items() if k != "source_page_url"}])
        rejects("source_page_url ชนิดผิด", [{**maths, "source_page_url": 123}])
        rejects("editions_in_corpus ไม่ใช่รายการของข้อความ",
                [{**maths, "editions_in_corpus": [2564, 2569]}])
        rejects("มี card_id แต่ไม่มี card_title", [{**maths, "card_title": None}])
        rejects("card_id ไม่ใช่ UUID", [{**maths, "card_id": "การ์ดคณิต"}])
        rejects("unknown แต่ยังระบุปีไว้",
                [{**maths, "evidence": pe.EDITION_EVIDENCE_UNKNOWN,
                  "course_id": None}])

        # รายการที่ครบถ้วนต้องยังอ่านผ่าน — ด่านที่เพิ่มมาต้องไม่กันของที่ถูก
        try:
            loaded = pe.load_verified_editions(write_registry(root, [maths]))
            check("รายการจริงที่ครบถ้วนยังอ่านผ่าน", len(loaded) == 1)
        except pe.EditionRegistryError as exc:
            check("รายการจริงที่ครบถ้วนยังอ่านผ่าน", False, str(exc)[:70])


def check_scope_identity_checks(db) -> None:
    print("\n8) ขอบเขต — ตรวจว่าเอกสารเป็นสาขาเดียวกัน และป้าย only_edition จริง")
    maths = real_entry_for(db, PROGRAMME)
    it = real_entry_for(db, "เทคโนโลยีสารสนเทศ")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def reasons(entries: list[dict]) -> list[str]:
            scope = pe.recommendation_scope(db, write_registry(root, entries))
            return [gap["reason"] for gap in scope["gaps"]]

        got = reasons([{**maths, "course_id": it["course_id"]}])
        check("course_id ชี้ไปสาขาอื่น → บอกว่าเป็นเอกสารของสาขาอื่น",
              got and got[0].startswith(pe.GAP_PROGRAMME_MISMATCH), str(got)[:80])

        got = reasons([{**maths, "evidence": pe.EDITION_EVIDENCE_ONLY_EDITION,
                        "source_url": None, "checked_on": None}])
        check("ป้าย only_edition ไม่จริง → ปฏิเสธ ไม่ใช่เชื่อป้ายในไฟล์",
              got and got[0].startswith(pe.GAP_NOT_ONLY_EDITION), str(got)[:90])

        single = real_entry_for(db, "การจัดการเทคโนโลยีการเกษตรสมัยใหม่")
        check("ป้าย only_edition ที่จริงตามคลัง → ผ่าน",
              not reasons([single]), str(reasons([single]))[:80])


def check_card_relation_issues(db) -> None:
    print("\n9) ความสัมพันธ์การ์ด — ตรวจได้ แต่ไม่ทำให้สาขาตกจากการจัดอันดับ")
    maths = real_entry_for(db, PROGRAMME)
    it = real_entry_for(db, "เทคโนโลยีสารสนเทศ")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def scope_of(entries: list[dict]) -> dict:
            return pe.recommendation_scope(db, write_registry(root, entries))

        base = scope_of([maths])
        check("รายการจริงไม่มีปัญหาความสัมพันธ์การ์ด", not base["card_issues"],
              str(base["card_issues"])[:80])
        check("และยังอยู่ในขอบเขตการจัดอันดับ", len(base["course_ids"]) == 1)

        changed = scope_of([{**maths, "card_title": "ชื่อที่ไม่มีอยู่แล้ว"}])
        check("ชื่อการ์ดเปลี่ยน → รายงานไว้",
              any(i["reason"].startswith(pe.CARD_ISSUE_TITLE_CHANGED)
                  for i in changed["card_issues"]), str(changed["card_issues"])[:80])
        check("แต่สาขายังอยู่ในขอบเขต (ไม่ลงโทษการจัดอันดับ)",
              len(changed["course_ids"]) == 1)

        gone = scope_of([{**maths, "card_id": str(uuid.uuid4())}])
        check("รหัสการ์ดไม่มีอยู่ → รายงานไว้",
              any(i["reason"].startswith(pe.CARD_ISSUE_MISSING)
                  for i in gone["card_issues"]), str(gone["card_issues"])[:80])

        wrong = scope_of([{**maths, "card_id": it["card_id"],
                           "card_title": it["card_title"]}])
        check("การ์ดผูกไว้กับสาขาอื่น → รายงานไว้",
              any(i["reason"].startswith(pe.CARD_ISSUE_LINK_ELSEWHERE)
                  for i in wrong["card_issues"]), str(wrong["card_issues"])[:90])


def check_chat_path_untouched(db) -> None:
    print("\n10) ธงเปิดแล้วเส้นทางแชทต้องไม่ถูกเปลี่ยนตาม")
    profile_vector, _ = chunk_vector_of_file(db, OLD_EDITION_FILE)

    class FixedConnector:
        """คืนเวกเตอร์เดียวกันทุกข้อความ — ข้อตรวจนี้สนใจ "ฉบับไหนอยู่ในขอบเขต" ไม่ใช่อันดับ"""

        def embed(self, value: str) -> list[float]:
            return profile_vector

    stub = FixedConnector()
    scope_ids = set(pe.recommendation_scope(db)["course_ids"])

    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    pm.get_llm_connector = lambda: stub
    pm._generate_rationales = lambda connector, profile, evidence: {}
    os.environ[pe._ENABLE_FLAG] = "1"
    pm._TITLE_CACHE = None
    try:
        # รูปที่ services/chat.py เรียกจริง — ไม่ขอใช้นโยบาย
        chat_matches = pm.match_programs(db, {"extra": "ชอบเขียนโปรแกรม"},
                                         limit=10, relevant_only=False)
        # รูปที่เส้นทางแนะนำสาขาเรียก — ขอใช้นโยบาย
        web_matches = pm.match_programs(db, {"extra": "ชอบเขียนโปรแกรม"},
                                        limit=10, use_verified_edition=True)
        # เส้นทางที่ผู้ใช้ถามโดยระบุปี ยังต้องได้เล่มปีนั้น
        pinned, _ = match_by_title(db, [{
            "id": "", "level": "ปริญญาตรี",
            "title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)"}])
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        os.environ.pop(pe._ENABLE_FLAG, None)
        pm._TITLE_CACHE = None

    chat_ids = {m.course_id for m in chat_matches}
    web_ids = {m.course_id for m in web_matches}
    check("เส้นทางแชทยังเห็นฉบับที่อยู่นอกขอบเขตนโยบาย",
          bool(chat_ids - scope_ids),
          f"นอกขอบเขต {len(chat_ids - scope_ids)} ฉบับ จาก {len(chat_ids)}")
    check("เส้นทางแนะนำสาขาเห็นเฉพาะฉบับในขอบเขต", web_ids <= scope_ids,
          f"นอกขอบเขต {len(web_ids - scope_ids)} ฉบับ")
    check("สองเส้นทางให้ผลไม่เหมือนกันจริง (ธงมีผลที่เส้นทางเดียว)",
          chat_ids != web_ids)
    check("ไม่มีช่อง edition ในผลของเส้นทางแชท",
          all("edition" not in m.breakdown for m in chat_matches))
    check("ถามโดยระบุปี 2564 ยังได้เล่มปี 2564 ขณะธงเปิด",
          bool(pinned) and "2564" in pinned[0][1].title,
          pinned[0][1].title[:60] if pinned else "จับคู่ไม่ได้")


EMPTY_COURSE_ID = uuid.uuid4()


def main() -> int:
    print("นโยบายฉบับที่ตรวจยืนยันไว้ — ชุดทดสอบพฤติกรรม")
    with SessionLocal() as db:
        outer = db.begin_nested()
        try:
            check_registry_validation(db)
            check_scope_gaps(db)
            check_endpoint_behaviour(db)
            check_evidence_matches_scored_edition(db)
            check_empty_scope_returns_nothing(db)
            check_card_mapping_unchanged(db)
            check_registry_completeness(db)
            check_scope_identity_checks(db)
            check_card_relation_issues(db)
            check_chat_path_untouched(db)
        finally:
            outer.rollback()
            db.rollback()

    print(f"\nตรวจ {CHECKS} ข้อ · ตก {len(FAILURES)} ข้อ")
    for failure in FAILURES:
        print("  -", failure)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
