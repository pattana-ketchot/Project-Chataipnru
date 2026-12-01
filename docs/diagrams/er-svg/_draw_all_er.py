"""จุดเริ่มงานวาด ER Diagram — ส่วนบัญชีและบทสนทนา

ทุกคอลัมน์ ชนิดข้อมูล และข้อจำกัด คัดมาจาก DDL ที่อยู่ในที่เก็บโค้ดนี้
  db/schema.sql                         users · user_profiles · user_requirements
                                        courses · chat_sessions · chat_messages
                                        recommendations
  db/migrations/007_web_auth.sql        คอลัมน์ที่เพิ่มให้ users · auth_sessions
                                        auth_tokens · migration_007_user_backup
จำนวนความสัมพันธ์อ่านจาก constraint จริง (NOT NULL / PRIMARY KEY / ON DELETE)
ไม่ได้เดาจากชื่อคอลัมน์
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 440
C1, C2, C3, C4 = 50, 700, 1320, 1880

d = ER("แผนภาพความสัมพันธ์ของข้อมูล — ส่วนบัญชีและบทสนทนา "
       "(ER Diagram — Accounts and Conversations)", 2390, 1370)

# ── คอลัมน์กลาง ───────────────────────────────────────────────────────
d.table("users", "users", [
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
], C2, 380, W)

# ── คอลัมน์ซ้าย ───────────────────────────────────────────────────────
d.table("profiles", "user_profiles", [
    ("user_id : uuid → users (ON DELETE CASCADE)", "PK, FK"),
    ("education_level : text", "NULL"),
    ("field_of_study : text", "NULL"),
    ('"current_role" : text', "NULL"),
    ("career_goal : text", "NULL"),
    ("skills : jsonb", "NOT NULL"),
    ("interests : jsonb", "NOT NULL"),
    ("language_preference : text", "NULL"),
    ("metadata : jsonb", "NOT NULL"),
    ("updated_at : timestamptz", "NOT NULL"),
], C1, 110, W)

d.table("reqs", "user_requirements", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("req_type : text", "NOT NULL"),
    ("req_value : text", "NOT NULL"),
    ("priority : smallint — CHECK 1 ถึง 5", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C1, 420, W)

d.table("sessions", "auth_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("token_hash : text", "UNIQUE, NOT NULL"),
    ("user_agent : text", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("expires_at : timestamptz — CHECK > created_at", "NOT NULL"),
    ("revoked_at : timestamptz", "NULL"),
], C1, 640, W)

d.table("tokens", "auth_tokens", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("purpose : text — password_reset · email_verify", "NOT NULL"),
    ("token_hash : text", "UNIQUE, NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("expires_at : timestamptz — CHECK > created_at", "NOT NULL"),
    ("used_at : timestamptz", "NULL"),
], C1, 880, W)

# ── คอลัมน์ขวา ────────────────────────────────────────────────────────
d.table("chats", "chat_sessions", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("ended_at : timestamptz", "NULL"),
], C3, 110, W)

d.table("msgs", "chat_messages", [
    ("id : uuid", "PK"),
    ("session_id : uuid → chat_sessions (CASCADE)", "FK, NOT NULL"),
    ("role : text — user · assistant · system", "NOT NULL"),
    ("content : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C3, 290, W)

d.table("courses", "courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("provider : text", "NULL"),
    ("is_active : boolean", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ ยังมีคอลัมน์อื่นอีก", ""),
], C3, 500, W)

d.table("recos", "recommendations", [
    ("id : uuid", "PK"),
    ("user_id : uuid → users (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("course_id : uuid → courses (ON DELETE CASCADE)", "FK, NOT NULL"),
    ("session_id : uuid → chat_sessions (SET NULL)", "FK, NULL"),
    ("score : numeric", "NOT NULL"),
    ("rationale : text", "NULL"),
    ("retrieved_chunk_ids : uuid[]", "NOT NULL"),
    ("model_used : text", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C4, 740, W)

# ── เส้นความสัมพันธ์ — ตัวเลขมาจาก constraint จริง ────────────────────
# ฝั่ง users เป็น 1 เสมอเพราะ FK ชี้ไป users.id ซึ่งเป็น PK
# ฝั่งลูกเป็น 0..N เพราะไม่มี UNIQUE บน user_id ยกเว้น user_profiles ที่ user_id เป็น PK
d.link("users", "profiles", "มีโปรไฟล์   1 : 0..1", 520, 40, 60, 610, 411)
d.link("users", "reqs", "ระบุความต้องการ   1 : 0..N", 545, 100, 60, 610, 471)
d.link("users", "sessions", "มีเซสชัน   1 : 0..N", 570, 180, 70, 610, 551)
d.link("users", "tokens", "ขอโทเคน   1 : 0..N", 595, 260, 70, 610, 631)

d.link("users", "chats", "เปิดบทสนทนา   1 : 0..N", 1200, 40, 60, 1230, 411)
d.link("users", "recos", "ได้รับผลแนะนำ   1 : 0..N", 1230, 300, 60, 1230, 671)

d.vlink("chats", "msgs", "มีข้อความ   1 : 0..N", 1400, 70)
d.link("chats", "recos", "เกิดจากบทสนทนา   0..1 : 0..N", 1850, 100, 200, 1850, 420)
d.link("courses", "recos", "ถูกแนะนำ   1 : 0..N", 1820, 90, 150, 1820, 712)

# ── ภาคผนวก ───────────────────────────────────────────────────────────
d.table("bak", "migration_007_user_backup", [
    ("user_id : uuid → users (ON DELETE CASCADE)", "PK, FK"),
    ("is_admin : boolean", "NOT NULL"),
    ("captured_at : timestamptz", "NOT NULL"),
], C1, 1180, W)
d.note(C1, 1140, W, "", ["ภาคผนวก (Appendix)"])
d.note(C1, 1300, W, "", [
    "ตารางสำรองก่อนย้ายระบบสิทธิ์ เก็บค่า is_admin เดิมไว้ถอนกลับ",
])

# ── บันทึกการตรวจ ─────────────────────────────────────────────────────
d.note(620, 1140, 1700, "บันทึกการตรวจ — ตารางใดใช้งานจริง (ตรวจจากโค้ด)", [
    "ใช้งานปัจจุบัน   users · auth_sessions · auth_tokens · chat_sessions · chat_messages · courses",
    "ยังไม่ถูกเรียกจากหน้าเว็บ   user_profiles · user_requirements · recommendations — มีแต่ POST /recommend "
    "(ต้องมีโทเคน) ที่อ่านและเขียน",
    "       หน้าเว็บเรียก /api/recommend-major ซึ่งไปที่ services/program_match.py และไม่เขียนสามตารางนี้",
    "users ไม่ใช่ระบบสมาชิกสาธารณะ   เก็บบัญชีผู้ดูแลกับบัญชีกลางของหน้าเว็บหนึ่งบัญชีที่ระบบสร้างเอง",
    "       (services/web_compat.py บรรทัด 39-60) คำถามจากหน้าเว็บทุกคำถามใช้บัญชีกลางนี้",
    "       ทุกแถวใน chat_sessions และ chat_messages ที่มาจากหน้าเว็บจึงเป็นของบัญชีเดียวกัน ไม่ได้แยกตามคน",
])

d.save(os.path.join(HERE, "er.svg"))
print("เขียน", os.path.join(HERE, "er.svg"))
