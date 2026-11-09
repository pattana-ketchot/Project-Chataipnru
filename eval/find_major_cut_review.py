"""
ตรวจรายการที่ตัด/คงไว้ของตัวกรองหมวดวิชาศึกษาทั่วไป ด้วยข้อความจริงและบริบทหน้า

    python -m eval.find_major_cut_review --step dump
    python -m eval.find_major_cut_review --step summary

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่แก้กฎ ไม่แก้ป้าย ไม่เขียนทับ `exp.gened_cut`

ขอบเขตที่ตรวจ (ตามที่สั่ง)
    ก. ทั้ง 39 ชิ้นที่ "คงไว้" เพราะเข้าเกณฑ์ว่ามีวิชาเอกปน
    ข. ทั้ง 73 ชิ้นของ `it66.pdf` ที่ถูกตัด เพราะกฎช่วงหน้าครอบคลุมกว้าง
    ค. ชิ้นที่ถูกตัดและมีคำว่า ศิลปะ วาดภาพ ออกแบบ แอนิเมชัน คณิตศาสตร์ แคลคูลัส สถิติ
       — **รวมรายการซ้ำก่อนตรวจ** (ข้อความเหมือนกันนับครั้งเดียว)

การจำแนกใช้สัญญาณหลายชั้น ไม่ใช่จำนวนรหัสวิชาอย่างเดียว
    หัวข้อในชิ้น        หมวดวิชาศึกษาทั่วไป / หมวดวิชาเฉพาะ / คำอธิบายรายวิชา / กลุ่มวิชาเอก
    รหัสวิชาในชิ้น      รหัสศึกษาทั่วไปขึ้นต้น 00 เทียบรหัสของคณะเจ็ดหลัก
    ชื่อรายวิชาศึกษาทั่วไป  ดึงจากคลังเอง โดยอ่านชื่อที่อยู่ติดรหัส 00xxxxx ทั้งคลัง
    บริบทหน้า          ชิ้นอื่นบนหน้าเดียวกันมีสัญญาณอะไร และหัวข้อล่าสุดก่อนหน้านั้นคืออะไร
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.course_scope import _distinctive_name

HERE = Path(__file__).parent
OUT_JSON = HERE / "cut_review.json"
OUT_MD = HERE / "cut_review.md"

_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")
_YEAR = re.compile(r"25\d{2}")
_WS = re.compile(r"\s+")

GE_SECTION = ("หมวดวิชาศึกษาทั่วไป", "วิชาศึกษาทั่วไป", "General Education")
MAJOR_SECTION = ("หมวดวิชาเฉพาะ", "คำอธิบายรายวิชา", "กลุ่มวิชาเอก", "วิชาเอกบังคับ",
                 "กลุ่มวิชาพื้นฐานวิชาชีพ", "กลุ่มวิชาเฉพาะด้าน", "วิชาเอกเลือก")
PLAN_TABLE = ("แผนการศึกษา", "ภาคการศึกษาที่", "ชั้นปีที่")
FOCUS_WORDS = ("ศิลปะ", "วาดภาพ", "ออกแบบ", "แอนิเมชัน", "คณิตศาสตร์", "แคลคูลัส", "สถิติ")


def norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def ge_course_names(db) -> set[str]:
    """
    ชื่อรายวิชาศึกษาทั่วไป ดึงจากคลังเอง — ไม่ตั้งรายชื่อขึ้นเอง

    อ่านทุกชิ้นในคลัง หาข้อความที่ตามหลังรหัส 00xxxxx แล้วเก็บคำแรก ๆ ไว้เป็นชื่อวิชา
    ใช้เป็นสัญญาณว่า "ชิ้นนี้พูดถึงวิชาศึกษาทั่วไป" ได้แม้ไม่มีรหัสอยู่ในชิ้นนั้น
    """
    names: Counter[str] = Counter()
    for (content,) in db.execute(text("select content from course_chunks")).all():
        for m in _GE_CODE.finditer(content or ""):
            tail = norm((content or "")[m.end():m.end() + 70])
            # ชื่อวิชาไทยอยู่ต้นสุด ตัดที่ตัวเลขหน่วยกิตหรืออักษรอังกฤษ
            name = re.split(r"[0-9A-Za-z(]", tail, maxsplit=1)[0].strip()
            if 6 <= len(name) <= 60:
                names[name] += 1
    # เอาเฉพาะชื่อที่พบซ้ำ เพื่อตัดเศษจากการตัดคำผิด
    return {n for n, c in names.items() if c >= 2}


def signals(body: str, ge_names: set[str]) -> dict:
    return {
        "ge_section": [w for w in GE_SECTION if w in body],
        "major_section": [w for w in MAJOR_SECTION if w in body],
        "plan_table": [w for w in PLAN_TABLE if w in body],
        "ge_codes": len(_GE_CODE.findall(body)),
        "major_codes": len(_MAJOR_CODE.findall(body)),
        "ge_course_names": sorted({n for n in ge_names if n in body})[:6],
        "focus_words": [w for w in FOCUS_WORDS if w in body],
    }


def classify(sg: dict) -> tuple[str, str]:
    """จำแนกสี่กลุ่มจากสัญญาณรวม — เหตุผลเขียนให้อ่านย้อนได้"""
    ge = bool(sg["ge_section"]) or sg["ge_codes"] > 0 or bool(sg["ge_course_names"])
    major = bool(sg["major_section"]) or sg["major_codes"] > 0
    why = (f"หัวข้อศึกษาทั่วไป {sg['ge_section'] or '-'} · รหัสศึกษาทั่วไป {sg['ge_codes']}"
           f" · ชื่อวิชาศึกษาทั่วไป {len(sg['ge_course_names'])} ชื่อ"
           f" · หัวข้อเฉพาะสาขา {sg['major_section'] or '-'} · รหัสคณะ {sg['major_codes']}"
           f" · ตารางแผนการเรียน {sg['plan_table'] or '-'}")
    if ge and major:
        return "ผสม", why
    if ge:
        return "ศึกษาทั่วไปชัดเจน", why
    if major:
        return "เนื้อหาสาขา", why
    return "ยังไม่แน่ใจ", why


def step_dump() -> None:
    with SessionLocal() as db:
        ge_names = ge_course_names(db)
        print(f"ชื่อรายวิชาศึกษาทั่วไปที่ดึงจากคลังได้ {len(ge_names)} ชื่อ"
              f" (ตัวอย่าง: {sorted(ge_names)[:4]})")

        rows = db.execute(text("""
            select g.chunk_id::text as cid, ch.document_id::text as did,
                   g.course_name, g.edition, g.filename, g.page_number as pg,
                   g.label, g.label_rule, g.ge_codes, g.major_codes, g.cut, g.decision,
                   ch.content
            from exp.gened_cut g join course_chunks ch on ch.id = g.chunk_id
            order by g.filename, g.page_number
        """)).mappings().all()
        print(f"แถวใน exp.gened_cut ทั้งหมด {len(rows)} ชิ้น")

        # บริบทหน้า: สัญญาณของทุกชิ้นบนหน้าเดียวกัน (รวมชิ้นที่ไม่ได้ติดป้าย gened ด้วย)
        page_text: dict[tuple[str, int], str] = defaultdict(str)
        for r in db.execute(text("""
                select d.original_filename as fn, ch.page_number as pg, ch.content
                from course_chunks ch join course_documents d on d.id = ch.document_id
                where ch.page_number is not null""")).all():
            page_text[(r.fn, r.pg)] += (r.content or "")

        reviewed, seen_text = [], {}
        for r in rows:
            body = r["content"] or ""
            sg = signals(body, ge_names)
            group, why = classify(sg)
            pg_sg = signals(page_text.get((r["filename"], r["pg"]), ""), ge_names)
            key = hashlib.sha256(norm(body).encode("utf-8")).hexdigest()
            dup_of = seen_text.get(key)
            if dup_of is None:
                seen_text[key] = r["cid"]
            # ขอบเขตที่ต้องตรวจ
            scopes = []
            if not r["cut"]:
                scopes.append("ก·39 ชิ้นที่คงไว้")
            if r["cut"] and r["filename"] == "it66.pdf":
                scopes.append("ข·73 ชิ้นของ it66.pdf")
            if r["cut"] and sg["focus_words"]:
                scopes.append("ค·มีคำเป้าหมาย")
            reviewed.append({
                "chunk_id": r["cid"], "document_id": r["did"],
                "programme": _distinctive_name(r["course_name"]),
                "edition": r["edition"], "file": r["filename"], "page": r["pg"],
                "cut": r["cut"], "label": r["label"], "label_rule": r["label_rule"],
                "group": group, "reason": why,
                "signals": sg, "page_signals": {k: pg_sg[k] for k in
                                                ("ge_section", "major_section",
                                                 "ge_codes", "major_codes")},
                "scopes": scopes, "duplicate_of": dup_of,
                "text": norm(body)[:700],
            })

    in_scope = [x for x in reviewed if x["scopes"]]
    uniq = [x for x in in_scope if x["duplicate_of"] is None]
    print(f"\nชิ้นที่อยู่ในขอบเขตต้องตรวจ {len(in_scope)} ชิ้น"
          f" · หลังรวมรายการซ้ำ {len(uniq)} ชิ้น")
    for s in ("ก·39 ชิ้นที่คงไว้", "ข·73 ชิ้นของ it66.pdf", "ค·มีคำเป้าหมาย"):
        n_all = sum(1 for x in in_scope if s in x["scopes"])
        n_u = sum(1 for x in uniq if s in x["scopes"])
        print(f"  {s:24s} ทั้งหมด {n_all:4d} · ไม่ซ้ำ {n_u:4d}")

    OUT_JSON.write_text(json.dumps(
        {"note": "ตรวจรายการตัด/คงไว้ด้วยข้อความจริงและบริบทหน้า"
                 " · ไม่แก้กฎและไม่แก้ป้ายในไฟล์นี้",
         "ge_course_names_found": len(ge_names),
         "total_rows": len(reviewed), "in_scope": len(in_scope), "unique": len(uniq),
         "items": reviewed}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ไฟล์อ่านง่ายสำหรับตรวจด้วยตา — ไม่ใส่ในรายงานหลัก
    lines = ["# รายการตรวจชิ้นที่ตัด/คงไว้ (ไฟล์แนบ)", "",
             "จำแนกจากข้อความจริงและบริบทหน้า ไม่ใช่จำนวนรหัสวิชาอย่างเดียว", ""]
    for s in ("ก·39 ชิ้นที่คงไว้", "ข·73 ชิ้นของ it66.pdf", "ค·มีคำเป้าหมาย"):
        items = [x for x in uniq if s in x["scopes"]]
        lines += [f"## ขอบเขต {s} — {len(items)} ชิ้น (ไม่ซ้ำ)", ""]
        for x in sorted(items, key=lambda y: (y["file"], y["page"] or 0)):
            lines += [
                f"### {x['group']} · {x['file']} ฉบับ {x['edition']} น.{x['page']}"
                f" · {'คงไว้' if not x['cut'] else 'ตัดออก'}",
                f"- chunk_id `{x['chunk_id']}` · document_id `{x['document_id']}`",
                f"- สาขา {x['programme']} · ป้ายเดิม `{x['label']}` ({x['label_rule']})",
                f"- เหตุผลการจำแนก: {x['reason']}",
                f"- คำเป้าหมายที่พบ: {x['signals']['focus_words'] or '-'}",
                f"- บริบทหน้า: รหัสศึกษาทั่วไป {x['page_signals']['ge_codes']}"
                f" · รหัสคณะ {x['page_signals']['major_codes']}",
                "", "```", x["text"][:600], "```", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nบันทึก {OUT_JSON.name} และ {OUT_MD.name}")


def step_summary() -> None:
    data = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    items = [x for x in data["items"] if x["scopes"] and x["duplicate_of"] is None]
    print("=== ผลจำแนก แยกตามขอบเขตและกลุ่ม (ไม่นับรายการซ้ำ) ===")
    for s in ("ก·39 ชิ้นที่คงไว้", "ข·73 ชิ้นของ it66.pdf", "ค·มีคำเป้าหมาย"):
        sub = [x for x in items if s in x["scopes"]]
        print(f"\n{s} — {len(sub)} ชิ้น")
        for g, n in Counter(x["group"] for x in sub).most_common():
            print(f"  {g:22s} {n}")

    print("\n=== จุดที่กฎน่าจะตัดผิด: ชิ้นที่ 'ตัดออก' แต่จำแนกเป็นเนื้อหาสาขา ===")
    bad = [x for x in items if x["cut"] and x["group"] == "เนื้อหาสาขา"]
    print(f"  {len(bad)} ชิ้น")
    for g, n in Counter(x["label"] for x in bad).most_common():
        print(f"    ป้ายที่ทำให้ตัด {g:14s} {n}")
    for g, n in Counter(x["file"] for x in bad).most_common(8):
        print(f"    ไฟล์ {g:18s} {n}")
    for x in bad[:10]:
        print(f"\n    {x['file']} น.{x['page']} [{x['label']}] {x['reason'][:110]}")
        print(f"      {x['text'][:150]}")

    print("\n=== ชิ้นที่ 'คงไว้' แต่จำแนกเป็นศึกษาทั่วไปชัดเจน (เกณฑ์คงไว้หลวมเกินไหม) ===")
    loose = [x for x in items if not x["cut"] and x["group"] == "ศึกษาทั่วไปชัดเจน"]
    print(f"  {len(loose)} ชิ้น")
    for x in loose[:6]:
        print(f"    {x['file']} น.{x['page']} — {x['text'][:130]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["dump", "summary"])
    a = ap.parse_args()
    step_dump() if a.step == "dump" else step_summary()


if __name__ == "__main__":
    main()
