# หลักฐานประกอบการตรวจไดอะแกรม

> ⚠️ **เอกสารนี้เป็นของรอบที่ 1 — บางหัวข้อถูกแทนที่แล้ว**
>
> | หัวข้อ | สถานะ |
> |---|---|
> | 1.1 ที่อ้าง `frontend/app` (Next.js) | **ผิด** — เว็บจริงเป็น React + Vite ที่ `D:/workspace/LastProject` ดู `CHANGES_ROUND2` ข้อ 2 |
> | 4.4 ตัวเลข 39 vs 28 | อธิบายที่มาได้แล้วใน `CHANGES_ROUND2` ข้อ 7.2 |
> | 6.1 ภาพที่เก่ากว่าต้นฉบับ | **แก้แล้ว** ภาพสร้างใหม่ครบ ดู `IMAGE_FINGERPRINT.md` |
> | หัวข้ออื่น | ยังใช้ได้ |
>
> อ่าน **[CHANGES_ROUND2_2569-11-01.md](CHANGES_ROUND2_2569-11-01.md)** ก่อนเอกสารนี้

จัดทำ **1 พฤศจิกายน 2569** เพื่อให้ผู้ตรวจอิสระเทียบไดอะแกรมกับระบบจริง

| หัวข้อ | ค่า |
|---|---|
| repository | `course-advisor-system` (worktree `course-advisor-system-mko2`) |
| branch | `mko-phase2` — เป็น branch ของ production ไม่ใช่ `main` |
| commit ที่ใช้เป็นฐานตรวจ | `3bb052a8cfbe2d4090f7dcdc6f99a1867a56c384` (30 ต.ค. 2569 15:48 +0700) |
| working tree | **มีไฟล์ที่แก้แล้วยังไม่ commit** ดูหัวข้อ 6 |
| ขอบเขตการตรวจรอบนี้ | **อ่านจากโค้ดและไฟล์ config ในเครื่องเท่านั้น ไม่ได้ ssh เข้า production** |

> **ข้อจำกัดสำคัญที่สุดของชุดนี้** — ทุกข้อที่เขียนว่า "ตรงกับโค้ด" หมายถึงตรงกับ
> ไฟล์ใน repository ไม่ได้แปลว่าตรงกับสิ่งที่รันอยู่บนเซิร์ฟเวอร์จริง
> การยืนยันกับ production ต้องทำแยกอีกรอบ รายการที่ต้องยืนยันอยู่ในหัวข้อ 5

---

## 1. ไดอะแกรมที่แก้ในรอบนี้ และหลักฐานที่ใช้

หกภาพนี้ถูกแก้ระหว่าง 1 พ.ย. 2569 โดยอ่านจากโค้ดก่อนแก้ทุกครั้ง
**ไม่ได้แก้เพื่อให้ภาพสวยหรือให้ตรงกับสไลด์** แต่แก้เพราะอ่านโค้ดแล้วพบว่าภาพเดิมไม่ตรง

### 1.1 `use-case.puml` — กรณีใช้งานของผู้ใช้ทั่วไป

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| ตัด actor `สมาชิก` · เส้นสืบทอด · กรอบความสามารถสมาชิก | `frontend/app/` มีเพียง 4 หน้า: `page.tsx` · `compare/page.tsx` · `match/page.tsx` · `crawl-review/page.tsx` — **ไม่มีหน้าสมัครหรือเข้าสู่ระบบ** |
| ตัด use case สมัครบัญชี · จัดการโปรไฟล์ · เปลี่ยนรหัสผ่าน · บันทึกเงื่อนไข · ถาม AI แบบเก็บประวัติ | เส้นทางเหล่านี้มีใน API (`/auth/register`, `/users/me/profile`, `/users/me/requirements`) แต่หน้าเว็บผู้ใช้ไม่ได้เรียก ดู `api/API_ROUTES.md` |
| `เปรียบเทียบสาขา 2-4 สาขา` | `frontend/app/compare/page.tsx:15` → `MAX_PICK = 4` และปุ่มส่งปิดจนกว่าจะเลือกครบ 2 (`picked.length < 2`) |

> **ข้อควรตรวจ** ตาราง `users` · `user_profiles` · `user_requirements` **ยังมีอยู่จริงในฐานข้อมูล**
> และ API ยังเปิดอยู่ การตัดออกจากภาพนี้เป็นการบอกว่า *หน้าเว็บผู้ใช้ไม่มีเมนูเหล่านี้*
> ไม่ได้แปลว่าความสามารถถูกลบ ผู้ตรวจควรยืนยันว่าการตัดนี้เหมาะสมกับวัตถุประสงค์ของภาพหรือไม่

