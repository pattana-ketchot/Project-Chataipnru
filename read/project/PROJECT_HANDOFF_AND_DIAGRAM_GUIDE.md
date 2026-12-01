# Course Advisor System: สรุปงานสำหรับสมาชิกและคู่มือทำ Diagram

เอกสารนี้ใช้สำหรับอธิบายให้สมาชิกในทีมเข้าใจว่าโปรเจกต์ทำอะไร โค้ดที่มีอยู่ประกอบด้วยอะไร ส่วนใดพัฒนาแล้ว และต้องใช้ข้อมูลใดในการสร้าง Diagram ต่อไปนี้

1. `System_Overview.drawio`
2. `Use_Case.drawio`
3. `Database_ERD.drawio`
4. `Chat_Sequence.drawio`
5. `RAG_Flow.drawio`
6. `Deployment.drawio`

> ข้อสำคัญ: ระบบที่รันได้ในปัจจุบันใช้ PostgreSQL/pgvector และ Ollama บนเครื่อง Local ผ่าน Docker ส่วน Vercel, Render, Supabase และ Groq เป็นแผน Cloud เป้าหมายที่ทีมเลือก แต่ยังไม่ได้เปลี่ยนโค้ดให้รองรับครบทุกส่วน ห้ามวาด Cloud Deployment แล้วระบุว่าเสร็จแล้ว

---

## 1. โปรเจกต์นี้ทำอะไร

Course Advisor System คือเว็บไซต์ช่วยค้นหาและแนะนำหลักสูตรให้เหมาะกับผู้ใช้ โดยพิจารณาจาก

- ระดับการศึกษาและสาขาที่เรียน
- อาชีพหรือบทบาทปัจจุบัน
- เป้าหมายทางอาชีพ
- ทักษะและความสนใจ
- งบประมาณ รูปแบบการเรียน และเงื่อนไขอื่น
- คำถามเพิ่มเติมที่ผู้ใช้พิมพ์

ระบบนำข้อมูลจาก PDF หลักสูตรมาสร้างฐานความรู้ จากนั้นใช้ Vector Search ค้นหาเนื้อหาที่เกี่ยวข้อง และให้ LLM สร้างคำตอบหรือคำแนะนำโดยอ้างอิงข้อมูลที่ค้นพบ วิธีนี้เรียกว่า Retrieval-Augmented Generation หรือ RAG

### ผู้ใช้งานหลัก

1. **ผู้ใช้งานทั่วไป** — ดูหน้าเว็บไซต์และรายการหลักสูตร
2. **สมาชิก** — สมัคร เข้าสู่ระบบ กรอกแบบสอบถาม ขอคำแนะนำ และใช้ Chatbot
3. **ผู้ดูแลข้อมูล** — นำเข้า PDF หลักสูตรผ่านคำสั่ง Pipeline

### สิ่งที่ระบบยังไม่ทำ

- ไม่มีการสมัครเรียนหรือชำระเงิน
- ยังไม่มี Admin UI สำหรับ Upload PDF
- ยังไม่มี API สำหรับแก้ไขหรือลบ Requirement
- Backend ยังไม่มี Refresh Token endpoint แม้ Login จะสร้าง Refresh Token ให้
- Cloud Provider ยังเชื่อมต่อไม่ครบตามแผน

---

## 2. เทคโนโลยีที่ใช้

| ส่วน | เทคโนโลยี | หน้าที่ |
|---|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS | หน้าเว็บไซต์ แบบสอบถาม รายการหลักสูตร และ Chatbot |
| Backend | FastAPI, Pydantic, SQLAlchemy | API, Validation, Authentication และ Business Logic |
| Database | PostgreSQL | เก็บผู้ใช้ โปรไฟล์ หลักสูตร และบทสนทนา |
| Vector Search | pgvector | เก็บและเปรียบเทียบ Embedding |
| Local LLM | Ollama + Qwen 2.5 7B | สร้างคำแนะนำและคำตอบ |
| Embedding | `bge-m3` ขนาด 1,024 มิติ | แปลงข้อความเป็น Vector |
| PDF Pipeline | Python, PyMuPDF | Extract, Clean, Chunk และ Embed PDF |
| Local Runtime | Docker Compose | เปิด PostgreSQL/pgvector และ Ollama |
| Testing | Vitest, Testing Library, Evaluation CLI | ทดสอบ Frontend และคุณภาพ Chatbot |

