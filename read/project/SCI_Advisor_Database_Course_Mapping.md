# หัวข้อจากวิชา Advanced Database ที่นำมาใช้จริงในโปรเจกต์ SCI Advisor

วิชา 4123204 Advanced Database · ตรวจจากฐานข้อมูล production เมื่อ 24 กันยายน 2569

ทุกตัวเลขในไฟล์นี้นับจากฐานข้อมูลจริงและจากการค้นในโค้ด ไม่ได้ประมาณ

---

## คำตอบสั้น ถ้าอาจารย์ถามตรง ๆ

> "ใช้เกือบทุกบทครับ — ตั้งแต่ DDL, คีย์หลัก, คีย์นอกครบทั้งสามแบบของ `ON DELETE`,
> CHECK 46 ข้อ, UNIQUE แบบคีย์คู่, ดัชนี 52 ตัว, วิว 6 ตัว, ทริกเกอร์ 4 ตัว,
> ฟังก์ชันที่เขียนเอง 2 ตัว, ตารางเชื่อมสำหรับหลายต่อหลาย, CTE และการควบคุม transaction
>
> ที่เพิ่มเข้ามานอกตำราคือ **pgvector** สำหรับค้นด้วยความหมาย
> ซึ่งใช้ดัชนีแบบ ivfflat"

---

## 1. สรุปภาพรวม

| หัวข้อในวิชา | ใช้จริง | อยู่ที่ไหน |
|---|---|---|
| Schema | **2** | `public` (ระบบใช้งาน) · `mko` (ข้อมูลสกัดพร้อมหลักฐาน) |
| Table | **28** | public 10 + mko 18 |
| View | **6** | ทั้งหมดอยู่ใน `mko` |
| Primary Key | **28** | ครบทุกตาราง |
| Foreign Key | **53** | public 11 + mko 42 |
| UNIQUE | **9** | มีทั้งคีย์เดี่ยวและคีย์คู่ |
| CHECK | **46** | mko 44 + public 2 |
| Index | **52** | ประกาศเอง 15 + เกิดจาก PK/UNIQUE 37 |
| Trigger | **4** | 3 ตัวอัปเดตเวลา + 1 ตัวตรวจหลักฐาน |
| Function (plpgsql) | **2** | เขียนเอง ไม่นับของ extension |
| Extension | **4** | `vector` · `citext` · `pgcrypto` · `plpgsql` |

---

## 2. คำสั่งจัดการข้อมูล (DML) ที่โค้ดแอปใช้

นับจากการค้นในโฟลเดอร์ `backend/app` และ `llm`

| คำสั่ง | จำนวนที่เจอ | ใช้ทำอะไร |
|---|---|---|
| `SELECT` | 45 | ดึงข้อมูลทั้งหมด |
| **`JOIN`** | **65** | เชื่อมตาราง มากกว่า SELECT อีก เพราะข้อมูลแยกตารางตามหลักบรรทัดฐาน |
| `WITH` (CTE) | 10 | แบ่งคำสั่งซับซ้อนเป็นขั้น ๆ ให้อ่านง่าย |
| `SET LOCAL` | 3 | ควบคุม transaction ปิดดัชนีเฉพาะกรณี |
| `GROUP BY` | 2 | สรุปยอด |
| `INSERT INTO` | 2 | บันทึกแคชคำตอบ |
| `ON CONFLICT` | 1 | upsert — มีแล้วอัปเดต ไม่มีแล้วเพิ่ม |
| `UPDATE` | 1 | อัปเดตสถิติการใช้แคช |

### ⭐ สิ่งที่จงใจไม่ใช้

| คำสั่ง | จำนวน |
|---|---|
| `DELETE FROM` | **0** |
| `TRUNCATE` | **0** |

**นี่เป็นจุดขาย ไม่ใช่จุดขาด** — โค้ดแอปไม่เคยสั่งลบข้อมูลเอง
การลบทั้งหมดเกิดผ่าน `ON DELETE CASCADE` ที่ฐานข้อมูลบังคับให้
ทำให้ไม่มีทางลบข้อมูลผิดจากบั๊กในโค้ด และไม่มีข้อมูลกำพร้าหลงเหลือ

---

## 3. คำสั่งสร้างโครงสร้าง (DDL)

อยู่ในไฟล์ `db/schema.sql` และ `db/migrations/` แยกจากโค้ดแอป

