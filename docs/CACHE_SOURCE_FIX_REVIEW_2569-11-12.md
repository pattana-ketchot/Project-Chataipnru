# แก้ที่มาของคำตอบที่หยิบจากแคช

## CACHE SOURCE FIX READY FOR REVIEW

**12 พ.ย. 2569** · branch **`review/cache-source-2569-11-12`** (คลัง `course-advisor-system`)
คอมมิต **`601a992`** · **ยังไม่ deploy ยังไม่ push ยังไม่ merge** · ไม่มี migration

---

## 1. Cache flow เดิม (ตรวจจากโค้ดจริง)

```
คำถาม
 └─ prepare_answer()
     └─ ถ้าไม่มีประวัติ  →  cache_lookup(db, message, corpus_version)
          UPDATE chat_answer_cache SET hits=hits+1 … RETURNING status, reply, citations
          └─ Prepared(canned=reply, citations=[…], sources=[] ← ว่างเสมอ, retrieved=() )

คำตอบใหม่ (ไม่ใช่แคช)
 └─ โมเดลเขียนจบ
     └─ _with_rag_sources(db, p, reply)
          ├─ เติมบรรทัด "ที่มา: cs61.pdf หน้า 129" ลงในข้อความ
          └─ คืน sources = [{file, page_start, page_end, course_title, document_id, answer_coverage}]
     └─ cache_store(db, message, version, status, reply, [citations])   ← **ไม่เคยเก็บ sources**
```

**ที่เก็บ:** ตาราง `public.chat_answer_cache` · คีย์ `question_key` (คำถามที่ตัดช่องว่าง/
วรรคตอนแล้ว) · ผูกกับ `corpus_version` (จำนวน chunk + เวลาเพิ่มล่าสุด + `CHAT_TOP_K` +
`_LOGIC_VERSION` + โมเดลที่เขียนคำตอบ) · คอลัมน์ `citations` เป็น **JSONB**

**ตอนอ่านกลับ:** `p.retrieved` ว่าง (ไม่มีชิ้นเอกสาร) และ `p.sources` ว่าง → `_with_rag_sources`
เข้าทางลัดบรรทัดแรก → `_sources_from_line(reply)` **แกะที่มาจากบรรทัดข้อความ** ได้
`{file, page_start, page_end}` **ไม่มี `document_id`**

ปลายทาง: `/chat-web` → เหตุการณ์ `sources` → ท้ายสตรีม → `answerSources.js` ตัดรายการที่
ไม่มี `id` ทิ้ง → `AnswerActions` ไม่มีปุ่ม → `answerFeedback` ส่ง `cited=false`

## 2. ปัญหาที่พบ

| # | ปัญหา | ผล |
|---|---|---|
| 1 | `cache_store()` เก็บเฉพาะ `citations` (ชิ้นที่การค้นหยิบมา) **ไม่เก็บ `sources`** (หน้าที่ยืนยันแล้วว่ารองรับคำตอบ) | ที่มาที่ตรวจไว้แล้วหายไปตอนเขียนแคช |
| 2 | ตอนอ่านกลับจึงไม่มีอะไรให้คืน ระบบตกไปใช้ `_sources_from_line()` | ได้ที่มาที่ไม่มี `document_id` |
| 3 | ไม่มี `document_id` = เปิดเอกสารไม่ได้ | ผู้ใช้ที่ได้คำตอบจากแคชไม่มีปุ่ม และถูกนับ `cited=false` |

คำถามยอดฮิตคือคำถามที่เข้าแคชมากที่สุด ปัญหานี้จึงกระทบ **ผู้ใช้ส่วนใหญ่** ไม่ใช่เคสหายาก

## 3. วิธีเก็บ source metadata

**reuse ช่อง `citations` ที่เป็น JSONB อยู่แล้ว — ไม่เพิ่มคอลัมน์ ไม่สร้างตาราง ไม่มี migration**

