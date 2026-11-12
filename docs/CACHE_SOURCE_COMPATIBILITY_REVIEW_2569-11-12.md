# ตรวจความเข้ากันได้ก่อนปล่อย — ที่มาของคำตอบที่เก็บในแคช

## CACHE SOURCE COMPATIBILITY READY FOR DEPLOY

**พร้อมปล่อยในแง่ของโค้ดและความเข้ากันได้** · แต่ **ยังไม่ได้ทดสอบกับ PostgreSQL runtime จริง**
เพราะเครื่องนี้ไม่มีฐานข้อมูลสำหรับทดสอบ (ดูหัวข้อ 1 และ 10) — ข้อนี้ต้องยอมรับความเสี่ยง
หรือตรวจตอน deploy ตามขั้นตอนที่เสนอไว้ท้ายรายงาน · **ห้ามอ่านรายงานนี้ว่า fully verified**

**12 พ.ย. 2569** · branch `review/cache-source-2569-11-12` · คอมมิตที่ตรวจ **`601a992`**
(+ `81eb6ef` ที่เพิ่มชุดทดสอบของรอบนี้) · **ยังไม่ deploy ไม่ push ไม่ merge**

---

## 1. PostgreSQL JSONB verification

ตรวจจาก `db/schema.sql` และไฟล์ migration ทั้งหมดในคลัง

```sql
CREATE TABLE chat_answer_cache (
    question_key    TEXT PRIMARY KEY,
    corpus_version  TEXT NOT NULL,
    status          TEXT NOT NULL,
    reply           TEXT NOT NULL,
    citations       JSONB NOT NULL DEFAULT '[]',
    hits            INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_chat_answer_cache_version ON chat_answer_cache(corpus_version);
```

| สิ่งที่ตรวจ | ผล |
|---|---|
| `citations` เป็น `JSONB` | **ใช่** |
| CHECK constraint ที่บังคับให้เป็นอาร์เรย์ | **ไม่มี** — ทั้งตารางไม่มี CHECK เลย |
| trigger ที่ผูกกับตารางนี้ | **ไม่มี** — trigger ในสคีมามีสามตัว ผูกกับ `users` · `user_profiles` · `courses` เท่านั้น |
| generated column | **ไม่มี** |
| index ที่ขึ้นกับโครงสร้างของ `citations` | **ไม่มี** — ดัชนีเดียวของตารางอยู่ที่ `corpus_version` |
| default เดิม (`'[]'`) | **ยังทำงานได้** — เป็น default ของคอลัมน์ ใช้เมื่อ INSERT ไม่ระบุค่า ส่วนโค้ดระบุค่าเสมอ · แถวที่ได้ default จะถูกอ่านเป็นอาร์เรย์ว่าง → `_unpack` คืน `([], [])` |
| migration ที่แตะตารางนี้หลังสร้าง | **ไม่มี** — ค้นทั้ง `db/` เจอเฉพาะใน `schema.sql` |

### ที่ยังทดสอบไม่ได้

**ไม่มี PostgreSQL ให้ทดสอบบนเครื่องนี้** — ตรวจแล้ว: ไม่มี `psql` · ไม่มีบริการ PostgreSQL
บน Windows · ไม่มีอะไรฟังที่พอร์ต 5432 · Docker daemon ไม่ทำงาน (`docker version` ต่อ
ไม่ได้) จึงยกฐานข้อมูลสำหรับทดสอบขึ้นมาไม่ได้ · และ **ห้ามแตะฐานข้อมูล production**
ตามข้อ 7 ของโจทย์

ดังนั้นสามข้อนี้ **ยัง verify กับ PostgreSQL runtime ไม่ได้**

1. INSERT ค่า jsonb รูปออบเจกต์ลงคอลัมน์จริงผ่าน psycopg
2. SELECT กลับจากคอลัมน์จริง
3. `lookup()` ทำงานกับข้อมูลที่มาจากฐานจริง