```sql
CREATE SCHEMA mko;

CREATE EXTENSION IF NOT EXISTS citext   WITH SCHEMA public;   -- ข้อความไม่สนตัวพิมพ์
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;   -- สร้าง UUID
CREATE EXTENSION IF NOT EXISTS vector   WITH SCHEMA public;   -- pgvector

CREATE TABLE ...        -- 28 ตาราง
CREATE VIEW ...         -- 6 วิว
CREATE INDEX ...        -- 15 ดัชนีที่ประกาศเอง
CREATE FUNCTION ...     -- 2 ฟังก์ชัน
CREATE TRIGGER ...      -- 4 ทริกเกอร์
ALTER TABLE ... ADD CONSTRAINT ...   -- PK 28 + FK 53 + UNIQUE 9
```

---

## 4. ความสัมพันธ์และความถูกต้อง

### 4.1 `ON DELETE` ครบทั้งสามแบบ

หลายกลุ่มใช้แค่ `CASCADE` อย่างเดียว ของเราใช้ครบสามแบบและมีเหตุผลกำกับทุกตัว

| แบบ | ตัวอย่าง | ทำไมเลือกแบบนี้ |
|---|---|---|
| `CASCADE` | `chat_messages.session_id → chat_sessions` | ลบบทสนทนาแล้วข้อความต้องหายตาม ไม่งั้นเป็นข้อมูลกำพร้า |
| `SET NULL` | `recommendations.session_id → chat_sessions` | ผลการแนะนำมีคุณค่าในตัวเอง ลบบทสนทนาแล้วต้องอยู่รอด |
| `NO ACTION` | `course_documents.uploaded_by → users` | ลบผู้ใช้ไม่ได้ถ้ายังมีเอกสารที่เขาอัปโหลดค้างอยู่ รักษาร่องรอย |

### 4.2 UNIQUE — กันข้อมูลซ้ำที่ระดับฐานข้อมูล

| ตาราง | คอลัมน์ | กันอะไร |
|---|---|---|
| `users` | `email` (ชนิด `citext`) | สมัครด้วยตัวพิมพ์ต่างกันแล้วซ้ำไม่ได้ |
| `courses` | `code` | รหัสหลักสูตรห้ามซ้ำ |
| `course_documents` | `course_id` + `file_sha256` | อัปโหลดไฟล์เดิมเข้าหลักสูตรเดิมซ้ำไม่ได้ |
| `course_chunks` | `document_id` + `chunk_index` | ประมวลผลเอกสารซ้ำไม่สร้างท่อนซ้ำ |

สองตัวท้ายเป็น **คีย์คู่ (composite unique)** ซึ่งเป็นหัวข้อในวิชาโดยตรง

### 4.3 CHECK — 46 ข้อ

บังคับค่าที่ยอมรับได้ที่ระดับฐานข้อมูล 44 ข้ออยู่ใน `mko`
ถ้าใครเขียนโปรแกรมอื่นมายิงใส่ฐานข้อมูลนี้ ก็ยังโดนกฎเดียวกัน

---

## 5. การทำให้เป็นบรรทัดฐาน

### 5.1 ทำตามหลักเต็มที่

**ความสัมพันธ์ 1:1 บังคับด้วยโครงสร้าง**
`user_profiles.user_id` เป็นทั้งคีย์หลักและคีย์นอกในตัวเดียวกัน
ทำให้ผู้ใช้หนึ่งคนมีโปรไฟล์ได้ไม่เกินหนึ่งชุด โดยไม่ต้องพึ่งการตรวจในโค้ด

**แยกตารางเมื่อเป็นหนึ่งต่อหลาย**
`user_requirements` และ `chat_messages` แยกออกมา เพราะหนึ่งคนมีได้หลายเงื่อนไข
และหนึ่งบทสนทนามีได้หลายข้อความ ไม่เก็บเป็นคอลัมน์ซ้ำ ๆ ในตารางแม่

### 5.2 ⭐ ตารางเชื่อมสำหรับหลายต่อหลาย

**`mko.field_value_evidence` มีแค่ 2 คอลัมน์** — `field_value_id` และ `evidence_id`

ค่าหนึ่งค่าอาจมีหลักฐานหลายชิ้นรองรับ และหลักฐานชิ้นเดียวก็ใช้ยืนยันได้หลายค่า
จะยัดเป็นคอลัมน์ในตารางเดียวไม่ได้ ต้องแยกเป็นตารางเชื่อม

ตารางสองคอลัมน์ล้วนแบบนี้เกิดจากการทำให้เป็นบรรทัดฐานอย่างเดียว ไม่มีเหตุผลอื่น
**เป็นตารางที่ควรเปิดให้กรรมการดู**

