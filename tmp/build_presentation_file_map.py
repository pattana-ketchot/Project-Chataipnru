import ast,json,collections
from pathlib import Path
root=Path.cwd()
roots=['backend','frontend','pipeline','llm','db','scripts','docs','eval']
exclude={'node_modules','.next','__pycache__','.venv','.git'}
allowed={'.py','.tsx','.ts','.css','.mjs','.sql','.sh','.md','.json','.yml','.yaml','.txt'}
manual={
 'backend/app/main.py':'จุดเริ่ม FastAPI รวม routes และตรวจมิติ embedding ตอนเริ่มระบบ',
 'backend/app/core/config.py':'อ่านค่าตั้งระบบจาก environment; ค่าเริ่มต้นไม่ใช่หลักฐานค่าบน production',
 'backend/app/core/security.py':'การจัดการรหัสผ่านและ token สำหรับบัญชีผู้ใช้',
 'backend/app/db/session.py':'การเชื่อมต่อ PostgreSQL และ SQLAlchemy session',
 'backend/app/services/chat.py':'ควบคุมแชต บริบท การเลือกเส้นทาง ค้นหลักฐาน และสร้างคำตอบ',
 'backend/app/services/program_match.py':'คำนวณคะแนนและจัดอันดับสาขา พร้อมสร้างเหตุผลจากหลักฐาน',
 'backend/app/services/course_scope.py':'ระบุหลักสูตร/ฉบับปีจากคำถามและบริบท',
 'backend/app/services/tuition.py':'ตอบค่าเทอมจากประกาศและจัดการคำถามหนึ่ง/หลายสาขา',
 'backend/app/services/query_expansion.py':'ขยายคำเรียกสั้นและคำอังกฤษเพื่อช่วยค้นชื่อหลักสูตร',
 'backend/app/services/answer_cache.py':'เก็บและใช้คำตอบเดิมตามรุ่นคลังและตรรกะ',
 'backend/app/services/offered.py':'กรองตามรายการหลักสูตรที่เสนอให้ผู้สนใจเรียน',
 'backend/app/services/vector_search.py':'ค้นข้อความตามระยะ cosine ของ embedding',
 'backend/app/services/llm_client.py':'เลือก connector และเงื่อนไขการใช้โมเดลสำรอง',
 'backend/app/api/routes/web_compat.py':'เชื่อม API กับรูปแบบข้อมูลหน้าเว็บทีม เช่น chat-web และ recommend-major',
 'backend/app/services/web_compat.py':'แปลงข้อมูลสำหรับหน้าเว็บทีม',
 'backend/app/data/tuition.json':'ตารางค่าเทอมจากประกาศ; ไม่ใช่ข้อมูลจาก มคอ.2',
 'backend/app/data/programs_offered.json':'รายการชื่อหลักสูตรปัจจุบันและชื่อที่ไม่อยู่ในรายการ',
 'backend/app/data/program_facts.json':'ข้อมูลสรุปหลักสูตรเดิมแบบคงที่ ต้องระวังค่าต่างกันตามปี',
 'backend/app/data/program_about.json':'ข้อความสรุปเกี่ยวกับหลักสูตรสำหรับนำไปใช้ในระบบ',
 'backend/app/data/program_names_en.json':'ข้อมูลจับคู่ชื่อหลักสูตรภาษาอังกฤษ',
 'frontend/app/page.tsx':'หน้าแอป Next.js ใน repo มีหน้าแรก บัญชี แบบสอบถาม ผลแนะนำ หลักสูตรและแชต',
 'frontend/app/match/page.tsx':'หน้าแบบจับคู่สาขาจากความสนใจ',
 'frontend/app/compare/page.tsx':'หน้าเปรียบเทียบหลักสูตร',
 'frontend/lib/api.ts':'ตัวเรียก backend API ของ frontend ใน repo',
 'frontend/app/api/[...path]/route.ts':'API proxy ของ Next.js',
 'frontend/package.json':'รายการ framework และคำสั่ง dev/build/test ของ frontend ใน repo',
 'pipeline/extract_pdf.py':'อ่านไฟล์ PDF และสกัดข้อความรายหน้า',
 'pipeline/ocr.py':'ถอดข้อความหน้าสแกนเพื่อเตรียมข้อมูล OCR',
 'pipeline/clean.py':'ทำความสะอาดข้อความก่อนแบ่งและสร้างเวกเตอร์',
 'pipeline/chunker.py':'แบ่งข้อความเป็น chunks พร้อมเลขหน้า',
 'pipeline/embed.py':'สร้าง embedding ให้ข้อความ',
 'pipeline/ingest.py':'นำเอกสาร ข้อความและเวกเตอร์เข้าฐานข้อมูล',
 'pipeline/ingest_batch.py':'นำเข้าชุดเอกสารหลายไฟล์',
 'pipeline/pages.py':'เตรียมข้อความรายหน้าสำหรับการสกัดข้อมูล มคอ.',
 'llm/connector.py':'ตัวเชื่อม Ollama สำหรับ embedding และโมเดลภาษา',
 'llm/gemini.py':'ตัวเรียก Gemini และลำดับโมเดลสำรอง',
 'llm/prompts.py':'คำสั่งให้โมเดลตีความ ตรวจหลักฐาน และตอบตามข้อมูล',
 'llm/rag_pipeline.py':'ส่วนประกอบการทำ RAG สำหรับเส้นทางที่เรียกใช้',
 'db/schema.sql':'โครงสร้างตาราง public และดัชนี pgvector ของระบบเดิม',
 'db/20-roles.sh':'สร้างและกำหนดสิทธิ์บทบาทฐานข้อมูลจาก environment',
 'db/migrations/001_mko_structured.sql':'schema mko สำหรับข้อมูลสกัดพร้อมหลักฐาน แยกจาก public',
 'scripts/mko_local_db.sh':'เตรียมฐานข้อมูล local ของ Phase 1; เป็นสคริปต์เปลี่ยนระบบ ไม่ต้องรันเพื่อพรี',
 'scripts/backup_db.sh':'สำรองฐานข้อมูล',
 'scripts/restore_db.sh':'คืนฐานข้อมูลจากสำรอง ไม่ต้องใช้ระหว่างพรี',
 'scripts/setup_server.sh':'เตรียมสภาพแวดล้อมเซิร์ฟเวอร์',
 'scripts/set_llm_provider.sh':'เปลี่ยนผู้ให้บริการโมเดลตามการตั้งค่า',
 'docs/AI_METHODS.md':'รายละเอียดวิธี AI การทดลองและเหตุผลการปรับระบบ; ตรวจวันของแต่ละผล',
 'docs/MKO_PHASE1_FINAL_REPORT.md':'ผล Phase 1 วันที่ 15 ก.ย.; แยกงาน local ออกจาก production',
 'docs/PRESENTATION_BRIEF_2569-09-14.md':'ข้อมูลเตรียมพรีรุ่น 14 ก.ย.; ไม่ใช่สถานะสดวันที่ 21 ก.ย.',
 'docs/PRESENTATION_GUIDE_2569-09-21.md':'โพยพรีฉบับนี้: ลำดับ บทพูด ฐานข้อมูล ผลทดสอบและคำถามอาจารย์',
 'docs/PRESENTATION_DATABASE_READONLY.sql':'SELECT ข้อมูลหลักสูตรเพื่อเดโม; สร้างไว้แต่ไม่ได้รันบนเซิร์ฟเวอร์',
 'eval/all_programs_handoff_results.json':'ผลออฟไลน์ทุกสาขาล่าสุดในไฟล์ 14 ก.ย. 252/252; ไม่ใช่ผลโมเดลจริง',
 'eval/result_final_v16.json':'ผลประเมินแชตเก่ารุ่น v16 จำนวน 118 ข้อ',
}

