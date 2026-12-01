# โครงสร้างจัดเก็บเอกสารโครงการ Course Advisor

เอกสารนี้กำหนดโครงสร้างโฟลเดอร์สำหรับจัดเก็บงานของทีมบน Google Drive เพื่อให้สมาชิกค้นหาไฟล์ ติดตามงาน และเตรียมเอกสารส่งอาจารย์ได้สะดวก โดยลดจำนวนโฟลเดอร์ให้เหมาะกับทีม 5 คน

## โครงสร้างโฟลเดอร์

```text
Course Advisor Project/
├── 01_ข้อมูลโครงการ/
│   ├── รายละเอียดและขอบเขต/
│   ├── แผนงานและหน้าที่สมาชิก/
│   ├── บันทึกการประชุม/
│   └── รายงานความคืบหน้าและปัญหา/
│
├── 02_ออกแบบระบบและเว็บไซต์/
│   ├── Requirements/
│   ├── Diagrams/
│   └── UI_UX/
│
├── 03_การพัฒนาและติดตั้ง/
│   ├── Technical_Document/
│   ├── API_and_Database/
│   └── Deployment/
│
├── 04_การทดสอบ/
│   ├── Test_Cases_and_Results/
│   ├── AI_Evaluation/
│   └── Bug_Reports/
│
└── 05_รายงานและนำเสนอ/
    ├── Final_Report/
    ├── User_Manual/
    ├── Presentation/
    └── Demo/
```

## 01_ข้อมูลโครงการ

ใช้เก็บเอกสารสำหรับบริหารและติดตามโครงการ ผู้ดูแลหลักคือ PM และผู้ประสานงานโครงการ

### รายละเอียดและขอบเขต

เก็บเอกสารอธิบายภาพรวมของโครงการ ได้แก่

- ชื่อโครงการภาษาไทยและภาษาอังกฤษ
- ที่มาและความสำคัญของปัญหา
- วัตถุประสงค์
- กลุ่มผู้ใช้งาน
- ฟีเจอร์ที่ระบบรองรับ
- สิ่งที่ไม่อยู่ในขอบเขต
- ประโยชน์ที่คาดว่าจะได้รับ

### แผนงานและหน้าที่สมาชิก

เก็บแผนการทำงานและการแบ่งความรับผิดชอบ ได้แก่

- Timeline หรือ Gantt Chart
- Milestone สำคัญ
- รายการงานและกำหนดส่ง
- บทบาทสมาชิกทั้ง 5 คน
- ผลงานที่สมาชิกแต่ละคนต้องส่ง

### บันทึกการประชุม

เก็บรายงานการประชุมทุกครั้ง โดยแต่ละฉบับควรระบุ

- วันที่ เวลา และผู้เข้าร่วม
- หัวข้อที่ประชุม
- ข้อตกลงหรือมติของทีม
- งานที่มอบหมาย
- ผู้รับผิดชอบและกำหนดส่ง
- วันประชุมครั้งถัดไป

ตัวอย่างชื่อไฟล์:

```text
Meeting_01_2026-08-20.md
Meeting_02_2026-08-27.md
```

### รายงานความคืบหน้าและปัญหา

ใช้ติดตามสถานะงานประจำสัปดาห์ ได้แก่

- งานที่เสร็จแล้ว
- งานที่กำลังดำเนินการ
- งานที่ล่าช้า
- ปัญหาที่พบและแนวทางแก้ไข
- งานที่ต้องทำในสัปดาห์ถัดไป
- Link หรือรูปภาพหลักฐานการทำงาน

## 02_ออกแบบระบบและเว็บไซต์

รวมเอกสาร Requirement งานออกแบบระบบ และงาน UX/UI ไว้ในหมวดเดียวกัน

### Requirements

เก็บข้อกำหนดว่าระบบต้องทำอะไร ได้แก่

- Functional Requirements
- Non-functional Requirements
- User Stories
- Acceptance Criteria
- ข้อจำกัดของระบบ

### Diagrams

เก็บแผนภาพที่ใช้อธิบายโครงสร้างและการทำงานของระบบ ไม่จำเป็นต้องสร้างโฟลเดอร์ย่อยสำหรับทุก Diagram

ไฟล์ที่ควรมี:

```text
System_Overview.drawio
Use_Case_Diagram.drawio
Activity_Diagram.drawio
Database_ERD.drawio
Chat_Sequence_Diagram.drawio
RAG_Data_Flow.drawio
Deployment_Diagram.drawio
```

แต่ละ Diagram ควรเก็บทั้งไฟล์ต้นฉบับที่แก้ไขได้และไฟล์ `.png` หรือ `.pdf` สำหรับเปิดดู

### UI_UX

เก็บผลงานการออกแบบเว็บไซต์ ได้แก่

- User Flow
- Wireframe
- Figma Prototype
- Design System
- Responsive Design
- ผล Usability Test
- ภาพหน้าจอที่ Export จาก Figma

ควรเก็บทั้ง Link Figma และไฟล์ที่ Export แล้ว เพื่อป้องกันปัญหาสิทธิ์เข้าถึง Link

## 03_การพัฒนาและติดตั้ง

เก็บคำอธิบายทางเทคนิคและวิธีนำระบบขึ้นใช้งานจริง Source code หลักต้องเก็บใน GitHub ไม่ควรคัดลอกมาเก็บซ้ำใน Google Drive

### Technical_Document

อธิบายการทำงานภายในของระบบ ได้แก่

- Architecture
- Tech Stack และเหตุผลที่เลือก
- โครงสร้าง Source code
- Authentication
- RAG และ Vector Search
- Security
- ข้อจำกัดของระบบ

### API_and_Database

เก็บข้อมูลเกี่ยวกับ Backend และฐานข้อมูล ได้แก่

