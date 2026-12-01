# คู่มือติดตั้ง A.I.D.A. PNRU บนเซิร์ฟเวอร์

สำหรับผู้ดูแลเซิร์ฟเวอร์ของมหาวิทยาลัย เขียนเมื่อ 1 ธ.ค. 2569

> **สถานะของคู่มือนี้** ขั้นตอนด้านล่างดัดแปลงจากชุดที่รันอยู่จริงบนคอมพิวเตอร์ของผู้พัฒนา (`deploy/local-pc/`)
> และจากเซิร์ฟเวอร์เดิมบน Oracle Cloud ที่ใช้ `docker-compose.prod.yml` **ยังไม่เคยรันครบทั้งชุดบนเซิร์ฟเวอร์ของมหาวิทยาลัย**
> ขั้นที่ทดสอบแล้วและยังไม่ได้ทดสอบระบุไว้ในหัวข้อสุดท้าย

## 1. สิ่งที่เซิร์ฟเวอร์ต้องมี

| รายการ | ขั้นต่ำ | หมายเหตุ |
|---|---|---|
| ระบบปฏิบัติการ | Linux 64 บิต (เดิมใช้ Ubuntu 22.04) | |
| Docker + Docker Compose v2 | | |
| CPU | 4 คอร์ | |
| RAM | 8 GB | 16 GB ถ้าต้องการโมเดลสำรองในเครื่อง |
| ดิสก์ | 50 GB | อิมเมจ โมเดลค้นเอกสาร และฐานข้อมูล |
| ออกอินเทอร์เน็ตได้ | จำเป็น | เรียก Gemini API (`generativelanguage.googleapis.com`) |
| พอร์ตขาเข้า | 80 และ 443 | Caddy ขอใบรับรอง HTTPS เอง |
| ชื่อโดเมน | 1 ชื่อ ชี้มาที่เซิร์ฟเวอร์ | |
| การ์ดจอ | ไม่จำเป็น | ดูหัวข้อ 6 |

## 2. ส่วนประกอบ

| บริการ | หน้าที่ | อิมเมจ |
|---|---|---|
| `postgres` | ฐานข้อมูล + pgvector | `pgvector/pgvector:pg16` |
| `ollama` | โมเดลค้นเอกสาร `bge-m3` (และโมเดลสำรอง) | `ollama/ollama` |
| `backend` | API หลัก (FastAPI) | build จากคลังนี้ `backend/Dockerfile` |
| `webapi` | API ของข่าวและงานแอดมินบางส่วน (Node) | build จาก `webapi/` + โฟลเดอร์ `api/` ของคลังหน้าเว็บ |
| `caddy` | รับคำขอ ทำ HTTPS เสิร์ฟหน้าเว็บ | `caddy:2-alpine` |

หน้าเว็บเป็นไฟล์คงที่ (ผล build ของคลังหน้าเว็บ) วางในโฟลเดอร์ `web/` ให้ Caddy เสิร์ฟ

## 3. เตรียมไฟล์

```bash
git clone https://github.com/pattana-ketchot/Project-Chataipnru.git course-advisor-system
cd course-advisor-system
git checkout release/handover-2569-12-01
```

1. **หน้าเว็บ** — build จากคลัง `pattana-ketchot/Univercity` branch `release/handover-2569-12-01` ด้วย `npm ci && npx vite build`
   แล้วคัดลอกเนื้อหาใน `dist/` ไปไว้ที่ `web/` ของโฟลเดอร์นี้
2. **webapi** — คัดลอกจากคลังหน้าเว็บมาไว้ใน `webapi/api/` เฉพาะ `api/_lib`, `api/admin`,
   `api/sci-connect-news.js`, `api/sci-connect-news-detail.js` (ห้ามคัดลอก `chat.js`, `compare-courses.js`, `recommend-major.js`
   ดู `webapi/README.md`)
3. **เอกสาร PDF ของหลักสูตร** — วางไว้ที่ `documents/` (ผู้พัฒนาส่งให้แยก ไม่อยู่ในคลัง)
4. **โฟลเดอร์ `uploads/`** — ไฟล์ที่ผู้ดูแลอัปโหลดผ่านหน้าแอดมิน และ PDF 22 ไฟล์ของแท็บเอกสารในหน้าสาขา (`uploads/course-doc/`)
   ต้องย้ายมาพร้อมฐานข้อมูล ไม่งั้นลิงก์ในหน้าสาขาตอบ 404 (ผู้พัฒนาส่งให้แยก ไม่อยู่ในคลัง)