def purpose(p):
 rel=p.relative_to(root).as_posix()
 if rel in manual: return manual[rel]
 s=p.read_text(encoding='utf-8-sig',errors='replace')
 if p.suffix=='.py':
  try:
   tree=ast.parse(s)
   doc=ast.get_docstring(tree)
   if doc: return doc.splitlines()[0][:170]
   names=[n.name for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))]
   if names:return 'โค้ด '+', '.join(names[:5])
   if p.name=='__init__.py':return 'ประกาศแพ็กเกจ Python'
  except SyntaxError: return 'ไฟล์ Python; parser พบข้อผิดพลาด ต้องตรวจเพิ่ม'
 if p.suffix=='.md':
  h=next((l.lstrip('# ').strip() for l in s.splitlines() if l.startswith('#')),p.stem)
  return 'เอกสาร: '+h[:160]
 if p.suffix=='.json':
  try:
   d=json.loads(s)
   if isinstance(d,list): return f'ข้อมูล JSON แบบรายการ {len(d)} รายการ; ไม่ได้ยืนยันเนื้อหาทุกรายการ'
   if isinstance(d,dict):return 'ข้อมูล/การตั้งค่า JSON; อ่านโครงสร้าง ไม่แสดงข้อมูลทุกค่า'
  except ValueError: return 'ข้อมูล JSON ต้องตรวจรูปแบบเพิ่มเติม'
 if '/models/' in rel:return 'โครงสร้างข้อมูล ORM'
 if '/schemas/' in rel:return 'รูปแบบข้อมูลรับเข้าและส่งออก API'
 if '/test/' in rel:return 'ชุดทดสอบ frontend'
 if p.suffix in ['.ts','.tsx']:return 'โค้ด frontend / type / component ตามตำแหน่งไฟล์'
 if p.suffix=='.css':return 'รูปแบบการแสดงผลหน้าเว็บ'
 if p.name=='requirements.txt':return 'รายการ dependency Python'
 if p.suffix=='.txt':return 'บันทึกผล/ข้อมูลข้อความ เก็บเป็นหลักฐานประกอบ'
 if p.name=='Dockerfile':return 'คำสั่งสร้าง container image'
 return 'ไฟล์ประกอบการทำงานและการตั้งค่า'