### Cloud ที่วางแผนไว้

| ส่วน | Cloud เป้าหมาย | สถานะ |
|---|---|---|
| Frontend | Vercel | ยังต้อง Deploy และ Config Production URL |
| Backend | Render | มี Dockerfile แล้ว แต่ยังต้อง Deploy/ตรวจ Environment |
| Database | Supabase PostgreSQL + pgvector | ยังต้องสร้าง Project, Schema และย้ายข้อมูล |
| LLM | Groq API | ยังต้องเพิ่ม Groq Connector |
| PDF Storage | Supabase Storage | ยังต้องเชื่อมต่อ |

---

## 3. โครงสร้างไฟล์สำคัญ

```text
course-advisor-system/
├── frontend/                  # Next.js UI
│   ├── app/page.tsx           # หน้าหลัก Auth Survey Courses Recommend และ Chat
│   ├── lib/api.ts             # ฟังก์ชันเรียก FastAPI
│   ├── lib/types.ts           # TypeScript types ของข้อมูล API
│   └── test/                  # Unit และ Integration tests
│
├── backend/                   # FastAPI
│   ├── app/main.py            # สร้าง App, CORS, Routers และ /health
│   ├── app/api/routes/        # API endpoints
│   ├── app/services/          # RAG, Chat, Search และ LLM client
│   ├── app/models/            # SQLAlchemy models
│   ├── app/schemas/           # Pydantic request/response schemas
│   ├── app/core/              # Config และ JWT/password security
│   ├── app/db/                # Database connection/session
│   └── Dockerfile             # Image สำหรับ Backend
│
├── pipeline/                  # นำเข้าข้อมูล PDF
│   ├── extract_pdf.py         # ดึงข้อความและ metadata
│   ├── clean.py               # ทำความสะอาดข้อความ
│   ├── chunker.py             # แบ่งข้อความเป็นส่วนย่อย
│   ├── embed.py               # สร้าง embedding ให้แต่ละ chunk
│   ├── ingest.py              # นำเข้า PDF หนึ่งไฟล์
│   └── ingest_batch.py        # นำเข้าหลายไฟล์
│
├── llm/                       # การเชื่อมต่อและ Prompt
│   ├── connector.py           # Ollama connector
│   ├── prompts.py             # Prompt สำหรับ Recommend และ Chat
│   └── rag_pipeline.py        # ตรวจและแปลงผลลัพธ์ LLM
│
├── db/
│   ├── schema.sql             # Tables, indexes, triggers และ pgvector
│   └── 20-roles.sh            # สร้าง DB roles แบบจำกัดสิทธิ์
│
├── eval/
│   ├── questions.json         # ชุดคำถามประเมิน AI
│   ├── chat_eval.py           # โปรแกรมประเมิน /chat
│   ├── result_before.json     # ผลก่อนปรับระบบ
│   └── result_after.json      # ผลหลังปรับระบบ
│
├── docs/                      # เอกสารโครงการ
├── samples/titles.json        # ชื่อหลักสูตรสำหรับ Batch ingestion
├── docker-compose.yml         # PostgreSQL + Ollama สำหรับ Local
├── docker-compose.gpu.yml     # Config เพิ่มเติมเมื่อใช้ GPU
├── .env.example               # ตัวอย่าง Environment Variables
└── README.md                  # วิธีติดตั้งและรันระบบ
```

---

## 4. ฟีเจอร์และ API ที่พัฒนาแล้ว

