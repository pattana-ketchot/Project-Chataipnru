# ตรวจรุ่น frontend ที่ production ใช้ และสถานะการเชื่อม Supabase

**10 พ.ย. 2569** · ตรวจ **แบบอ่านอย่างเดียว** — ไม่แก้ไฟล์ ไม่ build ไม่ restart ไม่ deploy
ยิงเฉพาะ `GET` ไม่ส่ง token ไม่ส่ง body · **ไม่มีค่าคีย์ใดอยู่ในเอกสารนี้**

| | |
|---|---|
| รุ่นที่เว็บจริงใช้ | `index-C0CYtAiC.js` + `index-CH6zx3xe.css` · ซอร์สคือคอมมิต **`268535d`** |
| ซอร์สของรุ่นนั้นเปิดดูได้ที่ | `D:/workspace/lastproject-rel-sitesync` (detached HEAD `268535d`) |
| Supabase ในหน้าเว็บ | **ไม่เชื่อมแล้ว** — เหลือเฉพาะชื่อเดิมในคอมเมนต์ |
| Supabase ในระบบ production | **ยังเชื่อมอยู่จริงที่บริการ `webapi`** 5 เส้นทาง · ไม่มีโค้ดชุดปัจจุบันเรียกเลย |
| ที่ยืนยันไม่ได้ในรอบนี้ | พาธและ image บนเครื่อง — `ssh` ถูกปฏิเสธสิทธิ์ (ดูหัวข้อ 6) |

---

## 1. ไฟล์ที่เว็บ production ใช้อยู่

**`https://stpnru-advisor.duckdns.org/`** · ตอบด้วย `Server: Caddy`

| รายการ | ค่า |
|---|---|
| bundle ที่ `index.html` เรียก | `/assets/index-C0CYtAiC.js` · `/assets/index-CH6zx3xe.css` |
| `Last-Modified` ของ `index.html` | `Mon, 09 Nov 2026 06:21:37 GMT` (13:21 น. ไทย) |
| sha256 ของไฟล์ที่โหลดมาจริง | JS `2c19f1a5…` · CSS `0a9d3b70…` · `index.html` `e09c2ba3…` |

**พาธบนเซิร์ฟเวอร์** — `Caddyfile` บล็อก `{$SITE_DOMAIN}` เสิร์ฟไฟล์นิ่งจาก `/srv/web`
(ทั้ง `handle /assets/*` และ `handle` ตัวท้ายที่ `try_files {path} /index.html`) และ
`docker-compose.prod.yml` mount ด้วย `./web:/srv/web:ro` → **`/home/ubuntu/course-advisor-system/web/`**

> พาธนี้มาจากไฟล์ตั้งค่าในคลังและเอกสารเก่าหลายฉบับที่ระบุตรงกัน
> **ไม่ได้ยืนยันด้วยการเข้าเครื่อง** เพราะ `ssh` ถูกปฏิเสธสิทธิ์ในรอบนี้

อีกทางเข้าหนึ่งคือ **เลข IP พอร์ต 80** → `reverse_proxy frontend:3000` ซึ่งเป็น Next.js
ของคลัง backend **ไม่ใช่เว็บนักเรียน** เป็นหน้าทดสอบของหลังบ้าน

## 2. commit ต้นทาง — ยืนยันได้

**`268535d`** = cherry-pick ของ **`05c2d3d`** (สาขาพัฒนา) วางบนฐาน release `e28f1dd`

หลักฐานสามชั้นที่ตรงกัน

1. **sha256 ตรงกันทุกไบต์** ระหว่างไฟล์ที่เว็บเสิร์ฟจริงกับ `dist/` ของ worktree ที่ `268535d`
   ในเครื่องนี้ — ครบทั้ง JS, CSS และ `index.html` (`cmp` ผ่าน)
2. **รายงาน deploy** `docs/FINDMAJOR_COMPARE_BUTTON_DEPLOY_2569-11-09.md` บันทึก hash
   ชุดเดียวกัน และระบุว่าปล่อย `05c2d3d` → `268535d` คอมมิตเดียว
