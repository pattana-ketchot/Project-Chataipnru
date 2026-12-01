# พจนานุกรมข้อมูล — 12 ตารางหลัก

ระบบแนะนำหลักสูตรด้วย AI (SCI Advisor)

ตารางชุดนี้คือ 12 ตารางที่แสดงในแผนภาพ `er-onepage` ครอบคลุมทุกส่วนงานของระบบ
ทั้งระบบมี 30 ตาราง ส่วนที่เหลืออยู่ในภาคผนวก (`er-1-accounts` ถึง `er-5-publish`)

**ที่มาของข้อมูลในเอกสารนี้** ทุกคอลัมน์ ชนิดข้อมูล และข้อจำกัด คัดจาก DDL จริง

| ไฟล์ | ตารางที่ประกาศ |
|---|---|
| `db/schema.sql` | `users` `courses` `course_documents` `course_chunks` `chat_sessions` `chat_messages` |
| `db/migrations/001_mko_structured.sql` | `mko.extraction_runs` `mko.evidence` `mko.curricula` `mko.field_values` |
| `db/migrations/002_mko_review_publish.sql` | `mko.publications` `mko.published_values` |
| `db/migrations/007_web_auth.sql` | คอลัมน์ที่เพิ่มให้ `users` |

---

## ภาพรวมของตารางทั้ง 12

| # | ตาราง | หน้าที่ |
|---|---|---|
| 1 | `public.users` | จัดเก็บข้อมูลผู้ใช้งาน อีเมล บทบาท และสถานะบัญชี |
| 2 | `public.chat_sessions` | จัดเก็บข้อมูลรอบการสนทนาระหว่างผู้ใช้กับระบบ AI |
| 3 | `public.chat_messages` | จัดเก็บข้อความในแต่ละการสนทนา แยกตามผู้พูด |
| 4 | `public.courses` | จัดเก็บข้อมูลหลักสูตรและสาขาวิชา |
| 5 | `public.course_documents` | จัดเก็บข้อมูลไฟล์เอกสารหลักสูตร ผู้อัปโหลด และลายนิ้วมือไฟล์ |
| 6 | `public.course_chunks` | จัดเก็บชิ้นข้อความจากเอกสารและเวกเตอร์ 1024 มิติ สำหรับค้นคืนด้วย AI |
| 7 | `mko.publications` | จัดเก็บชุดการเผยแพร่ ผู้สั่งเผยแพร่ และเกณฑ์การคัดค่าที่จะเผยแพร่ |
| 8 | `mko.published_values` | จัดเก็บค่าหลักสูตรที่เผยแพร่แล้ว พร้อมเลขหน้าและข้อความต้นฉบับที่อ้างอิง |
| 9 | `mko.extraction_runs` | จัดเก็บรอบการสกัดข้อมูลจากเอกสารและสถานะการประมวลผล |
| 10 | `mko.evidence` | จัดเก็บหลักฐานและตำแหน่งหน้าเอกสารที่ได้จากการสกัด |
| 11 | `mko.curricula` | จัดเก็บโครงสร้างหลักสูตรที่สกัดได้ หนึ่งหลักสูตรต่อหนึ่งชุด |
| 12 | `mko.field_values` | จัดเก็บค่ารายฟิลด์ที่สกัดได้ พร้อมหลักฐานและสถานะการตรวจรับ |

---

## 1 · `public.users` — บัญชีผู้ใช้

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสบัญชี |
| `email` | citext | **UNIQUE**, NOT NULL | อีเมล ไม่สนตัวพิมพ์เล็กใหญ่ |
| `password_hash` | text | NOT NULL | รหัสผ่านที่เข้ารหัสแล้ว |
| `password_scheme` | text | NOT NULL | `bcrypt_sha256` หรือ `bcrypt` |
| `full_name` | text | NULL | ชื่อที่แสดง |
| `role` | text | NOT NULL | `admin` · `editor` · `user` |
| `status` | text | NOT NULL | `pending` · `approved` · `rejected` |
| `is_active` | boolean | NOT NULL | ปิดบัญชีโดยไม่ต้องลบข้อมูล |
| `is_admin` | boolean | NOT NULL | เงาของ `role` ทริกเกอร์ตั้งค่าให้ เขียนตรงไม่มีผล |
| `email_verified_at` | timestamptz | NULL | เวลายืนยันอีเมล |
| `last_login_at` | timestamptz | NULL | เข้าใช้ล่าสุด |
| `failed_login_count` | smallint | NOT NULL | นับการเข้าผิด |
| `locked_until` | timestamptz | NULL | ล็อกบัญชีถึงเมื่อไหร่ |
| `created_at` · `updated_at` | timestamptz | NOT NULL | เวลาสร้างและแก้ไข |