| Method | Endpoint | ผู้ใช้ | หน้าที่ |
|---|---|---|---|
| `GET` | `/health` | ทุกคน | ตรวจว่า Backend ทำงาน |
| `POST` | `/auth/register` | ทุกคน | สมัครสมาชิก |
| `POST` | `/auth/login` | ทุกคน | Login และรับ JWT tokens |
| `GET` | `/users/me` | สมาชิก | อ่านข้อมูลบัญชีตัวเอง |
| `GET` | `/users/me/profile` | สมาชิก | อ่านโปรไฟล์/แบบสอบถาม |
| `PUT` | `/users/me/profile` | สมาชิก | เพิ่มหรือแก้โปรไฟล์ |
| `GET` | `/users/me/requirements` | สมาชิก | ดูเงื่อนไขของตัวเอง |
| `POST` | `/users/me/requirements` | สมาชิก | เพิ่มงบประมาณ/รูปแบบเรียน/เงื่อนไข |
| `GET` | `/courses` | ทุกคน | ดูรายการหลักสูตร |
| `GET` | `/courses/{course_id}` | ทุกคน | ดูหลักสูตรหนึ่งรายการ |
| `POST` | `/search` | สมาชิก | Semantic search จาก pgvector |
| `POST` | `/recommend` | สมาชิก | แนะนำและจัดอันดับหลักสูตรจาก Profile |
| `POST` | `/chat` | สมาชิก | สนทนาหลายเทิร์นเกี่ยวกับหลักสูตร |

### `/recommend` กับ `/chat` ต่างกันอย่างไร

- `/recommend` ใช้ Profile และ Requirements เพื่อคืนรายการหลักสูตรที่จัดอันดับ พร้อมคะแนนและเหตุผล
- `/chat` ใช้คำถามของผู้ใช้และ `session_id` เพื่อสนทนาต่อเนื่อง พร้อมคำตอบและ Citations

---

## 5. ฐานข้อมูลมีอะไรบ้าง

ฐานข้อมูลแบ่งเป็น 3 กลุ่มหลัก

### กลุ่มผู้ใช้งาน

| ตาราง | หน้าที่ |
|---|---|
| `users` | บัญชี อีเมล Password hash สถานะและสิทธิ์ Admin |
| `user_profiles` | การศึกษา อาชีพ เป้าหมาย ทักษะและความสนใจ |
| `user_requirements` | งบประมาณ รูปแบบเรียน เวลา หัวข้อ และ Priority |

### กลุ่มหลักสูตรและเอกสาร

| ตาราง | หน้าที่ |
|---|---|
| `courses` | ข้อมูลหลักสูตร เช่น ชื่อ สถาบัน ราคา ระยะเวลาและแท็ก |
| `course_documents` | ข้อมูลไฟล์ PDF, SHA-256 และสถานะการ Extract |
| `course_chunks` | ข้อความส่วนย่อย เลขหน้า และ Vector embedding 1,024 มิติ |

### กลุ่มบทสนทนาและผลแนะนำ

| ตาราง | หน้าที่ |
|---|---|
| `chat_sessions` | หนึ่งรอบบทสนทนาของผู้ใช้ |
| `chat_messages` | ข้อความ User/Assistant/System ในแต่ละ Session |
| `recommendations` | หลักสูตรที่แนะนำ คะแนน เหตุผล Model และ Chunk ที่อ้างอิง |

### ความสัมพันธ์สำคัญ

```text
users 1 ─── 0..1 user_profiles
users 1 ─── N user_requirements
users 1 ─── N chat_sessions
users 1 ─── N recommendations

courses 1 ─── N course_documents
courses 1 ─── N course_chunks
courses 1 ─── N recommendations

course_documents 1 ─── N course_chunks
chat_sessions 1 ─── N chat_messages
chat_sessions 1 ─── N recommendations (session_id เป็น nullable)
```

ทุก Primary Key ใช้ UUID และ Foreign Key ส่วนใหญ่ตั้ง `ON DELETE CASCADE` เพื่อไม่ทิ้งข้อมูลลูกกำพร้า ยกเว้น `recommendations.session_id` ใช้ `ON DELETE SET NULL`

---

## 6. การไหลของข้อมูลหลัก

### 6.1 สมัครและเข้าสู่ระบบ

