# คำสั่ง SQL ที่ใช้จริงในโปรเจกต์ SCI Advisor

วิชา 4123204 Advanced Database · ตรวจจากฐานข้อมูล production เมื่อ 24 กันยายน 2569

ทุกคำสั่งในไฟล์นี้คัดมาจากไฟล์ดัมป์ของฐานข้อมูลจริง ไม่ได้พิมพ์ขึ้นเอง

---

## สรุปสิ่งที่ใช้

| หัวข้อในวิชา         | จำนวน                   |
| -------------------- | ----------------------- |
| Schema               | **2 (`public`, `mko`)** |
| Table                | **28**                  |
| View                 | **6**                   |
| Primary Key          | **28**                  |
| Foreign Key          | **53**                  |
| UNIQUE constraint    | **9**                   |
| CHECK constraint     | **46**                  |
| Index ที่ประกาศเอง   | **15**                  |
| Trigger              | **4**                   |
| Function ที่เขียนเอง | **2**                   |
| Extension            | **3 + plpgsql**         |

---

## 1. สร้างฐานข้อมูลและส่วนขยาย

### CREATE EXTENSION

`vector` คือ pgvector ใช้เก็บเวกเตอร์ · `citext` คือข้อความที่ไม่สนตัวพิมพ์เล็กใหญ่ · `pgcrypto` ใช้สร้าง UUID

```sql
CREATE EXTENSION IF NOT EXISTS citext WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
```

### CREATE SCHEMA

แยกข้อมูลที่สกัดจากเอกสารออกเป็น schema ของตัวเอง ไม่ปนกับตารางที่ระบบใช้งานประจำวัน

```sql
CREATE SCHEMA mko;
```

---

## 2. CREATE TABLE

แสดงสองตารางที่สำคัญที่สุด ที่เหลืออีก 26 ตารางอยู่ในไฟล์ดัมป์

### public.course_chunks

```sql
CREATE TABLE public.course_chunks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    document_id uuid NOT NULL,
    chunk_index integer NOT NULL,
    page_number integer,
    content text NOT NULL,
    token_count integer,
    embedding public.vector(1024) NOT NULL,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);
```

### public.course_documents

```sql
CREATE TABLE public.course_documents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    original_filename text NOT NULL,
    file_sha256 text NOT NULL,
    storage_path text NOT NULL,
    page_count integer,
    extraction_status text DEFAULT 'pending'::text NOT NULL,
    extraction_error text,
    uploaded_by uuid,
    uploaded_at timestamp with time zone DEFAULT now() NOT NULL
);
```

**ตารางทั้งหมด 28 ตาราง**

- `public` 10 ตาราง — chat_answer_cache · chat_messages · chat_sessions · course_chunks · course_documents · courses · recommendations · user_profiles · user_requirements · users
- `mko` 18 ตาราง — credit_groups · curricula · document_pages · document_sections · evidence · extraction_runs · field_value_evidence · field_values · learning_outcomes · list_items · programs · publications · published_list_items · published_values · review_decisions · schema_migrations · shadow_answers · subjects

---

## 3. ข้อบังคับความถูกต้อง (Constraints)

### PRIMARY KEY

```sql
    ADD CONSTRAINT credit_groups_pkey PRIMARY KEY (id);
    ADD CONSTRAINT curricula_pkey PRIMARY KEY (id);
    ADD CONSTRAINT document_pages_pkey PRIMARY KEY (document_id, page_number);
    ADD CONSTRAINT document_sections_pkey PRIMARY KEY (id);
    ADD CONSTRAINT evidence_pkey PRIMARY KEY (id);
    ADD CONSTRAINT extraction_runs_pkey PRIMARY KEY (id);
    ADD CONSTRAINT field_value_evidence_pkey PRIMARY KEY (field_value_id, evidence_id);
    ADD CONSTRAINT field_values_pkey PRIMARY KEY (id);
```

> แสดง 8 จากทั้งหมด 28 รายการ ดูครบในไฟล์ดัมป์

### FOREIGN KEY

ใช้ครบทั้งสามแบบของ `ON DELETE` ซึ่งเป็นจุดที่ตั้งใจออกแบบ

**CASCADE — ลบต้นทางแล้วลบตาม**

