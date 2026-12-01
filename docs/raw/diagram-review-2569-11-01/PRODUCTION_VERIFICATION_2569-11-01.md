# ผลตรวจ production แบบอ่านอย่างเดียว

วันที่ 1 พฤศจิกายน 2569 · `ubuntu@161.118.237.37`

**ทุกคำสั่งเป็นการอ่านอย่างเดียว ไม่เปลี่ยนข้อมูล ไม่ deploy ไม่รันชุดทดสอบ**
มีการเรียก API หนึ่งครั้งเพื่อตอบคำถามเรื่อง Supabase ระบุไว้ในหัวข้อ 2

---

## 1. คอนเทนเนอร์ที่รันอยู่จริง

```
docker ps --format '{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}'
```

| คอนเทนเนอร์ | อิมเมจ | สถานะ | พอร์ตที่ผูก |
|---|---|---|---|
| `course-advisor-system-caddy-1` | `caddy:2-alpine` | Up 5 weeks | **`0.0.0.0:80->80` · `0.0.0.0:443->443`** |
| `course-advisor-system-backend-1` | `course-advisor-system-backend:credits-verified-2569-10-30` | Up 41 hours | `8000/tcp` (ไม่ผูกออก) |
| `course-advisor-system-webapi-1` | `course-advisor-system-webapi` | Up 2 weeks (healthy) | `3001/tcp` (ไม่ผูกออก) |
| `course-advisor-system-frontend-1` | `course-advisor-system-frontend:2fdc6f2` | Up 4 weeks | `3000/tcp` (ไม่ผูกออก) |
| `course-advisor-system-postgres-1` | `pgvector/pgvector:pg16` | Up 2 months (healthy) | `5432/tcp` (ไม่ผูกออก) |
| `course-advisor-system-ollama-1` | `ollama/ollama:latest` | Up 2 months (healthy) | `11434/tcp` (ไม่ผูกออก) |
| `db-viewer` | `adminer:latest` | Up 6 weeks | `127.0.0.1:18081->8080` |

**ยืนยันแล้ว**

- **7 คอนเทนเนอร์** ตรงกับที่ภาพ `architecture` เขียนไว้
- **caddy เป็นตัวเดียวที่ผูกพอร์ตออก `0.0.0.0`** ตัวอื่น expose ภายในเท่านั้น
- **`db-viewer` ผูก `127.0.0.1` จริง** เข้าจากภายนอกไม่ได้ ต้องผ่าน SSH tunnel
- **ไม่มี `ingest-worker` รันอยู่** ตรงกับ `profiles: ["worker"]` และ `restart: "no"`
- `db-viewer` ไม่ได้อยู่ใน compose ของ repo แต่รันอยู่จริง — ตรงกับที่เขียนกำกับไว้

**ยังไม่ได้ตรวจ** รุ่นโมเดลที่ ollama โหลดอยู่

---

## 2. `webapi` ยังเรียก Supabase จริงหรือเป็นโค้ดเก่า

**คำตอบ: ใช้งานได้จริง ไม่ใช่โค้ดที่ตายแล้ว**

### 2.1 โค้ดในอิมเมจที่รันอยู่

```
docker exec course-advisor-system-webapi-1 sh -lc 'grep -rl supabase /app/api'
```

พบ **7 ไฟล์** — `_lib/rag.js` · `_lib/ingest.js` · `_lib/aiConfig.js` · `_lib/adminAuth.js`
· `sci-connect-news.js` · `sci-connect-news-detail.js` · `admin/ingest.js`

### 2.2 ตัวแปรสภาพแวดล้อม

พิมพ์เฉพาะ**ชื่อ**ตัวแปรและสถานะว่ามีค่าหรือไม่ **ไม่พิมพ์ค่า**

| ตัวแปร | สถานะ |
|---|---|
| `VITE_SUPABASE_URL` | มีค่า |
| `VITE_SUPABASE_ANON_KEY` | มีค่า |
| `WEBAPI_DB_HOST` · `WEBAPI_DB_PORT` · `WEBAPI_DB_NAME` · `WEBAPI_DB_USER` | มีค่า |
| `ADVISOR_WEB_PASSWORD` | มีค่า |

### 2.3 เส้นทางที่ลงทะเบียนตอนเริ่ม

