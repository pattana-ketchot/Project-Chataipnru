# ประวัติการพัฒนา Course Advisor System ตั้งแต่เริ่มต้นจนถึงปัจจุบัน

เอกสารนี้สรุปลำดับการพัฒนาโครงการตั้งแต่เริ่มสร้างโฟลเดอร์ `course-advisor-system` จนถึงสถานะปัจจุบัน เพื่อใช้แจ้งความคืบหน้าแก่สมาชิกและนำเสนอต่ออาจารย์

> หมายเหตุ: โครงการไม่มีประวัติ Git commit ที่ใช้ตรวจวันที่สร้างแต่ละไฟล์ย้อนหลังได้ ลำดับต่อไปนี้จึงเรียบเรียงจากโครงสร้าง Source code, เอกสารการพัฒนา, ผลทดสอบก่อน–หลัง และไฟล์ที่มีอยู่จริง ไม่ควรกล่าวเป็นวันที่แน่นอนหากไม่มี Meeting note หรือหลักฐานเพิ่มเติม

---

# ภาพรวมลำดับการพัฒนา

```text
เริ่มต้นแนวคิด
→ สร้างโครงสร้างโปรเจกต์
→ ออกแบบ Database และ API
→ สร้าง PDF Pipeline
→ สร้าง RAG/LLM Connector
→ สร้าง FastAPI Backend
→ สร้าง Next.js Frontend
→ เชื่อม Frontend กับ Backend
→ รันระบบจริงครั้งแรก
→ แก้ Database/Auth/Environment
→ นำเข้าเอกสารหลักสูตรจริง
→ แก้ข้อความภาษาไทยใน PDF
→ เปลี่ยน Embedding Model
→ พัฒนา Recommendation
→ เพิ่ม Multi-turn Chatbot
→ เพิ่ม Guardrails ลด Hallucination
→ สร้าง Automated Tests และ AI Evaluation
→ ปรับระบบจาก 11/14 เป็น 14/14
→ ขยาย Evaluation เป็น 38/38
→ เพิ่ม Docker, Backup และการเปิดให้เครื่องอื่นใช้
→ จัดทำเอกสารและเตรียม Diagram/Presentation
→ เตรียมย้ายขึ้น Cloud
```

---

# ระยะที่ 1: เริ่มต้นแนวคิดโครงการ

## สิ่งที่ต้องการสร้าง

ทีมต้องการสร้างเว็บไซต์ช่วยแนะนำหลักสูตรให้ผู้ใช้งาน โดยระบบต้องสามารถ

- รับข้อมูลพื้นฐานและเป้าหมายของผู้ใช้
- แนะนำหลักสูตรที่เหมาะสม
- ให้ผู้ใช้ถามข้อมูลหลักสูตรด้วยภาษาธรรมชาติ
- ตอบจากเอกสารหลักสูตรจริง
- ลดการตอบข้อมูลที่ไม่มีหลักฐาน

แนวคิดเริ่มต้นจึงไม่ใช่ Chatbot ทั่วไป แต่เป็นระบบ Course Advisor ที่รวมเว็บไซต์ ฐานข้อมูล ระบบค้นหา และ AI เข้าด้วยกัน

## ปัญหาที่ต้องการแก้

- เอกสารหลักสูตรมีจำนวนหน้ามาก
- ผู้ใช้ค้นจำนวนหน่วยกิต รายวิชา และอาชีพได้ยาก
- ข้อมูลกระจายอยู่หลายหน้าและหลายไฟล์
- การอ่านหรือเปรียบเทียบหลายหลักสูตรใช้เวลานาน
- LLM ทั่วไปอาจตอบจากความรู้ภายนอกหรือแต่งข้อมูล

## ขอบเขตเบื้องต้น

- ระบบสมาชิก
- แบบสอบถามผู้ใช้
- รายการหลักสูตร
- ระบบแนะนำหลักสูตร
- Chatbot เกี่ยวกับหลักสูตร
- การนำเข้า PDF
- Vector Search
- การเก็บประวัติคำแนะนำและบทสนทนา

---

# ระยะที่ 2: เลือกเทคโนโลยีและออกแบบสถาปัตยกรรม

ทีมเลือกเทคโนโลยีหลักดังนี้

