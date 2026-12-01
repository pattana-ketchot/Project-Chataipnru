#!/bin/bash
# ย้อนกลับ migration 002 — ลบเฉพาะสองตารางและสองวิวที่ 002 สร้าง
# ไม่กระทบตารางหรือวิวเดิมใด ๆ · โค้ดทนกับการไม่มีวิวนี้อยู่แล้ว
set -euo pipefail
# ต้องมี `-i` ไม่งั้นคอนเทนเนอร์ไม่ได้ stdin — SQL ที่ส่งทาง heredoc จะหายทั้งก้อน
# psql เจอ EOF แล้วออกด้วยสถานะ 0 — กลายเป็น "ย้อนสำเร็จ" ที่ไม่ได้ลบอะไรเลย
C=course-advisor-system-postgres-1
docker exec -i $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
DROP VIEW IF EXISTS mko.v_live_subject_prerequisites;
DROP VIEW IF EXISTS mko.v_live_subjects;
DROP TABLE IF EXISTS mko.published_subject_prerequisites;
DROP TABLE IF EXISTS mko.published_subjects;
DELETE FROM mko.schema_migrations WHERE version = '002_mko_subjects_published';
COMMIT;
SQL
echo "ย้อนกลับแล้ว — ด่านรายวิชาจะเงียบสนิทและระบบตอบเหมือนก่อน migration"