```sql
    ADD CONSTRAINT credit_groups_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;
    ADD CONSTRAINT credit_groups_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES mko.credit_groups(id) ON DELETE CASCADE;
    ADD CONSTRAINT credit_groups_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;
    ADD CONSTRAINT curricula_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;
    ADD CONSTRAINT document_pages_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;
    ADD CONSTRAINT document_sections_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;
```

**SET NULL — ลบต้นทางแล้วตั้งค่าเป็นว่าง เพื่อให้ข้อมูลปลายทางอยู่รอด**

```sql
    ADD CONSTRAINT evidence_section_id_fkey FOREIGN KEY (section_id) REFERENCES mko.document_sections(id) ON DELETE SET NULL;
    ADD CONSTRAINT shadow_answers_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE SET NULL;
    ADD CONSTRAINT subjects_credit_group_id_fkey FOREIGN KEY (credit_group_id) REFERENCES mko.credit_groups(id) ON DELETE SET NULL;
    ADD CONSTRAINT recommendations_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.chat_sessions(id) ON DELETE SET NULL;
```

**NO ACTION — ลบต้นทางไม่ได้ถ้ายังมีข้อมูลอ้างอิงอยู่ (ค่าเริ่มต้น)**

```sql
    ADD CONSTRAINT credit_groups_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);
    ADD CONSTRAINT curricula_primary_document_id_fkey FOREIGN KEY (primary_document_id) REFERENCES public.course_documents(id);
    ADD CONSTRAINT curricula_program_id_fkey FOREIGN KEY (program_id) REFERENCES mko.programs(id);
    ADD CONSTRAINT field_values_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);
```

### UNIQUE

สังเกตสองตัวที่เป็นคีย์คู่ ใช้กันข้อมูลซ้ำที่ระดับฐานข้อมูล ไม่ใช่ที่โค้ด

```sql
    ADD CONSTRAINT curricula_course_id_key UNIQUE (course_id);
    ADD CONSTRAINT curricula_program_id_edition_year_be_key UNIQUE (program_id, edition_year_be);
    ADD CONSTRAINT list_items_run_id_item_type_seq_key UNIQUE (run_id, item_type, seq);
    ADD CONSTRAINT programs_name_th_degree_level_key UNIQUE (name_th, degree_level);
    ADD CONSTRAINT subjects_run_id_code_key UNIQUE (run_id, code);
    ADD CONSTRAINT course_chunks_document_id_chunk_index_key UNIQUE (document_id, chunk_index);
    ADD CONSTRAINT course_documents_course_id_file_sha256_key UNIQUE (course_id, file_sha256);
    ADD CONSTRAINT courses_code_key UNIQUE (code);
    ADD CONSTRAINT users_email_key UNIQUE (email);
```

### CHECK

มี 46 ข้อ อยู่ในนิยามของตาราง ตัวอย่างที่น่าสนใจ

```sql
-- mko.credit_groups
CONSTRAINT credit_groups_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text])))
-- mko.curricula
CONSTRAINT curricula_degree_level_check CHECK ((degree_level = ANY (ARRAY['bachelor'::text, 'master'::text, 'doctoral'::text])))
-- mko.curricula
CONSTRAINT curricula_edition_year_be_check CHECK (((edition_year_be >= 2500) AND (edition_year_be <= 2700)))
-- mko.curricula
CONSTRAINT curricula_revision_type_check CHECK ((revision_type = ANY (ARRAY['new'::text, 'revised'::text])))
-- mko.curricula
CONSTRAINT curricula_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'in_review'::text, 'published'::text])))
-- mko.curricula
CONSTRAINT curricula_template_type_check CHECK ((template_type = ANY (ARRAY['tqf2'::text, 'std2565'::text, 'brief'::text, 'web_page'::text, 'unknown'::text])))
-- mko.curricula
CONSTRAINT curricula_total_credits_check CHECK (((total_credits >= 1) AND (total_credits <= 400)))
-- mko.document_pages
CONSTRAINT document_pages_page_number_check CHECK ((page_number >= 1))
```

---

## 4. Index

### CREATE INDEX

ตัวที่สำคัญที่สุดคือดัชนีเวกเตอร์แบบ **ivfflat** ซึ่งค้นแบบประมาณ เร็วกว่าไล่เทียบทุกแถว