files=[]
for directory in roots:
 for p in sorted((root/directory).rglob('*')):
  if not p.is_file() or any(x in exclude for x in p.parts):continue
  if p.name.startswith('.env') or p.name in ['package-lock.json','tsconfig.tsbuildinfo']:continue
  if p.suffix in allowed or p.name=='Dockerfile':files.append(p)
lines=['# แผนที่ไฟล์โปรเจกต์สำหรับใช้เตรียมพรี', '',
 'วันที่ตรวจ: 21 กันยายน 2569', '',
 f'สำรวจไฟล์โค้ด เอกสาร การตั้งค่า และข้อมูลผลทดสอบใน 8 โฟลเดอร์หลัก {len(files)} ไฟล์ด้านล่าง โดยอ่านไฟล์ข้อความเพื่อจำแนกหน้าที่ และอ่านเส้นทางทำงานหลักอย่างละเอียด รายการนี้ไม่ใช่ code audit ทุกบรรทัดหรือการยืนยันข้อเท็จจริงในเอกสาร PDF ทุกหน้า', '',
 'ไม่เปิดเผย `.env`, รหัสผ่าน, API key; ไม่รวม dependency/build/cache/backup ชั่วคราว และ package-lock ในตารางหน้าที่ ไฟล์ PDF/ภาพต้นฉบับนับแยกในท้ายเอกสาร', '',
 'ไฟล์สำคัญที่ควรเปิดตอนพรีคือ db/schema.sql, เอกสารต้นฉบับหนึ่งเล่ม และข้อมูลสามตาราง; เปิดโค้ด chat.py / program_match.py เฉพาะเมื่ออาจารย์ถามวิธีทำ', '',
 '## ไฟล์ระดับบน', '',
 '| ไฟล์ | หน้าที่ |','|---|---|',
 '| README.md | ภาพรวมและวิธีเริ่มต้นเดิม; บางค่าล้าสมัย ต้องเทียบโค้ดและการตั้งค่าปัจจุบัน |',
 '| docker-compose.yml | บริการสภาพแวดล้อมพัฒนา |',
 '| docker-compose.prod.yml | บริการ production และพื้นที่เก็บข้อมูลแบบ volume |',
 '| docker-compose.gpu.yml | ตัวเลือกบริการสำหรับเครื่องที่มี GPU |',
 '| Caddyfile | เส้นทางเว็บทีมและ API; production เสิร์ฟเว็บจาก /srv/web |', '',]
