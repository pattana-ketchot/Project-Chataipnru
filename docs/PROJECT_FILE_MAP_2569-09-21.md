# แผนที่ไฟล์โปรเจกต์สำหรับใช้เตรียมพรี

วันที่ตรวจ: 21 กันยายน 2569

> **แก้ไขหลังตรวจซ้ำ 21 ก.ย.:** แผนที่นี้อธิบาย checkout local เก่า ไม่ใช่ไฟล์ production ทั้งหมด รอบแรกตกหล่นเนื้อหา read/project ซึ่งมีเอกสารใหม่กว่า ตรวจ runtime จริงแล้ว structured metadata mode on และมี published live views ใช้งานอยู่ ใช้โพยนำเสนอฉบับแก้ไขเป็นหลัก


สำรวจไฟล์โค้ด เอกสาร การตั้งค่า และข้อมูลผลทดสอบใน 8 โฟลเดอร์หลัก 180 ไฟล์ด้านล่าง โดยอ่านไฟล์ข้อความเพื่อจำแนกหน้าที่ และอ่านเส้นทางทำงานหลักอย่างละเอียด รายการนี้ไม่ใช่ code audit ทุกบรรทัดหรือการยืนยันข้อเท็จจริงในเอกสาร PDF ทุกหน้า

ไม่เปิดเผย `.env`, รหัสผ่าน, API key; ไม่รวม dependency/build/cache/backup ชั่วคราว และ package-lock ในตารางหน้าที่ ไฟล์ PDF/ภาพต้นฉบับนับแยกในท้ายเอกสาร

ไฟล์สำคัญที่ควรเปิดตอนพรีคือ db/schema.sql, เอกสารต้นฉบับหนึ่งเล่ม และข้อมูลสามตาราง; เปิดโค้ด chat.py / program_match.py เฉพาะเมื่ออาจารย์ถามวิธีทำ

## ไฟล์ระดับบน

| ไฟล์ | หน้าที่ |
|---|---|
| README.md | ภาพรวมและวิธีเริ่มต้นเดิม; บางค่าล้าสมัย ต้องเทียบโค้ดและการตั้งค่าปัจจุบัน |
| docker-compose.yml | บริการสภาพแวดล้อมพัฒนา |
| docker-compose.prod.yml | บริการ production และพื้นที่เก็บข้อมูลแบบ volume |
| docker-compose.gpu.yml | ตัวเลือกบริการสำหรับเครื่องที่มี GPU |
| Caddyfile | เส้นทางเว็บทีมและ API; production เสิร์ฟเว็บจาก /srv/web |

