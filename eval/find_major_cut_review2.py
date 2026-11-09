"""
อ่านตรวจชิ้นที่กฎรุ่น 2 ตัด — เฉพาะสองกลุ่มที่เสี่ยงที่สุด

    python -m eval.find_major_cut_review2 --step dump
    python -m eval.find_major_cut_review2 --step summary

อ่านอย่างเดียว · ไม่เรียกโมเดล · ไม่แก้กฎในไฟล์นี้

ขอบเขต (ตามที่สั่ง)
    ก. ชิ้นที่ **รุ่น 2 ตัดเพิ่มจากรุ่น 1** — 130 ชิ้น (รุ่น 1 ไม่ได้ติดป้าย gened เลย)
    ข. ชิ้นที่ตัดด้วย **กฎ 4ก** ซึ่งอาศัยบริบทหน้า ไม่ได้ดูข้อความในชิ้นเอง
    รวมรายการซ้ำก่อนอ่าน (ข้อความเหมือนกันนับครั้งเดียว)

สัญญาณที่ใช้จำแนก — ชั้นที่ 1 ดูข้อความในชิ้น · ชั้นที่ 2 ดูบริบทหน้าเมื่อชิ้นไม่พอตัดสิน
`rule_version` บันทึกไว้ทุกแถวเพื่อให้ตรวจย้อนได้ว่าใช้กฎรุ่นใดตัดสิน
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal

HERE = Path(__file__).parent
OUT_JSON = HERE / "cut_review2.json"
OUT_MD = HERE / "cut_review2.md"
RULE_VERSION = "gened_cut2/2569-11-09"

_GE_CODE = re.compile(r"(?<!\d)00\d{5}(?!\d)")
_MAJOR_CODE = re.compile(r"(?<!\d)[1-9]\d{6}(?!\d)")
_WS = re.compile(r"\s+")
_CLEAN_NAME = re.compile(r"^[฀-๿\s\-()]+$")

GE_SECTION = ("หมวดวิชาศึกษาทั่วไป", "วิชาศึกษาทั่วไป", "General Education")
MAJOR_SECTION = ("หมวดวิชาเฉพาะ", "คำอธิบายรายวิชา", "กลุ่มวิชาเอก", "วิชาเอกบังคับ",
                 "กลุ่มวิชาพื้นฐานวิชาชีพ", "กลุ่มวิชาเฉพาะด้าน", "วิชาเอกเลือก")


def norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def ge_names(db) -> set[str]:
    c: Counter[str] = Counter()
    for (content,) in db.execute(text("select content from course_chunks")).all():
        for m in _GE_CODE.finditer(content or ""):
            tail = norm((content or "")[m.end():m.end() + 70])
            name = re.split(r"[0-9A-Za-z(]", tail, maxsplit=1)[0].strip()
            if 8 <= len(name) <= 60 and _CLEAN_NAME.match(name):
                c[name] += 1
    return {n for n, k in c.items() if k >= 2}


def sig(body: str, names: set[str]) -> dict:
    return {"ge_section": [w for w in GE_SECTION if w in body],
            "major_section": [w for w in MAJOR_SECTION if w in body],
            "ge_codes": len(_GE_CODE.findall(body)),
            "major_codes": len(_MAJOR_CODE.findall(body)),
            "ge_names": sorted({n for n in names if n in body})[:5]}


def classify(s: dict, p: dict) -> tuple[str, str]:
    ge = bool(s["ge_section"]) or s["ge_codes"] > 0 or bool(s["ge_names"])
    major = bool(s["major_section"]) or s["major_codes"] > 0
    base = (f"ชิ้น: GE[หัวข้อ {s['ge_section'] or '-'} รหัส {s['ge_codes']}"
            f" ชื่อวิชา {len(s['ge_names'])}] สาขา[หัวข้อ {s['major_section'] or '-'}"
            f" รหัส {s['major_codes']}]")
    if ge and major:
        return "ผสม", f"{base} → มีทั้งสองฝ่ายในชิ้นเดียว"
    if ge:
        return "ศึกษาทั่วไปชัดเจน", f"{base} → มีแต่สัญญาณ GE"
    if major:
        return "เนื้อหาสาขา", f"{base} → มีแต่สัญญาณของสาขา"
    page_ge = bool(p["ge_section"]) or p["ge_codes"] > 0 or bool(p["ge_names"])
    page_major = bool(p["major_section"]) or p["major_codes"] > 0
    ctx = (f"หน้า: GE[รหัส {p['ge_codes']} ชื่อวิชา {len(p['ge_names'])}]"
           f" สาขา[รหัส {p['major_codes']} หัวข้อ {p['major_section'] or '-'}]")
    if page_ge and not page_major:
        return "ศึกษาทั่วไปชัดเจน", f"{base} → ชิ้นไม่มีสัญญาณ · {ctx} → หน้าเป็น GE ล้วน"
    if page_major and not page_ge:
        return "เนื้อหาสาขา", f"{base} → ชิ้นไม่มีสัญญาณ · {ctx} → หน้าเป็นของสาขา"
    if page_ge and page_major:
        return "ผสม", f"{base} → ชิ้นไม่มีสัญญาณ · {ctx} → หน้ามีทั้งสองฝ่าย"
    return "ยังไม่แน่ใจ", f"{base} → ชิ้นไม่มีสัญญาณ · {ctx} → หน้าก็ไม่มีสัญญาณ"


def step_dump() -> None:
    with SessionLocal() as db:
        names = ge_names(db)
        rows = db.execute(text("""
            select v2.chunk_id::text as cid, v2.document_id::text as did,
                   v2.programme, v2.edition, v2.filename, v2.page_number as pg,
                   v2.grp, v2.decision, ch.content,
                   (v1.chunk_id is null) as new_in_v2,
                   coalesce(v1.cut, false) as cut_v1
            from exp.gened_cut2 v2
            join course_chunks ch on ch.id = v2.chunk_id
            left join exp.gened_cut v1 on v1.chunk_id = v2.chunk_id
            where v2.cut
        """)).mappings().all()
        print(f"ชิ้นที่กฎรุ่น 2 ตัดทั้งหมด {len(rows)} ชิ้น")

        page_text: dict[tuple[str, int], str] = {}
        for r in db.execute(text("""
                select d.original_filename as fn, ch.page_number as pg, ch.content
                from course_chunks ch join course_documents d on d.id = ch.document_id
                where ch.page_number is not null""")).all():
            k = (r.fn, r.pg)
            page_text[k] = page_text.get(k, "") + (r.content or "")
        page_sig = {k: sig(v, names) for k, v in page_text.items()}

    out, seen = [], {}
    for r in rows:
        scopes = []
        if r["new_in_v2"]:
            scopes.append("ก·รุ่น 2 ตัดเพิ่ม")
        if "กฎ 4ก" in (r["decision"] or ""):
            scopes.append("ข·ตัดด้วยกฎ 4ก")
        if not scopes:
            continue
        body = r["content"] or ""
        s = sig(body, names)
        p = page_sig.get((r["filename"], r["pg"]), sig("", names))
        grp, why = classify(s, p)
        key = hashlib.sha256(norm(body).encode("utf-8")).hexdigest()
        dup = seen.get(key)
        if dup is None:
            seen[key] = r["cid"]
        out.append({"chunk_id": r["cid"], "document_id": r["did"],
                    "programme": r["programme"], "edition": r["edition"],
                    "file": r["filename"], "page": r["pg"],
                    "rule_version": RULE_VERSION,
                    "cut_decision_v2": r["decision"],
                    "review_group": grp, "review_reason": why,
                    "scopes": scopes, "duplicate_of": dup,
                    "signals": s, "page_signals": {k: p[k] for k in
                                                   ("ge_section", "major_section",
                                                    "ge_codes", "major_codes")},
                    "text": norm(body)[:700]})

    uniq = [x for x in out if x["duplicate_of"] is None]
    print(f"อยู่ในขอบเขตต้องอ่าน {len(out)} ชิ้น · หลังรวมรายการซ้ำ {len(uniq)} ชิ้น")
    for s in ("ก·รุ่น 2 ตัดเพิ่ม", "ข·ตัดด้วยกฎ 4ก"):
        print(f"  {s:20s} ทั้งหมด {sum(1 for x in out if s in x['scopes']):4d}"
              f" · ไม่ซ้ำ {sum(1 for x in uniq if s in x['scopes']):4d}")

    OUT_JSON.write_text(json.dumps(
        {"note": "อ่านตรวจชิ้นที่กฎรุ่น 2 ตัด เฉพาะกลุ่มที่เสี่ยงที่สุด",
         "rule_version": RULE_VERSION, "in_scope": len(out), "unique": len(uniq),
         "items": out}, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [f"# รายการอ่านตรวจชิ้นที่ตัด — กฎ `{RULE_VERSION}` (ไฟล์แนบ)", "",
             "จำแนกสองชั้น: ข้อความในชิ้นก่อน ถ้าไม่พอจึงใช้บริบทหน้า", ""]
    for s in ("ก·รุ่น 2 ตัดเพิ่ม", "ข·ตัดด้วยกฎ 4ก"):
        items = [x for x in uniq if s in x["scopes"]]
        lines += [f"## ขอบเขต {s} — {len(items)} ชิ้น (ไม่ซ้ำ)", ""]
        for x in sorted(items, key=lambda y: (y["file"] or "", y["page"] or 0)):
            lines += [
                f"### {x['review_group']} · {x['file']} ฉบับ {x['edition']} น.{x['page']}",
                f"- chunk_id `{x['chunk_id']}` · document_id `{x['document_id']}`"
                f" · rule_version `{x['rule_version']}`",
                f"- สาขา {x['programme']}",
                f"- กฎรุ่น 2 ตัดเพราะ: {x['cut_decision_v2'][:150]}",
                f"- ผลอ่านตรวจ: {x['review_reason']}",
                "", "```", x["text"][:600], "```", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"บันทึก {OUT_JSON.name} และ {OUT_MD.name}")


def step_summary() -> None:
    d = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    items = [x for x in d["items"] if x["duplicate_of"] is None]
    print(f"กฎที่ใช้: {d['rule_version']}")
    for s in ("ก·รุ่น 2 ตัดเพิ่ม", "ข·ตัดด้วยกฎ 4ก"):
        sub = [x for x in items if s in x["scopes"]]
        print(f"\n{s} — {len(sub)} ชิ้น")
        for g, n in Counter(x["review_group"] for x in sub).most_common():
            print(f"  {g:22s} {n}")

    bad = [x for x in items if x["review_group"] != "ศึกษาทั่วไปชัดเจน"]
    print(f"\n=== ชิ้นที่ถูกตัดแต่ผลอ่านตรวจไม่ใช่ 'ศึกษาทั่วไปชัดเจน' — {len(bad)} ชิ้น ===")
    for g, n in Counter(x["review_group"] for x in bad).most_common():
        print(f"  {g:22s} {n}")
    for f, n in Counter(x["file"] for x in bad).most_common(8):
        print(f"    ไฟล์ {f:18s} {n}")
    for x in bad[:12]:
        print(f"\n  [{x['review_group']}] {x['file']} น.{x['page']} · {x['programme'][:30]}")
        print(f"    ตัดเพราะ: {x['cut_decision_v2'][:100]}")
        print(f"    อ่านตรวจ: {x['review_reason'][:150]}")
        print(f"    {x['text'][:160]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["dump", "summary"])
    a = ap.parse_args()
    step_dump() if a.step == "dump" else step_summary()


if __name__ == "__main__":
    main()