3. **เวลาตรงกัน** — run id `web-run-20261109-062137` ตรงกับ `Last-Modified` ที่เซิร์ฟเวอร์ตอบ

ย้อนกลับ: `cd /home/ubuntu/release-compare-button-2569-11-09 && ./rollback_web.sh --run …/web-run-20261109-062137`
(กลับไป `index-DyIdZ_Dn.js` + `index-Dq8Uebkd.css`)

### สถานะของ worktree ที่เก็บซอร์สรุ่นนี้

| รายการ | ค่า |
|---|---|
| โฟลเดอร์ | `D:/workspace/lastproject-rel-sitesync` |
| HEAD | `268535d64952a1dfa2875e35086858212245829c` |
| branch | **ไม่มี — detached HEAD** (แยกจาก `1e58e23`) ไม่มี branch ใดชี้คอมมิตนี้ |
| สภาพ | สะอาด ไม่มีไฟล์ค้าง (ทั้งก่อนและหลังการตรวจ) |

ไฟล์ที่ควรเปิดดู: `src/` ของโฟลเดอร์นั้น · หน้ารายละเอียดหลักสูตรรุ่นที่เว็บจริงใช้คือ
`src/pages/CourseDetail.jsx` (ไฟล์เดียว 697 บรรทัด ยังไม่ได้แยก) · ไฟล์ที่ build แล้วอยู่ใน `dist/`
ถ้าไม่อยากสลับ branch ใช้ `git show 268535d:src/pages/CourseDetail.jsx` จาก `D:/workspace/LastProject` ได้

## 3. งานในเครื่องที่ยังไม่ได้ deploy

เทียบ tree ของ `268535d` (ของจริง) กับ `prep-step8` (tip ในเครื่อง) → **24 ไฟล์ · +1,489 −658**

**ก) งานจัดโครงสร้าง CourseDetail** (`af8ca2c` `093f77e` `3488f1a` `cbb117d` `13e492b`)
แยก `CourseDetail.jsx` 697→227 บรรทัด · เพิ่ม `src/components/course/` 8 ไฟล์ ·
`hooks/useCourseDetail.js` · `lib/courseDetail.js` · `test/courseDetail.test.mjs` ·
ลบ `lib/scoreDetail.js` · `src/README.md` และรายงานกับภาพผลตรวจ

**ข) งานที่ค้างมาก่อนรอบนี้แล้ว 4 ไฟล์** — ชุด release เลือก cherry-pick เฉพาะบางคอมมิต

| ไฟล์ | คอมมิตที่ยังไม่ปล่อย |
|---|---|
| `src/components/AnswerActions.jsx` · `src/pages/ChatAdvisor.jsx` | `276dc80` ปุ่มเอกสารหนึ่งปุ่มต่อหนึ่งฉบับในแชต |
| `src/pages/Admin/SiteSync.jsx` | `24bf678` ยืนยันก่อนอนุมัติ · `0543cd7` ช่องค้นหา |
| `src/pages/Admin/AiSettings.jsx` | `294d2bb` สวิตช์เลือกผู้ให้บริการโมเดล + ปุ่มตรวจการเชื่อมต่อ |

> **`05c2d3d` ไม่เท่ากับ `268535d`** ต่างกัน 4 ไฟล์ข้างบนนี้ เวลาจะเทียบ "ก่อน–หลัง"
> กับของจริง ต้องยึด `268535d` ไม่ใช่ `05c2d3d`

## 4. Supabase — แยกสามชั้น

### 4.1 ชั้นหน้าเว็บ (`src/`) — ชื่อเดิมและคอมเมนต์เท่านั้น ไม่เชื่อมจริง

พบคำว่า supabase 22 จุดใน 16 ไฟล์ และ **ทุกจุดเป็นคอมเมนต์** ที่เล่าว่าเดิมเคยใช้อะไร เช่น
`siteCourses.js` ("เดิมทุกหน้าเรียก `supabase.from('courses')` เอง รวมเจ็ดจุด") ·
`apiAuth.js` ("มาแทน `supabase.auth`") · `courseStorage.js` / `knowledgeStorage.js`
("มาแทน Supabase Storage") · `ragIngest.js` ("ตาราง `rag_documents` — Phase 4 เลิกใช้แล้ว")