```jsonc
// รูปเดิม (แถวที่เขียนไว้ก่อนการแก้นี้)
[ {chunk_id, score, file, page_start, page_end}, … ]

// รูปใหม่
{
  "citations": [ … เหมือนเดิมทุกประการ … ],
  "sources":   [ {file, page_start, page_end, course_title, document_id, answer_coverage}, … ]
}
```

ตัดสินใจตามลำดับความสำคัญที่โจทย์ให้ไว้: reuse metadata เดิม → เพิ่ม field ใน cache object →
ใช้ที่เก็บเดิม → เลี่ยง migration · ช่องนั้นเป็น `JSONB NOT NULL DEFAULT '[]'` อยู่แล้ว
การเก็บออบเจกต์จึงไม่ต้องแก้ schema เลย และ **ผู้อ่านช่องนี้มีที่เดียวคือ `answer_cache.lookup()`**
(ตรวจด้วยการค้นทั้งคลังแล้ว) การเปลี่ยนรูปจึงไม่กระทบใครอีก

## 4. วิธีอ่าน source จากแคช

`_unpack()` รับได้ทั้งสองรูป

```
ค่าในช่อง citations
  ├─ เป็น dict  → (value["citations"], value["sources"])      ← แถวใหม่
  ├─ เป็น list  → (value, [])                                  ← แถวเก่า ที่มาว่าง
  └─ อ่านไม่ออก → ([], [])                                      ← ไม่ throw
```

แล้ว `prepare_answer` ใส่ลง `Prepared(sources=hit["sources"])` · `_with_rag_sources` ของเส้นทาง
แคชคืน `list(p.sources)` ตามเดิม (ทางลัดบรรทัดแรกของฟังก์ชัน) → เหตุการณ์ `sources` →
ท้ายสตรีม → ปุ่มเอกสาร · **หน้าเว็บไม่ต้องรู้เลยว่าคำตอบมาจากแคชหรือไม่** ตามข้อ 8 ของโจทย์

## 5. ไฟล์ที่แก้

| ไฟล์ | สิ่งที่ทำ |
|---|---|
| `backend/app/services/answer_cache.py` | `store()` รับ `sources` เพิ่ม (ไม่บังคับ) · เก็บเป็นออบเจกต์ · `_unpack()` ใหม่ · `lookup()` คืนช่อง `sources` |
| `backend/app/services/chat.py` | ขาอ่าน: `Prepared(sources=hit["sources"])` · ขาเขียนสองจุด (`/chat` และ `/chat-web`): ส่ง `rag_sources` เข้า `cache_store` |
| `backend/tests/test_cache_source.py` (ใหม่) | ชุดทดสอบ 26 ข้อ |

**ไม่แตะหน้าเว็บเลยในรอบนี้** — `answerSources.js` · `ChatAdvisor.jsx` · `AnswerActions` ·
`answerFeedback` ใช้ของเดิมทั้งหมด เพราะรูปของที่มาที่ส่งออกไปเหมือนกับคำตอบ RAG ปกติอยู่แล้ว

## 6. API / metadata ที่เปลี่ยน

* **API ภายนอกไม่เปลี่ยนเลย** — `/chat-web` และท้ายสตรีมยังรูปเดิม
* เปลี่ยนเฉพาะ **รูปของค่าในช่อง `chat_answer_cache.citations`** (ภายในล้วน)
* `answer_cache.store()` มีพารามิเตอร์ที่เจ็ดเพิ่มเข้ามาแบบไม่บังคับ — ผู้เรียกเดิมที่ไม่ส่งมา
  ยังทำงานได้ และได้ `sources: []`
* `answer_cache.lookup()` คืนคีย์ `sources` เพิ่ม
* **ไม่ได้เพิ่ม `_LOGIC_VERSION`** โดยตั้งใจ — การเพิ่มจะล้างแคชทั้งตารางแล้วเผาโควตาโมเดล
  ใหม่ทั้งหมด ทั้งที่แถวเก่ายังตอบถูกอยู่ แค่ไม่มีปุ่ม · แถวเก่าจะถูกแทนที่เองตามธรรมชาติ
  เมื่อคลังเอกสารเปลี่ยน