### 5.3 จงใจไม่ทำตามหลัก พร้อมเหตุผล

**`course_chunks` เก็บทั้ง `course_id` และ `document_id`**
ทั้งที่ `document_id` สาวไปถึง `course_id` ได้อยู่แล้ว

เหตุผล: ตอนค้นด้วยเวกเตอร์ต้องกรองตามหลักสูตรไปพร้อมกัน ถ้าไม่เก็บซ้ำต้อง join ทุกคำถาม
เป็นการแลกความเป็นระเบียบกับความเร็ว ซึ่งเป็นแนวทางปกติของระบบค้นคืนข้อมูล
ความถูกต้องยังถูกบังคับด้วยคีย์นอกทั้งสองเส้นตามเดิม

> ต้องพูดเองก่อนที่กรรมการจะจับได้ ถ้าพูดเองจะกลายเป็นข้อได้เปรียบ

**`chat_answer_cache` ไม่มีคีย์นอกเลยสักเส้น**
เพราะเป็นตารางแคช ผูกกับคำถามไม่ได้ผูกกับคน คำถามเดียวกันจากใครก็ใช้คำตอบเดิมได้
ลบทั้งตารางทิ้งระบบยังทำงานได้ปกติ แค่ช้าลง

---

## 6. Trigger และ Function

| Trigger | บนตาราง | ทำอะไร |
|---|---|---|
| `trg_users_updated_at` | `users` | อัปเดต `updated_at` อัตโนมัติ |
| `trg_courses_updated_at` | `courses` | เหมือนกัน |
| `trg_user_profiles_updated_at` | `user_profiles` | เหมือนกัน |
| **`trg_evidence_quote`** | **`mko.evidence`** | **ตรวจความถูกต้องของข้อความหลักฐานก่อนบันทึก** |

**Function ที่เขียนเอง**
`public.set_updated_at` — ใช้ร่วมกันสามทริกเกอร์
`mko.check_evidence_quote` — บังคับกฎทางธุรกิจที่ระดับฐานข้อมูล ไม่ใช่ที่โค้ดแอป

ตัวหลังคือหัวใจของวิชานี้โดยตรง เพราะกฎอยู่ติดกับข้อมูล ไม่ว่าโปรแกรมไหนมาเขียนก็ต้องผ่านกฎเดียวกัน

---

## 7. View — ใช้เป็นชั้นควบคุมการเข้าถึง

`v_live_values` · `v_live_list_items` · `v_live_publication`
`v_published_values` · `v_published_list_items` · `v_published_curricula`

ระบบไม่ได้อ่านตารางดิบโดยตรง แต่อ่านผ่านวิวที่กรองให้เหลือเฉพาะค่าที่ผ่านการตรวจแล้ว
ปัจจุบัน `v_live_values` มี **103 ค่า** จากค่าที่สกัดได้ทั้งหมด 403

---

## 8. Index

| ประเภท | จำนวน | หมายเหตุ |
|---|---|---|
| ประกาศเอง | 15 | B-tree และ ivfflat |
| เกิดจาก PK/UNIQUE อัตโนมัติ | 37 | ไม่ได้นับรวมในเล่มรายงาน |
| **รวม** | **52** | |

**ดัชนีเวกเตอร์ — ตัวที่สำคัญที่สุด**

```sql
CREATE INDEX idx_course_chunks_embedding
  ON public.course_chunks
  USING ivfflat (embedding vector_cosine_ops)
  WITH (lists = '100');
```

### บทเรียนจากการใช้งานจริง

`ivfflat` เป็นดัชนีแบบ **ประมาณ** มันเลือกผู้เข้าชิงจากดัชนีก่อนแล้วค่อยกรองด้วย `WHERE`

พอกรองให้เหลือหลักสูตรเดียว ผู้เข้าชิงที่ดัชนีเลือกมาอาจไม่มีของหลักสูตรนั้นเลย
ผลคือ **คืนแถวว่างโดยไม่แจ้งข้อผิดพลาด** ทดสอบแล้วได้ 0 แถว
ทั้งที่หลักสูตรนั้นมีข้อความอยู่จริง 422 ท่อน

แก้โดยปิดการใช้ดัชนีเฉพาะกรณีที่กรองแล้วเหลือน้อย

```sql
BEGIN;
SET LOCAL enable_indexscan  = off;
SET LOCAL enable_bitmapscan = off;
-- คำสั่งค้นหาที่กรองเหลือหลักสูตรเดียว
COMMIT;
```

