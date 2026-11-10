"""
การจับคู่การ์ดต้องอ่านระดับปริญญาและความสัมพันธ์จากฐานของเซิร์ฟเวอร์ ไม่ใช่จาก payload

    python -m tests.test_card_link_level

ต้องมี DATABASE_URL ชี้ไปฐานที่มี schema web และคลังเอกสาร (ใช้ฐานทดสอบ)
**ไม่เรียก Gemini และไม่เรียก embedding ของจริง** — ขั้นจัดอันดับใช้เวกเตอร์จากคลัง
และขั้นเขียนเหตุผลถูกแทนด้วยผลว่าง

อาการที่ชุดนี้คุมไว้ (ตรวจพบ 10 พ.ย. 2569)
----------------------------------------
ทางสำรองการจับคู่ด้วย `course_id` (คอมมิต 733b4a8) บังคับว่าการ์ดต้องบอกระดับปริญญามา
แต่หน้าเว็บส่ง `level` มาเฉพาะเส้นทางเปรียบเทียบ · เส้นทางแนะนำสาขาส่งแถวจาก
`/site/courses` ตรง ๆ ซึ่งไม่มีช่องนั้น ผลคือทางสำรอง **ไม่เคยทำงานในเส้นทางที่มัน
ถูกเขียนขึ้นมาแก้** การ์ด "เทคโนโลยีการเกษตรสมัยใหม่" จึงยังถูกข้ามทุกครั้งที่จัดอันดับ

ชุดนี้ไม่พิสูจน์ว่าสาขานี้ "ควรได้อันดับดี" — พิสูจน์แค่ว่ามันไม่ถูกข้ามอีกแล้ว
และพิสูจน์ว่า payload ที่ปลอมค่ามาเปลี่ยนเล่มที่ระบบหยิบไม่ได้

ข้อมูลที่แก้ทั้งหมดอยู่ใน savepoint แล้วย้อนกลับ **ฐานข้อมูลไม่ถูกเปลี่ยนถาวร**
"""
from __future__ import annotations

import json
import sys
import uuid

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import web_rate_limiter
from app.db.session import SessionLocal
from app.main import app
from app.services import program_match as pm
from app.services import web_compat as wc
from app.services.web_compat import match_by_title

RECOMMEND_PATH = "/recommend-major"
AGRI_CARD = "เทคโนโลยีการเกษตรสมัยใหม่"
AGRI_DOC = "การจัดการเทคโนโลยีการเกษตรสมัยใหม่"
GRADUATE_LEVELS = ("ปริญญาโท", "ปริญญาเอก")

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


def cards_as_web_sends(db) -> list[dict]:
    """
    รูปคำขอของหน้าแนะนำสาขา — แถวจาก /site/courses กรองบัณฑิตศึกษาออก **ไม่มีช่อง level**

    ตรวจกับ bundle ที่ปล่อยใช้งานอยู่ (release-compare-button-2569-11-09)
    """
    rows = db.execute(text("""
        SELECT id::text AS id, title, coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE is_published ORDER BY title
    """)).all()
    return [{"id": r.id, "title": r.title}
            for r in rows if r.level not in GRADUATE_LEVELS]


def card_row(db, title: str) -> dict:
    row = db.execute(text("""
        SELECT id::text AS id, title, course_id::text AS course_id,
               coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE title = :t AND is_published
    """), {"t": title}).first()
    if row is None:
        raise AssertionError(f"ไม่พบการ์ดที่เผยแพร่ชื่อ {title!r} ในฐานทดสอบ")
    return {"id": row.id, "title": row.title, "course_id": row.course_id,
            "level": row.level}


def matched_titles(db, sent: list[dict]) -> dict[str, str]:
    matched, _unmatched = match_by_title(db, sent)
    return {item["id"]: course.title for item, course in matched}


def unmatched_titles(db, sent: list[dict]) -> set[str]:
    _matched, unmatched = match_by_title(db, sent)
    return {item["title"] for item in unmatched}


def chunk_vector(db, filename: str) -> list[float]:
    row = db.execute(text("""
        SELECT ch.embedding::text AS vec
          FROM course_chunks ch JOIN course_documents d ON d.id = ch.document_id
         WHERE d.original_filename = :f ORDER BY length(ch.content) DESC LIMIT 1
    """), {"f": filename}).first()
    if row is None:
        raise AssertionError(f"ไม่พบชิ้นข้อความของไฟล์ {filename}")
    return json.loads(row.vec)