5. **ไฟล์สำรองฐานข้อมูล** — `aida_local_YYYYMMDD-HHmm.dump` (ผู้พัฒนาส่งให้แยก ไม่อยู่ในคลัง เพราะมีข้อมูลบัญชีผู้ใช้)

## 4. ตั้งค่า `.env`

คัดลอก `.env.example` เป็น `.env` แล้วใส่ค่า **ห้ามนำ `.env` เข้า git**

| ตัวแปร | ค่า |
|---|---|
| `POSTGRES_PASSWORD`, `ADVISOR_API_PASSWORD`, `ADVISOR_INGEST_PASSWORD`, `ADVISOR_WEB_PASSWORD` | สุ่มใหม่ทั้งหมด เช่น `openssl rand -hex 24` |
| `JWT_SECRET` | สุ่มใหม่ `openssl rand -hex 32` |
| `SITE_DOMAIN` | ชื่อโดเมนของเซิร์ฟเวอร์ |
| `LLM_PROVIDER` | `gemini` |
| `GEMINI_API_KEY` | คีย์จาก Google AI Studio |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `EMBED_MODEL` / `EMBED_DIM` | `bge-m3` / `1024` (ต้องตรงกับที่ใช้สร้างข้อมูลในฐาน ห้ามเปลี่ยน) |
| `STRUCTURED_ANSWERS` | `on` |
| `WEB_SOURCES` | `on` ให้แชตค้นข่าวของคณะ (ต้องมี migration 014 และกดดึงข่าวหนึ่งครั้ง) ปิดด้วย `off` |
| `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | ค่าเดิมของโปรเจกต์ Supabase (ใช้โดย webapi) |
| `DOCUMENTS_DIR` | `/srv/documents` |

## 5. เปิดระบบครั้งแรก

```bash
# 1) ฐานข้อมูลและโมเดล
docker compose -f docker-compose.prod.yml up -d postgres ollama
docker compose -f docker-compose.prod.yml exec ollama ollama pull bge-m3

# 2) กู้ฐานข้อมูลจากไฟล์สำรอง (ทับตารางเปล่าที่ schema.sql สร้างไว้ตอนเริ่ม)
docker cp aida_local_YYYYMMDD-HHmm.dump course-advisor-system-postgres-1:/tmp/aida.dump
docker compose -f docker-compose.prod.yml exec postgres \
  pg_restore -U postgres -d course_advisor --clean --if-exists --no-owner /tmp/aida.dump

