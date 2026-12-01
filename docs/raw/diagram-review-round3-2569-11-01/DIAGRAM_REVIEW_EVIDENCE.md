# หลักฐานประกอบการตรวจไดอะแกรม

**ฉบับรอบที่ 3 · 1 พฤศจิกายน 2569** — เขียนใหม่ทั้งฉบับ แทนที่ฉบับรอบที่ 1 ทั้งหมด

| หัวข้อ | ค่า |
|---|---|
| repository | `course-advisor-system` (worktree `course-advisor-system-mko2`) |
| branch | `mko-phase2` — เป็น branch ของ production ไม่ใช่ `main` |
| commit ฐาน | `3bb052a8cfbe2d4090f7dcdc6f99a1867a56c384` (30 ต.ค. 2569) |
| การแก้ในชุดนี้ | อยู่ใน working tree **ยังไม่ commit และยังไม่ push** |
| เว็บฝั่งผู้ใช้ | **คนละ repository** — `D:/workspace/LastProject` (React + Vite) |
| ตรวจกับ production | **ตรวจแล้ว** 1 พ.ย. 2569 แบบอ่านอย่างเดียว → `PRODUCTION_VERIFICATION_2569-11-01.md` |

## สถานะภาพ

**ภาพทุกไฟล์สร้างใหม่จากต้นฉบับสุดท้ายแล้ว** ยืนยันด้วย sha256 ใน `IMAGE_FINGERPRINT.md`
ไม่มีภาพที่เก่ากว่าต้นฉบับเหลืออยู่

`diagrams-slides/` เป็น **ต้นฉบับเชิงโครงสร้างชุดเดียว** ใช้ทั้งสไลด์และเล่มรายงาน
`diagrams-report/` **เลิกใช้แล้ว** เก็บไว้ให้เทียบเท่านั้น

---

## 1. ภาพที่ตรวจและแก้แล้ว

### 1.1 `use-case` — กรณีใช้งานของผู้ใช้ทั่วไป

| สิ่งที่ยืนยัน | หลักฐาน |
|---|---|
| เว็บฝั่งผู้ใช้เป็น React + Vite | `LastProject/vite.config.js` |
| **เส้นทางสาธารณะ 14 เส้นทาง** | `LastProject/src/App.jsx` — `/` `/find-major` (+step2,3,4,result) `/courses` `/courses/:id` `/compare` `/compare/result` `/careers` `/chat` `/sci-connect` `/sci-connect/:slug` |
| **ไม่มีหน้าสมัครหรือเข้าสู่ระบบสำหรับผู้ใช้ทั่วไป** | เส้นทางที่เกี่ยวกับบัญชีทั้ง 15 เส้นทางอยู่ใต้ `/admin/*` |
| `/api/auth/*` ถูกเรียกจากไหน | `lib/adminAuth.js` · `lib/apiAuth.js` · `pages/Admin/Login.jsx` · `Profile.jsx` · `ResetPassword.jsx` เท่านั้น |
| เปรียบเทียบ 2–4 สาขา | `pages/compare` — `MAX_PICK = 4` และปุ่มส่งปิดจนเลือกครบ 2 |
| มี "ดูข้อมูลอาชีพ" | หน้า `/careers` เรียก `/api/career-lists` |

> **ไม่ได้แปลว่าระบบบัญชีถูกลบ** ตาราง `users` `user_profiles` `user_requirements`
> และ API `/auth/register` `/users/me/*` ยังอยู่ครบ — ภาพนี้บอกว่า **หน้าเว็บผู้ใช้ไม่มีเมนูเหล่านี้**

### 1.2 `use-case-admin` — กรณีใช้งานของผู้ดูแล

ยุบ `editor` + `admin` เหลือบทบาทเดียวโดยเจตนา **ระบบจริงยังมีสองระดับ**
(`permissions/deps.py:57,69` — `require_staff` และ `require_admin_role` ยังอยู่)
มี `caption` กำกับในภาพว่า "ไม่ได้แสดงรายละเอียดทุกระดับสิทธิ์"