## 7–8. Test cases และผล

**backend 26/26 ผ่าน** (`tests/test_cache_source.py`)

| Test ตามโจทย์ | วิธีตรวจ | ผล |
|---|---|---|
| **1. RAG ใหม่ → เขียนแคช** | เรียก `store()` ด้วยที่มาที่ยืนยันแล้ว แล้วแกะ SQL ที่ส่งเข้าฐาน | **ผ่าน** — ในช่องมีทั้ง `citations` และ `sources` ครบ `document_id` · `page_start` · `file` · `course_title` |
| **2. อ่านแคชกลับมา** | `lookup()` จากแถวรูปใหม่ (ทั้งแบบข้อความและแบบ dict) | **ผ่าน** — ได้ที่มาสองฉบับพร้อม `document_id` · ต่อท่อถึง `_trailer_items` ได้ปุ่ม `/api/documents/doc-1/pdf#page=129` และ `cited=true` |
| **3. แคชไม่มี source** | แถวที่ `sources` ว่าง | **ผ่าน** — ไม่มีปุ่ม · `cited=false` |
| **4. Fake citation** | แถวเก่า ข้อความมี `ที่มา: cs61.pdf หน้า 129` แต่ไม่มี metadata | **ผ่าน** — `sources` ว่าง ไม่มีปุ่ม `cited=false` · **ไม่เดา `document_id` จากชื่อไฟล์** |
| **5. หลายฉบับ** | แคชที่มีสองฉบับ (ใส่ซ้ำสองรอบ) | **ผ่าน** — แสดงครบสองฉบับ ไม่ซ้ำ เลขหน้าถูกของใครของมัน |
| **6. Document origin** | แถว `crawl_sources` จำลอง | **ผ่าน** — `origin_url` / `origin_page_url` ยังอยู่ และยังเป็น `type: "document"` ไม่กลายเป็น website |
| **7. Old cache** | แถวรูปเก่า (อาร์เรย์ล้วน) · ค่าที่อ่านไม่ออก · `sources` ที่ไม่ใช่รายการ | **ผ่าน** — ระบบไม่พัง คืนรายการว่างทุกกรณี |

ตรวจเพิ่มที่จำเป็น

| ข้อตรวจ | ผล |
|---|---|
| จุดเชื่อมจริงใน `_with_rag_sources` ของเส้นทางแคช | **ผ่าน** — มีที่มาที่เก็บไว้ → คืนของนั้นพร้อม `document_id` และไม่แก้ข้อความคำตอบ · ไม่มี → ที่ได้ไม่มี `document_id` จึงไม่กลายเป็นปุ่ม |
| ไม่มี `CREATE TABLE` / `ALTER TABLE` ในเส้นทางเขียนแคช | **ผ่าน** |
| ไม่ส่ง `sources` มา (ผู้เรียกเดิม) | **ผ่าน** — เก็บรายการว่าง ไม่พัง |

**Regression — ชุดเดิมผ่านครบ**

| ชุด | ผล |
|---|---|
| `test_answer_source_trailer.py` (ท้ายสตรีม/ที่มา) | 22/22 ผ่าน |
| `test_source_headers.py` (header เดิม) | ผ่านทุกข้อ |
| `test_answer_feedback.py` | 51/51 ผ่าน |
| `test_llm_usage_counter.py` (ตัวนับ) | 43/43 ผ่าน |
| ชุดทดสอบหน้าเว็บทั้งหมด | **122/122 ผ่าน** · และ `git status` ของคลังหน้าเว็บว่าง = ไม่ได้แตะไฟล์ใดเลย |

## 9. Old cache behavior

แถวที่เขียนไว้ก่อนการแก้นี้ยังอยู่ในตารางและ **ยังถูกใช้ตอบตามปกติ**

```
แถวเก่า  →  citations เดิมครบ  →  คำตอบเดิมครบ  →  sources = []
          →  ไม่มีปุ่มเอกสาร  →  cited = false
```