## backend/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `backend/app/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/api/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/api/deps.py` | Shared FastAPI dependencies: DB session, current-user auth, simple rate limiter. |
| `backend/app/api/routes/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/api/routes/auth.py` | โค้ด TokenPair, LoginRequest, register, login |
| `backend/app/api/routes/chat.py` | POST /chat — ถาม-ตอบหลายเทิร์นเกี่ยวกับหลักสูตร |
| `backend/app/api/routes/compare.py` | POST /compare — ตารางเปรียบเทียบหลักสูตร 2-4 สาขา |
| `backend/app/api/routes/courses.py` | โค้ด list_courses, get_course |
| `backend/app/api/routes/match.py` | POST /match — จับคู่นักเรียนกับสาขาที่เหมาะสมจากคำตอบแบบสอบถาม |
| `backend/app/api/routes/recommend.py` | POST /recommend — end-to-end RAG: profile+requirements -> vector search -> |
| `backend/app/api/routes/search.py` | GET/POST /search — item 2 ของ requirement: "ดึงข้อมูลจาก Vector Database" |
| `backend/app/api/routes/users.py` | โค้ด get_me, upsert_my_profile, get_my_profile, add_requirement, list_requirements |
| `backend/app/api/routes/web_compat.py` | เชื่อม API กับรูปแบบข้อมูลหน้าเว็บทีม เช่น chat-web และ recommend-major |
| `backend/app/core/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/core/config.py` | อ่านค่าตั้งระบบจาก environment; ค่าเริ่มต้นไม่ใช่หลักฐานค่าบน production |
| `backend/app/core/security.py` | การจัดการรหัสผ่านและ token สำหรับบัญชีผู้ใช้ |
| `backend/app/data/program_about.json` | ข้อความสรุปเกี่ยวกับหลักสูตรสำหรับนำไปใช้ในระบบ |
| `backend/app/data/program_facts.json` | ข้อมูลสรุปหลักสูตรเดิมแบบคงที่ ต้องระวังค่าต่างกันตามปี |
| `backend/app/data/program_names_en.json` | ข้อมูลจับคู่ชื่อหลักสูตรภาษาอังกฤษ |
| `backend/app/data/programs_offered.json` | รายการชื่อหลักสูตรปัจจุบันและชื่อที่ไม่อยู่ในรายการ |
| `backend/app/data/tuition.json` | ตารางค่าเทอมจากประกาศ; ไม่ใช่ข้อมูลจาก มคอ.2 |
| `backend/app/db/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/db/session.py` | การเชื่อมต่อ PostgreSQL และ SQLAlchemy session |
| `backend/app/main.py` | จุดเริ่ม FastAPI รวม routes และตรวจมิติ embedding ตอนเริ่มระบบ |
| `backend/app/models/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/models/chat.py` | โค้ด ChatSession, ChatMessage, Recommendation |
| `backend/app/models/course.py` | โค้ด Course, CourseDocument, CourseChunk |
| `backend/app/models/user.py` | โค้ด User, UserProfile, UserRequirement |
| `backend/app/schemas/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/schemas/chat.py` | โค้ด ChatRequest, ChatCitation, ChatReply, ChatSessionSummary, ChatSessionList |
| `backend/app/schemas/compare.py` | รูปแบบข้อมูลของ /compare — ตารางเปรียบเทียบหลักสูตร 2-4 สาขา |
| `backend/app/schemas/course.py` | โค้ด CourseOut, SearchQuery, SearchResultChunk, RecommendRequest, RecommendedCourse |
| `backend/app/schemas/match.py` | รูปแบบข้อมูลของ /match — จับคู่นักเรียนกับสาขาจากคำตอบแบบสอบถาม |
| `backend/app/schemas/user.py` | โค้ด UserCreate, UserOut, UserProfileUpsert, UserProfileOut, RequirementCreate |
| `backend/app/services/__init__.py` | ประกาศแพ็กเกจ Python |
| `backend/app/services/answer_cache.py` | เก็บและใช้คำตอบเดิมตามรุ่นคลังและตรรกะ |
| `backend/app/services/chat.py` | ควบคุมแชต บริบท การเลือกเส้นทาง ค้นหลักฐาน และสร้างคำตอบ |
| `backend/app/services/chat_history.py` | ประวัติการสนทนา — อ่านบทสนทนาเก่าของผู้ใช้กลับมาแสดงในแถบข้าง |
| `backend/app/services/course_scope.py` | ระบุหลักสูตร/ฉบับปีจากคำถามและบริบท |
| `backend/app/services/llm_client.py` | เลือก connector และเงื่อนไขการใช้โมเดลสำรอง |
| `backend/app/services/offered.py` | กรองตามรายการหลักสูตรที่เสนอให้ผู้สนใจเรียน |
| `backend/app/services/program_compare.py` | เปรียบเทียบหลักสูตร 2-4 สาขาแบบอ้างอิงเอกสาร (/compare) |
| `backend/app/services/program_list.py` | ตอบคำถาม "คณะเปิดสอนสาขาอะไรบ้าง" จากรายการหลักสูตรในฐานข้อมูลโดยตรง |
| `backend/app/services/program_match.py` | คำนวณคะแนนและจัดอันดับสาขา พร้อมสร้างเหตุผลจากหลักฐาน |
| `backend/app/services/program_names.py` | ชื่อภาษาอังกฤษของหลักสูตร — กำหนดไว้ตายตัว ไม่ให้โมเดลหยิบเอง |
| `backend/app/services/query_expansion.py` | ขยายคำเรียกสั้นและคำอังกฤษเพื่อช่วยค้นชื่อหลักสูตร |
| `backend/app/services/rag.py` | RAG orchestration สำหรับ /recommend: |
| `backend/app/services/small_talk.py` | ตอบคำทักทาย/ขอบคุณ/คำถามว่าเป็นใคร ก่อนเข้าสู่ขั้นตอนค้นเอกสาร |
| `backend/app/services/tuition.py` | ตอบค่าเทอมจากประกาศและจัดการคำถามหนึ่ง/หลายสาขา |
| `backend/app/services/vector_search.py` | ค้นข้อความตามระยะ cosine ของ embedding |
| `backend/app/services/web_compat.py` | แปลงข้อมูลสำหรับหน้าเว็บทีม |
| `backend/Dockerfile` | คำสั่งสร้าง container image |
| `backend/requirements.txt` | รายการ dependency Python |

