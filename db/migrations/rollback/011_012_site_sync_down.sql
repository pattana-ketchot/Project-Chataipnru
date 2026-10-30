-- ย้อน migration 011 + 012 (site-sync) — ใช้เป็นทางเลือกสุดท้ายเท่านั้น
--
-- อ่านก่อนรัน
-- ---------
-- 011 และ 012 เป็น migration แบบ "เพิ่มอย่างเดียว" — สร้างตารางใหม่สี่ตารางใน schema
-- web ไม่ได้แก้โครงหรือข้อมูลของตารางที่มีอยู่เดิมเลย (web.site_courses ไม่ถูกแตะ)
-- ดังนั้น **การย้อน backend หรือหน้าเว็บไม่ต้องรันไฟล์นี้** · ตารางที่ค้างไว้ไม่มีใครอ่าน
-- ไม่มีใครเขียน และไม่กินพื้นที่มีนัย ทางที่ปลอดภัยกว่าคือปล่อยไว้เฉย ๆ
--
-- สิ่งที่จะหายถ้ารันไฟล์นี้
-- ----------------------
-- * web.site_course_history — ประวัติการอนุมัติและการย้อนคืนของผู้ดูแล
-- * web.site_course_links   — การผูกสาขาที่คนยืนยันไว้ (ต้องยืนยันใหม่ทั้งหมด)
-- * web.site_course_staging — คิวที่รอตรวจและรายการที่เคยปฏิเสธ (ของที่ปฏิเสธจะกลับมา
--                             เข้าคิวใหม่ในรอบถัดไป เพราะตัวกันคิวซ้ำอ่านจากตารางนี้)
-- * web.site_sync_runs      — ประวัติการตรวจ
--
-- ค่าที่ "เผยแพร่แล้ว" ไม่หาย เพราะอยู่ใน web.site_courses ซึ่งไฟล์นี้ไม่แตะ
-- แต่ประวัติว่าค่าไหนมาจากไหนและใครอนุมัติจะหายไป — ย้อนคืนค่าทีหลังจะทำไม่ได้อีก
--
-- ขั้นตอนที่ต้องทำก่อน (ห้ามข้าม)
-- -----------------------------
--   docker compose exec -T postgres pg_dump -U postgres -d course_advisor \
--       -t 'web.site_course_links' -t 'web.site_course_staging' \
--       -t 'web.site_course_history' -t 'web.site_sync_runs' \
--       > site_sync_tables_<วันเวลา>.sql
--
-- ตรวจว่าไฟล์ dump มีแถวจริงก่อนรันไฟล์นี้ (grep COPY แล้วนับบรรทัด) ไม่ใช่เชื่อว่า
-- คำสั่งผ่านแล้วแปลว่าได้ข้อมูลมา

BEGIN;

-- ลบตามลำดับ FK: history อ้าง staging และ site_courses · staging อ้าง site_courses
DROP TABLE IF EXISTS web.site_course_history;
DROP TABLE IF EXISTS web.site_sync_runs;
DROP TABLE IF EXISTS web.site_course_staging;
DROP TABLE IF EXISTS web.site_course_links;

-- trigger function ที่สองตารางใช้ร่วมกัน — ลบหลังตารางหมดแล้ว
DROP FUNCTION IF EXISTS web.site_course_history_append_only();

COMMIT;
