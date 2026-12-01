# ตาราง ความสัมพันธ์ และข้อควรระวัง (สำหรับทำ ER Diagram)

อ่านจากฐานข้อมูล production จริง (`course_advisor` ในคอนเทนเนอร์ `course-advisor-system-postgres-1`)
เมื่อวันที่ 16 ต.ค. 2569

ไฟล์ในโฟลเดอร์นี้

| ไฟล์ | คืออะไร |
|---|---|
| `schema-only.sql` | โครงสร้างทั้งฐานข้อมูล ดัมป์ด้วย `pg_dump --schema-only --no-owner --no-privileges --no-comments` — **ไม่มีข้อมูลในตารางแม้แถวเดียว** (ไม่มีคำสั่ง `COPY` หรือ `INSERT` เลย) |
| `tables-pk-fk.txt` | รายการตาราง · primary key ของทุกตาราง · foreign key ทั้งหมดพร้อมพฤติกรรมเมื่อลบแถวแม่ |
| `models/course.py`, `models/user.py`, `models/chat.py` | นิยามตารางฝั่งโค้ด (SQLAlchemy) ของอิมเมจที่ deploy จริง |
| `tables-and-relations.md` | ไฟล์นี้ — คำอธิบายว่าอะไรเชื่อมกับอะไร และกับดักที่ต้องรู้ |

> **ข้อมูลในตารางไม่ได้ส่งมาเลยโดยเจตนา** ตัวเลขจำนวนแถวในเอกสารนี้เป็นการ **นับ** เท่านั้น
> เพื่อให้รู้ว่าตารางไหนใช้งานอยู่จริง ไม่มีเนื้อหาของแถวใด ๆ

---

## 1. ฐานข้อมูลแบ่งเป็น 3 schema ที่ทำหน้าที่ต่างกันชัดเจน

| schema | จำนวนตาราง | หน้าที่ | ใครเขียน |
|---|---|---|---|
| `public` | 13 ตาราง | บัญชีผู้ใช้ · เอกสาร มคอ. และเวกเตอร์ค้นหา · ประวัติแชต · แคชคำตอบ | backend (FastAPI) |
| `web` | 6 ตาราง | เนื้อหาที่แสดงบนหน้าเว็บ — สาขา ข่าว คลังความรู้ ค่าตั้งโมเดล | backend ผ่าน `/site-admin/*` |
| `mko` | 22 ตาราง + 10 view | สายงานสกัดข้อมูลจาก มคอ.2 เป็นข้อมูลที่มีโครงสร้าง พร้อมหลักฐานอ้างอิง | สคริปต์ pipeline |

รวม **51 รายการ** (41 ตาราง + 10 view) — ดูรายชื่อครบใน `tables-pk-fk.txt`

ทุกตารางมี primary key **ยกเว้นหนึ่งตาราง** คือ `web.news_image_url_backup_20261012`
ซึ่งเป็นตารางสำรองจากการแก้ข้อมูลครั้งหนึ่ง ไม่ใช่ของที่ใช้งาน (รายการ PK จึงมี 40 แถว ไม่ใช่ 41)

**ถ้าเวลาจำกัด ให้วาดแค่ `public` กับ `web`** แล้วแทน `mko` ด้วยกล่องเดียวชื่อ
"ข้อมูลหลักสูตรที่ตรวจรับแล้ว" เพราะ `mko` เป็นสายงานสกัดข้อมูลที่มีตารางย่อยมาก
และระบบตอบคำถามอ่านจาก **view** ไม่ได้อ่านตารางดิบ (ดูหัวข้อ 5)

---

## 2. กลุ่ม `public` — บัญชีผู้ใช้

`public.users` เป็นแม่ของทุกอย่างในกลุ่มนี้ ลูกทุกตัวตั้ง `ON DELETE CASCADE`

