# ชุดไดอะแกรมสำหรับ eraser.io

6 ภาพที่ขึ้นสไลด์ แปลงจากต้นฉบับ PlantUML ใน `../slides/` มาเป็นไวยากรณ์ของ Eraser

## วิธีใช้

1. เปิด [app.eraser.io](https://app.eraser.io) สร้างไฟล์ใหม่
2. เลือกชนิดแผนภาพตามตารางข้างล่าง
3. เปิดไฟล์ `.eraser` ก๊อปทั้งไฟล์ วางในช่องโค้ดฝั่งซ้าย
4. ภาพจะขึ้นฝั่งขวา แล้วส่งออกเป็น PNG หรือ SVG

บรรทัดที่ขึ้นต้นด้วย `//` เป็นคอมเมนต์ วางไปด้วยได้ ไม่ขึ้นในภาพ

## ไฟล์

| ไฟล์ | ชนิดที่ต้องเลือกใน Eraser | ต้นฉบับ |
|---|---|---|
| `1-use-case.eraser` | Flowchart | `slides/use-case.puml` |
| `2-use-case-admin.eraser` | Flowchart | `slides/use-case-admin.puml` |
| `3-dfd-level0.eraser` | Flowchart | `slides/dfd-level0.puml` |
| `4-dfd-level1-p2.eraser` | Flowchart | `slides/dfd-level1-p2.puml` |
| `5-er-docs.eraser` | Entity Relationship Diagram | `slides/er-docs.puml` |
| `6-architecture.eraser` | Cloud Architecture | `slides/architecture.puml` |

## สิ่งที่ต่างจากต้นฉบับ PlantUML

Eraser ไม่มีแผนภาพชนิด Use Case แบบ UML ภาพที่ 1 กับ 2 จึงวาดเป็น Flowchart
กล่องรูปวงรีคือผู้ใช้ กรอบคือกลุ่มความสามารถ **ความหมายเหมือนเดิม แต่หน้าตาไม่ใช่ UML**
ถ้ารายงานต้องการ Use Case แบบ UML จริง ๆ ให้ใช้ PNG จาก PlantUML แทน

ข้อความบนเส้นและชื่อกล่องคัดลอกจากต้นฉบับ **ไม่ได้เขียนใหม่**

Eraser ไม่มีสัญลักษณ์ data store แบบ DFD ใช้ `shape: cylinder` แทน

## ถ้าภาพแน่นเกินไป

Eraser จัดวางให้เองเหมือน PlantUML สลับลำดับบรรทัดที่ประกาศกล่องจะเปลี่ยนการจัดวางได้
หรือย้ายกล่องด้วยมือในหน้าต่างขวาแล้วกดบันทึกตำแหน่ง

## ข้อควรรู้

ไฟล์พวกนี้เป็น **สำเนาเพื่อการนำเสนอ** ต้นฉบับที่ใช้ตรวจความถูกต้องคือ `.puml` ใน `../slides/`
ถ้าแก้ต้นฉบับแล้ว ต้องมาแก้ที่นี่ด้วย ไม่งั้นสองชุดจะไม่ตรงกัน

ชื่อไอคอน (`icon: user` · `icon: database`) ถ้า Eraser ไม่รู้จัก จะแสดงกล่องเปล่า ลบ `icon:` ออกได้เลย ไม่กระทบความหมาย