| ส่วน | เทคโนโลยีที่เลือก |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | FastAPI, Python |
| Database | PostgreSQL |
| Vector Database | pgvector |
| ORM/Validation | SQLAlchemy, Pydantic |
| Authentication | JWT และ bcrypt |
| Local AI Runtime | Ollama |
| Chat Model | Qwen 2.5 7B |
| PDF Processing | PyMuPDF |
| Infrastructure | Docker Compose |

## เหตุผลที่เลือก

- FastAPI และ Python ใช้ร่วมกับ AI/PDF Pipeline ได้ง่าย
- PostgreSQL เก็บข้อมูลผู้ใช้และหลักสูตรได้
- pgvector ทำให้เก็บ Vector ในฐานข้อมูลเดียวกัน ไม่ต้องเพิ่ม Vector Database อีกระบบ
- Ollama ทำให้ทดลอง LLM ภายในเครื่องได้โดยไม่เสีย API usage
- Next.js และ Tailwind เหมาะกับการสร้างเว็บไซต์ Responsive

## โครงสร้างโปรเจกต์เริ่มต้น

```text
course-advisor-system/
├── backend/
├── db/
├── llm/
├── pipeline/
├── docker-compose.yml
├── .env.example
└── README.md
```

ในช่วงนี้ยังไม่มี Frontend, Evaluation และเอกสารประกอบครบถ้วน

---

# ระยะที่ 3: ออกแบบฐานข้อมูล

สร้างไฟล์หลัก:

```text
db/schema.sql
```

ฐานข้อมูลถูกแบ่งเป็น 3 กลุ่ม

## กลุ่มผู้ใช้งาน

- `users` — บัญชี อีเมล Password hash และสิทธิ์
- `user_profiles` — การศึกษา อาชีพ เป้าหมาย ทักษะและความสนใจ
- `user_requirements` — งบประมาณ รูปแบบเรียน และเงื่อนไขที่มี Priority

## กลุ่มหลักสูตร

- `courses` — รายละเอียดหลักสูตร
- `course_documents` — ข้อมูล PDF และสถานะการประมวลผล
- `course_chunks` — ข้อความที่แบ่งเป็นส่วนย่อยพร้อม Embedding

## กลุ่มบทสนทนาและคำแนะนำ

- `chat_sessions` — รอบบทสนทนา
- `chat_messages` — ข้อความแต่ละเทิร์น
- `recommendations` — หลักสูตร คะแนน เหตุผลและ Chunk ที่อ้างอิง

สิ่งที่ออกแบบเพิ่มเติม:

- Primary Key แบบ UUID
- Foreign Key และ Cascade rules
- JSONB สำหรับ Skills, Interests และ Tags
- Vector index สำหรับ Cosine Similarity
- SHA-256 สำหรับตรวจ PDF ซ้ำ
- ตารางเก็บ Citations และ Model ที่ใช้ตอบ

---

# ระยะที่ 4: สร้างระบบนำเข้า PDF

สร้างโฟลเดอร์และไฟล์:

```text
pipeline/
├── extract_pdf.py
├── clean.py
├── chunker.py
├── embed.py
├── ingest.py
└── ingest_batch.py
```

## การทำงานช่วงแรก

```text
PDF
→ Extract text
→ Clean text
→ Chunk document
→ Create embedding
→ Insert PostgreSQL/pgvector
```

## สิ่งที่รองรับ

- นำเข้า PDF ทีละไฟล์
- นำเข้าหลายไฟล์แบบ Batch
- เก็บเลขหน้าและ Metadata
- ตรวจ PDF ซ้ำด้วย SHA-256
- ใช้ Transaction ป้องกันข้อมูลค้างครึ่งทาง
- บันทึกสถานะ `processing`, `done` หรือ `failed`

ช่วงแรก Pipeline ใช้ `nomic-embed-text` ขนาด 768 มิติ เพราะรันผ่าน Ollama ได้ง่าย แต่ยังไม่มีการยืนยันว่ารองรับภาษาไทยได้ถูกต้อง

---

# ระยะที่ 5: สร้างส่วน LLM และ RAG

สร้างโฟลเดอร์:

```text
llm/
├── connector.py
├── prompts.py
└── rag_pipeline.py
```

## หน้าที่ของแต่ละไฟล์

- `connector.py` เชื่อมต่อ Ollama สำหรับ Embedding และ Chat
- `prompts.py` เก็บ System Prompt และ User Prompt
- `rag_pipeline.py` แปลง Context เป็นคำแนะนำและตรวจรูปแบบผลลัพธ์

