"""
เทียบข้อมูลรายวิชาที่สกัดได้กับหน้าจริงใน PDF ต้นฉบับ

    python eval/verify_subjects_against_pdf.py

ปิดวงหลักฐานสามทอด
    PDF  <->  JSON ที่สกัดได้ (ชุดนี้)
    JSON <->  ฐานข้อมูล       (ขั้นตรวจรับใน pipeline/mko/subjects_db.py)
    ฐาน  <->  คำตอบของระบบ    (backend/tests/test_subjects_from_db.py)

ตรวจตัวอย่างให้ครบทุกข้อกำหนด (required / elective / choose_group) และวิชาบังคับก่อน
ทุกรายการ · เทียบแบบตัดช่องว่างและสระ/วรรณยุกต์ เพราะชั้นข้อความของ PDF แทรกช่องว่าง
กลางคำและเก็บวรรณยุกต์ไว้ในย่าน Private Use (ดู eval/verify_credits_against_pdf.py)
"""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "pipeline" / "mko" / "out" / "cs66_subjects.json"
PDF = ROOT / "samples" / "cs66.pdf"

_MARKS = re.compile(r"[ัิ-ฺ็-๎-]")

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    print(("  [ผ่าน] " if ok else "  [ตก]  ") + label + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(f"{label} — {detail}")


def squeeze(s: str) -> str:
    """ตัดช่องว่างทั้งหมดและสระ/วรรณยุกต์ออก เพื่อเทียบข้อความโดยไม่ติดการแกะข้อความ"""
    return _MARKS.sub("", re.sub(r"\s+", "", s))


payload = json.loads(DATA.read_text(encoding="utf-8"))
subjects = payload["subjects"]
prereqs = payload["prerequisites"]
by_code = {s["code"]: s for s in subjects}

doc = pymupdf.open(PDF)
pages = {i + 1: squeeze(doc[i].get_text()) for i in range(doc.page_count)}
doc.close()

# ตัวอย่างหนึ่งวิชาต่อหนึ่งข้อกำหนด — เลือกวิชาที่ gold และคำตอบจริงอ้างถึง
SAMPLES = [
    ("required", "4121202"),      # กลุ่มวิชาเฉพาะด้าน
    ("required", "4122204"),      # วิชาที่เป็นวิชาบังคับก่อนของวิชาอื่น
    ("required", "0010102"),      # หมวดวิชาศึกษาทั่วไป กลุ่มวิชาบังคับ
    ("elective", "4123203"),      # กลุ่มวิชาเลือกของสาขา
    ("elective", "0010302"),      # กลุ่มวิชาเลือกของศึกษาทั่วไป (เล่มพิมพ์ซ้ำ)
    ("choose_group", "4124814"),  # ฝึกประสบการณ์วิชาชีพ
    ("choose_group", "4124815"),  # สหกิจศึกษา
]

print(f"เอกสาร: {PDF.name} ({len(pages)} หน้า) · ข้อมูลที่สกัดได้ {len(subjects)} รายวิชา")
print()
print("1. ตัวอย่างรายวิชาแยกตามข้อกำหนด — ต้องพบในหน้าที่ข้อมูลอ้าง")
for want, code in SAMPLES:
    s = by_code.get(code)
    if s is None:
        check(f"{code} มีอยู่ในข้อมูลที่สกัดได้", False, "ไม่พบรหัสนี้")
        continue
    page = s["evidence"]["pdf_page"]
    body = pages.get(page, "")
    print(f"  {code} {s['name_th']} · {s['credits']} หน่วยกิต · {s['requirement']} "
          f"· {' > '.join(s['category_path'])} · หน้า {page}")
    check(f"   {code} ข้อกำหนดตรงกับที่คาด ({want})", s["requirement"] == want, s["requirement"])
    check(f"   {code} ชื่อไทยอยู่ในหน้า {page}", squeeze(s["name_th"]) in body)
    check(f"   {code} รหัสอยู่ในหน้า {page}", code in body)
    check(f"   {code} รูปหน่วยกิตอยู่ในหน้า {page}",
          squeeze(s["hours_pattern"] or "") in body, s["hours_pattern"])
    check(f"   {code} ข้อความหลักฐานตรงกับหน้านั้น",
          squeeze(s["evidence"]["quote"]) in body, s["evidence"]["quote"][:60])

print()
print("2. วิชาบังคับก่อนทุกรายการ — ต้องพบวลี 'วิชาบังคับก่อน : <รหัส>' ในหน้าที่อ้าง")
for p in prereqs:
    page = p["evidence"]["pdf_page"]
    body = pages.get(page, "")
    owner = by_code.get(p["subject_code"], {}).get("name_th", "?")
    need = by_code.get(p["prerequisite_code"], {}).get("name_th", "?")
    print(f"  {p['subject_code']} {owner} ต้องเรียน {p['prerequisite_code']} {need} "
          f"มาก่อน · หน้า {page}")
    found = squeeze("วิชาบังคับก่อน") in body
    check(f"   วลีวิชาบังคับก่อนอยู่ในหน้า {page}", found, "" if found else "ไม่พบวลี")
    check(f"   รหัสวิชาบังคับก่อน {p['prerequisite_code']} อยู่ในหน้านั้น",
          p["prerequisite_code"] in body)
    check("   ข้อความหลักฐานตรงกับหน้านั้น",
          squeeze(p["evidence"]["quote"]) in body, p["evidence"]["quote"][:60])

print()
print("3. ตรวจยอดหน่วยกิตกับที่เล่มระบุ")
req = sum(s["credits"] or 0 for s in subjects if s["requirement"] == "required")
groups = {}
for s in subjects:
    key = " > ".join(s["category_path"])
    groups[key] = groups.get(key, 0) + (s["credits"] or 0)
check("หน่วยกิตวิชาบังคับรวม 96 (ศึกษาทั่วไปบังคับ 24 + แกน 18 + เฉพาะด้าน 54)",
      req == 96, f"ได้ {req}")
check("กลุ่มวิชาแกน 18 หน่วยกิต", groups.get("กลุ่มวิชาแกน") == 18,
      str(groups.get("กลุ่มวิชาแกน")))
specific = sum(v for k, v in groups.items() if k.startswith("กลุ่มวิชาเฉพาะด้าน"))
check("กลุ่มวิชาเฉพาะด้านรวม 54 หน่วยกิต", specific == 54, str(specific))
check("ทุกรายวิชามีไฟล์ หน้า และข้อความหลักฐาน",
      all(s["evidence"]["file"] and s["evidence"]["pdf_page"]
          and (s["evidence"]["quote"] or "").strip() for s in subjects))

print()
print(f"จุดตรวจ {CHECKS} จุด")
if FAILURES:
    print(f"ตก {len(FAILURES)} จุด")
    for f in FAILURES:
        print("  -", f)
    raise SystemExit(1)
print("ผ่านทั้งหมด — ข้อมูลรายวิชาทุกตัวอย่างยืนยันได้จากหน้าที่อ้าง")