```text
User → Frontend → POST /auth/register → Backend → users
User → Frontend → POST /auth/login → Backend → ตรวจ Password hash → JWT
Frontend → เก็บ Access Token → ส่ง Authorization: Bearer <token>
```

### 6.2 แบบสอบถามและคำแนะนำ

```text
User กรอกแบบสอบถาม
→ Frontend
→ PUT /users/me/profile
→ POST /users/me/requirements
→ Database
→ POST /recommend
→ รวม Profile + Requirements เป็น Query
→ Embedding
→ pgvector Search
→ Retrieved Chunks
→ LLM จัดอันดับและอธิบาย
→ บันทึก recommendations
→ Frontend แสดงผล
```

### 6.3 Chatbot

```text
User ส่งคำถามพร้อม session_id (ถ้ามี)
→ ตรวจ JWT และเจ้าของ Session
→ ตรวจ Small Talk
→ Expand Query
→ สร้าง Query Embedding
→ ค้น course_chunks
→ ตรวจ Relevance Threshold
→ ตรวจว่า Context ตอบได้หรือไม่
→ LLM สร้างคำตอบจาก Context
→ บันทึก chat_messages
→ คืน Reply + Status + Citations
```

สถานะคำตอบของ `/chat` มี 4 แบบ:

- `answered` — พบข้อมูลและตอบจากเอกสาร
- `not_found` — คำถามเกี่ยวกับหลักสูตร แต่เอกสารไม่มีคำตอบ
- `out_of_scope` — คำถามไม่เกี่ยวกับระบบ
- `small_talk` — คำทักทาย/ขอบคุณ ตอบทันทีโดยไม่เรียก LLM

### 6.4 นำเข้า PDF

```text
PDF
→ Extract text และ metadata
→ Clean text
→ Split เป็น Chunks
→ สร้าง Embedding ด้วย bge-m3
→ สร้าง/ค้น Course
→ บันทึก Course Document
→ บันทึก Chunks + Embeddings
→ เปลี่ยน extraction_status เป็น done
```

Pipeline ใช้ SHA-256 ป้องกันการนำเข้า PDF เดิมซ้ำ และใช้ Transaction เพื่อไม่ให้ข้อมูลค้างครึ่งทาง

---

## 7. งานที่ทำและทดสอบแล้ว

### ส่วนที่ทำแล้ว

- Next.js UI แบบ Responsive
- Register/Login ด้วย JWT และ bcrypt
- แบบสอบถาม Profile และ Requirements
- รายการและการค้นหาหลักสูตร
- Recommendation จาก Profile + RAG
- Multi-turn Chat พร้อม Session และ Citations
- PDF extraction/clean/chunk/embed pipeline
- PostgreSQL schema, pgvector index, triggers และ least-privilege roles
- Docker Compose สำหรับ PostgreSQL และ Ollama
- Frontend Unit/Integration tests
- AI Evaluation script และชุดคำถาม
- README, Technical Document, User Manual และ Requirement Document

### ผลทดสอบล่าสุดที่มี

| การทดสอบ | ผล |
|---|---|
| Frontend Unit/Integration | 3/3 ผ่าน |
| Next.js production build | ผ่าน |
| Python compile/runtime smoke test | ผ่าน |
| Docker PostgreSQL/Ollama health | ผ่าน |
| AI: ตอบได้จากเอกสาร | 5/5 |
| AI: เอกสารไม่มีคำตอบ | 2/5 |
| AI: คำถามนอกขอบเขต | 4/4 |
| AI Evaluation รวม | 11/14 |
| Hallucination ที่ตรวจพบ | 0 |

ปัญหาที่ยังพบคือคำถามบางข้อที่เกี่ยวกับหลักสูตรแต่ไม่มีข้อมูล ถูกจัดเป็น `out_of_scope` แทน `not_found` จึงต้องปรับ Classification/Threshold ต่อ

---

# 8. คู่มือสร้าง Diagram

## 8.1 `System_Overview.drawio`

### จุดประสงค์