| ตรวจอะไร | ผล |
|---|---|
| `package.json` | **ไม่มี** dependency ที่ชื่อมี supabase |
| `src/lib/supabase.js` | **ไม่มีไฟล์นี้แล้ว** |
| `node_modules/@supabase` | **ไม่มีติดตั้ง** |
| bundle ที่เว็บจริงเสิร์ฟ | `supabase` **0** · `supabase-js` **0** · `VITE_SUPABASE` **0** · `*.supabase.co` **0** · `functions/v1/` **0** |
| `node --test test/noSupabase.test.mjs` บนรุ่น `268535d` | **9/9 ผ่าน** |
| ชุดเดียวกันบน tip `prep-step8` | **9/9 ผ่าน** |

คำว่า `anon` ใน bundle 2 ครั้งเป็น `crossOrigin="anonymous"` และ `<anonymous>` ของโค้ดไลบรารี
ไม่เกี่ยวกับ anon key

ไฟล์ `api/`, `package.json`, `package-lock.json` **ไม่ต่างกันเลย** ระหว่าง `268535d` กับ tip
→ งานที่ยังไม่ deploy ไม่ได้เพิ่มหรือลดการพึ่ง Supabase

### 4.2 ชั้น `api/` ในคลังหน้าเว็บ — **รันอยู่จริงบน production ผ่าน `webapi`**

5 ไฟล์ `import { createClient } from '@supabase/supabase-js'` จริง ไม่ใช่คอมเมนต์

`api/sci-connect-news.js` · `api/sci-connect-news-detail.js` · `api/_lib/adminAuth.js` ·
`api/_lib/aiConfig.js` · `api/_lib/rag.js`
(และ `api/_lib/ingest.js`, `api/admin/ingest.js`, `api/admin/sync-sci-news.js` อ้างต่อจากสามไฟล์หลัง)
อ่านค่าจาก env ชื่อ `VITE_SUPABASE_URL` และ `VITE_SUPABASE_ANON_KEY`

สองข้อนี้ทำให้ **รันจากโฟลเดอร์ LastProject ไม่ได้**: แพ็กเกจที่ import ไม่ได้ประกาศใน
`package.json` และไม่ได้ติดตั้งใน `node_modules` · แต่ **ไม่ได้แปลว่าเป็นโค้ดตาย** —
`webapi/package.json` ประกาศ `@supabase/supabase-js: ^2.112.3` ไว้เอง และ
`webapi/README.md` ระบุว่า **ต้องคัดลอก `api/` จากคลังหน้าเว็บมาวางที่ `webapi/api/` ก่อน build**
(โฟลเดอร์นั้นอยู่ใน `.gitignore` ของคลัง backend บรรทัด 49 จึงไม่มีในเครื่อง)

**ยืนยันว่าเป็นไฟล์ชุดเดียวกัน** — แตกไฟล์สำรอง
`D:/workspace/webapi-api-backup-20261009T204112.tar.gz` (README ระบุว่าคัดมาจาก
`/home/ubuntu/course-advisor-system/webapi/api/` วันที่ 9 ต.ค. 2569) แล้วเทียบกับ `api/`
ของรุ่น `268535d` ทีละไฟล์ → **เนื้อหาเหมือนกันทั้ง 10 ไฟล์**

> hash รวมตามสูตรใน README ได้ `c1639a4d…` ไม่ตรงกับที่บันทึกไว้ `2b67e0f4…`
> สาเหตุคือ **ตัวจบบรรทัด** (ในเครื่องเป็น CRLF · ของเซิร์ฟเวอร์เป็น LF) ไม่ใช่เนื้อหาต่าง
> เทียบเนื้อหาหลังตัด CR แล้วตรงกันทุกไฟล์

