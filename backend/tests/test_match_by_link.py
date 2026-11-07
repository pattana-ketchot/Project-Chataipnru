"""
ทางสำรองการจับคู่การ์ดกับเอกสาร เมื่อชื่อบนการ์ดไม่ตรงกับชื่อในเล่ม มคอ.2

    python -m tests.test_match_by_link

ต้องมี DATABASE_URL ชี้ไปฐานที่มี schema web และคลังเอกสาร (ใช้ฐานทดสอบ)

อาการที่ชุดนี้คุมไว้ (ตรวจพบ 7 พ.ย. 2569)
----------------------------------------
การ์ด "เทคโนโลยีการเกษตรสมัยใหม่" คู่กับเล่ม "…สาขาวิชา**การจัดการ**เทคโนโลยีการเกษตร
สมัยใหม่…" เทียบชื่อแล้วได้คนละคีย์ จึงจับคู่ไม่ได้ และ `web_compat.py` ฝั่งเส้นทาง
แนะนำสาขาจะข้ามการ์ดที่จับคู่ไม่ได้ทิ้งเงียบ ๆ ผลคือสาขานี้ **ไม่ติด 3 อันดับแรกเลย
สักเคสใน 26 โปรไฟล์** ไม่ว่าคะแนนจะเป็นเท่าไร

ชุดนี้ไม่พิสูจน์ว่าสาขานี้ "ควรได้อันดับดี" — พิสูจน์แค่ว่ามันไม่ถูกข้ามอีกแล้ว
และไม่ต้องเรียก embedding หรือ Gemini เลย
"""
from __future__ import annotations

import sys
import uuid

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.api.routes.web_compat import _rank_key
from app.db.session import SessionLocal
from app.models.course import Course
from app.services import web_compat as wc
from app.services.course_scope import degree_level_of, degree_of_title
from app.services.web_compat import match_by_title

CARD = "เทคโนโลยีการเกษตรสมัยใหม่"
DOC = "การจัดการเทคโนโลยีการเกษตรสมัยใหม่"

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


def cards(db) -> list[dict]:
    """การ์ดจริงจาก web.site_courses กรองบัณฑิตศึกษาออกเหมือนที่หน้าเว็บทำ"""
    rows = db.execute(text("""
        select id::text, title, detail->>'level' as level
        from web.site_courses where is_published order by title
    """)).all()
    return [{"id": r[0], "title": r[1], "level": r[2] or ""}
            for r in rows if (r[2] or "") not in ("ปริญญาโท", "ปริญญาเอก")]


def run(db, sent):
    matched, unmatched = match_by_title(db, sent)
    return ({item["id"]: course for item, course in matched},
            {item["id"] for item in unmatched})


def without_link(db, sent):
    """ผลแบบก่อนแก้ — ปิดทางสำรองชั่วคราวเพื่อเทียบว่าพฤติกรรมเดิมไม่เปลี่ยน"""
    original = wc._linked_course_id
    wc._linked_course_id = lambda *a, **k: None
    try:
        return run(db, sent)
    finally:
        wc._linked_course_id = original


