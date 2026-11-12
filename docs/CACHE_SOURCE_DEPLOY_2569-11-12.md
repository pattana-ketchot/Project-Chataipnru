# ปล่อย Cache Source Fix — ปิดงาน

## CACHE SOURCE DEPLOY SUCCESS

ปล่อย **เฉพาะ backend** สำเร็จ · ตรวจ Fresh RAG → Cache Hit บน production จริงแล้ว ·
**ไม่ได้ rollback**

> **ข้อที่ต้องอ่านคู่กันเสมอ:** เป้าหมาย "คำตอบจากแคชมีปุ่มเปิดเอกสาร" **สำเร็จ** แต่
> **คำตอบสดจาก RAG บน production ยังไม่มีปุ่ม** เพราะชิ้นส่วนที่แก้เรื่องนั้น (ที่มา
> ท้ายสตรีม) ยังไม่ได้ปล่อย — เป็นพฤติกรรมเดิมของ production ไม่ใช่ของใหม่จากรอบนี้
> รายละเอียดในหัวข้อ 8 และ 18

**12 พ.ย. 2569 · 15:37 น.** (08:37 UTC)

---

## 1. Production base commit

| | |
|---|---|
| อิมเมจก่อน deploy | `course-advisor-system-backend:answer-feedback-2569-11-11` · `sha256:44ffef9a65…` |
| ฐานของซอร์ส | branch `release/answer-feedback-2569-11-11` (`048251b`) |
| `/api/health` ก่อนเริ่ม | `{"status":"ok"}` |

ตรวจจากเครื่องจริงด้วย `docker inspect` ก่อนเริ่มทุกครั้ง ไม่ได้เดา

## 2. Cache Source Fix commits

| คอมมิตบน release branch | ที่มา |
|---|---|
| `7dd182c` | cherry-pick ของ **`601a992`** (อนุมัติแล้ว) |
| `9d57ce8` | cherry-pick ของ **`81eb6ef`** (อนุมัติแล้ว) |
| `3467a2e` | **เพิ่มในรอบนี้ตามที่ผู้อนุมัติเลือกทาง A** — ใส่ช่อง `source` ให้คำตอบจากแคช + ปรับชุดทดสอบ |

release branch: **`release/cache-source-2569-11-12`** สร้างจากฐาน production
**ไม่ได้ build จากสายพัฒนา**

### ทำไมต้องมีคอมมิตที่สาม

ตรวจก่อน build แล้วพบว่า **ชุดที่อนุมัติสองคอมมิตเดียว จะไม่มีผลที่ผู้ใช้เห็นเลย**
บนฐานปัจจุบัน เพราะ `/chat-web` ของฐานนี้อ่าน **ช่อง `source` (เอกพจน์)** ไปทำ header
ของปุ่มเอกสาร ส่วนงานที่อ่านช่อง `sources` (พหูพจน์) และท้ายสตรีม **ยังไม่ได้ปล่อย**

จึงหยุดก่อน build แล้วรายงาน → ผู้อนุมัติเลือก **ทาง A** → เติมหนึ่งบรรทัด
`source=(list(hit.get("sources") or []) or [None])[0]` ซึ่งเป็นการเติมช่องที่ฐานอ่านอยู่แล้ว
ไม่ได้เพิ่มกลไกใหม่ และแถวแคชเก่าที่ไม่มีที่มายังได้ `None` เหมือนเดิม (ไม่เดาอะไรเพิ่ม)

## 3. Backend image ก่อน deploy

`course-advisor-system-backend:answer-feedback-2569-11-11` · `sha256:44ffef9a652d7d18a57a51517eafe44d79c4681c8bbf64e2023de5055da6720b`

## 4. Backend image หลัง deploy

**`course-advisor-system-backend:cache-source-2569-11-12`** — build แบบ **ซ้อนทับ**
อิมเมจเดิม (ไม่ได้ build จากซอร์สทั้งก้อน) · ไม่ได้ทับ tag เดิม อิมเมจเก่ายังอยู่ครบ

## 5. Git diff summary

```
$ git diff --stat release/answer-feedback-2569-11-11 HEAD
 backend/app/services/answer_cache.py   |  61 ++++-
 backend/app/services/chat.py           |  14 +
 backend/tests/test_cache_source.py     | 457 +++++++++++++++++++++++++++
 docs/CACHE_SOURCE_DEPLOY_2569-11-12.md | (เอกสารรอบนี้)
```

**ไฟล์โค้ดที่เปลี่ยนมีสองไฟล์** · ไม่มี frontend · ไม่มี `src/` · ไม่มี migration ·
ไม่มี schema · ไม่มี docker-compose · ไม่มี Caddyfile · ไม่มี LLM/embedding/retrieval config ·
ไม่มี `program_match.py` · `program_edition.py` · `site.py` · `site_admin.py` · `web_compat.py`

## 6. Test results

