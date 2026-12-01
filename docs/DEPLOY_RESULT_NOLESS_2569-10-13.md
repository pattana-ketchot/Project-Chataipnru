# ผลหลัง deploy ชุด noless-9c247ae — 2569-10-13

deploy เมื่อ **2026-10-13T13:12:40Z** ตาม [DEPLOY_READINESS_NOLESS_2569-10-13.md](DEPLOY_READINESS_NOLESS_2569-10-13.md)
ทุกตัวเลขในรายงานนี้วัดจากของจริงหลัง deploy **ไม่มีค่าที่คาดไว้ปนอยู่**

> **สถานะคะแนน**: วัดครบทั้งสองเส้นทางแล้ว
> หน้าเว็บ เนื้อหา **3/3** (ข้อ 5) · `/chat` เนื้อหา **3/3** และแหล่งอ้างอิง **3/3** (ข้อ 7)

---

## 1. ตรวจก่อนรัน — ผ่านทุกข้อ

| ตรวจอะไร | ผล |
|---|---|
| image ที่รันอยู่ตรงกับ tag สำรองไหม | `sha256:b6fc0c48f9d19f62…` = `rollback-before-noless` **ตรงกัน** |
| ซอร์สบนเซิร์ฟเวอร์ตรงกับคอนเทนเนอร์ไหม | `ce6f98753fb09d6e` ทั้งสองฝั่ง **ตรงกัน** |
| checksum `deploy_noless.sh` | `133ce1b95dca53e0…` ตรงกับที่รายงานไว้ |
| checksum `rollback_noless.sh` | `1a937ee0b9b31496…` ตรงกับที่รายงานไว้ |
| checksum ไฟล์ pin ใหม่ / rollback | `4bd985a8b270034c…` / `86242da74aa0b0ef…` ตรงทั้งคู่ |
| ของสำรอง | dump 52 MB และ `~/release-before-noless` (ลายนิ้วมือ `ce6f98753fb09d6e`) ครบ |

---

## 2. ผล deploy

| | ค่า |
|---|---|
| image ก่อน | `sha256:b6fc0c48f9d19f6286aededd68b1a0752e15b62b91b59848caff3d952799556f` |
| image หลัง | `sha256:fa0b2b6be94365439eba0c7b5ed234d4f9d3b88f9ea8ccbd33c5891418c4cc7c` |
| tag | `course-advisor-system-backend:noless-9c247ae` |
| backend พร้อมรับคำขอ | ลองครั้งแรกผ่านทันที (`/openapi.json` ตอบ 200) |

**บริการอื่นไม่ถูกแตะจริง** — ดูจากเวลาที่คอนเทนเนอร์เริ่มทำงาน

```
course-advisor-system-backend-1   noless-9c247ae      Up 20 seconds   <- เปลี่ยน
course-advisor-system-caddy-1     caddy:2-alpine      Up 2 weeks
course-advisor-system-frontend-1  frontend:2fdc6f2    Up 2 weeks
course-advisor-system-ollama-1    ollama/ollama       Up 7 weeks (healthy)
course-advisor-system-postgres-1  pgvector:pg16       Up 7 weeks (healthy)
course-advisor-system-webapi-1    webapi              Up 2 days (healthy)
```

ซอร์สบนเซิร์ฟเวอร์กับคอนเทนเนอร์ใหม่ลายนิ้วมือ `ebabe0c853752188` ตรงกัน
(ตรงกับที่วัดในอิมเมจตอนทดสอบก่อน deploy) · ก่อน deploy เป็น `ce6f98753fb09d6e`

บันทึกไว้ที่ `~/release-noless-9c247ae/DEPLOYED.txt`

---

## 3. ตรวจ API หลัง deploy

```
ChatReply: citations, in_scope, reply, search_query, session_id, source, sources, status, top_score
  source: มี
  sources: มี
จำนวน route: 50 · มี /chat: True · มี /chat-web: True
```