`SET LOCAL` มีผลเฉพาะใน transaction ปัจจุบัน ไม่กระทบคำสั่งอื่นที่รันพร้อมกัน

---

## 9. ชนิดข้อมูล

| ชนิด | ใช้ที่ไหน | ทำไมเลือกชนิดนี้ |
|---|---|---|
| `uuid` | คีย์หลักทุกตาราง | เดาค่าไม่ได้ และรวมข้อมูลจากหลายแหล่งไม่ชนกัน |
| `vector(1024)` | `course_chunks.embedding` | เก็บความหมายของข้อความเป็นตัวเลข 1024 ตัว |
| `citext` | `users.email` | ไม่สนตัวพิมพ์เล็กใหญ่ ทำให้ UNIQUE ทำงานถูกต้อง |
| `jsonb` | `courses.tags` · `user_profiles.skills` · `chat_answer_cache.citations` | ข้อมูลที่โครงสร้างไม่ตายตัว ค้นได้และทำดัชนีได้ |
| `uuid[]` | `recommendations.retrieved_chunk_ids` | เก็บอาเรย์ของคีย์ว่าคำแนะนำมาจากท่อนไหนบ้าง |
| `timestamptz` | เวลาทุกคอลัมน์ | เก็บพร้อมเขตเวลา ไม่ใช่ `timestamp` เปล่า |
| `numeric` | คะแนน | ไม่ใช้ `float` เพราะปัดเศษผิดพลาดได้ |
| `smallint` | `user_requirements.priority` | ค่าน้อย ใช้เนื้อที่น้อย |

---

## 10. เรื่องที่เกินตำรา

| เรื่อง | รายละเอียด |
|---|---|
| **pgvector** | ค้นด้วยความหมายด้วยตัวดำเนินการ `<=>` (ระยะห่างแบบ cosine) |
| **Audit trail** | `extraction_runs` · `review_decisions` เก็บว่าใครตรวจอะไรเมื่อไร |
| **Versioning** | `publications` + `published_values` แยกร่างกับฉบับที่เผยแพร่ |
| **Schema migration** | ตาราง `schema_migrations` จัดการเวอร์ชันโครงสร้าง แทนการแก้มือแล้วจำเอง |

---

## 11. คำสั่งสำหรับโชว์สด

### นับของทั้งหมด

```sql
SELECT (SELECT count(*) FROM information_schema.tables
          WHERE table_schema IN ('public','mko') AND table_type = 'BASE TABLE') AS tables,
       (SELECT count(*) FROM information_schema.views WHERE table_schema = 'mko') AS views,
       (SELECT count(*) FROM pg_indexes WHERE schemaname IN ('public','mko'))    AS indexes,
       (SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal)                  AS triggers;
```

### ข้อบังคับแยกตามชนิด

```sql
SELECT n.nspname AS schema,
       CASE c.contype WHEN 'p' THEN 'PRIMARY KEY'
                      WHEN 'f' THEN 'FOREIGN KEY'
                      WHEN 'u' THEN 'UNIQUE'
                      WHEN 'c' THEN 'CHECK' END AS type,
       count(*) AS total
FROM pg_constraint c
JOIN pg_namespace n ON n.oid = c.connamespace
WHERE n.nspname IN ('public','mko') AND c.contype IN ('p','f','u','c')
GROUP BY n.nspname, c.contype
ORDER BY n.nspname, type;
```

### ⭐ JOIN 4 ตาราง — โซ่หลักฐาน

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

### GROUP BY + HAVING

```sql
SELECT c.title, count(d.id) AS documents, sum(d.page_count) AS pages
FROM courses c
LEFT JOIN course_documents d ON d.course_id = c.id
GROUP BY c.id, c.title
HAVING count(d.id) > 0
ORDER BY documents DESC, c.title;
```

### ดูนิยามของดัชนี

```sql
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'course_chunks';
```

---

## ⚠️ ข้อควรระวังตอนสาธิต

เปิด Adminer แล้วอย่าติ๊ก checkbox หน้าชื่อตาราง เพราะด้านล่างมีปุ่ม **Truncate** และ **Drop**
ซึ่งลบข้อมูล production ทันทีและย้อนกลับไม่ได้ ใช้ `SELECT` อย่างเดียวพอ

และอย่าล็อกอินตอนโปรเจกเตอร์ฉายอยู่ ให้ล็อกอินไว้ก่อนเข้าห้องแล้วเปิดแท็บค้างไว้