## frontend/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `frontend/.vitest-cache/vitest/results.json` | ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า |
| `frontend/app/api/[...path]/route.ts` | API proxy ของ Next.js |
| `frontend/app/compare/page.tsx` | หน้าเปรียบเทียบหลักสูตร |
| `frontend/app/globals.css` | รูปแบบการแสดงผลหน้าเว็บ |
| `frontend/app/layout.tsx` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/app/match/page.tsx` | หน้าแบบจับคู่สาขาจากความสนใจ |
| `frontend/app/page.tsx` | หน้าแอป Next.js ใน repo มีหน้าแรก บัญชี แบบสอบถาม ผลแนะนำ หลักสูตรและแชต |
| `frontend/components/logo.tsx` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/components/site-nav.tsx` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/Dockerfile` | คำสั่งสร้าง container image |
| `frontend/lib/api.ts` | ตัวเรียก backend API ของ frontend ใน repo |
| `frontend/lib/programs.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/lib/types.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/next-env.d.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/next.config.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/package.json` | รายการ framework และคำสั่ง dev/build/test ของ frontend ใน repo |
| `frontend/postcss.config.mjs` | ไฟล์ประกอบการทำงานและการตั้งค่า |
| `frontend/tailwind.config.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |
| `frontend/test/api.test.ts` | ชุดทดสอบ frontend |
| `frontend/test/app.integration.test.tsx` | ชุดทดสอบ frontend |
| `frontend/test/programs.test.ts` | ชุดทดสอบ frontend |
| `frontend/test/setup.ts` | ชุดทดสอบ frontend |
| `frontend/tsconfig.json` | ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า |
| `frontend/vitest.config.ts` | โค้ด frontend / type / component ตามตำแหน่งไฟล์ |

## pipeline/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `pipeline/__init__.py` | ประกาศแพ็กเกจ Python |
| `pipeline/chunker.py` | แบ่งข้อความเป็น chunks พร้อมเลขหน้า |
| `pipeline/clean.py` | ทำความสะอาดข้อความก่อนแบ่งและสร้างเวกเตอร์ |
| `pipeline/embed.py` | สร้าง embedding ให้ข้อความ |
| `pipeline/extract_pdf.py` | อ่านไฟล์ PDF และสกัดข้อความรายหน้า |
| `pipeline/ingest.py` | นำเอกสาร ข้อความและเวกเตอร์เข้าฐานข้อมูล |
| `pipeline/ingest_batch.py` | นำเข้าชุดเอกสารหลายไฟล์ |
| `pipeline/mko/__init__.py` | สกัดข้อมูลเชิงโครงสร้างจากเอกสาร มคอ. — Phase 1 ของ docs/MKO_STRUCTURED_DATA_DESIGN.md |
| `pipeline/mko/decide.py` | ตัดสินสถานะของค่าที่สกัดได้ — ค่าที่ไม่มั่นใจเป็น needs_review และค่าที่หาไม่เจอเป็น not_found เสมอ ไม่มีการเดา |
| `pipeline/mko/doc.py` | ข้อความทั้งเล่มที่ต่อจากข้อความรายหน้า พร้อมตำแหน่งหน้าของทุกช่วง |
| `pipeline/mko/extract.py` | สกัดข้อมูลพื้นฐานของหลักสูตรจากเอกสารหนึ่งไฟล์ (Phase 1) — ไม่แตะฐานข้อมูล |
| `pipeline/mko/fields.py` | ตัวสกัดค่าจากเอกสาร มคอ. — หาตำแหน่งตามหัวข้อของรูปแบบเอกสาร แล้วตัดค่าจากข้อความต้นฉบับ |
| `pipeline/mko/gold.py` | เทียบผลการสกัดล่าสุดในฐานข้อมูล local กับชุดค่าที่ตรวจด้วยมือ (eval/mko_gold.json) |
| `pipeline/mko/normalize.py` | ทำข้อความให้เทียบหัวข้อได้ โดยยังชี้กลับไปยังตำแหน่งในข้อความต้นฉบับได้เสมอ |
| `pipeline/mko/report.py` | รายงานผลการสกัดข้อมูล มคอ. Phase 1 จากฐานข้อมูล local |
| `pipeline/mko/run.py` | สกัดข้อมูลพื้นฐานจากเอกสาร มคอ. แล้วเก็บลงฐานข้อมูล local (Phase 1) |
| `pipeline/mko/templates.py` | ตรวจรูปแบบของเอกสาร มคอ. และแบ่งหมวด / ส่วนหน้า / ภาคผนวก |
| `pipeline/mko/toc.py` | แยกหน้าสารบัญออกจากหน้าเนื้อหา |
| `pipeline/ocr.py` | ถอดข้อความหน้าสแกนเพื่อเตรียมข้อมูล OCR |
| `pipeline/pages.py` | เตรียมข้อความรายหน้าสำหรับการสกัดข้อมูล มคอ. |
| `pipeline/requirements.txt` | รายการ dependency Python |

