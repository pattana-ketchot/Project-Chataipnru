# ER Diagram ชุดนำเสนอ — สรุปหลักฐานที่ใช้ตรวจ

จัดทำ 1 พ.ย. 2569 · แบ่งเป็น 6 ภาพเพราะข้อมูลแน่นเกินกว่าจะอ่านได้ในภาพเดียว

| ไฟล์ | ขอบเขต | ตาราง |
|---|---|---|
| `er-1-accounts` | บัญชีและบทสนทนา | `public` 8 ตาราง + ภาคผนวก 1 |
| `er-2-documents` | หลักสูตรและคลังเอกสาร | `public` 4 + `mko` 1 |
| `er-3-extraction` | การสกัดข้อมูลจากเอกสาร | `mko` 5 |
| `er-4a-values` | ค่าที่สกัดได้รายฟิลด์ | `mko` 2 |
| `er-4b-items` | รายการ หมวดหน่วยกิต รายวิชา ผลลัพธ์ | `mko` 4 |
| `er-5-publish` | การตรวจรับและเผยแพร่ | `mko` 5 |

แต่ละภาพมีทั้ง `.png` (ความละเอียด 2 เท่า) และ `.svg` ต้นฉบับแก้ได้
สคริปต์ที่สร้างภาพคือ `1_accounts.py` … `5_publish.py` ใช้ตัววาดร่วมกันที่ `_draw_er.py`

```bash
python -I 1_accounts.py && python -I _svg2png.py
```

## หลักฐานที่ใช้

ทุกคอลัมน์ ชนิดข้อมูล และข้อจำกัด คัดจากไฟล์ DDL ในที่เก็บโค้ดนี้

| ไฟล์ | ตารางที่ประกาศ |
|---|---|
| `db/schema.sql` | `users` `user_profiles` `user_requirements` `courses` `course_documents` `course_chunks` `chat_sessions` `chat_messages` `recommendations` `chat_answer_cache` |
| `db/migrations/001_mko_structured.sql` | `mko.document_pages` `mko.extraction_runs` `mko.document_sections` `mko.evidence` `mko.programs` `mko.curricula` `mko.field_values` `mko.field_value_evidence` `mko.list_items` `mko.credit_groups` `mko.subjects` `mko.learning_outcomes` |
| `db/migrations/002_mko_review_publish.sql` | `mko.review_decisions` `mko.publications` `mko.published_values` `mko.published_list_items` `mko.shadow_answers` |
| `db/migrations/006_web_identity_mapping.sql` | คอลัมน์ `users.supabase_user_id` |
| `db/migrations/007_web_auth.sql` | คอลัมน์ที่เพิ่มให้ `users` · `auth_sessions` · `auth_tokens` · `migration_007_user_backup` |

## วิธีอ่านจำนวนความสัมพันธ์

ใช้สัญลักษณ์ Crow's Foot เหมือนกันทุกภาพ อ่านจาก constraint จริงเท่านั้น

| สัญลักษณ์ | ความหมาย | อ่านจาก |
|---|---|---|
| ขีดสองขีด | หนึ่งเดียว | FK ชี้ไปคอลัมน์ที่เป็น PK และคอลัมน์ FK เป็น `NOT NULL` |
| ขีดกับวงกลม | ไม่มีหรือมีหนึ่ง | คอลัมน์ FK ไม่มี `NOT NULL` หรือฝั่งลูกมี PK/UNIQUE บนคอลัมน์นั้น |
| ตีนกากับวงกลม | ไม่มีหรือมีหลาย | ฝั่งลูกไม่มี UNIQUE บนคอลัมน์ FK |

ตัวอย่างที่ต้องดู constraint ไม่ใช่ชื่อคอลัมน์