สิ่งที่พอจะบอกได้จาก schema: คอลัมน์เป็น `JSONB` ธรรมดา ไม่มีเงื่อนไขใดบังคับรูป และ
ค่าที่โค้ดส่งเข้าไปคือ **ข้อความ** ที่ฝั่ง SQL cast เป็น jsonb เอง (`CAST(:citations AS jsonb)`)
JSON object เป็นค่าที่ถูกต้องของชนิด jsonb เช่นเดียวกับ array

## 2. psycopg serialization / deserialization verification

ทดสอบ **ตัวถอดของ psycopg เองแบบออฟไลน์** (psycopg 3.3.4 ที่ติดตั้งอยู่) ด้วย
`psycopg.adapt.Transformer` + loader ของ OID 3802 (jsonb) ซึ่งเป็นโค้ดเส้นเดียวกับที่
psycopg ใช้แปลงค่าของคอลัมน์ jsonb ตอนอ่านแถวจริง

| ตรวจ | โหมดข้อความ | โหมดไบนารี |
|---|---|---|
| รูปเก่า `[{"chunk_id":"chunk-1","score":0.9}]` → `list` | **ผ่าน** | **ผ่าน** |
| รูปใหม่ `{"citations":[…],"sources":[…]}` → `dict` | **ผ่าน** | **ผ่าน** |
| ต่อเข้า `_unpack()` แล้วได้ `(citations, sources)` ถูกต้อง | **ผ่าน** | **ผ่าน** |

ฝั่งเขียน: โค้ดเรียก `json.dumps(...)` เองแล้วส่งเป็น **`str`** (ยืนยันด้วยการตรวจชนิดของ
พารามิเตอร์ในชุดทดสอบ) ไม่ได้พึ่งตัวแปลงชนิดของ psycopg และ SQL ใช้ `CAST(... AS jsonb)`
อยู่แล้วตั้งแต่ก่อนการแก้ครั้งนี้ — **เส้นทางเขียนจึงไม่เปลี่ยนพฤติกรรมของไดรเวอร์เลย
เปลี่ยนแค่เนื้อข้อความ JSON ข้างใน**

> ยังเหลือส่วนที่พิสูจน์ไม่ได้: ตัว PostgreSQL รับค่าแล้วเก็บ/คืนกลับจริง (ดูข้อจำกัด)

## 3. Call-site audit

ค้นทั้งคลัง (`backend/` · `eval/` · `pipeline/` · `scripts/` · `tools/` · `db/`)

| คำค้น | ผลที่พบ |
|---|---|
| `chat_answer_cache` | `answer_cache.py` (UPDATE/INSERT) · `docs/ER_DIAGRAM_PUBLIC_SCHEMA.py` (แค่ชื่อในผัง) · `docs/raw/.../10-cache-invalidate.sql` (สคริปต์เก่าที่ลบแถว ไม่อ่านเนื้อช่อง) |
| `jsonb_array_elements` / `jsonb_array_length` / `citations->` / `citations[` | **ไม่พบเลย** — ไม่มี SQL ที่ไหนปฏิบัติกับช่องนี้แบบอาร์เรย์ |
| `answer_cache.lookup` / `cache_lookup` | `chat.py:1594` (ที่เดียว) + ตัวแทนปลอมในชุดทดสอบสามไฟล์ |
| `answer_cache.store` / `cache_store` | `chat.py:2185` (`/chat`) และ `chat.py:2355` (`/chat-web`) + ตัวแทนปลอมในชุดทดสอบ |

**ผู้อ่านค่าในช่องนี้มีที่เดียวคือ `answer_cache.lookup()`** การเปลี่ยนรูปจึงไม่กระทบ
โค้ดส่วนอื่น · ส่วนผู้อ่าน *ผลลัพธ์ของ lookup* คือ `prepare_answer` ซึ่งใช้
`hit["citations"]` (ยังเป็นอาร์เรย์เหมือนเดิม) และ `hit.get("sources")` แบบ `.get`
ตัวแทนปลอมในชุดทดสอบเดิมที่คืน dict โดยไม่มีคีย์ `sources` จึงยังทำงานได้ ไม่ KeyError

## 4. `store()` audit