## แนวคิด RAG ที่สร้างขึ้น

```text
คำถามผู้ใช้
→ สร้าง Query Embedding
→ ค้น Course Chunks ที่ใกล้เคียง
→ นำ Chunks มาสร้าง Prompt
→ ให้ LLM ตอบจาก Context
→ ส่งเหตุผลและ Citations กลับ
```

มีการกำหนดให้เนื้อหาจาก PDF เป็น Untrusted Context เพื่อป้องกัน Prompt Injection จากข้อความในเอกสาร

---

# ระยะที่ 6: สร้าง FastAPI Backend

สร้างโครงสร้างหลัก:

```text
backend/app/
├── api/routes/
├── core/
├── db/
├── models/
├── schemas/
├── services/
└── main.py
```

## API ชุดแรก

- Register/Login
- อ่านข้อมูลผู้ใช้
- เพิ่มหรือแก้ Profile
- เพิ่ม Requirements
- ดูรายการหลักสูตร
- Semantic Search
- Recommendation
- Health Check

## Service layer

- LLM Client
- Vector Search
- RAG Recommendation

## Security ที่วางไว้ตั้งแต่ต้น

- JWT Authentication
- bcrypt Password hash
- Pydantic Validation
- SQLAlchemy/Parameterized Query
- CORS
- Rate Limiting
- Environment Variables
- ไม่ Hardcode Secret

---

# ระยะที่ 7: สร้าง Frontend

ภายหลังเพิ่มโฟลเดอร์:

```text
frontend/
├── app/
├── components/
├── lib/
├── test/
├── package.json
├── tailwind.config.ts
└── Dockerfile
```

สร้างเว็บไซต์ชื่อ **Course Compass** ด้วย Next.js

## หน้าที่พัฒนาแล้ว

- Landing Page
- สมัครสมาชิกและเข้าสู่ระบบ
- แบบสอบถาม Profile
- เพิ่ม Requirements เช่น งบประมาณและรูปแบบเรียน
- แสดงและค้นรายการหลักสูตร
- แสดง Recommendation
- สนทนากับ AI Advisor
- Loading/Error/Empty State
- Responsive Design

## การเชื่อม Backend

สร้าง `frontend/lib/api.ts` เป็น Typed API Client และ `frontend/lib/types.ts` ให้ TypeScript types ตรงกับ Response ของ FastAPI

---

# ระยะที่ 8: เชื่อมระบบและรันจริงครั้งแรก

หลังจากมี Frontend, Backend, Database และ AI Pipeline แล้ว จึงเริ่มรันระบบตั้งแต่ต้นจนจบเป็นครั้งแรก

การรันจริงทำให้พบว่า Source code ที่ดูครบในระดับโครงสร้างยังไม่สามารถใช้งานได้จริง เพราะมีปัญหาหลายชั้น

## ปัญหาฐานข้อมูล

### `current_role` เป็น Reserved keyword

ผลกระทบ:

- `schema.sql` หยุดทำงาน
- สร้างได้เพียง 1 จาก 9 ตาราง

วิธีแก้:

- ใช้ชื่อคอลัมน์แบบ Quote เป็น `"current_role"`

### ไม่มี Runtime Database roles

ผลกระทบ:

- Backend และ Pipeline เชื่อมฐานข้อมูลไม่ได้

วิธีแก้:

- เพิ่ม `db/20-roles.sh`
- สร้าง `advisor_api` สำหรับ Backend
- สร้าง `advisor_ingest` สำหรับ Pipeline
- อ่านรหัสผ่านจาก Environment ไม่ Hardcode ใน Git

### `updated_at` ไม่เคยเปลี่ยน

สาเหตุ:

- `DEFAULT now()` ทำงานเฉพาะตอน Insert

วิธีแก้:

- เพิ่ม Database Trigger ให้อัปเดตเวลาเมื่อข้อมูลเปลี่ยน

---

# ระยะที่ 9: แก้ปัญหา Backend และ Authentication

## Backend หา `.env` ไม่เจอ

สาเหตุ:

- ใช้ Relative path ซึ่งขึ้นกับ Working directory

วิธีแก้:

- คำนวณ Absolute path จากตำแหน่ง `config.py`

## passlib ใช้กับ bcrypt รุ่นใหม่ไม่ได้