- `user_profiles.user_id` เป็น **PK และ FK พร้อมกัน** ผู้ใช้หนึ่งคนจึงมีโปรไฟล์ได้ไม่เกินหนึ่ง
- `recommendations.session_id` **ไม่มี `NOT NULL`** และเป็น `ON DELETE SET NULL` ฝั่ง `chat_sessions` จึงเป็น "ไม่มีหรือมีหนึ่ง" ต่างจาก `user_id` และ `course_id` ในตารางเดียวกัน
- `curricula.course_id` เป็น `NOT NULL UNIQUE` หลักสูตรหนึ่งแถวจึงมีข้อมูลที่สกัดได้ไม่เกินหนึ่งชุด
- `course_chunks` มี `UNIQUE (document_id, chunk_index)` แต่ไม่ได้ unique ที่ `document_id` เดี่ยว ๆ จึงยังเป็น "ไม่มีหรือมีหลาย"
- `mko.evidence` อ้าง `mko.document_pages` ด้วยคีย์ร่วม **สองชุด** คือ `(document_id, page_start)` และ `(document_id, page_end)` วาดรวมเป็นเส้นเดียวพร้อมคำกำกับ
- `credit_groups.parent_id` และ `learning_outcomes.parent_id` อ้างตารางตัวเอง เขียนไว้ในแถวของตารางแทนการลากเส้นวน

## ตารางที่หน้าเว็บปัจจุบันไม่ได้ใช้

ตรวจจากโค้ด ไม่ได้สรุปจากการมีตาราง

- `user_profiles` · `user_requirements` · `recommendations` — มีเพียง `POST /recommend` (`backend/app/api/routes/recommend.py:22` ใช้ `get_current_user` จึงต้องมีโทเคน) ที่เรียก `backend/app/services/rag.py` ซึ่งอ่านและเขียนสามตารางนี้ หน้าเว็บเรียก `/api/recommend-major` ที่ไปที่ `backend/app/services/program_match.py` และไม่เขียนสามตารางนี้
- `public.users` **ไม่ใช่ระบบสมาชิกสาธารณะ** — `backend/app/services/web_compat.py:39-60` สร้างบัญชีกลาง `public-web@stpnru.local` ให้อัตโนมัติ และ `Caddyfile:20-21` rewrite `/api/chat` ไปที่ `/chat-web` ซึ่งใช้บัญชีนั้น แถวใน `chat_sessions` และ `chat_messages` ที่มาจากหน้าเว็บจึงเป็นของบัญชีเดียวกันทั้งหมด ไม่ได้แยกตามคน
- `migration_007_user_backup` — ตารางสำรองก่อนย้ายระบบสิทธิ์ อยู่ในภาคผนวกของภาพที่ 1
- `public.chat_answer_cache` — ไม่มี FK ไปตารางใดเลย วางแยกในภาพที่ 2 พร้อมคำกำกับ

## ข้อที่ยืนยันไม่ได้ในรอบนี้

1. **ไม่ได้ดัมพ์ DDL จาก production ใหม่** ใช้ไฟล์ DDL ในที่เก็บโค้ดตามที่สั่งว่าให้ใช้หลักฐานเดิมก่อน ถ้ามีการแก้ฐานจริงด้วยมือนอก migration ภาพชุดนี้จะไม่เห็น การตรวจ production เมื่อ 1 พ.ย. 2569 พบว่าจำนวนตารางจริง 43 มากกว่าที่ DDL ในที่เก็บโค้ดประกาศไว้ 39 ส่วนต่างอยู่ในสกีมา `mko` ซึ่งยังไม่ได้ไล่ทีละตาราง
2. **คอลัมน์ `users.supabase_user_id` ถูกตัดออกจากภาพ** ตามที่สั่ง คอลัมน์นี้มีอยู่จริงใน DDL (`006_web_identity_mapping.sql`) พร้อม unique index แบบมีเงื่อนไข ภาพจึงไม่ตรงกับ DDL ที่จุดนี้จุดเดียว
3. **สกีมา `web` 5 ตาราง** (`web.site_courses` `web.news` `web.external_news` `web.knowledge_articles` `web.ai_settings` จาก `005_web_schema.sql`) และ `public.llm_usage_daily` (`008`) ยังไม่ได้อยู่ในภาพชุดนี้ เพราะไม่ได้อยู่ในสามส่วนงานที่สั่งไว้ ถ้าต้องใช้ต้องทำเพิ่มอีกภาพ
