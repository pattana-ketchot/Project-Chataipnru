-- 002: เผยแพร่ "รายวิชา" และ "วิชาบังคับก่อน" ต่อจาก 001
--
-- ทำไมต้องมี
-- ----------
-- 001 มี mko.subjects (ฝั่งสกัด) อยู่แล้ว แต่ยังไม่มีฝั่ง "เผยแพร่" คู่กัน
-- ระบบตอบคำถามอ่านจาก mko.v_live_* ของการเผยแพร่ครั้งล่าสุดเท่านั้น (ดู
-- services/curriculum_facts.py) คำถามรายวิชาจึงตอบจากฐานไม่ได้เลย ต้องไปค้นเอกสาร
-- ด้วยโมเดล — วัดเมื่อ 14 ต.ค. 2569: "วิชา 4121202 ชื่อว่าอะไร" และ
-- "วิชาระบบฐานข้อมูลมีวิชาบังคับก่อนไหม" ตอบว่าไม่พบข้อมูล ทั้งที่ cs66.pdf มีครบ
--
-- โครงเลียนแบบ mko.published_values / mko.published_list_items ทุกจุด:
-- เก็บหลักฐาน (ไฟล์ หน้า ข้อความ) และผู้ตรวจไว้ในแถวที่เผยแพร่ เพื่อให้คำตอบ
-- อ้างที่มาได้โดยไม่ต้องย้อนไปตารางฝั่งสกัด
--
-- ไม่แก้ไขหรือลบของเดิมเลย: CREATE TABLE IF NOT EXISTS และ CREATE OR REPLACE VIEW
-- เท่านั้น ย้อนกลับได้ด้วยการ DROP สองตารางกับสองวิวนี้

BEGIN;

CREATE TABLE IF NOT EXISTS mko.published_subjects (
    publication_id   UUID NOT NULL REFERENCES mko.publications(id) ON DELETE CASCADE,
    course_id        UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    code             TEXT NOT NULL,          -- ข้อความ เพราะรหัสขึ้นต้นด้วย 0 ได้
    name_th          TEXT,
    name_en          TEXT,
    credits          SMALLINT CHECK (credits BETWEEN 0 AND 60),
    hours_pattern    TEXT,                   -- เช่น 3(2-2-5) หรือ 5(450)
    -- required = บังคับ/แกน/เฉพาะด้าน · elective = กลุ่มวิชาเลือก/เลือกเสรี
    -- choose_group = เลือกจากกลุ่มให้ครบหน่วยกิตขั้นต่ำ (ฝึกประสบการณ์/สหกิจศึกษา)
    --
    -- ที่ต้องมีค่าที่สาม: cs66.pdf เขียนกลุ่ม 2.4 ว่า "ไม่น้อยกว่า 7 หน่วยกิต" แล้ว
    -- ในคำอธิบายรายวิชาเขียนว่า "เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า 5 หน่วยกิต"
    -- การยัดให้เป็นบังคับหรือเลือกเสรีทำให้คำตอบผิดทั้งสองทาง
    requirement      TEXT NOT NULL CHECK (requirement IN ('required', 'elective', 'choose_group')),
    section          TEXT,                   -- หมวดวิชาศึกษาทั่วไป / หมวดวิชาเฉพาะ
    category_path    TEXT[],                 -- กลุ่มวิชาตามลำดับชั้นในเล่ม
    document_id      UUID REFERENCES course_documents(id) ON DELETE SET NULL,
    source_filename  TEXT NOT NULL,
    page_start       INTEGER NOT NULL CHECK (page_start >= 1),
    page_end         INTEGER NOT NULL CHECK (page_end >= 1),
    quote            TEXT NOT NULL CHECK (length(btrim(quote)) > 0),
    reviewed_by      TEXT NOT NULL,
    CHECK (page_end >= page_start),
    PRIMARY KEY (publication_id, course_id, code)
);

-- หลักฐาน "ต่อวิชา" ว่าวิชานี้ถูกตรวจเรื่องวิชาบังคับก่อนแล้ว
--
-- เลขหน้าคำอธิบายรายวิชาของวิชานั้นเองที่ผู้ตรวจอ่าน · NULL = ยังไม่ได้ตรวจวิชานี้
--
-- ทำไมต้องมีคอลัมน์นี้: รอบแรกโมดูลตอบคำถามใช้ "จำนวนแถววิชาบังคับก่อนของหลักสูตรนี้
-- มากกว่า 0" เป็นหลักฐานว่าอ่านเอกสารครบ แล้วตอบว่า "เอกสารไม่ได้ระบุวิชาบังคับก่อน
-- ของวิชานี้" — นั่นคือการอนุมานความครบของวิชานี้จากแถวของวิชาอื่น ซึ่งไม่ใช่หลักฐาน
--
-- วัดจริงกับ cs66.pdf เมื่อ 14 ต.ค. 2569: จาก 82 รายวิชา มีคำอธิบายในเล่มเพียง 49 วิชา
-- (33 วิชาศึกษาทั่วไปไม่มีคำอธิบายในเล่มนี้ และ 4124509 สารสนเทศควอนตัม ปรากฏเฉพาะ
-- ในหน้ารายการ) · ตรรกะเดิมจะตอบ "เอกสารไม่ได้ระบุ" ให้ทั้ง 33 วิชานั้นโดยไม่มีใครอ่าน
--
-- ใช้ ALTER แบบ IF NOT EXISTS เพื่อให้รันซ้ำได้บนฐานที่เคยรัน 002 รุ่นก่อนไปแล้ว
ALTER TABLE mko.published_subjects
    ADD COLUMN IF NOT EXISTS prereq_checked_page INTEGER CHECK (prereq_checked_page >= 1);

