# ช่องว่างของหลักฐาน และคำสั่งเก็บหลักฐานที่ยังขาด

ตอบผลตรวจของ Codex ข้อ 7 และข้อ 5 ย่อหน้าสุดท้าย

**ไม่ได้เขียน DDL หรือเดาค่าใด ๆ ขึ้นเองเพื่อเติมช่องว่าง** หน้านี้บอกว่าอะไรขาด
ทำไมถึงเติมไม่ได้ในรอบนี้ และต้องรันอะไรจึงจะได้มา

---

## 1. DDL ที่ไม่มีใน repository

### 1.1 `mko.published_subjects` · `mko.published_subject_prerequisites`

ภาพ `er-mko-publish` แสดงสองตารางนี้ และ `009_subject_required_in_group.sql`
ก็ `ALTER` ตารางเหล่านี้ แปลว่า **ตารางมีอยู่จริงบน production** แต่

```
ค้น CREATE TABLE ทั้ง db/schema.sql และ db/migrations/*.sql  ->  ไม่พบ
ค้น CREATE TABLE ทั้ง repository (.sql และ .py)              ->  ไม่พบ
```

**สมมติฐาน** ตารางถูกสร้างบน production ด้วยสคริปต์ที่ไม่ได้เก็บเข้า repository
หรืออยู่ใน migration ของสาขา `site-sync` ที่ยังไม่ merge **ยังไม่ยืนยัน**

### 1.2 `web.news_image_url_backup_20261012`

ตารางสำรองชั่วคราว ไม่มี `CREATE TABLE` ใน repository เช่นกัน
กำกับไว้ในภาพ `er-web` แล้วว่าไม่มี DDL

### 1.3 ฐานข้อมูลในเครื่องช่วยไม่ได้

```
docker exec course-advisor-system-postgres-1 psql -U postgres -d course_advisor \
  -Atc "select table_schema||'.'||table_name from information_schema.tables
        where table_type='BASE TABLE' and table_schema in ('public','mko','web')"
```

ผลเมื่อ 1 พ.ย. 2569 — มีแต่ `public` 9 ตาราง **ไม่มี schema `mko` และ `web` เลย**
แปลว่า migration ไม่ได้ถูก apply ในเครื่อง จึงดึง DDL จากที่นี่ไม่ได้

---

## 2. คำสั่งเก็บหลักฐานที่ยังขาด

ทุกคำสั่งเป็น **การอ่านอย่างเดียว** ไม่เปลี่ยนข้อมูลและไม่ deploy
ต้องรันบนเซิร์ฟเวอร์ production ผ่าน `ssh`

> ⚠️ ชื่อคอนเทนเนอร์บนเซิร์ฟเวอร์ซ้ำกับคอนเทนเนอร์ในเครื่อง
> **ทุกคำสั่งต้องขึ้นต้นด้วย `ssh`** ถ้าลืม คำสั่งจะยิงโดนเครื่องตัวเองเงียบ ๆ

### 2.1 โครงสร้างฐานข้อมูลทั้งหมด (ตอบข้อ 1.1 · 1.2 · 7.2)

```bash
ssh ubuntu@161.118.237.37 \
  "docker exec \$(docker ps -qf name=postgres) \
   pg_dump -U postgres -d course_advisor --schema-only --no-owner --no-privileges" \
  > production-schema-only.sql
```

ได้ DDL ครบทุกตารางรวมสองตารางที่หายไป และนับจำนวนตาราง/FK จริงได้

> `pg_dump` ใส่ตัวระบุแบบสุ่มในบางบรรทัดคอมเมนต์ การ diff สองครั้งจึงไม่เท่ากันเสมอ
> ให้เทียบเฉพาะส่วน `CREATE TABLE` และ `ALTER TABLE ... ADD CONSTRAINT`

### 2.2 จำนวนตารางและคีย์นอกจริง

```bash
ssh ubuntu@161.118.237.37 \
  "docker exec \$(docker ps -qf name=postgres) psql -U postgres -d course_advisor -Atc \
   \"select table_schema, count(*) from information_schema.tables
     where table_type='BASE TABLE' and table_schema not in ('pg_catalog','information_schema')
     group by 1 order by 1\""
```