| สิ่งที่ตรวจ | ผล |
|---|---|
| จุดเรียกมีกี่จุด | **2 จุด** — `/chat` (`answer_question`) และ `/chat-web` (สตรีม) |
| ส่ง `rag_sources` เข้าไปทั้งสองจุด | **ใช่** (ตรวจด้วยการไล่บล็อกของการเรียก ไม่ใช่การนับคำ) |
| `rag_sources` มาจากไหน | `_with_rag_sources()` บรรทัดก่อนหน้าในทั้งสองจุด — เป็นที่มาที่ผ่าน `answer_evidence.supporting()` แล้ว และมี `document_id` จาก `course_documents` |
| เอาที่มาจากข้อความ AI มาเดาไหม | **ไม่** — `_sources_from_line(reply_text)` ไม่ปรากฏในเส้นทางเขียนแคชเลย |
| อาร์กิวเมนต์ผิดตำแหน่งไหม | **ไม่** — ทั้งสองจุดส่งเป็นอาร์กิวเมนต์ตัวสุดท้ายต่อจาก `citations` (ตรวจด้วยชุดทดสอบ) |
| ผู้เรียกเดิมที่ไม่ส่ง `sources` | **ยังทำงานได้** — พารามิเตอร์ใหม่เป็น `sources: list | None = None` และเก็บเป็น `[]` |

## 5. `lookup()` / `_unpack()` audit

| ค่าที่อยู่ในช่อง | citations | sources | หมายเหตุ |
|---|---|---|---|
| `[ {...} ]` (รูปเก่า) | ของเดิมครบ | `[]` | **ไม่เดาที่มาย้อนหลัง** |
| `{"citations":[…],"sources":[…]}` (รูปใหม่) | ครบ | ครบ | |
| `{"citations":[…]}` (ไม่มีคีย์ sources) | ครบ | `[]` | |
| `{"citations":[…],"sources":"cs61.pdf"}` (ชนิดผิด) | ครบ | `[]` | ไม่ throw |
| ข้อความที่ไม่ใช่ JSON | `[]` | `[]` | ไม่ throw |
| `None` | `[]` | `[]` | ไม่ throw |

รับทั้งค่าที่ไดรเวอร์คืนเป็นโครงสร้าง Python และค่าที่คืนเป็นข้อความ

## 6. End-to-end cache source flow

จำลองทั้งเส้นทางในชุดทดสอบ (ใช้ตัวถอดของ psycopg จริงตรงกลาง)

```
VERIFIED_SOURCES (ผ่าน evidence แล้ว)
  → cache_store()            ค่าที่ส่งเข้าฐานเป็น str  ✓
  → psycopg jsonb loader     ถอดกลับเป็น dict        ✓
  → lookup()                 ได้ citations + sources ✓
  → Prepared.sources         (ใช้ .get เหมือนโค้ดจริง) ✓
  → _with_rag_sources()      คืนของที่เก็บไว้ ไม่แตะข้อความคำตอบ ✓
  → _trailer_items()         ได้ document_id ครบสองฉบับ ✓
  → _sources_trailer()       ท้ายสตรีมถอดกลับเป็นรูปที่ answerSources.js รออยู่ ✓
```

ช่องที่ตรวจว่าไม่หายระหว่างทาง: `document_id` · `file` · `page` (จาก `page_start`) ·
`programme` (จาก `course_title`) · `origin_url` · `origin_page_url`

และข้อสำคัญ: **รายการที่ได้จากคำตอบแคช เท่ากับรายการที่ได้จากคำตอบสดทุกช่อง**
(`items == fresh_items`) — หน้าเว็บจึงไม่ต้องรู้ว่าคำตอบมาจากแคชหรือไม่

> หมายเหตุ: ส่วน `answerSources.js → AnswerActions → ปุ่ม → cited=true` พิสูจน์ไว้แล้ว
> ในรอบก่อนด้วยเบราว์เซอร์จริงบนบันเดิลของชุดปล่อย (ปุ่ม `/api/documents/doc-1/pdf#page=129`
> และ `{"helpful":true,"cited":true}`) รอบนี้พิสูจน์ว่า **ข้อมูลที่ป้อนเข้าไปตรงนั้นเหมือนกัน
> ทุกช่อง** จึงได้ผลเดียวกัน

