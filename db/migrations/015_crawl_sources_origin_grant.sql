-- 015 — ให้ backend อ่านที่อยู่ต้นทางของไฟล์เอกสารจาก mko.crawl_sources
--
-- ทำไมต้องมี
-- ---------
-- backend/app/api/routes/web_compat.py::_document_origins อ่าน
--     SELECT document_id, source_url, page_url FROM mko.crawl_sources
-- เพื่อแนบลิงก์ "ไฟล์นี้เผยแพร่ที่ไหน" ไปกับที่มาของคำตอบ แต่ 004 ให้ advisor_api อ่านได้แค่
-- (id, file_sha256, staging_path, status) คำสั่งนี้จึงถูกปฏิเสธทุกครั้ง
-- ("permission denied for table crawl_sources") ฟังก์ชันจับข้อผิดพลาดแล้วคืนค่าว่าง
-- แชตจึงยังตอบได้ แต่ลิงก์ต้นทางไม่เคยขึ้น และ log มี traceback ทุกคำถามที่อ้างเอกสาร
--
-- ให้เพิ่มเฉพาะสามคอลัมน์ที่คำสั่งนั้นใช้ ทั้งสามเป็น URL สาธารณะของเว็บคณะกับรหัสเอกสาร
-- คอลัมน์ภายใน (approved_by, last_error, http_etag ฯลฯ) ยังอ่านไม่ได้เหมือนเดิม
-- ไม่ให้สิทธิ์เขียนเพิ่ม
--
-- รันซ้ำได้ · ย้อนด้วย rollback/015_crawl_sources_origin_grant_down.sql
BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        GRANT SELECT (document_id, source_url, page_url) ON mko.crawl_sources TO advisor_api;
    END IF;
END;
$$;

INSERT INTO mko.schema_migrations (version) VALUES ('015_crawl_sources_origin_grant')
    ON CONFLICT (version) DO NOTHING;

COMMIT;