```
users (id)
 ├── user_profiles (user_id)        PK = user_id  → หนึ่งต่อหนึ่ง
 ├── user_requirements (user_id)    → หนึ่งต่อหลาย
 ├── auth_sessions (user_id)        refresh token ที่ยังใช้ได้
 ├── auth_tokens (user_id)          token รีเซ็ตรหัส/ยืนยันอีเมล (เก็บเป็น hash)
 ├── chat_sessions (user_id)        → chat_messages (session_id)
 ├── recommendations (user_id, course_id, session_id)
 └── migration_007_user_backup (user_id)   ตารางสำรองตอนย้ายระบบ ไม่ใช่ของที่ใช้งาน
```

จำนวนแถว (นับเท่านั้น) `users` 206 · `user_profiles` 11 · `user_requirements` 10 ·
`auth_sessions` 35 · `auth_tokens` 2 · `chat_sessions` 4,393 · `chat_messages` 8,332 ·
`recommendations` 53 · `migration_007_user_backup` 202

`public.users` มีกฎบังคับค่าในตัวเอง (`schema-only.sql` บรรทัด 1101–1102)
`role` ต้องเป็น `admin`/`editor`/`user` · `status` ต้องเป็น `pending`/`approved`/`rejected`
รายละเอียดสิทธิ์อยู่ใน `01-users-and-permissions/roles-and-permissions.md`

---

## 3. กลุ่ม `public` — เอกสาร มคอ. และการค้นหา (หัวใจของการตอบคำถาม)

```
courses (id)
 ├── course_documents (course_id)      ไฟล์ PDF หนึ่งเล่ม = หนึ่งแถว
 │     └── course_chunks (document_id) ชิ้นข้อความ + เวกเตอร์
 └── course_chunks (course_id)         ← ชี้ถึงทั้งสองตารางแม่
```

* `course_chunks.embedding` เป็นชนิด `vector(1024)` **ต้องตรงกับ `EMBED_DIM=1024`
  และโมเดล `bge-m3`** การเปลี่ยนโมเดล embedding = ต้องคำนวณใหม่ทั้งคลัง
* `course_documents.uploaded_by` → `users.id` แบบ `NO ACTION` (ลบผู้ใช้ไม่ได้ถ้ายังมีเอกสารค้าง)
* `course_documents.file_sha256` ใช้กันไฟล์ซ้ำ

จำนวนแถว (นับเท่านั้น) `courses` **24** · `course_documents` **31** · `course_chunks` **9,039**

> `courses` 24 แถว ชื่อไม่ซ้ำกันเลยทั้ง 24 — เพราะหนึ่งสาขาที่มีเอกสารสองฉบับ
> (เช่น คณิตศาสตร์ พ.ศ. 2564 และ พ.ศ. 2569) **นับเป็นสองแถว** ชื่อฉบับอยู่ในชื่อแถว
> โค้ดเลือกฉบับด้วยการอ่านปีจากชื่อ (`04-ai-chat-flow/code/svc_web_compat.py`
> ฟังก์ชัน `match_by_title`) ไม่ได้มีคอลัมน์ "ปีฉบับ" แยกไว้

### แคชคำตอบ — `public.chat_answer_cache`

ตารางนี้ **ไม่มี foreign key ไปที่ใครเลย** และ PK คือ `question_key` (ข้อความ ไม่ใช่ uuid)

| คอลัมน์ | ความหมาย |
|---|---|
| `question_key` (PK) | คำถามที่ตัดช่องว่าง/วรรคตอนและทำเป็นตัวพิมพ์เล็กแล้ว |
| `corpus_version` | รุ่นของคลังเอกสาร — เปลี่ยนแล้วแถวเก่าจะไม่ถูกใช้อีก |
| `status`, `reply`, `citations` | สถานะ ข้อความคำตอบ และรายการที่มา |
| `hits`, `created_at`, `last_used_at` | สถิติการใช้ |

