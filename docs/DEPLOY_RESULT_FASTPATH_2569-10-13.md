# ผลหลัง deploy ชุด fast-05862ed — 2569-10-13

deploy เมื่อ **2026-10-13T15:02:14Z** ตาม [DEPLOY_READINESS_FASTPATH_2569-10-13.md](DEPLOY_READINESS_FASTPATH_2569-10-13.md)
ทุกตัวเลขวัดจากของจริงหลัง deploy **ไม่มีค่าที่คาดไว้ปนอยู่**

---

## 1. ตรวจก่อนรัน — ผ่านทุกข้อ

| ตรวจอะไร | ผล |
|---|---|
| image ที่รันอยู่ = `rollback-before-fast` | `sha256:fa0b2b6be943…` **ตรงกัน** |
| `deploy_fastpath.sh` | `98ca92d0dfc1ebcd…` ตรงกับรายงาน |
| `rollback_fastpath.sh` | `b7a208cc69f5edb3…` ตรงกับรายงาน |
| `compose.pin-backend-fast-05862ed.yml` | `1ccca836273bf28c…` ตรงกับรายงาน |
| `compose.rollback-backend-noless.yml` | `b69d91dc0b9ec576…` ตรงกับรายงาน |
| `chat.py` ในอิมเมจใหม่ | `05862ed2ec150b1d…` ตรงกับรายงาน |
| ซอร์สบนเซิร์ฟเวอร์ = คอนเทนเนอร์ | `ebabe0c853752188` ทั้งสองฝั่ง |
| ของสำรอง | dump 52 MB + สำเนาซอร์ส `64aae755725c1772` ครบ |

---

## 2. ผล deploy และตรวจ API

| | ค่า |
|---|---|
| image ก่อน | `sha256:fa0b2b6be94365439eba0c7b5ed234d4f9d3b88f9ea8ccbd33c5891418c4cc7c` |
| image หลัง | `sha256:8270ebf443d0a6ab0ddb03e37d18e65c58c32ad7d5aa0ae20281ac4ed51ea025` |
| tag | `course-advisor-system-backend:fast-05862ed` |
| backend พร้อมรับคำขอ | ลองครั้งแรกผ่านทันที |
| ลายนิ้วมือซอร์ส/คอนเทนเนอร์ | `16a5e374981845dd` ตรงกัน (ก่อน deploy `ebabe0c853752188`) |

```
ChatReply: citations, in_scope, reply, search_query, session_id, source, sources, status, top_score
จำนวน route: 50 · /chat: True · /chat-web: True
มี _structured_fast: True · มี _Stages: True · logger: course_advisor
```

**บริการอื่นไม่ถูกแตะ** — backend "Up 19 seconds" ขณะที่ caddy/frontend "Up 2 weeks",
postgres/ollama "Up 8 weeks", webapi "Up 2 days"

---

## 3. วัดสามคำถามผ่านโดเมนจริง — เป้าหมาย 5 วินาที

`POST https://stpnru-advisor.duckdns.org/api/chat` → Caddy rewrite → `/chat-web`
ผลดิบ: [eval/web_three_after_fast_2569-10-13.json](eval/web_three_after_fast_2569-10-13.json)

| คำถาม | HTTP | **เวลาจริงผ่านโดเมน** | เนื้อหา |
|---|---|---|---|
| วิทยาการคอมพิวเตอร์ 2561 | 200 | **0.4s** | **pass** |
| วิทยาการคอมพิวเตอร์ 2566 | 200 | **0.1s** | **pass** |
| คณิตศาสตร์ (ไม่ระบุปี) | 200 | **0.0s** | **pass** |

**ผ่านเป้าหมายทั้งสามข้อ · เนื้อหา 3/3** · คำตอบมีคำว่า "ไม่น้อยกว่า" ครบ
และบอกที่มาถูกต้อง (`cs61.pdf` หน้า 6 · `cs66.pdf` หน้า 2 · `ma69.pdf` หน้า 1 + `ma64.pdf` หน้า 6)

### เทียบสามรอบที่วัดจริงด้วยคำถามและเกณฑ์ชุดเดียวกัน

| คำถาม | ก่อน noless | หลัง noless | **หลัง fast** |
|---|---|---|---|
| วิทคอม 2561 | 43.7s | 99.5s | **0.4s** |
| วิทคอม 2566 | 70.5s | 42.7s | **0.1s** |
| คณิตศาสตร์ | 30.8s | 41.6s | **0.0s** |
| เนื้อหา | 0/3 | 3/3 | **3/3** |

---

## 4. timing log — ยืนยันว่าไม่เรียกโมเดลเลย

บรรทัดที่ระบบพิมพ์เองสำหรับสามคำขอข้างบน (เวลา UTC 15:02:44)

```
timing /chat-web total=30ms prepare=26ms write_answer=1ms persist=3ms |
  corpus_version=10ms gates=4ms structured_fast=12ms | source=structured status=answered q='หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 …'
timing /chat-web total=16ms prepare=13ms persist=2ms |
  corpus_version=7ms gates=1ms structured_fast=5ms | source=structured status=answered q='หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 …'
timing /chat-web total=12ms prepare=10ms persist=2ms |
  corpus_version=5ms gates=1ms structured_fast=4ms | source=structured status=answered q='หลักสูตรคณิตศาสตร์ต้องเรียนทั้งหมดกี่หน่วยกิต'
```