จำนวน route เท่าเดิม (50) ไม่มี endpoint หายหรือเพิ่ม

---

## 4. โมเดลที่ใช้จริง — อ่านจาก config ของแอปเอง

| ค่า | ที่อ่านได้ |
|---|---|
| `llm_provider` | `gemini` |
| `gemini_model` | `gemini-3.5-flash-lite` ← โมเดลที่เขียนคำตอบ |
| `llm_model` (ollama) | `qwen2.5:3b` ← ตัวสำรอง ไม่ได้ใช้ตอนนี้ |
| `embed_model` | `bge-m3` · 1024 มิติ |
| ตัวเชื่อมต่อ | `_SplitConnector` → chatter = Gemini · embedder/fallback = Ollama |
| `answer_token_cap` | 2048 |
| `gemini_api_key` | ตั้งค่าแล้ว (รายงานเฉพาะว่ามีค่า ไม่แสดงค่า) |

---

## 5. คะแนนและเวลาจริง — เส้นทางหน้าเว็บ

`POST https://stpnru-advisor.duckdns.org/api/chat` (Caddy rewrite → `/chat-web`)
ผลดิบ: [eval/web_three_after_noless_2569-10-13.json](eval/web_three_after_noless_2569-10-13.json)

| คำถาม | HTTP | เวลาจริง | เนื้อหา | คำตอบ |
|---|---|---|---|---|
| วิทยาการคอมพิวเตอร์ 2561 | 200 | **99.5s** | **pass** | `…มีจำนวนหน่วยกิตรวมตลอดหลักสูตร ไม่น้อยกว่า 130 หน่วยกิต` · `ที่มา: cs61.pdf หน้า 6` |
| วิทยาการคอมพิวเตอร์ 2566 | 200 | **42.7s** | **pass** | `…ไม่น้อยกว่า 130 หน่วยกิต` · `ที่มา: cs66.pdf หน้า 2` |
| คณิตศาสตร์ (ไม่ระบุปี) | 200 | **41.6s** | **pass** | `2569: ไม่น้อยกว่า 124` / `2564: ไม่น้อยกว่า 130` · `ที่มา: ma69.pdf หน้า 1; ma64.pdf หน้า 6` |

- **หมวดเนื้อหา: ผ่าน 3/3**
- **หมวดแหล่งอ้างอิง: วัดจากเส้นทางนี้ไม่ได้** `/chat-web` ส่งกลับแต่ข้อความ
  ไม่มี `citations`/`sources` ให้ตรวจ — รายงานเป็น `not_measurable` ไม่ใช่ `fail`

### เทียบก่อน–หลัง (วัดจริงทั้งสองรอบ ด้วยเกณฑ์ชุดเดียวกัน)

| | ก่อน deploy | หลัง deploy |
|---|---|---|
| เนื้อหา | 0/3 | **3/3** |
| เวลา ข้อ 1 | 43.7s | 99.5s |
| เวลา ข้อ 2 | 70.5s | 42.7s |
| เวลา ข้อ 3 | 30.8s | 41.6s |

เวลาตอบ **ไม่ได้ดีขึ้นหรือแย่ลงอย่างมีความหมาย** — ค่าแกว่งมากทั้งสองรอบ (30–100 วินาที)
ข้อ 1 ที่ 99.5s เป็นคำขอแรกหลังสร้างคอนเทนเนอร์ใหม่ จึงรวมเวลาเริ่มระบบไว้ด้วย
การแก้รอบนี้ไม่ได้แตะเรื่องเวลา สาเหตุที่ช้ายังเป็นเรื่องเดิม: `prepare_answer()`
เดินขั้นค้นเอกสารและเขียนคำถามใหม่จนจบก่อน แล้ว `_with_structured()` จึงมาแทนคำตอบ
งานที่ทำไปถูกทิ้งทั้งหมด — **ยังไม่ได้แก้**

---

