"""
สกัดรายวิชาจากเล่ม มคอ.2 — รหัส ชื่อไทย/อังกฤษ หน่วยกิต หมวด ข้อกำหนด และวิชาบังคับก่อน

    python pipeline/mko/extract_subjects.py --pdf samples/cs66.pdf \
        --list-pages 13-19 --desc-pages 36-55 --out pipeline/mko/out/cs66_subjects.json

ทุกแถวต้องมีหลักฐาน: ไฟล์ เลขหน้า (หน้าใน PDF) และข้อความที่ยกมาจากหน้านั้น
ไม่มีการเดา — แถวที่แกะไม่ครบจะถูกทำเครื่องหมาย needs_review พร้อมเหตุผล

ข้อกำหนดของวิชา (requirement)
    required        อยู่ในกลุ่มวิชาบังคับ/แกน/เฉพาะด้าน
    elective        อยู่ในกลุ่มวิชาเลือก หรือเลือกเสรี
    choose_group    กลุ่มที่ให้ "เลือกรายวิชาต่อไปนี้ไม่น้อยกว่า N หน่วยกิต"
                    (ฝึกประสบการณ์วิชาชีพ/สหกิจศึกษา) — ไม่ใช่บังคับทุกวิชาและไม่ใช่เลือกเสรี
ที่ต้องมีค่าที่สาม: เล่มนี้เขียนกลุ่ม 2.4 ว่า "ไม่น้อยกว่า 7 หน่วยกิต" แล้วในคำอธิบาย
รายวิชาเขียนว่า "เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า 5 หน่วยกิต" การยัดให้เป็นบังคับหรือ
เลือกเสรีจะทำให้คำตอบผิดทั้งสองทาง
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pymupdf

# สระบนล่าง/วรรณยุกต์ รวมย่าน Private Use ที่ฟอนต์ไทยใน PDF เก่าใช้แทนวรรณยุกต์
# (ดูเหตุผลเต็มใน eval/verify_credits_against_pdf.py)
_MARKS = re.compile(r"[ัิ-ฺ็-๎-]")

CODE = re.compile(r"^(\d{7})$")
CREDITS = re.compile(r"^(\d+)\((\d+)-(\d+)-(\d+)\)$")       # 3(2-2-5)
CREDITS_HOURS = re.compile(r"^(\d+)\((\d+)\)$")              # 5(450) ฝึกประสบการณ์
#   "2. หมวดวิชาเฉพาะ"            -> ระดับ 0
#   "1.1  กลุ่มวิชาบังคับ"          -> ระดับ 1
#   "2.2.3) กลุ่มเทคโนโลยี..."     -> ระดับ 2
#   "1) กลุ่มวิชาภาษาและการสื่อสาร" -> ลูกของหัวข้อมีจุดที่อยู่ก่อนหน้า
HEADER = re.compile(r"^(\d+(?:\.\d+)*)\s*[.)]?\s+((?:หมวด|กลุ่ม)\S*.*)$")
MIN_CREDITS = re.compile(r"(?:ไม่น้อยกว่า\s*)?(\d+)\s*$")
# ตัดข้อความหน่วยกิตท้ายชื่อหมวดออก ("กลุ่มวิชาเลือก ไม่น้อยกว่า 15 หน่วยกิต")
TRAILING_CREDITS = re.compile(r"\s*(?:ไม่น้อยกว่า)?\s*\d+\s*(?:หน่วยกิต|ห\s*$).*$")
PREREQ = re.compile(r"วิชาบังคับก่อน\s*[:：]\s*(\d{7})")


def strip_marks(s: str) -> str:
    return _MARKS.sub("", s)


def page_range(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def section_of(code: str) -> str:
    """
    หมวดวิชาจาก "รหัสวิชา" ไม่ใช่จากหัวข้อในหน้า

    ทำไมไม่อ่านจากหัวข้อ: หน้า 13 ของ cs66.pdf เป็นตารางสรุปโครงสร้างทั้งเล่มก่อน
    แล้วหน้า 14 ขึ้นไปจึงไล่รายวิชาโดยประกาศหัวข้อ 1.1/1.2/2.x ซ้ำอีกครั้ง การไล่
    ระดับหัวข้อจากบนลงล่างจึงได้รากที่ไม่ตรง · รหัสวิชาเป็นสัญญาณที่ตรวจย้อนกลับได้
    และไม่ขึ้นกับการจัดหน้า: 00xxxxx คือรายวิชาหมวดศึกษาทั่วไปของมหาวิทยาลัย
    ส่วน 4xxxxxx คือรายวิชาของคณะวิทยาศาสตร์และเทคโนโลยี
    """
    if code.startswith("00"):
        return "หมวดวิชาศึกษาทั่วไป"
    if code.startswith("4"):
        return "หมวดวิชาเฉพาะ"
    return "ไม่ทราบหมวด"


def requirement_of(path: list[str]) -> str:
    """ข้อกำหนดของวิชาจากชื่อหมวดที่มันอยู่ — ตัดสินจากถ้อยคำในเล่ม ไม่ใช่จากหมายเลข"""
    joined = strip_marks(" ".join(path))
    if "ฝกประสบการณ" in joined or "สหกจศกษา" in joined:
        return "choose_group"
    if "เลอก" in joined:          # กลุ่มวิชาเลือก / เลือกเสรี
        return "elective"
    return "required"


def parse_listing(doc, pages: list[int]) -> tuple[list[dict], list[str]]:
    """รายวิชาจากหน้ารายการ (โครงสร้างหลักสูตร) · คืน (รายวิชา, คำเตือน)"""
    rows: list[dict] = []
    warnings: list[str] = []
    path: list[str] = []
    dotted_depth = 0          # ระดับของหัวข้อ "มีจุด" ตัวล่าสุด ใช้วางหัวข้อ "N)" เป็นลูก
    group_credits: dict[str, int | None] = {}

    for page in pages:
        lines = [ln.strip() for ln in doc[page - 1].get_text().split("\n")]
        i = 0
        while i < len(lines):
            line = lines[i]
            if not line:
                i += 1
                continue

            m = HEADER.match(line)
            if m and len(line) > 6:
                number, raw = m.group(1), m.group(2).strip()
                mc = MIN_CREDITS.search(TRAILING_CREDITS.sub(" ", raw).strip()) \
                    if "หน่วยกิต" in raw else None
                name = re.sub(r"\s{2,}", " ", TRAILING_CREDITS.sub("", raw)).strip()
                # เลขหน่วยกิตที่ลอยท้ายชื่อเพราะคำว่า "หน่วยกิต" ตกไปอยู่บรรทัดถัดไป
                name = re.sub(r"\s+(?:ไม่น้อยกว่า\s*)?\d+\s*$", "", name).strip()
                if "." in number:
                    depth = number.count(".")
                    dotted_depth = depth
                else:
                    # "1)" "2)" ใต้หัวข้อมีจุด เช่น 1.1 -> เป็นลูกระดับถัดไป
                    depth = dotted_depth + 1
                # เติมช่องว่างให้ครบระดับ ไม่งั้นหัวข้อระดับลึกที่มาก่อน (เช่น 2.2.5
                # ที่ต่อมาจากหน้าก่อน) จะไปนั่งเป็นรากแล้วค้างอยู่ตลอดทั้งเล่ม
                path = (path + [""] * depth)[:depth] + [name]
                group_credits[number] = int(mc.group(1)) if mc else None
                i += 1
                continue

            cm = CODE.match(line)
            if not cm:
                i += 1
                continue

            code = cm.group(1)
            # เก็บบรรทัดถัดไปจนเจอหน่วยกิต หรือจนเจอรหัสวิชาถัดไป (กันหลุด)
            chunk: list[str] = []
            j = i + 1
            credits = hours = None
            while j < len(lines) and j - i < 8:
                nxt = lines[j].strip()
                if CODE.match(nxt):
                    break
                c1, c2 = CREDITS.match(nxt), CREDITS_HOURS.match(nxt)
                if c1:
                    credits, hours = int(c1.group(1)), nxt
                    j += 1
                    break
                if c2:
                    credits, hours = int(c2.group(1)), nxt
                    j += 1
                    break
                if nxt:
                    chunk.append(nxt)
                j += 1

            thai = next((c for c in chunk if re.search(r"[ก-๙]", c)), None)
            eng = next((c for c in chunk if re.match(r"^[A-Za-z]", c)), None)
            quote = " ".join([code] + chunk + ([hours] if hours else []))

            row = {
                "code": code,
                "name_th": thai,
                "name_en": eng,
                "credits": credits,
                "hours_pattern": hours,
                "section": section_of(code),
                "category_path": [p for p in path if p],
                "requirement": requirement_of(path),
                "evidence": {"file": None, "pdf_page": page, "quote": quote[:300]},
            }
            if credits is None or thai is None:
                row["status"] = "needs_review"
                row["reason"] = ("แกะหน่วยกิตไม่ได้" if credits is None else "") + \
                                ("แกะชื่อไทยไม่ได้" if thai is None else "")
                warnings.append(f"หน้า {page} รหัส {code}: {row['reason']}")
            else:
                row["status"] = "candidate"
            rows.append(row)
            i = j
    return rows, warnings


def description_pages(doc, pages: list[int], codes: list[str]) -> dict[str, int]:
    """
    หน้าคำอธิบายรายวิชาของแต่ละวิชา — หลักฐานว่า "วิชานี้" ถูกตรวจเรื่องวิชาบังคับก่อนแล้ว

    ทำไมต้องเก็บต่อวิชา
    ------------------
    รอบแรกโมดูลตอบคำถามใช้ "จำนวนแถววิชาบังคับก่อนของหลักสูตรนี้ > 0" เป็นหลักฐานว่า
    อ่านเอกสารครบ แล้วตอบว่า "เอกสารไม่ได้ระบุวิชาบังคับก่อนของวิชานี้" · นั่นคือการ
    อนุมานความครบของ **วิชานี้** จากแถวของ **วิชาอื่น** ซึ่งไม่ใช่หลักฐาน
    ถ้าสกัดคำอธิบายมาแค่บางหน้า วิชาที่อยู่ในหน้าที่ยังไม่ได้อ่านจะถูกสรุปว่า
    "เอกสารไม่ได้ระบุ" ทั้งที่ยังไม่มีใครอ่านหน้านั้น

    หลักฐานที่เล็กที่สุดที่ตอบได้จริงคือ "หน้าคำอธิบายของวิชานั้นเองที่เราอ่านแล้ว"
    คำอธิบายรายวิชาในเล่มขึ้นต้นด้วยรหัสวิชา จึงหาได้ตรง ๆ จากรหัส
    ไม่พบ = ยังไม่ได้ตรวจวิชานั้น -> ผู้ตอบต้องบอกว่าข้อมูลยังไม่ครบ
    """
    found: dict[str, int] = {}
    wanted = set(codes)
    for page in pages:
        flat = re.sub(r"\s+", " ", doc[page - 1].get_text())
        for code in re.findall(r"(?<!\d)(\d{7})(?!\d)", flat):
            if code in wanted and code not in found:
                found[code] = page
    return found


def parse_prerequisites(doc, pages: list[int]) -> list[dict]:
    """
    วิชาบังคับก่อน จากหน้าคำอธิบายรายวิชา

    รูปแบบในเล่ม: <รหัสวิชา> <ชื่อไทย> <ชื่ออังกฤษ> "วิชาบังคับก่อน : <รหัส> <ชื่อ>"
    จึงต้องหา "รหัสวิชาที่ใกล้ที่สุดก่อนหน้าข้อความนั้น" เป็นเจ้าของเงื่อนไข
    """
    out: list[dict] = []
    for page in pages:
        flat = re.sub(r"\s+", " ", doc[page - 1].get_text())
        for m in PREREQ.finditer(flat):
            before = flat[:m.start()]
            owners = re.findall(r"(\d{7})", before)
            if not owners:
                continue
            out.append({
                "subject_code": owners[-1],
                "prerequisite_code": m.group(1),
                "evidence": {
                    "file": None, "pdf_page": page,
                    "quote": flat[max(0, m.start() - 70):m.end() + 60].strip()[:300],
                },
                "status": "candidate",
            })
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--list-pages", required=True, help="เช่น 13-19")
    ap.add_argument("--desc-pages", required=True, help="เช่น 36-55")
    ap.add_argument("--course-title", help="ชื่อหลักสูตรใน courses.title ที่ข้อมูลนี้สังกัด")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    path = Path(args.pdf)
    doc = pymupdf.open(path)
    rows, warnings = parse_listing(doc, page_range(args.list_pages))
    desc = page_range(args.desc_pages)
    prereqs = parse_prerequisites(doc, desc)
    checked = description_pages(doc, desc, [r["code"] for r in rows])
    doc.close()

    # หลักฐานต่อวิชาว่า "วิชานี้ถูกตรวจเรื่องวิชาบังคับก่อนแล้ว" (ดู description_pages)
    for r in rows:
        r["prereq_checked_page"] = checked.get(r["code"])

    for r in rows:
        r["evidence"]["file"] = path.name
    for p in prereqs:
        p["evidence"]["file"] = path.name

    # รหัสซ้ำในหน้ารายการ = ของจริงซ้ำ หรือแผนการศึกษาปนมา ต้องรู้ไว้ ไม่เงียบ
    seen: dict[str, int] = {}
    for r in rows:
        seen[r["code"]] = seen.get(r["code"], 0) + 1
    dupes = {k: v for k, v in seen.items() if v > 1}

    known = {r["code"] for r in rows}
    orphan = [p for p in prereqs if p["subject_code"] not in known
              or p["prerequisite_code"] not in known]

    payload = {
        "_อ่านก่อนใช้": {
            "ที่มา": path.name,
            "หน้ารายการวิชา": args.list_pages,
            "หน้าคำอธิบายรายวิชา": args.desc_pages,
            "หลักสูตร": args.course_title,
            "กติกา": "ทุกแถวมีไฟล์ หน้า และข้อความหลักฐาน · แถวที่แกะไม่ครบเป็น needs_review",
            "requirement": "required = บังคับ/แกน/เฉพาะด้าน · elective = กลุ่มวิชาเลือก/เลือกเสรี "
                           "· choose_group = เลือกจากกลุ่มให้ครบหน่วยกิตขั้นต่ำ (ฝึกประสบการณ์/สหกิจ)",
            "section": "มาจากรหัสวิชา (00xxxxx = ศึกษาทั่วไป · 4xxxxxx = หมวดวิชาเฉพาะของคณะ) "
                       "ไม่ได้ไล่จากหัวข้อในหน้า เพราะหน้า 13 เป็นตารางสรุปซ้ำ ดู section_of()",
        },
        "subjects": rows,
        "prerequisites": prereqs,
        "_สรุป": {
            "จำนวนรายวิชา": len(rows),
            "รหัสไม่ซ้ำ": len(known),
            "รหัสซ้ำ": dupes,
            "ต้องตรวจมือ": [r["code"] for r in rows if r["status"] == "needs_review"],
            "จำนวนวิชาบังคับก่อน": len(prereqs),
            # นับสองแบบ เพราะเล่มพิมพ์รหัสซ้ำได้ · ยอดที่ตรงกับสิ่งที่ระบบตอบจาก
            # คือยอด "รหัสไม่ซ้ำ" (ตอนนำเข้ารหัสซ้ำถูกยุบเหลือแถวเดียว)
            "วิชาที่ตรวจคำอธิบายแล้ว (รหัสไม่ซ้ำ)": len({r["code"] for r in rows
                                                          if r.get("prereq_checked_page")}),
            "วิชาที่ยังไม่ได้ตรวจคำอธิบาย (รหัสไม่ซ้ำ)": len(
                {r["code"] for r in rows}
                - {r["code"] for r in rows if r.get("prereq_checked_page")}),
            "วิชาที่ยังไม่ได้ตรวจคำอธิบาย": [r["code"] for r in rows
                                              if not r.get("prereq_checked_page")],
            "วิชาบังคับก่อนที่อ้างรหัสนอกรายการ": [
                f"{p['subject_code']}->{p['prerequisite_code']}" for p in orphan],
            "แยกตามข้อกำหนด": {k: sum(1 for r in rows if r["requirement"] == k)
                                 for k in ("required", "elective", "choose_group")},
            "แยกตามหมวด": {s: sum(1 for r in rows if r["section"] == s)
                            for s in sorted({r["section"] for r in rows})},
            "หน่วยกิตรวมของวิชาบังคับ": sum(r["credits"] or 0 for r in rows
                                             if r["requirement"] == "required"),
            "คำเตือน": warnings,
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    s = payload["_สรุป"]
    print(f"รายวิชา {s['จำนวนรายวิชา']} แถว · รหัสไม่ซ้ำ {s['รหัสไม่ซ้ำ']} · "
          f"วิชาบังคับก่อน {s['จำนวนวิชาบังคับก่อน']} รายการ")
    print(f"แยกตามข้อกำหนด: {s['แยกตามข้อกำหนด']}")
    # แยกให้ชัดว่านับจาก "รหัสไม่ซ้ำ" หรือ "แถว" — เล่มพิมพ์รหัสซ้ำได้ ยอดจึงไม่เท่ากัน
    print(f"ตรวจคำอธิบายรายวิชาแล้ว (นับตามรหัสไม่ซ้ำ) "
          f"{s['วิชาที่ตรวจคำอธิบายแล้ว (รหัสไม่ซ้ำ)']}/{s['รหัสไม่ซ้ำ']} รหัส "
          f"· ยังไม่ได้ตรวจ {s['วิชาที่ยังไม่ได้ตรวจคำอธิบาย (รหัสไม่ซ้ำ)']} รหัส "
          f"| นับตามแถว {s['จำนวนรายวิชา']} แถว: ยังไม่ได้ตรวจ "
          f"{len(s['วิชาที่ยังไม่ได้ตรวจคำอธิบาย'])} แถว")
    if s["รหัสซ้ำ"]:
        print(f"** รหัสซ้ำ: {s['รหัสซ้ำ']}")
    if s["ต้องตรวจมือ"]:
        print(f"** ต้องตรวจมือ {len(s['ต้องตรวจมือ'])} แถว: {s['ต้องตรวจมือ'][:12]}")
    if s["วิชาบังคับก่อนที่อ้างรหัสนอกรายการ"]:
        print(f"** วิชาบังคับก่อนที่อ้างรหัสนอกรายการ: {s['วิชาบังคับก่อนที่อ้างรหัสนอกรายการ']}")
    for w in s["คำเตือน"][:10]:
        print("  คำเตือน:", w)
    print(f"บันทึกไว้ที่ {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
