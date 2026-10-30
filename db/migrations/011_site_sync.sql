-- 011 — คิวรอตรวจข้อมูลหลักสูตรจากเว็บคณะ · การผูกสาขา · ประวัติและการย้อนคืน
--
-- ขั้น B/C/H ตาม docs/SITE_SYNC_SURVEY_2569-10-30.md
-- รันบนฐานทดสอบก่อน (course_advisor_test) ยังไม่แตะ production
--
-- หลักสามข้อที่ตารางชุดนี้บังคับไว้ที่ระดับฐานข้อมูล ไม่ใช่แค่ระดับโค้ด
-- -------------------------------------------------------------------------
-- 1. "อ่านไม่เจอ" ห้ามกลายเป็นคำสั่งลบ
--    แถวที่ new_status = 'missing' อนุมัติไม่ได้เลย (CHECK ด้านล่าง) เพราะ missing แปลว่า
--    เราอ่านหน้าไม่เจอช่องนั้น ไม่ได้แปลว่าต้นทางลบข้อมูลทิ้ง · ส่วน 'empty' คือต้นทาง
--    เว้นว่างไว้จริง ซึ่งคนอนุมัติได้ถ้าตั้งใจ
--
-- 2. รันซ้ำด้วยข้อมูลเดิมต้องไม่เกิดคิวซ้ำ
--    unique index บน (source_program_id, field_key, change_hash) เฉพาะแถวที่ยัง pending
--    change_hash คิดจากค่าเดิมกับค่าใหม่ ถ้าข้อมูลไม่ขยับ hash เท่าเดิม แทรกซ้ำไม่ได้
--
-- 3. การผูกสาขาเป็นการตัดสินใจของคน
--    site_course_links ต้องมี confirmed_by เสมอ ระบบเติมเองไม่ได้ · รายการที่ระบบเสนอ
--    อยู่คนละที่ (ไฟล์รายงาน) ไม่ได้อยู่ในตารางนี้

BEGIN;

-- ── 1. การผูกหน้าเว็บคณะกับหลักสูตรในระบบ ────────────────────────────────
CREATE TABLE IF NOT EXISTS web.site_course_links (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- เลข id ของหน้า program_detail.php?id=N — กุญแจฝั่งต้นทาง
    source_program_id  TEXT NOT NULL CHECK (source_program_id ~ '^[0-9]+$'),
    site_course_id     UUID NOT NULL REFERENCES web.site_courses(id) ON DELETE CASCADE,

    -- ระดับที่คนยืนยัน เก็บไว้กันผูกข้ามระดับโดยไม่ตั้งใจ (โท-เอกเป็นคนละหน้า คนละหลักสูตร)
    level_th           TEXT,

    confirmed_by       TEXT NOT NULL CHECK (length(btrim(confirmed_by)) > 0),
    confirmed_at       TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    note               TEXT,

    -- เลิกผูกแล้วไม่ลบแถวทิ้ง เก็บไว้เป็นประวัติ
    unlinked_at        TIMESTAMPTZ,
    unlinked_by        TEXT
);

-- หน้าเว็บหนึ่งหน้าผูกได้กับหลักสูตรเดียว และกลับกัน — เฉพาะการผูกที่ยังใช้อยู่
CREATE UNIQUE INDEX IF NOT EXISTS site_course_links_source_active
    ON web.site_course_links (source_program_id) WHERE unlinked_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS site_course_links_course_active
    ON web.site_course_links (site_course_id) WHERE unlinked_at IS NULL;

-- ── 2. ฉบับรอตรวจ — ทีละช่อง ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS web.site_course_staging (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_program_id  TEXT NOT NULL,
    -- NULL = ยังไม่มีใครยืนยันการผูก ข้อมูลรอไว้ก่อน ไม่เดาให้
    site_course_id     UUID REFERENCES web.site_courses(id) ON DELETE CASCADE,

    -- ชื่อช่องแบบจุด เช่น 'title' · 'detail.faculty' — ตรงกับรูปร่างของ web.site_courses
    field_key          TEXT NOT NULL,

    new_status         TEXT NOT NULL CHECK (new_status IN ('found', 'empty', 'missing')),
    new_value          JSONB,
    -- ค่าที่เผยแพร่อยู่ ณ ตอนสร้างรายการ — ใช้ทั้งแสดงเทียบและตรวจความขัดแย้ง
    old_value          JSONB,
    -- "ไม่เคยมีช่องนี้" ไม่เท่ากับ "มีช่องแต่ค่าเป็น null"
    -- ทั้งสองอย่างอ่านออกมาเป็น NULL เหมือนกัน ถ้าไม่เก็บธงนี้ไว้ ตอนย้อนคืนจะแยกไม่ออกว่า
    -- ต้องลบคีย์ทิ้งหรือต้องเขียน null กลับไป แล้วจะเหลือคีย์ขยะไว้ในข้อมูลที่เผยแพร่
    old_absent         BOOLEAN NOT NULL DEFAULT false,
    old_value_hash     TEXT NOT NULL,
    change_hash        TEXT NOT NULL,

    source_url         TEXT NOT NULL,
    -- NULL = ข้อมูลนี้มาจากการอ่านไฟล์ที่เก็บไว้ ไม่ได้ออกไปโหลดจริงรอบนี้
    fetched_at         TIMESTAMPTZ,
    parsed_at          TIMESTAMPTZ NOT NULL,
    -- หลักฐานการดึง: โหมด (live/replay) · http_status ถ้ามี · sha256 ของ HTML ที่อ่าน
    evidence           JSONB NOT NULL DEFAULT '{}'::jsonb,

    status             TEXT NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending', 'approved', 'rejected', 'conflict', 'superseded')),
    decided_by         TEXT,
    decided_at         TIMESTAMPTZ,
    decision_note      TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    -- ข้อ 1 ของหัวเรื่อง: อ่านไม่เจอ ห้ามกลายเป็นคำสั่งลบ
    CONSTRAINT staging_missing_never_approved
        CHECK (NOT (status = 'approved' AND new_status = 'missing')),
    -- อนุมัติแล้วต้องรู้ว่าใครอนุมัติ
    CONSTRAINT staging_decided_has_actor
        CHECK (status IN ('pending', 'conflict') OR decided_by IS NOT NULL)
);