สิ่งที่ **ไม่ปรากฏ** ในบรรทัดเหล่านี้คือหลักฐานสำคัญ — ไม่มี `retrieve1`, `condense`,
`retrieve2`, `decide` เลย แปลว่า **ไม่ได้ค้นเอกสารและไม่ได้เรียกโมเดลแม้แต่ครั้งเดียว**

ตรวจ log ดิบช่วงเดียวกันยืนยันอีกชั้น: การเรียก Ollama ครั้งเดียวที่มีคือ
`15:02:16.997 POST ollama/api/embeddings` ซึ่งเป็นงาน **warmup ตอนเริ่มระบบ**
(`เปิด warmup ทุก 20 นาที` ที่ 15:02:16.797) ไม่ใช่ของคำขอทั้งสาม ที่เข้ามา 15:02:44
และ **ไม่มีการเรียก `generativelanguage.googleapis.com` เลยทั้งช่วง**

### แยกเวลาทดสอบภายในออกจากผลจริง

| วิธีวัด | วิทคอม 2561 | วิทคอม 2566 | คณิตศาสตร์ |
|---|---|---|---|
| ทดสอบภายใน เรียก `prepare_answer` ตรง (จำลองโมเดลล่ม) | 23 ms | 11 ms | 8 ms |
| ทดสอบภายใน เรียก `stream_answer` ในคอนเทนเนอร์ชั่วคราว | 0.05s | 0.01s | 0.01s |
| **ของจริง backend หลัง deploy** (จาก timing log) | **30 ms** | **16 ms** | **12 ms** |
| **ของจริงผ่านโดเมน** (รวม Caddy + TLS + เครือข่าย) | **0.4s** | **0.1s** | **0.0s** |

ส่วนต่างระหว่าง 30 ms ของ backend กับ 0.4s ของโดเมนในข้อแรก คือการจับมือ TLS
และการเชื่อมต่อครั้งแรกของ client — สองข้อถัดมาที่ใช้การเชื่อมต่อเดิมอยู่ที่ 0.1s และ 0.0s

---

## 5. ชุดประเมินผ่าน `/chat` — รอคุณกรอกรหัส

คอนเทนเนอร์ถูกสร้างใหม่ตอน deploy ไฟล์ใน `/tmp/eval-run` เดิมจึงหายไป
คัดลอกรุ่นล่าสุดเข้าไปแล้ว ตรวจ checksum ตรงกับไฟล์ในเครื่องทุกไฟล์

| ไฟล์ | sha256 |
|---|---|
| `chat_eval.py` | `37f98c66836769c885a67df833cb0eab…` |
| `eval_gold.json` | `14b704984e10cecbe2cb4b8d75b43e42…` |
| `questions.json` | `bd0a8b4019fcf16e9ebf10779a064fb0…` |

ตรวจแล้วในคอนเทนเนอร์ใหม่: gold 3 ข้อ · ไม่มีคำเตือนเรื่องหลักฐาน · `verified_source` ครบทั้งสามข้อ

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec -it -w /tmp/eval-run -e EVAL_EMAIL=Tester@gmail.com course-advisor-system-backend-1 python chat_eval.py --api http://127.0.0.1:8000 --only-gold --assume-yes --model-note 'gemini-3.5-flash-lite · image fast-05862ed' --out /tmp/eval-run/result_after_fast.json"
```

ดึงผลกลับมาอ่าน

```bash
ssh -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec course-advisor-system-backend-1 cat /tmp/eval-run/result_after_fast.json" > eval/result_after_fast_2569-10-13.json
```

**ค่าที่ต้องยืนยัน**: เนื้อหา 3/3 และแหล่งอ้างอิง 3/3 เท่ากับรอบ `noless-9c247ae`

**สิ่งที่จะต่างจากรอบก่อนและเป็นเรื่องปกติ**: `top_score` ของสามข้อนี้จะเป็น **0.0**
(เดิม 0.694 / 0.745 / 0.732) เพราะด่านเร็วไม่ได้ค้นเอกสารจึงไม่มีคะแนนความใกล้เคียง
— ไม่กระทบการให้คะแนน เพราะ `classify()` ตัดสินจากข้อความและ `status`
และ `seconds` ของแต่ละข้อควรลดจาก 7–17 วินาที มาอยู่ระดับไม่ถึงหนึ่งวินาที

---

## 6. สรุปสถานะ

| รายการ | สถานะ |
|---|---|
| deploy backend เป็น `fast-05862ed` | **เสร็จ ตรวจ image id แล้ว** |
| API (`source`/`sources`, 50 route) | **เสร็จ ไม่มีอะไรหายหรือเพิ่ม** |
| สามคำถามผ่านโดเมนจริง | **0.4 / 0.1 / 0.0 วินาที · เนื้อหา 3/3** |
| ยืนยันว่าไม่เรียกโมเดล | **เสร็จ จาก timing log และ log ดิบ** |
| ชุดประเมิน `/chat` | **รอคุณรันคำสั่งในข้อ 5** |
| rollback | พร้อมใช้ ยังไม่ได้ใช้ · `bash ~/release-fast-05862ed/rollback_fastpath.sh` |
| ย้ายด่านคำถามต่อเนื่อง · timeout/retry · รูปแบบ stream | **ไม่อยู่ในรอบนี้** ตามที่สั่ง |
| commit / push | **ยังไม่ทำ** |
| คีย์ Gemini | **ยังไม่ได้หมุน** |

ไม่มีข้อผิดพลาดและไม่มีคำตอบเสียในการตรวจทั้งหมด จึง **ไม่ได้ rollback**