| ชุด | ผล |
|---|---|
| `test_cache_source.py` (ในชุดปล่อย) | **38/38 ผ่าน** |
| `test_cache_source.py` (รันใน **อิมเมจจริง** ขั้นที่ 5 ของสคริปต์) | **38/38 ผ่าน** |
| `test_answer_feedback.py` | ผ่านทั้งหมด |
| `test_llm_usage_counter.py` | ผ่านทั้งหมด |
| `test_answer_source_trailer.py` · `test_source_headers.py` | **ไม่มีบนฐาน production** — มากับงานที่ยังไม่ปล่อย (ตัวเลข 22/22 ในโจทย์เป็นของสายพัฒนา) |
| frontend | **ไม่ได้รัน** — รอบนี้ไม่แตะหน้าเว็บ |

ข้อที่พึ่งงานท้ายสตรีมในชุดทดสอบถูกทำให้ **ข้ามอย่างชัดเจน** บนฐานที่ยังไม่มีของนั้น
(พิมพ์ `[ข้าม] … ฐานนี้ยังไม่มีงานท้ายสตรีม`) แทนที่จะล้ม

## 7. Health check

```
[2/8] health ก่อนปล่อย      ผ่านครั้งแรก · HTTP 200 · status=ok
[7/8] health หลังสลับ        ครั้งที่ 1 HTTP 502 (คอนเทนเนอร์เพิ่งเริ่ม) · ครั้งที่ 2 HTTP 200 status=ok
[8/8] เส้นทางอ่านอย่างเดียว   GET /api/site/answer-feedback -> 405 · /api/site-admin/answer-feedback -> 401
หลังตรวจรับเสร็จ            /api/health = {"status":"ok"}
```

ช่วงที่เว็บล่ม: **ไม่มี** — 502 ครั้งเดียวตอนคอนเทนเนอร์เพิ่งเริ่ม แล้วผ่านภายใน 2 วินาที

## 8. Fresh RAG test (Test A)

คำถาม: **"วิชาฝึกประสบการณ์วิชาชีพของสาขาวิทยาการคอมพิวเตอร์กำหนดไว้กี่หน่วยกิต"**
(เลือกคำถามที่ต้องตอบจากเอกสาร ไม่ใช่ทางเร็วของฐานข้อมูลหลักสูตร)

| ข้อตรวจ | ผล |
|---|---|
| ได้คำตอบ | **PASS** — ตอบว่าไม่น้อยกว่า 7 หน่วยกิต · log: `source=rag status=answered total=3632ms` |
| มีที่มาในข้อความ | **PASS** — `ที่มา: cs61.pdf หน้า 189` |
| มี header ที่มา / ปุ่มเปิดเอกสาร | **ไม่มี** — ดูคำอธิบายด้านล่าง |
| feedback ทำงาน | **PASS** |
| error | **ไม่มี** |

**ทำไมคำตอบสดยังไม่มีปุ่ม** — header ของคำตอบออกไปพร้อมไบต์แรก แต่หลังบ้านรู้ว่า
"หน้าไหนรองรับคำตอบ" หลังโมเดลเขียนจบ · งานที่แก้เรื่องนี้คือการส่งที่มาต่อท้ายสตรีม
(`f50c345` + หน้าเว็บ `7b1668d`) ซึ่ง **ยังไม่ได้ปล่อย** และอยู่นอกขอบเขตที่อนุมัติรอบนี้
**เป็นพฤติกรรมเดิมของ production ไม่ใช่ของใหม่หรือการถดถอยจากรอบนี้**

## 9. Cache Hit test (Test B) — **ข้อหลักของ release นี้**

ถามข้อความเดิมทุกตัวอักษรในหน้าใหม่ (ไม่มีประวัติ จึงเข้าเงื่อนไขแคช)

| ข้อตรวจ | ผล |
|---|---|
| เป็นคำตอบจากแคชจริง | **PASS** — log: `ใช้คำตอบจากแคช` · `cache_hit=7ms` · `total=19ms` (เทียบกับ 3,632 ms ตอนตอบสด) |
| คำตอบเหมือนเดิม | **PASS** — ข้อความและบรรทัดที่มาตรงกัน |
| source ยังอยู่ | **PASS** |
| `document_id` ยังอยู่ | **PASS** — `X-Source-Document: 3f1b27df-5b16-443a-92be-6a23b9e658f9` |
| ปุ่มเปิดเอกสารขึ้น | **PASS** — `ดูเอกสารหลักสูตร · cs61.pdf · หน้า 189` |
| เปิดเอกสารได้ | **PASS** — `GET /api/documents/3f1b27df…/pdf` → **200** · `application/pdf` · 2,757,531 ไบต์ · ขึ้นต้นด้วย `%PDF-` |
| หน้า PDF ถูกต้อง | **PASS** — ลิงก์ชี้ `#page=189` ตรงกับ `X-Source-Page: 189` และบรรทัดที่มา |
| ชื่อไฟล์/หลักสูตรถูก | **PASS** — `cs61.pdf` · `หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาการคอมพิวเตอร์ (พ.ศ. 2561)` |
| `cited=true` | **PASS** — กดปุ่มให้คะแนนแล้วส่ง `{"helpful":true,"cited":true}` |
| feedback ทำงาน | **PASS** — ขึ้นคำขอบคุณตามปกติ |

