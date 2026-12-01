-- 014 — ชิ้นข้อความของหน้าเว็บคณะ (sci.pnru.ac.th) ที่แชตค้นได้
--
-- ทำไมต้องมี
-- ---------
-- แชตค้นได้เฉพาะ public.course_chunks ซึ่งบังคับ course_id และ document_id (เล่ม PDF)
-- ข่าวของคณะใน web.external_news จึงไม่เคยถูกค้น · ตารางนี้เก็บชิ้นข้อความ + embedding
-- ของหน้าเว็บแยกต่างหาก ไม่ยัดลง course_chunks และ **ไม่ ALTER ตารางเดิมใดเลย**
-- (ดู docs/WEBSITE_SOURCE_DESIGN_2569-11-30.md หัวข้อ 5–6 ทางเลือก (ข))
--
-- รุ่นนี้มีแหล่งเดียวคือข่าว SCI Connect (source_kind = 'sci_connect')
-- ตารางเป็น "สำเนาที่สร้างใหม่ได้" ของ web.external_news — ตัวเขียนคือ
-- backend/app/services/web_chunks.py::refresh ซึ่งรันใน backend ด้วย role advisor_api
-- จึงต้องให้ INSERT/UPDATE/DELETE กับ role นั้นเฉพาะตารางนี้
--
-- ขนาด vector ต้องเท่ากับ course_chunks.embedding (bge-m3 = 1024) เพราะคำถามหนึ่งข้อ
-- ถูกแปลงเป็นเวกเตอร์ครั้งเดียวแล้วใช้ค้นทั้งสองตาราง
--
-- ไม่มีดัชนี ivfflat โดยตั้งใจ — จำนวนแถวหลักสิบถึงหลักร้อย ไล่เทียบตรง ๆ เร็วและแม่นกว่า
--
-- รันซ้ำได้ · ย้อนด้วย rollback/014_web_page_chunks_down.sql

BEGIN;

CREATE TABLE IF NOT EXISTS web.page_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_kind     TEXT,
    -- URL ที่แสดงเป็นที่มา — อ่านจากแถวนี้ด้วยรหัสชิ้นเท่านั้น ไม่อ่านจากข้อความที่ AI เขียน
    source_url      TEXT        NOT NULL,
    page_title      TEXT        NOT NULL,
    -- วันที่ตามที่เว็บต้นทางแสดง (ดิบ) และค่าที่แปลงได้
    published_text  TEXT,
    published_at    TIMESTAMPTZ,
    -- ข้อความชุดนี้ถูกอ่านเข้ามาเมื่อไร (หน้าเว็บแก้ได้ภายหลัง)
    fetched_at      TIMESTAMPTZ NOT NULL,
    -- sha256 ของข้อความทั้งหน้า ใช้ดูว่าหน้าเปลี่ยนหรือไม่ (เท่าเดิม = ไม่ทำ embedding ซ้ำ)
    content_sha256  TEXT        NOT NULL,
    chunk_index     INT         NOT NULL,
    content         TEXT        NOT NULL,
    embedding       vector(1024) NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_url, chunk_index)
);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'advisor_api') THEN
        GRANT USAGE ON SCHEMA web TO advisor_api;
        GRANT SELECT, INSERT, UPDATE, DELETE ON web.page_chunks TO advisor_api;
    END IF;
END;
$$;

INSERT INTO mko.schema_migrations (version) VALUES ('014_web_page_chunks')
    ON CONFLICT (version) DO NOTHING;

COMMIT;
