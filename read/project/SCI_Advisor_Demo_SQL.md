# คำสั่ง SQL สำหรับสาธิตสด — SCI Advisor

วิชา 4123204 Advanced Database

**ทุกคำสั่งในไฟล์นี้ทดสอบกับฐานข้อมูล production แล้วว่ารันได้จริง**
และเขียนให้ไม่ต้องสลับ schema — อยู่ใน `public` หรือ `mko` ก็รันได้เหมือนกัน

---

## วิธีเปิด

1. เปิดอุโมงค์ SSH ทิ้งไว้ (อย่าปิดหน้าต่าง)
2. เปิดเบราว์เซอร์ไปที่ `http://127.0.0.1:18082`
3. ล็อกอิน — System `PostgreSQL` · Server `postgres` · Username `postgres` · Database `course_advisor`
4. คลิกลิงก์ **SQL command** ที่แถบซ้ายบน
5. วางคำสั่ง กด **Execute**

> **ล็อกอินให้เสร็จก่อนเข้าห้อง** อย่ากรอกรหัสผ่านตอนโปรเจกเตอร์ฉายอยู่

---

## ⚠️ ข้อห้ามระหว่างสาธิต

- **อย่าติ๊ก checkbox หน้าชื่อตาราง** เพราะด้านล่างมีปุ่ม **Truncate** และ **Drop** ซึ่งลบข้อมูลจริงทันที
- ใช้ `SELECT` อย่างเดียว ทุกคำสั่งในไฟล์นี้เป็น `SELECT` ล้วน รันกี่รอบก็ได้ ไม่แก้ข้อมูล

---

## ⭐ ถ้ามีเวลาโชว์แค่ 2 คำสั่ง

ใช้ **ข้อ 2** กับ **ข้อ 4**

ข้อ 2 — เลข **403 กับ 103** เห็นปุ๊บเข้าใจทันทีว่าระบบกรองข้อมูลจริง ไม่ต้องอธิบายยาว
ข้อ 4 — เห็น **ON DELETE ครบสามแบบ** เรียงสวยในตารางเดียว เป็นหัวข้อที่วิชานี้ให้คะแนนตรง ๆ

---

## 1. View — มีกี่ตัว อยู่ไหนบ้าง

```sql
SELECT table_schema AS "schema", table_name AS "ชื่อวิว"
FROM information_schema.views
WHERE table_schema IN ('public','mko')
ORDER BY 1, 2;
```

**ผลที่ได้: 6 แถว** ทั้งหมดอยู่ใน `mko`

| schema | ชื่อวิว |
|---|---|
| mko | v_live_list_items |
| mko | v_live_publication |
| mko | v_live_values |
| mko | v_published_curricula |
| mko | v_published_field_values |
| mko | v_published_list_items |

**พูดว่า** "ระบบไม่ได้อ่านตารางดิบโดยตรง แต่อ่านผ่านวิวที่กรองให้เหลือเฉพาะข้อมูลที่ผ่านการตรวจแล้ว"

---

## 2. ⭐ View — พิสูจน์ว่ากรองจริง

```sql
SELECT (SELECT count(*) FROM mko.field_values)  AS "สกัดได้ทั้งหมด",
       (SELECT count(*) FROM mko.v_live_values) AS "ที่ระบบใช้ตอบได้";
```

**ผลที่ได้**

| สกัดได้ทั้งหมด | ที่ระบบใช้ตอบได้ |
|---|---|
| 403 | 103 |

**พูดว่า** "AI สกัดข้อมูลได้ 403 ค่า แต่ระบบตอบผู้ใช้ได้แค่ 103 ค่าที่คนตรวจแล้วครับ
อีก 300 กว่าค่ายังอยู่ในฐานข้อมูล แต่ถูกวิวกั้นไว้ ต่อให้โค้ดแอปมีบั๊กก็หยิบมาตอบไม่ได้"

---

## 3. UNIQUE — กันข้อมูลซ้ำที่ระดับฐานข้อมูล

```sql
SELECT n.nspname||'.'||c.relname AS "ตาราง", pg_get_constraintdef(con.oid) AS "เงื่อนไข"
FROM pg_constraint con
JOIN pg_class c     ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE con.contype = 'u' AND n.nspname IN ('public','mko')
ORDER BY 1;
```

**ผลที่ได้: 9 แถว**

| ตาราง | เงื่อนไข |
|---|---|
| mko.curricula | UNIQUE (course_id) |
| mko.curricula | UNIQUE (program_id, edition_year_be) |
| mko.list_items | UNIQUE (run_id, item_type, seq) |
| mko.programs | UNIQUE (name_th, degree_level) |
| mko.subjects | UNIQUE (run_id, code) |
| **public.course_chunks** | **UNIQUE (document_id, chunk_index)** |
| **public.course_documents** | **UNIQUE (course_id, file_sha256)** |
| public.courses | UNIQUE (code) |
| public.users | UNIQUE (email) |

**ชี้สองบรรทัดที่เป็นตัวหนา**

