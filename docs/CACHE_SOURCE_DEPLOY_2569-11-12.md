# ปล่อย Cache Source Fix — หยุดก่อนปล่อย

## CACHE SOURCE DEPLOY BLOCKED

**หยุดที่ขั้นก่อน build ยังไม่ได้ deploy อะไรเลย** · production ไม่ถูกแตะ ·
ไม่ได้ build image ใหม่ · ไม่ได้ push ไม่ได้ merge · ไม่ได้รัน migration

**เหตุผลที่หยุด:** ชุดแก้ที่อนุมัติ (`601a992` + `81eb6ef`) เมื่อวางบน **ฐานที่ production
ใช้อยู่จริง** แล้ว **จะไม่มีผลที่ผู้ใช้เห็นเลย** เพราะชิ้นส่วนที่พาที่มาจากหลังบ้านไปถึง
ปุ่มในหน้าเว็บ **ยังไม่ได้ปล่อย** และด่านตรวจรับหลัก (Test B: cache hit ต้องมีปุ่ม PDF)
จะไม่ผ่านแน่นอน · รายละเอียดอยู่ในหัวข้อ 3

**12 พ.ย. 2569** · ตรวจโดยไม่แตะ production

---

## 1. Production base commit

| | |
|---|---|
| อิมเมจที่รันอยู่ | `course-advisor-system-backend:answer-feedback-2569-11-11` · `sha256:44ffef9a652d7d18a57a51517eafe44d79c4681c8bbf64e2023de5055da6720b` |
| `/api/health` ก่อนเริ่ม | `{"status":"ok"}` |
| ฐานของซอร์ส | branch `release/answer-feedback-2569-11-11` (คอมมิต `048251b` · โค้ด `edae293`) ซึ่งซ้อนบน `cardlink-2569-11-10` อีกชั้น |
| บันเดิลหน้าเว็บที่เสิร์ฟอยู่ | `index-zbprvlSq.js` (ไม่ได้แตะในรอบนี้) |

ตรวจจากเครื่องจริงด้วย `docker inspect` ไม่ได้เดา

## 2. Cache Source Fix commits

ตรวจก่อน cherry-pick

```
601a992  fix(cache): เก็บที่มาที่ยืนยันแล้วไปกับคำตอบในแคช
         backend/app/services/answer_cache.py | 61 +++--
         backend/app/services/chat.py         |  6 +
         backend/tests/test_cache_source.py   | 257 +++++
81eb6ef  test(cache): ตรวจความเข้ากันได้เพิ่ม
         backend/tests/test_cache_source.py   | 149 +++++
```

สร้าง `release/cache-source-2569-11-12` จากฐาน production แล้ว cherry-pick สองคอมมิตนี้
ได้ `7dd182c` + `9d57ce8` · **cherry-pick สะอาด ไม่มี conflict**

### git diff เทียบฐาน production

```
backend/app/services/answer_cache.py |  61 +++-
backend/app/services/chat.py         |   6 +
backend/tests/test_cache_source.py   | 406 +++++
3 files changed, 462 insertions(+), 11 deletions(-)
```

**ไม่มีไฟล์ต้องห้ามปนเลย** — ไม่มี frontend · `src/` · migration · schema · docker compose ·
Caddyfile · `program_match.py` · `program_edition.py` · `site.py` · `site_admin.py` ·
`web_compat.py` · LLM/embedding/retrieval config

diff ของ `chat.py` มีสามก้อน: ใส่ `sources` ให้ `Prepared` ตอน cache hit และส่ง
`rag_sources` เข้า `cache_store` ที่ `/chat` กับ `/chat-web` — ตรงกับที่อนุมัติทุกบรรทัด

## 3. **เหตุผลที่หยุด** — ฐาน production ยังไม่มีชิ้นส่วนที่พาที่มาไปถึงหน้าเว็บ

ไล่ของจริงบนฐาน production (ไม่ใช่สายพัฒนา)

| ชิ้นส่วน | อยู่บน production แล้วหรือยัง | หลักฐาน |
|---|---|---|
| `_source_headers(db, source)` รับ **ที่มาเดียว** | มี | ลายเซ็นบนฐานคือ `def _source_headers(db, source)` — **สองอาร์กิวเมนต์** |
| `_all_sources_header()` + header `X-Sources` (หลายฉบับ) | **ยังไม่มี** | ไม่มีฟังก์ชันนี้ในฐาน · อยู่ในคอมมิต `efeb1f1` ที่ยังไม่ได้ปล่อย |
| `/chat-web` อ่าน `sources` จาก meta | **ยังไม่มี** | ฐานเรียก `_source_headers(db, parsed.get("source"))` — อ่านเฉพาะช่อง `source` (เอกพจน์) |
| ท้ายสตรีม (`want_sources` / `SCI_SOURCES`) | **ยังไม่มี** | อยู่ในคอมมิต `f50c345` ที่ยังไม่ได้ปล่อย |
| หน้าเว็บอ่าน `X-Sources` | **ยังไม่มี** | ค้นในบันเดิลที่เสิร์ฟจริง `index-zbprvlSq.js`: `X-Sources` **0 ครั้ง** · `SCI_SOURCES` **0** · `want_sources` **0** · มีแต่ `X-Source-Document` 1 ครั้ง |