> ⚠️ ถ้ารายงานต้องการความครบถ้วนของสิทธิ์ ควรใช้ภาพที่แยกสองบทบาทแทน

### 1.3 `dfd-level0` — Context Diagram

ผู้กระทำภายนอก `E1 ผู้ใช้ทั่วไป` · `E2 ผู้ดูแลระบบ` · `E3 Gemini API` · `E4 เว็บไซต์คณะ`
ไม่ใส่ฐานข้อมูลและ Ollama เพราะเป็นส่วนภายใน
`E5 ผู้ดูแลเซิร์ฟเวอร์` ไม่อยู่ในภาพนี้ — ดูหัวข้อ 2 เรื่อง balancing

### 1.4 `dfd-level1` — DFD ส่วนผู้ใช้งาน

| ข้อค้นพบ | หลักฐาน |
|---|---|
| `/match` กับ `/compare` เป็นคนละเส้นทาง จึงแยก `P3` กับ `P4` | `routes/match.py` → `services/program_match.py` · `routes/compare.py` → `services/program_compare.py` |
| **คะแนนแนะนำสาขาไม่ได้มาจาก Gemini** | `program_match.py:241-244` คำนวณ `1 - (ch.embedding <=> CAST(:q AS vector))` ใน SQL แล้วผสมกับเวกเตอร์ชื่อหลักสูตร · Gemini ถูกเรียกที่บรรทัด **696** เพื่อเขียนคำอธิบาย |
| เคยลองให้โมเดลเลือกแล้วไม่ได้ผล | หัวไฟล์ `routes/match.py` — `/recommend` ให้โมเดลเลือก แล้ว **"วัดแล้วพบว่าให้ผลผิด"** |
| **`P3` ไม่ได้อ่าน `D6` เลย** | `program_match.py:236-266` อ่าน `course_chunks JOIN courses` เท่านั้น · `grep v_live\|published` ในไฟล์ไม่พบ |
| **"สถานะเปิดรับ" ไม่ได้มาจากฐานข้อมูล** | `program_match.py:505` เรียก `is_offered(title)` ซึ่งอ่าน `backend/app/data/programs_offered.json` (ปริญญาตรี 12 · บัณฑิต 1) |
| ต่างจาก `courses.is_active` | `services/offered.py` หัวไฟล์ — คลังมี 16 หลักสูตรปริญญาตรี เว็บคณะแสดง 12 · `is_active` แปลว่า "เปิดใช้งานระเบียน" ไม่ใช่ "คณะยังเปิดรับสมัคร" |
| `P4` ใช้ค่าที่คนตรวจแล้ว ไม่ได้สกัดผ่านโมเดลทุกช่อง | `program_compare.py:66` — ค่ามาจาก `mko.v_live_values` |
| `P2` ตอบได้โดยไม่เรียกโมเดล | `chat.py:1158` `served_source=SERVED_STRUCTURED, allow_fallback=False` |

จึงเพิ่ม **`D11 รายการหลักสูตรที่เปิดรับ (ไฟล์ในโค้ด)`** และตัดเส้น `D6 -> P3` ออก

### 1.5 `dfd-level1a` · `dfd-level1b` · `dfd-level2-p2` · `dfd-p2-interface`

ใช้ทะเบียนหมายเลขกลาง `diagrams-slides/DFD_REGISTER.md` ชุดเดียว

`dfd-level1a` — ข่าวเขียนลง `D10` ไม่ใช่ `D5` (`jobs/sync_sci_news.py:28-33`)
`dfd-level1b` — เปลี่ยนเป็นรหัส `OP1`–`OP3` ประกาศเป็นภาพงานปฏิบัติการ
`dfd-level2-p2` — มีทางออกสู่ผู้ใช้ 3 ทางก่อนถึงขั้นสร้างคำตอบ และมีเส้นแหล่งข้อมูลครบ