def main(argv=None) -> int:
    with SessionLocal() as db:
        site = cards(db)
        agri = next((c for c in site if c["title"] == CARD), None)
        if agri is None:
            print(f"** ข้ามการทดสอบ: ไม่มีการ์ด {CARD} ในฐานนี้ **")
            return 0

        # ── 1. ก่อนแก้: การ์ดนี้จับคู่ไม่ได้ · หลังแก้: จับคู่ได้ ──────
        print("1. การ์ดที่ชื่อไม่ตรงกับเล่ม")
        before_picked, before_missed = without_link(db, site)
        after_picked, after_missed = run(db, site)
        check("ก่อนแก้ การ์ดนี้จับคู่ไม่ได้", agri["id"] in before_missed)
        check("หลังแก้ การ์ดนี้จับคู่ได้", agri["id"] in after_picked)
        got = after_picked.get(agri["id"])
        check("ได้เล่มที่ถูกต้อง", got is not None and DOC in got.title,
              got.title if got else "-")
        check("เล่มที่ได้เป็นระดับปริญญาตรี",
              got is not None and degree_level_of(degree_of_title(got.title)) == "bachelor")

        # ── 2. การ์ดที่เหลือต้องได้ผลเหมือนเดิมทุกใบ ──────────────────
        print()
        print("2. การ์ดที่เทียบชื่อได้อยู่แล้ว")
        same = all(before_picked.get(k) is not None
                   and after_picked.get(k) is not None
                   and before_picked[k].id == after_picked[k].id
                   for k in before_picked)
        check(f"ทุกใบที่เคยจับคู่ได้ ({len(before_picked)} ใบ) ยังได้เล่มเดิมทุกใบ", same)
        check("ไม่มีการ์ดใดจับคู่ไม่ได้เหลืออยู่", not after_missed, str(sorted(after_missed)))
        check("จับคู่ได้ครบทุกการ์ดที่ส่งไป", len(after_picked) == len(site),
              f"{len(after_picked)}/{len(site)}")
        check("ไม่มีสองการ์ดชี้เล่มเดียวกัน",
              len({c.id for c in after_picked.values()}) == len(after_picked))

        # ── 3. ด่านป้องกันของทางสำรอง ────────────────────────────────
        print()
        print("3. กรณีที่ทางสำรองต้องไม่ยอมจับคู่")
        bogus = str(uuid.uuid4())
        _, missed = run(db, [{"id": bogus, "title": CARD, "level": "ปริญญาตรี"}])
        check("รหัสการ์ดที่ไม่มีอยู่จริง ไม่ผ่านทางสำรอง", missed == {bogus})

        _, missed = run(db, [{"id": "ไม่ใช่ uuid", "title": CARD, "level": "ปริญญาตรี"}])
        check("รหัสการ์ดที่ไม่ใช่ uuid ไม่ทำให้พัง และไม่ผ่านทางสำรอง", missed == {"ไม่ใช่ uuid"})

        _, missed = run(db, [{"id": "", "title": CARD, "level": "ปริญญาตรี"}])
        check("การ์ดที่ไม่มีรหัส ไม่ผ่านทางสำรอง", missed == {""})

        _, missed = run(db, [{**agri, "level": "ปริญญาโท"}])
        check("ระดับปริญญาไม่ตรงกับเล่มที่ผูกไว้ ไม่ผ่านทางสำรอง", missed == {agri["id"]},
              "การ์ดบอกโท แต่เล่มที่ผูกไว้เป็นตรี")

        _, missed = run(db, [{**agri, "title": f"{CARD} (พ.ศ. 2500)"}])
        check("ระบุปีหลักสูตรมาแล้วไม่มีเล่มปีนั้น ไม่ถอยมาใช้ทางสำรอง",
              missed == {agri["id"]}, "คงกติกาเดิมที่ว่าระบุปี = ต้องได้เล่มปีนั้น")

        # ── 4. สองการ์ดชี้เล่มเดียวกัน ต้องไม่เดาจับคู่ ───────────────
        print()
        print("4. การ์ดสองใบชี้เล่มเดียวกัน")
        twin = {"id": str(uuid.uuid4()),
                "title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชา" + DOC,
                "level": "ปริญญาตรี"}
        picked, missed = run(db, [twin, agri])
        check("ใบที่เทียบชื่อได้ ยังจับคู่ได้ตามเดิม", twin["id"] in picked)
        check("ใบที่ต้องใช้ทางสำรอง ถูกตีว่าจับคู่ไม่ได้ ไม่ใช่จับซ้ำเล่มเดิม",
              agri["id"] in missed, "กันไม่ให้เล่มเดียวโผล่สองการ์ด")

        # ── 5. เส้นทางประกอบผลของ /recommend-major ────────────────────
        #
        # จำลองผลจัดอันดับ ไม่เรียก embedding และไม่เรียก Gemini
        print()
        print("5. เส้นทางประกอบผล /recommend-major (web_compat.py:782-792)")
        matched, _ = match_by_title(db, site)
        back = {_rank_key(course.title): item["id"] for item, course in matched}

        class FakeMatch:
            def __init__(self, title): self.title = title

        agri_course = after_picked[agri["id"]]
        fake_ranking = [FakeMatch(agri_course.title)] + [
            FakeMatch(c.title) for k, c in after_picked.items() if k != agri["id"]][:4]

        ranked, used = [], set()
        for m in fake_ranking:
            web_id = back.get(_rank_key(m.title))
            if web_id is None or web_id in used:
                continue
            used.add(web_id)
            ranked.append(web_id)

        check("สาขาเกษตรไม่ถูกข้ามตอนประกอบผล", agri["id"] in ranked)
        check("คืนรหัสการ์ดที่ถูกต้อง", ranked[0] == agri["id"], str(ranked[:1]))
        check("อันดับอื่นยังประกอบผลได้ครบ", len(ranked) == len(fake_ranking),
              f"{len(ranked)}/{len(fake_ranking)}")

        # ── 6. เส้นทางเปรียบเทียบสาขาใช้ฟังก์ชันเดียวกัน ─────────────
        print()
        print("6. เส้นทางเปรียบเทียบสาขา (ใช้ match_by_title ตัวเดียวกัน)")
        other = next(c for c in site if c["id"] != agri["id"])
        picked, missed = run(db, [agri, other])
        check("เปรียบเทียบสาขาเกษตรกับอีกสาขาได้ ไม่มีใบใดหลุด",
              len(picked) == 2 and not missed, str(sorted(missed)))
        check("ได้คนละเล่ม", len({c.id for c in picked.values()}) == 2)

    print()
    print(f"ตรวจทั้งหมด {CHECKS} ข้อ")
    if FAILURES:
        print("ไม่ผ่าน:")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("ผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
