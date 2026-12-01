from pathlib import Path
import re
p=Path('docs/PRESENTATION_GUIDE_2569-09-21.md')
s=p.read_text(encoding='utf-8-sig')
s=s.replace('จัดทำ 21 กันยายน 2569 จากไฟล์ในเครื่อง `D:/workspace/course-advisor-system`','แก้ไขรอบตรวจซ้ำ 21 กันยายน 2569 — ใช้เอกสารล่าสุดใน `read/project/` และตรวจ runtime/ฐานข้อมูล production แบบอ่านอย่างเดียว')
old='การตรวจครั้งนี้สำรวจไฟล์โค้ด การตั้งค่าที่ไม่ใช่ความลับ เอกสาร และหลักฐานผลทดสอบในโปรเจกต์ อ่านจุดทำงานหลักตามเส้นทางข้อมูล ไม่ได้ตรวจเอกสาร PDF ทุกหน้าซ้ำ ไม่ได้รันทดสอบโมเดลใหม่ และไม่ได้ตรวจสถานะเซิร์ฟเวอร์ ณ วันที่ 21 ก.ย. จำนวนข้อมูลและสถานะ production ที่ยกมาจึงระบุวันที่รายงานเดิมกำกับ'
new='รอบแรกอ่านเอกสารใน docs เป็นหลักจึงตกหล่นเอกสารใหม่ใน read/project คู่มือนี้แก้แล้ว: production เปิด structured metadata จริงในวันที่ 21 ก.ย. ตรวจ configured_mode และ USER_FACING_FIELDS จาก backend ที่รัน พร้อม SELECT ใน BEGIN READ ONLY และ ROLLBACK ไม่มีการแก้ระบบหรือเรียกโมเดลทดสอบใหม่ โค้ด checkout ในเครื่องยังเก่ากว่า deployment จึงไม่ใช้โค้ด local ยืนยันทุกส่วนของเว็บจริง'
assert old in s;s=s.replace(old,new)
s=s.replace('| 4 | วิธีทำงานของ AI | ค้นหลักฐานก่อนตอบด้วย RAG ใช้โมเดลสำเร็จรูป ไม่ได้ฝึกโมเดลใหม่ | แผนภาพในส่วน 4 | 2 นาที |','| 4 | วิธีเลือกคำตอบ | ข้อมูลที่ตรวจและ publish แล้วตอบตรงได้; คำถามที่ต้องค้นเอกสารใช้ RAG; ค่าเทอมใช้ตารางประกาศ | แผนภาพในส่วน 4 | 2 นาที |')
s=s.replace('| 5 | ฐานข้อมูลเก็บอะไร | แยกไฟล์ต้นฉบับ ข้อมูลเอกสาร ข้อความ และเวกเตอร์ เชื่อมย้อนกลับได้ | Adminer: courses → course_documents → course_chunks | 2 นาที |','| 5 | ฐานข้อมูลเก็บอะไร | ค่าที่เว็บใช้ตอบมีไฟล์ หน้า และข้อความต้นฉบับกำกับ | Adminer: mko.v_live_values → evidence/หน้า PDF; เสริม public.course_chunks สำหรับ RAG | 2 นาที |')
s=s.replace('| 8 | ข้อจำกัดและพัฒนาต่อ | อธิบายความเสี่ยงจริง และงาน มคอ. Phase 1 ที่ยังแยกจากเว็บ | ตัวอย่างข้อมูลแบบมีโครงสร้างและสถานะ | 1–2 นาที |','| 8 | ข้อจำกัดและพัฒนาต่อ | metadata ใช้ตอบเพียง 4 ประเภท ความครอบคลุมยังไม่เต็ม และ admission ยังกลับไป RAG | ตารางความครอบคลุม | 1–2 นาที |')
s=s.replace('> ระบบใช้ RAG คือค้นข้อความจากเอกสารก่อน แล้วส่งหลักฐานที่เกี่ยวข้องให้โมเดลช่วยเรียบเรียงคำตอบ ส่วนข้อมูลที่เป็นตารางชัดเจน เช่น ค่าเทอม จะตอบจากข้อมูลประกาศโดยตรงครับ','> ระบบเตรียมข้อมูลจากเอกสารไว้สองรูปแบบครับ ข้อมูลที่สกัดเป็นช่อง ผ่านการยืนยันและเผยแพร่แล้ว เช่น หน่วยกิต สามารถนำมาตอบตรงพร้อมที่มา ส่วนคำถามที่ไม่เข้าเงื่อนไขนั้นใช้ RAG ค้นข้อความให้โมเดลช่วยเรียบเรียง และค่าเทอมตอบจากตารางประกาศแยกอีกชุดครับ')
def section(start,end,body):
 global s
 a=s.index(start);b=s.index(end,a);s=s[:a]+body.strip()+'\n\n'+s[b:]
