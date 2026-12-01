"""สไลด์ 16:9 — เฉพาะ ER ไม่มีแผงข้อความด้านซ้าย

เนื้อหาเหมือน slide_db_design.py ทุกประการ ต่างกันแค่ตัดแผงซ้ายออก
แล้วขยายไดอะแกรมให้เต็มหน้า ตัวอักษรจึงใหญ่ขึ้น

ความสัมพันธ์ทั้ง 6 เส้นคือ FK ทั้งหมดที่มีจริงระหว่างหกตารางนี้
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
W = 620
X1, X2, X3 = 90, 960, 1830

e = ER("", 2560, 1440, k=1.3)

e.table("users", "users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE, NOT NULL"),
    ("role : text — admin · editor · user", "NOT NULL"),
    ("status : text — pending · approved", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], X1, 250, W)

e.table("courses", "courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], X1, 810, W)

e.table("chats", "chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("ended_at : timestamptz", "NULL"),
], X2, 250, W)

e.table("docs", "course_documents", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("original_filename : text", "NOT NULL"),
    ("file_sha256 : text", "NOT NULL"),
    ("uploaded_by : uuid → users", "FK, NULL"),
], X2, 780, W)

e.table("msgs", "chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions", "FK, NOT NULL"),
    ("role : text — user · assistant · system", "NOT NULL"),
    ("content : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], X3, 250, W)

e.table("chunks", "course_chunks", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("chunk_index : integer", "NOT NULL"),
    ("embedding : vector(1024)", "NOT NULL"),
], X3, 780, W)

e.link("users", "chats", "1 : 0..N", 835, 70, 85,
       lab_x=835, lab_y=305, ca="one", cb="zero_many")
e.link("chats", "msgs", "1 : 0..N", 1705, 85, 100,
       lab_x=1705, lab_y=320, ca="one", cb="zero_many")
e.link("users", "docs", "0..1 : 0..N", 790, 150, 150,
       lab_x=835, lab_y=385, ca="zero_one", cb="zero_many")
e.link("courses", "docs", "1 : 0..N", 880, 85, 60,
       lab_x=835, lab_y=865, ca="one", cb="zero_many")
e.link("docs", "chunks", "1 : 0..N", 1705, 110, 60,
       lab_x=1705, lab_y=860, ca="one", cb="zero_many")
# เส้นนี้ต้องข้ามคอลัมน์กลาง จึงเดินใต้ course_documents
e.linkc("courses", "chunks", "1 : 0..N", 760, 1120, 1760, 130, 140,
        lab_x=1270, lab_y=1108, ca="one", cb="zero_many")

o = ['<svg xmlns="http://www.w3.org/2000/svg" width="2560" height="1440" '
     'viewBox="0 0 2560 1440">',
     '<rect width="100%%" height="100%%" fill="#ffffff"/>']
o.append('<text x="1280" y="92" font-family="%s" font-size="48" '
         'font-weight="bold" text-anchor="middle" fill="#111">%s</text>'
         % (FONT, esc("แผนภาพความสัมพันธ์ของข้อมูล (ER Diagram)")))
o.append('<text x="1280" y="140" font-family="%s" font-size="30" '
         'text-anchor="middle" fill="#444">%s</text>'
         % (FONT, esc("ข้อมูลในระบบ SCI Advisor — Core Entity Relationships")))
o += e.lay_line + e.lay_lab + e.lay_box
o.append('<text x="1280" y="1370" font-family="%s" font-size="26" '
         'text-anchor="middle" fill="#444">%s</text>'
         % (FONT, esc("PostgreSQL + pgvector  ·  แสดงเฉพาะ 6 ตารางหลักที่เลือกมา "
                      "รายละเอียดครบอยู่ในภาคผนวก")))
o.append('</svg>')

io.open(os.path.join(HERE, "slide-db-er-only.svg"), "w",
        encoding="utf-8", newline="\n").write("".join(o))
print("เขียน slide-db-er-only.svg")