> บัญชีใหม่เป็น `pending` เสมอ ต้องเปลี่ยนเป็น `approved` จึงเข้าส่วนผู้ดูแลได้

---

## 2 · `public.chat_sessions` — รอบการสนทนา

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสบทสนทนา |
| `user_id` | uuid | **FK** → `users` · NOT NULL · CASCADE | เจ้าของบทสนทนา |
| `started_at` | timestamptz | NOT NULL | เวลาเริ่ม |
| `ended_at` | timestamptz | NULL | ว่าง = ยังไม่จบ |

---

## 3 · `public.chat_messages` — ข้อความในบทสนทนา

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสข้อความ |
| `session_id` | uuid | **FK** → `chat_sessions` · NOT NULL · CASCADE | อยู่ในบทสนทนาไหน |
| `role` | text | NOT NULL · CHECK | `user` · `assistant` · `system` |
| `content` | text | NOT NULL | เนื้อข้อความ |
| `created_at` | timestamptz | NOT NULL | ใช้เรียงลำดับข้อความ |

---

## 4 · `public.courses` — หลักสูตร

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสหลักสูตร |
| `code` | text | **UNIQUE**, NULL | รหัสของคณะ มีหรือไม่มีก็ได้ แต่ถ้ามีห้ามซ้ำ |
| `title` | text | NOT NULL | ชื่อหลักสูตร |
| `provider` | text | NULL | หน่วยงานที่จัดหลักสูตร |
| `summary` | text | NULL | สรุปย่อ |
| `mode` | text | NULL | รูปแบบการเรียน |
| `duration_weeks` · `price` | numeric | NULL | ระยะเวลาและค่าใช้จ่าย |
| `currency` | text | NULL | สกุลเงิน |
| `tags` | jsonb | NOT NULL | ป้ายกำกับ |
| `is_active` | boolean | NOT NULL | ซ่อนหลักสูตรที่ปิดรับโดยไม่ลบ |
| `created_at` · `updated_at` | timestamptz | NOT NULL | เวลาสร้างและแก้ไข |

---

## 5 · `public.course_documents` — ไฟล์เอกสารหลักสูตร

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสไฟล์ |
| `course_id` | uuid | **FK** → `courses` · NOT NULL · CASCADE | เป็นเอกสารของหลักสูตรไหน |
| `original_filename` | text | NOT NULL | ชื่อไฟล์เดิม ใช้แสดงเป็นที่มาของคำตอบ |
| `file_sha256` | text | NOT NULL · UNIQUE คู่กับ `course_id` | ลายนิ้วมือไฟล์ กันอัปโหลดซ้ำ |
| `storage_path` | text | NOT NULL | ที่เก็บจริงบนดิสก์ |
| `page_count` | integer | NULL | จำนวนหน้า |
| `extraction_status` | text | NOT NULL | `pending` · `processing` · `done` · `failed` |
| `extraction_error` | text | NULL | ข้อความผิดพลาดถ้ามี |
| `uploaded_by` | uuid | **FK** → `users` · **NULL** | ว่างได้ — ไฟล์ที่นำเข้าด้วยสคริปต์ไม่มีเจ้าของ |
| `uploaded_at` | timestamptz | NOT NULL | เวลาอัปโหลด |

---

## 6 · `public.course_chunks` — ชิ้นข้อความและเวกเตอร์

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสชิ้นข้อความ |
| `course_id` | uuid | **FK** → `courses` · NOT NULL | มาจากหลักสูตรไหน |
| `document_id` | uuid | **FK** → `course_documents` · NOT NULL | มาจากไฟล์ไหน |
| `chunk_index` | integer | NOT NULL · UNIQUE คู่กับ `document_id` | ลำดับชิ้นในไฟล์ |
| `page_number` | integer | NULL | อยู่หน้าไหน ใช้อ้างอิงในคำตอบ |
| `content` | text | NOT NULL | ข้อความของชิ้นนั้น |
| `token_count` | integer | NULL | ขนาดของชิ้น |
| `embedding` | **vector(1024)** | NOT NULL | ตัวเลขแทนความหมาย ใช้ค้นด้วยความหมาย |
| `metadata` | jsonb | NOT NULL | ข้อมูลประกอบ |