`course_documents (course_id, file_sha256)` — กันอัปโหลดไฟล์เดิมซ้ำ
เทียบจาก **ลายนิ้วมือของไฟล์** ไม่ใช่ชื่อไฟล์ เปลี่ยนชื่อไฟล์แล้วอัปใหม่ก็ยังจับได้

`course_chunks (document_id, chunk_index)` — ประมวลผลเอกสารเดิมซ้ำกี่รอบก็ไม่เกิดท่อนซ้ำ

**ทั้งสองเป็นคีย์คู่ (composite unique)** ซึ่งเป็นหัวข้อในวิชาโดยตรง

---

## 4. ⭐ ON DELETE — ครบทั้งสามแบบ

```sql
SELECT CASE con.confdeltype WHEN 'a' THEN 'NO ACTION' WHEN 'r' THEN 'RESTRICT'
            WHEN 'c' THEN 'CASCADE' WHEN 'n' THEN 'SET NULL' END AS "เมื่อลบต้นทาง",
       n.nspname||'.'||c.relname  AS "ตารางลูก",
       fn.nspname||'.'||f.relname AS "ตารางแม่"
FROM pg_constraint con
JOIN pg_class c      ON c.oid  = con.conrelid
JOIN pg_namespace n  ON n.oid  = c.relnamespace
JOIN pg_class f      ON f.oid  = con.confrelid
JOIN pg_namespace fn ON fn.oid = f.relnamespace
WHERE con.contype = 'f' AND n.nspname = 'public'
ORDER BY 1, 2;
```

**ผลที่ได้: 11 แถว** เรียงมาพอดี — CASCADE 9 · NO ACTION 1 · SET NULL 1

| เมื่อลบต้นทาง | ตารางลูก | ตารางแม่ |
|---|---|---|
| CASCADE | public.chat_messages | public.chat_sessions |
| CASCADE | public.chat_sessions | public.users |
| CASCADE | public.course_chunks | public.courses |
| CASCADE | public.course_chunks | public.course_documents |
| CASCADE | public.course_documents | public.courses |
| CASCADE | public.recommendations | public.users |
| CASCADE | public.recommendations | public.courses |
| CASCADE | public.user_profiles | public.users |
| CASCADE | public.user_requirements | public.users |
| **NO ACTION** | **public.course_documents** | **public.users** |
| **SET NULL** | **public.recommendations** | **public.chat_sessions** |

**ชี้สองบรรทัดล่างสุด**

`NO ACTION` — ลบผู้ใช้ที่เคยอัปโหลดเอกสารไม่ได้ ต้องจัดการเอกสารก่อน เพื่อรักษาร่องรอยว่าใครนำเอกสารเข้าระบบ

`SET NULL` — ลบบทสนทนาแล้วผลการแนะนำยังอยู่ แค่ไม่รู้ว่ามาจากบทสนทนาไหน เพราะผลแนะนำมีคุณค่าในตัวเอง

**พูดปิดท้ายว่า** "ผลของการออกแบบแบบนี้คือ **โค้ดแอปไม่มีคำสั่ง DELETE เลยสักบรรทัด** ครับ
การลบทั้งหมดเป็นหน้าที่ของกฎที่ฐานข้อมูลบังคับ ไม่ใช่โปรแกรมตัดสินใจเอง"

> ⚠️ ถ้าในสไลด์เขียนว่า `RESTRICT` ให้แก้เป็น `NO ACTION` เพราะผลที่รันออกมาเป็น NO ACTION
> ทั้งสองทำงานคล้ายกันคือห้ามลบถ้ายังมีคนอ้างอิง ต่างกันตรงจังหวะที่ตรวจ
> ถ้าถูกถามตอบว่า "ใช้ค่าเริ่มต้นของ PostgreSQL ซึ่งคือ NO ACTION ครับ"

---

## 5. pgvector — ชนิดข้อมูลของ `course_chunks`

```sql
SELECT a.attname AS "คอลัมน์", format_type(a.atttypid, a.atttypmod) AS "ชนิดข้อมูล"
FROM pg_attribute a
JOIN pg_class c     ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relname = 'course_chunks'
  AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum;
```

**ผลที่ได้: 10 แถว**

| คอลัมน์ | ชนิดข้อมูล |
|---|---|
| id | uuid |
| course_id | uuid |
| document_id | uuid |
| chunk_index | integer |
| page_number | integer |
| content | text |
| token_count | integer |
| **embedding** | **public.vector(1024)** |
| metadata | jsonb |
| created_at | timestamp with time zone |

**ชี้บรรทัด `embedding`** แล้วพูดว่า "เก็บความหมายของข้อความเป็นตัวเลข 1024 ตัว
ทำให้ถามด้วยคำที่ไม่ตรงกับในเอกสารก็ยังหาเจอ"

---

## 6. Index — รวมถึงดัชนีเวกเตอร์

```sql
SELECT indexname AS "ชื่อดัชนี", indexdef AS "นิยาม"
FROM pg_indexes
WHERE schemaname = 'public' AND tablename = 'course_chunks'
ORDER BY 1;
```