- รายการ API endpoints
- ตัวอย่าง Request และ Response
- Authentication ที่แต่ละ endpoint ต้องใช้
- Database schema
- ความสัมพันธ์ระหว่างตาราง
- วิธีสร้างและนำเข้าข้อมูลหลักสูตร

### Deployment

เก็บขั้นตอนการนำระบบขึ้น Cloud ได้แก่

- Frontend บน Vercel
- Backend บน Render
- PostgreSQL และ pgvector บน Supabase
- การเชื่อมต่อ Groq API
- Environment variables ที่ต้องกำหนด
- CORS และ HTTPS
- Health check
- วิธี Redeploy และ Rollback
- วิธี Backup และ Restore

ห้ามเก็บ API key, password หรือไฟล์ `.env` ที่มีค่าจริงไว้ในโฟลเดอร์นี้

## 04_การทดสอบ

เก็บ Test Cases ผลการทดสอบ AI Evaluation และข้อผิดพลาดที่พบ

### Test_Cases_and_Results

รวม Test Plan, Test Cases และผลการทดสอบไว้ใน Google Sheet เดียว โดยใช้คอลัมน์ `Test Type` แยกประเภท Unit, Integration และ End-to-End

ข้อมูลที่ควรมี:

| Test ID | Test Type | Module | กรณีทดสอบ | ผลที่คาดหวัง | ผลจริง | สถานะ |
|---|---|---|---|---|---|---|
| TC-001 | Integration | Auth | เข้าสู่ระบบด้วยข้อมูลถูกต้อง | เข้าสู่ระบบสำเร็จ | เข้าสู่ระบบสำเร็จ | Pass |
| TC-002 | E2E | Chatbot | ถามข้อมูลจากเอกสาร | ตอบพร้อมแหล่งอ้างอิง | รอทดสอบ | Pending |

### AI_Evaluation

เก็บหลักฐานการประเมินคุณภาพระบบ RAG และ Chatbot ได้แก่

- ชุดคำถามทดสอบ
- คำตอบที่คาดหวังและคำตอบจริง
- Retrieval score
- Answer accuracy
- Not-found detection
- Out-of-scope detection
- Hallucination rate
- Response time
- ผลก่อนและหลังปรับปรุงระบบ

### Bug_Reports

เก็บข้อผิดพลาดและสถานะการแก้ไข แต่ละรายการควรมี

- Bug ID และชื่อปัญหา
- ระดับความรุนแรง
- ขั้นตอนทำให้เกิดปัญหา
- ผลที่คาดหวังและผลที่เกิดขึ้นจริง
- Error log หรือ Screenshot
- ผู้รับผิดชอบ
- สถานะการแก้ไข
- ผล Regression Test

## 05_รายงานและนำเสนอ

เก็บเอกสารและสื่อที่ใช้ส่งอาจารย์หรือนำเสนอผลงาน

### Final_Report

เก็บรายงานโครงงานฉบับร่างและฉบับสมบูรณ์ เช่น

- บทที่ 1 บทนำ
- บทที่ 2 ทฤษฎีและงานที่เกี่ยวข้อง
- บทที่ 3 การวิเคราะห์และออกแบบ
- บทที่ 4 การพัฒนาและทดสอบ
- บทที่ 5 สรุปผลและข้อเสนอแนะ
- บรรณานุกรมและภาคผนวก

### User_Manual

คู่มือสำหรับผู้ใช้งานทั่วไป ได้แก่

- วิธีสมัครและเข้าสู่ระบบ
- วิธีกรอกแบบสอบถาม
- วิธีค้นหาหลักสูตร
- วิธีรับคำแนะนำ
- วิธีใช้ Chatbot
- วิธีดูแหล่งอ้างอิง
- วิธีแก้ปัญหาเบื้องต้น

### Presentation

เก็บสไลด์ที่ใช้ในแต่ละช่วง ได้แก่

- Proposal Presentation
- Progress Presentation
- Final Presentation
- Poster หรือ Infographic

### Demo

เก็บสิ่งที่ใช้สำหรับสาธิตระบบ ได้แก่

- URL เว็บไซต์ Production
- บัญชีทดสอบสำหรับอาจารย์
- Demo Script และลำดับการนำเสนอ
- คำถามตัวอย่างสำหรับ Chatbot
- Checklist ก่อนสาธิต
- วิดีโอสาธิตสำรอง

ไม่ควรเขียนรหัสผ่านของบัญชีทดสอบลงในเอกสารที่เปิดเป็นสาธารณะ

## เอกสารขั้นต่ำที่ควรมี

1. รายละเอียดและขอบเขตโครงการ
2. แผนงานและการแบ่งหน้าที่สมาชิก
3. บันทึกการประชุม
4. Requirement Document
5. Figma Prototype
6. System Overview
7. Use Case Diagram
8. Database ER Diagram
9. RAG Data Flow
10. Test Cases และผลการทดสอบ
11. AI Evaluation
12. Technical Document
13. User Manual
14. Final Report
15. Final Presentation และ Demo Video

## แนวทางตั้งชื่อไฟล์

ใช้รูปแบบเดียวกันทั้งทีม:

```text
ประเภทเอกสาร_หัวข้อ_เวอร์ชัน_วันที่
```

ตัวอย่าง:

```text
Requirement_Document_v1.0_2026-08-20.docx
System_Overview_v1.1_2026-08-25.drawio
Test_Result_v1.0_2026-10-15.xlsx
Final_Report_v1.0_2026-11-20.pdf
```

หลีกเลี่ยงชื่อไฟล์ที่ไม่สื่อความหมาย เช่น `งานใหม่`, `ล่าสุด`, `final_final` หรือ `แก้แล้วจริงๆ`