> คอลัมน์ `embedding` คือหัวใจของการค้นคืน ระบบแปลงคำถามเป็นเวกเตอร์แล้วหาชิ้นที่ใกล้เคียงที่สุด

---

## 7 · `mko.publications` — รอบการเผยแพร่

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสรอบเผยแพร่ |
| `published_at` | timestamptz | NOT NULL | เวลาเผยแพร่ |
| `published_by` | text | NOT NULL · ห้ามว่าง | ใครสั่งเผยแพร่ |
| `policy` | text | NOT NULL · CHECK | `verified_any` หรือ `verified_human_only` |
| `parser_version` | text | NOT NULL | รุ่นตัวสกัดที่ใช้ในรอบนั้น |
| `summary` | jsonb | NOT NULL | สรุปผลการเผยแพร่ |

---

## 8 · `mko.published_values` — ค่าที่เผยแพร่แล้ว

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `publication_id` | uuid | **PK, FK** → `publications` | อยู่ในรอบเผยแพร่ไหน |
| `course_id` | uuid | **PK, FK** → `courses` | เป็นค่าของหลักสูตรไหน |
| `field_key` | text | **PK** | ชื่อฟิลด์ |
| `value_text` · `value_int` | text · integer | NULL · CHECK ต้องมีอย่างน้อยหนึ่งช่อง | ค่าที่เผยแพร่ |
| `document_id` | uuid | **FK** → `course_documents` · NOT NULL | มาจากไฟล์ไหน |
| `source_filename` | text | NOT NULL | ชื่อไฟล์ที่แสดงให้ผู้ใช้เห็น |
| `page_start` · `page_end` | integer | NOT NULL · CHECK `page_end >= page_start` | เลขหน้าอ้างอิง |
| `quote` | text | NOT NULL · ห้ามว่าง | ข้อความต้นฉบับที่ยกมา |
| `reviewed_by` | text | NOT NULL | ใครเป็นคนตรวจรับ |

> ตารางนี้คือเหตุผลที่คำตอบของระบบบอกได้เสมอว่ามาจากไฟล์ไหนหน้าไหน

---

## 9 · `mko.extraction_runs` — รอบการสกัดข้อมูล

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสรอบสกัด |
| `document_id` | uuid | **FK** → `course_documents` · NOT NULL · CASCADE | สกัดจากไฟล์ไหน |
| `parser_version` | text | NOT NULL | รุ่นตัวสกัด |
| `template_type` | text | NOT NULL · CHECK | `tqf2` · `std2565` · `brief` · `web_page` · `unknown` |
| `status` | text | NOT NULL · CHECK | `running` · `done` · `failed` |
| `summary` | jsonb | NOT NULL | สรุปผลรอบนั้น |
| `error` | text | NULL | ข้อความผิดพลาดถ้ามี |
| `started_at` · `finished_at` | timestamptz | NOT NULL · NULL | เวลาเริ่มและจบ |

---

## 10 · `mko.evidence` — หลักฐานอ้างอิง

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสหลักฐาน |
| `run_id` | uuid | **FK** → `extraction_runs` · NOT NULL · CASCADE | ได้จากรอบสกัดไหน |
| `document_id` | uuid | **FK ร่วม** → `document_pages` · NOT NULL | ชี้เอกสารต้นฉบับ |
| `page_start` · `page_end` | integer | **FK ร่วม** · NOT NULL · CHECK | ชี้หน้าที่เป็นหลักฐาน |
| `section_id` | uuid | **FK** → `document_sections` · NULL · SET NULL | อยู่ในหัวข้อไหน |
| `quote` | text | NOT NULL · ห้ามว่าง | ข้อความที่ยกมาจากเอกสาร |
| `method` | text | NOT NULL · CHECK | `regex` · `table_parser` · `list_parser` · `llm_span` · `manual` |
| `created_at` | timestamptz | NOT NULL | เวลาสร้าง |

---