อธิบายภาพรวมทั้งระบบในภาพเดียวว่าใครใช้งาน ระบบประกอบด้วยอะไร และแต่ละส่วนเชื่อมกันอย่างไร

### กล่องที่ต้องมี

1. **Actors**
   - User
   - Admin/Data Operator
2. **Frontend**
   - Next.js Web Application
3. **Backend**
   - FastAPI REST API
   - Auth/Profile/Course/Search/Recommend/Chat
4. **Database**
   - PostgreSQL
   - pgvector
5. **AI Services**
   - Embedding Model: bge-m3
   - Chat Model: Qwen 2.5 7B ผ่าน Ollama
6. **Data Pipeline**
   - PDF Extract/Clean/Chunk/Embed

### ลูกศรที่ต้องวาด

```text
User → Next.js: ใช้งานผ่าน Browser
Next.js → FastAPI: HTTPS/JSON + JWT
FastAPI → PostgreSQL: SQLAlchemy/psycopg
FastAPI → Ollama: Embed และ Chat
Pipeline → PDF: อ่านข้อมูล
Pipeline → Ollama: สร้าง Embeddings
Pipeline → PostgreSQL/pgvector: บันทึก Courses/Documents/Chunks
```

### คำแนะนำการวาด

- แบ่ง Layer เป็น Client, Application, Data และ AI
- ใส่กรอบเส้นประ `Current Local Environment`
- หากต้องการแสดง Cloud ให้ทำกล่องเล็กด้านข้างชื่อ `Target Cloud Architecture` และติดป้าย `Planned`

---

## 8.2 `Use_Case.drawio`

### Actors

- Visitor
- Member
- Admin/Data Operator
- AI Service เป็น Secondary Actor

### Use Cases ของ Visitor

- ดูหน้าเว็บไซต์
- ดูรายการหลักสูตร
- ดูรายละเอียดหลักสูตร
- สมัครสมาชิก
- เข้าสู่ระบบ

### Use Cases ของ Member

- ดู/แก้ไข Profile
- กรอกแบบสอบถาม
- เพิ่ม Requirements
- ค้นหาหลักสูตรแบบ Semantic
- ขอคำแนะนำหลักสูตร
- สนทนากับ Chatbot
- สนทนาต่อจาก Session เดิม
- ดูเหตุผล คะแนนและ Citations
- ออกจากระบบ

### Use Cases ของ Admin/Data Operator

- เตรียม PDF หลักสูตร
- นำเข้า PDF ผ่าน CLI
- นำเข้าหลาย PDF แบบ Batch
- ตรวจสถานะ Extraction

### Include/Extend ที่แนะนำ

```text
ขอคำแนะนำ <<include>> ตรวจสอบตัวตน
ขอคำแนะนำ <<include>> Vector Search
ขอคำแนะนำ <<include>> สร้างคำตอบด้วย LLM

สนทนากับ Chatbot <<include>> ตรวจสอบตัวตน
สนทนากับ Chatbot <<include>> Vector Search
สนทนากับ Chatbot <<extend>> ตอบ Small Talk
สนทนากับ Chatbot <<extend>> ปฏิเสธคำถามนอกขอบเขต

นำเข้า PDF <<include>> Extract
นำเข้า PDF <<include>> Clean
นำเข้า PDF <<include>> Chunk
นำเข้า PDF <<include>> Embed
```

> อย่าวาด Upload PDF ผ่านหน้าเว็บ เพราะระบบปัจจุบันมีเฉพาะ CLI

---

## 8.3 `Database_ERD.drawio`

### Entities ที่ต้องมี

1. `users`
2. `user_profiles`
3. `user_requirements`
4. `courses`
5. `course_documents`
6. `course_chunks`
7. `chat_sessions`
8. `chat_messages`
9. `recommendations`

### Fields สำคัญที่ควรแสดง