ผลกระทบ:

- Register และ Login ล้มเหลวตั้งแต่ Import

วิธีแก้:

- ตัด passlib ออก
- เรียก bcrypt โดยตรง

## Dummy hash ไม่ปลอดภัยพอ

วิธีแก้:

- สร้าง Dummy hash ด้วยฟังก์ชันจริงตอน Import
- ทำให้เวลาตอบกรณีพบและไม่พบอีเมลใกล้เคียงกัน

## Password ภาษาไทยเกินข้อจำกัด bcrypt

bcrypt รับข้อมูลสูงสุด 72 ไบต์ แต่ภาษาไทยใช้หลายไบต์ต่อตัวอักษร

วิธีแก้:

- ทำ SHA-256 ก่อน
- แปลงเป็น Base64 ความยาวคงที่
- นำค่าที่ได้เข้า bcrypt

มีการทดสอบด้วยรหัสผ่านภาษาไทย 76 ตัวอักษรและใช้งานได้

## เชื่อม Database ช้า

สาเหตุ:

- `localhost` บน Windows พยายามเชื่อม IPv6 ก่อน
- Docker เปิดรับเฉพาะ IPv4

วิธีแก้:

- เปลี่ยนเป็น `127.0.0.1`

---

# ระยะที่ 10: นำเข้าข้อมูลหลักสูตรจริง

นำเอกสาร มคอ.2 ของคณะวิทยาศาสตร์และเทคโนโลยี มหาวิทยาลัยราชภัฏพระนครมาใช้

## ข้อมูลที่นำเข้า

| รายการ | จำนวน |
|---|---:|
| หลักสูตร | 18 |
| หน้าเอกสารต่อเล่ม | 55–297 หน้า |
| ตัวอักษรต่อเล่ม | 94,343–470,436 ตัวอักษร |
| Chunks | 7,301 |
| Embedding ที่ไม่ซ้ำ | 7,292 |
| เวลานำเข้าทั้งหมด | ประมาณ 20.5 นาที |

การใช้ข้อมูลจริงทำให้พบปัญหาที่ไม่เกิดกับ Sample text ทั่วไป โดยเฉพาะการเข้ารหัสภาษาไทยใน PDF

---

# ระยะที่ 11: แก้ปัญหาข้อความภาษาไทยใน PDF

## ปัญหาที่ 1: วรรณยุกต์อยู่ใน Private Use Area

ตัวอย่างข้อความ:

```text
คณะวิทยาศาสตรและเทคโนโลยี
```

อักขระดูคล้ายภาษาไทยปกติ แต่ใช้ Unicode คนละตำแหน่ง ทำให้ Search และ Embedding ผิด

วิธีแก้:

- วิเคราะห์บริบทในเอกสารจริง
- สร้าง Mapping สำหรับ PUA 23 codepoints

## ปัญหาที่ 2: สระ `ำ` ถูกแยก

ตัวอย่าง:

```text
จ านวน → จำนวน
ค าน า → คำนำ
```

พบ 13,292 จุดใน 12 จาก 18 ไฟล์

## ปัญหาที่ 3: `ำ` เป็นนิคหิตและสระอา

ไฟล์ต่างเวอร์ชันของหลักสูตรเดียวกันเก็บคำว่า `สำอาง` คนละ Unicode ทำให้ค้นไม่เท่ากัน

## ปัญหา Header/Footer

เดิมตรวจข้อความซ้ำก่อน Normalize จึงลบ Header/Footer ไม่สำเร็จ

วิธีแก้:

- ซ่อมและ Normalize ข้อความก่อน
- ตรวจและลบบรรทัดซ้ำภายหลัง

## ผลลัพธ์

- ไม่เหลือ PUA ในคลังเอกสาร
- ข้อความภาษาไทยอยู่ในรูปเดียวกัน
- Header/Footer ไม่รบกวนทุก Chunk
- ไฟล์ที่นำเข้าไม่สำเร็จลดจาก 3 เหลือ 0

---

# ระยะที่ 12: ตรวจพบว่า Embedding Model เดิมใช้กับภาษาไทยไม่ได้

ระบบเดิมใช้ `nomic-embed-text` 768 มิติ

## อาการ

- คำถามภาษาไทยต่างกันได้ผล Search เหมือนกัน
- คะแนน Similarity เหมือนกัน
- API ยังตอบ 200 ทำให้มองจากหน้าเว็บเหมือนระบบปกติ