for directory in roots:
 lines += [f'## {directory}/','', '| ไฟล์ | หน้าที่ / สิ่งที่ควรรู้ |','|---|---|']
 for p in files:
  if p.relative_to(root).parts[0]!=directory:continue
  desc=purpose(p).replace('|','/').replace('\n',' ')
  rel=p.relative_to(root).as_posix()
  lines.append(f'| `{rel}` | {desc} |')
 lines.append('')
lines += ['## เอกสารต้นฉบับ ภาพ และไฟล์ประกอบนอก source', '',
 'ส่วนนี้สำรวจชื่อและชนิดไฟล์ ไม่ได้เปิดอ่านทุกหน้า หรือยืนยันว่าเป็นชุดเดียวกับเซิร์ฟเวอร์', '',
 '| โฟลเดอร์ | จำนวนไฟล์ที่พบ | PDF | ภาพ | หมายเหตุ |','|---|---|---|---|---|']
for directory in ['New folder','Newคณะ','samples','read','image','output']:
 d=root/directory
 if not d.exists():continue
 ps=[p for p in d.rglob('*') if p.is_file() and not any(x in exclude for x in p.parts)]
 pdf=[p for p in ps if p.suffix.lower()=='.pdf']; imgs=[p for p in ps if p.suffix.lower() in ['.png','.jpg','.jpeg','.webp']]
 lines.append(f'| `{directory}/` | {len(ps)} | {len(pdf)} | {len(imgs)} | ชื่อและจำนวนไฟล์ ไม่ใช่จำนวนหลักสูตรหรือเอกสารที่นำเข้าแล้ว |')
lines += ['', '## แหล่งเก็บข้อมูลที่ต้องแยกให้อาจารย์เข้าใจ', '',
 '- ไฟล์ PDF จริง: ดูตำแหน่งจาก course_documents.storage_path แล้วตรวจไฟล์ในเครื่อง/เซิร์ฟเวอร์ที่เก็บ ไม่อนุมานจากชื่อโฟลเดอร์ local',
 '- ข้อมูลและเวกเตอร์: PostgreSQL; Docker production ระบุ volume pgdata สำหรับพื้นที่เก็บฐานข้อมูล',
 '- โมเดล Ollama: volume ollama_models แยกจากข้อมูลหลักสูตร',
 '- ค่าเทอมและรายการสาขา: JSON ใน backend/app/data ไม่ได้เก็บค่าเทอมหลักไว้ใน courses.price',
 '- งานสกัดใหม่: schema mko ของงาน local ตามรายงาน 15 ก.ย. ต้องตรวจ deployment ก่อนอ้างว่าเว็บจริงใช้แล้ว',
 '- ไฟล์ผลลัพธ์/โพยพรี: docs และ output ไม่ใช่ข้อมูลที่ AI อ่านทุกครั้งโดยอัตโนมัติ', '',
 'โพยหลัก: [PRESENTATION_GUIDE_2569-09-21.md](PRESENTATION_GUIDE_2569-09-21.md)', '']
(root/'docs/PROJECT_FILE_MAP_2569-09-21.md').write_text('\n'.join(lines),encoding='utf-8')
print(json.dumps({'inventoried_files':len(files),'guide_bytes':(root/'docs/PRESENTATION_GUIDE_2569-09-21.md').stat().st_size,'map_bytes':(root/'docs/PROJECT_FILE_MAP_2569-09-21.md').stat().st_size,'sql_bytes':(root/'docs/PRESENTATION_DATABASE_READONLY.sql').stat().st_size}))