* ไม่ล้างแคช ไม่เพิ่ม `_LOGIC_VERSION` ไม่ใช้กลไก invalidate ใด ๆ
* **ไม่เดา `document_id` ย้อนหลัง** จากชื่อไฟล์ในข้อความ ตามข้อ 5 ของโจทย์
* แถวเก่าหมดอายุเองเมื่อ `corpus_version` เปลี่ยน (นำเข้า/ลบเอกสาร) แล้วคำตอบใหม่จะถูก
  เขียนด้วยรูปใหม่ที่มีที่มาครบ

## 10. New cache behavior

```
คำถามใหม่ → RAG → ยืนยันที่มา (answer_evidence.supporting) → document_id
   → cache_store(…, rag_sources)  เก็บคู่กันในช่อง jsonb เดิม
ถามซ้ำ → cache_lookup → sources กลับมาครบ → Prepared.sources
   → เหตุการณ์ sources → ท้ายสตรีม → 📄 cs61.pdf · หน้า 129 → cited = true
```

ได้ผลเท่ากับคำตอบที่มาจาก RAG สดทุกประการ และหน้าเว็บใช้ตัวเรนเดอร์ที่มาตัวเดียวกัน

## 11. สิ่งที่ไม่ได้แก้

LLM · Gemini · Ollama · embedding · pgvector · retrieval algorithm · recommendation/scoring ·
Feedback UI · Admin Feedback UI · Website crawler · database migration · webapi · Supabase ·
production configuration · หน้าเว็บทุกไฟล์ · `_sources_from_line()` (ยังอยู่ ใช้กับผู้เรียก
API ที่อ่านช่อง `sources` ของ `/chat` เป็นข้อความ — ไม่มี `document_id` จึงไม่กลายเป็นปุ่มอยู่แล้ว)

## 12. ข้อจำกัดที่เหลือ

1. **ยังไม่ได้ทดสอบกับฐานข้อมูลจริง** — รอบนี้ห้ามแตะ production database และเครื่องนี้
   ไม่มีฐานข้อมูลสำหรับทดสอบ จึงใช้ session จำลองทั้งหมด · สิ่งที่ยังไม่ได้พิสูจน์ด้วยของจริง
   คือ PostgreSQL รับค่า jsonb รูปออบเจกต์ในคอลัมน์นั้น (ซึ่งเป็น `JSONB` ธรรมดา ไม่มี
   CHECK constraint — ตรวจ schema แล้ว) และการอ่านกลับผ่าน psycopg
2. แถวแคชเก่ายังไม่มีปุ่มจนกว่าจะถูกแทนที่ตามธรรมชาติ (ตามที่โจทย์กำหนด)
3. คำตอบจากแคชที่ `status = "out_of_scope"` ไม่มีที่มาอยู่แล้วโดยธรรมชาติ ไม่เปลี่ยนแปลง
4. ยังไม่ได้ดูผลบนเว็บจริง เพราะห้าม deploy — ที่ตรวจคือเส้นทางของข้อมูลทั้งสาย
   ตั้งแต่เขียนแคชจนถึงรายการที่หน้าเว็บจะได้รับ
5. Website Source ยังไม่ทำตามข้อ 11 ของโจทย์ (ยังไม่มี ingestion/retrieval ของหน้าเว็บ)

## 13. ยืนยันสถานะ

* **ไม่ได้ deploy** — production ยังเป็นอิมเมจ `answer-feedback-2569-11-11` และบันเดิล
  `index-zbprvlSq.js` ของรอบก่อน ไม่ถูกแตะเลย
* **ไม่ได้ push และไม่ได้ merge**
* **ไม่ได้แตะฐานข้อมูล production** — ทดสอบด้วย session จำลองล้วน
* ทำงานบน worktree แยก `D:/workspace/cas-rev-source` branch `review/cache-source-2569-11-12`
  ซึ่งต่อยอดจาก `review/answer-source-2569-11-11` ของรอบก่อน