### 1.6 `er-docs` · `er-mko-extract` · `er-mko-publish` · `er-web`

| สิ่งที่แก้ | DDL ที่ยืนยัน |
|---|---|
| `uploaded_by` nullable → `users \|o--o{ docs` | `schema.sql` ไม่มี `NOT NULL` |
| `curricula.course_id` NOT NULL UNIQUE → `0..1` | `001_mko_structured.sql` |
| `primary_document_id` nullable ไม่มี UNIQUE | `001` |
| `field_values.evidence_id` nullable | `001` + CHECK `field_value_evidence_rule` (NULL ได้เฉพาะ `not_found` / `not_applicable`) |
| แยก `programs` `subjects` `credit_groups` `learning_outcomes` เป็น entity จริง | `001` — `curricula.program_id -> programs.id` ดังนั้น `programs` เป็น **parent** |
| `recommendations` มีคีย์นอก 3 เส้นที่ภาพเดิมไม่ได้วาด | `schema.sql` |
| `llm_usage_daily` PK ผสม `(day, event)` | `008` |
| `ai_settings.provider` | `010` + **ยืนยันบน production แล้ว** |
| ตารางสำรอง `web` 2 ตาราง | **ยืนยันบน production** ไม่มี DDL ใน repo |

ตัวเลขจำนวนแถวที่ไม่มีที่มา **ตัดออกแล้ว** ที่เหลือ (`24` · `31`) กำกับวันที่ 30 ต.ค. 2569

### 1.7 `architecture`

| สิ่งที่ยืนยัน | หลักฐาน |
|---|---|
| หน้าเว็บเป็นไฟล์ static ที่ caddy เสิร์ฟ ไม่ใช่ Next.js | `Caddyfile` — `handle { root * /srv/web ; try_files {path} /index.html }` · compose mount `./web:/srv/web:ro` · `/web/` ถูก `.gitignore` |
| คอนเทนเนอร์ `frontend` (Next.js:3000) ยังรันอยู่แต่เว็บจริงไม่ผ่าน | `Caddyfile` บล็อก `:80` ไม่มีชื่อโดเมน · **ยืนยัน `docker ps` แล้วว่ารันอยู่จริง** |
| caddy เป็น **ทางเข้าเดียวจากภายนอก** ไม่ใช่ตัวเดียวที่ออกอินเทอร์เน็ต | `docker ps` — caddy ผูก `0.0.0.0:80/443` ตัวเดียว · backend เรียก Gemini เอง |
| ตัวดึงข่าวคือ backend job ไม่ใช่ webapi | `jobs/sync_sci_news.py:28-33` `insert into web.external_news` |
| **Supabase เป็นปลายทางที่ยังทำงานได้จริง** | เรียก `/api/sci-connect-news` ในคอนเทนเนอร์ → **HTTP 200 พร้อมข้อมูล** |
| `ingest-worker` ไม่รันค้าง | compose `profiles: ["worker"]` + `restart: "no"` · **`docker ps` ไม่พบ** |
| `db-viewer` ผูก `127.0.0.1` | **`docker ps` ยืนยัน `127.0.0.1:18081->8080`** |
| bge-m3 ใช้เฉพาะขั้นที่ต้องสร้างเวกเตอร์ | คำตอบจากฐานตรวจรับและจากแคชไม่สร้างเวกเตอร์ |

### 1.8 `rag-pipeline` · `sequence-ai-chat`

**เงื่อนไขตัวสำรองไม่ใช่ "ล้มก่อน token แรกแล้วใช้ Ollama ได้เสมอ"**

```
chat.py:1834        allow_fallback = status != "answered"
chat.py:2172, 2331  **no_fallback_kwargs(connector, p.allow_fallback)
llm_client.py:55-66 คืน {"allow_fallback": False} เมื่อ allow เป็นเท็จ
llm_client.py:48-52 FALLBACK_DECLINED — ข้อความที่ผู้ใช้ได้รับแทน
```