**ผลที่ได้: 4 แถว** บรรทัดที่ต้องชี้คือ

```
idx_course_chunks_embedding
  CREATE INDEX idx_course_chunks_embedding ON public.course_chunks
  USING ivfflat (embedding vector_cosine_ops) WITH (lists='100')
```

**พูดว่า** "ดัชนีตัวนี้ไม่ใช่ B-tree ธรรมดาครับ เป็น **ivfflat** ซึ่งเป็นดัชนีสำหรับค้นเวกเตอร์
ทำให้ค้นจาก 9,039 ท่อนข้อความได้ในระดับมิลลิวินาที โดยไม่ต้องไล่เทียบทุกแถว"

---

## คำสั่งเสริม ถ้าโดนถามเพิ่ม

### ดัชนีทั้งฐานข้อมูล 52 ตัว

```sql
SELECT schemaname AS "schema", tablename AS "ตาราง", indexname AS "ชื่อดัชนี", indexdef AS "นิยาม"
FROM pg_indexes
WHERE schemaname IN ('public','mko')
ORDER BY 1, 2, 3;
```

### นับทุกอย่างในคำสั่งเดียว

```sql
SELECT (SELECT count(*) FROM information_schema.tables
          WHERE table_schema IN ('public','mko') AND table_type='BASE TABLE') AS "ตาราง",
       (SELECT count(*) FROM information_schema.views
          WHERE table_schema IN ('public','mko'))                             AS "วิว",
       (SELECT count(*) FROM pg_indexes WHERE schemaname IN ('public','mko')) AS "ดัชนี",
       (SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal)               AS "ทริกเกอร์",
       (SELECT count(*) FROM pg_constraint WHERE contype='c'
          AND connamespace IN ('public'::regnamespace,'mko'::regnamespace))   AS "CHECK",
       (SELECT count(*) FROM pg_constraint WHERE contype='f'
          AND connamespace IN ('public'::regnamespace,'mko'::regnamespace))   AS "คีย์นอก";
```

ควรได้ **28 · 6 · 52 · 4 · 46 · 53**

### ทริกเกอร์ทั้ง 4 ตัว

```sql
SELECT n.nspname||'.'||c.relname AS "ตาราง", t.tgname AS "ทริกเกอร์"
FROM pg_trigger t
JOIN pg_class c     ON c.oid = t.tgrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE NOT t.tgisinternal
ORDER BY 1, 2;
```

ตัวที่น่าสนใจคือ `mko.evidence | trg_evidence_quote` ซึ่งตรวจความถูกต้องของหลักฐานก่อนบันทึก
อีก 3 ตัวเป็นตัวอัปเดตเวลาอัตโนมัติ

### ดูโค้ดข้างในฟังก์ชันที่เขียนเอง

```sql
SELECT pg_get_functiondef(p.oid)
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'mko' AND p.proname = 'check_evidence_quote';
```

**พูดว่า** "กฎข้อนี้อยู่ในฐานข้อมูล ไม่ได้อยู่ในโปรแกรมครับ
ต่อให้เปลี่ยนโปรแกรมที่มาต่อ กฎก็ยังบังคับอยู่เหมือนเดิม"

### โซ่หลักฐาน — JOIN 4 ตาราง

```sql
SELECT c.title                                     AS "สาขา",
       fv.field_key                                AS "ข้อมูล",
       COALESCE(fv.value_text, fv.value_int::text) AS "ค่าที่สกัดได้",
       d.original_filename                         AS "เอกสารต้นฉบับ",
       ev.page_start                               AS "หน้า",
       fv.status                                   AS "สถานะตรวจทาน"
FROM mko.field_values fv
JOIN mko.evidence ev           ON ev.id = fv.evidence_id
JOIN public.course_documents d ON d.id  = ev.document_id
JOIN public.courses c          ON c.id  = d.course_id
WHERE COALESCE(fv.value_text, fv.value_int::text) IS NOT NULL
ORDER BY c.title, fv.field_key
LIMIT 12;
```

**พูดว่า** "ทุกค่าที่ระบบใช้ตอบ สาวกลับไปถึงชื่อไฟล์และเลขหน้าได้ครับ
ถ้าไม่มีหลักฐานผูกอยู่ ค่านั้นบันทึกลงฐานข้อมูลไม่ได้เลย เพราะคีย์นอกบังคับ"

---

## ถ้ารันแล้วขึ้น No rows

แปลว่าคำสั่งนั้นพึ่ง `search_path` แล้วเลือก schema ไม่ตรง

คำสั่งทุกข้อในไฟล์นี้แก้ปัญหานั้นแล้วด้วยการระบุชื่อ schema ตรง ๆ
แต่ถ้าเจออาการนี้กับคำสั่งอื่น ให้สลับช่องเลือก schema ซ้ายบนเป็น `public` แล้วรันใหม่

พูดว่า "ขอสลับ schema ก่อนครับ" — เป็นเรื่องบริบทของเครื่องมือ ไม่ใช่ระบบผิดพลาด
