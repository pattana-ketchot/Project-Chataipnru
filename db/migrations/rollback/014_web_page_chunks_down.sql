-- ย้อน 014 — ลบตารางชิ้นข้อความของหน้าเว็บคณะ
--
-- ข้อมูลในตารางสร้างใหม่ได้จาก web.external_news (กดดึงข่าวอีกครั้ง) จึงไม่มีอะไรหายถาวร
-- ตั้ง WEB_SOURCES=off ก่อนย้อน · ถ้ายังเปิดอยู่ แชตจะค้นตารางนี้ไม่เจอแล้วทำงานต่อแบบเดิม

BEGIN;

DROP TABLE IF EXISTS web.page_chunks;

DELETE FROM mko.schema_migrations WHERE version = '014_web_page_chunks';

COMMIT;
