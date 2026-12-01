"""วัดทางเลือกของการแก้: เทียบการเลือกที่มาแบบ "ต่อชิ้น" กับ "ต่อหน้า" และระดับตัวกรองกรามโปล่

อ่านอย่างเดียว · ไม่แก้โค้ดจริง — ลองตรรกะใน probe ก่อนตัดสินใจ
"""
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services import llm_client  # noqa: E402
from app.services.answer_evidence import (ENOUGH, GRAM, MIN_COVERAGE, MIN_GAIN,  # noqa: E402
                                          _grams, answer_body, normalise)

Q = "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม"
REPLY = ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (Bachelor of Science Program in "
         "Mathematics) พ.ศ. 2564 มีรายวิชาแคลคูลัส ได้แก่ แคลคูลัส 1 (Calculus 1), "
         "แคลคูลัส 2 (Calculus 2), แคลคูลัส 3 (Calculus 3) และแคลคูลัส 4 (Calculus 4)")
ITEMS = ["แคลคูลัส 1", "แคลคูลัส 2", "แคลคูลัส 3", "แคลคูลัส 4"]


def cover_items(pool_text: str) -> str:
    flat = normalise(pool_text)
    return "".join("✓" if normalise(i) in flat else "·" for i in ITEMS)


with SessionLocal() as db:
    chunks = C._retrieve(db, llm_client.get_llm_connector(), Q)
    files = C._evidence_filenames(db, [c.chunk_id for c in chunks])
    fname = {str(c.chunk_id): (files.get(str(c.chunk_id)) or {}).get("file") for c in chunks}

    # ข้อความทั้งหน้าของทุกหน้าที่ถูกค้นมา
    keys = {(str((files.get(str(c.chunk_id)) or {}).get("document_id")), c.page_number)
            for c in chunks}
    rows = db.execute(text(
        "select document_id, page_number, string_agg(content, ' ' order by id) as t "
        "from course_chunks where document_id = any(:d) and page_number = any(:p) "
        "group by document_id, page_number"),
        {"d": [k[0] for k in keys], "p": sorted({k[1] for k in keys})}).mappings().all()
    page_text = {(str(r["document_id"]), r["page_number"]): r["t"] or "" for r in rows}

    body = answer_body(REPLY)
    want_all = _grams(body)
    frame = _grams(Q)
    for c in chunks:
        frame |= _grams(c.course_title)
    want_base = (want_all - frame) or want_all

    # หน่วยสองแบบ
    unit_chunk = [(f"{fname[str(c.chunk_id)]} หน้า {c.page_number} (ชิ้น)", c.content) for c in chunks]
    seen = {}
    for c in chunks:
        k = (str((files.get(str(c.chunk_id)) or {}).get("document_id")), c.page_number)
        seen.setdefault(k, f"{fname[str(c.chunk_id)]} หน้า {c.page_number} (หน้า)")
    unit_page = [(lbl, page_text.get(k, "")) for k, lbl in seen.items()]

    print(f"หน่วยแบบชิ้น {len(unit_chunk)} หน่วย · แบบหน้า {len(unit_page)} หน่วย")
    print()
    print("== หน้าที่ค้นได้ครอบรายการแคลคูลัส 1-4 อย่างไร (ข้อความทั้งหน้า) ==")
    for lbl, t in sorted(unit_page):
        mark = cover_items(t)
        if mark != "····":
            print(f"  {lbl:34} {mark}  ({len(t)} ตัวอักษร)")
    print()
    print("== df ของกรามตัวอย่าง (นับตามจำนวนหน่วย) ==")
    for label, units in (("ชิ้น", unit_chunk), ("หน้า", unit_page)):
        pools = [(l, _grams(t)) for l, t in units]
        df = Counter()
        for _l, pool in pools:
            df.update(want_base & pool)
        for probe in ("ScienceProgram", "Mathematics", "แคลคูลัส1", "แคลคูลัส4", "Calculus4"):
            n = normalise(probe)
            gs = {n[i:i + GRAM] for i in range(max(1, len(n) - GRAM + 1))} if len(n) >= GRAM else {n}
            vals = sorted({df[g] for g in gs if g in want_base})
            print(f"  [{label}] '{probe}': df ของกราม = {vals} (จาก {len(pools)} หน่วย)")
    print()

    def run(units, share, label):
        pools = [(l, _grams(t)) for l, t in units]
        df = Counter()
        for _l, pool in pools:
            df.update(want_base & pool)
        cap = max(1, int(len(pools) * share))
        want = {g for g in want_base if df[g] <= cap} or want_base
        covered, picked = set(), []
        while len(picked) < 4:
            best = None
            for l, pool in pools:
                if l in [p[0] for p in picked]:
                    continue
                hits = (want & pool) - covered
                gain = len(hits) / len(want)
                if best is None or gain > best[1]:
                    best = (l, gain, hits, pool)
            floor = MIN_COVERAGE if not picked else MIN_GAIN
            if best is None or best[1] < floor:
                break
            covered |= best[2]
            picked.append((best[0], round(best[1], 4), cover_items(
                next(t for l, t in units if l == best[0]))))
            if len(covered) / len(want) >= ENOUGH:
                break
        print(f"== {label} (cap={cap} จาก {len(pools)} หน่วย · กรามที่ใช้วัด {len(want)}) ==")
        for l, g, mark in picked:
            print(f"   {l:34} gain={g:<8} ครอบรายการ {mark}")
        if not picked:
            print("   (ไม่มีหน่วยใดถึงเกณฑ์)")

    run(unit_chunk, 0.4, "ก. ต่อชิ้น + cap 40% (ของจริงตอนนี้)")
    run(unit_page, 0.4, "ข. ต่อหน้า + cap 40%")
    run(unit_page, 0.25, "ค. ต่อหน้า + cap 25%")
    run(unit_page, 0.15, "ง. ต่อหน้า + cap 15%")
    run(unit_chunk, 0.15, "จ. ต่อชิ้น + cap 15%")
    # ทางเลือก: ตัด "ข้อความละตินในวงเล็บ" ออกจากกรอบที่ใช้วัด
    # (ชื่อหลักสูตร/ชื่อวิชาภาษาอังกฤษในคำตอบเป็นข้อความกำกับ ไม่ใช่สาระที่ต้องหาหลักฐาน
    #  และข้อความไทยของสิ่งเดียวกันยังอยู่ในชุดที่ใช้วัด)
    import re as _re
    paren_latin = " ".join(_re.findall(r"\(([^()฀-๿]{3,})\)", body))
    want_base2 = (want_base - _grams(paren_latin)) or want_base
    print()
    print(f"== ตัดวงเล็บละตินออกแล้ว: กรามเหลือ {len(want_base2)} จาก {len(want_base)} ==")
    print(f"   ข้อความที่ตัด: {paren_latin[:160]}")

    def run2(units, share, label):
        pools = [(l, _grams(t)) for l, t in units]
        df = Counter()
        for _l, pool in pools:
            df.update(want_base2 & pool)
        cap = max(1, int(len(pools) * share))
        want = {g for g in want_base2 if df[g] <= cap} or want_base2
        covered, picked = set(), []
        while len(picked) < 4:
            best = None
            for l, pool in pools:
                if l in [x[0] for x in picked]:
                    continue
                hits = (want & pool) - covered
                gain = len(hits) / len(want)
                if best is None or gain > best[1]:
                    best = (l, gain, hits)
            floor = MIN_COVERAGE if not picked else MIN_GAIN
            if best is None or best[1] < floor:
                break
            covered |= best[2]
            picked.append((best[0], round(best[1], 4), cover_items(
                next(t for l, t in units if l == best[0]))))
            if len(covered) / len(want) >= ENOUGH:
                break
        print(f"== {label} (cap={cap} · กรามที่ใช้วัด {len(want)}) ==")
        for l, g, mark in picked:
            print(f"   {l:34} gain={g:<8} ครอบรายการ {mark}")
        if not picked:
            print("   (ไม่มีหน่วยใดถึงเกณฑ์)")

    run2(unit_page, 0.4, "ฉ. ต่อหน้า + ตัดวงเล็บละติน + cap 40%")
    run2(unit_chunk, 0.4, "ช. ต่อชิ้น + ตัดวงเล็บละติน + cap 40%")
