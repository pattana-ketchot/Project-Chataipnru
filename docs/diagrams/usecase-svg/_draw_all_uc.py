"""จุดเริ่มงานวาดยูสเคสทั้งสองภาพ

เนื้อหายูสเคสคัดมาจาก docs/diagrams/slides/use-case.puml และ use-case-admin.puml
ตัวอักษรตรงกันทุกตัว ไม่ได้พิมพ์ใหม่
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_uc import UseCase  # noqa: E402

BX, BW = 258, 600                  # กรอบขอบเขตระบบ
CX = BX + BW / 2.0                 # แกนกลางของวงรี
AX = 112                           # แกนของรูปคน
STEP = 72                          # ระยะห่างระหว่างวงรี


def done(d, name):
    d.save(os.path.join(HERE, name + ".svg"))
    print("  %-22s %gx%g" % (name, d.w, d.h))


# ── ภาพที่ 1 — ผู้ใช้ทั่วไป ───────────────────────────────────────────
UCS = ["ดูรายการสาขา",
       "ดูรายละเอียดสาขา",
       "ดูข่าวของคณะ",
       "ถาม AI",
       "เปรียบเทียบสาขา 2-4 สาขา",
       "ค้นหาสาขาที่เหมาะกับตนเอง",
       "ดูข้อมูลอาชีพ"]

y0 = 142
d = UseCase("แผนภาพยูสเคส — ผู้ใช้ทั่วไป (Use Case Diagram — General User)",
            880, y0 + STEP * (len(UCS) - 1) + 78)
d.boundary(BX, 76, BW, y0 - 76 + STEP * (len(UCS) - 1) + 56,
           "ความสามารถของผู้ใช้ทั่วไป (ไม่ต้องเข้าสู่ระบบ)")
a = d.actor(AX, y0 + STEP * (len(UCS) - 1) / 2.0, "ผู้ใช้ทั่วไป")
for i, t in enumerate(UCS):
    d.link(a, d.uc(CX, y0 + i * STEP, t))
done(d, "01-use-case-user")


# ── ภาพที่ 2 — ผู้ดูแลระบบ ────────────────────────────────────────────
ADM = ["จัดการหลักสูตร",
       "จัดการข่าว",
       "จัดการคลังความรู้",
       "อัปโหลดรูป / เอกสาร",
       "ตั้งค่าโมเดล AI"]

y0 = 228
d = UseCase("แผนภาพยูสเคส — ผู้ดูแลระบบ (Use Case Diagram — Administrator)",
            880, y0 + STEP * (len(ADM) - 1) + 78)
# ยูสเคสเข้าสู่ระบบอยู่นอกกรอบ ตามต้นฉบับ
login = d.uc(430, 104, "เข้าสู่ระบบผู้ดูแล")
d.boundary(BX, 162, BW, y0 - 162 + STEP * (len(ADM) - 1) + 56,
           "การจัดการข้อมูลของระบบ")
a = d.actor(AX, 300, "ผู้ดูแลระบบ")
d.link(a, login)
for i, t in enumerate(ADM):
    d.link(a, d.uc(CX, y0 + i * STEP, t))
done(d, "02-use-case-admin")

print()
print("เขียนไฟล์ SVG ที่", HERE)
