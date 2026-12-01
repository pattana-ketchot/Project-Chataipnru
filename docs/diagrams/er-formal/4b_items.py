"""ER ภาพที่ 4ข — รายการ หมวดหน่วยกิต รายวิชา และผลลัพธ์การเรียนรู้ (schema mko)

หลักฐาน db/migrations/001_mko_structured.sql
ข้อสังเกตจาก constraint
  list_items · credit_groups · learning_outcomes มี evidence_id เป็น NOT NULL
  ฝั่ง evidence จึงเป็น "หนึ่งเดียว"
  subjects มี listing_evidence_id และ description_evidence_id ที่ไม่มี NOT NULL
  ทั้งคู่ แต่มี CHECK บังคับว่าต้องมีอย่างน้อยหนึ่งช่อง
  subjects.credit_group_id เป็น SET NULL จึงเป็น "ไม่มีหรือมีหนึ่ง"
  credit_groups และ learning_outcomes มี parent_id อ้างตัวเอง เขียนไว้ในแถว
  ของตารางแทนการลากเส้นวน
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_er import ER  # noqa: E402

W = 700
C1, C2, C3 = 70, 1060, 2050

d = ER("แผนภาพความสัมพันธ์ของข้อมูล 4ข — รายการ หมวดหน่วยกิต รายวิชา "
       "และผลลัพธ์การเรียนรู้ (schema mko)", 2880, 1620,
       sub="ER Diagram 4b — List Items, Credit Groups, Subjects and "
           "Learning Outcomes", k=1.15)

d.table("curricula", "mko.curricula", [
    ("id : uuid", "PK"),
    ("course_id : uuid → courses", "FK, UNIQUE"),
    ("— ตารางอ้างอิงย่อ · ภาพที่ 3", ""),
], C1, 250, W)

d.table("runs", "mko.extraction_runs", [
    ("id : uuid", "PK"),
    ("document_id : uuid → course_documents", "FK, NOT NULL"),
    ("— ตารางอ้างอิงย่อ · ภาพที่ 3", ""),
], C1, 500, W)

d.table("docs", "public.course_documents", [
    ("id : uuid", "PK"),
    ("original_filename : text", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · ภาพที่ 2", ""),
], C1, 750, W)

d.table("evidence", "mko.evidence", [
    ("id : uuid", "PK"),
    ("quote : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("— ตารางอ้างอิงย่อ · ภาพที่ 3", ""),
], C1, 1000, W)

d.table("li", "mko.list_items", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula · CASCADE", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("document_id : uuid → course_documents · CASCADE", "FK, NOT NULL"),
    ("item_type : text — philosophy · objective · career", "NOT NULL"),
    ("seq : smallint — UNIQUE(run_id, item_type, seq)", "NOT NULL"),
    ("text : text — CHECK ไม่ว่าง", "NOT NULL"),
    ("status : text — candidate · verified · rejected", "NOT NULL"),
    ("reason : text", "NULL"),
    ("evidence_id : uuid → evidence", "FK, NOT NULL"),
    ("reviewed_by : text", "NULL"),
    ("reviewed_at : timestamptz", "NULL"),
    ("created_at : timestamptz", "NOT NULL"),
], C2, 250, W)

d.table("cg", "mko.credit_groups", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula · CASCADE", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("parent_id : uuid → credit_groups · CASCADE", "FK, NULL"),
    ("seq : smallint", "NOT NULL"),
    ("name_th : text", "NOT NULL"),
    ("min_credits : smallint", "NULL"),
    ("status : text — candidate · verified · rejected", "NOT NULL"),
    ("reason : text", "NULL"),
    ("evidence_id : uuid → evidence", "FK, NOT NULL"),
    ("reviewed_by : text", "NULL"),
    ("reviewed_at : timestamptz", "NULL"),
], C2, 820, W)

d.table("subj", "mko.subjects", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula · CASCADE", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("code : text — UNIQUE(run_id, code)", "NOT NULL"),
    ("name_th : text", "NULL"),
    ("name_en : text", "NULL"),
    ("credits : smallint", "NULL"),
    ("hours_pattern : text", "NULL"),
    ("lecture_hours : smallint", "NULL"),
    ("practice_hours : smallint", "NULL"),
    ("self_study_hours : smallint", "NULL"),
    ("credit_group_id : uuid → credit_groups · SET NULL", "FK, NULL"),
    ("description_th : text", "NULL"),
    ("description_en : text", "NULL"),
    ("status : text — candidate · verified · rejected", "NOT NULL"),
    ("reason : text", "NULL"),
    ("listing_evidence_id : uuid → evidence", "FK, NULL"),
    ("description_evidence_id : uuid → evidence", "FK, NULL"),
    ("reviewed_by : text", "NULL"),
    ("reviewed_at : timestamptz", "NULL"),
], C3, 250, W)

d.table("lo", "mko.learning_outcomes", [
    ("id : uuid", "PK"),
    ("curriculum_id : uuid → curricula · CASCADE", "FK, NOT NULL"),
    ("run_id : uuid → extraction_runs · CASCADE", "FK, NOT NULL"),
    ("framework : text — PLO · SubPLO · YLO · TQF_domain", "NOT NULL"),
    ("code : text", "NULL"),
    ("parent_id : uuid → learning_outcomes · CASCADE", "FK, NULL"),
    ("seq : smallint", "NOT NULL"),
    ("text : text", "NOT NULL"),
    ("status : text — candidate · verified · rejected", "NOT NULL"),
    ("reason : text", "NULL"),
    ("evidence_id : uuid → evidence", "FK, NOT NULL"),
    ("reviewed_by : text", "NULL"),
    ("reviewed_at : timestamptz", "NULL"),
], C3, 950, W)

# ── เส้นเข้าคอลัมน์กลาง ───────────────────────────────────────────────
d.link("curricula", "li", "มีรายการ", 890, 65, 80,
       lab_x=890, lab_y=306, ca="one", cb="zero_many")
d.link("runs", "li", "ได้จากรอบสกัด", 920, 65, 150,
       lab_x=890, lab_y=556, ca="one", cb="zero_many")
d.link("docs", "li", "มาจากเอกสาร", 950, 65, 220,
       lab_x=890, lab_y=806, ca="one", cb="zero_many")
d.link("evidence", "li", "อ้างหลักฐาน", 980, 65, 290,
       lab_x=890, lab_y=1056, ca="one", cb="zero_many")

d.link("curricula", "cg", "มีหมวดหน่วยกิต", 860, 100, 100,
       lab_x=860, lab_y=911, ca="one", cb="zero_many")
d.link("runs", "cg", "ได้จากรอบสกัด ", 830, 100, 170,
       lab_x=830, lab_y=981, ca="one", cb="zero_many")
d.link("evidence", "cg", "อ้างหลักฐาน ", 800, 100, 240,
       lab_x=800, lab_y=1051, ca="one", cb="zero_many")

# ── เส้นข้ามไปคอลัมน์ขวา — ใช้ช่องว่างด้านบนและด้านล่าง ────────────────
d.linkc("curricula", "subj", "มีรายวิชา", 880, 150, 1920, 65, 80,
        lab_x=1450, lab_y=141, ca="one", cb="zero_many")
d.linkc("runs", "subj", "ได้จากรอบสกัด  ", 910, 185, 1950, 65, 150,
        lab_x=1450, lab_y=176, ca="one", cb="zero_many")
d.linkc("evidence", "subj", "หลักฐานรายการวิชาและคำอธิบาย", 940, 220, 1980,
        65, 220, lab_x=1450, lab_y=211, ca="zero_one", cb="zero_many")
d.link("cg", "subj", "อยู่ในหมวด", 1900, 190, 420,
       lab_x=1900, lab_y=661, ca="zero_one", cb="zero_many")

d.linkc("curricula", "lo", "มีผลลัพธ์การเรียนรู้", 840, 1420, 1830, 100, 100,
        lab_x=1450, lab_y=1411, ca="one", cb="zero_many")
d.linkc("runs", "lo", "ได้จากรอบสกัด   ", 810, 1455, 1800, 100, 170,
        lab_x=1450, lab_y=1446, ca="one", cb="zero_many")
d.linkc("evidence", "lo", "อ้างหลักฐาน  ", 780, 1490, 1770, 100, 240,
        lab_x=1450, lab_y=1481, ca="one", cb="zero_many")

d.save(os.path.join(HERE, "er-4b-items.svg"))
print("เขียน er-4b-items.svg")