class StubConnector:
    """คืนเวกเตอร์เดิมทุกครั้ง — พอสำหรับข้อตรวจที่สนใจว่า "การ์ดใบไหนถูกแสดง" """

    def __init__(self, vector: list[float]) -> None:
        self._vector = vector

    def embed(self, value: str) -> list[float]:
        return self._vector


# ────────────────────────────── ข้อตรวจ ──────────────────────────────

def check_recommend_payload(db) -> None:
    print("\n1) รูปคำขอของหน้าเว็บจริง (ไม่มีช่อง level)")
    sent = cards_as_web_sends(db)
    check("ส่งการ์ดปริญญาตรีเท่านั้น", len(sent) == 12, f"{len(sent)} ใบ")
    check("ไม่มีใบใดมีช่อง level", all("level" not in c for c in sent))

    unmatched = unmatched_titles(db, sent)
    check(f"การ์ด {AGRI_CARD} จับคู่ได้แล้ว", AGRI_CARD not in unmatched,
          f"จับคู่ไม่ได้: {sorted(unmatched) or 'ไม่มี'}")
    check("ไม่มีการ์ดใดจับคู่ไม่ได้", not unmatched, f"{sorted(unmatched)}")

    agri = card_row(db, AGRI_CARD)
    got = matched_titles(db, sent).get(agri["id"], "")
    check(f"และจับคู่ไปที่เล่มของ {AGRI_DOC}", AGRI_DOC in got, got[:60])

    # ปิดการอ่านระดับจากฐาน = สภาพก่อนแก้ ต้องกลับไปจับคู่ไม่ได้เหมือนเดิม
    original = wc._card_degree_levels
    wc._card_degree_levels = lambda db_, ids: {}
    try:
        before = unmatched_titles(db, sent)
    finally:
        wc._card_degree_levels = original
    check("ก่อนแก้ การ์ดนี้จับคู่ไม่ได้ (เคสนี้จึงวัดอะไรได้)", AGRI_CARD in before,
          f"จับคู่ไม่ได้: {sorted(before)}")


def check_payload_cannot_forge(db) -> None:
    print("\n2) ค่าที่ปลอมมาใน payload ต้องเปลี่ยนเล่มที่หยิบไม่ได้")
    agri = card_row(db, AGRI_CARD)
    cs = card_row(db, "วิทยาการคอมพิวเตอร์")

    forged_level = [{"id": agri["id"], "title": agri["title"], "level": "ปริญญาโท"}]
    got = matched_titles(db, forged_level).get(agri["id"], "")
    check("ปลอม level เป็นปริญญาโท → ยังได้เล่มปริญญาตรีของสาขานั้น",
          AGRI_DOC in got and "มหาบัณฑิต" not in got, got[:60] or "จับคู่ไม่ได้")

    # ช่องนอกสัญญา (course_id) ต้องไม่มีผล — ชั้นตรวจรูปแบบของเส้นทางทิ้งไปอยู่แล้ว
    # และชั้นจับคู่ก็ไม่อ่านช่องนี้
    forged_link = [{"id": agri["id"], "title": agri["title"],
                    "course_id": cs["course_id"]}]
    got = matched_titles(db, forged_link).get(agri["id"], "")
    check("ปลอม course_id ใน payload → ยังได้เล่มของสาขาตามความสัมพันธ์ในฐาน",
          AGRI_DOC in got, got[:60] or "จับคู่ไม่ได้")

    # สวมรหัสการ์ดที่ยังไม่ผูก course_id แล้วใส่ชื่อสาขาอื่น — ต้องไม่ได้เล่มของชื่อนั้น
    #
    # การ์ดวิทยาการคอมพิวเตอร์ยังไม่ผูก course_id (ข้อค้างที่บันทึกไว้ในรายงาน)
    # ทางสำรองจึงใช้ไม่ได้ และชื่อที่ส่งมาก็เทียบไม่ติดเล่มใด ผลที่ถูกคือ "จับคู่ไม่ได้"
    # ไม่ใช่หยิบเล่มของสาขาตามชื่อใน payload มาให้
    swapped = [{"id": cs["id"], "title": agri["title"]}]
    got = matched_titles(db, swapped).get(cs["id"], "")
    check("สวมรหัสการ์ดที่ไม่ผูกไว้ → ไม่ได้เล่มของสาขาตามชื่อใน payload",
          AGRI_DOC not in got, got[:60] or "จับคู่ไม่ได้ (ถูกต้อง)")

    # สวมรหัสการ์ดที่ผูก course_id ไว้ — ความสัมพันธ์ในฐานต้องชนะชื่อใน payload
    maths = card_row(db, "คณิตศาสตร์")
    swapped_linked = [{"id": maths["id"], "title": agri["title"]}]
    got = matched_titles(db, swapped_linked).get(maths["id"], "")
    check("สวมรหัสการ์ดที่ผูกไว้ → ได้เล่มของสาขาที่ฐานผูกไว้ ไม่ใช่ของชื่อที่ส่งมา",
          "คณิตศาสตร์" in got and AGRI_DOC not in got,
          got[:60] or "จับคู่ไม่ได้")


