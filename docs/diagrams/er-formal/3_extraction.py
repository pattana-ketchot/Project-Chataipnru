"""ER ภาพที่ 3 — การสกัดข้อมูลจากเอกสาร (schema mko)

หลักฐาน db/migrations/001_mko_structured.sql
ข้อสังเกตจาก constraint
  curricula.course_id เป็น NOT NULL UNIQUE หลักสูตรหนึ่งแถวจึงมีได้ไม่เกินหนึ่งชุด
  curricula.program_id และ primary_document_id ไม่มี NOT NULL ฝั่งแม่จึงเป็น
  "ไม่มีหรือมีหนึ่ง"
  evidence.section_id เป็น SET NULL จึงเป็น "ไม่มีหรือมีหนึ่ง" เช่นกัน
  evidence อ้าง document_pages ด้วยคีย์ร่วมสองชุด (document_id, page_start)
  และ (document_id, page_end) วาดรวมเป็นเส้นเดียวพร้อมคำกำกับ
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 680
C1, C2, C3 = 70, 1030, 1990

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 3 — การสกัดข้อมูลจากเอกสาร (schema mko)",
       2880, 1620,
       sub="ER Diagram 3 — Document Extraction", k=1.2)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("original_filename : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 200, W)

d.table("courses", "public.courses", [
    ("id : uuid", "PK"),
    ("title : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 400, W)

d.table("programs", "mko.programs", [
    ("id : uuid", "PK"),
    ("name_th : text", "NOT NULL"),
    ("name_en : text", "NULL"),
    ("degree_level : text — bachelor · master · doctoral", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C1, 600, W)

d.table("pages", "mko.document_pages", [
    ("document_id : uuid", "PK, FK"),
    ("page_number : integer", "PK"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 860, W)

d.table("runs", "mko.extraction_runs", [
    ("id : uuid", "PK"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("parser_version : text", "NOT NULL"),
    ("template_type : text — tqf2 · std2565 · brief", "NOT NULL"),
    ("status : text — running · done · failed", "NOT NULL"),
    ("summary : jsonb", "NOT NULL"),
    ("error : text", "NULL"),
    ("started_at : timestamptz", "NOT NULL"),
    ("finished_at : timestamptz", "NULL"),
], C2, 200, W)

d.table("sections", "mko.document_sections", [
    ("id : uuid", "PK"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("section_key : text", "NOT NULL"),
    ("heading_text : text", "NULL"),
    ("page_start : integer", "NOT NULL"),
    ("page_end : integer — CHECK >= page_start", "NOT NULL"),
    ("is_appendix : boolean", "NOT NULL"),
], C2, 900, W)

d.table("evidence", "mko.evidence", [
    ("id : uuid", "PK"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("document_id : uuid → document_pages · CASCADE", "FK, NOT NULL"),
    ("page_start : integer → document_pages", "FK, NOT NULL"),
    ("page_end : integer → document_pages", "FK, NOT NULL"),
    ("section_id : uuid → document_sections · SET NULL", "FK, NULL"),
    ("quote : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("method : text — regex · table_parser · llm_span", "NOT NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C2, 1240, W)

d.table("curricula", "mko.curricula", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses · CASCADE", "FK, UNIQUE"),
    ("program_id : uuid → programs", "FK, NULL"),
    ("edition_year_be : smallint — CHECK 2500-2700", "NULL"),
    ("revision_type : text — new · revised", "NULL"),
    ("template_type : text", "NULL"),
    ("primary_document_id : uuid → course_documents", "FK, NULL"),
    ("program_name_th : text", "NULL"),
    ("program_name_en : text", "NULL"),
    ("degree_name_th : text", "NULL"),
    ("degree_name_en : text", "NULL"),
    ("degree_abbr_th : text", "NULL"),
    ("degree_abbr_en : text", "NULL"),
    ("degree_level : text — bachelor · master · doctoral", "NULL"),
    ("total_credits : smallint — CHECK 1-400", "NULL"),
    ("study_years : numeric(3,1)", "NULL"),
    ("language : text", "NULL"),
    ("status : text — draft · in_review · published", "NOT NULL"),
    ("published_at : timestamptz", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
    ("updated_at : timestamptz", "NOT NULL"),
], C3, 300, W)

# ── เส้นความสัมพันธ์ ──────────────────────────────────────────────────
d.link("docs", "runs", "ถูกสกัดในรอบ", 880, 65, 150,
       lab_x=890, lab_y=256, ca="one", cb="zero_many")
d.link("docs", "sections", "หัวข้อของเอกสาร", 950, 80, 134,
       lab_x=890, lab_y=1025, ca="one", cb="zero_many")
d.link("pages", "evidence", "อ้างหน้าเริ่มและหน้าจบ", 900, 65, 230,
       lab_x=890, lab_y=1461, ca="one", cb="zero_many")

d.link("runs", "sections", "แบ่งเป็นหัวข้อ", 1850, 230, 200,
       lab_x=1850, lab_y=1091, ca="one", cb="zero_many")
d.link("runs", "evidence", "ได้หลักฐาน", 1790, 250, 150,
       lab_x=1790, lab_y=1381, ca="one", cb="zero_many")
d.link("sections", "evidence", "อยู่ในหัวข้อ", 1750, 200, 100,
       lab_x=1750, lab_y=1331, ca="zero_one", cb="zero_many")

# สามเส้นนี้ข้ามคอลัมน์กลาง เดินที่ช่องว่าง y 500-880
d.linkc("courses", "curricula", "มีข้อมูลหลักสูตร", 880, 560, 1930, 65, 300,
        lab_x=1400, lab_y=551, ca="one", cb="zero_one")
d.linkc("docs", "curricula", "เอกสารหลัก", 850, 620, 1900, 100, 560,
        lab_x=1400, lab_y=611, ca="zero_one", cb="zero_many")
d.linkc("programs", "curricula", "เป็นรุ่นของหลักสูตร", 910, 680, 1960, 92, 160,
        lab_x=1400, lab_y=671, ca="zero_one", cb="zero_many")

d.save(os.path.join(HERE, "er-3-extraction.svg"))
print("เขียน er-3-extraction.svg")
