# ทะเบียนหมายเลข DFD

ทะเบียนกลางชุดเดียวสำหรับทุกภาพ **ห้ามตั้งหมายเลขใหม่ในภาพใดภาพหนึ่ง**
ถ้าต้องเพิ่มกระบวนการหรือแหล่งข้อมูล ให้เพิ่มที่นี่ก่อนแล้วจึงใช้ในภาพ

จัดทำ 1 พ.ย. 2569 ตามผลตรวจของ Codex ข้อ 3 — ก่อนหน้านี้หมายเลขขัดกันเอง
เช่น `dfd-level1` ใช้ `P4` = เปรียบเทียบสาขา แต่ `dfd-level1a` ใช้ `P4` = บัญชีและสิทธิ์
และ `D1` เป็นคนละความหมายในสองภาพ

## ผู้กระทำภายนอก

| รหัส | ชื่อ | ปรากฏใน |
|---|---|---|
| E1 | ผู้ใช้ทั่วไป | `dfd-level0` · `dfd-level1` · `dfd-level2-p2` · `dfd-p2-interface` |
| E2 | ผู้ดูแลระบบ | `dfd-level0` · `dfd-level1a` · `dfd-level1b` |
| E3 | Google Gemini API | `dfd-level0` · `dfd-level1` · `dfd-level2-p2` · `dfd-p2-interface` |
| E4 | เว็บไซต์คณะ | `dfd-level0` · `dfd-level1a` |
| E5 | ผู้ดูแลเซิร์ฟเวอร์ | `dfd-level1b` **เท่านั้น** — ดูหมายเหตุเรื่องขอบเขตข้างล่าง |

## กระบวนการ

| รหัส | ชื่อ | ภาพที่แสดง | ที่มาในโค้ด |
|---|---|---|---|
| 0 | SCI Advisor | `dfd-level0` | ทั้งระบบ |
| P1 | แสดงหลักสูตร ข่าว อาชีพ | `dfd-level1` | `routes/site.py` · `routes/web_compat.py` (`/course-facts` · `/career-lists`) |
| P2 | ตอบคำถาม | `dfd-level1` · แตกใน `dfd-level2-p2` | `services/chat.py` |
| P3 | แนะนำสาขา | `dfd-level1` | `routes/match.py` → `services/program_match.py` |
| P4 | เปรียบเทียบสาขา | `dfd-level1` | `routes/compare.py` → `services/program_compare.py` |
| P5 | บัญชีและสิทธิ์ | `dfd-level1a` | `routes/auth.py` · `api/deps.py` |
| P6 | เนื้อหาและไฟล์ | `dfd-level1a` | `routes/site_admin.py` · `routes/uploads.py` |
| P7 | ดึงข่าวจากเว็บคณะ | `dfd-level1a` | `jobs/sync_sci_news.py` · `services/sci_news.py` |

### กระบวนการของ P2

| รหัส | ชื่อ |
|---|---|
| P2.1 | ตอบจากค่าที่ตรวจรับ |
| P2.2 | ตรวจแคช |
| P2.3 | ตีความ / ถามกลับ |
| P2.4 | ค้นเอกสาร / ค้นซ้ำ |
| P2.5 | ตรวจหลักฐานและสร้างคำตอบ |
| P2.6 | บันทึกผล |

### งานปฏิบัติการ — ไม่ใช่การแตก process 0

| รหัส | ชื่อ | ที่มาในโค้ด |
|---|---|---|
| OP1 | ตรวจรับและอนุมัติไฟล์ที่เตรียมไว้ | `routes/crawl_review.py` |
| OP2 | นำเข้าเอกสารเข้าคลังเวกเตอร์ | `pipeline/ingest.py` · `docker-compose.worker.yml` |
| OP3 | สกัดข้อมูลหลักสูตร ตรวจรับ และเผยแพร่ | สคริปต์ของ schema `mko` |