```text
users
- PK id: UUID
- email: CITEXT, UNIQUE
- password_hash
- full_name
- is_active
- is_admin

user_profiles
- PK/FK user_id → users.id
- education_level
- field_of_study
- current_role
- career_goal
- skills: JSONB
- interests: JSONB

user_requirements
- PK id
- FK user_id → users.id
- req_type
- req_value
- priority: 1..5

courses
- PK id
- code: UNIQUE
- title
- provider
- mode
- duration_weeks
- price
- tags: JSONB

course_documents
- PK id
- FK course_id → courses.id
- original_filename
- file_sha256
- storage_path
- extraction_status
- FK uploaded_by → users.id, nullable

course_chunks
- PK id
- FK course_id → courses.id
- FK document_id → course_documents.id
- chunk_index
- page_number
- content
- embedding: VECTOR(1024)

chat_sessions
- PK id
- FK user_id → users.id
- started_at
- ended_at

chat_messages
- PK id
- FK session_id → chat_sessions.id
- role
- content
- created_at

recommendations
- PK id
- FK user_id → users.id
- FK course_id → courses.id
- FK session_id → chat_sessions.id, nullable
- score
- rationale
- retrieved_chunk_ids: UUID[]
- model_used
```

### Cardinality

ใช้ความสัมพันธ์ตามหัวข้อ 5 ของเอกสารนี้ และเพิ่ม

```text
users 1 ─── N course_documents ผ่าน uploaded_by (Optional)
```

---

## 8.4 `Chat_Sequence.drawio`

### Lifelines

1. User
2. Next.js Frontend
3. FastAPI `/chat`
4. Auth Dependency
5. Chat Service
6. Ollama Embedding
7. PostgreSQL/pgvector
8. Ollama Chat Model

### Main Flow

```text
User → Frontend: พิมพ์คำถาม
Frontend → FastAPI: POST /chat {message, session_id} + Bearer Token
FastAPI → Auth: ตรวจ JWT และโหลด User
Auth → PostgreSQL: SELECT user
FastAPI → Chat Service: answer_question(...)
Chat Service → PostgreSQL: โหลด/สร้าง chat_session และ history
Chat Service → Ollama Embedding: embed(expand_query(message))
Chat Service → pgvector: similarity search course_chunks
pgvector → Chat Service: top chunks + scores
Chat Service → Ollama Chat Model: grounding check
Chat Service → Ollama Chat Model: context + history + question
Ollama → Chat Service: reply
Chat Service → PostgreSQL: INSERT user/assistant messages
Chat Service → FastAPI: ChatReply
FastAPI → Frontend: session_id, reply, status, citations
Frontend → User: แสดงคำตอบ
```

### Alternative Fragments

วาดกรอบ `alt` อย่างน้อย 4 กรณี

1. `small_talk` — ตอบข้อความสำเร็จรูป ไม่ Embed/ค้น/เรียก LLM
2. `out_of_scope` — คะแนนต่ำกว่า 0.58 ตอบปฏิเสธ
3. `not_found` — คะแนนผ่าน แต่ Grounding Check บอกว่า Context ตอบไม่ได้
4. `answered` — สร้างคำตอบพร้อม Citations

เพิ่มกรณี `session_id มีค่า` ให้โหลด History และอาจ Condense คำถามก่อนค้นซ้ำ

---

## 8.5 `RAG_Flow.drawio`

ควรแบ่งภาพเป็นสองฝั่ง

### A. Offline Ingestion Flow

```text
Course PDF
→ Validate/Extract text และ page number
→ Clean text
→ Chunk document
→ bge-m3 Embedding
→ Course + Course Document + Course Chunks
→ PostgreSQL/pgvector
```

ระบุข้อมูลที่เก็บต่อ Chunk:

- Course ID
- Document ID
- Chunk index
- Page number
- Content
- Token count
- Vector 1,024 dimensions

### B. Online Retrieval and Generation Flow

```text
User Profile + Requirements + Question
→ Build Query Text / Query Expansion
→ Query Embedding ด้วย bge-m3
→ Cosine Similarity Search ใน pgvector
→ Top-K Course Chunks
→ Prompt Builder
→ Qwen 2.5 7B
→ Validate LLM Output
→ Answer/Recommendations + Citations
→ Save Chat/Recommendation Log
```

