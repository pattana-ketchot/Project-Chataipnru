# รายการแก้รอบที่ 2 — ตอบผลตรวจของ Codex

วันที่ 1 พฤศจิกายน 2569 · แก้เอกสารและไดอะแกรมเท่านั้น **ไม่แตะระบบ ไม่ deploy ไม่รันทดสอบชุดใหญ่**

ผลตรวจที่ตอบ: `DIAGRAM_REVIEW_CODEX_2569-11-01.md`

## สรุป

**ทุกข้อที่ผลตรวจทักมา ตรวจกับโค้ดแล้วพบว่าถูกต้อง ไม่มีข้อใดที่โต้แย้ง**
แก้ไปทั้งหมด **13 ไฟล์ต้นฉบับ** และพบเพิ่มอีก 2 เรื่องที่ผลตรวจยังไม่ได้ทัก

---

## ข้อ 1 · ภาพไม่ตรงกับต้นฉบับ

**ยอมรับ** ภาพทั้งหมดถูกสร้างใหม่จากต้นฉบับสุดท้าย หลังแก้ข้ออื่นเสร็จแล้ว
ไฟล์ `IMAGE_FINGERPRINT.md` เก็บ SHA-256 ของทั้ง `.puml` และภาพที่สร้างจากมัน
เพื่อให้ยืนยันได้ว่าคู่ไหนสร้างจากต้นฉบับใด **ไม่ใช้วันที่แก้ไฟล์เป็นเครื่องยืนยัน**

**ต้นฉบับชุดเดียว** `docs/diagrams/slides/` เป็นต้นฉบับเชิงโครงสร้างชุดเดียว
ใช้ทั้งสไลด์และรูปเล่ม ชุด `diagrams-report/` เดิมถูกประกาศเลิกใช้
README ที่เคยเขียนว่า "ต่างกันแค่ป้ายบนเส้น" ถูกแก้แล้ว

## ข้อ 2 · หลักฐานหน้าผู้ใช้อ้าง Next.js เก่า

**ยอมรับ** หลักฐานเดิมอ้าง `frontend/app/` ซึ่งเป็นคอนเทนเนอร์ของเดิมที่เว็บจริงไม่ได้ใช้

| ตรวจใหม่จาก | ผล |
|---|---|
| `D:/workspace/LastProject/vite.config.js` | เว็บจริงเป็น React + Vite อยู่คนละ repository |
| `src/App.jsx` | **เส้นทางสาธารณะ 14 เส้นทาง** — `/` `/find-major` (+step2,3,4,result) `/courses` `/courses/:id` `/compare` `/compare/result` `/careers` `/chat` `/sci-connect` `/sci-connect/:slug` |
| `src/App.jsx` | **เส้นทางผู้ดูแล 15 เส้นทาง** ทั้งหมดอยู่ใต้ `/admin/*` รวม `/admin/login` `/admin/register` `/admin/reset-password` |
| `grep /api/ ใน src/` | เรียก 40 เส้นทาง · `/api/auth/*` ถูกเรียกจาก `lib/adminAuth.js` `lib/apiAuth.js` และหน้าใต้ `pages/Admin/` **เท่านั้น** |

**สรุป** การตัดระบบสมาชิกออกจาก use case ผู้ใช้ทั่วไป **ถูกต้อง** และตอนนี้มีหลักฐานที่ถูกต้องรองรับ
การเข้าสู่ระบบมีเฉพาะฝั่งผู้ดูแล ไม่ได้แปลว่าลบระบบบัญชีออกจากระบบจริง — ตาราง `users`
`user_profiles` `user_requirements` และ API ยังอยู่ครบ

**พบเพิ่ม** หน้าเว็บมี `/careers` เรียก `/api/career-lists` ซึ่ง use case เดิมตกไป **เพิ่มแล้ว**

## ข้อ 3 · หมายเลข DFD ไม่ตรงกัน

**ยอมรับ** ทำทะเบียนกลางที่ `docs/diagrams/slides/DFD_REGISTER.md` แล้วแก้ทั้ง 6 ภาพให้ใช้ทะเบียนเดียวกัน

| ภาพ | เดิม | ใหม่ |
|---|---|---|
| `dfd-level1` | `D1` = ข้อมูลหลักสูตรที่เผยแพร่ | `D6` |
| `dfd-level1` | `D3` = ข่าว | `D10` |
| `dfd-level1` | `D4` = แคชคำตอบและบทสนทนา (กล่องเดียว) | แยกเป็น `D3` บทสนทนา · `D4` แคชคำตอบ |
| `dfd-level1` | ไม่มี `D5` `D8` | เพิ่มทั้งสอง |
| `dfd-level1a` | `P4` `P5` `P6` | `P5` `P6` `P7` |
| `dfd-level1a` | ข่าวเขียนลง `D5` | เขียนลง `D10` (`jobs/sync_sci_news.py:28-33`) |
| `dfd-level1b` | `P7` `P8` `P9` | `OP1` `OP2` `OP3` |
| ทุกภาพ | ผู้กระทำไม่มีรหัส | `E1`–`E5` |