def check_card_state(db) -> None:
    print("\n3) สถานะของการ์ดในฐาน")
    agri = card_row(db, AGRI_CARD)
    sent = [{"id": agri["id"], "title": agri["title"]}]

    missing = [{"id": str(uuid.uuid4()), "title": AGRI_CARD}]
    check("รหัสการ์ดที่ไม่มีจริง → จับคู่ไม่ได้",
          AGRI_CARD in unmatched_titles(db, missing))

    check("รหัสที่ไม่ใช่ UUID → จับคู่ไม่ได้",
          AGRI_CARD in unmatched_titles(db, [{"id": "ไม่ใช่รหัส", "title": AGRI_CARD}]))

    with db.begin_nested() as unpublish:
        db.execute(text("update web.site_courses set is_published = false where id = :i"),
                   {"i": agri["id"]})
        check("การ์ดที่ไม่เผยแพร่ → จับคู่ไม่ได้",
              AGRI_CARD in unmatched_titles(db, sent))
        unpublish.rollback()

    with db.begin_nested() as unlink:
        db.execute(text("update web.site_courses set course_id = null where id = :i"),
                   {"i": agri["id"]})
        check("การ์ดที่ยังไม่ผูก course_id → จับคู่ไม่ได้ (ไม่เดาจากชื่อ)",
              AGRI_CARD in unmatched_titles(db, sent))
        unlink.rollback()

    with db.begin_nested() as relevel:
        db.execute(text("""update web.site_courses
                             set detail = jsonb_set(coalesce(detail, '{}'::jsonb),
                                                    '{level}', '\"ปริญญาโท\"')
                           where id = :i"""), {"i": agri["id"]})
        check("การ์ดที่ฐานบอกว่าเป็นปริญญาโท แต่ผูกกับเล่มปริญญาตรี → จับคู่ไม่ได้",
              AGRI_CARD in unmatched_titles(db, sent))
        relevel.rollback()


def check_degree_levels_not_crossed(db) -> None:
    print("\n4) ชื่อเดียวกันต่างระดับปริญญาต้องไม่จับคู่ข้ามกัน")
    master = card_row(db, "(ปริญญาโท) การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน")
    doctoral = card_row(db, "(ปริญญาเอก) การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน")
    check("การ์ดสองใบนี้ฐานบอกระดับไว้ต่างกัน",
          master["level"] == "ปริญญาโท" and doctoral["level"] == "ปริญญาเอก",
          f"{master['level']} / {doctoral['level']}")

    got = matched_titles(db, [{"id": master["id"], "title": master["title"]},
                              {"id": doctoral["id"], "title": doctoral["title"]}])
    check("การ์ดปริญญาโทได้เล่มมหาบัณฑิต",
          "มหาบัณฑิต" in got.get(master["id"], ""), got.get(master["id"], "")[:60])
    check("การ์ดปริญญาเอกได้เล่มดุษฎีบัณฑิต",
          "ดุษฎีบัณฑิต" in got.get(doctoral["id"], ""),
          got.get(doctoral["id"], "")[:60])
    check("สองใบไม่ได้เล่มเดียวกัน",
          got.get(master["id"]) != got.get(doctoral["id"]))

    # ปลอมระดับใน payload ของการ์ดปริญญาเอกให้เป็นโท — ฐานต้องชนะ
    forged = matched_titles(db, [{"id": doctoral["id"], "title": doctoral["title"],
                                  "level": "ปริญญาโท"}])
    check("ปลอมระดับของการ์ดปริญญาเอกเป็นโท → ยังได้เล่มดุษฎีบัณฑิต",
          "ดุษฎีบัณฑิต" in forged.get(doctoral["id"], ""),
          forged.get(doctoral["id"], "")[:60] or "จับคู่ไม่ได้")