## llm/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `llm/__init__.py` | ประกาศแพ็กเกจ Python |
| `llm/connector.py` | ตัวเชื่อม Ollama สำหรับ embedding และโมเดลภาษา |
| `llm/gemini.py` | ตัวเรียก Gemini และลำดับโมเดลสำรอง |
| `llm/prompts.py` | คำสั่งให้โมเดลตีความ ตรวจหลักฐาน และตอบตามข้อมูล |
| `llm/rag_pipeline.py` | ส่วนประกอบการทำ RAG สำหรับเส้นทางที่เรียกใช้ |

## db/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `db/20-roles.sh` | สร้างและกำหนดสิทธิ์บทบาทฐานข้อมูลจาก environment |
| `db/migrations/001_mko_structured.sql` | schema mko สำหรับข้อมูลสกัดพร้อมหลักฐาน แยกจาก public |
| `db/schema.sql` | โครงสร้างตาราง public และดัชนี pgvector ของระบบเดิม |

## scripts/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `scripts/backup_db.sh` | สำรองฐานข้อมูล |
| `scripts/mko_local_db.sh` | เตรียมฐานข้อมูล local ของ Phase 1; เป็นสคริปต์เปลี่ยนระบบ ไม่ต้องรันเพื่อพรี |
| `scripts/restore_db.sh` | คืนฐานข้อมูลจากสำรอง ไม่ต้องใช้ระหว่างพรี |
| `scripts/set_llm_provider.sh` | เปลี่ยนผู้ให้บริการโมเดลตามการตั้งค่า |
| `scripts/setup_server.sh` | เตรียมสภาพแวดล้อมเซิร์ฟเวอร์ |