**เรื่อง balancing** ผลตรวจเสนอสองทาง ผมเลือกทางที่สอง — ประกาศให้ `dfd-level1b`
เป็น **ภาพงานปฏิบัติการ ไม่ใช่การแตก `process 0`** จึงใช้รหัส `OP` และมี `E5 ผู้ดูแลเซิร์ฟเวอร์`
ที่ไม่อยู่ใน Context ได้โดยไม่ผิดกฎ balancing ระบุไว้ใน caption ของทั้งสองภาพ

**`dfd-level2-p2`** แก้ตามที่ทัก — ของเดิมเป็นสายเดียวไม่มีทางออก เพิ่ม

- ทางออกสู่ผู้ใช้ **3 ทาง** ก่อนถึงขั้นสร้างคำตอบ — ตอบจากฐานตรวจรับ · ตอบจากแคช · ถามกลับ
- เส้นแหล่งข้อมูลครบทุกขั้น (`D2` `D3` `D4` `D6` `D8`) และเส้นไป–กลับกับ Gemini
- ยุบ `P2.5 grounding/สร้างคำตอบ` กับ `P2.6 ตรวจหลักฐาน` เป็นขั้นเดียว เพราะอยู่ในรอบเดียวกันของโค้ด

## ข้อ 4 · เส้นทางสำรอง AI ผิดจากเงื่อนไขจริง

**ยอมรับ ตรวจแล้วตรงตามที่ทัก**

```
services/chat.py:1834   allow_fallback = status != "answered"
services/chat.py:2172   **no_fallback_kwargs(connector, p.allow_fallback)
services/chat.py:2331   **no_fallback_kwargs(connector, p.allow_fallback)
services/llm_client.py:55-66   คืน {"allow_fallback": False} เมื่อ allow เป็นเท็จ
services/llm_client.py:48-52   FALLBACK_DECLINED — ข้อความที่ผู้ใช้ได้รับแทน
```

**แก้แล้ว 2 ภาพ**

- `rag-pipeline` เปลี่ยนขั้นเดียวเป็นเงื่อนไขสองทาง — คำตอบที่อ้างอิงเอกสาร **ห้ามใช้ตัวสำรอง**
- `sequence-ai-chat` เพิ่มสาขา `ล้มก่อนตัวอักษรแรก แต่ status = answered` ที่จบด้วยข้อความให้ลองถามใหม่

**ตัดแท็ก `qwen2.5:3b` ออกจากภาพ** เพราะยังยืนยันรุ่นที่ production ใช้ไม่ได้

**`architecture` เรื่อง bge-m3** แก้จาก "ใช้ทุกคำขอ" เป็น **"เฉพาะขั้นที่ต้องค้นด้วยความหมาย"**
และเลิกเขียนว่า `vector(1024)` ทำให้เปลี่ยนโมเดลไม่ได้ — เปลี่ยนได้ แต่ต้องแก้มิติคอลัมน์
และสร้างเวกเตอร์ทั้งคลังใหม่

**`dfd-level1` เรื่องการเปรียบเทียบ** เพิ่มเส้น `D6 -> P4` แล้ว
ที่มา: `services/program_compare.py:66` ระบุว่าค่ามาจาก `mko.v_live_values` ที่คนตรวจแล้ว
caption บอกชัดว่าไม่ได้สกัดผ่านโมเดลทุกช่อง

## ข้อ 5 · Architecture วางตัวดึงข่าวผิดส่วน

**ยอมรับ และพบว่าเรื่องจริงซับซ้อนกว่าที่ทัก**

| ส่วน | ความจริง | หลักฐาน |
|---|---|---|
| ตัวดึงข่าว | งานตามเวลาในโค้ด backend | `backend/app/jobs/sync_sci_news.py:28-33` `insert into web.external_news` |
| ตัวเสิร์ฟข่าวที่เว็บจริงใช้ | **backend** `/site/external-news` อ่าน `web.external_news` | `routes/site.py:144-152` |
| `webapi/api/sci-connect-news.js` | อ่านจาก **Supabase** ไม่ใช่ PostgreSQL | บรรทัด 5 `import { createClient } from '@supabase/supabase-js'` · บรรทัด 28 `.from('external_news')` |
| เว็บจริงเรียกเส้นทางนี้ไหม | **ไม่เรียก** | `grep` ทั้ง `LastProject/src` ไม่พบ `/api/sci-connect-news` เลย — เรียก `/api/site/external-news` แทน |