## 6. ชุดทดสอบผ่าน `/chat` — วิธีรัน (รันแล้ว ผลอยู่ข้อ 7)

วัดได้ทั้งสองหมวดเพราะ `/chat` ส่ง `citations`, `source`, `sources` ออกมาครบ

ไฟล์ชุดล่าสุดคัดลอกเข้าคอนเทนเนอร์ใหม่แล้วที่ `/tmp/eval-run` (คอนเทนเนอร์ถูกสร้างใหม่
ตอน deploy ของเดิมจึงหายไป) · ตรวจ checksum แล้วตรงกับไฟล์ในเครื่องทุกไฟล์

### 6.1 รอบแรกล้มก่อนถึงขั้นล็อกอิน — แก้แล้ว

เจ้าของโครงการรันแล้วได้

```
File "/tmp/eval-run/chat_eval.py", line 651
missing = [k for k in ("file", "page", "quote") if not ev.get(k)]
AttributeError: 'list' object has no attribute 'get'
```

**สาเหตุ**: ตอนเพิ่มหลักฐานของ ma64.pdf เข้าไป ข้อคณิตศาสตร์เปลี่ยน `evidence` จาก
dict เป็น `list[dict]` (เพราะคำตอบครอบสองฉบับ ต้องมีหลักฐานทั้งสองฉบับ) แต่โค้ดที่
ตรวจความครบของหลักฐานเขียนรวมอยู่ใน `main()` และเรียก `ev.get()` ตรง ๆ จึงล้มทันที
— ล้ม **ก่อน** ถึงขั้นล็อกอิน ชุด mock เดิมจับไม่ได้เพราะทดสอบทีละฟังก์ชัน
ไม่ได้เดินเส้นทาง `main()`

**แก้** — ไม่แตะ gold ไม่ทิ้งหลักฐานฉบับใด

- แยกเป็นฟังก์ชัน `evidence_warnings(gold)` ที่ทดสอบได้
- รับทั้ง `dict` และ `list[dict]` · ถ้าเป็นรายการจะ **ตรวจทีละรายการ** และบอกว่า
  รายการที่เท่าไหร่ขาดอะไร
- รับชื่อช่องเลขหน้าได้สามแบบ: `pdf_page` (รูปแบบที่ gold ปัจจุบันใช้), `page`
  (ชื่อเดิม), `printed_page` — มีช่องใดช่องหนึ่งก็พอ
- แยกข้อความ "ไม่มีบล็อก evidence เลย" ออกจาก "มีแต่กรอกไม่ครบ"

**ชุดทดสอบที่เพิ่ม** — `eval/test_chat_eval_mock.py` จาก 82 เป็น **104 จุดตรวจ ผ่านหมด**

| ชุดใหม่ | ครอบอะไร |
|---|---|
| `test_evidence_check_accepts_one_or_many` | dict / list / รายการที่สองกรอกไม่ครบ / `page` เดิม / `printed_page` / ไม่มีเลขหน้า / ไม่มีบล็อก / รายการว่าง / สมาชิกไม่ใช่ dict |
| `test_real_gold_file_passes_the_evidence_check` | ใช้ `eval_gold.json` **ตัวจริง** ยืนยันว่าไม่มีคำเตือน และข้อคณิตศาสตร์ยังเก็บหลักฐานสองฉบับ (ma69 + ma64) |
| `test_main_reaches_login_without_crashing` | เดินเส้นทาง `main()` ด้วย HTTP จำลองจนถึงขั้นล็อกอิน ถือว่าผ่านเมื่อไปล้มที่ล็อกอินพอดี ไม่ใช่ก่อนหน้านั้น · ตรวจด้วยว่าไม่มีรหัสผ่านโผล่ในสิ่งที่พิมพ์ |

### 6.2 ไฟล์ในคอนเทนเนอร์ตอนนี้