```sql
CREATE INDEX idx_document_sections_run ON mko.document_sections USING btree (run_id, section_key);
CREATE INDEX idx_extraction_runs_document ON mko.extraction_runs USING btree (document_id, started_at DESC);
CREATE INDEX idx_field_values_lookup ON mko.field_values USING btree (curriculum_id, field_key, status);
CREATE INDEX idx_field_values_run ON mko.field_values USING btree (run_id);
CREATE INDEX idx_list_items_lookup ON mko.list_items USING btree (curriculum_id, item_type, status);
CREATE INDEX idx_shadow_answers_created ON mko.shadow_answers USING btree (created_at DESC);
CREATE UNIQUE INDEX uq_review_decisions_active ON mko.review_decisions USING btree (document_id, field_key, value_key) WHERE (superseded_at IS NULL);
CREATE INDEX idx_chat_answer_cache_version ON public.chat_answer_cache USING btree (corpus_version);
CREATE INDEX idx_chat_messages_session ON public.chat_messages USING btree (session_id);
CREATE INDEX idx_course_chunks_course ON public.course_chunks USING btree (course_id);
CREATE INDEX idx_course_chunks_embedding ON public.course_chunks USING ivfflat (embedding public.vector_cosine_ops) WITH (lists='100');
CREATE INDEX idx_courses_tags ON public.courses USING gin (tags);
CREATE INDEX idx_recommendations_user ON public.recommendations USING btree (user_id);
CREATE INDEX idx_user_requirements_type ON public.user_requirements USING btree (req_type);
CREATE INDEX idx_user_requirements_user ON public.user_requirements USING btree (user_id);
```

---

## 5. View

วิวใช้กรองให้เหลือเฉพาะข้อมูลที่ผ่านการตรวจทานแล้ว ระบบจะตอบจากวิวเหล่านี้เท่านั้น

```sql
CREATE VIEW mko.v_live_publication AS
 SELECT id,
    published_at,
    published_by,
    policy,
    parser_version
   FROM mko.publications
  ORDER BY published_at DESC
 LIMIT 1;
```

```sql
CREATE VIEW mko.v_live_list_items AS
 SELECT i.publication_id,
    i.course_id,
    c.title AS course_title,
    i.item_type,
    i.seq,
    i.text,
    i.document_id,
    i.source_filename,
    i.page_start,
    i.page_end,
    i.reviewed_by
   FROM ((mko.published_list_items i
     JOIN mko.v_live_publication p ON ((p.id = i.publication_id)))
     JOIN public.courses c ON ((c.id = i.course_id)))
  WHERE c.is_active;
```

```sql
CREATE VIEW mko.v_live_values AS
 SELECT v.publication_id,
    v.course_id,
    c.title AS course_title,
    v.field_key,
    v.value_text,
    v.value_int,
    v.document_id,
    v.source_filename,
    v.page_start,
    v.page_end,
    v.quote,
    v.reviewed_by
   FROM ((mko.published_values v
     JOIN mko.v_live_publication p ON ((p.id = v.publication_id)))
     JOIN public.courses c ON ((c.id = v.course_id)))
  WHERE c.is_active;
```

> แสดง 3 จาก 6 วิว

---

## 6. Function และ Trigger

ส่วนนี้คือการบังคับกฎที่ **ระดับฐานข้อมูล** ไม่ใช่ที่โค้ดแอปพลิเคชัน

```sql
CREATE FUNCTION mko.check_evidence_quote() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    source TEXT;
BEGIN
    SELECT string_agg(text_clean, E'\n' ORDER BY page_number) INTO source
      FROM mko.document_pages
     WHERE document_id = NEW.document_id
       AND page_number BETWEEN NEW.page_start AND NEW.page_end;
    IF source IS NULL OR strpos(source, NEW.quote) = 0 THEN
        RAISE EXCEPTION 'evidence quote is not in document % pages %-%', NEW.document_id, NEW.page_start, NEW.page_end;
    END IF;
    RETURN NEW;
END;
$$;
```

```sql
CREATE FUNCTION public.set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;
```

### CREATE TRIGGER

```sql
CREATE TRIGGER trg_evidence_quote BEFORE INSERT OR UPDATE ON mko.evidence FOR EACH ROW EXECUTE FUNCTION mko.check_evidence_quote();
CREATE TRIGGER trg_courses_updated_at BEFORE UPDATE ON public.courses FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_user_profiles_updated_at BEFORE UPDATE ON public.user_profiles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
```