> **ทำไมใช้ `OP` ไม่ใช่ `P`** — `dfd-level1b` มีผู้กระทำ `E5 ผู้ดูแลเซิร์ฟเวอร์`
> ซึ่งไม่ปรากฏใน Context Diagram ถ้านับเป็นการแตก `process 0` จะ balance ไม่ผ่าน
> จึงประกาศให้เป็นภาพงานปฏิบัติการแยกต่างหาก ตามทางเลือกที่ผลตรวจเสนอไว้

## แหล่งข้อมูล

| รหัส | ชื่อ | ตารางจริง | ภาพที่ใช้ |
|---|---|---|---|
| D1 | บัญชีและเซสชัน | `public.users` · `auth_sessions` · `auth_tokens` | `dfd-level1a` |
| D2 | คลังเอกสารและเวกเตอร์ | `public.course_documents` · `course_chunks` | `dfd-level1` · `level1b` · `level2-p2` · `p2-interface` |
| D3 | บทสนทนา | `public.chat_sessions` · `chat_messages` | `dfd-level1` · `level2-p2` · `p2-interface` |
| D4 | แคชคำตอบ | `public.chat_answer_cache` | `dfd-level1` · `level2-p2` · `p2-interface` |
| D5 | เนื้อหาเว็บ | `web.site_courses` · `web.news` · `web.knowledge_articles` | `dfd-level1` · `level1a` |
| D6 | ข้อมูลหลักสูตรที่เผยแพร่ | `mko.published_*` · วิว `mko.v_live_*` | `dfd-level1` · `level1b` · `level2-p2` · `p2-interface` |
| D7 | ไฟล์บนดิสก์ | เอกสาร มคอ.2 และไฟล์อัปโหลด | `dfd-level1a` · `level1b` |
| D8 | ตัวนับการเรียกโมเดล | `public.llm_usage_daily` | `dfd-level1` · `level2-p2` · `p2-interface` |
| D9 | การอนุมัตินำเข้า | `mko.crawl_sources` · `mko.crawl_decisions` | `dfd-level1b` |
| D10 | ข่าวภายนอก | `web.external_news` | `dfd-level1` · `level1a` |
| D11 | รายการหลักสูตรที่คณะเปิดรับ | `backend/app/data/programs_offered.json` (ไฟล์ในโค้ด ไม่ใช่ตาราง) | `dfd-level1` |

## สิ่งที่เปลี่ยนจากของเดิม

| ภาพ | เดิม | ใหม่ |
|---|---|---|
| `dfd-level1` | `D1` = ข้อมูลหลักสูตรที่เผยแพร่ | `D6` |
| `dfd-level1` | `D3` = ข่าว | `D10` |
| `dfd-level1` | `D4` = แคชคำตอบและบทสนทนา (รวมกล่อง) | แยกเป็น `D3` บทสนทนา และ `D4` แคชคำตอบ |
| `dfd-level1a` | `P4` `P5` `P6` | `P5` `P6` `P7` |
| `dfd-level1a` | ข่าวเขียนลง `D5` เนื้อหาเว็บ | เขียนลง `D10` ข่าวภายนอก |
| `dfd-level1b` | `P7` `P8` `P9` | `OP1` `OP2` `OP3` |
| `dfd-p2-interface` | `D6` = ข้อมูลเผยแพร่ | ชื่อเดียวกับทะเบียน |
| `dfd-level1` (รอบ 3) | `D6 -> P3` ชื่อสาขาและสถานะเปิดรับ | ตัดออก · ใช้ `D2 -> P3` ชื่อหลักสูตร และ `D11 -> P3` สถานะเปิดรับแทน |

## การตรวจ balancing

- `dfd-level0` มีผู้กระทำ `E1` `E2` `E3` `E4`
- `dfd-level1` ใช้ `E1` `E3` · `dfd-level1a` ใช้ `E2` `E4` → รวมกันได้ครบสี่ราย **ผ่าน**
- `dfd-level1b` ใช้ `E2` `E5` → `E5` ไม่อยู่ใน Context **โดยเจตนา** เพราะเป็นภาพงานปฏิบัติการ
- `dfd-level2-p2` และ `dfd-p2-interface` ต้องใช้แหล่งข้อมูลชุดเดียวกัน — ตรวจแล้วตรงกัน
