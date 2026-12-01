"""ตรวจ PDF ต้นฉบับของ ma64.pdf — ยืนยันว่าแคลคูลัส 1-4 อยู่หน้าไหนจริง (อ่านอย่างเดียว)

เปิดด้วย pymupdf และนับหน้าแบบ 1-based ให้ตรงกับเลขหน้าที่ระบบแสดง
"""
import re
import sys

import fitz

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PDF = "/srv/documents/curriculum/ma64.pdf"
PAGES = [19, 20, 21, 22, 138, 139, 140, 141, 142, 143]
TERMS = ["แคลคูลัส", "Calculus", "4091403", "4092403", "4093407", "4093408"]

doc = fitz.open(PDF)
print(f"ไฟล์ {PDF} · {doc.page_count} หน้า")
for p in PAGES:
    if p > doc.page_count:
        continue
    raw = doc[p - 1].get_text()
    flat = re.sub(r"\s+", "", raw)
    found = {t: len(re.findall(re.escape(re.sub(r"\s+", "", t)), flat)) for t in TERMS}
    print("=" * 100)
    print(f"หน้า {p} (1-based) · {len(flat)} ตัวอักษรหลังตัดช่องว่าง · พบ: "
          + ", ".join(f"{k}={v}" for k, v in found.items() if v))
    if not any(found.values()):
        print("  (ไม่พบคำที่ค้นในหน้านี้)")
    head = " ".join(raw.split())[:300]
    print(f"  ต้นหน้า: {head}")
    for t in ("แคลคูลัส", "Calculus"):
        tt = re.sub(r"\s+", "", t)
        for m in list(re.finditer(re.escape(tt), flat))[:6]:
            i = m.start()
            print(f"    [{t}] …{flat[max(0, i - 40):i + len(tt) + 30]}…")
