"""ลองตรรกะ "เลือกที่มาจากรายการที่คำตอบไล่ชื่อ" ก่อนแก้โค้ดจริง

วัดกับคำตอบจริงสามแบบ: รายการวิชา (r1-05) · คำตอบความเรียงหน้าเดียว (r1-07 เดิม) ·
คำตอบเปรียบเทียบสองหลักสูตร (c1-01) — เพื่อดูว่าเส้นทางใหม่จับเฉพาะคำตอบที่เป็นรายการ
"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services import llm_client  # noqa: E402
from app.services.answer_evidence import answer_body, normalise, supporting  # noqa: E402

# ---------- ตรรกะที่เสนอ ----------
_MARKER = re.compile(r"(?:ได้แก่|เช่น|ดังนี้|ประกอบด้วย|คือ)\s*[:：]?\s*")
_SPLIT = re.compile(r"\s*(?:,|·|•|และ|กับ|หรือ|\n)\s*")
_PAREN = re.compile(r"\([^)]*\)")


def list_items(reply: str, min_items: int = 2) -> tuple[str, ...]:
    """รายการที่คำตอบไล่ชื่อ — คืน () ถ้าคำตอบไม่ได้ไล่รายการ"""
    body = answer_body(reply)
    out: list[str] = []
    for seg in body.split("\n"):
        m = _MARKER.search(seg)
        tail = seg[m.end():] if m else None
        if tail is None:
            continue
        parts = [_PAREN.sub("", p).strip(" .–-·:") for p in _SPLIT.split(tail)]
        parts = [p for p in parts if 2 <= len(p) <= 60]
        if len(parts) >= min_items:
            out.extend(parts)
    # เอาเฉพาะรายการที่ไม่ซ้ำ คงลำดับ
    return tuple(dict.fromkeys(out))


def cover_by_items(items, units, max_sources=4):
    """เลือกหน่วยที่ครอบรายการได้มากที่สุดแบบไล่เก็บ · คืน (หน่วยที่เลือก, รายการที่ยังไม่มีหลักฐาน)"""
    norm = {i: normalise(i) for i in items}
    left = set(items)
    picked = []
    while left and len(picked) < max_sources:
        best, best_hit = None, set()
        for label, t, score in units:
            flat = normalise(t)
            hit = {i for i in left if norm[i] and norm[i] in flat}
            if len(hit) > len(best_hit) or (len(hit) == len(best_hit) and hit and best
                                            and score > best[2]):
                best, best_hit = (label, t, score), hit
        if not best_hit:
            break
        picked.append((best[0], sorted(best_hit), round(len(best_hit) / len(items), 3)))
        left -= best_hit
    return picked, sorted(left)


CASES = [
    ("r1-05 รายการวิชา", "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม",
     "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (Bachelor of Science Program in "
     "Mathematics) พ.ศ. 2564 มีรายวิชาแคลคูลัส ได้แก่ แคลคูลัส 1 (Calculus 1), "
     "แคลคูลัส 2 (Calculus 2), แคลคูลัส 3 (Calculus 3) และแคลคูลัส 4 (Calculus 4)"),
    ("r1-07 ความเรียง", "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร",
     "ผู้เข้าศึกษาในหลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาเทคโนโลยีสารสนเทศ ต้องสำเร็จการศึกษา"
     "ระดับมัธยมศึกษาตอนปลายหรือเทียบเท่า หรือเป็นไปตามประกาศ ระเบียบ และข้อบังคับของ"
     "มหาวิทยาลัยราชภัฏพระนคร"),
]

with SessionLocal() as db:
    for label, q, reply in CASES:
        print("=" * 104)
        print(f"[{label}] {q}")
        items = list_items(reply)
        print(f"  รายการที่ตรวจพบในคำตอบ ({len(items)}): {list(items)}")
        chunks = C._retrieve(db, llm_client.get_llm_connector(), q)
        files = C._evidence_filenames(db, [c.chunk_id for c in chunks])
        keys = {(str((files.get(str(c.chunk_id)) or {}).get("document_id")), c.page_number)
                for c in chunks}
        rows = db.execute(text(
            "select document_id, page_number, string_agg(content, ' ' order by id) as t "
            "from course_chunks where document_id = any(:d) and page_number = any(:p) "
            "group by document_id, page_number"),
            {"d": [k[0] for k in keys], "p": sorted({k[1] for k in keys})}).mappings().all()
        ptext = {(str(r["document_id"]), r["page_number"]): r["t"] or "" for r in rows}
        units, seen = [], set()
        for c in chunks:
            k = (str((files.get(str(c.chunk_id)) or {}).get("document_id")), c.page_number)
            if k in seen:
                continue
            seen.add(k)
            units.append((f"{(files.get(str(c.chunk_id)) or {}).get('file')} หน้า {c.page_number}",
                          ptext.get(k, ""), c.score))
        print(f"  หน้าที่ค้นได้ {len(units)} หน้า")
        if items:
            picked, missing = cover_by_items(items, units)
            print("  -- เส้นทางใหม่ (เลือกจากรายการ) --")
            for lbl, hit, cov in picked:
                print(f"     {lbl:26} ครอบ {len(hit)} รายการ ({cov}) : {hit}")
            print(f"     รายการที่ยังไม่มีหน้ารองรับ: {missing or 'ไม่มี'}")
        print("  -- เส้นทางเดิม (กราม ต่อชิ้น) --")
        for s in supporting(reply, chunks, q):
            fn = (files.get(str(s.chunk_id)) or {}).get("file")
            print(f"     {fn} หน้า {s.page_number} coverage={s.coverage}")