```
[webapi] พร้อมให้บริการ /api/sci-connect-news-detail (PUBLIC)
[webapi] พร้อมให้บริการ /api/sci-connect-news (PUBLIC)
[webapi] พร้อมให้บริการ /api/admin/extract-file (EDITOR)
[webapi] พร้อมให้บริการ /api/admin/ingest (EDITOR)
[webapi] พร้อมให้บริการ /api/admin/sync-sci-news (EDITOR)
[webapi] ตั้งค่าฐานข้อมูลแล้ว: advisor_web@postgres:5432/course_advisor
[webapi] ฟังที่พอร์ต 3001 · 5 เส้นทาง
```

เส้นทางข่าวทั้งสองเป็น **PUBLIC** และลงทะเบียนไว้จริง

### 2.4 เรียกจริงหนึ่งครั้ง

เรียกจาก**ภายในคอนเทนเนอร์** ไปที่ `127.0.0.1:3001` ไม่ได้ผ่านอินเทอร์เน็ต

```
HTTP/1.1 200 OK
ขนาดที่ได้: 2013 ไบต์
{"news":[{"slug":"facebook-...","title":"SCI Connect ฉบับที่ 34 ปีที่ ...
```

**ตอบ 200 พร้อมข้อมูลข่าวจริงจาก Supabase**

### 2.5 มีใครเรียกจริงหรือไม่ — **ยังตอบไม่ได้**

`Caddyfile` **ไม่ได้ตั้ง `log` ของคำขอไว้** (`grep -c log` ได้ 0) บันทึกของ caddy
ย้อน 14 วันมีเพียง 172 บรรทัด ซึ่งเป็นบันทึกของระบบไม่ใช่บันทึกคำขอ
จึงพิสูจน์จากบันทึกไม่ได้ว่ามีใครเรียกเส้นทางนี้หรือไม่

**สิ่งที่ยืนยันได้** เส้นทางเปิดอยู่และทำงานได้
**สิ่งที่ยืนยันไม่ได้** มีคนเรียกจริงหรือไม่
**สิ่งที่รู้จากฝั่งหน้าเว็บ** `grep` ทั้ง `D:/workspace/LastProject/src` ไม่พบ
`/api/sci-connect-news` เลย — หน้าเว็บปัจจุบันเรียก `/api/site/external-news` ของ backend แทน

> **ข้อสรุปที่เขียนลงภาพ** Supabase เป็นปลายทางของเส้นทางสาธารณะที่ยังเปิดและตอบได้จริง
> แต่หน้าเว็บปัจจุบันไม่เรียก — ไม่ได้เขียนว่า "ตายแล้ว" และไม่ได้เขียนว่า "ใช้อยู่"

---

## 3. โครงสร้างฐานข้อมูลจริง

### 3.1 จำนวนตาราง วิว และคีย์นอก

| schema | ตารางบน production | ตารางที่ repo ประกาศ | ส่วนต่าง |
|---|---|---|---|
| `public` | 14 | 14 | — |
| `mko` | **22** | 20 | +2 |
| `web` | **7** | 5 | +2 |
| **รวม** | **43** | 39 | **+4** |

| รายการ | production |
|---|---|
| คีย์นอก | **73** |
| วิว | **10** (อยู่ใน `mko` ทั้งหมด) |

### 3.2 สี่ตารางที่ไม่มี DDL ใน repo

| ตาราง | หมายเหตุ |
|---|---|
| `mko.published_subjects` | **ดึง DDL มาแล้ว** → `schema/production__published_subjects.sql` |
| `mko.published_subject_prerequisites` | **ดึง DDL มาแล้ว** → ไฟล์เดียวกัน |
| `web.news_image_url_backup_20261012` | ตารางสำรอง |
| `web.ai_settings_backup_switch` | ตารางสำรอง |

### 3.3 คีย์ของสองตารางที่เพิ่งได้ DDL

| ตาราง | PK | FK |
|---|---|---|
| `mko.published_subjects` | `(publication_id, course_id, code)` | `publication_id -> mko.publications(id) CASCADE`<br>`course_id -> public.courses(id) CASCADE`<br>`document_id -> public.course_documents(id) SET NULL` |
| `mko.published_subject_prerequisites` | `(publication_id, course_id, subject_code, prerequisite_code)` | สามคีย์เดียวกัน |

