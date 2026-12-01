-- 013 — เก็บข้อความคำถามที่ระบบตอบพลาด
--
-- ทำไมต้องมี
-- ---------
-- ตัวนับคะแนนคำตอบ (008 + เหตุการณ์ feedback:*) บอกได้แค่ว่า "มีกี่ครั้งที่ไม่ช่วย"
-- ไม่ได้บอกว่า "คำถามไหน" ผู้ดูแลจึงไม่รู้ว่าต้องเติมเอกสารเรื่องอะไร
--
-- เก็บเฉพาะสองกรณี
--   thumbs_down — ผู้ใช้กดว่าคำตอบไม่ช่วย
--   not_found   — ระบบตอบเองว่าไม่พบข้อมูล
-- คำถามที่ตอบได้ปกติ **ไม่ถูกเก็บ**
--
-- สิ่งที่ตารางนี้ไม่เก็บโดยเจตนา
--   ไม่เก็บคำตอบ ไม่เก็บว่าใครถาม ไม่เก็บ IP ไม่เก็บ session
--   ข้อความยาวเกิน 500 ตัวอักษรถูกตัดก่อนบันทึก (ฝั่งแอป) และฐานข้อมูลกันซ้ำอีกชั้น
--
-- อายุข้อมูล 90 วัน — แอปลบแถวที่เก่ากว่านั้นทุกครั้งที่บันทึกแถวใหม่
-- จึงต้องให้สิทธิ์ DELETE กับ advisor_api เฉพาะตารางนี้

BEGIN;

CREATE TABLE IF NOT EXISTS public.missed_questions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    kind        TEXT NOT NULL CHECK (kind IN ('thumbs_down', 'not_found')),
    question    TEXT NOT NULL CHECK (char_length(question) BETWEEN 1 AND 500)
);

CREATE INDEX IF NOT EXISTS missed_questions_recent
    ON public.missed_questions (created_at DESC);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        GRANT SELECT, INSERT, DELETE ON public.missed_questions TO advisor_api;
    END IF;
END;
$$;

INSERT INTO mko.schema_migrations (version) VALUES ('013_missed_questions')
    ON CONFLICT (version) DO NOTHING;

COMMIT;