CREATE INDEX IF NOT EXISTS idx_published_subjects_lookup
    ON mko.published_subjects (course_id, code);

CREATE TABLE IF NOT EXISTS mko.published_subject_prerequisites (
    publication_id     UUID NOT NULL REFERENCES mko.publications(id) ON DELETE CASCADE,
    course_id          UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    subject_code       TEXT NOT NULL,
    prerequisite_code  TEXT NOT NULL,
    document_id        UUID REFERENCES course_documents(id) ON DELETE SET NULL,
    source_filename    TEXT NOT NULL,
    page_start         INTEGER NOT NULL CHECK (page_start >= 1),
    page_end           INTEGER NOT NULL CHECK (page_end >= 1),
    quote              TEXT NOT NULL CHECK (length(btrim(quote)) > 0),
    reviewed_by        TEXT NOT NULL,
    CHECK (subject_code <> prerequisite_code),
    PRIMARY KEY (publication_id, course_id, subject_code, prerequisite_code)
);

-- วิวอ่านของการเผยแพร่ครั้งล่าสุด — รูปแบบเดียวกับ mko.v_live_values
CREATE OR REPLACE VIEW mko.v_live_subjects AS
SELECT s.publication_id,
       s.course_id,
       c.title AS course_title,
       s.code,
       s.name_th,
       s.name_en,
       s.credits,
       s.hours_pattern,
       s.requirement,
       s.section,
       s.category_path,
       s.document_id,
       s.source_filename,
       s.page_start,
       s.page_end,
       s.quote,
       s.reviewed_by,
       -- ต่อท้ายรายการโดยเจตนา: CREATE OR REPLACE VIEW เพิ่มคอลัมน์ได้เฉพาะท้ายรายการ
       -- ถ้าแทรกกลางรายการ Postgres จะถือว่าเป็นการเปลี่ยนชื่อคอลัมน์แล้วปฏิเสธ
       s.prereq_checked_page
  FROM mko.published_subjects s
  JOIN mko.v_live_publication p ON p.id = s.publication_id
  JOIN courses c ON c.id = s.course_id
 WHERE c.is_active;

CREATE OR REPLACE VIEW mko.v_live_subject_prerequisites AS
SELECT r.publication_id,
       r.course_id,
       c.title AS course_title,
       r.subject_code,
       r.prerequisite_code,
       s.name_th AS prerequisite_name_th,
       r.document_id,
       r.source_filename,
       r.page_start,
       r.page_end,
       r.quote,
       r.reviewed_by
  FROM mko.published_subject_prerequisites r
  JOIN mko.v_live_publication p ON p.id = r.publication_id
  JOIN courses c ON c.id = r.course_id
  LEFT JOIN mko.published_subjects s
         ON s.publication_id = r.publication_id
        AND s.course_id = r.course_id
        AND s.code = r.prerequisite_code
 WHERE c.is_active;

-- สิทธิ์: ทำซ้ำรูปแบบของตารางเผยแพร่เดิมทุกประการ ไม่ขยายสิทธิ์ให้ใครเกินเดิม
--
--   ตาราง published_*  → advisor_ingest เขียนได้ (งานเผยแพร่)
--   วิว v_live_*        → advisor_api อ่านได้ (บทบาทที่แอปใช้) · advisor_ingest เขียนได้
--
-- พบจากการขึ้นขั้น C บน production เมื่อ 14 ต.ค. 2569: ถ้าขาดบล็อกนี้
-- ขั้นเผยแพร่จะล้มด้วย permission denied for table publications และที่ร้ายกว่าคือ
-- **แอปอ่านวิวรายวิชาไม่ได้** ด่านรายวิชาจะเงียบไปเฉย ๆ เพราะ subjects.py ดัก
-- ProgrammingError ไว้ ทั้งที่ข้อมูลเผยแพร่ครบแล้ว · ฐานทดสอบไม่เจอเพราะสิทธิ์ต่างกัน
GRANT SELECT, INSERT, UPDATE, DELETE ON mko.published_subjects              TO advisor_ingest;
GRANT SELECT, INSERT, UPDATE, DELETE ON mko.published_subject_prerequisites TO advisor_ingest;
GRANT SELECT, INSERT, UPDATE, DELETE ON mko.v_live_subjects                 TO advisor_ingest;
GRANT SELECT, INSERT, UPDATE, DELETE ON mko.v_live_subject_prerequisites    TO advisor_ingest;
GRANT SELECT ON mko.v_live_subjects              TO advisor_api;
GRANT SELECT ON mko.v_live_subject_prerequisites TO advisor_api;

INSERT INTO mko.schema_migrations (version, applied_at)
VALUES ('002_mko_subjects_published', now())
ON CONFLICT (version) DO NOTHING;

COMMIT;
