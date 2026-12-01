"""ER ภาพที่ 2 — หลักสูตรและคลังเอกสาร

หลักฐาน
  db/schema.sql                        courses · course_documents · course_chunks
                                       chat_answer_cache
  db/migrations/001_mko_structured.sql mko.document_pages
ข้อสังเกตจาก constraint
  course_documents.uploaded_by ไม่มี NOT NULL ฝั่ง users จึงเป็น "ไม่มีหรือมีหนึ่ง"
  course_chunks มี UNIQUE (document_id, chunk_index) แต่ไม่ได้ unique ที่ document_id
  จึงยังเป็น "ไม่มีหรือมีหลาย"
  chat_answer_cache ไม่มี FK ไปตารางใดเลย จึงไม่มีเส้นเชื่อม
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 680
C1, C2, C3 = 70, 1030, 1990

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 2 — หลักสูตรและคลังเอกสาร",
       2880, 1620,
       sub="ER Diagram 2 — Programmes and Document Store", k=1.2)

d.table("courses", "public.courses", [
    ("id : uuid", "PK"),
    ("code : text", "UNIQUE, NULL"),
    ("title : text", "NOT NULL"),
    ("provider : text", "NULL"),
    ("summary : text", "NULL"),
    ("mode : text", "NULL"),
    ("duration_weeks : numeric", "NULL"),
    ("price : numeric", "NULL"),
    ("currency : text", "NULL"),
    ("tags : jsonb", "NOT NULL"),
    ("is_active : boolean", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("updated_at : timestamptz", "NOT NULL"),
], C1, 200, W)

d.table("users", "public.users", [
    ("id : uuid", "PK"),
    ("email : citext", "UNIQUE, NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 1", ""),
], C1, 760, W)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses · CASCADE", "FK, NOT NULL"),
    ("original_filename : text", "NOT NULL"),
    ("file_sha256 : text", "NOT NULL"),
    ("storage_path : text", "NOT NULL"),
    ("page_count : integer", "NULL"),
    ("extraction_status : text — pending · processing", "NOT NULL"),
    ("extraction_error : text", "NULL"),
    ("uploaded_by : uuid → users", "FK, NULL"),
    ("uploaded_at : timestamptz", "NOT NULL"),
], C2, 430, W)

d.table("chunks", "public.course_chunks", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses · CASCADE", "FK, NOT NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("chunk_index : integer", "NOT NULL"),
    ("page_number : integer", "NULL"),
    ("content : text", "NOT NULL"),
    ("token_count : integer", "NULL"),
    ("embedding : vector(1024)", "NOT NULL"),
    ("metadata : jsonb", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C3, 180, W)

d.table("pages", "mko.document_pages", [
    ("document_id : uuid → course_documents · CASCADE", "PK, FK"),
    ("page_number : integer — CHECK >= 1", "PK"),
    ("text_raw : text", "NOT NULL"),
    ("text_clean : text", "NOT NULL"),
    ("text_source : text — text_layer · ocr · plain_text", "NOT NULL"),
    ("is_toc : boolean", "NOT NULL"),
    ("encoding_suspect : boolean", "NOT NULL"),
    ("text_sha256 : text", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C3, 620, W)

d.table("cache", "public.chat_answer_cache", [
    ("question_key : text", "PK"),
    ("corpus_version : text", "NOT NULL"),
    ("status : text", "NOT NULL"),
    ("reply : text", "NOT NULL"),
    ("citations : jsonb", "NOT NULL"),
    ("hits : integer", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("last_used_at : timestamptz", "NOT NULL"),
], C3, 1080, W)

# ── เส้นความสัมพันธ์ ──────────────────────────────────────────────────
d.link("courses", "docs", "มีเอกสาร", 880, 230, 160,
       lab_x=890, lab_y=421, ca="one", cb="zero_many")
d.link("users", "docs", "อัปโหลดโดย", 950, 65, 290,
       lab_x=890, lab_y=816, ca="zero_one", cb="zero_many")
# เส้นนี้เดินเหนือ course_documents จึงไม่ทับกล่องใด
d.link("courses", "chunks", "มีชิ้นข้อความ", 1250, 60, 80,
       lab_x=1400, lab_y=251, ca="one", cb="zero_many")
d.link("docs", "chunks", "ถูกตัดเป็นชิ้น", 1850, 100, 240,
       lab_x=1850, lab_y=521, ca="one", cb="zero_many")
d.link("docs", "pages", "มีหน้าเอกสาร", 1900, 230, 150,
       lab_x=1850, lab_y=651, ca="one", cb="zero_many")

d.note(C3, 1370, W, "", [
    "ไม่มี FK ไปตารางใด — เก็บคำตอบที่เคยตอบไว้ใช้ซ้ำ",
], lh=26)

d.save(os.path.join(HERE, "er-2-documents.svg"))
print("เขียน er-2-documents.svg")