## การทดสอบต้นเหตุ

| ข้อความ | จำนวนข้อความ | Vector ที่ไม่ซ้ำ |
|---|---:|---:|
| ภาษาอังกฤษ | 3 | 3 |
| ภาษาไทย | 3 | 1 |
| ไทยผสมอังกฤษ | 2 | 2 |

สรุปว่าโมเดลเดิมไม่สามารถแยกข้อความภาษาไทยได้อย่างถูกต้อง

## วิธีแก้

- เปลี่ยนเป็น `bge-m3`
- เปลี่ยน Vector dimension เป็น 1,024
- สร้างฐานข้อมูลใหม่
- สร้าง Embedding ของ 7,301 Chunks ใหม่ทั้งหมด
- เพิ่ม Startup Check ตรวจว่า `EMBED_DIM` ตรงกับ Database

ถ้าค่าไม่ตรง Backend จะหยุดพร้อม Error แทนการเปิดระบบที่ Search ผิดโดยไม่รู้ตัว

---

# ระยะที่ 13: พัฒนา Recommendation ให้ใช้งานจริง

Recommendation ใช้ข้อมูลต่อไปนี้ร่วมกัน

- Profile
- Skills
- Interests
- Career goal
- Requirements
- Extra query
- Course chunks ที่ค้นได้

## Flow

```text
Profile + Requirements
→ Build Query
→ Embed
→ Vector Search
→ Prompt
→ LLM จัดอันดับ
→ ตรวจผลลัพธ์
→ บันทึก recommendations
```

## ปัญหาที่พบ

โมเดลแนะนำ Course เดิมซ้ำ เพราะ Top chunks หลายส่วนมาจากหลักสูตรเดียวกัน

## วิธีแก้

- ตรวจ Course ID ว่ามีอยู่จริง
- กรอง Course ID ซ้ำ
- ไม่เชื่อ UUID ที่ LLM สร้างโดยตรง
- เก็บ Chunk IDs สำหรับ Traceability

---

# ระยะที่ 14: เพิ่ม Chatbot แบบหลายเทิร์น

เพิ่มไฟล์และ API:

```text
backend/app/api/routes/chat.py
backend/app/services/chat.py
backend/app/schemas/chat.py
POST /chat
```

## ความสามารถ

- เริ่ม Session ใหม่
- สนทนาต่อด้วย `session_id`
- โหลดประวัติย้อนหลัง
- เขียนคำถามต่อเนื่องให้สมบูรณ์
- ค้นเอกสารใหม่ในแต่ละเทิร์น
- คืน Citations
- บันทึก User และ Assistant messages

## สถานะคำตอบ 4 แบบ

| สถานะ | ความหมาย |
|---|---|
| `answered` | พบและตอบจากเอกสาร |
| `not_found` | คำถามเกี่ยวข้อง แต่เอกสารไม่มีข้อมูล |
| `out_of_scope` | คำถามอยู่นอกขอบเขต |
| `small_talk` | คำทักทาย ขอบคุณ หรือถามวิธีใช้งาน |

---

# ระยะที่ 15: ลด Hallucination และปรับขอบเขตคำถาม

ช่วงแรกใช้ Prompt สั่งว่า “ถ้าไม่มีข้อมูลให้บอกว่าไม่มี” แต่พบว่าโมเดลอาจบอกว่าไม่มีแล้วเขียนคำตอบจากความรู้ทั่วไปต่อ

ตัวอย่างพฤติกรรมที่ไม่ต้องการ:

```text
เอกสารไม่ได้ระบุข้อมูลนี้ แต่โดยทั่วไปหลักสูตรมัก...
```

## วิธีแก้ระดับโครงสร้าง

1. ตรวจ Small Talk ก่อน
2. ขยาย Query สำหรับคำศัพท์เฉพาะหลักสูตร
3. สร้าง Embedding และค้น pgvector
4. ตรวจ Course scope
5. ตรวจ Relevance score
6. ทำ Grounding Check ว่า Context ตอบได้จริงหรือไม่
7. ถ้าไม่มีข้อมูล ตอบข้อความมาตรฐานและไม่เรียก LLM สร้างคำตอบทั่วไป
8. ถ้ามีข้อมูล จึงส่ง Context ให้ LLM

## สิ่งที่เพิ่ม