### Guardrails ที่ควรใส่ในภาพ

- JWT Authentication
- Rate Limiting
- Relevance Threshold
- Grounding Check
- Prompt Injection Protection
- UUID/Schema Validation ของผล LLM
- Citation/Traceability กลับไปยัง Chunk

---

## 8.6 `Deployment.drawio`

ควรสร้างเป็น 2 หน้าในไฟล์เดียว เพื่อแยกของที่มีอยู่จริงกับเป้าหมาย

### Page 1: Current Local Deployment

```text
Developer Browser
  │ http://localhost:3000
  ▼
Next.js Development Server
  │ http://localhost:8000 + JWT
  ▼
FastAPI/Uvicorn
  ├── PostgreSQL + pgvector Docker :5432
  └── Ollama Docker :11434
        ├── qwen2.5:7b
        └── bge-m3

Pipeline CLI
  ├── อ่าน PDF จาก Local Disk
  ├── เรียก Ollama Embedding
  └── เขียน PostgreSQL ด้วย advisor_ingest role
```

ระบุว่า Port 5432 และ 11434 bind กับ `127.0.0.1` เท่านั้น

### Page 2: Target Cloud Deployment (Planned)

```text
User Browser
  │ HTTPS
  ▼
Vercel — Next.js Frontend
  │ HTTPS/JSON + JWT
  ▼
Render — FastAPI Backend
  ├── Supabase — PostgreSQL + pgvector
  ├── Groq API — Chat LLM
  ├── Cloud Embedding Provider — ยังต้องเลือก/พัฒนา
  └── Supabase Storage — Course PDFs

GitHub
  ├── Push → Vercel Deploy
  └── Push → Render Deploy
```

### Security Boundary ที่ควรวาด

- Browser เห็นเฉพาะ `NEXT_PUBLIC_API_URL`
- API keys และ Database URL อยู่ใน Render Secrets
- Frontend ห้ามมี Groq key หรือ Supabase service-role key
- การเชื่อมต่อภายนอกใช้ HTTPS
- Supabase ใช้ TLS และจำกัดสิทธิ์ Database role

### ป้ายสถานะ

- Current Local: `Implemented and tested`
- Target Cloud: `Planned / In progress`
- Cloud Embedding: `Pending decision`

---

## 9. รูปแบบและการส่งไฟล์ Diagram

แต่ละ Diagram ให้เก็บสองรูปแบบ

```text
System_Overview.drawio
System_Overview.png
```

ข้อกำหนดร่วม:

- ใช้ชื่อเทคโนโลยีและ endpoint ตามเอกสารนี้
- ใช้สีเดียวกันสำหรับ Layer ประเภทเดียวกัน
- ใส่ Legend อธิบายสีและเส้น
- ลูกศรต้องมีคำอธิบาย เช่น `HTTPS/JSON`, `SQL`, `Embedding API`
- ไม่ใส่ API key, Password หรือ Database URL จริง
- ระบุ `Current` และ `Planned` ให้ชัด
- Export เป็น PNG ความละเอียดสูงหรือ PDF
- ให้สมาชิกอีกคนตรวจความถูกต้องก่อนนำไปใส่รายงาน

## 10. การแบ่ง Diagram ให้สมาชิก

| Diagram | ผู้ที่เหมาะจะรับผิดชอบ | ผู้ช่วยตรวจ |
|---|---|---|
| System Overview | Full-Stack/PM | DevOps + AI |
| Use Case | UX/UI + Coordinator | Full-Stack |
| Database ERD | Full-Stack | AI/Backend |
| Chat Sequence | AI/LLM | Full-Stack |
| RAG Flow | AI/LLM | Full-Stack |
| Deployment | DevOps | Full-Stack |

ทุกคนควรอ่านหัวข้อที่เกี่ยวข้องในเอกสารนี้ก่อนวาด และนำ Diagram กลับมาตรวจร่วมกันเพื่อให้ชื่อ Component, Database และ Flow ตรงกับโค้ดจริง