อัปเดต **เฉพาะ `chat_eval.py`** ไม่ได้ build หรือ deploy backend ใหม่
image ยังเป็น `noless-9c247ae` ตัวเดิม

| ไฟล์ | sha256 | สถานะ |
|---|---|---|
| `chat_eval.py` | `37f98c66836769c885a67df833cb0eab…` | **อัปเดตแล้ว** ตรงกับไฟล์ในเครื่อง |
| `eval_gold.json` | `14b704984e10cecbe2cb4b8d75b43e42…` | ไม่แตะ |
| `questions.json` | `bd0a8b4019fcf16e9ebf10779a064fb0…` | ไม่แตะ |

ตรวจในคอนเทนเนอร์จริงหลังอัปเดต: gold 3 ข้อ · **ไม่มีคำเตือนเรื่องหลักฐาน** ·
`evidence` ของข้อคณิตศาสตร์ยังเป็น `list` (หลักฐานสองฉบับครบ)

### 6.3 คำสั่งที่ต้องรันเอง (รับรหัสแบบซ่อน ไม่ขึ้นจอ ไม่เข้า history ไม่ผ่าน argv)

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec -it -w /tmp/eval-run -e EVAL_EMAIL=Tester@gmail.com course-advisor-system-backend-1 python chat_eval.py --api http://127.0.0.1:8000 --only-gold --assume-yes --model-note 'gemini-3.5-flash-lite · image noless-9c247ae' --out /tmp/eval-run/result_after_noless.json"
```

ต้องมี `-t` ของ ssh และ `-it` ของ docker ไม่งั้นช่องกรอกรหัสแบบซ่อนใช้ไม่ได้
ชุดนี้จะถามรหัสของ `Tester@gmail.com` หนึ่งครั้ง แล้วรันสามข้อ

**ดึงผลกลับมาอ่าน** (รันหลังชุดบนเสร็จ)

```bash
ssh -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec course-advisor-system-backend-1 cat /tmp/eval-run/result_after_noless.json" > eval/result_after_noless_2569-10-13.json
```

ผลต่อฐานข้อมูล: หากสำเร็จครบโดยไม่ retry จะเพิ่มประมาณ 3 บทสนทนา
จำนวนจริงขึ้นกับการประมวลผลและ retry · บันทึกใต้บัญชี `Tester@gmail.com`

---

## 7. คะแนนจริงผ่าน `/chat` — วัดแล้ว ผ่านครบทั้งสองหมวด

รันเมื่อ 13:51:37–13:52:14 UTC · ผลดิบ: [eval/result_after_noless_2569-10-13.json](eval/result_after_noless_2569-10-13.json)
`model_note` ที่บันทึกไว้: `gemini-3.5-flash-lite · image noless-9c247ae`

| คำถาม | พฤติกรรม | เนื้อหา | แหล่งอ้างอิง | เวลา | top_score |
|---|---|---|---|---|---|
| วิทยาการคอมพิวเตอร์ 2561 | answered | **pass** | **pass** — `cs61.pdf` หน้า 6 · course_id `34c21266…` | 13.4s | 0.694 |
| วิทยาการคอมพิวเตอร์ 2566 | answered | **pass** | **pass** — `cs66.pdf` หน้า 2 · course_id `02bb0f00…` | 16.7s | 0.745 |
| คณิตศาสตร์ (ไม่ระบุปี) | answered | **pass** | **pass** — `ma69.pdf` หน้า 1 + `ma64.pdf` หน้า 6 (ครบสองฉบับ) | 7.1s | 0.732 |

- **เนื้อหา 3/3 · แหล่งอ้างอิง 3/3 · service_errors 0 · รันครบ 3/3 ข้อ · ไม่มีการต่ออายุ token**
- ทุกข้ออ่านที่มาจากช่อง `sources` (`reference_field: "sources"`) ไม่ใช่ `citations`
  ซึ่งยืนยันว่าการแก้รอบนี้ทำให้วัดหมวดแหล่งอ้างอิงได้จริง
- ข้อคณิตศาสตร์อ้างถูก **ทั้งสองฉบับ** ตามเกณฑ์ `source_all`

### เทียบก่อน–หลัง deploy (เกณฑ์ชุดเดียวกันทั้งสองรอบ)

| | ก่อน deploy | หลัง deploy |
|---|---|---|
| เนื้อหา `/chat` | 0/3 | **3/3** |
| แหล่งอ้างอิง `/chat` | 0/3 (ไม่มีรายการอ้างอิงเลย) | **3/3** |
| เนื้อหา หน้าเว็บ | 0/3 | **3/3** |
| แหล่งอ้างอิง หน้าเว็บ | วัดไม่ได้ | วัดไม่ได้ (เส้นทางนี้ตัดที่มาออก) |

---

## 8. เรื่องที่ต้องจัดการแยก — คีย์ Gemini ปรากฏใน repr ของตัวเชื่อมต่อ

ระหว่างตรวจชื่อโมเดล ผมสั่งพิมพ์โครงสร้างของ `_SplitConnector` แล้ว **ค่า
`gemini_api_key` ปรากฏออกมาใน output ของคำสั่งนั้น** เพราะ

```python
@dataclass
class GeminiConnector:
    api_key: str                                   # <- อยู่ใน __repr__ อัตโนมัติ
    chat_model: str = "gemini-3.5-flash-lite"
    _client: httpx.Client = field(init=False, repr=False)   # <- ตัวนี้กันไว้แล้ว
