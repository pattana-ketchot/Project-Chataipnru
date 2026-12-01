"""ER Diagram ฉบับย่อสำหรับสไลด์ — สัดส่วน 16:9

ย่อจากฉบับละเอียด (_draw_all_er.py) โดยเหลือห้าตารางและตัดคอลัมน์ที่ไม่จำเป็น
ต่อการเล่าบนเวที ตัวเลขความสัมพันธ์ยังอ่านจาก constraint จริงเหมือนเดิม
  users.id เป็น PK  ฝั่ง users จึงเป็น 1 เสมอ
  auth_sessions.user_id และ chat_sessions.user_id เป็น NOT NULL และไม่มี UNIQUE
  chat_messages.session_id เป็น NOT NULL
ตารางที่ย้ายไปฉบับละเอียด — user_profiles · user_requirements · recommendations
                             auth_tokens · migration_007_user_backup
courses ไม่มี FK เชื่อมกับสี่ตารางที่เหลือในภาพนี้ จึงวางแยกและไม่มีเส้นเชื่อม
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 640
C1, C2, C3 = 110, 960, 1800

d = ER("แผนภาพความสัมพันธ์ของข้อมูล — ส่วนบัญชีและบทสนทนา (ฉบับย่อ)",
       2560, 1440,
       sub="ER Diagram — Accounts and Conversations (Simplified)", k=1.45)

d.table("users", "users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE, NOT NULL"),
    ("password_hash : text", "NOT NULL"),
    ("role : text — admin · editor · user", "NOT NULL"),
    ("status : text — pending · approved · rejected", "NOT NULL"),
], C1, 560, W)

d.table("sessions", "auth_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users", "FK, NOT NULL"),
    ("token_hash : text", "UNIQUE, NOT NULL"),
    ("expires_at : timestamptz", "NOT NULL"),
    ("revoked_at : timestamptz", "NULL"),
], C2, 220, W)

d.table("chats", "chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("ended_at : timestamptz", "NULL"),
], C2, 760, W)

d.table("msgs", "chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions", "FK, NOT NULL"),
    ("role : text — user · assistant · system", "NOT NULL"),
    ("content : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C3, 745, W)

d.table("courses", "courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
], C1, 1020, W)

d.link("users", "sessions", "มีเซสชัน   1 : 0..N", 850, 70, 90, 855, 621)
d.link("users", "chats", "เปิดบทสนทนา   1 : 0..N", 870, 150, 95, 855, 701)
d.link("chats", "msgs", "มีข้อความ   1 : 0..N", 1700, 95, 110, 1700, 846)

d.note(C1, 1240, W, "", ["ตารางหลักสูตร — แสดงความสัมพันธ์กับเอกสารในอีกภาพ"], lh=26)

d.save(os.path.join(HERE, "er-simple.svg"))
print("เขียน", os.path.join(HERE, "er-simple.svg"))