## 11 · `mko.curricula` — โครงสร้างหลักสูตรที่สกัดได้

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสชุดข้อมูล |
| `course_id` | uuid | **FK UNIQUE** → `courses` · NOT NULL | **หนึ่งหลักสูตรต่อหนึ่งชุด** |
| `program_id` | uuid | **FK** → `programs` · NULL | ผูกกับชื่อหลักสูตรกลาง |
| `edition_year_be` | smallint | NULL · CHECK 2500–2700 | ปี พ.ศ. ของเล่ม |
| `revision_type` | text | NULL · CHECK | `new` หรือ `revised` |
| `primary_document_id` | uuid | **FK** → `course_documents` · NULL | เอกสารหลักของชุดนี้ |
| `degree_name_th` · `degree_abbr_th` | text | NULL | ชื่อและตัวย่อปริญญา |
| `total_credits` | smallint | NULL · CHECK 1–400 | หน่วยกิตรวม |
| `study_years` | numeric(3,1) | NULL | จำนวนปีที่เรียน |
| `status` | text | NOT NULL · CHECK | `draft` · `in_review` · `published` |
| `published_at` | timestamptz | NULL | เวลาเผยแพร่ |
| `created_at` · `updated_at` | timestamptz | NOT NULL | เวลาสร้างและแก้ไข |

---

## 12 · `mko.field_values` — ค่ารายฟิลด์ที่สกัดได้

| คอลัมน์ | ชนิด | ข้อจำกัด | ความหมาย |
|---|---|---|---|
| `id` | uuid | **PK** | รหัสค่า |
| `curriculum_id` | uuid | **FK** → `curricula` · NOT NULL · CASCADE | เป็นค่าของหลักสูตรไหน |
| `run_id` | uuid | **FK** → `extraction_runs` · NOT NULL · CASCADE | ได้จากรอบสกัดไหน |
| `document_id` | uuid | **FK** → `course_documents` · NOT NULL · CASCADE | มาจากไฟล์ไหน |
| `field_key` | text | NOT NULL | ชื่อฟิลด์ เช่น หน่วยกิตรวม |
| `value_text` · `value_int` | text · integer | NULL | ค่าที่สกัดได้ |
| `status` | text | NOT NULL · CHECK | `candidate` · `needs_review` · `verified` · `rejected` · `not_found` · `not_applicable` |
| `reason` | text | NULL | เหตุผลประกอบสถานะ |
| `confidence` | numeric(4,3) | NULL · CHECK 0–1 | ความมั่นใจของตัวสกัด |
| `evidence_id` | uuid | **FK** → `evidence` · **NULL** | ว่างได้เฉพาะเมื่อ `status` เป็น `not_found` หรือ `not_applicable` |
| `reviewed_by` · `reviewed_at` | text · timestamptz | NULL · CHECK | ต้องมีผู้ตรวจเมื่อ `status` เป็น `verified` |
| `created_at` | timestamptz | NOT NULL | เวลาสร้าง |

---

## สรุปความสัมพันธ์ทั้ง 15 เส้น

| จาก | ไป | จำนวน | เหตุผล |
|---|---|---|---|
| users | chat_sessions | 1 : N | `user_id` NOT NULL |
| chat_sessions | chat_messages | 1 : N | `session_id` NOT NULL |
| users | course_documents | **0..1 : N** | `uploaded_by` ไม่มี NOT NULL |
| courses | course_documents | 1 : N | `course_id` NOT NULL |
| courses | course_chunks | 1 : N | `course_id` NOT NULL |
| course_documents | course_chunks | 1 : N | `document_id` NOT NULL |
| course_documents | extraction_runs | 1 : N | `document_id` NOT NULL |
| course_documents | published_values | 1 : N | `document_id` NOT NULL |
| courses | curricula | **1 : 0..1** | `course_id` NOT NULL **UNIQUE** |
| courses | published_values | 1 : N | `course_id` เป็นส่วนหนึ่งของ PK |
| publications | published_values | 1 : N | `publication_id` เป็นส่วนหนึ่งของ PK |
| extraction_runs | evidence | 1 : N | `run_id` NOT NULL |
| extraction_runs | field_values | 1 : N | `run_id` NOT NULL |
| curricula | field_values | 1 : N | `curriculum_id` NOT NULL |
| evidence | field_values | **0..1 : N** | `evidence_id` ไม่มี NOT NULL |

**ไม่มีความสัมพันธ์แบบหลายต่อหลายในชุดนี้** ของทั้งระบบมีหนึ่งคู่คือ `mko.field_value_evidence` ซึ่งเป็นตารางเชื่อมระหว่าง `field_values` กับ `evidence` อยู่ในภาคผนวกภาพที่ 4ก