```text
backend/app/services/small_talk.py
backend/app/services/query_expansion.py
backend/app/services/course_scope.py
```

---

# ระยะที่ 16: ปรับภาษาและประสบการณ์ใช้งาน

## โมเดลตอบเป็นภาษาจีน

สาเหตุ:

- Qwen มีข้อมูลภาษาจีนจำนวนมากและอาจหลุดภาษาเมื่อคำถามกำกวม

วิธีแก้:

- ย้ำให้ตอบภาษาไทยที่ส่วนท้าย Prompt
- ระบุภาษาที่ห้ามใช้

## CORS ไม่ตรง Origin

ปัญหา:

- `localhost:3000` กับ `127.0.0.1:3000` เป็นคนละ Origin

วิธีแก้:

- เพิ่ม Origin ที่ใช้งานจริง

## เปิดเว็บจากเครื่องอื่นไม่ได้

สาเหตุ:

- Frontend bundle ฝัง `127.0.0.1:8000`
- Browser ของผู้ใช้จึงเรียกเครื่องตัวเอง

วิธีแก้:

- ให้ Next.js Proxy `/api/*` ไป Backend
- Frontend และ API กลายเป็น Origin เดียวกัน

## การตอบครั้งแรกช้ามาก

สาเหตุ:

- Ollama นำโมเดลออกจาก VRAM หลังไม่ได้ใช้งาน

วิธีแก้:

- ตั้ง Keep-alive ให้โมเดลอยู่ใน VRAM

---

# ระยะที่ 17: สร้าง Automated Tests

เพิ่มโฟลเดอร์:

```text
frontend/test/
├── api.test.ts
├── app.integration.test.tsx
└── setup.ts
```

## Unit Test

- ตรวจ Login request
- ตรวจ Request body
- ตรวจ Bearer Token
- ตรวจ API Error

## Integration Test

- จำลอง Login API
- โหลดข้อมูลผู้ใช้
- ตรวจว่าเข้าสู่แบบสอบถามได้
- ตรวจการเก็บ Access Token

## Build Verification

- Vitest
- TypeScript validation
- Next.js production build
- Python compile/runtime smoke test
- FastAPI health check
- Docker health check

---

# ระยะที่ 18: สร้าง AI Evaluation

เพิ่มไฟล์:

```text
eval/questions.json
eval/chat_eval.py
eval/result_before.json
eval/result_after.json
```

## ชุดประเมินเริ่มต้น

แบ่ง 3 กลุ่ม รวม 14 คำถาม

| กลุ่ม | ก่อนปรับ | หลังปรับ |
|---|---:|---:|
| ตอบได้จากเอกสาร | 5/5 | 5/5 |
| เกี่ยวข้องแต่ไม่มีข้อมูล | 2/5 | 5/5 |
| นอกขอบเขต | 4/4 | 4/4 |
| **รวม** | **11/14** | **14/14** |

ไม่พบคำตอบเข้าข่ายแต่งข้อมูลหลังปรับตรรกะ

## การทดสอบความเสถียร

เลือกคำถามตัวแทน 3 ประเภท ทดสอบประเภทละ 5 ครั้ง และได้สถานะถูกต้องเหมือนกันทุกครั้ง

## ชุดประเมินล่าสุด

ขยายคำถามเป็น 38 ข้อ

| กลุ่ม | ผลล่าสุด |
|---|---:|
| A1–A7: ตอบจากเอกสาร | 21/21 |
| B: ไม่มีข้อมูล | 9/9 |
| C: นอกขอบเขต | 4/4 |
| D: Small Talk | 4/4 |
| **รวม** | **38/38** |

ผลนี้เป็น Internal Evaluation ของทีม จึงยังต้องเพิ่มคำถามจากผู้ใช้จริงเพื่อยืนยันความสามารถทั่วไปของระบบ

---

# ระยะที่ 19: เตรียม Infrastructure และการใช้งานจากภายนอก

## Docker

สร้างและปรับ:

- `docker-compose.yml`
- `docker-compose.gpu.yml`
- `frontend/Dockerfile`
- `backend/Dockerfile`

Services ในระบบ Local:

- PostgreSQL + pgvector
- Ollama
- Backend
- Frontend

PostgreSQL และ Ollama มี Health Check และเปิดพอร์ตเฉพาะ `127.0.0.1`