### 1.2 `use-case-admin.puml` — กรณีใช้งานของผู้ดูแล

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| ยุบ actor `editor` + `admin` เหลือ `ผู้ดูแลระบบ` | เป็นการย่อโดยเจตนา **ระบบจริงยังมีสองระดับ** |
| ตัดชื่อ `require_staff` / `require_admin_role` ออกจากภาพ | ชื่อฟังก์ชันในโค้ด ไม่ใช่ภาษาผู้ใช้ — ตัวฟังก์ชันยังอยู่ที่ `permissions/deps.py:57,69` |
| ตัด ดูรายชื่อผู้ใช้ · เปลี่ยน role · ออกลิงก์ตั้งรหัสใหม่ | ความสามารถยังมีจริง (`/site-admin/users`, `/auth/admin/reset-link`) ตัดเพราะสื่อว่ามีสมาชิกนักเรียน |

> ⚠️ **จุดที่ผู้ตรวจควรตั้งคำถาม** ภาพนี้ย่อสิทธิ์สองระดับเหลือระดับเดียว
> ใส่ `caption` กำกับไว้แล้วว่า "ไม่ได้แสดงรายละเอียดทุกระดับสิทธิ์"
> แต่ถ้ารายงานต้องการความครบถ้วน ควรใช้ภาพที่แยกสองบทบาทแทน

### 1.3 `dfd-level0.puml` — Context Diagram

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| ผู้กระทำภายนอกเหลือ 4 ราย | ผู้ใช้ทั่วไป · ผู้ดูแลระบบ · Gemini API · เว็บไซต์คณะ |
| ตัด `ผู้ดูแลเซิร์ฟเวอร์` | ภาพนี้ไม่รวมงานปฏิบัติการ — งานนำเข้า/เผยแพร่อยู่ใน `dfd-level1b` |
| ไม่ใส่ฐานข้อมูลและ Ollama | เป็นส่วนภายในระบบ ไม่ใช่ผู้กระทำภายนอก |
| เส้นไป Gemini และเว็บไซต์คณะ | `config/Caddyfile` · `backend/app/services/llm_client.py` · `backend/app/services/sci_news.py` |

### 1.4 `dfd-level1.puml` — DFD ส่วนผู้ใช้งาน

**การแก้ที่สำคัญที่สุดของทั้งรอบ**

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| แยก `P3 แนะนำ / เปรียบเทียบ` เดิม เป็น `P3 แนะนำสาขา` และ `P4 เปรียบเทียบสาขา` | คนละ endpoint คนละ service — `POST /match` → `services/program_match.py` · `POST /compare` → `services/program_compare.py` |
| **คะแนนแนะนำสาขาไม่ได้มาจาก Gemini** | `services/program_match.py:241-244` คำนวณ `1 - (ch.embedding <=> CAST(:q AS vector))` ใน SQL แล้วผสมกับเวกเตอร์ชื่อหลักสูตร (`_TITLE_WEIGHT`) · Gemini ถูกเรียกที่บรรทัด **696** เพื่อเขียนคำอธิบายเท่านั้น |
| เหตุผลที่ไม่ให้โมเดลเลือก | หัวไฟล์ `services/match.py` เขียนไว้ว่า `/recommend` เคยให้โมเดลเลือก แล้ว **"วัดแล้วพบว่าให้ผลผิด"** จึงเปลี่ยนมาคำนวณเวกเตอร์ |
| P4 เรียก Gemini จริง | `services/program_compare.py:120` `connector.embed(...)` · บรรทัด 203 `connector.chat(...)` ต่อหนึ่งหัวข้อ · บรรทัด 256 `_summarise(...)` |

> ภาพนี้เป็น **DFD ส่วนผู้ใช้งานเท่านั้น** ไม่ใช่ Level 1 ครบทั้งระบบ
> ใส่ `caption` กำกับไว้ในตัวภาพแล้ว ฝั่งผู้ดูแลอยู่ `dfd-level1a` ฝั่งนำเข้าอยู่ `dfd-level1b`

### 1.5 `er-docs.puml` — ER คลังเอกสารและเวกเตอร์