**แก้ในภาพ** แยกกล่อง "งานตามเวลา sync_sci_news" ออกมาเป็นตัวที่ต่อไปเว็บคณะและเขียนฐาน
ส่วน `webapi` เหลือหน้าที่แปลงตัวตนผู้ใช้กับเส้นทางข่าวของเดิม และเพิ่มกล่อง
**Supabase (ระบบเดิม)** เป็นปลายทางของเส้นทางข่าวเดิม พร้อมกำกับว่าเว็บปัจจุบันไม่เรียก

> นี่คือสิ่งที่ผลตรวจยังไม่ได้ทัก — **ภาพก่อนหน้าไม่มี Supabase เลย** ทั้งที่
> `docker-compose.prod.yml` ยังส่ง `VITE_SUPABASE_URL` ให้ `webapi` อยู่
> ยังไม่ได้ยืนยันว่าอิมเมจที่รันจริงมีโค้ดนี้หรือไม่

**แก้ถ้อยคำ caddy** จาก "ตัวเดียวที่ออกอินเทอร์เน็ต" เป็น **"ทางเข้าเดียวจากภายนอก"**
caption ระบุว่า backend เรียก Gemini และงานข่าวดึงจากเว็บคณะเอง

**จำนวนคอนเทนเนอร์ รุ่นโมเดล db-viewer** เขียนกำกับใน caption ว่าอ้างจาก config และรายงานเดิม
ยังไม่ได้ตรวจ runtime และไม่ได้ใช้ `.env.example` ตัดสินรุ่นที่ production ใช้

## ข้อ 6 · ER มี cardinality และ nullability ผิด

**ยอมรับทุกข้อย่อย ตรวจกับ DDL แล้วตรงตามที่ทัก**

| ที่ทัก | DDL ที่ยืนยัน | แก้เป็น |
|---|---|---|
| `uploaded_by` nullable แต่วาด `users \|\|--o{ docs` | `schema.sql` — `uploaded_by UUID REFERENCES users(id)` ไม่มี NOT NULL | `users \|o--o{ docs` |
| `curricula.course_id` NOT NULL UNIQUE | `001_mko_structured.sql` — `course_id UUID NOT NULL UNIQUE REFERENCES public.courses(id)` | `pcourses \|\|--o\| curr` |
| `primary_document_id` nullable ไม่มี UNIQUE | `001` — `primary_document_id UUID REFERENCES public.course_documents(id)` | `pdocs \|o--o{ curr` |
| `field_values.evidence_id` nullable | `001` — `evidence_id UUID REFERENCES mko.evidence(id)` + CHECK `field_value_evidence_rule` ให้ NULL ได้เฉพาะ `not_found` / `not_applicable` | `evid \|o--o{ fv` |
| กล่องรวม 4 ตาราง และ `programs` เป็นลูก | `001` — `curricula.program_id -> mko.programs(id)` | แยก `programs` ออกเป็น entity ของตัวเอง เป็น parent ของ `curricula` |
| ตัวเลข 0 แถว / NULL ทั้งหมด | ไม่ได้อ่านฐานในรอบนี้ | **ตัดออก** |

ตัวเลข `24 แถว` / `31 แถว` ที่เหลือไว้ **กำกับวันที่ (30 ต.ค. 2569)** เพราะอ่านจากฐาน production จริงในรอบก่อน

## ข้อ 7 · หลักฐาน schema ยังไม่ครบ

**ยอมรับ และยืนยันว่าเป็นช่องโหว่จริง**

### 7.1 `mko.published_subjects` และ `published_subject_prerequisites` ไม่มี DDL

ค้นทั้ง repository แล้ว **ไม่มี `CREATE TABLE` ของสองตารางนี้เลย**
มีแต่ `009_subject_required_in_group.sql` ที่ `ALTER` ตารางที่ต้องมีอยู่แล้ว

**ยังแก้ไม่ได้ในรอบนี้** — ต้องดึงจากฐานจริง ดู `SCHEMA_GAPS.md`
**ไม่ได้เขียน DDL ขึ้นเองเพื่อเติมช่องว่าง**

### 7.2 ตัวเลข 39 ตาราง / 67 FK

**ยอมรับว่าไม่ใช่จำนวนใน production** แต่ตอนนี้อธิบายที่มาของความต่างได้แล้ว