> ต้องใช้ `-U postgres` เท่านั้น — `information_schema.tables` กรองตามสิทธิ์ของ role
> ถ้าใช้ `advisor_api` จะได้จำนวนที่น้อยกว่าความจริงโดยไม่มีข้อความเตือน

### 2.3 รุ่นโมเดลที่ ollama โหลดอยู่ (ตอบข้อ 4 และ 5)

```bash
ssh ubuntu@161.118.237.37 "docker exec \$(docker ps -qf name=ollama) ollama list"
```

### 2.4 คอนเทนเนอร์ที่รันอยู่จริง และพอร์ตที่เปิด

```bash
ssh ubuntu@161.118.237.37 "docker ps --format '{{.Names}}\t{{.Image}}\t{{.Ports}}'"
```

### 2.5 `webapi` ที่รันจริงยังใช้ Supabase ไหม

```bash
ssh ubuntu@161.118.237.37 \
  "docker exec \$(docker ps -qf name=webapi) sh -lc 'grep -l supabase /app/api/*.js 2>/dev/null; \
   env | grep -o \"^VITE_SUPABASE_URL\"'"
```

ตรวจว่าอิมเมจที่รันอยู่มีโค้ดที่อ่าน Supabase หรือไม่ **อย่าพิมพ์ค่าของตัวแปร**
คำสั่งข้างบนพิมพ์เฉพาะ *ชื่อ* ตัวแปร ไม่ใช่ค่า

### 2.6 คอลัมน์ `provider` ขึ้น production แล้วจริงไหม

```bash
ssh ubuntu@161.118.237.37 \
  "docker exec \$(docker ps -qf name=postgres) psql -U postgres -d course_advisor -Atc \
   \"select column_name, data_type, is_nullable from information_schema.columns
     where table_schema='web' and table_name='ai_settings' order by ordinal_position\""
```

---

## 3. สิ่งที่ยืนยันไม่ได้แม้รันคำสั่งข้างบนครบ

| เรื่อง | ทำไม |
|---|---|
| `sequence-admin-login` · `sequence-admin-authz` · `sequence-ai-rag` ตรงกับ runtime ไหม | ต้องอ่าน log ของคำขอจริงหรือรันทดสอบ ซึ่งรอบนี้สั่งห้ามไว้ |
| ลำดับขั้นใน `dfd-level2-p2` ครบตามโค้ดจริงไหม | อ่านโค้ดได้ แต่ยังไม่ได้ยืนยันกับ log ของคำขอจริง |
| อิมเมจที่รันอยู่ตรงกับ commit ไหน | ต้องเทียบ digest กับ build log ของรอบ release |
| ข้อมูลในตาราง `mko.published_*` ถูกใช้ตอบจริงไหม | ต้องยิงคำถามผ่าน `/api/chat` แล้วดูคำตอบ ซึ่งเป็นการรันทดสอบ |

## 4. ที่ยืนยันแล้วในรอบนี้ และยืนยันอย่างไร

| เรื่อง | วิธียืนยัน |
|---|---|
| เว็บจริงเป็น React + Vite | อ่าน `D:/workspace/LastProject/vite.config.js` และ `src/App.jsx` |
| เส้นทางสาธารณะไม่มีหน้าเข้าสู่ระบบ | ไล่ `path="..."` ทั้งหมดใน `src/App.jsx` — auth อยู่ใต้ `/admin/*` เท่านั้น |
| เว็บจริงไม่เรียก `/api/sci-connect-news` | `grep` ทั้ง `src/` ไม่พบ |
| `allow_fallback = status != "answered"` | `services/chat.py:1834` |
| ตัวดึงข่าวคือ backend job | `jobs/sync_sci_news.py:28-33` |
| `webapi` อ่านข่าวจาก Supabase | `webapi/api/sci-connect-news.js:5,28` |
| cardinality ของ `mko` 4 จุด | `db/migrations/001_mko_structured.sql` |
| `ai_settings.provider` มีใน migration | `db/migrations/010_ai_settings_provider.sql` |
| คะแนนแนะนำสาขาคำนวณเอง | `services/program_match.py:241-244` · Gemini ที่บรรทัด 696 |
| ค่าเปรียบเทียบมาจาก `v_live_values` | `services/program_compare.py:66` |

**ทั้งหมดนี้ยืนยันกับไฟล์ใน repository ไม่ใช่กับ production**