หลักฐาน: `schema/schema.sql` · `schema/migrations__007_web_auth.sql` · `schema/migrations__008_llm_usage_counter.sql`
ตารางสรุป PK/FK ทั้งฐานอยู่ที่ `schema/TABLES_PK_FK.md`

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| เพิ่มคีย์นอกของ `recommendations` ที่ภาพเดิมไม่ได้วาด | `schema.sql` — `user_id -> users`, `course_id -> courses`, `session_id -> chat_sessions ON DELETE SET NULL` |
| เพิ่ม `chat_sessions` | เป็นปลายทางของ `session_id` |
| เพิ่ม `UNIQUE (course_id, file_sha256)` · `UNIQUE (document_id, chunk_index)` | ประกาศใน `schema.sql` ทั้งคู่ |
| เพิ่ม `users.role` / `users.status` | `007_web_auth.sql:40` · CHECK ที่บรรทัด 53 (`admin \| editor \| user`) และ 57 (`pending \| approved \| rejected`) |
| กำกับว่า `is_admin` คำนวณจาก `role` | `007_web_auth.sql:137` — trigger เขียน `NEW.is_admin := (NEW.role = 'admin')` ทุกครั้ง เขียนที่ `is_admin` ตรง ๆ ไม่มีผล |
| `llm_usage_daily` PK ผสม `(day, event)` | `008_llm_usage_counter.sql` |

**เรื่อง `users`** — `role = 'user'` คือค่าตั้งต้นของบัญชีที่สมัครแล้วยังไม่ได้รับอนุมัติ
ไม่ใช่สมาชิกนักเรียน ใส่ `caption` กำกับไว้ในภาพแล้ว

### 1.6 `architecture.puml` — สถาปัตยกรรมระบบ

| สิ่งที่แก้ | หลักฐาน |
|---|---|
| **หน้าเว็บจริงเป็นไฟล์ static ไม่ใช่ Next.js** | `config/Caddyfile` บล็อก `{$SITE_DOMAIN}` → `handle { root * /srv/web ; try_files {path} /index.html ; file_server }` คือ SPA fallback · `docker-compose.prod.yml:184` mount `./web:/srv/web:ro` · `/web/` ถูก `.gitignore:45` ตัดออกเพราะเป็นผลลัพธ์ build |
| คอนเทนเนอร์ `frontend` (Next.js:3000) วาดไว้แต่กำกับว่าของเดิม | `Caddyfile` บล็อก `:80 { reverse_proxy frontend:3000 }` ไม่มีชื่อโดเมน คำขอที่เข้าชื่อเว็บจริงไม่ผ่านเส้นทางนี้ |
| caddy เป็นตัวเดียวที่เปิดพอร์ตออก | `docker-compose.prod.yml:189-191` → `"80:80"` `"443:443"` · บริการอื่นไม่มี `ports:` |
| แยกบทบาทโมเดลเป็น 3 เส้น | `services/llm_client.py` หัวไฟล์ — embedding ใช้ bge-m3 เสมอ เปลี่ยนไม่ได้เพราะคอลัมน์เป็น `vector(1024)` · การเขียนคำตอบเลือกได้ระหว่างโมเดลในเครื่องกับ Gemini · ตัวสำรองอยู่ที่บรรทัด 76-86 |
| `ingest-worker` ไม่รันค้าง | `docker-compose.worker.yml:32-33` → `profiles: ["worker"]` และ `restart: "no"` |
| ตัดเลข 1–7 หน้าชื่อคอนเทนเนอร์ | เลขชวนให้นับผิด เพราะ `db-viewer` ไม่ได้อยู่ใน compose ของ repo และ `ingest-worker` ไม่รันค้าง |

---

## 2. ไดอะแกรมที่ **ยังไม่ได้ตรวจซ้ำ** ในรอบนี้

สิบห้าภาพนี้มาจากชุดรูปเล่มลงวันที่ 31 ต.ค. 2569 **ยังไม่ได้เทียบกับโค้ดในรอบนี้**
ขอให้ผู้ตรวจถือว่าเป็น "สภาพปัจจุบัน" ที่ต้องตรวจ ไม่ใช่สิ่งที่ยืนยันแล้ว