def check_compare_route_unchanged(db) -> None:
    print("\n5) เส้นทางเปรียบเทียบไม่เปลี่ยนพฤติกรรมสำหรับการ์ดที่จับคู่ได้อยู่แล้ว")
    # รูปคำขอของหน้าเปรียบเทียบ — ส่ง level จาก detail.level ของการ์ด
    rows = db.execute(text("""
        SELECT id::text AS id, title, coalesce(detail->>'level', '') AS level
          FROM web.site_courses WHERE is_published ORDER BY title
    """)).all()
    sent = [{"id": r.id, "title": r.title, "level": r.level} for r in rows]
    matched, unmatched = match_by_title(db, sent)
    check("ทุกการ์ดยังจับคู่ได้ในรูปคำขอของหน้าเปรียบเทียบ", not unmatched,
          f"จับคู่ไม่ได้: {[u['title'] for u in unmatched]}")
    check("จำนวนที่จับคู่ได้เท่ากับจำนวนการ์ด", len(matched) == len(sent),
          f"{len(matched)}/{len(sent)}")

    # ผู้เรียกฝั่งเซิร์ฟเวอร์ที่ไม่มีรหัสการ์ด (เช่น /course-facts) ยังใช้ช่อง level ของตัวเองได้
    no_id = [{"id": "", "title": "การจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชน",
              "level": "ปริญญาเอก"}]
    got = matched_titles(db, no_id).get("", "")
    check("ผู้เรียกที่ไม่มีรหัสการ์ดยังใช้ช่อง level ของตัวเองได้",
          "ดุษฎีบัณฑิต" in got, got[:60] or "จับคู่ไม่ได้")


def check_through_endpoint(db) -> None:
    print("\n6) ผ่านเส้นทางจริง POST /recommend-major ด้วยรูปคำขอของหน้าเว็บ")
    sent = cards_as_web_sends(db)
    # โปรไฟล์เกษตร — ใช้เวกเตอร์ของเล่มเกษตรเองเป็นโปรไฟล์ เพื่อให้สาขานี้ควรติดอันดับ
    stub = StubConnector(chunk_vector(db, "atm.pdf"))
    agri_card_id = card_row(db, AGRI_CARD)["id"]

    original_connector = pm.get_llm_connector
    original_rationales = pm._generate_rationales
    original_levels = wc._card_degree_levels
    pm.get_llm_connector = lambda: stub
    pm._generate_rationales = lambda connector, profile, evidence: {}
    app.dependency_overrides[web_rate_limiter] = lambda: None
    try:
        with TestClient(app) as client:
            answers = {"subjects": ["เกษตร"], "interests": ["การเกษตรและอาหาร"]}
            pm._TITLE_CACHE = None
            after = client.post(RECOMMEND_PATH,
                                json={"answers": answers, "courses": sent})
            wc._card_degree_levels = lambda db_, ids: {}
            pm._TITLE_CACHE = None
            before = client.post(RECOMMEND_PATH,
                                 json={"answers": answers, "courses": sent})
    finally:
        pm.get_llm_connector = original_connector
        pm._generate_rationales = original_rationales
        wc._card_degree_levels = original_levels
        app.dependency_overrides.pop(web_rate_limiter, None)
        pm._TITLE_CACHE = None

    check("เส้นทางตอบ 200 ทั้งก่อนและหลังแก้",
          before.status_code == 200 and after.status_code == 200,
          f"{before.status_code} / {after.status_code}")
    if before.status_code != 200 or after.status_code != 200:
        return

    def shown_ids(response) -> list[str]:
        body = response.json()
        return [c["courseId"] for c in
                [body.get("primary"), *(body.get("alternatives") or [])] if c]

    check("ก่อนแก้ การ์ดเกษตรไม่ถูกแสดง (เคสนี้จึงวัดอะไรได้)",
          agri_card_id not in shown_ids(before), str(shown_ids(before)))
    check("หลังแก้ การ์ดเกษตรถูกแสดง", agri_card_id in shown_ids(after),
          str(shown_ids(after)))


def main() -> int:
    print("การจับคู่การ์ดด้วยข้อมูลฝั่งเซิร์ฟเวอร์ — ชุดทดสอบพฤติกรรม")
    with SessionLocal() as db:
        outer = db.begin_nested()
        try:
            check_recommend_payload(db)
            check_payload_cannot_forge(db)
            check_card_state(db)
            check_degree_levels_not_crossed(db)
            check_compare_route_unchanged(db)
            check_through_endpoint(db)
        finally:
            outer.rollback()
            db.rollback()

    print(f"\nตรวจ {CHECKS} ข้อ · ตก {len(FAILURES)} ข้อ")
    for failure in FAILURES:
        print("  -", failure)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