-- ข้อ 2 ของหัวเรื่อง: รันซ้ำด้วยข้อมูลเดิมแทรกไม่ได้
CREATE UNIQUE INDEX IF NOT EXISTS site_course_staging_pending_unique
    ON web.site_course_staging (source_program_id, field_key, change_hash)
    WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS site_course_staging_pending
    ON web.site_course_staging (status, created_at DESC);

-- ── 3. ประวัติและการย้อนคืน ──────────────────────────────────────────────
-- ต้องมีตารางนี้ "ก่อน" เปิดปุ่มอนุมัติ เพราะการอนุมัติคือจังหวะแรกที่เขียนทับของจริง
CREATE TABLE IF NOT EXISTS web.site_course_history (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_course_id   UUID NOT NULL REFERENCES web.site_courses(id) ON DELETE CASCADE,
    field_key        TEXT NOT NULL,
    before_value     JSONB,
    after_value      JSONB,
    -- ธงเดียวกับในคิว — ย้อนคืนต้องรู้ว่าเดิม "ไม่มีช่องนี้" หรือ "มีช่องแต่เป็น null"
    before_absent    BOOLEAN NOT NULL DEFAULT false,
    after_absent     BOOLEAN NOT NULL DEFAULT false,
    staging_id       UUID REFERENCES web.site_course_staging(id) ON DELETE SET NULL,
    action           TEXT NOT NULL CHECK (action IN ('approve', 'revert')),
    actor            TEXT NOT NULL CHECK (length(btrim(actor)) > 0),
    acted_at         TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS site_course_history_course
    ON web.site_course_history (site_course_id, acted_at DESC);

-- เพิ่มช่องธง "เดิมไม่มีช่องนี้" ให้ตารางที่สร้างไว้ก่อนหน้า (ไฟล์นี้รันซ้ำได้)
ALTER TABLE web.site_course_staging ADD COLUMN IF NOT EXISTS old_absent BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE web.site_course_history ADD COLUMN IF NOT EXISTS before_absent BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE web.site_course_history ADD COLUMN IF NOT EXISTS after_absent BOOLEAN NOT NULL DEFAULT false;

-- ประวัติต้องแก้ไม่ได้ ไม่งั้นมันไม่ใช่ประวัติ
-- การย้อนคืนคือการ "เพิ่มแถวใหม่" ที่บอกว่าย้อนอะไร ไม่ใช่การไปแก้แถวเดิม
CREATE OR REPLACE FUNCTION web.site_course_history_append_only()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '%.% แก้หรือลบไม่ได้ — เพิ่มแถวใหม่แทน', TG_TABLE_SCHEMA, TG_TABLE_NAME;
END $$;

DROP TRIGGER IF EXISTS site_course_history_no_update ON web.site_course_history;
CREATE TRIGGER site_course_history_no_update
    BEFORE UPDATE OR DELETE ON web.site_course_history
    FOR EACH ROW EXECUTE FUNCTION web.site_course_history_append_only();

-- ── สิทธิ์ ───────────────────────────────────────────────────────────────
-- advisor_api เป็น role ที่แก้ web.site_courses อยู่แล้ว (หน้าแอดมินเดิม) การอนุมัติ
-- ก็คือการแก้ตารางเดียวกันพร้อมบันทึกประวัติ จึงอยู่ใต้ role เดิม ไม่ต้องมี role ใหม่
-- ไม่ให้สิทธิ์ DELETE ที่ไหนเลย — คิวและประวัติเป็นของที่เพิ่มอย่างเดียว
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        GRANT SELECT, INSERT, UPDATE ON web.site_course_links,
              web.site_course_staging TO advisor_api;
        -- ประวัติเพิ่มได้อย่างเดียว ไม่ให้สิทธิ์ UPDATE ตั้งแต่แรก (มี trigger กันอีกชั้น)
        GRANT SELECT, INSERT ON web.site_course_history TO advisor_api;
        REVOKE UPDATE, DELETE ON web.site_course_history FROM advisor_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_ingest') THEN
        -- worker อ่านได้อย่างเดียว ไม่มีสิทธิ์ตัดสินใจแทนคน
        GRANT SELECT ON web.site_course_links, web.site_course_staging,
              web.site_course_history TO advisor_ingest;
    END IF;
END $$;

COMMIT;