ร่องรอยค้างที่พบ: `package-lock.json` ของคลังหน้าเว็บ **ยังล็อก `"@supabase/supabase-js": "^2.112.3"`**
ไว้ ทั้งที่ `package.json` ถอดออกแล้ว (lock ไม่ตรงกับ manifest) — บันทึกไว้ ยังไม่แก้

### 4.3 ชั้นระบบ production — `webapi` ยังต่อ Supabase อยู่จริง

`Caddyfile` บรรทัด 33–39 ส่งสองกลุ่มเส้นทางออกจาก backend

```
handle /api/sci-connect-news*  → reverse_proxy webapi:3001
handle /api/admin/*            → reverse_proxy webapi:3001
```

## 5. ตรวจบริการ `webapi`

โค้ดอยู่ในคลัง backend โฟลเดอร์ `webapi/` — `server.mjs` 261 บรรทัด · `auth.mjs` 461 ·
`db.mjs` 254 · พร้อมชุดทดสอบของตัวเองสามไฟล์ · ฟังที่พอร์ต 3001

เป็น **ตัวครอบ** ที่แปลงคำขอของ Node ให้เป็น `Request` มาตรฐานแล้วส่งเข้าฟังก์ชันของ
คลังหน้าเว็บ โดยไม่แก้ตัวฟังก์ชัน · เส้นทางที่ไม่อยู่ในตาราง `ROUTES` ตอบ `404` เสมอ
และเส้นทางที่ลืมประกาศระดับสิทธิ์จะทำให้บริการ **ไม่ยอมเริ่มทำงานเลย** (`process.exit(1)`)

### ใช้ Supabase ทำอะไร

| ชั้น | ใช้ทำอะไร |
|---|---|
| ยืนยันตัวตน (`auth.mjs`) | `supabase.auth.getUser(token)` **ถามทุกคำขอ** ไม่ถอด JWT เอง เพื่อให้ token ที่ถูกเพิกถอนใช้ไม่ได้ทันที |
| สิทธิ์ | อ่าน `user_profiles` เอา `role, status` ด้วย **anon key + token ของผู้เรียก** ให้ RLS บังคับในนามผู้เรียก · **ไม่ใช้ service-role key** |
| ข่าว | ตาราง `external_news` (2 จุด) |
| คลังความรู้ / RAG | ตาราง `rag_documents` (3 จุด) |
| ตั้งค่า AI | ตาราง `ai_settings` |

เส้นทางสาธารณะไม่รอผลตรวจ token แม้ผู้เรียกส่ง header มา (ตั้งใจ เพื่อให้เนื้อหาสาธารณะ
ไม่ล่มตามเวลา Supabase ล่ม) · `auth.mjs` เขียนกำกับว่าไม่บันทึก token อีเมล หรือ uuid ลง log

**PostgreSQL ของเรา** ใช้เรื่องเดียว — `db.mjs` แปลง `supabase_user_id` → `public.users.id`
สำหรับคอลัมน์ `created_by/updated_by` ของ schema `web` ด้วย role `advisor_web`
ที่มีสิทธิ์อ่าน `public.users` แค่สามคอลัมน์ (`id, is_active, supabase_user_id`) ระดับคอลัมน์
จึงอ่าน email หรือ password_hash ไม่ได้เลยแม้โค้ดจะเขียนผิด

> `webapi/README.md` ยังเขียนว่า "ไม่ได้ต่อฐานข้อมูล PostgreSQL ของเราเลย" ซึ่ง
> **ล้าสมัยแล้ว** — ตั้งแต่ M3 มันต่อ ตามคอมเมนต์ใน `db.mjs` และ `depends_on: postgres`
> ใน `docker-compose.prod.yml`

env ที่ต้องมี: `VITE_SUPABASE_URL` · `VITE_SUPABASE_ANON_KEY` (ทุกเส้นทาง) ·
`GOOGLE_GENERATIVE_AI_API_KEY` ไม่บังคับ ใช้เฉพาะ `/api/admin/ingest` และ compose เว้นว่างไว้โดยตั้งใจ

### สถานะบน production — มีชีวิตครบห้าเส้นทาง แต่ไม่มีใครเรียก

