-- ย้อน 015 — ถอนสิทธิ์อ่านที่อยู่ต้นทางของไฟล์เอกสารจาก advisor_api
--
-- ไม่มีข้อมูลหาย · หลังย้อน แชตยังตอบได้ แต่ลิงก์ต้นทางของไฟล์จะไม่ขึ้น และ log จะมี
-- "permission denied for table crawl_sources" ทุกคำถามที่อ้างเอกสาร เหมือนก่อนมี 015

BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        REVOKE SELECT (document_id, source_url, page_url) ON mko.crawl_sources FROM advisor_api;
    END IF;
END;
$$;

DELETE FROM mko.schema_migrations WHERE version = '015_crawl_sources_origin_grant';

COMMIT;