section('## 3. สถานะล่าสุด','## 4. อธิบาย', '''## 3. สถานะล่าสุดที่ตรวจซ้ำแล้ว

| รายการ | หลักฐานที่ตรวจวันที่ 21 ก.ย. | วิธีพูด |
|---|---|---|
| structured metadata | configured_mode() = on จาก backend ที่รัน | เปิดใช้ตอบบางประเภทแล้ว |
| ประเภทที่ให้ตอบตรง | total_credits, edition_year, careers, objectives | หน่วยกิต ปีหลักสูตร อาชีพ วัตถุประสงค์ |
| ข้อมูลที่ publish และใช้อยู่ | v_live_values 103 ค่า; v_live_list_items 156 รายการ | ไม่ใช่ 103 หลักสูตรหรือ 156 เอกสาร |
| ชุดเผยแพร่ปัจจุบัน | 17 ก.ย. 2569 เวลา 04:40:11 +07, policy verified_any | ข้อมูลต้องผ่านการยืนยันตามนโยบายและการ publish |
| การตรวจโดยคน | review_decisions ที่ยังมีผล: verified 36, rejected 1 | ไม่ได้แปลว่าคนตรวจทุกค่าในคลัง |
| หลักฐาน/ข้อความรายหน้า | 787 evidence; 4,129 document_pages | เชื่อมค่าที่สกัดกลับข้อความและหน้าเอกสารได้ |
| คลังเดิม | courses 24, documents 31, chunks 9,039 | 24 คือรายการหลักสูตรรวมฉบับปี ไม่ใช่สาขาเปิดสอน 24 สาขา |
| runtime โมเดล | LLM_PROVIDER=gemini, GEMINI_MODEL=gemini-3.5-flash-lite, EMBED_MODEL=bge-m3, EMBED_DIM=1024 | เป็นค่าตั้ง ณ วันที่ตรวจ รุ่นที่ตอบแต่ละรอบอาจเป็นโมเดลสำรอง |
| checkout ในเครื่อง | mko-phase1 / 842334f พร้อมงานแก้ค้าง 5 ไฟล์ | เก่ากว่าไฟล์ที่ deployment ใช้ จึงห้ามใช้สรุปว่าเว็บยังไม่มี Phase 2 |
| รุ่น deployment ในเอกสารวันนี้ | read/project/STRUCTURED_METADATA_DEMO_GUIDE.md ระบุ f2450a0 | เป็นเลขตามรายงานล่าสุด; รอบนี้ยืนยันโหมดและข้อมูลจริง แต่ไม่ได้ยืนยันเลข commit ซ้ำ |

**ไม่ใช้คำอธิบายเก่าว่า “metadata ยังไม่ deploy”** ข้อความนั้นตรงกับรายงาน Phase 1 วันที่ 15 ก.ย. แต่ไม่ตรงกับระบบที่ตรวจวันที่ 21 ก.ย.

README และเอกสารที่ลงวันที่ก่อนหน้านี้ยังใช้ศึกษาประวัติได้ แต่ไม่ควรนำมาพูดเป็นสถานะปัจจุบันทั้งหมด''')
section('### 4.2 ตอนถามข้อมูลหลักสูตร','### 4.3 ตอนแนะนำสาขา','''### 4.2 ตอนถามข้อมูลหลักสูตร — อธิบายเป็น 3 เส้นทาง

```text
คำถาม + บริบทสนทนา → ระบุเรื่อง สาขา ปี และระดับการศึกษา
  ├─ ข้อเท็จจริงที่อยู่ใน 4 ประเภทและมีข้อมูลเผยแพร่แล้ว
  │    → อ่าน structured metadata → ประกอบคำตอบพร้อมไฟล์/หน้า
  ├─ ค่าเทอม → อ่านตารางประกาศค่าเทอม → ตอบข้อมูลตามตาราง
  └─ คำถามที่ต้องค้นหลักฐาน/ไม่เข้าเงื่อนไข structured
       → ค้นเอกสารด้วยเวกเตอร์ → ตรวจหลักฐาน → โมเดลเรียบเรียง (RAG)
```

นี่เป็นภาพอธิบายการเลือกแหล่งคำตอบ ไม่ใช่ลำดับทุกเงื่อนไขใน source code

> คำถามไม่ได้เรียกโมเดลมาเขียนคำตอบทุกข้อครับ เช่นจำนวนหน่วยกิตที่เราตรวจและเผยแพร่แล้ว สามารถอ่านค่าตรงจากฐานข้อมูลพร้อมที่มา ส่วนคำถามเชิงอธิบายหรือข้อมูลที่ยังไม่เข้าเงื่อนไข จะใช้การค้นเอกสารและโมเดลช่วยเรียบเรียงครับ

ตามคู่มือล่าสุด ฝั่ง structured ใช้ structured_intent.py ตรวจเจตนา, curriculum_facts.py อ่าน view ของข้อมูลที่ publish แล้ว และ structured_shadow.py เลือกว่าตอบได้หรือกลับเส้นทางเดิม เอกสารเหล่านี้ใหม่กว่า source checkout ในเครื่องนี้

การตอบ structured ไม่ต้องให้โมเดลแต่งข้อความคำตอบ แต่การตีความคำถามต่อเนื่องก่อนหน้านั้นอาจมีขั้นโมเดล จึงอย่าพูดเหมารวมว่า “คำถามแบบนี้ไม่เรียก AI เลยทุกขั้น”

**RAG** อ่านว่า “แร็ก” คือการสร้างคำตอบโดยมีข้อมูลที่ค้นมาเป็นหลักฐาน''')
s=s.replace('GEMINI ที่ตั้ง','Gemini ที่ตั้ง')
s=s.replace('ชื่อ Gemini ที่ตั้งไว้ในโค้ดเริ่มต้นคือ gemini-3.5-flash-lite','ค่าตั้ง Gemini บน backend ที่ตรวจวันที่ 21 ก.ย. คือ gemini-3.5-flash-lite')
s=s.replace('แต่ Caddy ของ production กำหนดให้','แต่ Caddyfile ฝั่ง production ที่อ่านจาก checkout ในเครื่องกำหนดให้')
needle='พูดก่อนเปิด:\n'
add='''**รอบพรีล่าสุดให้เริ่ม schema `mko` ก่อน:** เปิด `v_live_values` แสดงชื่อหลักสูตร field_key value source_filename page_start quote และ reviewed_by จากนั้นชี้ `v_live_publication` ว่าข้อมูลเป็นชุดที่เผยแพร่แล้ว ก่อนเปิด PDF ตรงหน้าที่อ้าง

ตัวอย่างที่ SELECT ยืนยันจาก production วันนี้:

| หลักสูตร | หน่วยกิต | ต้นฉบับ | ผู้ยืนยัน |
|---|---|---|---|
| คณิตศาสตร์ 2569 | 124 | ma69.pdf หน้า 1 | human:project-owner |
| คณิตศาสตร์ 2564 | 130 | ma64.pdf หน้า 6 | auto:two_locations_agree |

> ทั้งสองแถวเป็นคณิตศาสตร์เหมือนกันแต่คนละฉบับปี จึงมีหน่วยกิตต่างกัน ระบบเก็บพร้อมที่มาและผู้หรือกฎที่ยืนยัน แทนการใช้ตัวเลขเดียวแทนทุกปีครับ

ใช้ [PRESENTATION_STRUCTURED_READONLY.sql](PRESENTATION_STRUCTURED_READONLY.sql) สำหรับส่วนนี้ ส่วน public สามตารางด้านล่างใช้แสดงที่มาเอกสารและเส้นทาง RAG เพิ่มเติม

ไม่ต้องเริ่มจาก mko.curricula: คู่มือล่าสุดระบุว่าช่องสรุปบางช่องยังเป็น NULL แต่ข้อมูลที่เผยแพร่จริงอยู่ใน live views ถ้าอาจารย์เปิดเจอ NULL ให้อธิบายโครงสร้างตามจริง ไม่ได้แปลว่าข้อมูลที่ใช้ตอบหายทั้งหมด

'''
s=s.replace(needle,add+needle,1)
s=s.replace('บทพูด: “ข้อแรกตรวจข้อเท็จจริง ข้อสองตรวจการจำสาขาและปี ส่วนข้อสามตรวจว่าจะสร้างตัวเลขที่เอกสารไม่มีหรือไม่ครับ”','บทพูด: “ข้อแรกมีค่าที่เผยแพร่ไว้ให้ตรวจจากฐานข้อมูล ข้อสองตรวจการจำสาขาและปีและค้นรายวิชา ส่วนข้อสามตรวจว่าจะสร้างตัวเลขที่เอกสารไม่มีหรือไม่ครับ”\n\nฐานข้อมูลยืนยันว่ามีหน่วยกิตคณิตศาสตร์ 2569 พร้อมที่มาแล้ว แต่หากต้องยืนยันเส้นทางที่เว็บเลือกสำหรับคำถามรอบสาธิต ต้องดูผลตอบและหลักฐานเส้นทางของรอบนั้น ไม่อนุมานจากข้อความคำตอบอย่างเดียว')
s=s.replace('รอบนี้อ่านผลที่บันทึกไว้ ไม่ได้รันชุดประเมินใหม่ จึงต้องระบุวันที่หลักฐานทุกครั้ง','รอบนี้อ่านผลทดสอบที่บันทึกไว้ ไม่ได้รันชุดประเมินโมเดลใหม่ แต่ตรวจโหมดและนับฐานข้อมูล production ใหม่แล้ววันที่ 21 ก.ย. ตัวเลขข้อมูลไม่ใช่คะแนนความถูกต้องของคำตอบ')
section('## 9. งานใหม่:','## 10. สูตร','''## 9. Structured metadata — ตอนนี้เชื่อมใช้งานจริงแล้ว

> เราเพิ่มเส้นทางข้อมูลแบบมีโครงสร้างจากเอกสารครับ สกัดชื่อ ปี หน่วยกิตและรายการสำคัญ เก็บหลักฐาน ตรวจสถานะ และเผยแพร่เป็นชุดก่อนใช้ตอบ วันนี้ production เปิดใช้เส้นทางนี้แล้วสำหรับหน่วยกิต ปีหลักสูตร อาชีพ และวัตถุประสงค์ ส่วนกรณีที่ยังไม่มีข้อมูลเพียงพอจะกลับไปเส้นทางค้นเอกสารครับ

```text
PDF / ข้อความรายหน้า
 → แยกหัวข้อและสกัดค่า
 → field_values / list_items + evidence
 → ยืนยันด้วยกฎอัตโนมัติ หรือผลคนตรวจตามนโยบาย
 → publish เป็นชุด
 → v_live_values / v_live_list_items
 → ตรวจเงื่อนไขก่อนนำไปตอบ
```

**policy ปัจจุบัน = verified_any:** อย่าพูดว่า “ทุกค่าต้องผ่านทั้งกฎอัตโนมัติและคนตรวจสองด่านเสมอ” หลักฐานจริงมีทั้งค่าที่ reviewed_by เป็น auto: และ human: การยืนยันกับการเผยแพร่เป็นคนละขั้น และหนึ่งข้อมูลอาจยืนยันด้วยวิธีที่ต่างกัน

| ตาราง/view | หน้าที่ |
|---|---|
| document_pages | ข้อความรายหน้าและประเภทแหล่งข้อความ |
| field_values / list_items | ค่าหรือรายการที่สกัดได้ก่อนเผยแพร่ พร้อมสถานะ |
| evidence / field_value_evidence | ข้อความอ้างอิง เลขหน้า และการเชื่อมหลายหลักฐาน |
| review_decisions | บันทึกคำตัดสินของคนและรายการที่แทนที่แล้ว |
| publications | ชุดเผยแพร่และนโยบายที่ใช้ |
| published_values / published_list_items | ข้อมูลของแต่ละชุดที่เผยแพร่ |
| v_live_values / v_live_list_items | ข้อมูลชุดปัจจุบันที่เส้นทางตอบอ่าน |

**ความครอบคลุมที่ SELECT ยืนยันวันนี้:**

- ปีหลักสูตรและหน่วยกิต: อย่างละ 23 รายการหลักสูตร
- รายการอาชีพ: 69 รายการ จาก 11 หลักสูตร
- วัตถุประสงค์: 72 รายการ จาก 15 หลักสูตร
- คุณสมบัติผู้เข้าศึกษา: 15 รายการ จาก 10 หลักสูตร แต่ admission ไม่อยู่ใน USER_FACING_FIELDS จึงไม่ได้เปิดให้ตอบตรงด้วย structured

ผลรวม live_values 103 ค่า และ live_list_items 156 รายการ ไม่ใช่ทั้งหมดถูกนำมาตอบตรงในแชตได้ เพราะมี allow-list และเงื่อนไขการเลือกเส้นทาง

ตอนอธิบายคุณสมบัติผู้เข้าศึกษา ให้พูดว่า “มีข้อมูลบางส่วนแต่ยังไม่เปิดใช้ตอบตรง เพราะอาจไม่ครบเงื่อนไขการสมัคร จึงกลับไปค้นเอกสาร” ไม่พูดว่า “15 รายการเป็นของ IT ทั้งหมด” และไม่รับประกันว่า RAG จะหาเงื่อนไขครบทุกครั้ง

ตามคู่มือล่าสุด คำถามหลายสาขา หลายปี หรือระดับปริญญากำกวมไม่ใช้คำตอบ structured แบบเจาะจงหนึ่งค่า ต้องกลับไปใช้เส้นทางเดิมหรือขอข้อมูลให้ชัดตามเงื่อนไข

สกัดได้ไม่เท่ากับถูกทั้งหมด และไม่มีตัวเลข accuracy รวมของการสกัดที่ยืนยันจากชุดตรวจนี้ แสดงความครอบคลุมและหลักฐานตัวอย่างแทนการอ้างความถูกต้อง 100%''')
s=s.replace('หมายเหตุทางเทคนิคสำหรับผู้พรี: `_grounding_verdict` ยังคืน True','หมายเหตุทางเทคนิคสำหรับผู้พรี: `_grounding_verdict` ใน checkout เก่าที่อ่านในเครื่องคืน True')
s=s.replace('> เดิมเป็นข้อความที่ค้นได้ ส่วน mko เพิ่มข้อมูลเป็นช่องและแยกฉบับปี พร้อมสถานะการตรวจและหลักฐาน เพื่อให้ตรวจและใช้ข้อมูลเชิงโครงสร้างต่อได้ครับ','> ข้อความและเวกเตอร์ใช้ค้นหลักฐานใน RAG ส่วน mko เก็บข้อมูลแยกเป็นช่องตามฉบับปี พร้อมหลักฐาน ผลตรวจ และชุดเผยแพร่ ตอนนี้ระบบอ่านค่าที่เปิดให้ตอบตรงจาก live views ได้แล้วครับ')
s=s.replace('3. Adminer เปิดเฉพาะข้อมูลหลักสูตร เอกสาร และ chunks ตามลำดับ','3. Adminer เปิด mko.v_live_values / v_live_publication สำหรับข้อมูลตอบตรง และ public.course_documents / course_chunks สำหรับหลักฐานและ RAG')
s=s.replace('5. อธิบายสิ่งที่ยังไม่ deploy กับสิ่งที่เว็บจริงทำได้ให้แยกกัน','5. แยก source checkout เก่าในเครื่องออกจากระบบ production ที่ตรวจแล้วว่า metadata mode on')
s=s.replace('- โค้ดและสถานะ Git ในเครื่อง ณ 21 ก.ย. 2569','- `read/project/STRUCTURED_METADATA_DEMO_GUIDE.md` วันที่ 21 ก.ย. และ `read/project/AI_METHODS.md`, `MATCH_PERCENT_EXPLAINED.md` วันที่ 17 ก.ย.\n- Runtime production: configured_mode=on, USER_FACING_FIELDS 4 ประเภท และ SELECT ข้อมูลหลักสูตรใน read-only transaction วันที่ 21 ก.ย.\n- โค้ดและสถานะ Git ในเครื่อง ณ 21 ก.ย. 2569 (checkout เก่ากว่า deployment)')
p.write_text(s,encoding='utf-8')
# Preserve the earlier public SQL and add a dedicated structured-data demo.
Path('docs/PRESENTATION_STRUCTURED_READONLY.sql').write_text('''-- Current structured metadata demonstration. No application writes.
BEGIN READ ONLY;

-- 1. Published dataset currently used by the structured serving path.
SELECT p.published_at, p.policy, p.parser_version,
       (SELECT count(*) FROM mko.v_live_values) AS live_values,
       (SELECT count(*) FROM mko.v_live_list_items) AS live_list_items
FROM mko.v_live_publication p;

-- 2. Same programme, different years: show value and provenance together.
SELECT course_title, field_key, COALESCE(value_text,value_int::text) AS value,
       source_filename, page_start, left(quote,180) AS source_excerpt, reviewed_by
FROM mko.v_live_values
WHERE course_title LIKE '%คณิตศาสตร์%'
  AND field_key IN ('edition_year','total_credits')
ORDER BY course_title,field_key;

-- 3. List coverage: admission exists but is not enabled for direct answers.
SELECT item_type, count(*) AS items, count(DISTINCT course_id) AS curricula
FROM mko.v_live_list_items
GROUP BY item_type ORDER BY item_type;

-- 4. Verification mechanisms: automatic and human are not both required per row.
SELECT field_key,count(*) AS values,
       count(*) FILTER (WHERE reviewed_by LIKE 'human:%') AS human,
       count(*) FILTER (WHERE reviewed_by LIKE 'auto:%') AS automatic
FROM mko.v_live_values
GROUP BY field_key ORDER BY field_key;

ROLLBACK;
''',encoding='utf-8')
mapfile=Path('docs/PROJECT_FILE_MAP_2569-09-21.md')
text=mapfile.read_text(encoding='utf-8-sig')
notice='''\n> **แก้ไขหลังตรวจซ้ำ 21 ก.ย.:** แผนที่นี้อธิบาย checkout local เก่า ไม่ใช่ไฟล์ production ทั้งหมด รอบแรกตกหล่นเนื้อหา read/project ซึ่งมีเอกสารใหม่กว่า ตรวจ runtime จริงแล้ว structured metadata mode on และมี published live views ใช้งานอยู่ ใช้โพยนำเสนอฉบับแก้ไขเป็นหลัก\n'''
text=text.replace('วันที่ตรวจ: 21 กันยายน 2569','วันที่ตรวจ: 21 กันยายน 2569\n'+notice,1)
text=text.replace('- งานสกัดใหม่: schema mko ของงาน local ตามรายงาน 15 ก.ย. ต้องตรวจ deployment ก่อนอ้างว่าเว็บจริงใช้แล้ว','- งานสกัดใหม่: schema mko มีบน production แล้ว ตรวจ mode on และ live views วันที่ 21 ก.ย.; checkout local ยังเป็นรุ่น Phase 1')
text+='\n## เอกสารใน read/project ที่เพิ่มจากรอบตรวจซ้ำ\n\n| ไฟล์ | วิธีใช้ |\n|---|---|\n'
for f in sorted(Path('read/project').glob('*.md')):
 if f.name=='STRUCTURED_METADATA_DEMO_GUIDE.md': role='คู่มือเดโม metadata วันนี้; ตรวจ mode และจำนวนข้อมูลตรง production แล้ว แต่บทพูดสองด่านตรวจต้องแก้เป็น auto หรือ human ตาม policy'
 elif f.name=='AI_METHODS.md':role='คำอธิบาย AI อัปเดต 17 ก.ย. ใหม่กว่าสำเนาใน docs'
 elif f.name=='MATCH_PERCENT_EXPLAINED.md':role='อธิบายสูตรคะแนนและแยกบทบาท Gemini ออกจากตัวคำนวณ'
 elif f.stat().st_size==0:role='ไฟล์ว่าง'
 else:role='เอกสารประกอบ/ประวัติ ต้องดูวันที่ก่อนใช้เป็นสถานะล่าสุด'
 text+=f'| `{f.as_posix()}` | {role} |\n'
text+='\nส่วนที่ยืนยันเพิ่มบน production: โหมด on, 4 ประเภทคำตอบ, 103 ค่า, 156 รายการ, ชุดเผยแพร่ 17 ก.ย. ไม่ได้ดึง production source มาทับไฟล์ในเครื่อง\n'
mapfile.write_text(text,encoding='utf-8')
print('Updated guide and map; added structured read-only SQL.')