**ผลที่ตามมา**

```
คำตอบจากแคช (หลังแก้)
   p.sources = [ {document_id …} ]   ← ของที่คอมมิตนี้เพิ่มให้
   p.source  = None                  ← ไม่ได้ตั้ง และฐาน production อ่านช่องนี้เท่านั้น
        ↓
meta: {"source": null, "sources": [...] }
        ↓
/chat-web ของฐาน production อ่านแค่ parsed.get("source") → None
        ↓
ไม่มี header ที่มา → หน้าเว็บไม่มีปุ่ม → cited=false  (เหมือนเดิมทุกประการ)
```

กล่าวคือ ถ้าปล่อยชุดนี้ตามที่อนุมัติ **พฤติกรรมที่ผู้ใช้เห็นจะไม่เปลี่ยนเลย** และ
**Test B ของขั้นตอนที่ 8 (cache hit ต้องมีปุ่มเปิดเอกสาร) จะ FAIL แน่นอน** ซึ่งตามข้อ 11
ต้อง rollback ทันที — เท่ากับปล่อยไปเพื่อย้อนกลับ

> สิ่งที่คอมมิตนี้ทำได้จริงคือ **เก็บที่มาลงแคชให้ถูกต้อง** ซึ่งมีค่าในวันที่ชิ้นส่วนที่เหลือ
> ถูกปล่อย แต่ตัวมันเองไม่พอที่จะทำให้ปุ่มขึ้น

## 4. Test results (บน release branch ที่ cherry-pick แล้ว)

| ชุด | ผลบนฐาน production | หมายเหตุ |
|---|---|---|
| `test_cache_source.py` | **31 ข้อ · ไม่ผ่าน 6** | 6 ข้อที่ล้มคือข้อที่เรียก `wc._trailer_items` ซึ่ง **ยังไม่มีบนฐานนี้** (`AttributeError`) · ส่วนที่เป็นแกนของแคชผ่านครบ |
| `test_answer_source_trailer.py` | **ไม่มีไฟล์นี้บนฐาน** | มากับงานท้ายสตรีมที่ยังไม่ปล่อย |
| `test_source_headers.py` | **ไม่มีไฟล์นี้บนฐาน** | มากับงาน header หลายฉบับที่ยังไม่ปล่อย |
| `test_answer_feedback.py` | **ผ่านทั้งหมด** | |
| `test_llm_usage_counter.py` | **ผ่านทั้งหมด** | |
| frontend | **ไม่ได้รัน** | รอบนี้ไม่ปล่อยหน้าเว็บ และไม่มีไฟล์หน้าเว็บเปลี่ยน |

ตัวเลขที่คาดไว้ในโจทย์ (50/50 · 22/22) เป็นผลของ **สายพัฒนา** ซึ่งมีงานท้ายสตรีมอยู่ด้วย
บนฐาน production จึงเป็นไปไม่ได้ · นี่เป็นอีกสัญญาณว่าชุดนี้ไม่ได้ยืนด้วยตัวเองบนฐานปัจจุบัน

## 5–13. ขั้นตอนที่ยังไม่ได้ทำ

| ขั้น | สถานะ |
|---|---|
| 5. Build backend image | **ไม่ได้ทำ** — ไม่มีอิมเมจใหม่ ไม่มี tag ใหม่ |
| 6. Pre-deploy verification | ทำถึงขั้นเทียบ base/diff แล้วหยุด |
| 7. Deploy backend | **ไม่ได้ทำ** — อิมเมจที่รันอยู่ยังเป็น `answer-feedback-2569-11-11` ตัวเดิม |
| 8. Production verification (Fresh RAG / Cache Hit) | **ไม่ได้ทำ** — ยังไม่มีอะไรให้ทดสอบ |
| 9. Backend log | **ไม่ได้ตรวจ** — ไม่มี deploy |
| 10. Migration | **ไม่มี และไม่ได้รัน** — ชุดนี้ไม่มี migration ตั้งแต่ต้น |
| 11. Rollback | **ไม่ได้ใช้** — ไม่มีอะไรให้ย้อน |
| 12. ข้อห้าม | ไม่ได้ละเมิดข้อใด |
| 13. Git | release branch มีเฉพาะสองคอมมิตที่อนุมัติ ต่อจากฐาน production · **ไม่ได้ push ไม่ได้ merge** |

