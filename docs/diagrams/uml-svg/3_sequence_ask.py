"""Sequence Diagram — ลำดับเวลาเมื่อผู้ใช้ถามคำถามหนึ่งข้อ

ลำดับและเงื่อนไขมาจากพฤติกรรมจริงของโค้ด
  Caddyfile บรรทัด 20-21   /api/chat ถูก rewrite ไปที่ /chat-web
  services/chat.py         ลองค่าที่ตรวจรับแล้ว แล้วจึงแคช แล้วจึงค้นเวกเตอร์
  EMBED_MODEL=bge-m3       เวกเตอร์ 1024 มิติ รันบน ollama ในเครื่องเดียวกัน
  CHAT_TOP_K=25            จำนวนชิ้นข้อความที่ดึงมาเข้าบริบท
  GEMINI_MODEL             gemini-3.5-flash-lite เป็นตัวเขียนคำตอบหลัก
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_uml import Canvas  # noqa: E402

W, H = 2760, 1760
c = Canvas("แผนภาพลำดับเวลา — การถามคำถามหนึ่งข้อ",
           W, H, sub="Sequence Diagram — One Question, One Cited Answer")

TOP, BOT = 110, 1650
xs = [280, 700, 1180, 1700, 2120, 2520]
NAMES = ["ผู้ใช้ทั่วไป", "หน้าเว็บ|React + Vite", "backend|FastAPI",
         "PostgreSQL|+ pgvector", "ollama|bge-m3", "Google|Gemini API"]
Wd = [280, 300, 260, 280, 220, 240]
L = [c.lifeline(x, TOP, BOT, n, w) for x, n, w in zip(xs, NAMES, Wd)]
U, WEB, BE, DB, OL, GM = L

c.bar(BE, 300, 1560)
c.bar(WEB, 250, 1620)

c.msg(U, WEB, 270, "พิมพ์คำถามที่หน้าถาม AI", no=1)
c.msg(WEB, BE, 330, "POST /api/chat — คำถาม + ประวัติ", no=2)

# ── ด่านที่ 1 ค่าที่คนตรวจรับแล้ว ─────────────────────────────────────
c.frame(1000, 390, 910, 190, "opt  ค่าที่ตรวจรับ")
c.msg(BE, DB, 450, "ขอค่าที่ตรวจรับแล้วตามหัวข้อคำถาม", no=3)
c.msg(DB, BE, 520, "ค่าที่เผยแพร่ + ชื่อไฟล์ + เลขหน้า", dashed=True, no=4)

# ── ด่านที่ 2 แคชคำตอบ ───────────────────────────────────────────────
c.frame(1000, 620, 910, 190, "opt  แคชคำตอบ")
c.msg(BE, DB, 680, "ขอคำตอบเดิมด้วยคีย์คำถาม", no=5)
c.msg(DB, BE, 750, "คำตอบที่เคยตอบ ถ้าคลังยังไม่เปลี่ยน", dashed=True, no=6)

# ── ด่านที่ 3 ค้นด้วยเวกเตอร์ ────────────────────────────────────────
c.frame(1000, 850, 1420, 330, "alt  ค้นคลังเอกสาร")
c.msg(BE, OL, 910, "แปลงคำถามเป็นเวกเตอร์", no=7)
c.msg(OL, BE, 975, "เวกเตอร์ 1024 มิติ", dashed=True, no=8)
c.msg(BE, DB, 1040, "ค้นชิ้นข้อความใกล้เคียงที่สุด 25 ชิ้น", no=9)
c.msg(DB, BE, 1110, "ชิ้นข้อความ + ชื่อไฟล์ + เลขหน้า", dashed=True, no=10)

# ── ด่านที่ 4 ให้โมเดลเขียนคำตอบ ─────────────────────────────────────
c.msg(BE, GM, 1230, "คำถาม + ชิ้นข้อความที่ค้นได้", no=11)
c.msg(GM, BE, 1300, "ข้อความคำตอบ", dashed=True, no=12)

c.msg(BE, DB, 1380, "บันทึกแคช บทสนทนา และตัวนับการเรียกโมเดล", no=13)
c.msg(BE, WEB, 1470, "คำตอบ + ชื่อไฟล์ + เลขหน้า", dashed=True, no=14)
c.msg(WEB, U, 1560, "แสดงคำตอบพร้อมปุ่มดูที่มา", dashed=True, no=15)

c.save(os.path.join(HERE, "uml-3-sequence.svg"))
print("เขียน uml-3-sequence.svg")