## docs/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `docs/AI_CHANGES_RECHECK.md` | เอกสาร: รายงานตรวจซ้ำ: ระบบแก้อะไรไปแล้วบ้าง |
| `docs/AI_METHODS.md` | รายละเอียดวิธี AI การทดลองและเหตุผลการปรับระบบ; ตรวจวันของแต่ละผล |
| `docs/AI_TEST_PROMPTS.md` | เอกสาร: ชุดคำถามสำหรับทดสอบ SCI Advisor ด้วยตนเอง |
| `docs/AI_TEST_REVIEW.md` | เอกสาร: ผลตรวจ AI รอบ 9 กันยายน 2569 — ยังไม่ครบชุด |
| `docs/ALL_PROGRAMS_TEST_HANDOFF.md` | เอกสาร: ชุดตรวจทุกสาขาส่งต่อให้ Claude |
| `docs/API_FOR_FRONTEND.md` | เอกสาร: คู่มือเรียกใช้ API สำหรับคนทำหน้าเว็บ |
| `docs/DEPLOY_ORACLE_CLOUD.md` | เอกสาร: คู่มือนำระบบขึ้น Oracle Cloud |
| `docs/IMPLEMENTATION_AND_EVALUATION.md` | เอกสาร: การพัฒนา ปัญหาที่พบ และผลการประเมิน — Course Advisor System |
| `docs/MKO_PHASE1_EXTRACTION_REPORT.md` | เอกสาร: รายงานผลการสกัดข้อมูล มคอ. — Phase 1 |
| `docs/MKO_PHASE1_FINAL_REPORT.md` | ผล Phase 1 วันที่ 15 ก.ย.; แยกงาน local ออกจาก production |
| `docs/MKO_STRUCTURED_DATA_DESIGN.md` | เอกสาร: ออกแบบระบบข้อมูลหลักสูตร มคอ. แบบ Hybrid (Structured Database + RAG) |
| `docs/NEXT_STEPS.md` | เอกสาร: งานที่ต้องทำต่อ |
| `docs/PRE_PRESENTATION_TEST_CHECKLIST.md` | เอกสาร: Checklist ก่อนนำเสนอ 14 กันยายน 2569 |
| `docs/PRESENTATION_BRIEF_2569-09-14.md` | ข้อมูลเตรียมพรีรุ่น 14 ก.ย.; ไม่ใช่สถานะสดวันที่ 21 ก.ย. |
| `docs/PRESENTATION_DATABASE_READONLY.sql` | SELECT ข้อมูลหลักสูตรเพื่อเดโม; สร้างไว้แต่ไม่ได้รันบนเซิร์ฟเวอร์ |
| `docs/PRESENTATION_GUIDE_2569-09-21.md` | โพยพรีฉบับนี้: ลำดับ บทพูด ฐานข้อมูล ผลทดสอบและคำถามอาจารย์ |
| `docs/PRESENTATION_PROGRESS_SUMMARY.md` | เอกสาร: สรุปความคืบหน้าโครงการ Course Advisor System สำหรับการนำเสนอ |
| `docs/PROGRESS_2026-08-17.md` | เอกสาร: บันทึกความคืบหน้า — 16-17 สิงหาคม 2569 |
| `docs/PROJECT_DEVELOPMENT_HISTORY.md` | เอกสาร: ประวัติการพัฒนา Course Advisor System ตั้งแต่เริ่มต้นจนถึงปัจจุบัน |
| `docs/PROJECT_DRIVE_STRUCTURE.md` | เอกสาร: โครงสร้างจัดเก็บเอกสารโครงการ Course Advisor |
| `docs/PROJECT_HANDOFF_AND_DIAGRAM_GUIDE.md` | เอกสาร: Course Advisor System: สรุปงานสำหรับสมาชิกและคู่มือทำ Diagram |
| `docs/PROJECT_PROGRESS_SUMMARY.md` | เอกสาร: สรุปความคืบหน้าโครงการ Course Advisor System |
| `docs/REQUIREMENTS.md` | เอกสาร: Requirement Document — Course Advisor System |
| `docs/TECHNICAL_DOCUMENT.md` | เอกสาร: Technical Document — Course Advisor System |
| `docs/update.md` | เอกสาร: 1. ข้อมูลโครงสร้างหลักสูตรและรายวิชา |
| `docs/USER_MANUAL.md` | เอกสาร: คู่มือผู้ใช้ Course Compass |

## eval/

| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |
|---|---|
| `eval/all_programs_handoff_check.py` | Offline handoff audit: all offered programmes, not only existing tuition rows. |
| `eval/all_programs_handoff_results.json` | ผลออฟไลน์ทุกสาขาล่าสุดในไฟล์ 14 ก.ย. 252/252; ไม่ใช่ผลโมเดลจริง |
| `eval/behaviour_change_recheck.txt` | บันทึกผล/ข้อมูลข้อความ เก็บเป็นหลักฐานประกอบ |
| `eval/behaviour_check.py` | ชุดตรวจพฤติกรรม — รันก่อนบอกว่างานเสร็จทุกครั้ง |
| `eval/behaviour_v12.txt` | บันทึกผล/ข้อมูลข้อความ เก็บเป็นหลักฐานประกอบ |
| `eval/change_recheck_live.json` | ข้อมูล JSON แบบรายการ 3 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/chat_eval.py` | ประเมินคุณภาพ /chat ด้วยชุดคำถามใน eval/questions.json |
| `eval/conversation_context_check.py` | ตรวจว่าคำอ้างอิงอย่าง "สาขานี้" "หลักสูตรนี้" ชี้ไปที่สาขาที่บทสนทนากำลังคุยอยู่ |
| `eval/eval_final_observed.txt` | บันทึกผล/ข้อมูลข้อความ เก็บเป็นหลักฐานประกอบ |
| `eval/eval_runner_check.py` | โค้ด EvaluationChecks |
| `eval/gemini_quota_check.py` | ตรวจว่าตัวเชื่อม Gemini รับมือกับ 429 สองชนิดต่างกันจริง |
| `eval/match_cases.json` | ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า |
| `eval/match_eval.py` | วัดความแม่นของการจับคู่สาขา (/match) |
| `eval/match_query_check.py` | Regression checks; run with backend dependencies and PYTHONPATH=backend. |
| `eval/match_result.json` | ข้อมูล JSON แบบรายการ 26 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/match_result_23.json` | ข้อมูล JSON แบบรายการ 26 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/match_result_offered.json` | ข้อมูล JSON แบบรายการ 26 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/mko_extraction_check.py` | ตรวจการสกัดข้อมูล มคอ. Phase 1 (docs/MKO_STRUCTURED_DATA_DESIGN.md) |
| `eval/mko_gold.json` | ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า |
| `eval/multi_program_scope_check.py` | ตรวจคำถามที่เอ่ยถึงหลายหลักสูตร เช่น เปรียบเทียบสองสาขา — ขอบเขตการค้น หลักฐาน และเกณฑ์ของด่านตรวจเอกสาร |
| `eval/program_core_check.py` | ตรวจว่าหลักฐาน "แก่นของหลักสูตร" ที่ส่งให้ขั้นเขียนเหตุผลไม่ใช่สารบัญ |
| `eval/questions.json` | ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า |
| `eval/rationale_key_check.py` | ตรวจการจับคู่เหตุผลที่โมเดลเขียนกับหลักสูตรในรายการ |
| `eval/recommend_intent_check.py` | ตรวจการตัดสินว่าข้อความเป็น "การขอคำแนะนำว่าจะเรียนสาขาไหนจากความสนใจ" หรือไม่ |
| `eval/recommendation_reply_check.py` | ตรวจตรรกะการตอบคำแนะนำสาขา โดยไม่เรียกเซิร์ฟเวอร์และไม่เรียกโมเดล |
| `eval/result_after.json` | ข้อมูล JSON แบบรายการ 38 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_before.json` | ข้อมูล JSON แบบรายการ 14 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_final.json` | ข้อมูล JSON แบบรายการ 113 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_final_lock_observed.json` | ข้อมูล JSON แบบรายการ 50 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_final_v16.json` | ผลประเมินแชตเก่ารุ่น v16 จำนวน 118 ข้อ |
| `eval/result_gemini.json` | ข้อมูล JSON แบบรายการ 109 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_gemini_k3.json` | ข้อมูล JSON แบบรายการ 109 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_gemini_k6.json` | ข้อมูล JSON แบบรายการ 109 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_k25.json` | ข้อมูล JSON แบบรายการ 113 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_k25_a13.json` | ข้อมูล JSON แบบรายการ 118 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_k8_final.json` | ข้อมูล JSON แบบรายการ 113 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_match.json` | ข้อมูล JSON แบบรายการ 8 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_match_26.json` | ข้อมูล JSON แบบรายการ 26 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_ocr_k25.json` | ข้อมูล JSON แบบรายการ 113 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/result_ocr_k8.json` | ข้อมูล JSON แบบรายการ 113 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |
| `eval/run_web_prompts_review.py` | ไฟล์ประกอบการทำงานและการตั้งค่า |
| `eval/tuition_followup_check.py` | ตรวจคำถามค่าเทอม: ถามตรง ถามต่อในบทสนทนา ชื่อย่อทุกแบบ และตัวเลขมาจากตารางประกาศค่าเทอม |
| `eval/web_prompts_review.json` | ข้อมูล JSON แบบรายการ 4 รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ |

## เอกสารต้นฉบับ ภาพ และไฟล์ประกอบนอก source

ส่วนนี้สำรวจชื่อและชนิดไฟล์ ไม่ได้เปิดอ่านทุกหน้า หรือยืนยันว่าเป็นชุดเดียวกับเซิร์ฟเวอร์

| โฟลเดอร์ | จำนวนไฟล์ที่พบ | PDF | ภาพ | หมายเหตุ |
|---|---|---|---|---|
| `New folder/` | 0 | 0 | 0 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |
| `Newคณะ/` | 12 | 12 | 0 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |
| `samples/` | 36 | 30 | 0 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |
| `read/` | 22 | 0 | 1 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |
| `image/` | 16 | 0 | 16 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |
| `output/` | 2 | 2 | 0 | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |

## แหล่งเก็บข้อมูลที่ต้องแยกให้อาจารย์เข้าใจ

- ไฟล์ PDF จริง: ดูตำแหน่งจาก course_documents.storage_path แล้วตรวจไฟล์ในเครื่อง/เซิร์ฟเวอร์ที่เก็บ ไม่อนุมานจากชื่อโฟลเดอร์ local
- ข้อมูลและเวกเตอร์: PostgreSQL; Docker production ระบุ volume pgdata สำหรับพื้นที่เก็บฐานข้อมูล
- โมเดล Ollama: volume ollama_models แยกจากข้อมูลหลักสูตร
- ค่าเทอมและรายการสาขา: JSON ใน backend/app/data ไม่ได้เก็บค่าเทอมหลักไว้ใน courses.price
- งานสกัดใหม่: schema mko มีบน production แล้ว ตรวจ mode on และ live views วันที่ 21 ก.ย.; checkout local ยังเป็นรุ่น Phase 1
- ไฟล์ผลลัพธ์/โพยพรี: docs และ output ไม่ใช่ข้อมูลที่ AI อ่านทุกครั้งโดยอัตโนมัติ

โพยหลัก: [PRESENTATION_GUIDE_2569-09-21.md](PRESENTATION_GUIDE_2569-09-21.md)

## เอกสารใน read/project ที่เพิ่มจากรอบตรวจซ้ำ

| ไฟล์ | วิธีใช้ |
|---|---|
| `read/project/AI_METHODS.md` | คำอธิบาย AI อัปเดต 17 ก.ย. ใหม่กว่าสำเนาใน docs |
| `read/project/Cloudflare_Tunnel_อธิบายอาจารย์.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/MATCH_PERCENT_EXPLAINED.md` | อธิบายสูตรคะแนนและแยกบทบาท Gemini ออกจากตัวคำนวณ |
| `read/project/PROJECT STPNRU.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/PROJECT_DRIVE_STRUCTURE.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/PROJECT_HANDOFF_AND_DIAGRAM_GUIDE.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/PROJECT_PRESENTATION_TH.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/REQUIREMENTS.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/STRUCTURED_METADATA_DEMO_GUIDE.md` | คู่มือเดโม metadata วันนี้; ตรวจ mode และจำนวนข้อมูลตรง production แล้ว แต่บทพูดสองด่านตรวจต้องแก้เป็น auto หรือ human ตาม policy |
| `read/project/TECHNICAL_DOCUMENT.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/Untitled 1.md` | ไฟล์ว่าง |
| `read/project/Untitled 2.md` | ไฟล์ว่าง |
| `read/project/Untitled.md` | ไฟล์ว่าง |
| `read/project/USER_MANUAL.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/ขั้นตอนการทำโปรเจกต์.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |
| `read/project/สิ่งที่ต้องทำทั้งหมด.md` | เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด |

ส่วนที่ยืนยันเพิ่มบน production: โหมด on, 4 ประเภทคำตอบ, 103 ค่า, 156 รายการ, ชุดเผยแพร่ 17 ก.ย. ไม่ได้ดึง production source มาทับไฟล์ในเครื่อง
