#  รายงานความพร้อม deploy — แก้ "ไม่น้อยกว่า" + ส่ง sources ออกมาที่ /chat

**2569-10-13 · อนุมัติแล้วและ deploy ขึ้นระบบจริงเมื่อ 2026-10-13T13:12:40Z**

ผลหลัง deploy อยู่ในไฟล์แยก: [DEPLOY_RESULT_NOLESS_2569-10-13.md](DEPLOY_RESULT_NOLESS_2569-10-13.md)

ชุด deploy อยู่ที่ `/home/ubuntu/release-noless-9c247ae` บนเซิร์ฟเวอร์
อิมเมจ build แล้ว ทดสอบแล้ว สำรองแล้ว ย้อนกลับได้

---

## 1. สิ่งที่จะเปลี่ยน

| | ค่า |
|---|---|
| อิมเมจใหม่ | `course-advisor-system-backend:noless-9c247ae` |
| image id | `sha256:fa0b2b6be94365439eba0c7b5ed234d4f9d3b88f9ea8ccbd33c5891418c4cc7c` |
| ขนาด | 447 MB (เท่าเดิม) |
| build เมื่อ | 2026-10-13T12:53:10Z |
| อิมเมจที่รันอยู่ตอนนี้ | `course-advisor-system-backend:2fdc6f2` · `sha256:b6fc0c48f9d19f62…` |
| บริการที่เปลี่ยน | **backend เท่านั้น** |
| migration | **ไม่มี** ไม่แก้ schema ไม่แก้ข้อมูล |
| `.env` / Caddyfile / compose 4 ไฟล์เดิม | **ไม่แตะ** |

ชื่อ tag `noless-9c247ae` มาจาก sha256 ของไฟล์ที่แก้ทั้งสามไฟล์หลัก (7 ตัวแรก)
ไม่ได้ใช้ commit id เพราะการแก้นี้ยังไม่ commit — tag จึงผูกกับเนื้อหาไฟล์โดยตรง

---

## 2. ไฟล์ที่เปลี่ยน — 4 ไฟล์ ไม่มีอย่างอื่น

| ไฟล์ | บรรทัดที่ต่าง | sha256 ในอิมเมจใหม่ |
|---|---|---|
| `backend/app/schemas/chat.py` | 9 | `1337a66c8ab65dba733f03315e05e03d…` |
| `backend/app/services/chat.py` | 15 | `1e1c09f5250e626b1b3464480f5d1643…` |
| `backend/app/services/curriculum_facts.py` | 34 | `075efdc2bae80f619a97a95685f538b8…` |
| `backend/app/services/structured_shadow.py` | 30 | `563d5c66c8c6d38bca71f8e86013deef…` |
| `backend/tests/test_credit_phrase_and_sources.py` | ไฟล์ใหม่ | `14e1047a251dd54c2295d48a7d93633c…` |

พิสูจน์ว่าไม่มีไฟล์อื่นเปลี่ยน — เทียบ `.py` ทุกไฟล์ในอิมเมจใหม่กับในคอนเทนเนอร์ที่รันอยู่
ได้รายการที่ต่างกันแค่ 4 ไฟล์ข้างบน · `llm/`, `db/`, `docker-compose.prod.yml`,
`docker-compose.staging.yml` **ไม่ต่างเลย**

---

## 3. ฐานตั้งต้นที่ใช้ build — และข้อควรระวังที่เจอ

| ที่มา | ลายนิ้วมือ (sha256 ของ `.py` ทั้ง 68 ไฟล์) | ตรงกับคอนเทนเนอร์ไหม |
|---|---|---|
| คอนเทนเนอร์ที่รันอยู่ | `ce6f98753fb09d6e` | — |
| `~/course-advisor-system` (ซอร์สบนเซิร์ฟเวอร์) | `ce6f98753fb09d6e` | **ตรง** ใช้เป็นฐานตั้งต้น |
| `~/release-2fdc6f2/src` (โฟลเดอร์ release เดิม) | `dd2e704029035a60` | **ไม่ตรง** |
| อิมเมจใหม่ (ไม่นับ `tests/`) | `ebabe0c853752188` | ต่างเพราะแก้ 4 ไฟล์ |

**ข้อควรระวัง**: อิมเมจ `2fdc6f2` ที่รันอยู่ **ไม่ได้ build จาก `~/release-2fdc6f2/src`**
มีการ build ทับ tag เดิมด้วยซอร์สที่ต่างออกไปภายหลัง — tag นั้นจึงไม่บอกเนื้อหาที่แท้จริง
รอบนี้จึงทำสองอย่างกันไว้

1. build จาก `~/course-advisor-system` ที่พิสูจน์แล้วว่าตรงกับคอนเทนเนอร์
2. ติด tag `rollback-before-noless` ให้ชี้ **image id** ของตัวที่รันอยู่โดยตรง
   (`b6fc0c48f9d1`) ไม่พึ่ง tag `2fdc6f2` ที่อาจถูกใช้ซ้ำอีก

---

## 4. ผลทดสอบ

### 4.1 ในอิมเมจใหม่ ไม่ต่อฐานข้อมูล

