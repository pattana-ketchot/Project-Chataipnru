-- ย้อน 013 — ลบตารางคำถามที่ระบบตอบพลาด (ข้อมูลในตารางหายถาวร)

BEGIN;

DROP TABLE IF EXISTS public.missed_questions;

DELETE FROM mko.schema_migrations WHERE version = '013_missed_questions';

COMMIT;
