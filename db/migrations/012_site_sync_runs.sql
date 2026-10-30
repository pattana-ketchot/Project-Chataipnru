-- 012 — บันทึกผลการตรวจข้อมูลจากเว็บคณะแต่ละรอบ
--
-- ทำไมต้องเก็บลงตาราง ทั้งที่มี log อยู่แล้ว
-- ----------------------------------------
-- log ของ cron อยู่บนเครื่องเซิร์ฟเวอร์ คนที่ตรวจข้อมูลคือผู้ดูแลที่ใช้หน้าเว็บ ซึ่งเปิด
-- log ไม่ได้ · คำเตือนสำคัญอย่าง "สาขาที่ผูกไว้หายจากหน้ารายการ" หรือ "หน้านี้อ่านไม่สำเร็จ"
-- จึงต้องย้อนดูได้จากหน้าแอดมิน ไม่ใช่เห็นแวบเดียวตอนกดปุ่มแล้วหายไป
--
-- ตารางนี้เป็นของที่ "เพิ่มอย่างเดียว" เหมือนคิวและประวัติ

BEGIN;

CREATE TABLE IF NOT EXISTS web.site_sync_runs (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    finished_at   TIMESTAMPTZ,
    -- 'cron' | 'cron(dry-run)' | อีเมลของผู้ดูแลที่กดปุ่ม
    ran_by        TEXT NOT NULL,
    ok            BOOLEAN NOT NULL,
    -- เหตุผลเมื่อไม่สำเร็จ เช่น เว็บคณะล่ม หรือมีอีกรอบทำงานอยู่
    reason        TEXT,
    pages_ok      INT NOT NULL DEFAULT 0,
    pages_failed  INT NOT NULL DEFAULT 0,
    inserted      INT NOT NULL DEFAULT 0,
    skipped       INT NOT NULL DEFAULT 0,
    -- รายละเอียดของหน้าที่อ่านไม่สำเร็จ และสาขาที่หายจากหน้ารายการ
    details       JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS site_sync_runs_recent
    ON web.site_sync_runs (started_at DESC);

-- ใช้ trigger function ตัวเดียวกับตารางประวัติ (ข้อความบอกชื่อตารางเองจาก TG_TABLE_NAME)
CREATE OR REPLACE FUNCTION web.site_course_history_append_only()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '%.% แก้หรือลบไม่ได้ — เพิ่มแถวใหม่แทน', TG_TABLE_SCHEMA, TG_TABLE_NAME;
END $$;

-- แก้ไม่ได้เหมือนตารางประวัติ — รายงานที่แก้ได้ย้อนหลังก็เชื่อถือไม่ได้
DROP TRIGGER IF EXISTS site_sync_runs_no_update ON web.site_sync_runs;
CREATE TRIGGER site_sync_runs_no_update
    BEFORE UPDATE OR DELETE ON web.site_sync_runs
    FOR EACH ROW EXECUTE FUNCTION web.site_course_history_append_only();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        GRANT SELECT, INSERT ON web.site_sync_runs TO advisor_api;
        REVOKE UPDATE, DELETE ON web.site_sync_runs FROM advisor_api;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_ingest') THEN
        GRANT SELECT ON web.site_sync_runs TO advisor_ingest;
    END IF;
END $$;

COMMIT;