## 7. Test results

| ชุด | ผล |
|---|---|
| `test_cache_source.py` (ของรอบนี้) | **50/50 ผ่าน** |
| `test_answer_source_trailer.py` | **22/22 ผ่าน** |
| `test_source_headers.py` | **ผ่านทุกข้อ** |
| `test_answer_feedback.py` | **51/51 ผ่าน** |
| `test_llm_usage_counter.py` | **43/43 ผ่าน** |
| ชุดทดสอบหน้าเว็บทั้งหมด | **122/122 ผ่าน** |

เคสที่โจทย์กำหนด 16 ข้อ — ครอบคลุมใน `test_cache_source.py` ทั้งหมด ยกเว้นข้อที่ต้องมี
ฐานข้อมูลจริง (ดูข้อจำกัด) โดยเฉพาะ

* 1–4 (เขียน→อ่าน→`document_id`→ปุ่ม→`cited=true`) · 5–6 (แคชเก่า ไม่เดา) · 7 (ไม่มี sources) ·
  8 (หลายฉบับ ไม่ซ้ำ) · 9 (origin จาก scipnru.com) · 10 (`out_of_scope`) ·
  11 (JSON เสีย) · 12 (ผู้เรียกเดิม) · 13–14 (`/chat` และ `/chat-web`) ·
  15–16 (regression ของ trailer และ feedback)

**ชุดที่รันไม่ได้บนเครื่องนี้:** `test_audit_fixes_round2.py` และ `test_admission_from_db.py`
ค้างรอการเชื่อมต่อฐานข้อมูล (รันแล้ว timeout ที่ 60 วินาที ไม่มี output) — ทั้งสองชุด
แทน `cache_lookup`/`cache_store` ด้วยตัวปลอมอยู่แล้ว และตัวปลอมเหล่านั้นเข้ากันได้กับ
การแก้ครั้งนี้ (ใช้ `.get("sources")`) แต่ **ยังไม่ได้รันยืนยัน**

## 8. Files changed

เฉพาะรอบ cache source (คอมมิต `601a992` + `81eb6ef`)

```
backend/app/services/answer_cache.py      +51 −10   store() รับ sources · _unpack() · lookup() คืน sources
backend/app/services/chat.py              +6  −0    ขาอ่านใส่ Prepared.sources · ขาเขียนสองจุดส่ง rag_sources
backend/tests/test_cache_source.py        +373      ชุดทดสอบของรอบนี้
docs/CACHE_SOURCE_FIX_REVIEW_2569-11-12.md +188     รายงานรอบก่อนหน้า
```

**ไม่มีไฟล์ frontend และไม่มี production configuration เปลี่ยน** — `git status` ของคลัง
หน้าเว็บว่าง และคอมมิตล่าสุดยังเป็น `7b1668d` ของรอบก่อน

## 9. git diff summary

```
$ git status --short            (คลัง backend)
  (ว่าง · ยกเว้นสามไฟล์ใน docs/raw ที่ขึ้นเพราะตัวจบบรรทัด CRLF ของ Windows
   ไม่ใช่การแก้ของรอบนี้ และไม่ได้ commit)

$ git diff --stat HEAD~2 HEAD   (เฉพาะรอบ cache)
  backend/app/services/answer_cache.py  |  61 ++++++---
  backend/app/services/chat.py          |   6 +
  backend/tests/test_cache_source.py    | 373 +++++++++++++++++++++++++++++
  docs/CACHE_SOURCE_FIX_REVIEW_…md      | 188 +++++++++++++
```

> **ข้อควรรู้เรื่องฐานของชุดปล่อย** branch นี้อยู่บนสายพัฒนา `diff` เทียบฐาน production
> (`891a55f`) จึงมีงานอื่นที่ยังไม่ได้ปล่อยปนอยู่ด้วย (นโยบายฉบับหลักสูตร ·
> `program_match.py` · งานที่มาของคำตอบรอบก่อน) **เวลาจะปล่อยจริงต้องสร้างชุดปล่อย
> ด้วยการ cherry-pick เฉพาะคอมมิตที่อนุมัติ ลงบนฐานที่ production ใช้อยู่** แบบเดียวกับ
> สองรอบที่ผ่านมา ห้าม build จากสายพัฒนาทั้งก้อน