| เส้นทาง | ระดับสิทธิ์ใน `ROUTES` | `GET` ไม่ส่ง token |
|---|---|---|
| `/api/sci-connect-news` | `PUBLIC` | **200** |
| `/api/sci-connect-news-detail` | `PUBLIC` | **400** (ขาดพารามิเตอร์ = ฟังก์ชันทำงาน) |
| `/api/admin/extract-file` | `EDITOR` | **401** |
| `/api/admin/ingest` | `EDITOR` | **401** |
| `/api/admin/sync-sci-news` | `EDITOR` | **401** |

401 ทั้งสามเส้นทางคือด่านสิทธิ์กลางใน `server.mjs` ทำงานจริง

**ไม่มีโค้ดชุดปัจจุบันเรียกเส้นทางเหล่านี้**

* bundle ที่ production เสิร์ฟ: `sci-connect-news` **0 ครั้ง** · `/api/admin/` **0 ครั้ง** —
  หน้าข่าวใช้ `/api/site/external-news` ของ FastAPI แทน (ยิงดู → 200)
* คลัง backend (FastAPI + Next.js): ไม่มีไฟล์ไหนเรียก · เจอแต่คอมเมนต์ว่าเขียนแทนแล้ว
  (`backend/app/api/routes/extract.py` และ `backend/app/main.py:148` → "มาแทน webapi/api/admin/extract-file")
* `/api/admin/ingest` ไร้ผู้เรียกเพราะ `src/lib/ragIngest.js` ฝั่งหน้าเว็บเป็น no-op ไปแล้ว
* ชุดทดสอบของหน้าเว็บมีข้อบังคับเรื่องนี้โดยเฉพาะ ("หน้าเว็บไม่เรียกเส้นทางของ webapi
  ที่อ่าน Supabase") และผ่านทั้งรุ่น `268535d` และ tip

สรุปชั้นนี้: **`webapi` เป็นทางเดียวที่ระบบยังผูกกับ Supabase จริง รับคำขอได้ทั้งห้าเส้นทาง
แม้ไม่มีผู้เรียกในโค้ดชุดปัจจุบัน** และสองเส้นทางสาธารณะเปิดอ่านได้โดยไม่ต้องล็อกอิน

## 6. ข้อจำกัดของการตรวจรอบนี้

* **ไม่ได้เข้าเครื่อง** — `ssh` ถูกปฏิเสธสิทธิ์ (`Production Reads`) จึงยืนยันด้วยตาไม่ได้ว่า
  โฟลเดอร์ `/home/ubuntu/course-advisor-system/web` มีไฟล์ตามนี้ และ **ไม่รู้ว่าคอนเทนเนอร์
  `webapi` ที่รันอยู่ build จากคอมมิตใด** · โค้ดที่อ่านมาจาก worktree
  `experiment/findmajor-fill-published` ซึ่งคอมมิตล่าสุดที่แตะ `webapi/` คือ `427ce19` (10 ต.ค. 2569)
* ไฟล์สำรองลงวันที่ **9 ต.ค. 2569** ยืนยันได้แค่ว่า ณ วันนั้นไฟล์ตรงกับ `api/` ชุดนี้ —
  ถ้ามีใคร build ทับหลังจากนั้นด้วยไฟล์อื่น การตรวจนี้มองไม่เห็น
* ไม่ได้รัน `node --test *.test.mjs` ของ `webapi` เพราะต้องติดตั้ง dependency ก่อน
  ซึ่งเกินขอบเขต "อ่านอย่างเดียว"
* ไม่ได้ดูค่าใน env จริงบนเครื่อง จึงไม่ยืนยันได้ว่า anon key ที่ใช้อยู่เป็นตัวเดียวกับ
  ใน `.env` ของเครื่องนี้
* หลักฐานฝั่ง production ทั้งหมดมาจาก `GET` ที่ไม่ส่ง token — ไม่ได้ทดสอบพฤติกรรม
  เมื่อส่ง token ของผู้มีสิทธิ์
