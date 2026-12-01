"""ER ภาพที่ 1 — บัญชีและบทสนทนา (schema public)

หลักฐาน
  db/schema.sql                   users · user_profiles · user_requirements
                                  chat_sessions · chat_messages · recommendations
  db/migrations/007_web_auth.sql  คอลัมน์ที่เพิ่มให้ users · auth_sessions
                                  auth_tokens · migration_007_user_backup
จำนวนความสัมพันธ์อ่านจาก constraint ไม่ได้เดาจากชื่อคอลัมน์
  ฝั่ง users เป็น "หนึ่งเดียว" เพราะ FK ทุกเส้นชี้ไป users.id ซึ่งเป็น PK
  ฝั่งลูกเป็น "ไม่มีหรือมีหลาย" เพราะไม่มี UNIQUE บน user_id
  ยกเว้น user_profiles กับ migration_007_user_backup ที่ user_id เป็น PK
  จึงเป็น "ไม่มีหรือมีหนึ่ง"
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 600
C1, C2, C3, C4 = 70, 910, 1750, 2590

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 1 — บัญชีและบทสนทนา (schema public)",
       3400, 1800,
       sub="ER Diagram 1 — Accounts and Conversations", k=1.2)

d.column(C1, 180, 40, [
    ("profiles", "public.user_profiles", [
        ("user_id : uuid → users · CASCADE", "PK, FK"),
        ("education_level : text", "NULL"),
        ("field_of_study : text", "NULL"),
        ('"current_role" : text', "NULL"),
        ("career_goal : text", "NULL"),
        ("skills : jsonb", "NOT NULL"),
        ("interests : jsonb", "NOT NULL"),
        ("language_preference : text", "NULL"),
        ("metadata : jsonb", "NOT NULL"),
        ("updated_at : timestamptz", "NOT NULL"),
    ]),
    ("reqs", "public.user_requirements", [
        ("id : uuid", "PK"),
        ("user_id : uuid → users · CASCADE", "FK, NOT NULL"),
        ("req_type : text", "NOT NULL"),
        ("req_value : text", "NOT NULL"),
        ("priority : smallint — CHECK 1 ถึง 5", "NOT NULL"),
        ("created_at : timestamptz", "NOT NULL"),
    ]),
    ("sessions", "public.auth_sessions", [
        ("id : uuid", "PK"),
        ("user_id : uuid → users · CASCADE", "FK, NOT NULL"),
        ("token_hash : text", "UNIQUE, NOT NULL"),
        ("user_agent : text", "NULL"),
        ("created_at : timestamptz", "NOT NULL"),
        ("expires_at : timestamptz — CHECK > created_at", "NOT NULL"),
        ("revoked_at : timestamptz", "NULL"),
    ]),
    ("tokens", "public.auth_tokens", [
        ("id : uuid", "PK"),
        ("user_id : uuid → users · CASCADE", "FK, NOT NULL"),
        ("purpose : text — password_reset · email_verify", "NOT NULL"),
        ("token_hash : text", "UNIQUE, NOT NULL"),
        ("created_at : timestamptz", "NOT NULL"),
        ("expires_at : timestamptz — CHECK > created_at", "NOT NULL"),
        ("used_at : timestamptz", "NULL"),
    ]),
    ("bak", "public.migration_007_user_backup", [
        ("user_id : uuid → users · CASCADE", "PK, FK"),
        ("is_admin : boolean", "NOT NULL"),
        ("captured_at : timestamptz", "NOT NULL"),
    ]),
], W)

d.table("users", "public.users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE, NOT NULL"),
    ("password_hash : text", "NOT NULL"),
    ("password_scheme : text — bcrypt_sha256 · bcrypt", "NOT NULL"),
    ("full_name : text", "NULL"),
    ("role : text — admin · editor · user", "NOT NULL"),
    ("status : text — pending · approved · rejected", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
    ("is_admin : boolean — ทริกเกอร์ตั้งค่าจาก role", "NOT NULL"),
    ("email_verified_at : timestamptz", "NULL"),
    ("last_login_at : timestamptz", "NULL"),
    ("failed_login_count : smallint", "NOT NULL"),
    ("locked_until : timestamptz", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("updated_at : timestamptz", "NOT NULL"),
], C2, 600, W)

d.table("chats", "public.chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users · CASCADE", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("ended_at : timestamptz", "NULL"),
], C3, 200, W)

d.table("courses", "public.courses", [
    ("id : uuid", "PK"),
    ("title : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C3, 1000, W)

d.table("msgs", "public.chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions · CASCADE", "FK, NOT NULL"),
    ("role : text — user · assistant · system", "NOT NULL"),
    ("content : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C4, 200, W)

d.table("recos", "public.recommendations", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users · CASCADE", "FK, NOT NULL"),
    ("course_id : uuid → courses · CASCADE", "FK, NOT NULL"),
    ("session_id : uuid → chat_sessions · SET NULL", "FK, NULL"),
    ("score : numeric", "NOT NULL"),
    ("rationale : text", "NULL"),
    ("retrieved_chunk_ids : uuid[]", "NOT NULL"),
    ("model_used : text", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C4, 700, W)

# ── เส้นความสัมพันธ์ ──────────────────────────────────────────────────
d.fan("users", [
    ("profiles", "มีโปรไฟล์", "one", "zero_one"),
    ("reqs", "ระบุความต้องการ", "one", "zero_many"),
    ("sessions", "มีเซสชัน", "one", "zero_many"),
    ("tokens", "ขอโทเคน", "one", "zero_many"),
    ("bak", "สำรองสิทธิ์เดิม", "one", "zero_one"),
], C1 + W, C2, side=-1)

d.fan("users", [
    ("chats", "เปิดบทสนทนา", "one", "zero_many"),
    ("recos", "ได้รับผลแนะนำ", "one", "zero_many"),
], C2 + W, C3, side=1)

d.link("chats", "msgs", "มีข้อความ", 2470, 78, 92,
       ca="one", cb="zero_many")
d.link("chats", "recos", "เกิดจากบทสนทนา", 2420, 120, 200,
       lab_x=2470, lab_y=891, ca="zero_one", cb="zero_many")
d.link("courses", "recos", "ถูกแนะนำ", 2520, 65, 250,
       lab_x=2470, lab_y=951, ca="one", cb="zero_many")

d.note(C1, 1530, W, "", ["ภาคผนวก — ตารางสำรองก่อนย้ายระบบสิทธิ์"], lh=26)
d.note(C2, 1560, 2280, "", [
    "หน้าเว็บปัจจุบันไม่ได้เรียกใช้ — user_profiles · user_requirements · recommendations",
    "มีแต่ POST /recommend (ต้องมีโทเคน) ที่อ่านและเขียน · หน้าเว็บเรียก /api/recommend-major แทน",
], lh=26)

d.save(os.path.join(HERE, "er-1-accounts.svg"))
print("เขียน er-1-accounts.svg")
