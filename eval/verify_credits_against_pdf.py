"""
เทียบตัวเลขหน่วยกิตที่ระบบตอบ กับหน้าจริงใน PDF ต้นฉบับ

    python eval/verify_credits_against_pdf.py

ทำไมต้องมี: ความเร็วของทางตอบเร็วไม่ใช่หลักฐานว่าคำตอบถูก · ตัวเลขทุกตัวที่ระบบตอบ
ต้องยืนยันได้จากหน้าที่มันอ้างถึง ไม่ใช่จากความสมเหตุสมผลของตัวเลข

หน้าที่ตรวจมาจาก "ที่มา" ที่ระบบพิมพ์ในคำตอบจริง (ไฟล์และเลขหน้าแบบหน้าใน PDF)
ซึ่งเก็บอยู่ใน mko.v_live_values คอลัมน์ source_filename / page_start
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pymupdf

ROOT = Path(__file__).resolve().parent.parent

# (ไฟล์ที่ระบบอ้าง, หน้าใน PDF, ตัวเลขที่ระบบตอบ, หลักสูตร/ฉบับ)
CASES = [
    ("samples/cs66.pdf", 2, 130, "วิทยาการคอมพิวเตอร์ 2566"),
    ("samples/cs61.pdf", 6, 130, "วิทยาการคอมพิวเตอร์ 2561"),
    ("samples/brief/ma69.pdf", 1, 124, "คณิตศาสตร์ 2569"),
    ("samples/ma64.pdf", 6, 130, "คณิตศาสตร์ 2564"),
    ("samples/it66.pdf", 5, 130, "เทคโนโลยีสารสนเทศ 2566"),
    ("samples/brief/agri68_master.pdf", 6, 36, "การจัดการเทคโนโลยีการเกษตร ป.โท 2568"),
    ("samples/brief/agri68_phd.pdf", 6, 48, "การจัดการเทคโนโลยีการเกษตร ป.เอก 2568"),
]

CHECKS = 0
FAILURES = []

# สระบนล่างและวรรณยุกต์ไทย รวมย่าน Private Use ที่ฟอนต์ไทยใน PDF เก่าใช้แทนวรรณยุกต์
#
# ที่ต้องมี: cs61.pdf หน้า 6 แกะข้อความได้ "ไมนอยกวา 130" — U+F70A และ
# U+F70B คือไม้เอกและไม้โทที่ฟอนต์วางไว้ในย่าน Private Use เอกสารจึงเขียนว่า
# "ไม่น้อยกว่า 130 หน่วยกิต" จริง · ถ้าเทียบแบบตรงตัวจะสรุปผิดว่าเอกสารไม่มีคำนี้
# แล้วหาว่าคำตอบเติมคำเอง (it66.pdf หน้า 5 อาการเดียวกัน · ma64.pdf แกะได้
# "จ ำนวน"/"วิชำเอก" ซึ่งเป็นอาการเดียวกันในทางกลับกัน)
#
# หมายเหตุ: pipeline นำเข้าข้อมูลแปลงย่านนี้กลับเป็นวรรณยุกต์จริงอยู่แล้ว คอลัมน์
# quote ในฐานจึงสะกดครบถ้วน — ชุดนี้ตรวจกับ "ไฟล์ต้นฉบับ" จึงต้องรับมือเอง
_THAI_MARKS = re.compile(r"[ัิ-ฺ็-๎-]")


def _strip_marks(s: str) -> str:
    """ตัดสระบนล่างและวรรณยุกต์ออก เพื่อเทียบคำโดยไม่ติดปัญหาการแกะข้อความ"""
    return _THAI_MARKS.sub("", s)


def check(label, ok, detail=""):
    global CHECKS
    CHECKS += 1
    print(("  [ผ่าน] " if ok else "  [ตก]  ") + label + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(f"{label} — {detail}")


for rel, page, expect, who in CASES:
    path = ROOT / rel
    print(f"{who}  ({rel} หน้า {page})")
    if not path.exists():
        check("เปิดไฟล์ได้", False, "ไม่พบไฟล์")
        continue
    doc = pymupdf.open(path)
    if page > doc.page_count:
        check("มีหน้านั้นจริง", False, f"ไฟล์มี {doc.page_count} หน้า")
        doc.close()
        continue
    flat = re.sub(r"\s+", " ", doc[page - 1].get_text())
    doc.close()
    bare = _strip_marks(flat)

    # ตัวเลขที่อยู่หลังวลี "ไม่น้อยกว่า" หรือ "รวมตลอดหลักสูตร" บนหน้านั้น
    nums = re.findall(_strip_marks(r"(?:ไม่น้อยกว่า|รวมตลอดหลักสูตร|ตลอดหลักสูตร)") + r"[^\d]{0,30}(\d{2,3})",
                      bare)
    check(f"หน้านั้นมีเลข {expect} ในวลีจำนวนหน่วยกิต", str(expect) in nums,
          f"พบ {nums or 'ไม่พบ'}")
    at_least = _strip_marks("ไม่น้อยกว่า") in bare
    check("หน้านั้นมีคำว่า ไม่น้อยกว่า", at_least,
          "มี" if at_least else "ไม่มี — คำตอบไม่ควรใส่คำนี้")
    i = flat.find("หน่วยกิต")
    if i >= 0:
        print(f"      ข้อความจริงรอบคำว่าหน่วยกิต: ...{flat[max(0, i - 95):i + 45]}...")
    print()

# รายการที่คำตอบ "หลายหัวข้อ" ใช้ — ต้องอยู่ในหน้าที่ระบบอ้างเช่นกัน
# (ข้อความและเลขหน้ามาจาก mko.v_live_list_items ของการเผยแพร่ครั้งล่าสุด)
LIST_CASES = [
    ("samples/cs66.pdf", 3, "อาชีพของวิทยาการคอมพิวเตอร์ 2566", [
        "นักพัฒนาซอฟต์แวร์",
        "นักวิเคราะห์และออกแบบระบบ",
        "นักวิทยาศาสตร์ข้อมูล",
        "ผู้ดูแลระบบฐานข้อมูล",
    ]),
    ("samples/it66.pdf", 13, "วัตถุประสงค์ของเทคโนโลยีสารสนเทศ 2566", [
        "มีความรอบรู้และความเชี่ยวชาญ",
        "มีความสามารถในการออกแบบและพัฒนาระบบสารสนเทศ",
    ]),
]

for rel, page, who, items in LIST_CASES:
    path = ROOT / rel
    print(f"{who}  ({rel} หน้า {page})")
    if not path.exists():
        check("เปิดไฟล์ได้", False, "ไม่พบไฟล์")
        continue
    doc = pymupdf.open(path)
    bare = _strip_marks(re.sub(r"\s+", "", doc[page - 1].get_text()))
    doc.close()
    for item in items:
        # ตัดช่องว่างออกทั้งหมดก่อนเทียบ เพราะ PDF บางไฟล์แทรกช่องว่างกลางคำ
        # (ma64.pdf แกะได้ "จ ำนวน") การเทียบแบบมีช่องว่างจะพลาดโดยที่เอกสารถูกต้อง
        found = _strip_marks(item.replace(" ", "")) in bare
        check(f"หน้านั้นมีข้อความ: {item[:34]}", found, "" if found else "ไม่พบในหน้านั้น")
    print()

print(f"จุดตรวจ {CHECKS} จุด")
if FAILURES:
    print(f"ตก {len(FAILURES)} จุด")
    for f in FAILURES:
        print("  -", f)
    raise SystemExit(1)
print("ผ่านทั้งหมด — ตัวเลขทุกตัวยืนยันได้จากหน้าที่ระบบอ้าง")
