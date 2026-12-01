"""สไลด์หน้าเดียว 16:9 — การออกแบบฐานข้อมูล

ซ้าย 30% สรุปกลุ่มตารางที่เลือกมาแสดง · ขวา 70% เป็น ER บนการ์ดสีขาว
ใช้ตัววาดเดียวกับ ER ชุดเต็ม จึงได้สัญลักษณ์ Crow's Foot แบบเดียวกัน

ความสัมพันธ์ทั้ง 6 เส้นคือ FK ทั้งหมดที่มีอยู่จริงระหว่างหกตารางนี้
ไม่ได้เพิ่มเส้นใดเกินจาก DDL
  chat_sessions.user_id        NOT NULL          -> 1 : 0..N
  chat_messages.session_id     NOT NULL          -> 1 : 0..N
  course_documents.course_id   NOT NULL          -> 1 : 0..N
  course_documents.uploaded_by ไม่มี NOT NULL     -> 0..1 : 0..N
  course_chunks.course_id      NOT NULL          -> 1 : 0..N
  course_chunks.document_id    NOT NULL          -> 1 : 0..N
ที่มา db/schema.sql และ db/migrations/007_web_auth.sql
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER, esc  # noqa: E402

FONT = "Tahoma, 'Leelawadee UI', sans-serif"
BG = "#ffffff"
CARD_X, CARD_Y, CARD_W, CARD_H = 880, 255, 1600, 865

# ── ส่วน ER ที่อยู่ในการ์ด — พิกัดนับจากมุมบนซ้ายของการ์ด ────────────────
W = 440
X1, X2, X3 = 40, 590, 1140

e = ER("", CARD_W, CARD_H, k=1.1)

e.table("users", "users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE, NOT NULL"),
    ("role : text — admin · editor · user", "NOT NULL"),
    ("status : text — pending · approved", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], X1, 80, W)

e.table("courses", "courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], X1, 560, W)

e.table("chats", "chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("ended_at : timestamptz", "NULL"),
], X2, 80, W)

e.table("docs", "course_documents", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("original_filename : text", "NOT NULL"),
    ("file_sha256 : text", "NOT NULL"),
    ("uploaded_by : uuid → users", "FK, NULL"),
], X2, 520, W)

e.table("msgs", "chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions", "FK, NOT NULL"),
    ("role : text — user · assistant · system", "NOT NULL"),
    ("content : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], X3, 80, W)

e.table("chunks", "course_chunks", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("chunk_index : integer", "NOT NULL"),
    ("embedding : vector(1024)", "NOT NULL"),
], X3, 520, W)

e.link("users", "chats", "1 : 0..N", 535, 60, 72,
       lab_x=535, lab_y=124, ca="one", cb="zero_many")
e.link("chats", "msgs", "1 : 0..N", 1085, 72, 84,
       lab_x=1085, lab_y=136, ca="one", cb="zero_many")
e.link("users", "docs", "0..1 : 0..N", 505, 130, 130,
       lab_x=535, lab_y=194, ca="zero_one", cb="zero_many")
e.link("courses", "docs", "1 : 0..N", 540, 72, 60,
       lab_x=540, lab_y=604, ca="one", cb="zero_many")
e.link("docs", "chunks", "1 : 0..N", 1085, 100, 60,
       lab_x=1085, lab_y=604, ca="one", cb="zero_many")
# เส้นนี้ต้องข้ามคอลัมน์กลาง จึงเดินใต้ course_documents
e.linkc("courses", "chunks", "1 : 0..N", 520, 790, 1085, 100, 120,
        lab_x=800, lab_y=781, ca="one", cb="zero_many")

# ── ประกอบสไลด์ ──────────────────────────────────────────────────────
o = ['<svg xmlns="http://www.w3.org/2000/svg" width="2560" height="1440" '
     'viewBox="0 0 2560 1440">',
     '<rect width="100%%" height="100%%" fill="%s"/>' % BG]


def text(x, y, s, size, fill="#ffffff", weight="normal", anchor="start"):
    o.append('<text x="%g" y="%g" font-family="%s" font-size="%g" '
             'font-weight="%s" text-anchor="%s" fill="%s">%s</text>'
             % (x, y, FONT, size, weight, anchor, fill, esc(s)))


text(95, 175, "การออกแบบฐานข้อมูล", 74, "#111111", "bold")
text(100, 232, "Database Design — Core Entity Relationships", 30, "#444444")

GROUPS = [
    ("#111111", "บัญชี", ["users"]),
    ("#111111", "บทสนทนา", ["chat_sessions", "chat_messages"]),
    ("#111111", "หลักสูตรและคลังเอกสาร",
     ["courses", "course_documents", "course_chunks"]),
]
y = 350
for color, head, items in GROUPS:
    o.append('<rect x="95" y="%g" width="8" height="34" fill="%s"/>'
             % (y - 26, color))
    text(120, y, "%s  ·  %d ตาราง" % (head, len(items)), 32, color, "bold")
    y += 34
    for it in items:
        o.append('<rect x="95" y="%g" width="690" height="70" rx="10" '
                 'fill="#fff" stroke="%s" stroke-width="2"/>' % (y, color))
        text(125, y + 46, it, 30, "#111111", "bold")
        y += 84
    y += 46

text(95, 1286, "PostgreSQL + pgvector", 36, "#111111", "bold")
text(95, 1340, "แสดงเฉพาะ 6 ตารางหลักที่เลือกมา รายละเอียดครบอยู่ในภาคผนวก",
     26, "#444444")

text(CARD_X + CARD_W / 2.0, 205, "ความสัมพันธ์หลัก (ER)", 38, "#111111",
     "bold", "middle")
o.append('<rect x="%g" y="%g" width="%g" height="%g" rx="22" fill="#fff" '
         'stroke="#111" stroke-width="2"/>'
         % (CARD_X, CARD_Y, CARD_W, CARD_H))
o.append('<g transform="translate(%g,%g)">' % (CARD_X, CARD_Y))
o.append('<text x="%g" y="48" font-family="%s" font-size="26" '
         'text-anchor="middle" fill="#444">%s</text>'
         % (CARD_W / 2.0, FONT, esc("ตารางหลักที่เลือกมาแสดง และความสัมพันธ์ตาม DDL")))
o += e.lay_line + e.lay_lab + e.lay_box
o.append('</g></svg>')

io.open(os.path.join(HERE, "slide-db-design.svg"), "w",
        encoding="utf-8", newline="\n").write("".join(o))
print("เขียน slide-db-design.svg")
