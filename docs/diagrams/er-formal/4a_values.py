"""ER ภาพที่ 4ก — ค่าที่สกัดได้รายฟิลด์ (schema mko)

หลักฐาน db/migrations/001_mko_structured.sql
ข้อสังเกตจาก constraint
  field_values.evidence_id ไม่มี NOT NULL ฝั่ง evidence จึงเป็น "ไม่มีหรือมีหนึ่ง"
  แต่มี CHECK บังคับว่าต้องมีค่าเมื่อ status ไม่ใช่ not_found หรือ not_applicable
  field_value_evidence เป็นตารางเชื่อมหลายต่อหลาย PK ร่วมสองคอลัมน์
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 680
C1, C2, C3 = 70, 1030, 1990

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 4ก — ค่าที่สกัดได้รายฟิลด์ (schema mko)",
       2880, 1620,
       sub="ER Diagram 4a — Extracted Field Values", k=1.2)

d.table("curricula", "mko.curricula", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, UNIQUE"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 3", ""),
], C1, 200, W)

d.table("runs", "mko.extraction_runs", [
    ("id : uuid", "PK"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 3", ""),
], C1, 420, W)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("original_filename : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 2", ""),
], C1, 640, W)

d.table("evidence", "mko.evidence", [
    ("id : uuid", "PK"),
    ("quote : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · คอลัมน์ครบอยู่ในภาพที่ 3", ""),
], C1, 860, W)

d.table("fv", "mko.field_values", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula · CASCADE", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("field_key : text", "NOT NULL"),
    ("value_text : text", "NULL"),
    ("value_int : integer", "NULL"),
    ("status : text — candidate · needs_review · verified", "NOT NULL"),
    ("reason : text", "NULL"),
    ("confidence : numeric(4,3) — CHECK 0 ถึง 1", "NULL"),
    ("evidence_id : uuid → evidence", "FK, NULL"),
    ("reviewed_by : text — CHECK ต้องมีเมื่อ verified", "NULL"),
    ("reviewed_at : timestamptz", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C2, 250, W)

d.table("fve", "mko.field_value_evidence", [
    ("field_value_id : uuid → field_values · CASCADE", "PK, FK"),
    ("evidence_id : uuid → evidence · CASCADE", "PK, FK"),
], C3, 350, W)

# ── เส้นความสัมพันธ์ ──────────────────────────────────────────────────
d.link("curricula", "fv", "มีค่าที่สกัด", 880, 65, 80,
       lab_x=890, lab_y=256, ca="one", cb="zero_many")
d.link("runs", "fv", "ได้จากรอบสกัด", 910, 65, 160,
       lab_x=890, lab_y=476, ca="one", cb="zero_many")
d.link("docs", "fv", "มาจากเอกสาร", 940, 65, 240,
       lab_x=890, lab_y=696, ca="one", cb="zero_many")
d.link("evidence", "fv", "อ้างหลักฐานหลัก", 970, 65, 330,
       lab_x=890, lab_y=916, ca="zero_one", cb="zero_many")

d.link("fv", "fve", "มีหลักฐานเพิ่ม", 1850, 300, 40,
       lab_x=1850, lab_y=381, ca="one", cb="zero_many")
# เส้นนี้ข้ามคอลัมน์กลาง จึงลงมาเดินใต้ field_values
d.linkc("evidence", "fve", "ถูกอ้างโดย", 1000, 1150, 1900, 65, 70,
        lab_x=1450, lab_y=1141, ca="one", cb="zero_many")

d.note(C1, 1180, W + 400, "", [
    "ตารางอ้างอิงย่อสามตารางด้านบนแสดงเฉพาะคีย์ที่ใช้เชื่อม",
    "คอลัมน์ครบของแต่ละตารางอยู่ในภาพที่ระบุไว้ในแถวสุดท้ายของตารางนั้น",
], lh=26)

d.save(os.path.join(HERE, "er-4a-values.svg"))
print("เขียน er-4a-values.svg")