## การเปิดให้ผู้อื่นใช้งาน

วางแนวทางใช้ Cloudflare Tunnel เพื่อสร้าง HTTPS URL โดยไม่ต้องเปิด Port ที่ Router

## Backup และ Restore

เพิ่ม:

```text
scripts/backup_db.sh
scripts/restore_db.sh
```

- สำรองด้วย `pg_dump`
- บีบอัดไฟล์
- เก็บย้อนหลังตามจำนวนที่กำหนด
- ไฟล์สำรองฐานข้อมูลประมาณ 38 MB

## Rate Limiting

เดิมนับตาม IP แต่เมื่อมี Proxy ผู้ใช้ทุกคนอาจถูกมองเป็น IP เดียวกัน จึงปรับแนวคิดให้นับตามบัญชีผู้ใช้

---

# ระยะที่ 20: จัดทำเอกสารโครงการ

เอกสารที่จัดทำแล้ว:

```text
README.md
docs/REQUIREMENTS.md
docs/TECHNICAL_DOCUMENT.md
docs/USER_MANUAL.md
docs/IMPLEMENTATION_AND_EVALUATION.md
docs/PROJECT_DRIVE_STRUCTURE.md
docs/PROJECT_HANDOFF_AND_DIAGRAM_GUIDE.md
docs/PRESENTATION_PROGRESS_SUMMARY.md
docs/PROJECT_DEVELOPMENT_HISTORY.md
```

เอกสารครอบคลุม:

- วิธีติดตั้งและรันระบบ
- Requirement
- Architecture และการทำงานทางเทคนิค
- คู่มือผู้ใช้งาน
- ปัญหาและวิธีแก้
- ผลประเมินก่อน–หลัง
- โครงสร้าง Google Drive
- ข้อมูลสำหรับส่งต่อสมาชิกทำ Diagram
- เนื้อหาสำหรับการนำเสนอ

---

# ระยะที่ 21: การแบ่งหน้าที่สมาชิก

| สมาชิก | บทบาท | งานหลัก |
|---|---|---|
| แพน | Project Manager & Full-Stack Developer | วางแผน พัฒนา Frontend, Backend และ Integration |
| อี๊ด | Project Coordinator & QA/Tester | ประสานงาน นัดประชุม ติดตามและทดสอบระบบ |
| มีน | Technical Writer & Documentation | เอกสาร คู่มือและรูปเล่ม |
| ทิตย์ | UX/UI Designer | User Flow, Figma, UI และประสบการณ์ใช้งาน |
| โฟโต้ | DevOps Engineer | Docker, Deployment, Server, Backup และ Security |

---

# ระยะที่ 22: สถานะปัจจุบัน

## ส่วนที่ใช้งานได้แล้ว

- Frontend เปิดและ Build ได้
- สมัคร/Login ได้
- Profile และ Requirements บันทึกได้
- แสดงรายการหลักสูตรได้
- Semantic Search ใช้งานกับภาษาไทยได้
- Recommendation ทำงานครบ Flow
- Chatbot หลายเทิร์นทำงานได้
- แยก Answer/Not Found/Out of Scope/Small Talk ได้
- แสดง Citations ได้
- นำเข้า PDF 18 หลักสูตรได้สำเร็จ
- PostgreSQL และ Ollama ทำงานผ่าน Docker
- มี Backup/Restore scripts
- มี Automated Frontend tests
- มี AI Evaluation และผลก่อน–หลัง

## ตัวเลขปัจจุบัน

| ตัวชี้วัด | ค่า |
|---|---:|
| หลักสูตร | 18 |
| Chunks | 7,301 |
| Embedding ที่ไม่ซ้ำ | 7,292 |
| อักขระ PUA ที่แก้ | 23 codepoints |
| จุดที่สระ `ำ` ถูกแยกและซ่อม | 13,292 |
| ไฟล์ Ingest ล้มเหลว ก่อน → หลัง | 3 → 0 |
| Evaluation เริ่มต้น ก่อน → หลัง | 11/14 → 14/14 |
| Evaluation ชุดล่าสุด | 38/38 |
| เวลาตอบจากเอกสาร | ประมาณ 6–21 วินาที |
| ขนาด Database backup | ประมาณ 38 MB |

---

# ระยะที่ 23: งานที่ยังเหลือ

## งานด้านเอกสารและการนำเสนอ

