"""ตรวจผ่าน API จริงบนฐานทดสอบ — เส้นทางเดียวกับที่หน้าเว็บเรียก

  GET  /course-facts   หน่วยกิตคณิตศาสตร์ และชื่อปริญญาการประกอบอาหาร
  POST /chat-web       คำถามค่าเทอมสามสาขา (เส้นทางที่ Caddy แมปจาก /api/chat)

เรื่องฉบับของคณิตศาสตร์
----------------------
หลังแก้ `match_by_title` (16 ต.ค. 2569) เส้นทาง `/course-facts` เคารพปีที่ผู้เรียกระบุ
  ระบุ 2564 → 130 หน่วยกิต · ระบุ 2569 → 124 หน่วยกิต · ไม่ระบุปี → ฉบับล่าสุด (124)
รายละเอียดและกรณีปีที่ไม่มีเล่ม อยู่ในชุดทดสอบ 34-edition-verify.py

แคช
---
ล้างตาราง chat_answer_cache ของ **ฐานทดสอบ** ก่อนเริ่ม แล้วตรวจซ้ำตอนจบว่ายังว่าง
ทางลัดค่าเทอมตั้ง cacheable=False ไว้ คำตอบจึงไม่ถูกเก็บและไม่ถูกหยิบจากแคช
ถ้าจำนวนแถวขยับ แปลว่าคำตอบไม่ได้มาจากทางลัดค่าเทอม ให้ถือว่าการทดสอบไม่ผ่าน
"""
import sys
import urllib.parse

sys.path.insert(0, "/app/backend")
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.program_names import program_facts  # noqa: E402

fails = []


def check(ok, label, got=""):
    print(("ผ่าน  " if ok else "ตก    ") + label + (f"  — {got}" if got else ""))
    if not ok:
        fails.append(label)


db = SessionLocal()
name = db.execute(text("select current_database()")).scalar_one()
print("ฐานข้อมูล:", name)
if not name.endswith("_test"):
    raise SystemExit("** หยุด ** ไม่ใช่ฐานทดสอบ")

before = db.execute(text("select count(*) from public.chat_answer_cache")).scalar_one()
db.execute(text("delete from public.chat_answer_cache"))
db.commit()
print(f"ล้างแคชของฐานทดสอบแล้ว (เดิม {before} แถว)")

client = TestClient(app)

print("\n── ก. ชั้นข้อมูล: หน่วยกิตผูกกับฉบับ ──")
for title, want in (("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)", "130 หน่วยกิต"),
                    ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2569)", "124 หน่วยกิต"),
                    ("คณิตศาสตร์", "130 หน่วยกิต")):
    got = program_facts(title).get("credits")
    check(got == want, f"program_facts «{title[-20:]}»", str(got))

print("\n── ข. ชั้น API: /course-facts (เคารพปีที่ระบุ) ──")
CASES = [
    ("คณิตศาสตร์", "credits", "124 หน่วยกิต", "ชื่อที่หน้าเว็บส่งจริง ไม่ระบุปี → ฉบับล่าสุด"),
    ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)", "credits", "130 หน่วยกิต",
     "ระบุปี 2564 ต้องได้ของเล่ม 2564"),
    ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2569)", "credits", "124 หน่วยกิต", ""),
    ("สาขาวิชาการประกอบอาหารและการบริการอาหาร", "degree", "ศศ.บ. 4 ปี", "ชื่อที่หน้าเว็บส่งจริง"),
    ("วิทยาการคอมพิวเตอร์", "credits", "130 หน่วยกิต", "สาขาอื่นต้องไม่เปลี่ยน"),
    ("เทคโนโลยีสารสนเทศ", "credits", "130 หน่วยกิต", "สาขาอื่นต้องไม่เปลี่ยน"),
    ("วิทยาศาสตร์เครื่องสำอาง", "credits", "130 หน่วยกิต", "สาขาอื่นต้องไม่เปลี่ยน"),
]
for title, field, want, why in CASES:
    r = client.get("/course-facts?title=" + urllib.parse.quote(title))
    got = r.json().get(field) if r.status_code == 200 else f"HTTP {r.status_code}"
    check(got == want, f"{field} ของ «{title[-24:]}»" + (f" ({why})" if why else ""), str(got))

print("\n── ค. /chat-web คำถามค่าเทอม ──")


def ask(q):
    r = client.post("/chat-web", json={"messages": [{"role": "user", "content": q}]})
    assert r.status_code == 200, (q, r.status_code, r.text[:200])
    return r.text


a = ask("ค่าเทอมสาขาการประกอบอาหารและการบริการอาหารเท่าไร")
check("ศศ.บ. 4 ปี" in a, "การประกอบอาหาร: ชื่อปริญญาเป็น ศศ.บ.")
check("ชื่อปริญญาอ้างอิงหลักสูตร พ.ศ. 2569 ส่วนอัตราค่าเล่าเรียนอ้างอิงตารางค่าธรรมเนียม" in a,
      "การประกอบอาหาร: หมายเหตุฉบับย่อตรงตามที่กำหนด")
check("วท.บ." not in a, "การประกอบอาหาร: ไม่มี วท.บ. หลงเหลือในคำตอบ")
check("12,000" in a and "14,000" in a, "การประกอบอาหาร: อัตราค่าเทอมเดิม")
print("   ── คำตอบ (3 บรรทัดแรก) ──")
for line in a.split("\n")[:3]:
    print("   | " + line)

b = ask("ค่าเทอมสาขาคณิตศาสตร์เท่าไร")
check("วท.บ. 4 ปี" in b, "คณิตศาสตร์: ยังเป็น วท.บ.")
check("ชื่อปริญญาอ้างอิงหลักสูตร" not in b, "คณิตศาสตร์: ไม่มีบรรทัดหมายเหตุเพิ่มมา")
check("12,000" in b, "คณิตศาสตร์: อัตราค่าเทอมเดิม")

c = ask("ค่าเทอมสาขาการแพทย์แผนไทยประยุกต์เท่าไร")
check("พทป.บ." in c, "แพทย์แผนไทย: ยังเป็น พทป.บ.")
check("30,000" in c, "แพทย์แผนไทย: อัตราค่าเทอมเดิม")
check("ชื่อปริญญาอ้างอิงหลักสูตร" not in c, "แพทย์แผนไทย: ไม่มีบรรทัดหมายเหตุเพิ่มมา")

print("\n── ง. แคชของฐานทดสอบ ──")
after = SessionLocal().execute(text("select count(*) from public.chat_answer_cache")).scalar_one()
check(after == 0, "ไม่มีการเขียนแคชจากคำถามค่าเทอมทั้งสามข้อ", f"{after} แถว")

print()
print(f"สรุป: ตก {len(fails)} ข้อ" + ("" if not fails else " — " + " · ".join(fails)))
raise SystemExit(1 if fails else 0)