```
ชุดทดสอบ 16 ชุด · จุดตรวจ 29 จุด
ผ่านทั้งหมด
```
log: `~/release-noless-9c247ae/test-unit.log`

### 4.2 ในอิมเมจใหม่ กับข้อมูลจริงในฐาน production — **อ่านอย่างเดียว**

รันผ่าน `docker compose run --rm --no-deps` ด้วยชุด compose เดิม + ไฟล์ pin ใหม่
จึงได้ env และเครือข่ายเหมือน backend จริงทุกอย่าง · `structured_answer()` เปิด session
ของตัวเองแล้ว `rollback()` ทุกครั้ง **ไม่เขียนฐาน ไม่เรียกโมเดล ไม่บันทึกบทสนทนา**

| คำถาม | คำตอบที่ได้ | sources |
|---|---|---|
| วิทยาการคอมพิวเตอร์ 2561 | `…มีจำนวนหน่วยกิตรวมตลอดหลักสูตร **ไม่น้อยกว่า 130** หน่วยกิต` | `cs61.pdf` หน้า 6 · course_id `34c21266…` |
| วิทยาการคอมพิวเตอร์ 2566 | `…**ไม่น้อยกว่า 130** หน่วยกิต` | `cs66.pdf` หน้า 2 · course_id `02bb0f00…` |
| คณิตศาสตร์ (ไม่ระบุปี) | `2569: **ไม่น้อยกว่า 124** / 2564: **ไม่น้อยกว่า 130**` | `ma69.pdf` หน้า 1 + `ma64.pdf` หน้า 6 (2 รายการ) |

`ChatReply` มีคีย์ครบ: `citations, in_scope, reply, search_query, session_id, source, sources, status, top_score`
ค่าตั้งต้น `source=None` · `sources=[]` → ผู้เรียกเดิมที่ไม่รู้จักสองคีย์นี้ทำงานได้เหมือนเดิม

ข้อคณิตศาสตร์ `source` ยังเป็น `None` ตามเดิม (ปุ่มเปิดเอกสารของหน้าเว็บแสดงได้ปุ่มเดียว
จึงไม่ชี้เล่มใดเล่มหนึ่ง) แต่ `sources` มีครบสองฉบับ — พฤติกรรมเดิมไม่เปลี่ยน

log: `~/release-noless-9c247ae/test-realdata.log`

### 4.3 ในเครื่องพัฒนา

| ชุด | ผล |
|---|---|
| `backend/tests/test_credit_phrase_and_sources.py` | 16 ชุด · 29 จุดตรวจ ผ่านหมด |
| `eval/test_chat_eval_mock.py` | 82 จุดตรวจ ผ่านหมด |
| ตรวจเกณฑ์กับคำตอบที่ประกอบจากค่าจริง | ผ่านทั้งสองหมวดทั้งสามข้อ |

### 4.4 dry-run — แตะเฉพาะ backend

```
 Container course-advisor-system-backend-1 Recreate
 Container course-advisor-system-backend-1 Recreated
```

อิมเมจที่ compose จะใช้หลังรวม 5 ไฟล์:

| บริการ | อิมเมจ |
|---|---|
| backend | `course-advisor-system-backend:noless-9c247ae` ← เปลี่ยน |
| frontend | `course-advisor-system-frontend:2fdc6f2` |
| caddy | `caddy:2-alpine` |
| postgres | `pgvector/pgvector:pg16` |
| ollama | `ollama/ollama:latest` |

log: `dryrun-deploy.log` · `dryrun-rollback.log` (ของย้อนกลับก็แตะเฉพาะ backend เช่นกัน)

---

## 5. ของสำรองที่เตรียมไว้

| อะไร | ที่ไหน |
|---|---|
| ฐานข้อมูล | `~/backups/prod_pre_noless_20261013T125552Z.dump` (52 MB · `pg_restore -l` อ่านได้ 282 รายการ) |
| sha256 ของ dump | `510ce1fc542569880388059529cd94caf52c79786f6e549ef98ab4bf05c685c7` |
| อิมเมจเดิม | tag `course-advisor-system-backend:rollback-before-noless` → `sha256:b6fc0c48f9d1…` |
| ซอร์สเดิมทั้งชุด | `~/release-before-noless/` (ลายนิ้วมือ `ce6f98753fb09d6e` ตรงกับคอนเทนเนอร์) |
| ซอร์สเดิมเฉพาะ 4 ไฟล์ | `~/release-noless-9c247ae/before/` |
| ซอร์สชุดใหม่ | `~/release-noless-9c247ae/src/` |

**ไม่จำเป็นต้องคืนฐานข้อมูลเวลาย้อนกลับ** เพราะ deploy นี้ไม่เขียนอะไรลงฐานเลย
dump ที่ทำไว้เป็นประกันเท่านั้น

---