จำนวนแถว 182 แถว และมี `corpus_version` ที่ต่างกัน **8 รุ่น** อยู่ในตารางพร้อมกัน
(ของเก่าไม่ได้ถูกลบ แค่ไม่ถูกหยิบมาใช้)

---

## 4. กลุ่ม `web` — เนื้อหาหน้าเว็บ (**ไม่มี foreign key เลยแม้ข้อเดียว**)

นี่คือเรื่องที่ต้องวาดให้ถูกที่สุดในไดอะแกรม

| ตาราง | PK | แถว | หมายเหตุ |
|---|---|---|---|
| `web.site_courses` | `id` | 12 | สาขาที่แสดงบนหน้าเว็บ รายละเอียดอยู่ในคอลัมน์ `detail` (jsonb) |
| `web.news` | `id` | 3 | ข่าวที่ผู้ดูแลเขียนเอง |
| `web.external_news` | `id` | 15 | ข่าวที่ดึงมาจากเว็บคณะ |
| `web.knowledge_articles` | `id` | 0 | ยังไม่มีข้อมูล |
| `web.ai_settings` | `id` (บังคับ `id = 1`) | 1 | ตารางแถวเดียว เก็บชื่อโมเดลที่ผู้ดูแลเลือก |
| `web.news_image_url_backup_20261012` | **ไม่มี PK** | 3 | ตารางสำรองจากการแก้ข้อมูลครั้งหนึ่ง ไม่ใช่ของที่ใช้งาน |

**ความสัมพันธ์ที่ "มีคอลัมน์ไว้แต่ไม่ได้ใช้"** — ตรวจจากข้อมูลจริงแล้ว

| คอลัมน์ | ตั้งใจจะชี้ไปที่ | ความจริงวันนี้ |
|---|---|---|
| `web.site_courses.course_id` | `public.courses.id` | **เป็น NULL ทั้ง 12 แถว** ไม่มีแถวใดเชื่อมเลย |
| `web.site_courses.created_by` / `updated_by` | `public.users.id` | ชี้ได้จริงทั้ง 12 แถว (แต่ไม่มี FK บังคับ) |
| `web.ai_settings.updated_by` | `public.users.id` | ค่าปัจจุบันชี้ไปที่ผู้ใช้ที่มีอยู่ **ไม่ได้** |

> **ข้อสรุปสำหรับ ER Diagram** `web.site_courses` กับ `public.courses`
> **ไม่ได้เชื่อมกันด้วยคีย์** สิ่งที่เชื่อมสองฝั่งเข้าหากันคือ **ข้อความชื่อสาขา**
> ที่ถูกทำให้เป็นรูปแบบมาตรฐานด้วย `normalise_title()` ในโค้ด
> ถ้าวาดเส้นความสัมพันธ์ ให้วาดเป็นเส้นประและกำกับว่า "จับคู่ด้วยชื่อในโค้ด ไม่ใช่ FK"

---

## 5. กลุ่ม `mko` — ข้อมูลหลักสูตรที่มีโครงสร้าง

สายงานนี้แปลง PDF เป็นข้อมูลที่ตรวจรับได้ ทุกค่ามีหลักฐานผูกอยู่

```
crawl_sources → crawl_decisions                  (การไปดึงไฟล์มา)
extraction_runs                                  (การรันสกัดหนึ่งครั้ง)
document_pages (PK = document_id, page_number)   (หน้าในเอกสาร)
   └── evidence  ← composite FK สองชุด:
          (document_id, page_start) → document_pages(document_id, page_number)
          (document_id, page_end)   → document_pages(document_id, page_number)
curricula → field_values / list_items / learning_outcomes / credit_groups / subjects
   ทุกตัวมี evidence_id ชี้กลับไปที่หลักฐาน
publications → published_values / published_subjects /
               published_list_items / published_subject_prerequisites
```

