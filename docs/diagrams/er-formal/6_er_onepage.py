"""ER หน้าเดียวสำหรับนำเสนอ — 12 ตารางสำคัญจากทุกส่วนงาน

กติกาการเดินเส้นที่ใช้ในภาพนี้
  1 เส้นระหว่างคอลัมน์ที่ติดกัน เดินตรงในช่องว่างระหว่างคอลัมน์
  2 เส้นที่ต้องข้ามคอลัมน์ ใช้ช่องว่างแนวนอนที่ไม่มีกล่องขวาง
      y = 700   เหนือแถวกลาง   ใช้กับ courses ไป course_chunks
      y = 1680  ใต้ทุกกล่อง    ใช้กับ courses ไป curricula
  3 เส้นที่เข้ากล่องเดียวกันหลายเส้น เข้าคนละระดับความสูง
ผลคือทั้งภาพมีจุดที่เส้นตัดกันเพียงจุดเดียว

ความสัมพันธ์ทั้ง 15 เส้นเป็น FK จริงทั้งหมด อ่านจาก constraint ไม่ได้เดา
  db/schema.sql · db/migrations/001_mko_structured.sql
  db/migrations/002_mko_review_publish.sql · 007_web_auth.sql
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 500
C1, C2, C3, C4 = 320, 1080, 1840, 2600

d = ER("แผนภาพความสัมพันธ์ของข้อมูล — ภาพรวมหน้าเดียว", 3200, 1800,
       sub="ER Diagram — 12 Core Tables Across All Subsystems", k=1.25)

# ── คอลัมน์ 1 ─────────────────────────────────────────────────────────
d.table("users", "public.users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE"),
    ("role : text", "NOT NULL"),
    ("status : text", "NOT NULL"),
], C1, 260, W)

d.table("courses", "public.courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], C1, 720, W)

d.table("pubs", "mko.publications", [
    ("id : uuid", "PK"),
    ("published_by : text", "NOT NULL"),
    ("policy : text", "NOT NULL"),
], C1, 1240, W)

# ── คอลัมน์ 2 ─────────────────────────────────────────────────────────
d.table("chats", "public.chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
], C2, 260, W)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("uploaded_by : uuid → users", "FK, NULL"),
    ("file_sha256 : text", "NOT NULL"),
], C2, 720, W)

d.table("pvals", "mko.published_values", [
    ("publication_id : uuid → publications", "PK, FK"),
    ("course_id : uuid → courses", "PK, FK"),
    ("field_key : text", "PK"),
    ("page_start · page_end : integer", "NOT NULL"),
], C2, 1180, W)

# ── คอลัมน์ 3 ─────────────────────────────────────────────────────────
d.table("msgs", "public.chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions", "FK, NOT NULL"),
    ("role : text", "NOT NULL"),
    ("content : text", "NOT NULL"),
], C3, 260, W)

d.table("chunks", "public.course_chunks", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, NOT NULL"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("embedding : vector(1024)", "NOT NULL"),
], C3, 660, W)

d.table("runs", "mko.extraction_runs", [
    ("id : uuid", "PK"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("status : text", "NOT NULL"),
], C3, 1060, W)

d.table("curr", "mko.curricula", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, UNIQUE"),
    ("total_credits : smallint", "NULL"),
    ("status : text", "NOT NULL"),
], C3, 1440, W)

# ── คอลัมน์ 4 ─────────────────────────────────────────────────────────
d.table("evid", "mko.evidence", [
    ("id : uuid", "PK"),
    ("run_id : uuid → extraction_runs", "FK, NOT NULL"),
    ("page_start · page_end : integer", "NOT NULL"),
], C4, 1060, W)

d.table("fval", "mko.field_values", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs", "FK, NOT NULL"),
    ("evidence_id : uuid → evidence", "FK, NULL"),
], C4, 1440, W)

# ── เส้นความสัมพันธ์ 15 เส้น ──────────────────────────────────────────
# C1..C4 คือขอบซ้ายของแต่ละคอลัมน์ กล่องกว้าง W ช่องว่างจึงเป็น
#   G1 = 820-1080   G2 = 1580-1840   G3 = 2340-2600
G1, G2, G3 = 950, 1710, 2470

# ระหว่างคอลัมน์ที่ติดกัน เดินตรงในช่องว่าง
d.link("users", "chats", "1 : N", G1, 60, 60,
       lab_x=G1, lab_y=306, ca="one", cb="zero_many")
d.link("chats", "msgs", "1 : N", G2, 90, 90,
       lab_x=G2, lab_y=336, ca="one", cb="zero_many")
d.link("users", "docs", "0..1 : N", 900, 140, 40,
       lab_x=G1, lab_y=556, ca="zero_one", cb="zero_many")
d.link("courses", "docs", "1 : N", 1010, 40, 80,
       lab_x=G1, lab_y=746, ca="one", cb="zero_many")
d.link("docs", "chunks", "1 : N", G2, 40, 100,
       lab_x=G2, lab_y=746, ca="one", cb="zero_many")
d.link("docs", "runs", "1 : N", 1670, 140, 40,
       lab_x=1670, lab_y=1086, ca="one", cb="zero_many")
d.link("runs", "evid", "1 : N", G3, 40, 40,
       lab_x=G3, lab_y=1086, ca="one", cb="zero_many")
d.link("curr", "fval", "1 : N", G3, 40, 40,
       lab_x=G3, lab_y=1466, ca="one", cb="zero_many")
d.link("pubs", "pvals", "1 : N", G1, 60, 100,
       lab_x=G1, lab_y=1266, ca="one", cb="zero_many")

# เส้นในคอลัมน์เดียวกัน เดินแนวตั้ง
d.vlink("docs", "pvals", "1 : N", 1180, lab_dx=-58)
d.vlink("evid", "fval", "0..1 : N", 2700, lab_dx=-72)

# เส้นที่ต้องข้ามคอลัมน์ ใช้ช่องว่างแนวนอนที่ไม่มีกล่องขวาง
d.linkc("courses", "chunks", "1 : N", 880, 700, 1780, 30, 40,
        lab_x=1330, lab_y=688, ca="one", cb="zero_many")
d.linkc("courses", "curr", "1 : 0..1", 860, 1680, 1780, 140, 120,
        lab_x=1330, lab_y=1668, ca="one", cb="zero_one")
d.linkc("courses", "pvals", "1 : N", 940, 1300, 1020, 120, 120,
        lab_x=G1, lab_y=1176, ca="one", cb="zero_many")
d.linkc("runs", "fval", "1 : N", 2430, 1560, 2510, 100, 120,
        lab_x=G3, lab_y=1546, ca="one", cb="zero_many")

d.save(os.path.join(HERE, "er-onepage.svg"))
print("เขียน er-onepage.svg")