## 6. คำสั่ง deploy — รอคุณอนุมัติ

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "bash /home/ubuntu/release-noless-9c247ae/deploy_noless.sh"
```

สคริปต์ทำ 5 ขั้นและ**หยุดเองถ้าขั้นใดไม่ผ่าน** (`set -euo pipefail`)

1. ตรวจว่ามีอิมเมจใหม่ อิมเมจสำรอง และไฟล์ dump ครบ · บันทึก image id ที่รันอยู่
2. คัดลอกซอร์ส 4 ไฟล์เข้า `~/course-advisor-system` ให้ซอร์สตรงกับอิมเมจ
3. `up -d --no-build --no-deps backend` ด้วยชุด compose 4 ไฟล์เดิม + ไฟล์ pin ใหม่
4. ตรวจว่า image id ของคอนเทนเนอร์ตรงกับอิมเมจใหม่ · รอ `/openapi.json` ตอบ 200 (ไม่เกิน 60 วินาที)
5. เขียน `DEPLOYED.txt` บันทึกวันเวลา image id เดิม/ใหม่ และวิธีย้อนกลับ

**ถ้าต้องย้อนกลับ**

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "bash /home/ubuntu/release-noless-9c247ae/rollback_noless.sh"
```

คืนทั้งซอร์สและอิมเมจ ตรวจลายนิ้วมือซอร์สว่ากลับเป็นชุดเดิมพอดี แล้วยืนยันว่าคำตอบ
กลับไปไม่มีคำว่า "ไม่น้อยกว่า" และไม่มีช่อง `sources` อีก

**ผลข้างเคียงที่ต้องรู้ก่อนกด**

- backend ถูกสร้างคอนเทนเนอร์ใหม่ → ขาดช่วงสองสามวินาที คำขอที่ค้างอยู่ตอนนั้นจะล้ม
- ตัวนับ rate limit เป็น in-memory ต่อ process จะถูกรีเซ็ต
- `LLM_PROVIDER=gemini` อยู่ จึงไม่มีช่วงรอโมเดลโหลดเข้า VRAM เหมือนตอนใช้ ollama
- บริการอื่นไม่ถูกแตะ: postgres, ollama, frontend, caddy, webapi

---

## 7. แผนทดสอบหลัง deploy

รันสองชุด บันทึกคะแนนเนื้อหา แหล่งอ้างอิง และเวลาตอบตามจริง

**7.1 ผ่าน `/chat` (ต้องเข้าสู่ระบบ · วัดได้ทั้งสองหมวด)**

```bash
python eval/chat_eval.py --api http://127.0.0.1:8000 --only-gold --model-note "gemini-3.5-flash-lite · noless-9c247ae"
```

บัญชี `Tester@gmail.com` **ตั้งรหัสใหม่และล็อกอินสำเร็จแล้ว** (เจ้าของโครงการยืนยัน 13 ต.ค. 2569)
ไม่ต้องตั้งรหัสอีก — ดูที่มาของปัญหาเดิมใน [ACCOUNT_LOGIN_DIAGNOSIS_2569-10-13.md](ACCOUNT_LOGIN_DIAGNOSIS_2569-10-13.md)

**7.2 ผ่านหน้าเว็บจริง (ไม่ต้องเข้าสู่ระบบ · วัดได้แค่หมวดเนื้อหา)**

```bash
python eval/web_three_questions.py --out eval/web_three_after_noless.json
```

ค่าที่จะเทียบกับก่อน deploy

| | ก่อน deploy (วัดจริงแล้ว) | หลัง deploy (คาด) |
|---|---|---|
| เนื้อหา `/chat` | 0/3 | 3/3 |
| แหล่งอ้างอิง `/chat` | 0/3 (ไม่มีรายการอ้างอิงเลย) | 3/3 |
| เนื้อหา หน้าเว็บ | 0/3 | 3/3 |
| แหล่งอ้างอิง หน้าเว็บ | วัดไม่ได้ | วัดไม่ได้ (เส้นทางนี้ตัดที่มาออก) |
| เวลาตอบ หน้าเว็บ | 43.7s / 70.5s / 30.8s | วัดใหม่หลัง deploy |

**ตัวเลขที่คาดไว้ไม่ใช่ผล** จะบันทึกเฉพาะที่วัดได้จริงลงรายงาน

---

## 8. ที่ยังไม่ได้ทำและไม่อยู่ในชุดนี้

- **ยังไม่ commit และไม่ push** การแก้ยังอยู่ใน working tree ของ `mko-phase2`
  ซึ่งมีงาน auth ของ Phase 4 ที่ยังไม่ commit ค้างอยู่ก่อนแล้ว ~600 บรรทัดใน 12 ไฟล์
  **ถ้าจะ commit ต้องเลือกเฉพาะ 4 ไฟล์ ไม่ใช่ `git add -A`**
- ยังไม่แก้เวลาตอบ 30–70 วินาทีของเส้นทางฐานข้อมูล (`prepare_answer()` เดินขั้น RAG
  จนจบก่อนถูกแทนทีหลัง งานนั้นถูกทิ้ง) — คนละเรื่องกับการแก้รอบนี้
- ยังไม่ได้ตรวจว่าหน้าเว็บแสดงข้อความที่ยาวขึ้นได้สวยงามไหม
- ยังไม่แตะ cron เก่า ไม่หยุด webapi ไม่เปลี่ยน Caddy ไม่ลบ Supabase