* **`evidence` มี foreign key แบบหลายคอลัมน์ (composite)** ในไฟล์ `tables-pk-fk.txt`
  จึงเห็นชื่อ `evidence` ซ้ำหลายบรรทัด — **นั่นไม่ใช่ FK หลายเส้น** แต่เป็น FK
  สองข้อที่แต่ละข้อใช้สองคอลัมน์ (`schema-only.sql` บรรทัด 2030 และ 2038)
* ตาราง `published_*` ใช้ **คีย์ผสม** เช่น `published_subjects` มี PK คือ
  `(publication_id, course_id, code)` ไม่ใช่ `id` เดี่ยว
* **ระบบตอบคำถามไม่ได้อ่านตาราง `published_*` ตรง ๆ** มันอ่านผ่าน view
  `mko.v_live_values` และ `mko.v_live_subjects`
  (ยืนยันด้วยการค้นในอิมเมจ — `services/curriculum_facts.py`, `services/subjects.py`,
  `routes/documents.py`)

จำนวนแถวที่ควรรู้ `document_pages` 4,129 · `evidence` 787 · `field_values` 403 ·
`published_values` 501 · `published_subjects` 82 · `publications` 5 · `shadow_answers` 1,328

**ตารางที่ยังว่างเปล่า** `mko.programs` 0 · `mko.subjects` 0 · `mko.credit_groups` 0 ·
`mko.learning_outcomes` 0 · `mko.crawl_decisions` 0
→ มีโครงสร้างไว้แต่สายงานยังไม่ได้เติมข้อมูล **ห้ามวาดเป็นส่วนที่ทำงานอยู่**
(สังเกตว่า `curricula.program_id` ชี้ไป `programs` ซึ่งว่าง จึงเป็นค่า NULL)

---

## 6. วิธีอ่านไฟล์ให้ได้ ER Diagram เร็วที่สุด

1. เปิด `tables-pk-fk.txt` — ส่วนที่สองคือ PK ของทุกตาราง ส่วนที่สามคือ FK ทั้งหมด
   พร้อมคอลัมน์ "เมื่อลบแม่" (`CASCADE` / `SET NULL` / `NO ACTION`) ซึ่งคือ cardinality
   และกฎการลบที่ต้องแสดงในไดอะแกรม
2. ถ้าต้องการชนิดข้อมูลของคอลัมน์ ค้นในไฟล์ `schema-only.sql` ด้วยคำว่า
   `CREATE TABLE <schema>.<ชื่อตาราง> (`
3. ถ้าต้องการชื่อที่โค้ดใช้เรียกตาราง ดูไฟล์ใน `models/`

---

## 7. ยังยืนยันไม่ได้ในรอบนี้

| เรื่อง | สถานะ |
|---|---|
| ความหมายของแต่ละคีย์ในคอลัมน์ `web.site_courses.detail` (jsonb) | **ยังไม่ได้ทำรายการครบ** — อ่านจาก `05-frontend/src/pages/CourseDetail.jsx` ที่เป็นผู้ใช้ข้อมูลนี้ |
| ตาราง `recommendations` ถูกเขียนจากเส้นทางไหนบ้าง | พบว่า `services/rag.py` อ้างถึง แต่ไม่ได้ไล่ว่าเขียนเมื่อใด |
| view 10 ตัวของ `mko` นิยามอะไรบ้าง | นิยามอยู่ครบใน `schema-only.sql` แต่ยังไม่ได้สรุปเป็นภาษาคน |
| index และ constraint ของ `course_chunks` ที่ใช้ค้นเวกเตอร์ | อยู่ใน `schema-only.sql` แต่ไม่ได้ตรวจว่าใช้ชนิดใด (HNSW/IVFFlat) |
| ตารางสำรองสองตัว (`migration_007_user_backup`, `news_image_url_backup_20261012`) ลบได้หรือยัง | **ไม่ทราบ** ห้ามวาดเป็นส่วนของระบบ |