# 3) บริการที่เหลือ
docker compose -f docker-compose.prod.yml up -d --build backend webapi caddy
```

role ฐานข้อมูล `advisor_api`, `advisor_ingest`, `advisor_web` ถูกสร้างโดย `db/20-roles.sh` ตอนฐานเริ่มครั้งแรก
จากรหัสผ่านใน `.env` ต้องมีครบก่อนกู้ไฟล์สำรอง เพราะสิทธิ์ในไฟล์สำรองอ้างถึง role เหล่านี้

ไฟล์สำรองมี migration ถึง: 001, 002 (ทั้งสองไฟล์), 003–009, 013 และ 014

### สิทธิ์ที่อยู่นอก migration

ปุ่มดึงข่าว SCI Connect (`POST /site-admin/sync-news`) ทำงานด้วย role `advisor_api` และต้องเขียนกับลบแถวในตารางแคชข่าว
แต่ migration ให้ role นี้แค่ `SELECT` ถ้าไม่ให้สิทธิ์เพิ่ม ปุ่มจะตอบ 500 (`permission denied for table external_news`)
และหน้าแรกจะขึ้นว่า "ไม่สามารถโหลดข่าว SCI Connect ได้ในขณะนี้" เพราะตารางว่าง

```sql
GRANT INSERT, DELETE ON web.external_news TO advisor_api;
```

ไฟล์สำรองที่ส่งมอบมีสิทธิ์นี้อยู่แล้ว (ให้ไว้เมื่อ 1 ธ.ค. 2569) ต้องรันคำสั่งนี้เองเฉพาะเมื่อสร้างฐานจาก migration ล้วน
หลังติดตั้งให้ล็อกอินแอดมินแล้วกดดึงข่าวหนึ่งครั้ง และตั้งให้ดึงเป็นระยะ ไม่งั้นข่าวจะค้างชุดเดิม

## 6. เรื่องโมเดล

- คำตอบเขียนด้วย **Gemini** ใช้เวลาราว 3 วินาที ไม่ต้องมีการ์ดจอ
- การค้นเอกสารใช้ `bge-m3` ผ่าน Ollama รันบน CPU ได้
- โมเดลสำรองในเครื่อง (`LLM_MODEL`) ใช้เมื่อ Gemini ล่ม **บน CPU ช้ากว่าเพดานเวลา 30 วินาทีของระบบ** (วัดบนเซิร์ฟเวอร์เดิม)
  ถ้าไม่มีการ์ดจอ ให้ถือว่าระบบพึ่ง Gemini อย่างเดียว
- แผนฟรีของ Gemini จำกัดจำนวนคำขอต่อนาที ถ้าผู้ใช้พร้อมกันมากจะเจอ error 429 เป็นช่วง

## 7. ตรวจหลังติดตั้ง

```bash
curl -s https://<โดเมน>/api/health                      # ต้องได้ {"status":"ok"}
curl -s https://<โดเมน>/api/site/courses | head -c 200   # ต้องได้รายการหลักสูตร
```

แล้วเปิดเว็บทดสอบด้วยมือ:

1. หน้าแชต ถาม "หลักสูตรวิทยาการคอมพิวเตอร์ต้องเรียนกี่หน่วยกิต" ต้องตอบ 130 หน่วยกิต พร้อมปุ่มเปิด `cs66.pdf`
2. หน้าเปรียบเทียบ เลือก 2 สาขา แล้วกด "ให้ AI ช่วยวิเคราะห์"
3. หน้าค้นหาสาขา ตอบแบบสอบถามจนได้ผลลัพธ์
4. `/admin/login` ล็อกอินแล้วเปิดหน้า คะแนนคำตอบ

## 8. สำรองข้อมูล

```bash
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U postgres -Fc course_advisor > backup_$(date +%Y%m%d-%H%M).dump
```

ตั้ง cron ให้รันทุกวันและเก็บไฟล์ไว้นอกเซิร์ฟเวอร์ เซิร์ฟเวอร์เดิมไม่มีสำเนานอกเครื่อง เมื่อเครื่องถูกหยุดจึงเข้าถึงข้อมูลไม่ได้

## 9. ทดสอบแล้ว / ยังไม่ได้ทดสอบ

| ขั้นตอน | สถานะ |
|---|---|
| build อิมเมจ `backend` และ `webapi` จาก branch นี้ | ทดสอบแล้วบนคอมผู้พัฒนา (Windows + Docker Desktop) |
| ระบบทำงานครบด้วยฐานข้อมูลชุดนี้ (แชต เปรียบเทียบ ค้นหาสาขา แอดมิน) | ทดสอบแล้วบนคอมผู้พัฒนา ผ่าน `deploy/local-pc/compose.yml` |
| `pg_dump` แล้ว `pg_restore` ลงฐานเปล่า ได้จำนวนแถวตรงกัน | ทดสอบแล้ว (1 ธ.ค. 2569) |
| `pg_restore --clean` ทับฐานที่ `schema.sql` สร้างไว้ | **ยังไม่ได้ทดสอบ** |
| `docker-compose.prod.yml` ทั้งไฟล์บนเซิร์ฟเวอร์ใหม่ | **ยังไม่ได้ทดสอบ** ไฟล์นี้ยังมีบริการ `frontend` (Next.js รุ่นเก่า) ที่ Caddy ต้องการให้มีอยู่ |
| Caddy ขอใบรับรอง HTTPS ด้วยโดเมนของมหาวิทยาลัย | **ยังไม่ได้ทดสอบ** |
| เครือข่ายมหาวิทยาลัยอนุญาตให้เรียก Gemini API | **ยังไม่ได้ตรวจ** |