คำตอบที่อ้างอิงเอกสาร **ห้ามให้ตัวสำรองรับช่วง** ผู้ใช้จะได้ข้อความให้ลองถามใหม่
ตัดแท็ก `qwen2.5:3b` ออกจากภาพ เพราะยังยืนยันรุ่นที่ production ใช้ไม่ได้

---

## 2. เรื่อง balancing ของ DFD

Context Diagram มี `E1`–`E4` · `dfd-level1` ใช้ `E1` `E3` · `dfd-level1a` ใช้ `E2` `E4`
→ รวมกันครบสี่ราย **ผ่าน**

`dfd-level1b` มี `E5 ผู้ดูแลเซิร์ฟเวอร์` ที่ไม่อยู่ใน Context **โดยเจตนา**
จึงประกาศให้เป็น **ภาพงานปฏิบัติการ ไม่ใช่การแตก `process 0`** และใช้รหัส `OP` ไม่ใช่ `P`

> ทางเลือกอีกทางคือใส่ `E5` กลับเข้า Context — ยังเลือกได้ถ้าต้องการให้ภาพนำเข้าเอกสาร
> เป็นส่วนหนึ่งของ DFD จริง ๆ

---

## 3. ส่วนที่ใช้งานจริง / ยังไม่ปล่อย / เป็นระบบเก่า

| สถานะ | รายการ | หลักฐาน |
|---|---|---|
| **ใช้งานจริง** | caddy · backend · webapi · postgres · ollama · db-viewer · frontend(เก่า) | `docker ps` 1 พ.ย. 2569 |
| **ใช้งานจริง** | `web.ai_settings.provider` | คอลัมน์มีอยู่จริงบน production |
| **ใช้งานจริง แต่สั่งรันเป็นครั้ง ๆ** | `ingest-worker` | ไม่พบใน `docker ps` · compose `restart: "no"` |
| **ใช้งานได้ แต่หน้าเว็บปัจจุบันไม่เรียก** | `/api/sci-connect-news` → Supabase | ตอบ 200 แต่ `LastProject/src` ไม่มีการเรียก |
| **ระบบเก่า ยังรันอยู่** | คอนเทนเนอร์ `frontend` Next.js:3000 | `Caddyfile` บล็อก `:80` ไม่มีโดเมน |
| **พัฒนาเสร็จ ยังไม่ปล่อย** | site-sync | `SITE_SYNC_RELEASE_READINESS_2569-10-30.md` |
| **พัฒนาเสร็จ ยังไม่รวม release** | หน้าผู้ดูแลรุ่นใหม่ของสวิตช์โมเดล (`294d2bb`) | readiness ฉบับเดียวกัน |

---

## 4. จุดที่ยังยืนยันไม่ได้

เรียงจากที่น่ากังวลมากไปน้อย

| # | เรื่อง | ทำไมยังตอบไม่ได้ |
|---|---|---|
| 1 | รุ่นโมเดลที่ ollama โหลดอยู่ | ยังไม่ได้รัน `ollama list` — `.env.example` เขียน `qwen2.5:7b` แต่บันทึกเดิมระบุ `3b` **ภาพจึงไม่ระบุขนาด** |
| 2 | มีใครเรียก `/api/sci-connect-news` จริงไหม | `Caddyfile` ไม่ได้ตั้ง `log` ของคำขอ พิสูจน์จากบันทึกไม่ได้ |
| 3 | อิมเมจที่รันอยู่ตรงกับ commit ไหน | ต้องเทียบ digest กับ build log ของรอบ release |
| 4 | `sequence-ai-rag` · `sequence-doc-ingest` · `sequence-admin-login` · `sequence-admin-authz` · `rag-ingestion` · `er` | **ยังไม่ได้เทียบกับโค้ดเลย** — 6 ภาพนี้เป็นของเดิม 31 ต.ค. |
| 5 | ลำดับขั้นใน `dfd-level2-p2` ครบตามโค้ดจริงไหม | อ่านโค้ดแล้ว แต่ยังไม่ได้ยืนยันกับบันทึกคำขอจริง |
| 6 | ข้อมูลใน `mko.published_*` ถูกใช้ตอบจริงไหม | ต้องยิงคำถามผ่าน `/api/chat` ซึ่งเป็นการรันทดสอบ |