| ภาพ | เรื่อง | จุดที่น่าจะต้องดูก่อน |
|---|---|---|
| `dfd-level1a` | การไหลข้อมูลฝั่งผู้ดูแลและข่าว | ยังมี actor `ผู้ดูแล` เดี่ยว ควรเทียบกับ `use-case-admin` ที่เพิ่งยุบบทบาท |
| `dfd-level1b` | การนำเข้าและเผยแพร่ | ⚠️ **มี crawler ปนอยู่** — เส้น "รายการไฟล์ที่ crawler เตรียมไว้" และตาราง `mko.crawl_sources` / `mko.crawl_decisions` ส่วนนี้คาบเกี่ยวกับ site-sync ที่ยังไม่ deploy ดูหัวข้อ 4 |
| `dfd-level2-p2` | กระบวนการตอบคำถาม | แก้เฉพาะทิศทางภาพ (ตั้ง → นอน) ยังไม่ได้เทียบขั้นตอนกับ `services/chat.py` |
| `dfd-p2-interface` | ข้อมูลเข้าออกของ P2 | ยังไม่ได้เทียบกับ `services/chat.py` และ `services/answer_cache.py` |
| `er` | บัญชีและบทสนทนา | ซ้อนทับกับ `er-docs` ที่เพิ่งแก้ อาจขัดกันเอง |
| `er-web` | schema `web` | เทียบกับ `migrations__005_web_schema.sql` และ `006` `007` `010` |
| `er-mko-extract` | schema `mko` ฝั่งสกัด | เทียบกับ `migrations__001_mko_structured.sql` |
| `er-mko-publish` | schema `mko` ฝั่งเผยแพร่ | เทียบกับ `migrations__002_mko_review_publish.sql` · มีกล่อง crawler อยู่ในภาพ |
| `rag-ingestion` | ขั้นเตรียมเอกสาร | เทียบกับ `pipeline/ingest.py` |
| `rag-pipeline` | ขั้นตอบคำถาม | เทียบกับ `services/chat.py` |
| `sequence-admin-authz` | ลำดับตรวจสิทธิ์ | เทียบกับ `permissions/deps.py` |
| `sequence-admin-login` | ลำดับเข้าสู่ระบบ | เทียบกับ `routes/auth.py` |
| `sequence-ai-chat` | ลำดับถามตอบ | เทียบกับ `services/chat.py` |
| `sequence-ai-rag` | ลำดับค้นเอกสาร | เทียบกับ `services/vector_search.py` · `services/chat.py` |
| `sequence-doc-ingest` | ลำดับนำเข้าเอกสาร | เทียบกับ `pipeline/ingest.py` และ `routes/crawl_review.py` |

---

## 3. ส่วนที่ใช้งานจริง / ยังทดสอบ / เป็นระบบเก่า

| สถานะ | รายการ | หลักฐาน |
|---|---|---|
| **ใช้งานจริง** | หน้าเว็บ static ที่ caddy เสิร์ฟ · backend FastAPI · webapi · postgres+pgvector · ollama | `config/Caddyfile` · `config/docker-compose.prod.yml` |
| **ใช้งานจริง** | สวิตช์เลือกผู้ให้บริการโมเดลฝั่งหลังบ้าน (`web.ai_settings.provider`) | `migrations__010_ai_settings_provider.sql` · `services/ai_settings.py` |
| **ใช้งานจริง แต่สั่งรันเป็นครั้ง ๆ** | `ingest-worker` | `docker-compose.worker.yml` `profiles: ["worker"]` `restart: "no"` |
| **ติดตั้งแยกนอก repo** | `db-viewer` (adminer) ผูก `127.0.0.1` | ไม่ปรากฏใน `docker-compose*.yml` ของ repo นี้เลย |
| **พัฒนาเสร็จ ยังไม่ปล่อย** | site-sync — ดึงข้อมูลหลักสูตรจากเว็บคณะ | `SITE_SYNC_RELEASE_READINESS_2569-10-30.md` |
| **พัฒนาเสร็จ ยังไม่รวม release** | หน้าผู้ดูแลรุ่นใหม่ของสวิตช์เลือกโมเดล (`294d2bb`) | readiness ฉบับเดียวกัน |
| **ระบบเก่า ยังรันอยู่** | คอนเทนเนอร์ `frontend` (Next.js:3000) | `Caddyfile` บล็อก `:80` ไม่มีชื่อโดเมน |
| **ระบบเก่า ย้ายออกแล้ว** | Supabase | ไม่มีในชุดภาพนี้โดยเจตนา — `diagrams-report/อ่านก่อนใช้.txt` ระบุว่าไม่รวม |

---