---

## 7. คำสั่งเรียกใช้ข้อมูล (สำหรับโชว์สด)

### นับของทั้งหมดในฐานข้อมูล

```sql
SELECT (SELECT count(*) FROM information_schema.tables
          WHERE table_schema IN ('public','mko') AND table_type = 'BASE TABLE') AS tables,
       (SELECT count(*) FROM information_schema.views  WHERE table_schema = 'mko') AS views,
       (SELECT count(*) FROM pg_indexes WHERE schemaname IN ('public','mko'))      AS indexes,
       (SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal)                    AS triggers;
```

### JOIN 4 ตาราง — โซ่หลักฐาน

คำสั่งที่ทรงพลังที่สุด พิสูจน์ว่าทุกค่าที่ระบบใช้ตอบสาวกลับไปถึงเอกสารและเลขหน้าได้

```sql
SELECT c.title                                     AS "สาขา",
       fv.field_key                                AS "ข้อมูล",
       COALESCE(fv.value_text, fv.value_int::text) AS "ค่าที่สกัดได้",
       d.original_filename                         AS "เอกสารต้นฉบับ",
       ev.page_start                               AS "หน้า",
       fv.status                                   AS "สถานะตรวจทาน"
FROM mko.field_values fv
JOIN mko.evidence ev    ON ev.id = fv.evidence_id
JOIN course_documents d ON d.id  = ev.document_id
JOIN courses c          ON c.id  = d.course_id
WHERE COALESCE(fv.value_text, fv.value_int::text) IS NOT NULL
ORDER BY c.title, fv.field_key
LIMIT 12;
```

### GROUP BY — นับเอกสารต่อหลักสูตร

```sql
SELECT c.title, count(d.id) AS documents, sum(d.page_count) AS pages
FROM courses c
LEFT JOIN course_documents d ON d.course_id = c.id
GROUP BY c.id, c.title
HAVING count(d.id) > 0
ORDER BY documents DESC, c.title;
```

### ค้นด้วยความหมาย — ตัวดำเนินการเวกเตอร์

`<=>` คือระยะห่างแบบ cosine ยิ่งน้อยยิ่งใกล้เคียง

```sql
SELECT c.title, ch.page_number, left(ch.content, 80) AS snippet,
       1 - (ch.embedding <=> :query_vector) AS similarity
FROM course_chunks ch
JOIN courses c ON c.id = ch.course_id
WHERE c.is_active
ORDER BY ch.embedding <=> :query_vector
LIMIT 8;
```

### ดูนิยามของดัชนี

```sql
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'course_chunks';
```

---

## 8. การควบคุม Transaction

ดัชนี ivfflat เป็นแบบประมาณ เมื่อกรองให้เหลือหลักสูตรเดียว ผู้เข้าชิงที่ดัชนีเลือกมาอาจ
ไม่มีของหลักสูตรนั้นเลย ผลคือคืนแถวว่างทั้งที่มีข้อมูลอยู่จริง จึงปิดดัชนีเฉพาะกรณีนั้น
โดยใช้ `SET LOCAL` ซึ่งมีผลเฉพาะใน transaction ปัจจุบัน ไม่กระทบคำสั่งอื่น

```sql
BEGIN;
SET LOCAL enable_indexscan  = off;
SET LOCAL enable_bitmapscan = off;
-- คำสั่งค้นหาที่กรองเหลือหลักสูตรเดียว
COMMIT;
```

---

## 9. ชนิดข้อมูลที่ใช้

| ชนิด | ใช้ที่ไหน |
|---|---|
| `uuid` | คีย์หลักทุกตาราง สร้างด้วย `gen_random_uuid()` จาก pgcrypto |
| `vector(1024)` | `course_chunks.embedding` เก็บความหมายของข้อความ |
| `citext` | `users.email` สมัครด้วยตัวพิมพ์ต่างกันแล้วซ้ำไม่ได้ |
| `jsonb` | `courses.tags` · `user_profiles.skills` · `chat_answer_cache.citations` |
| `uuid[]` | `recommendations.retrieved_chunk_ids` เก็บอาเรย์ของคีย์ |
| `timestamptz` | เวลาทุกคอลัมน์ เก็บพร้อมเขตเวลา |
| `numeric` / `smallint` | คะแนนและลำดับความสำคัญ |