---

## 5. หลักฐานที่แนบมา

| โฟลเดอร์ / ไฟล์ | เนื้อหา |
|---|---|
| `diagrams-slides/` | ต้นฉบับ `.puml` + `.png` + `.svg` 21 ภาพ · `DFD_REGISTER.md` · `SHA256SUMS.txt` · `render-local.sh` |
| `diagrams-report/` | ชุดเก่า **เลิกใช้แล้ว** เก็บไว้ให้เทียบ |
| `schema/schema.sql` · `migrations__*.sql` | DDL ที่ repo ประกาศ |
| `schema/production__published_subjects.sql` | **DDL จาก production** ของสองตารางที่ repo ไม่มี |
| `schema/TABLES_PK_FK.md` | ตาราง · PK · FK (รวมคีย์ผสมที่แสดงชื่อคอลัมน์) · UNIQUE |
| `config/` | `Caddyfile` · compose prod/worker/local · `.env.example` (ค่าลับเป็น `change-me-*`) |
| `api/API_ROUTES.md` | 70 เส้นทาง พร้อมด่านสิทธิ์ |
| `permissions/` | `deps.py` · `007_web_auth.sql` · `20-roles.sh` |
| `PRODUCTION_VERIFICATION_2569-11-01.md` | ผลตรวจ production แบบอ่านอย่างเดียว พร้อมคำสั่งที่ใช้ |
| `CHANGES_ROUND2_2569-11-01.md` | รายการแก้ที่ตอบผลตรวจทีละข้อ |
| `SCHEMA_GAPS.md` | ช่องว่างที่เหลือ และคำสั่งเก็บหลักฐาน |
| `IMAGE_FINGERPRINT.md` | sha256 คู่ `.puml` ↔ ภาพ |

**ไม่ได้แนบ** ข้อมูลผู้ใช้ · dump ข้อมูลแถว · `.env` ของ production · คีย์ API · ไฟล์ PDF

---

## 6. ตัวเลขฐานข้อมูลที่ถูกต้อง

ใช้ชุดนี้เมื่ออ้างในรายงาน **ไม่ใช่ตัวเลขจาก DDL ใน repo**

| รายการ | ค่าบน production (1 พ.ย. 2569) |
|---|---|
| ตาราง | **43** — `public` 14 · `mko` 22 · `web` 7 |
| คีย์นอก | **73** |
| วิว | **10** (อยู่ใน `mko` ทั้งหมด) |

`DATABASE_DIAGRAMS_AND_DICTIONARY.md` ที่เขียนว่า 28 ตาราง · 6 วิว · 60 คีย์นอก **ไม่ตรง**
ต้องแก้ก่อนนำไปใส่เล่มรายงาน

## 7. คำถามที่ยังอยากให้ตอบ

1. ควรตัดเส้นทาง `/api/sci-connect-news` กับคอนเทนเนอร์ `frontend` เก่าออกไหม หรือเก็บไว้
2. การยุบบทบาท `editor`/`admin` ใน use case เหมาะกับรายงานหรือไม่
3. `dfd-level1b` ควรเป็นภาพงานปฏิบัติการแยก หรือใส่ `E5` กลับเข้า Context
4. ภาพ 6 ภาพที่ยังไม่ได้ตรวจ ต้องตรวจในรอบนี้หรือรอได้