## 4. จุดที่ยังยืนยันไม่ได้ หรือสงสัยว่าไม่ตรง

เรียงจากที่น่ากังวลมากไปน้อย

### 4.1 ไม่ได้อ่านจาก production เลยในรอบนี้

ทุกข้อในเอกสารนี้มาจากไฟล์ใน repository **ไม่มีข้อใดยืนยันด้วยการ ssh เข้าเซิร์ฟเวอร์**
สิ่งที่ต่างกันได้: จำนวนคอนเทนเนอร์ที่รันอยู่จริง · แท็กของ image · คอลัมน์ในฐานจริง
· ค่าใน `web.ai_settings` · โมเดลที่ ollama โหลดไว้

### 4.2 แท็กโมเดลของ Ollama

`config/.env.example:53` เขียน `LLM_MODEL=qwen2.5:7b` แต่ภาพเดิมและบันทึกการตรวจก่อนหน้า
ระบุ `qwen2.5:3b` **สองค่านี้ขัดกัน** ภาพที่แก้แล้วจึงเขียนแค่ `qwen2.5` ไม่ระบุขนาด
ต้องยืนยันด้วย `docker exec <ollama> ollama list` บนเครื่องจริง

### 4.3 จำนวนคอนเทนเนอร์ "7"

`docker-compose.prod.yml` มี 6 บริการ (postgres · ollama · backend · frontend · webapi · caddy)
ตัวที่ 7 คือ `db-viewer` ซึ่งไม่อยู่ใน compose ของ repo
เลข 7 มาจากการ `docker ps` ในรอบก่อนหน้า **ไม่ได้ตรวจซ้ำวันนี้**

### 4.4 ฐานข้อมูลจริงอาจไม่ตรงกับ `schema.sql` + migrations

`schema/TABLES_PK_FK.md` สกัดจากไฟล์ SQL ในrepo ได้ **39 ตาราง · คีย์นอกที่ประกาศไว้ 67 รายการ**
เอกสารเดิม `docs/database/DATABASE_DIAGRAMS_AND_DICTIONARY.md` ระบุ **28 ตาราง PostgreSQL · 53 คีย์นอก**
**ตัวเลขไม่ตรงกัน** สาเหตุที่เป็นไปได้: ไฟล์ migration มีตารางที่ยังไม่ได้ apply บน production
(เช่น `migration_007_user_backup` ที่เป็นตารางสำรองชั่วคราว) หรือเอกสารเดิมนับคนละขอบเขต
**ข้อนี้ต้องตรวจก่อนนำตัวเลขไปใส่รายงาน**

### 4.5 `dfd-level1b` มี crawler ปนกับงานที่ deploy แล้ว

ตาราง `mko.crawl_sources` และ `mko.crawl_decisions` มี migration อยู่ใน repo (003, 004)
และ `routes/crawl_review.py` ก็มีอยู่จริง แต่รายงาน readiness บอกว่า site-sync ยังไม่ deploy
**ต้องแยกให้ชัดว่าส่วนไหนของ crawler ขึ้นแล้วและส่วนไหนยัง** — ยังไม่ได้ทำในรอบนี้

### 4.6 ภาพ 8 ไฟล์ยังไม่ตรงกับไฟล์ต้นฉบับ

ดูหัวข้อ 6

### 4.7 ชุดรูปเล่มใน `diagrams-report/` ยังเป็นของเดิมทั้งหมด

ยังไม่ได้รับการแก้ใด ๆ จากรอบนี้ ถ้าเอาไปใช้ในเล่มรายงานจะขัดกับชุดสไลด์
และมีคำที่พิมพ์ปนภาษาสองจุด — `source__dfd-level1b.puml` และ `source__er-mko-publish.puml` เขียน `ครawler`

---

## 5. หลักฐานประกอบที่แนบมา

