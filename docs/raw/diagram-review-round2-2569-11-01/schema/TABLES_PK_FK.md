# ตาราง · PK · FK · UNIQUE ที่ประกาศใน SQL ของ repository

สกัดจาก `db/schema.sql` และ `db/migrations/*.sql` ด้วยการอ่านข้อความ

> **นี่ไม่ใช่จำนวนตารางใน production** เป็นสิ่งที่ประกาศไว้ในไฟล์เท่านั้น
> ตารางที่มีอยู่จริงบน production แต่ไม่มี `CREATE TABLE` ใน repository
> จะไม่ปรากฏที่นี่ — ดู `SCHEMA_GAPS.md`

| schema | จำนวนตาราง |
|---|---|
| `mko` | 20 |
| `public` | 14 |
| `web` | 5 |
| **รวม** | **39** |

คีย์นอกที่ประกาศไว้ **67 รายการ** (รวมคีย์นอกแบบผสมที่แสดงชื่อคอลัมน์ในวงเล็บ)

## schema `mko`

| ตาราง | PK | FK | UNIQUE |
|---|---|---|---|
| `crawl_decisions` | id | `crawl_source_id -> mko.crawl_sources(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE SET NULL` | - |
| `crawl_sources` | id | `document_id -> public.course_documents(id) ON DELETE SET NULL` | `(source_url)` |
| `credit_groups` | id | `curriculum_id -> mko.curricula(id) ON DELETE CASCADE`<br>`run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`parent_id -> mko.credit_groups(id) ON DELETE CASCADE`<br>`evidence_id -> mko.evidence(id)` | - |
| `curricula` | id | `course_id -> public.courses(id) ON DELETE CASCADE`<br>`program_id -> mko.programs(id)`<br>`primary_document_id -> public.course_documents(id)` | `(program_id, edition_year_be)` |
| `document_pages` | document_id, page_number | `document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `document_sections` | id | `run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `evidence` | id | `run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`section_id -> mko.document_sections(id) ON DELETE SET NULL`<br>`(document_id, page_start) -> mko.document_pages(document_id, page_number) ON DELETE CASCADE`<br>`(document_id, page_end) -> mko.document_pages(document_id, page_number) ON DELETE CASCADE` | - |
| `extraction_runs` | id | `document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `field_value_evidence` | field_value_id, evidence_id | `field_value_id -> mko.field_values(id) ON DELETE CASCADE`<br>`evidence_id -> mko.evidence(id) ON DELETE CASCADE` | - |
| `field_values` | id | `curriculum_id -> mko.curricula(id) ON DELETE CASCADE`<br>`run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE CASCADE`<br>`evidence_id -> mko.evidence(id)` | - |
| `learning_outcomes` | id | `curriculum_id -> mko.curricula(id) ON DELETE CASCADE`<br>`run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`parent_id -> mko.learning_outcomes(id) ON DELETE CASCADE`<br>`evidence_id -> mko.evidence(id)` | - |
| `list_items` | id | `curriculum_id -> mko.curricula(id) ON DELETE CASCADE`<br>`run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE CASCADE`<br>`evidence_id -> mko.evidence(id)` | `(run_id, item_type, seq)` |
| `programs` | id | - | `(name_th, degree_level)` |
| `publications` | id | - | - |
| `published_list_items` | publication_id, course_id, item_type, seq | `publication_id -> mko.publications(id) ON DELETE CASCADE`<br>`course_id -> public.courses(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `published_values` | publication_id, course_id, field_key | `publication_id -> mko.publications(id) ON DELETE CASCADE`<br>`course_id -> public.courses(id) ON DELETE CASCADE`<br>`document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `review_decisions` | id | `document_id -> public.course_documents(id) ON DELETE CASCADE` | - |
| `schema_migrations` | version | - | - |
| `shadow_answers` | id | `publication_id -> mko.publications(id) ON DELETE SET NULL` | - |
| `subjects` | id | `curriculum_id -> mko.curricula(id) ON DELETE CASCADE`<br>`run_id -> mko.extraction_runs(id) ON DELETE CASCADE`<br>`credit_group_id -> mko.credit_groups(id) ON DELETE SET NULL`<br>`listing_evidence_id -> mko.evidence(id)`<br>`description_evidence_id -> mko.evidence(id)` | `(run_id, code)` |

## schema `public`

| ตาราง | PK | FK | UNIQUE |
|---|---|---|---|
| `chat_answer_cache` | question_key | - | - |
| `chat_messages` | id | `session_id -> chat_sessions(id) ON DELETE CASCADE` | - |
| `chat_sessions` | id | `user_id -> users(id) ON DELETE CASCADE` | - |
| `course_chunks` | id | `course_id -> courses(id) ON DELETE CASCADE`<br>`document_id -> course_documents(id) ON DELETE CASCADE` | `(document_id, chunk_index)` |
| `course_documents` | id | `course_id -> courses(id) ON DELETE CASCADE`<br>`uploaded_by -> users(id)` | `(course_id, file_sha256)` |
| `courses` | id | - | `(code)` |
| `auth_sessions` | id | `user_id -> public.users(id) ON DELETE CASCADE` | `(token_hash)` |
| `auth_tokens` | id | `user_id -> public.users(id) ON DELETE CASCADE` | `(token_hash)` |
| `llm_usage_daily` | day, event | - | - |
| `migration_007_user_backup` | user_id | `user_id -> public.users(id) ON DELETE CASCADE` | - |
| `recommendations` | id | `user_id -> users(id) ON DELETE CASCADE`<br>`course_id -> courses(id) ON DELETE CASCADE`<br>`session_id -> chat_sessions(id) ON DELETE SET NULL` | - |
| `user_profiles` | user_id | `user_id -> users(id) ON DELETE CASCADE` | - |
| `user_requirements` | id | `user_id -> users(id) ON DELETE CASCADE` | - |
| `users` | id | - | `(email)` |

## schema `web`

| ตาราง | PK | FK | UNIQUE |
|---|---|---|---|
| `ai_settings` | id | `updated_by -> public.users(id) ON DELETE SET NULL` | - |
| `external_news` | id | - | `(detail_url)` |
| `knowledge_articles` | id | `created_by -> public.users(id) ON DELETE SET NULL`<br>`updated_by -> public.users(id) ON DELETE SET NULL` | - |
| `news` | id | `created_by -> public.users(id) ON DELETE SET NULL`<br>`updated_by -> public.users(id) ON DELETE SET NULL` | - |
| `site_courses` | id | `course_id -> public.courses(id) ON DELETE SET NULL`<br>`created_by -> public.users(id) ON DELETE SET NULL`<br>`updated_by -> public.users(id) ON DELETE SET NULL` | - |