ดัชนี `idx_published_subjects_lookup` บน `(course_id, code)`

ทั้งสองตารางมี `source_filename` `page_start` `page_end` `quote` `reviewed_by` เป็น `NOT NULL`
— **ทุกแถวที่เผยแพร่ต้องมีหลักฐานเลขหน้าและคนตรวจเสมอ** บังคับที่ระดับฐานข้อมูล

### 3.4 วิวทั้ง 10

`mko.v_crawl_pending` · `v_crawl_queue` · `v_live_list_items` · `v_live_publication`
· `v_live_subject_prerequisites` · `v_live_subjects` · `v_live_values`
· `v_published_curricula` · `v_published_field_values` · `v_published_list_items`

เอกสารเดิม `DATABASE_DIAGRAMS_AND_DICTIONARY.md` ระบุ **6 วิว** — **ไม่ตรง** ของจริงมี 10

### 3.5 `web.ai_settings` บน production

| คอลัมน์ | ชนิด | null |
|---|---|---|
| `id` | smallint | NO |
| `model` | varchar | **YES** |
| `updated_by` | uuid | YES |
| `updated_at` | timestamptz | NO |
| `provider` | **varchar** | YES |

**`provider` มีอยู่จริงบน production** และ `model` เป็น nullable แล้ว
ยืนยันว่า `010_ai_settings_provider.sql` ถูก apply แล้ว

---

## 4. ตัวเลขที่ต้องแก้ในเอกสารเดิม

| ที่ไหน | เคยเขียน | ของจริง |
|---|---|---|
| ชุดตรวจรอบ 1–2 | 39 ตาราง | **43** |
| ชุดตรวจรอบ 1–2 | คีย์นอก 67 | **73** |
| `DATABASE_DIAGRAMS_AND_DICTIONARY.md` | 28 ตาราง PostgreSQL | **43** |
| `DATABASE_DIAGRAMS_AND_DICTIONARY.md` | 6 วิว | **10** |
| `DATABASE_DIAGRAMS_AND_DICTIONARY.md` | คีย์นอก 60 | **73** |

> ตัวเลขในชุดตรวจรอบก่อนไม่ผิดในตัวเอง เพราะกำกับไว้ว่านับจาก DDL ใน repo
> แต่ **อย่านำไปใช้เป็นจำนวนบน production** ตัวเลขที่ถูกคือคอลัมน์ขวาของตารางนี้

---

## 5. คำสั่งที่ใช้ทั้งหมด

ทุกคำสั่งขึ้นต้นด้วย `ssh` เพราะชื่อคอนเทนเนอร์ซ้ำกับคอนเทนเนอร์ในเครื่อง

```bash
ssh -i ~/.ssh/oci.key ubuntu@161.118.237.37 "docker ps --format '{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}'"
ssh ... "docker exec course-advisor-system-webapi-1 sh -lc 'grep -rl supabase /app/api'"
ssh ... "docker exec course-advisor-system-webapi-1 sh -lc 'env | cut -d= -f1 | sort'"
ssh ... "docker logs course-advisor-system-webapi-1 2>&1 | head -20"
ssh ... "docker exec course-advisor-system-webapi-1 sh -lc 'wget -q -O /tmp/n.json -S http://127.0.0.1:3001/api/sci-connect-news'"
ssh ... "docker exec course-advisor-system-postgres-1 pg_dump -U postgres -d course_advisor --schema-only --no-owner --no-privileges --no-comments -t mko.published_subjects -t mko.published_subject_prerequisites"
ssh ... "docker exec course-advisor-system-postgres-1 psql -U postgres -d course_advisor -Atc '...'"
```

**ใช้ `-U postgres` เสมอ** เพราะ `information_schema.tables` กรองตามสิทธิ์ของ role
ถ้าใช้ `advisor_api` จะได้จำนวนน้อยกว่าความจริงโดยไม่มีข้อความเตือน

**ไม่ได้เก็บ** ข้อมูลแถวใด ๆ · ค่าของตัวแปรสภาพแวดล้อม · คีย์ · รหัสผ่าน
ไฟล์ `production__published_subjects.sql` มีแต่ DDL และตัด `\restrict` token ของ `pg_dump` ออกแล้ว
