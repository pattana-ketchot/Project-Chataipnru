from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor

root=Path('D:/workspace/course-advisor-system')
out=root/'output/pdf/sci-advisor-methods-mobile.pdf'
out.parent.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('Thai','C:/Windows/Fonts/LeelawUI.ttf'))
pdfmetrics.registerFont(TTFont('ThaiBold','C:/Windows/Fonts/LeelaUIb.ttf'))
W,H=360,600
c=canvas.Canvas(str(out),pagesize=(W,H))
c.setTitle('SCI Advisor - เทคโนโลยีสำหรับอ่านบนมือถือ')
c.setAuthor('SCI Advisor')
pages=[('01', 'ระบบนี้ใช้อะไร', [('h', 'SCI Advisor'), ('b', 'ระบบให้คำปรึกษาและแนะนำหลักสูตร'), ('b', 'คณะวิทยาศาสตร์และเทคโนโลยี'), ('b', 'มหาวิทยาลัยราชภัฏพระนคร'), ('gap', ''), ('h', 'แนวทางหลัก: RAG'), ('b', 'ค้นเอกสารที่เกี่ยวข้องก่อน'), ('b', 'แล้วให้โมเดลประกอบคำตอบจากหลักฐาน'), ('b', 'ไม่ได้เทรนหรือ fine-tune โมเดลเอง'), ('gap', ''), ('h', 'เทคโนโลยีระบบ'), ('b', 'Python + FastAPI : ให้บริการ API'), ('b', 'PostgreSQL + pgvector : เก็บและค้นข้อมูล'), ('b', 'Ollama : รันโมเดลในเซิร์ฟเวอร์'), ('b', 'Docker Compose : จัดการบริการ'), ('b', 'Caddy : รับคำขอเว็บและ HTTPS'), ('b', 'Oracle Cloud : เซิร์ฟเวอร์ที่ใช้งาน')]), ('02', 'โมเดลและหน้าที่', [('h', 'bge-m3'), ('b', 'แปลงข้อความเป็นเวกเตอร์ 1,024 มิติ'), ('b', 'ใช้ค้นเอกสารและคำนวณความใกล้เคียง'), ('b', 'รันผ่าน Ollama บนเซิร์ฟเวอร์'), ('gap', ''), ('h', 'Gemini'), ('b', 'ช่วยแยกเจตนา ตรวจหลักฐาน'), ('b', 'และเขียนคำตอบกับเหตุผลแนะนำ'), ('f', 'ตัวหลัก: gemini-3.5-flash-lite'), ('f', 'ตัวสำรอง: gemini-3.1-flash-lite'), ('f', '> gemini-3.5-flash > gemini-3.6-flash'), ('gap', ''), ('h', 'Qwen2.5 3B'), ('b', 'ตัวสำรองในเครื่องผ่าน Ollama'), ('b', 'ไม่ได้รับอนุญาตให้แทนทุกขั้น'), ('b', 'โดยเฉพาะคำตอบข้อเท็จจริงหลักสูตร'), ('b', 'log ที่ตรวจ 14 ก.ย. พบใช้ Gemini 3.1')]), ('03', 'เตรียมข้อมูลอย่างไร', [('h', '1. อ่านเอกสารหลักสูตร'), ('b', 'ใช้ PyMuPDF ดึงข้อความจาก PDF'), ('b', 'หน้าสแกนใช้ OCR ด้วย Gemini'), ('gap', ''), ('h', '2. ทำความสะอาดและแบ่งข้อความ'), ('b', 'แก้อักขระไทยและข้อความที่ผิดรูป'), ('b', 'แบ่งชิ้นละประมาณ 1,000 ตัวอักษร'), ('b', 'แต่ละชิ้นซ้อนทับกัน 150 ตัวอักษร'), ('gap', ''), ('h', '3. สร้างเวกเตอร์และเก็บลงฐานข้อมูล'), ('b', 'ใช้ bge-m3 แล้วเก็บใน pgvector'), ('gap', ''), ('h', 'จำนวนที่ตรวจจากฐานข้อมูล 14 ก.ย.'), ('b', '31 เอกสาร / 9,039 ชิ้นข้อความ'), ('b', 'รวม 7,068,470 ตัวอักษร'), ('b', 'ระบบแสดง 12 หลักสูตรปริญญาตรี'), ('b', 'และ 2 หลักสูตรบัณฑิตศึกษา')]), ('04', 'ตอบคำถามกับแนะนำสาขา', [('h', 'ถามข้อมูลหลักสูตร'), ('b', 'อ่านคำถามและบริบทที่คุยก่อนหน้า'), ('b', 'ระบุสาขาและปี > ค้นข้อความที่เกี่ยวข้อง'), ('b', 'ตรวจหลักฐาน > ประกอบคำตอบ'), ('gap', ''), ('h', 'การปรับล่าสุดที่ตรวจพบ'), ('b', 'ด่านตรวจหลักฐานคืนเหตุผลประกอบ'), ('b', 'พร้อมผลตัดสินว่าตอบได้หรือไม่ได้'), ('b', 'รองรับค้นหลายสาขาเพื่อเปรียบเทียบ'), ('gap', ''), ('h', 'แนะนำสาขา'), ('b', 'แปลงความสนใจเป็นเวกเตอร์'), ('b', 'คำนวณคะแนนชื่อและเนื้อหาหลักสูตร'), ('b', 'จัดอันดับ > ให้ Gemini อธิบายเหตุผล'), ('b', 'คะแนนมาจากสูตร ไม่ได้ให้โมเดลคิดเอง'), ('gap', ''), ('b', 'คำถามบางชนิดตอบจากกฎหรือแคช'), ('b', 'จึงไม่เรียกโมเดลใหม่ทุกคำถาม')]), ('05', 'บทพูดพรีและผลทดสอบ', [('b', '“โครงงานนี้ใช้เทคนิค RAG'), ('b', 'โดยค้นข้อมูลจากเอกสารหลักสูตรก่อน'), ('b', 'แล้วให้ Gemini ประกอบคำตอบ'), ('gap', ''), ('b', 'เราใช้ bge-m3 สร้างเวกเตอร์'), ('b', 'เก็บและค้นด้วย PostgreSQL กับ pgvector'), ('b', 'ส่วนการแนะนำสาขาใช้คะแนน'), ('b', 'ความใกล้เคียงของความสนใจกับหลักสูตร'), ('gap', ''), ('b', 'มีการตรวจหลักฐานและรักษาบริบท'), ('b', 'เพื่อลดคำตอบผิด แต่ยังต้องตรวจ'), ('b', 'ความถูกต้องกับเอกสารต้นทางครับ”'), ('gap', ''), ('h', 'ผลที่นำไปพูดต้องระบุรุ่น'), ('b', '116/118 คือผลรอบเก่า v16'), ('b', 'ไม่ใช่ผลรับรองรุ่นล่าสุด'), ('b', 'ไม่ควรพูดว่ารับประกันไม่มั่ว 100%')])]
for n,title,blocks in pages:
    c.setFillColor(HexColor('#F7F9FC'));c.rect(0,0,W,H,fill=1,stroke=0)
    c.setFillColor(HexColor('#2563EB'));c.rect(24,H-43,30,4,fill=1,stroke=0)
    c.setFont('Thai',10);c.setFillColor(HexColor('#64748B'));c.drawString(24,H-30,'SCI ADVISOR / โพยเทคโนโลยี')
    c.setFont('ThaiBold',22);c.setFillColor(HexColor('#0F172A'));c.drawString(24,H-80,title)
    y=H-114
    for kind,txt in blocks:
        if kind=='gap': y-=11;continue
        font='ThaiBold' if kind=='h' else 'Thai'
        size=16 if kind!='f' else 14
        width=pdfmetrics.stringWidth(txt,font,size)
        assert width<=W-48,(n,txt,width)
        c.setFont(font,size)
        c.setFillColor(HexColor('#1D4ED8') if kind=='f' else HexColor('#0F172A'))
        c.drawString(24,y,txt)
        y-=28 if kind=='h' else 25
    assert y>=40,(n,y)
    c.setFillColor(HexColor('#64748B'));c.setFont('Thai',9)
    c.drawString(24,24,'ตรวจโค้ดและเซิร์ฟเวอร์ / 14 ก.ย. 2569')
    c.drawRightString(W-24,24,n+' / 05')
    c.showPage()
c.save()
print(out)