| ที่มา | public | mko | web | รวม |
|---|---|---|---|---|
| DDL ใน repo (รอบนี้) | 14 | 20 | 5 | **39** |
| เอกสารเดิม `DATABASE_DIAGRAMS_AND_DICTIONARY.md` | 10 | 18 | — | **28** |

ส่วนต่างฝั่ง `public` 4 ตาราง = `auth_sessions` `auth_tokens` (migration 007) ·
`llm_usage_daily` (008) · `migration_007_user_backup` (ตารางสำรองชั่วคราว)
ส่วนต่างฝั่ง `mko` 2 ตาราง = `crawl_sources` (003) · `crawl_decisions` (004)
เอกสารเดิมนับ Supabase 7 ตารางแทน `web` 5 ตาราง

**และ production น่าจะมีมากกว่า 39** เพราะยังมี `published_subjects` กับ
`published_subject_prerequisites` ที่ไม่มี DDL ใน repo

### 7.3 `er-web` ขาด `provider`

**แก้แล้ว** เพิ่ม `provider : varchar(16)` และ `model` ที่เป็น nullable แล้ว
ที่มา `010_ai_settings_provider.sql`

### 7.4 ตารางสำรองไม่มี DDL

`news_image_url_backup_20261012` กำกับไว้ในภาพแล้วว่าไม่มี DDL ใน repo

### 7.5 FK ผสมของ `evidence` ไม่บอกชื่อคอลัมน์

**แก้ใน `TABLES_PK_FK.md`** ให้แสดงคอลัมน์ของ FK ผสมด้วย

---

## สิ่งที่ยังทำไม่ได้ในรอบนี้

| เรื่อง | ทำไม | ต้องทำอะไร |
|---|---|---|
| DDL ของ `published_subjects` · `published_subject_prerequisites` | ไม่มีใน repo และฐานในเครื่องไม่มี schema `mko` | `pg_dump --schema-only` จาก production |
| จำนวนตาราง/FK จริง | เดียวกัน | เดียวกัน |
| รุ่นโมเดลที่ ollama โหลด | ต้องอ่าน runtime | `ollama list` ในคอนเทนเนอร์จริง |
| จำนวนคอนเทนเนอร์ที่รันอยู่ | เดียวกัน | `docker ps` บนเซิร์ฟเวอร์ |
| `webapi` ที่รันจริงยังใช้ Supabase ไหม | อ่านได้แต่โค้ดใน repo | ตรวจอิมเมจที่รันจริง |
| ตรวจ `sequence-*` ทั้ง 5 ภาพกับ runtime | ผลตรวจระบุว่ายังไม่รับรอง | ตรวจรอบถัดไป |

คำสั่งสำหรับเก็บหลักฐานทั้งหมดนี้อยู่ใน `SCHEMA_GAPS.md`

## ไฟล์ที่แก้

| ไฟล์ | เรื่อง |
|---|---|
| `dfd-level0.puml` | รหัส E1–E4 · caption เรื่องขอบเขต |
| `dfd-level1.puml` | หมายเลขแหล่งข้อมูล · เพิ่ม D5 D8 · เส้น D6→P2 และ D6→P4 · เพิ่มอาชีพใน P1 |
| `dfd-level1a.puml` | P5–P7 · ข่าวลง D10 · actor E2/E4 |
| `dfd-level1b.puml` | OP1–OP3 · ประกาศเป็นภาพงานปฏิบัติการ |
| `dfd-level2-p2.puml` | ทางออก 3 ทาง · เส้นแหล่งข้อมูล · ยุบสองขั้นเป็นขั้นเดียว |
| `dfd-p2-interface.puml` | เพิ่มเส้นผู้ใช้ · ชื่อแหล่งข้อมูลตามทะเบียน |
| `architecture.puml` | งานข่าว · Supabase · caddy · bge-m3 · ตัวสำรอง · caveat |
| `rag-pipeline.puml` | เงื่อนไข `allow_fallback` |
| `sequence-ai-chat.puml` | สาขาห้ามใช้ตัวสำรอง · ตัดแท็กโมเดล |
| `er-docs.puml` | `uploaded_by` optional |
| `er-mko-extract.puml` | cardinality 4 จุด · แยก `programs` · ตัดตัวเลขแถว |
| `er-mko-publish.puml` | กำกับวันที่ตัวเลขแถว |
| `er-web.puml` | เพิ่ม `provider` · กำกับตารางสำรอง |
| `use-case.puml` | เพิ่ม "ดูข้อมูลอาชีพ" |
| `DFD_REGISTER.md` | ไฟล์ใหม่ — ทะเบียนหมายเลขกลาง |