```

`_client` ถูกกันไม่ให้เข้า repr แต่ `api_key` ไม่ได้กัน · `@dataclass` จึงสร้าง
`__repr__` ที่มีคีย์อยู่ในนั้น ผลคือ **ทุกที่ที่ repr ตัวเชื่อมต่อจะพิมพ์คีย์ออกมา**
ไม่ว่าจะเป็น traceback, `logger.exception`, หรือการ debug ด้วยมือ

สองอย่างที่ควรทำ

1. **หมุนคีย์ Gemini** เพราะค่าปัจจุบันปรากฏใน output ของเซสชันนี้ไปแล้ว
2. แก้เป็น `api_key: str = field(repr=False)` แล้ว deploy เป็นชุดแยก
   (แก้ไฟล์ `llm/gemini.py` หนึ่งบรรทัด ไม่เกี่ยวกับการแก้รอบนี้)

ยังไม่ได้แก้และยังไม่ได้หมุนคีย์ — รอคุณสั่ง

---

## 9. สรุปสถานะ

| รายการ | สถานะ |
|---|---|
| deploy backend เป็น `noless-9c247ae` | **เสร็จ ตรวจ image id แล้ว** |
| API ส่ง `source`/`sources` | **เสร็จ ตรวจจาก OpenAPI แล้ว** |
| เนื้อหาผ่านหน้าเว็บ | **3/3 วัดจริงแล้ว** |
| แหล่งอ้างอิงผ่านหน้าเว็บ | วัดไม่ได้โดยธรรมชาติของเส้นทาง |
| เนื้อหาผ่าน `/chat` | **3/3 วัดจริงแล้ว** (ข้อ 7) |
| แหล่งอ้างอิงผ่าน `/chat` | **3/3 วัดจริงแล้ว** (ข้อ 7) |
| บัญชี `Tester@gmail.com` | ตั้งรหัสใหม่และล็อกอินสำเร็จแล้ว ไม่ต้องตั้งอีก |
| rollback | พร้อมใช้ ยังไม่ได้ใช้ · `bash ~/release-noless-9c247ae/rollback_noless.sh` |
| commit / push | **ยังไม่ทำ** ต้องเลือกเฉพาะ 4 ไฟล์ ไม่ใช่ `git add -A` |
| คีย์ Gemini ใน repr | **ยังไม่แก้ ยังไม่หมุนคีย์** |
