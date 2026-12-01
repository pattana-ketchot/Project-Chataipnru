from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor

root=Path('D:/workspace/course-advisor-system')
out=root/'output/pdf/sci-advisor-formulas-mobile.pdf'
out.parent.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('Thai','C:/Windows/Fonts/LeelawUI.ttf'))
pdfmetrics.registerFont(TTFont('ThaiBold','C:/Windows/Fonts/LeelaUIb.ttf'))
W,H=360,600
c=canvas.Canvas(str(out),pagesize=(W,H))
c.setTitle('SCI Advisor - สูตรคำนวณสำหรับอ่านบนมือถือ')
c.setAuthor('SCI Advisor')
pages=[
('01','ความใกล้เคียงของข้อความ',[
('h','cosine similarity'),
('f','sim(q, d) = (q · d) / (||q|| × ||d||)'),
('b','q = เวกเตอร์คำถามหรือความสนใจ'),
('b','d = เวกเตอร์ข้อความหลักสูตร'),
('b','q · d = ผลรวมการคูณค่าทีละมิติ'),
('b','||q|| และ ||d|| = ความยาวเวกเตอร์'),
('gap',''),
('b','bge-m3 แปลงข้อความเป็นเวกเตอร์'),
('b','ขนาด 1,024 มิติ แล้วนำมาเทียบกัน'),
('b','คะแนนยิ่งสูง ความหมายยิ่งใกล้กัน'),
('gap',''),
('h','ใช้ค้นเอกสารด้วย'),
('f','similarity = 1 - cosine distance'),
('b','ระบบค้นชิ้นข้อความที่เกี่ยวข้อง'),
('b','ก่อนส่งหลักฐานให้โมเดลเขียนคำตอบ'),
]),
('02','คะแนนจัดอันดับสาขา',[
('h','เฉลี่ยเนื้อหาที่ตรงที่สุด 5 ชิ้น'),
('f','C = (s1 + s2 + ... + sm) / m'),
('b','m คือจำนวนชิ้นที่เลือก ไม่เกิน 5'),
('b','ถ้ามีน้อยกว่า 5 ใช้เท่าที่มี'),
('gap',''),
('h','รวมกับคะแนนชื่อหลักสูตร'),
('f','S = 0.5C + 0.5T'),
('b','C = คะแนนเฉลี่ยเนื้อหา'),
('b','T = ความใกล้เคียงชื่อหลักสูตร'),
('b','S = คะแนนรวมที่ใช้เรียงอันดับ'),
('gap',''),
('h','ตัวอย่างสมมติ'),
('b','เนื้อหา: 0.70, 0.68, 0.66, 0.64, 0.62'),
('b','เฉลี่ย C = 0.66 และชื่อ T = 0.64'),
('f','S = 0.5(0.66) + 0.5(0.64) = 0.65'),
('b','น้ำหนัก 50:50 ผู้พัฒนากำหนดไว้'),
]),
('03','คัดสาขาที่ใกล้อันดับแรก',[
('h','เกณฑ์สำหรับคำแนะนำในแชท'),
('f','S >= Smax - 0.04'),
('b','Smax = คะแนนสาขาอันดับแรก'),
('b','เก็บสาขาที่คะแนนห่างไม่เกิน 0.04'),
('gap',''),
('h','ตัวอย่างสมมติ'),
('b','อันดับแรกได้ 0.65'),
('f','เกณฑ์ขั้นต่ำ = 0.65 - 0.04 = 0.61'),
('b','สาขา A ได้ 0.65 : ผ่านเกณฑ์'),
('b','สาขา B ได้ 0.63 : ผ่านเกณฑ์'),
('b','สาขา C ได้ 0.54 : ไม่ผ่านเกณฑ์'),
('gap',''),
('b','จึงไม่ต้องเติมให้ครบ 3 สาขาทุกครั้ง'),
('b','ยังต้องตรวจหลักฐานและเหตุผลประกอบ'),
('b','กรองสาขาที่ไม่เปิด และรวมฉบับต่างปี'),
('b','ของสาขาเดียวกันก่อนแสดงผล'),
]),
('04','แปลงคะแนนเป็นเปอร์เซ็นต์',[
('h','สูตรของฟิลด์ match_percent'),
('f','P = ((S - 0.35) / (0.72 - 0.35)) × 100'),
('b','ปัดเป็นจำนวนเต็ม แล้วคุมค่า 0 ถึง 100'),
('b','ค่าต่ำกว่า 0 ใช้ 0; เกิน 100 ใช้ 100'),
('gap',''),
('h','ตัวอย่างสมมติ: S = 0.65'),
('f','P = (0.30 / 0.37) × 100'),
('f','P ≈ 81%'),
('gap',''),
('h','ความหมายที่ต้องพูดให้ถูก'),
('b','81% คือคะแนนความใกล้เคียง'),
('b','ที่ปรับสเกลเพื่อแสดงผล'),
('b','ไม่ใช่โอกาสสอบติด ได้งาน'),
('b','หรือความน่าจะเป็นที่จะเรียนสำเร็จ'),
('b','ข้อความแนะนำในแชทไม่แสดงค่านี้'),
]),
('05','ประโยคไว้พูดตอนพรี',[
('b','“ระบบใช้ cosine similarity'),
('b','วัดความใกล้เคียงระหว่างความสนใจ'),
('b','ของผู้ใช้กับข้อมูลหลักสูตร'),
('gap',''),
('b','โดยเฉลี่ยคะแนนข้อความที่ตรงที่สุด'),
('b','ห้าชิ้น แล้วรวมกับคะแนนชื่อหลักสูตร'),
('b','ในสัดส่วนเนื้อหา 50% และชื่อ 50%'),
('gap',''),
('b','จากนั้นเรียงอันดับ และคัดสาขา'),
('b','ที่คะแนนใกล้กับอันดับแรก'),
('gap',''),
('b','ส่วน Gemini อธิบายเหตุผลจากหลักฐาน'),
('b','ไม่ได้เป็นผู้คิดคะแนนจัดอันดับครับ”'),
('gap',''),
('h','จำสั้น ๆ'),
('f','เวกเตอร์ > เฉลี่ย 5 ชิ้น > รวม 50:50'),
('f','> คัดระยะ 0.04 > อธิบายจากเอกสาร'),
])]
for n,title,blocks in pages:
    c.setFillColor(HexColor('#F7F9FC'));c.rect(0,0,W,H,fill=1,stroke=0)
    c.setFillColor(HexColor('#2563EB'));c.rect(24,H-43,30,4,fill=1,stroke=0)
    c.setFont('Thai',10);c.setFillColor(HexColor('#64748B'));c.drawString(24,H-30,'SCI ADVISOR / โพยสูตรคำนวณ')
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
    c.drawString(24,24,'อิงโค้ด program_match.py / 14 ก.ย. 2569')
    c.drawRightString(W-24,24,n+' / 05')
    c.showPage()
c.save()
print(out)