| โฟลเดอร์ | เนื้อหา | ใช้ตรวจอะไร |
|---|---|---|
| `diagrams-slides/` | `.puml` + `.png` + `.svg` 21 ภาพ · `README.md` · `render-local.sh` | ชุดที่ใช้ในสไลด์ เป็นชุดที่แก้ในรอบนี้ |
| `diagrams-report/` | `source__*.puml` · `png__*.png` · `svg__*.svg` · `MANIFEST.txt` · คำบรรยายใต้ภาพ | ชุดที่ใช้ในเล่มรายงาน ยังไม่ได้แก้ |
| `schema/schema.sql` + `migrations__*.sql` | DDL ทั้งหมด | ตรวจ ER |
| `schema/TABLES_PK_FK.md` | ตาราง · PK · FK · UNIQUE ที่สกัดจาก DDL | ตรวจ ER แบบเร็ว |
| `config/Caddyfile` | เส้นทางที่เปิดออกอินเทอร์เน็ต | ตรวจ architecture และ context diagram |
| `config/docker-compose.prod.yml` · `.worker.yml` · `.yml` | บริการ · พอร์ต · volume · profile | ตรวจ architecture |
| `config/.env.example` | ชื่อค่าตั้งและค่าตั้งต้น — **ค่าลับเป็น `change-me-*` ทั้งหมด ตรวจแล้ว** | ตรวจบทบาทโมเดล |
| `api/API_ROUTES.md` | 70 เส้นทาง พร้อมด่านสิทธิ์ของแต่ละเส้น | ตรวจ use case และ DFD |
| `permissions/deps.py` | นิยาม `get_current_user` · `require_staff` · `require_admin_role` | ตรวจสิทธิ์ |
| `permissions/007_web_auth.sql` | คอลัมน์ `role` · `status` · trigger ของ `is_admin` | ตรวจสิทธิ์ |
| `permissions/20-roles.sh` | role ของฐานข้อมูล (`advisor_api` · `advisor_ingest`) | ตรวจสิทธิ์ระดับฐาน |

**ไม่ได้แนบ** ข้อมูลผู้ใช้ · dump ข้อมูลจริง · `.env` ของ production · คีย์ API · ไฟล์ PDF ต้นฉบับ

---

## 6. สถานะไฟล์ที่ยังไม่ลงตัว

### 6.1 ภาพที่เก่ากว่าไฟล์ต้นฉบับ

แปดไฟล์นี้ `.puml` ถูกแก้หลังจากที่ `.png` / `.svg` ถูกสร้างครั้งสุดท้าย
**ภาพที่แนบมาจึงยังไม่แสดงการแก้ล่าสุด**

| ภาพ | สาเหตุ |
|---|---|
| `use-case` | แก้ 1 พ.ย. — ตัดระบบสมาชิก |
| `use-case-admin` | แก้ 1 พ.ย. — ยุบเหลือบทบาทเดียว |
| `dfd-level0` | แก้ 1 พ.ย. — ตัดผู้ดูแลเซิร์ฟเวอร์ |
| `dfd-level1` | แก้ 1 พ.ย. — แยก P3/P4 |
| `er-docs` | แก้ 1 พ.ย. — เพิ่มคีย์นอกและ chat_sessions |
| `architecture` | แก้ 1 พ.ย. — React+Vite · บทบาทโมเดล |
| `dfd-level2-p2` | แก้ 31 ต.ค. — เปลี่ยนทิศเป็นแนวนอน |
| `er-mko-publish` | แก้ 31 ต.ค. — แก้คำพิมพ์ปนภาษา |

สร้างภาพใหม่ด้วย `diagrams-slides/render-local.sh` (ต้องมี Java 11+ และ `plantuml.jar`)

### 6.2 การแก้ยังไม่ commit

ไฟล์ที่แก้อยู่ใน working tree ของ branch `mko-phase2` **ยังไม่ commit และยังไม่ push**
commit ที่ระบุไว้หัวเอกสารคือฐานก่อนการแก้ ไม่ใช่ commit ที่มีการแก้เหล่านี้

---

## 7. คำถามที่อยากให้ผู้ตรวจตอบ

1. ตัวเลขตาราง **39 (จาก DDL) กับ 28 (จากเอกสารเดิม)** อันไหนคือจำนวนบน production
2. Ollama บน production โหลด **`qwen2.5:3b` หรือ `qwen2.5:7b`**
3. คอนเทนเนอร์ที่รันอยู่จริงมีกี่ตัว และ `db-viewer` ยังรันอยู่ไหม
4. ส่วนไหนของ crawler (`crawl_sources` · `crawl_decisions` · `/crawl-review/*`) **ขึ้น production แล้ว** และส่วนไหนยัง
5. การยุบบทบาท `editor`/`admin` ให้เหลือระดับเดียวใน use case **เหมาะกับรายงานหรือไม่** หรือควรกลับไปแสดงสองระดับ
6. ภาพใน `diagrams-report/` ควรแก้ให้ตรงกับชุดสไลด์ หรือเก็บเป็นสองชุดแยกกัน