## 10–13. ผลแยกตามที่โจทย์กำหนด

```
Fresh RAG:        PASS (ตอบได้ มีที่มาในข้อความ) · แต่ยังไม่มีปุ่ม — ข้อจำกัดเดิมของ production
Cache Hit:        PASS
Document button:  PASS (บนคำตอบจากแคช)
document_id:      PASS
cited:            PASS (true)
Cache write:      PASS (ไม่มีข้อความ "เก็บคำตอบลงแคชไม่สำเร็จ" และคำตอบถูกหยิบกลับมาใช้ได้จริง)
Backend health:   PASS
```

**Backend log verification** — ค้นคำว่า `แคช` · `cache` · `citations` · `jsonb` · `psycopg` ·
`Traceback` · `ERROR` · `WARNING` ใน 10 นาทีหลัง deploy พบเพียง

```
INFO:course_advisor:ใช้คำตอบจากแคช
INFO:course_advisor:timing /chat-web … cache_hit=7ms … source=rag status=answered outcome=ok
```

**ไม่พบ error ของการเขียนแคชเลย** — และการที่คำตอบถูกหยิบกลับมาพร้อมที่มาครบ
พิสูจน์ว่า PostgreSQL รับค่า jsonb รูปออบเจกต์และคืนกลับได้จริง (ปิดข้อจำกัดที่ค้างมา
จากรายงานความเข้ากันได้)

## 14. Rollback result

**ไม่ได้ rollback** — ทุกด่านผ่าน

ถ้าต้องย้อน: `cd /home/ubuntu/release-cache-source-2569-11-12 && ./rollback_backend.sh`
(กลับไป `answer-feedback-2569-11-11` ซึ่งยังอยู่บนเครื่อง) · ไม่ต้องย้อนฐานข้อมูล
เพราะรอบนี้ไม่มี migration และแถวแคชรูปใหม่ยังอ่านได้ด้วยโค้ดเก่า **ยกเว้น** ที่มา
จะถูกมองข้ามไป (โค้ดเก่าอ่านช่องนั้นเป็นอาร์เรย์) — คำตอบยังตอบได้ตามปกติ

## 15. Frontend ไม่ได้ deploy

**ยืนยัน** — บันเดิลที่เสิร์ฟยังเป็น `index-zbprvlSq.js` ตัวเดิม ไม่ได้ build ไม่ได้วางไฟล์ใด

## 16. Database migration ไม่ได้รัน

**ยืนยัน** — ชุดนี้ไม่มี migration · ไม่มี `ALTER TABLE` / `CREATE TABLE` ·
ไม่ได้แตะ schema · ไม่ได้ล้างแคช · ไม่ได้เพิ่ม `_LOGIC_VERSION`

## 17. สิ่งที่ไม่ได้เปลี่ยน

LLM · Gemini · Ollama · embedding · pgvector · retrieval · recommendation/scoring ·
feedback · Admin Feedback UI · frontend · Website Source · crawler · ingestion ·
`sci.pnru.ac.th` · `scipnru.com` · environment variables · Caddy · webapi · Supabase ·
production database schema

**ไม่ได้ push และไม่ได้ merge** — release branch อยู่ในเครื่องเท่านั้น และมีเฉพาะสาม
คอมมิตข้างต้นต่อจากฐาน production

## 18. Remaining limitations

1. **คำตอบสดจาก RAG ยังไม่มีปุ่มเปิดเอกสาร** (หัวข้อ 8) — ต้องปล่อยงานที่มาท้ายสตรีม
   (`f50c345` + `7b1668d`) จึงจะครบ · ตอนนี้จึงเป็นสภาพที่ **คำตอบจากแคชมีปุ่ม แต่
   คำตอบสดยังไม่มี** ซึ่งกลับด้านกับที่คาดไว้ตอนเขียนโจทย์
2. คำตอบที่มาจาก **ทางเร็วของฐานข้อมูลหลักสูตร** (`source=structured`) ยังไม่มีปุ่ม
   เพราะที่มาของมันไม่มี `document_id` — เป็นพฤติกรรมเดิม ไม่ได้แตะในรอบนี้
3. แถวแคชเก่าที่เขียนไว้ก่อนรอบนี้ยังไม่มีที่มา จึงยังไม่มีปุ่ม จนกว่าจะถูกแทนที่
   ตามธรรมชาติเมื่อ `corpus_version` เปลี่ยน (ตามที่ตกลงไว้ ไม่ล้างแคช)
4. ตรวจรับทำกับคำถามเดียว (หนึ่งรอบ Fresh + หนึ่งรอบ Cache) — เรียกโมเดลไปหนึ่งครั้ง
   และตัวนับคะแนนเพิ่มหนึ่งครั้งจากการกดปุ่มตรวจ `{"helpful":true,"cited":true}`