## 10. Remaining limitations

1. **ยังไม่ได้ทดสอบกับ PostgreSQL runtime จริง** — ไม่มีฐานข้อมูลให้ทดสอบบนเครื่องนี้
   (ไม่มี psql · ไม่มีบริการ · Docker ไม่ทำงาน) และห้ามแตะฐานของ production
   ส่วนที่ยังไม่ได้พิสูจน์คือ INSERT/SELECT ค่ารูปออบเจกต์กับคอลัมน์จริง
2. ชุดทดสอบสองชุดที่ต้องมีฐานข้อมูลยังไม่ได้รัน (หัวข้อ 7)
3. แถวแคชเก่ายังไม่มีปุ่มจนกว่าจะถูกแทนที่ตามธรรมชาติเมื่อ `corpus_version` เปลี่ยน
   — เป็นพฤติกรรมที่โจทย์กำหนดไว้เอง ไม่ใช่ข้อบกพร่อง
4. ยังไม่ได้ดูผลบนเว็บจริง เพราะรอบนี้ห้าม deploy
5. Website Source ยังไม่มีในระบบ (งาน Phase ถัดไป)

## 11. Production deployment readiness

**พร้อมในแง่โค้ด** — ไม่พบจุดใดที่ยัง assume ว่า `citations` ต้องเป็นอาร์เรย์ · ไม่มี
constraint/trigger/index ที่ขวาง · ผู้เรียกเดิมไม่พัง · แถวเก่ายังใช้ได้ · ชุดทดสอบผ่านครบ

**ความเสี่ยงเดียวที่เหลือคือข้อ 1 ของข้อจำกัด** ซึ่งปิดได้ด้วยขั้นตอนตรวจรับหลัง deploy
ที่ถูกกว่าการยกฐานข้อมูลทดสอบขึ้นมา

ถ้าอนุมัติให้ปล่อยในรอบถัดไป ขอเสนอให้ด่านตรวจรับมีสามข้อนี้

1. ถามคำถามหนึ่งข้อบนเว็บจริง → ต้องได้ปุ่มเปิดเอกสาร (คำตอบสด)
2. **ถามคำถามเดิมซ้ำทันที** → ครั้งที่สองมาจากแคช → **ต้องยังมีปุ่มเดียวกัน** ← ข้อที่พิสูจน์งานรอบนี้
3. ดู log ของ backend ว่าไม่มีข้อความ `เก็บคำตอบลงแคชไม่สำเร็จ` (ถ้า PostgreSQL ไม่รับค่า
   รูปใหม่ จะโผล่ที่นี่ และระบบจะยังตอบได้ตามปกติเพราะการเขียนแคชล้มเหลวแบบเงียบอยู่แล้ว)

ข้อ 3 คือเหตุผลที่ความเสี่ยงนี้ยอมรับได้: **ถ้าฐานข้อมูลไม่รับรูปใหม่จริง ผลที่แย่ที่สุด
คือแคชเขียนไม่ลง (ตอบช้าลงและเปลืองโควตา) ไม่ใช่คำตอบพังหรือข้อมูลเสียหาย** เพราะ
`store()` จับข้อผิดพลาดแล้ว rollback เงียบมาตั้งแต่ก่อนการแก้ครั้งนี้

### ยืนยันสถานะ

* **ไม่ได้ deploy ไม่ได้ push ไม่ได้ merge** · ไม่ได้แตะฐานข้อมูล production
* ไม่ได้เพิ่ม migration · ไม่ได้เพิ่ม `_LOGIC_VERSION` · ไม่ได้ล้างแคช
* ไม่ได้แตะ LLM · embedding · pgvector · retrieval · recommendation · feedback ·
  Admin Feedback UI · frontend · webapi · Supabase · crawler · production configuration
