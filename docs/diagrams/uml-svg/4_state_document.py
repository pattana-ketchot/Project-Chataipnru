"""State Diagram — วงจรชีวิตของไฟล์ มคอ.2 หนึ่งไฟล์

สถานะและเงื่อนไขมาจากคอลัมน์จริงในฐานข้อมูล
  mko.crawl_decisions.decision        approve / withdraw
  course_documents.extraction_status  pending · processing · done · failed
  mko.extraction_runs.status          running · done · failed
  mko.field_values.status             candidate · needs_review · verified · rejected
  mko.publications                    หนึ่งแถวคือการเผยแพร่หนึ่งรอบ
จุดสำคัญ ไม่มีเส้นทางใดข้ามขั้นตรวจรับโดยคนไปสู่สถานะเผยแพร่ได้
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_uml import Canvas  # noqa: E402

W, H = 2200, 1580
c = Canvas("แผนภาพสถานะ — วงจรชีวิตของไฟล์ มคอ.2 หนึ่งไฟล์",
           W, H, sub="State Diagram — Lifecycle of One Curriculum Document")

MID, LEFT, RIGHT = 1100, 760, 1500
SW, SH = 420, 76

st = c.start(MID, 150)
s1 = c.action(MID, 260, "ไฟล์ใหม่รออนุมัติ|staging", SW, SH)
s2 = c.action(MID, 410, "อนุมัตินำเข้าแล้ว|decision = approve", SW, SH)
s3 = c.action(MID, 560, "อยู่ในคลังเวกเตอร์แล้ว|extraction_status = done", SW, SH)
s4 = c.action(MID, 710, "สกัดค่าได้แล้ว|status = candidate", SW, SH)
s5 = c.action(MID, 870, "รอคนตรวจรับ|status = needs_review", SW, SH)
s6 = c.action(LEFT, 1060, "ตรวจรับแล้ว|status = verified", SW, SH)
s7 = c.action(RIGHT, 1060, "ถูกปฏิเสธ|status = rejected", SW, SH)
s8 = c.action(LEFT, 1250, "เผยแพร่แล้ว|อยู่ใน mko.publications", SW, SH)
fin = c.end(LEFT, 1400)

c.flow(st, s1)
c.flow(s1, s2, "ผู้ดูแลอนุมัติไฟล์", lab_dx=150)
c.flow(s2, s3, "รันตัวนำเข้า — ตัดหน้าและสร้างเวกเตอร์", lab_dx=250)
c.flow(s3, s4, "รันตัวสกัดข้อมูลหลักสูตร", lab_dx=180)
c.flow(s4, s5, "มีหลักฐานเลขหน้ากำกับครบ", lab_dx=190)
c.flow(s5, s6, "คนตรวจแล้วรับค่า", via=[(LEFT, 960)], lab_dx=-10, lab_dy=-16)
c.flow(s5, s7, "คนตรวจแล้วปฏิเสธ", via=[(RIGHT, 960)], lab_dx=10, lab_dy=-16)
c.flow(s6, s8, "สั่งเผยแพร่", lab_dx=120)
c.flow(s8, fin)

# สองเส้นย้อนกลับ — วนกลับไปสกัดใหม่ และวนกลับไปนำเข้าเอกสารรุ่นใหม่
c.flow(s7, s4, "แก้ตัวสกัดแล้วรันรอบใหม่",
       via=[(1930, 1060), (1930, 710)], lab_dx=170, lab_dy=-150)
c.flow(s8, s3, "คณะออกเอกสารรุ่นใหม่ ต้องนำเข้าใหม่ทั้งไฟล์",
       via=[(290, 1250), (290, 560)], lab_dx=-10, lab_dy=-260)

c.save(os.path.join(HERE, "uml-4-state.svg"))
print("เขียน uml-4-state.svg")
