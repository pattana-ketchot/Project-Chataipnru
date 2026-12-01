"""ER ภาพที่ 5 — การตรวจรับและเผยแพร่

หลักฐาน db/migrations/002_mko_review_publish.sql
ข้อสังเกตจาก constraint
  published_values มี PK ร่วม (publication_id, course_id, field_key)
  published_list_items มี PK ร่วม (publication_id, course_id, item_type, seq)
  ทั้งสองตารางจึงเป็น "ไม่มีหรือมีหลาย" เมื่อมองจาก publications และจาก courses
  shadow_answers.publication_id ไม่มี NOT NULL และเป็น SET NULL
  ฝั่ง publications จึงเป็น "ไม่มีหรือมีหนึ่ง"
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 680
C1, C2, C3 = 70, 1030, 1990

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 5 — การตรวจรับและเผยแพร่ (schema mko)",
       2880, 1620,
       sub="ER Diagram 5 — Review and Publication", k=1.2)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("original_filename : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 200, W)

d.table("courses", "public.courses", [
    ("id : uuid", "PK"),
    ("title : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 430, W)

d.table("pubs", "mko.publications", [
    ("id : uuid", "PK"),
    ("published_at : timestamptz", "NOT NULL"),
    ("published_by : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("policy : text — verified_any · verified_human_only", "NOT NULL"),
    ("parser_version : text", "NOT NULL"),
    ("summary : jsonb", "NOT NULL"),
], C1, 700, W)

d.table("reviews", "mko.review_decisions", [
    ("id : uuid", "PK"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("document_sha256 : text", "NOT NULL"),
    ("field_key : text", "NOT NULL"),
    ("value_key : text", "NOT NULL"),
    ("shown_value : text", "NULL"),
    ("decision : text — verified · rejected", "NOT NULL"),
    ("reviewer : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("note : text", "NULL"),
    ("decided_at : timestamptz", "NOT NULL"),
    ("superseded_at : timestamptz", "NULL"),
], C2, 180, W)

d.table("shadow", "mko.shadow_answers", [
    ("id : uuid", "PK"),
    ("created_at : timestamptz", "NOT NULL"),
    ("mode : text — shadow · replay", "NOT NULL"),
    ("question : text", "NOT NULL"),
    ("interpreted_question : text", "NULL"),
    ("has_history : boolean", "NOT NULL"),
    ("intent_field : text", "NULL"),
    ("route : text — structured · rag", "NOT NULL"),
    ("route_reason : text", "NOT NULL"),
    ("course_ids : uuid[]", "NOT NULL"),
    ("structured_status : text — answered · no_data", "NOT NULL"),
    ("structured_answer : text", "NULL"),
    ("facts : jsonb", "NOT NULL"),
    ("publication_id : uuid → publications · SET NULL", "FK, NULL"),
    ("served_status : text", "NULL"),
    ("served_reply : text", "NULL"),
    ("comparison : text — agree · partial · disagree", "NOT NULL"),
    ("comparison_detail : jsonb", "NOT NULL"),
    ("latency_ms : integer", "NULL"),
], C2, 800, W)

d.table("pvalues", "mko.published_values", [
    ("publication_id : uuid → publications · CASCADE", "PK, FK"),
    ("course_id : uuid → courses · CASCADE", "PK, FK"),
    ("field_key : text", "PK"),
    ("value_text : text", "NULL"),
    ("value_int : integer", "NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("source_filename : text", "NOT NULL"),
    ("page_start : integer", "NOT NULL"),
    ("page_end : integer — CHECK >= page_start", "NOT NULL"),
    ("quote : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("reviewed_by : text", "NOT NULL"),
], C3, 150, W)

d.table("plists", "mko.published_list_items", [
    ("publication_id : uuid → publications · CASCADE", "PK, FK"),
    ("course_id : uuid → courses · CASCADE", "PK, FK"),
    ("item_type : text — objective · career · admission", "PK"),
    ("seq : smallint — CHECK >= 1", "PK"),
    ("text : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("source_filename : text", "NOT NULL"),
    ("page_start : integer", "NOT NULL"),
    ("page_end : integer — CHECK >= page_start", "NOT NULL"),
    ("reviewed_by : text", "NOT NULL"),
], C3, 800, W)

# ── เส้นความสัมพันธ์ ──────────────────────────────────────────────────
# สองเส้นนี้ไปคอลัมน์กลาง เดินตรงได้
d.link("docs", "reviews", "ถูกตรวจรับ", 880, 65, 150,
       lab_x=890, lab_y=256, ca="one", cb="zero_many")
d.link("pubs", "shadow", "ตอบด้วยการเผยแพร่รุ่นนี้", 960, 120, 300,
       lab_x=890, lab_y=811, ca="zero_one", cb="zero_many")

# หกเส้นนี้ต้องข้ามคอลัมน์กลาง จึงลงมาเดินที่ช่องว่าง y 560-780
# ซึ่งอยู่ใต้ review_decisions และเหนือ shadow_answers
d.linkc("docs", "pvalues", "อ้างเอกสาร", 820, 575, 1760, 110, 280,
        lab_x=1300, lab_y=566, ca="one", cb="zero_many")
d.linkc("courses", "pvalues", "ค่าของหลักสูตร", 850, 615, 1790, 60, 200,
        lab_x=1300, lab_y=606, ca="one", cb="zero_many")
d.linkc("pubs", "pvalues", "เผยแพร่ค่า", 880, 655, 1820, 60, 120,
        lab_x=1300, lab_y=646, ca="one", cb="zero_many")
d.linkc("pubs", "plists", "เผยแพร่รายการ", 910, 695, 1850, 180, 120,
        lab_x=1300, lab_y=686, ca="one", cb="zero_many")
d.linkc("courses", "plists", "รายการของหลักสูตร", 940, 735, 1880, 100, 200,
        lab_x=1300, lab_y=726, ca="one", cb="zero_many")
d.linkc("docs", "plists", "อ้างเอกสาร ", 970, 775, 1910, 150, 280,
        lab_x=1300, lab_y=766, ca="one", cb="zero_many")

d.save(os.path.join(HERE, "er-5-publish.svg"))
print("เขียน er-5-publish.svg")