### ผลแยกตามที่โจทย์กำหนด

```
Fresh RAG:        ไม่ได้ทดสอบ (ไม่ได้ deploy)
Cache Hit:        ไม่ได้ทดสอบ (ไม่ได้ deploy)
Document button:  ไม่ได้ทดสอบ — และคาดว่าจะ FAIL ถ้าปล่อยชุดนี้เดี่ยว ๆ (หัวข้อ 3)
document_id:      PASS ในระดับข้อมูล (เก็บ/อ่านกลับได้ถูก) แต่ไปไม่ถึงหน้าเว็บบนฐานปัจจุบัน
cited:            ไม่ได้ทดสอบ — คาดว่ายังเป็น false ด้วยเหตุผลเดียวกัน
Cache write:      ไม่ได้ทดสอบบน production
Backend health:   PASS ก่อนเริ่ม ({"status":"ok"}) · ไม่ได้แตะอะไรต่อ
```

## 14. ทางเลือกที่เสนอ (ต้องให้ผู้อนุมัติเลือกก่อน)

| ทาง | ทำอะไร | ได้ปุ่มบนคำตอบจากแคชไหม | ขอบเขตที่เพิ่มจากที่อนุมัติ |
|---|---|---|---|
| **A** | ชุดนี้ + ตั้ง `Prepared.source` = ฉบับแรกของที่มาที่เก็บไว้ ตอน cache hit | **ได้ หนึ่งปุ่ม** (ฉบับแรก) ผ่าน header เดิมที่ production มีอยู่แล้ว | แก้เพิ่ม **1 บรรทัด** ใน `chat.py` · backend อย่างเดียว · ไม่แตะหน้าเว็บ |
| **B** | ชุดนี้ + `efeb1f1` (header `X-Sources` หลายฉบับ) + ส่วนของหน้าเว็บที่อ่าน `X-Sources` | ได้ครบทุกฉบับ | ต้องปล่อยหน้าเว็บด้วย · แตะ `web_compat.py` |
| **C** | ชุดนี้ + งานท้ายสตรีมทั้งชุด (`f50c345` + `7b1668d`) | ได้ครบ และตรงกับดีไซน์ที่ตรวจไว้รอบก่อน | ต้องปล่อยหน้าเว็บด้วย · ขอบเขตใหญ่สุด |
| **D** | ยังไม่ปล่อย รอปล่อยพร้อมงานที่มาคำตอบรอบหน้า | — | ไม่ต้องทำอะไรตอนนี้ |

**ที่ผมแนะนำคือ A** ถ้าต้องการเห็นผลเร็วและคงขอบเขต backend-only ตามที่อนุมัติ —
เป็นการเติมช่องที่ฐาน production อ่านอยู่แล้ว ไม่ได้เพิ่มกลไกใหม่ และ Test A/B ของ
ขั้นตอนที่ 8 จะตรวจได้จริง · แต่ **ไม่ได้ทำไปเอง** เพราะเกินสิ่งที่อนุมัติไว้

## 15. สิ่งที่ไม่ได้เปลี่ยน

production database · migration · `_LOGIC_VERSION` · แคชที่มีอยู่ · LLM · Gemini · Ollama ·
embedding · pgvector · retrieval · recommendation/scoring · feedback · Admin Feedback UI ·
frontend (ไม่ได้ build ไม่ได้ deploy) · Caddy · environment variables · webapi · Supabase

## 16. Remaining limitations

1. ยังไม่ได้ทดสอบกับ PostgreSQL runtime จริง (ข้อจำกัดเดิมจากรายงานความเข้ากันได้)
2. ยังไม่ได้พิสูจน์ Fresh RAG → Cache Hit บน production เพราะยังไม่ได้ปล่อย
3. ชุดทดสอบของคอมมิตที่อนุมัติอ้างถึงฟังก์ชันที่ยังไม่ปล่อย ทำให้รันบนฐาน production
   ได้ไม่ครบ (6 ข้อ) — ถ้าเลือกทาง A หรือ D ควรแยกชุดทดสอบส่วนนั้นออกจากชุดปล่อย
   เพื่อให้ด่าน "รันชุดทดสอบในอิมเมจ" ของสคริปต์ปล่อยผ่านได้