- สร้าง `System_Overview.drawio`
- สร้าง `Use_Case.drawio`
- สร้าง `Database_ERD.drawio`
- สร้าง `Chat_Sequence.drawio`
- สร้าง `RAG_Flow.drawio`
- สร้าง `Deployment.drawio`
- ตรวจ Figma กับหน้าเว็บจริง
- จัดทำ Final Report และ Final Presentation

## งานด้านระบบ

- เพิ่ม Backend automated tests
- เพิ่ม Admin UI/Workflow
- เพิ่ม Refresh Token endpoint
- เพิ่ม Database migration tool
- เพิ่ม Object Storage สำหรับ PDF
- ปรับ Rate Limiter ให้รองรับหลาย Worker
- ทดสอบผู้ใช้พร้อมกัน

## งานด้านการประเมิน

- เก็บคำถามจากผู้ใช้จริง
- ทำ Usability Test
- เพิ่มคำถามที่กำกวมและคำถามต่อเนื่อง
- ให้ผู้เชี่ยวชาญหรืออาจารย์ช่วยตรวจความถูกต้องของคำตอบ

## งานด้าน Production Cloud

ทีมเลือกแผน Cloud เป้าหมาย:

- Vercel — Frontend
- Render — Backend
- Supabase — PostgreSQL, pgvector และ Storage
- Groq — Cloud LLM

ส่วนนี้ยังไม่เสร็จ เพราะต้อง

- เพิ่ม Groq Connector
- เลือก Cloud Embedding Provider
- สร้าง Embedding ด้วยโมเดลเดียวกันทั้งเอกสารและคำถาม
- ย้าย Schema และข้อมูลไป Supabase
- ตั้ง Production Secrets และ CORS
- ทดสอบ End-to-End ผ่านอินเทอร์เน็ตจริง

---

# สรุปพัฒนาการแบบสั้นสำหรับพูด

> เราเริ่มจากการวางโครงสร้างระบบแนะนำหลักสูตร โดยเลือก FastAPI, Next.js, PostgreSQL, pgvector และ Ollama จากนั้นสร้างฐานข้อมูล 9 ตาราง ระบบนำเข้า PDF, RAG, Recommendation และ Frontend เมื่อเริ่มรันกับข้อมูลจริงจึงพบปัญหาหลายระดับ ตั้งแต่ Schema สร้างไม่ครบ Authentication ใช้ไม่ได้ ข้อความภาษาไทยใน PDF เสีย ไปจนถึง Embedding Model เดิมไม่สามารถแยกภาษาไทยได้ ทีมจึงแก้กระบวนการทำความสะอาดข้อมูล เปลี่ยนโมเดลเป็น bge-m3 และสร้าง Embedding ใหม่กว่า 7,000 Chunks หลังจากนั้นเพิ่ม Chatbot หลายเทิร์น ระบบตรวจ Not Found และ Out of Scope รวมถึง Guardrails ลดการแต่งข้อมูล ผลประเมินชุดแรกพัฒนาจาก 11/14 เป็น 14/14 และชุดคำถามล่าสุดผ่าน 38/38 ปัจจุบันระบบ Local ใช้งานได้แล้ว และอยู่ระหว่างจัดทำ Diagram เพิ่มการทดสอบจากผู้ใช้จริง และเตรียมย้ายขึ้น Cloud

---

# โครงสไลด์ที่แนะนำจากประวัตินี้

1. ชื่อโครงการ
2. ปัญหาและที่มา
3. วัตถุประสงค์และขอบเขต
4. เทคโนโลยีและ Architecture
5. การออกแบบฐานข้อมูล
6. PDF Pipeline
7. Backend และ Frontend
8. ปัญหาเมื่อรันจริง
9. การแก้ข้อความภาษาไทย
10. การเปลี่ยน Embedding Model
11. Recommendation และ Chatbot
12. Guardrails ลด Hallucination
13. การทดสอบและผลก่อน–หลัง
14. สถานะปัจจุบัน
15. งานที่เหลือและ Cloud Plan
16. Demo
17. สรุป

หากเวลานำเสนอจำกัด ควรให้ความสำคัญกับปัญหาข้อมูลภาษาไทย การเปลี่ยน Embedding และผล Evaluation เพราะเป็นส่วนที่แสดงกระบวนการทดลองและการแก้ปัญหาจริงของโครงการได้ชัดเจนที่สุด
