"""
ห้องทดลองคุณภาพข้อมูลสำหรับจัดอันดับสาขา — **คงสูตรเดิมทุกบรรทัด เปลี่ยนแค่ชุดเนื้อหา**

    python -m eval.find_major_corpus_lab --step classify
    python -m eval.find_major_corpus_lab --step extra
    python -m eval.find_major_corpus_lab --step compare

คำถามที่ไฟล์นี้ตอบ
------------------
สูตรปัจจุบันให้คะแนนเนื้อหาจาก "ห้าชิ้นที่ใกล้ที่สุดในเล่ม มคอ.2 ทั้งเล่ม" ซึ่งรวม
หมวดวิชาศึกษาทั่วไป ภาคผนวก รายงานการประชุม และแบบประเมินความพึงพอใจไว้ด้วย
ข้อความเหล่านั้นไม่ได้บอกว่าหลักสูตรนี้สอนอะไร แต่แข่งขันกับเนื้อหาจริงได้
คำถามคือ ถ้าคัดเฉพาะเนื้อหาที่เป็นของหลักสูตรนั้นจริง อันดับจะตรงกับเฉลยร่างขึ้นไหม

แยกสองเรื่องที่ปนกันได้ง่าย
    เติมข้อมูลที่ขาด    = เพิ่มวัตถุประสงค์/อาชีพที่สกัดไว้แล้วเข้าไปในชุดที่ใช้จัดอันดับ
    คัดเนื้อหาเฉพาะสาขา = ตัดข้อความที่ไม่ใช่ของหลักสูตรนั้นออกจากชุดที่ใช้จัดอันดับ
จึงวัดสี่แบบ (เดิม / เติม / คัด / เติม+คัด) เพื่อให้เห็นผลของแต่ละอย่างแยกกัน

ข้อควรระวังที่ยึดไว้
    - ไม่ลบหรือแก้ course_chunks — การจัดประเภทเก็บในตารางใหม่ exp.chunk_class_exp
      ข้อความที่แชตใช้ค้นหายังเป็นชุดเดิมทั้งหมด
    - ชิ้นที่กฎชนกันเอง (ทั้งเข้าข่ายตัดออกและมีเนื้อหาเฉพาะสาขา) ติดป้าย unclear
      และ **ยังถูกใช้จัดอันดับ** ไม่เดาตัดทิ้ง
    - ไม่เรียก Gemini เลย ไม่มีขั้นเขียนเหตุผลในรอบนี้
    - embedding ใช้แคชเดิมเสมอเมื่อข้อความซ้ำ
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name
from app.services.llm_client import get_llm_connector
from app.services.offered import is_offered
from app.services.program_match import (CHUNKS_PER_COURSE, _TITLE_WEIGHT, _UNDERGRAD_ONLY,
                                        _collapse_editions, _cosine, build_match_query,
                                        score_all_programs)
from app.services.web_compat import canonical_labels, label_of

HERE = Path(__file__).parent
CACHE_PATH = HERE / ".embed_cache.json"
CASES_PATH = HERE / "find_major_cases.json"
OUT_PATH = HERE / "corpus_compare.json"
CLASS_DUMP = HERE / "corpus_classes.json"


# ── แคช embedding (ไฟล์เดียวกับห้องทดลองสูตร) ────────────────────────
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
        self.cache[key] = self.connector.embed(s)
        return self.cache[key]

    def save(self):
        CACHE_PATH.write_text(json.dumps(self.cache), encoding="utf-8")
        print(f"แคช embedding: ใช้ซ้ำ {self.hits} ครั้ง เรียกใหม่ {self.misses} ครั้ง")


# ── กฎจัดประเภทชิ้นข้อความ ───────────────────────────────────────────
#
# ทุกกฎเขียนจากโครงของเล่ม มคอ.2 ที่ทุกหลักสูตรใช้ร่วมกัน ไม่มีกฎใดอ้างชื่อสาขา
# ชื่อไฟล์ หรือคำที่พบเฉพาะบางเล่ม จึงใช้กับทุกหลักสูตรด้วยเกณฑ์เดียวกัน
EXCLUDE_RULES: list[tuple[str, list[str]]] = [
    # ป้าย, คำที่ต้องพบอย่างน้อยหนึ่งคำ
    ("gened", ["หมวดวิชาศึกษาทั่วไป", "วิชาศึกษาทั่วไป", "ศึกษาทั่วไป", "General Education"]),
    ("appendix", ["ภาคผนวก"]),
    ("regulation", ["เกณฑ์มาตรฐานหลักสูตร", "ประกาศกระทรวงศึกษาธิการ",
                    "ประกาศกระทรวงการอุดมศึกษา", "กรอบมาตรฐานคุณวุฒิ",
                    "ข้อบังคับมหาวิทยาลัยราชภัฏพระนคร", "ระเบียบมหาวิทยาลัยราชภัฏพระนคร",
                    "พระราชบัญญัติ"]),
    ("survey", ["ความพึงพอใจ", "แบบสอบถาม", "แบบประเมิน", "ผู้ตอบแบบ"]),
    ("minutes", ["รายงานการประชุม", "มติที่ประชุม", "ตารางการปรับปรุงแก้ไขตามข้อเสนอแนะ",
                 "ข้อเสนอแนะของคณะกรรมการ", "ข้อเสนอแนะของสภา", "ครั้งที่ประชุม"]),
    ("staff_cv", ["ผลงานทางวิชาการ", "ประวัติและผลงาน", "ประวัติอาจารย์",
                  "ผลงานวิจัยและงานสร้างสรรค์"]),
]

# สัญญาณว่าชิ้นนี้มีเนื้อหาเฉพาะหลักสูตรอยู่จริง — ใช้กันกฎตัดออกพลาด
CORE_SIGNALS = ["คำอธิบายรายวิชา", "วัตถุประสงค์ของหลักสูตร", "อาชีพที่สามารถประกอบ",
                "โครงสร้างหลักสูตร", "หมวดวิชาเฉพาะ", "กลุ่มวิชาเอก", "วิชาเอกบังคับ",
                "ปรัชญาของหลักสูตร", "ปรัชญา ความสำคัญ"]

_DOT_LEADER = re.compile(r"[.…·]{6,}")
# รหัสรายวิชาหมวดศึกษาทั่วไปของมหาวิทยาลัย ขึ้นต้นด้วย 00 · รายวิชาของคณะเป็นเจ็ดหลัก
# รหัสรายวิชาเป็นเจ็ดหลักทั้งคู่ · หมวดศึกษาทั่วไปของมหาวิทยาลัยขึ้นต้น 00 (เช่น 0020101)
# รายวิชาของคณะขึ้นต้นด้วยเลขอื่น (เช่น 4141301)
# ใช้ (?<!\d) และ (?!\d) ไม่ใช้  เพราะอักษรไทยนับเป็นอักขระคำ  จึงไม่เกิดขอบ
# ที่ข้อความอย่าง "หน่วยกิต0020101" ซึ่งเป็นรูปที่ตัวสกัดข้อความสร้างขึ้นจริง
_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")


def classify(content: str) -> tuple[str, str]:
    """คืน (ป้าย, เหตุผลที่อ้างได้) — ป้าย core คือเนื้อหาที่ถือว่าเป็นของหลักสูตรนั้น"""
    # สารบัญ ตรวจจากรูปแบบจุดนำ ไม่ใช่คำ เพราะบางเล่มไม่มีคำว่า "สารบัญ" ในหน้านั้น
    if len(_DOT_LEADER.findall(content)) >= 3 or "สารบัญ" in content:
        return "toc", "พบจุดนำสารบัญอย่างน้อย 3 แห่ง หรือคำว่าสารบัญ"

    hit_label, hit_word = None, None
    for label, words in EXCLUDE_RULES:
        for w in words:
            if w in content:
                hit_label, hit_word = label, w
                break
        if hit_label:
            break
    if not hit_label:
        return "core", "ไม่เข้าข่ายกฎตัดออกข้อใด"

    core_hit = next((s for s in CORE_SIGNALS if s in content), None)
    if core_hit:
        return "unclear", f"เข้าข่าย {hit_label} ('{hit_word}') แต่มีเนื้อหาเฉพาะสาขา ('{core_hit}') — คงไว้"
    return hit_label, f"พบคำว่า '{hit_word}'"


def page_runs(pages: dict[int, str]) -> dict[int, tuple[str, str]]:
    """
    จัดประเภท **เป็นช่วงหน้า** ไม่ใช่ทีละชิ้น

    ทำไมต้องมีกฎนี้เพิ่ม: ตัวตัดข้อความแบ่งเล่มโดยไม่สนหัวข้อ หัวข้อ "หมวดวิชาศึกษาทั่วไป"
    จึงไปอยู่คนละชิ้นกับรายวิชาที่อยู่ใต้หัวข้อนั้น กฎที่ดูคำในชิ้นเดียวจึงจับไม่ได้
    ตัวอย่างที่ยืนยันแล้ว: `cs61.pdf` หน้า 31 เป็นคำอธิบายรายวิชาศึกษาทั่วไป (รหัส 002xxx
    กลุ่มวิชามนุษยศาสตร์) แต่ในชิ้นไม่มีคำว่า "ศึกษาทั่วไป" เลย — และชิ้นนี้คือชิ้นที่
    ได้คะแนนสูงสุดของวิทยาการคอมพิวเตอร์กับคำว่า "ชอบวิชา ศิลปะ"

    เล่ม มคอ.2 ทุกเล่มเรียงหัวข้อเป็นช่วงหน้าต่อเนื่อง จึงใช้หัวข้อที่พบเป็นจุดเริ่ม-จุดจบของช่วง
    """
    nums = sorted(pages)
    # รหัสวิชาบอกเจ้าของรายวิชาได้ตรงกว่าหัวข้อ — รหัสหมวดศึกษาทั่วไปของมหาวิทยาลัย
    # ขึ้นต้น 00 (เช่น 002010) ส่วนรายวิชาของคณะเป็นเจ็ดหลักขึ้นต้นด้วยเลขอื่น
    # (เช่น 4141301) หน้าที่มีรหัส 00 มากกว่ารหัสคณะจึงเป็นหน้าของหมวดศึกษาทั่วไป
    seeds = []
    for p in nums:
        n_ge = len(_GE_CODE.findall(pages[p]))
        n_major = len(_MAJOR_CODE.findall(pages[p]))
        if n_ge >= 2 and n_ge > n_major:
            seeds.append(p)

    # รวมหน้าตั้งต้นที่ "ติดกันจริง" เป็นช่วงเดียว แล้วอุดรูในช่วงนั้น
    #
    # ต้องอุดรูเพราะคำแปลภาษาอังกฤษของคำอธิบายรายวิชาไม่มีรหัสวิชาเลย จึงไม่ถูกจับ
    # ถ้าดูเฉพาะหน้าตัวเอง (ยืนยันแล้วที่ `cs61.pdf` หน้า 31)
    #
    # แต่ต้องไม่ขยายข้ามช่วง — รหัสวิชาศึกษาทั่วไปโผล่ประปรายทั่วเล่มในตารางแผนการเรียน
    # และตารางเทียบรายวิชา ถ้าขยายจากหน้าแรกถึงหน้าสุดท้ายที่พบ จะกินเกือบทั้งเล่ม
    # (วัดแล้ว: `it66.pdf` ถูกตัด 177 จาก 293 หน้า ซึ่งผิดชัด) จึงยอมให้ช่องว่าง
    # ไม่เกิน 2 หน้า และต้องมีหน้าตั้งต้นติดกันอย่างน้อย 3 หน้าจึงนับเป็นช่วง
    ge_pages: set[int] = set()
    group: list[int] = []
    for p in seeds + [None]:
        if group and (p is None or p - group[-1] > 2):
            if len(group) >= 3:
                ge_pages.update(range(group[0], group[-1] + 1))
            group = []
        if p is not None:
            group.append(p)

    # ภาคผนวกอยู่ท้ายเล่ม — หาหน้าแรกที่ "ตั้งแต่หน้านี้ถึงท้ายเล่ม" พบคำนี้เกินครึ่ง
    # เขียนแบบนี้เพื่อไม่ให้คำว่าภาคผนวกในสารบัญกลายเป็นจุดเริ่มช่วง
    app_start = None
    for i, p in enumerate(nums):
        tail = nums[i:]
        if len(tail) >= 3 and sum("ภาคผนวก" in pages[q] for q in tail) / len(tail) >= 0.5:
            app_start = p
            break
    # หมวดวิชาศึกษาทั่วไปเป็นหัวข้อย่อยกลางเล่ม จบเมื่อขึ้นหัวข้อ "หมวดวิชาเฉพาะ"
    #
    # กฎนี้ใช้ได้เฉพาะเมื่อ **หาจุดจบได้จริง และช่วงไม่ยาวเกินจริง** — ถ้าหัวข้อปิดช่วง
    # ไม่ปรากฏ ช่วงจะลากไปถึงท้ายเล่มและกินเนื้อหาของสาขาไปด้วย วัดแล้วว่าเกิดขึ้นจริง:
    # `ma64.pdf` พบ "หมวดวิชาศึกษาทั่วไป" ที่หน้า 4 แต่ไม่พบ "หมวดวิชาเฉพาะ" หลังจากนั้น
    # ช่วงจึงกินหน้า 4-139 (267 จาก 325 ชิ้น) ซึ่งผิดชัด · หมวดศึกษาทั่วไปจริงยาวราว
    # 8-19 หน้า จึงจำกัดไว้ที่ 60 หน้า ถ้าเกินนั้นถือว่ากฎนี้ใช้ไม่ได้กับเล่มนี้
    # แล้วปล่อยให้กฎรหัสวิชาทำงานแทน
    _GE_RUN_MAX_PAGES = 60
    ge_start = next((p for p in nums if "หมวดวิชาศึกษาทั่วไป" in pages[p]), None)
    ge_end = None
    if ge_start is not None:
        ge_end = next((p for p in nums if p > ge_start and "หมวดวิชาเฉพาะ" in pages[p]), None)
        if ge_end is None or ge_end - ge_start > _GE_RUN_MAX_PAGES:
            ge_start = ge_end = None

    out: dict[int, tuple[str, str]] = {}
    for p in nums:
        if app_start is not None and p >= app_start:
            out[p] = ("appendix_run", f"อยู่ในช่วงภาคผนวก (เริ่มหน้า {app_start})")
        elif ge_start is not None and p >= ge_start and (ge_end is None or p < ge_end):
            last = (ge_end - 1) if ge_end else "ท้ายเล่ม"
            out[p] = ("gened_run", f"อยู่ในช่วงหมวดวิชาศึกษาทั่วไป (หน้า {ge_start}-{last})")
        elif p in ge_pages:
            out[p] = ("gened_code", "หน้านี้มีรหัสวิชาศึกษาทั่วไป (ขึ้นต้น 00) มากกว่ารหัสวิชาของคณะ")
        else:
            out[p] = ("core", "ไม่อยู่ในช่วงที่ตัดออก")
    return out


def step_classify(db) -> None:
    db.execute(text("drop table if exists exp.chunk_class_exp"))
    db.execute(text("""
        create table exp.chunk_class_exp (
            chunk_id    uuid primary key,
            course_id   uuid not null,
            filename    text,
            page_number int,
            label       text not null,
            rule        text not null,
            label_run   text not null,
            rule_run    text not null
        )
    """))
    db.commit()

    rows = db.execute(text(f"""
        select ch.id::text, ch.course_id::text, d.original_filename, ch.page_number, ch.content
        from course_chunks ch
        join courses c on c.id = ch.course_id
        left join course_documents d on d.id = ch.document_id
        where {_UNDERGRAD_ONLY}
    """)).all()
    print(f"ชิ้นข้อความของหลักสูตร ป.ตรี ทั้งหมด {len(rows)} ชิ้น")

    # รวมข้อความรายหน้าของแต่ละไฟล์ก่อน เพื่อหาช่วงหัวข้อ
    by_doc: dict[str, dict[int, str]] = {}
    for _, _, fname, page, content in rows:
        if page is None:
            continue
        by_doc.setdefault(fname or "-", {}).setdefault(page, "")
        by_doc[fname or "-"][page] += (content or "")
    runs = {f: page_runs(p) for f, p in by_doc.items()}

    batch, dump = [], []
    for cid, course_id, fname, page, content in rows:
        content = content or ""
        label, rule = classify(content)
        run_label, run_rule = runs.get(fname or "-", {}).get(page, ("core", "ไม่ทราบเลขหน้า"))
        if run_label == "core":
            # ช่วงหน้าไม่ได้ตัดออก จึงยังใช้ผลของกฎรายชิ้น (แบบประเมิน ระเบียบ ประวัติอาจารย์)
            label_run, rule_run = label, rule
        else:
            core_hit = next((s for s in CORE_SIGNALS if s in content), None)
            if core_hit:
                label_run = "unclear"
                rule_run = f"{run_rule} แต่มีเนื้อหาเฉพาะสาขา ('{core_hit}') — คงไว้"
            else:
                label_run, rule_run = run_label, run_rule
        batch.append({"c": cid, "co": course_id, "f": fname, "p": page,
                      "l": label, "r": rule, "lr": label_run, "rr": rule_run})
        if label != "core" or label_run != "core":
            dump.append({"chunk_id": cid, "course_id": course_id, "file": fname, "page": page,
                         "label": label, "rule": rule,
                         "label_run": label_run, "rule_run": rule_run,
                         "snippet": re.sub(r"\s+", " ", content)[:160]})
    for i in range(0, len(batch), 500):
        db.execute(text("""insert into exp.chunk_class_exp
                           values (cast(:c as uuid), cast(:co as uuid), :f, :p, :l, :r, :lr, :rr)"""),
                   batch[i:i + 500])
    db.commit()
    CLASS_DUMP.write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกป้ายแล้ว · ชิ้นที่ถูกตัดโดยกฎใดกฎหนึ่ง {len(dump)} ชิ้น"
          f" (หลักฐานใน {CLASS_DUMP.name})")

    for col in ("label", "label_run"):
        print(f"\n=== จำนวนชิ้นตามป้าย ({col}) ===")
        for r in db.execute(text(f"""select {col}, count(*) from exp.chunk_class_exp
                                     group by {col} order by count(*) desc""")).all():
            print(f"  {r[0]:14s} {r[1]:5d}")


def step_extra(db, embed: Embedder) -> None:
    """สร้างชิ้นข้อความเพิ่มจากวัตถุประสงค์/อาชีพที่สกัดไว้แล้ว (ทั้งที่เผยแพร่และที่รอตรวจ)"""
    db.execute(text("drop table if exists exp.extra_chunks"))
    db.execute(text("""
        create table exp.extra_chunks (
            id         bigserial primary key,
            course_id  uuid not null,
            item_type  text not null,
            status     text not null,
            content    text not null,
            embedding  public.vector(1024)
        )
    """))
    db.commit()

    live = db.execute(text(f"""
        select l.course_id::text, l.item_type, 'published' as st, l.text
        from mko.v_live_list_items l join courses c on c.id = l.course_id
        where {_UNDERGRAD_ONLY} and l.item_type in ('objective','career')
    """)).all()
    cand = db.execute(text(f"""
        select cu.course_id::text, l.item_type, 'candidate' as st, l.text
        from mko.list_items l
        join mko.curricula cu on cu.id = l.curriculum_id
        join courses c on c.id = cu.course_id
        where {_UNDERGRAD_ONLY} and l.item_type in ('objective','career')
          and l.status = 'candidate'
    """)).all()
    items = [r for r in list(live) + list(cand) if (r[3] or "").strip()]
    print(f"รายการที่จะเติม: เผยแพร่ {len(live)} · รอตรวจ {len(cand)} · รวมใช้ได้ {len(items)}")

    for course_id, item_type, status, body in items:
        # ใส่คำนำหน้าแบบเดียวกับที่เอกสารใช้ ให้ข้อความสั้นมีบริบทพอจะเทียบได้
        prefix = "อาชีพที่สามารถประกอบได้ " if item_type == "career" else "วัตถุประสงค์ของหลักสูตร "
        content = prefix + body.strip()
        db.execute(text("""insert into exp.extra_chunks (course_id, item_type, status, content, embedding)
                           values (cast(:c as uuid), :t, :s, :x, cast(:e as vector))"""),
                   {"c": course_id, "t": item_type, "s": status, "x": content,
                    "e": str(embed(content))})
    db.commit()
    embed.save()
    print("\n=== ชิ้นเพิ่มต่อหลักสูตร ===")
    for r in db.execute(text("""select c.title, e.item_type, e.status, count(*)
                                from exp.extra_chunks e join courses c on c.id = e.course_id
                                group by c.title, e.item_type, e.status order by c.title""")).all():
        print(f"  {r[0][:52]:54s} {r[1]:10s} {r[2]:10s} {r[3]}")


# ── ให้คะแนนตามชุดเนื้อหาที่เลือก (สูตรเดิมทั้งหมด) ─────────────────
#   filter : none        = ใช้ทุกชิ้นเหมือนระบบจริง
#            keyword     = กฎรายชิ้น (ดู EXCLUDE_RULES)
#            page_run    = กฎช่วงหน้า + กฎรายชิ้นสำหรับหน้าที่ไม่ได้อยู่ในช่วง
#   extra  : none        = ไม่เติมอะไร
#            published   = เติมเฉพาะวัตถุประสงค์/อาชีพที่ **เผยแพร่แล้ว**
#            all         = เติมทั้งที่เผยแพร่แล้วและที่ยัง **รออาจารย์ตรวจ** (candidate)
ARMS: dict[str, tuple[str, str]] = {
    "baseline": ("none", "none"),
    "fill_published": ("none", "published"),
    "fill_all": ("none", "all"),
    "filter_keyword": ("keyword", "none"),
    "filter_page_run": ("page_run", "none"),
    "fill_all+filter_page_run": ("page_run", "all"),
}

_KEEP = {
    "keyword": ("and exists (select 1 from exp.chunk_class_exp k "
                "where k.chunk_id = ch.id and k.label in ('core','unclear'))"),
    "page_run": ("and exists (select 1 from exp.chunk_class_exp k "
                 "where k.chunk_id = ch.id and k.label_run in ('core','unclear'))"),
    "none": "",
}


def score_arm(db, vec: list[float], use_filter: str, use_extra: str) -> list[dict]:
    """เหมือน score_all_programs ทุกบรรทัด ต่างเฉพาะ 'ชุดชิ้นข้อความที่นำมาคิด'"""
    chunk_src = f"""
        select ch.course_id, ch.id::text as chunk_id, ch.embedding
        from course_chunks ch join courses c on c.id = ch.course_id
        where {_UNDERGRAD_ONLY} {_KEEP[use_filter]}
    """
    if use_extra != "none":
        only_pub = "and e.status = 'published'" if use_extra == "published" else ""
        chunk_src += f"""
        union all
        select e.course_id, 'extra:' || e.id::text, e.embedding
        from exp.extra_chunks e join courses c on c.id = e.course_id
        where {_UNDERGRAD_ONLY} {only_pub}
        """
    rows = db.execute(text(f"""
        with pool as ({chunk_src}),
        ranked as (
            select pool.course_id, pool.chunk_id,
                   1 - (pool.embedding <=> cast(:q as vector)) as sim,
                   row_number() over (partition by pool.course_id
                       order by pool.embedding <=> cast(:q as vector)) as rn
            from pool
        )
        select r.course_id, c.title, avg(r.sim) as score,
               array_agg(r.chunk_id order by r.sim desc) as chunk_ids,
               count(*) as used
        from ranked r join courses c on c.id = r.course_id
        where r.rn <= :k
        group by r.course_id, c.title
        order by score desc
    """), {"q": str(vec), "k": CHUNKS_PER_COURSE}).all()
    return [{"course_id": r.course_id, "title": r.title, "score": float(r.score),
             "chunk_ids": list(r.chunk_ids), "chunks_used": int(r.used)} for r in rows]


def rank(db, vec: list[float], scored: list[dict], titles: dict) -> list[dict]:
    """ผสมคะแนนชื่อ คัดที่เปิดรับ รวมฉบับ — ลำดับเดียวกับ match_programs"""
    for s in scored:
        s["content_similarity"] = s["score"]
        s["title_similarity"] = _cosine(vec, titles[s["course_id"]])
        s["score"] = (1 - _TITLE_WEIGHT) * s["content_similarity"] \
            + _TITLE_WEIGHT * s["title_similarity"]
    scored.sort(key=lambda s: s["score"], reverse=True)
    scored = [s for s in scored if is_offered(s["title"])]
    return _collapse_editions(scored)


def answers_of(payload: dict) -> dict:
    """แปลงคำตอบในแฟ้มเคสเป็น answers แบบที่หลังบ้านใช้ (web_compat._recommend_major)"""
    return {
        "study_track": label_of("track", payload["track"]) if payload.get("track") else None,
        "favorite_subjects": canonical_labels("subjects", payload.get("subjects")),
        "interests": canonical_labels("interests", payload.get("interests")),
        "aptitudes": canonical_labels("skills", payload.get("skills")),
        "career_goal": canonical_labels("goals", payload.get("goals")),
        "work_environment": [label_of("environment", payload["environment"])]
        if payload.get("environment") else [],
    }


def step_compare(db, embed: Embedder) -> None:
    cases = [c for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
             if c["set"] == "tune" and c["kind"] == "scored"]
    print(f"เคสชุดปรับค่าที่นับคะแนน {len(cases)} เคส")

    titles = {r.id: embed(_distinctive_name(r.title))
              for r in db.execute(
                  text(f"select id, title from courses c where {_UNDERGRAD_ONLY}")).all()}

    # ชื่อที่เฉลยใช้คือ **ชื่อการ์ดบนหน้าเว็บ** ไม่ใช่ชื่อบนปกเล่ม มคอ.2
    #
    # ทั้งสองชื่อตรงกัน 11 จาก 12 สาขา ยกเว้นสาขาเกษตร — การ์ดชื่อ "เทคโนโลยีการเกษตร
    # สมัยใหม่" แต่เล่มชื่อ "การจัดการเทคโนโลยีการเกษตรสมัยใหม่" ถ้าเทียบด้วยชื่อเล่ม
    # ตรง ๆ สาขานี้จะไม่เคยตรงกับเฉลยเลย และตัวชี้วัดจะต่ำกว่าความจริงโดยไม่มีใครเห็น
    #
    # จึงแปลงชื่อผ่าน web.site_courses.course_id ซึ่งเป็นความสัมพันธ์เดียวกับที่ทางสำรอง
    # ในแพตช์จับคู่สาขาใช้ (web_compat._match_by_link) ไม่ใช่การตั้งชื่อพ้องขึ้นเอง
    alias: dict[str, str] = {}
    for r in db.execute(text("""select s.title as card, c.title as corpus
                                from web.site_courses s join courses c on c.id = s.course_id
                                where s.is_published""")).all():
        a, b = _distinctive_name(r.card), _distinctive_name(r.corpus)
        if a != b:
            alias[b] = a
    if alias:
        print(f"ชื่อที่ต้องแปลงจากชื่อเล่มเป็นชื่อการ์ด: {alias}")

    def shown(title: str) -> str:
        """ชื่อสาขาแบบที่ผู้ใช้เห็นบนการ์ด — ชื่อเดียวกับที่เฉลยเขียนไว้"""
        d = _distinctive_name(title)
        return alias.get(d, d)

    # หลักสูตรที่เปิดรับทั้งหมด — ใช้ตรวจว่าไม่มีสาขาใดหายไปเงียบ ๆ
    offered = set()
    for r in db.execute(text(f"select title from courses c where {_UNDERGRAD_ONLY}")).all():
        if is_offered(r.title):
            offered.add(shown(r.title))
    print(f"กลุ่มสาขาที่เปิดรับ {len(offered)} กลุ่ม")

    results, timings = {}, {}
    for arm, (use_filter, use_extra) in ARMS.items():
        t0 = time.time()
        per_case = []
        for c in cases:
            answers = answers_of(c["answers"])
            qtext = build_match_query(answers)
            vec = embed(qtext)
            scored = rank(db, vec, score_arm(db, vec, use_filter, use_extra), titles)
            names = [shown(s["title"]) for s in scored]
            top3 = names[:3]
            acc = c["acceptable_programmes"]
            req = c.get("required_programmes") or []
            per_case.append({
                "id": c["id"], "query_text": qtext,
                "top1_acceptable": bool(names and names[0] in acc),
                "hit@3": any(n in acc for n in top3),
                "required_all_in_top3": (all(r in top3 for r in req) if req else None),
                "top3": top3,
                "rank_of_acceptable": {a: (names.index(a) + 1 if a in names else None)
                                       for a in acc},
                "missing_from_ranking": sorted(offered - set(names)),
                "all_scores": [{"name": shown(s["title"]),
                                "score": round(s["score"], 4),
                                "content": round(s["content_similarity"], 4),
                                "title": round(s["title_similarity"], 4),
                                "chunks_used": s["chunks_used"]} for s in scored],
            })
        timings[arm] = round(time.time() - t0, 1)
        results[arm] = per_case
        n = len(per_case)
        nreq = sum(1 for x in per_case if x["required_all_in_top3"] is not None)
        print(f"\n--- {arm} ({timings[arm]}s) ---")
        print(f"  top1_acceptable      {sum(x['top1_acceptable'] for x in per_case)}/{n}")
        print(f"  hit@3                {sum(x['hit@3'] for x in per_case)}/{n}")
        print(f"  required_all_in_top3 {sum(1 for x in per_case if x['required_all_in_top3'])}/{nreq}")
        miss = {m for x in per_case for m in x["missing_from_ranking"]}
        print(f"  สาขาที่หลุดจากการจัดอันดับ: {sorted(miss) if miss else 'ไม่มี'}")

    # ── ข้อตรวจควบคุม: แขน baseline ต้องได้ผลเท่าฟังก์ชันจริงของระบบ ──
    probe_vec = embed(build_match_query({
        "favorite_subjects": ["ศิลปะ"], "interests": ["การออกแบบและสื่อสร้างสรรค์"],
        "aptitudes": [], "career_goal": ["ฟรีแลนซ์"]}))
    mine = {str(s["course_id"]): round(s["score"], 6)
            for s in score_arm(db, probe_vec, "none", "none")}
    real = {str(s["course_id"]): round(s["score"], 6)
            for s in score_all_programs(db, probe_vec)}
    same = mine == real
    print(f"\nข้อตรวจควบคุม: แขน baseline ตรงกับ score_all_programs ของระบบ"
          f" → {'ตรงกัน' if same else 'ไม่ตรง'}")
    if not same:
        for k in set(mine) | set(real):
            if mine.get(k) != real.get(k):
                print(f"  ต่าง {k}: ของเรา {mine.get(k)} ของระบบ {real.get(k)}")

    OUT_PATH.write_text(json.dumps({
        "note": "เทียบชุดเนื้อหาสำหรับจัดอันดับ — สูตรเดิมทุกแขน ไม่เรียก Gemini",
        "arms": {k: {"filter": v[0], "extra": v[1]} for k, v in ARMS.items()},
        "timings_sec": timings,
        "baseline_matches_system": same,
        "results": results,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    embed.save()
    print(f"บันทึกผลลง {OUT_PATH.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["classify", "extra", "compare"])
    args = ap.parse_args()
    embed = Embedder(get_llm_connector())
    with SessionLocal() as db:
        if args.step == "classify":
            step_classify(db)
        elif args.step == "extra":
            step_extra(db, embed)
        else:
            step_compare(db, embed)


if __name__ == "__main__":
    main()
