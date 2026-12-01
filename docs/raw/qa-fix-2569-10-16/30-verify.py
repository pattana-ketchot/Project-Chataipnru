"""ตรวจผลการแก้ของรอบนี้ในคอนเทนเนอร์ กับฐานทดสอบ

ครอบคลุม
  ก. ข้อมูลหน้าเว็บหลังแก้ (/site/courses) — ลิงก์เอกสาร ชื่ออังกฤษ ค่าใช้จ่าย
  ข. หน่วยกิตคณิตศาสตร์แยกตามฉบับ (program_facts)
  ค. ชื่อปริญญาการประกอบอาหาร และคำตอบค่าเทอมที่แชตใช้จริง
  ง. สาขาอื่นต้องไม่เปลี่ยน
"""
import json
import sys

sys.path.insert(0, "/app/backend")
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.program_names import program_facts  # noqa: E402
from app.services.tuition import answer as tuition_answer  # noqa: E402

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

client = TestClient(app)
IDS = {
    "สิ่งแวดล้อม": "a3fafaf6-98b7-4b16-9820-b317f2df092f",
    "แพทย์แผนไทย": "61dab43c-3bff-44ef-985a-efde94ba24c1",
    "คณิตศาสตร์": "3b104f6a-7d4b-4ec3-9b0b-c71316c78c37",
    "แอนิเมชัน": "f1ba7709-2c8b-489a-ad6a-8c9ea10e5c5b",
    "วิทยาการคอมพิวเตอร์": "20c3ca9c-ff08-4e0a-8685-f782fafdc580",
    "เครื่องสำอาง": "3ba89209-e915-4271-be19-36837a292d39",
    "การประกอบอาหาร": "1bda2d03-402a-4f64-b5b7-1291a9ea9cf7",
    "สาธารณสุข": "b64e613b-f14a-4bfd-8bf3-c047848dfeb2",
    "เทคโนโลยีอาหาร": "7a7e017a-e1bc-4722-bf88-6d070e3a09f5",
    "เกษตร": "eb3812e5-24ee-42f9-9448-bc538deb207f",
    "ชีวภาพ": "3aaea8f8-977f-4341-bdc1-7a0827f3ecb3",
    "ไอที": "3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7",
}
rows = {}
for k, cid in IDS.items():
    r = client.get(f"/site/courses/{cid}")
    assert r.status_code == 200, (k, r.status_code)
    rows[k] = r.json()

print("\n── ก. ข้อมูลหน้าเว็บหลังแก้ ──")
d = rows["คณิตศาสตร์"]["detail"]["documents"]
check(d[0]["url"].endswith("4d0f18fce1fa15aa3bb75940cfc0c9e48c7216a38eee4b289b8f1fff1d91d686.pdf"),
      "คณิตศาสตร์: ลิงก์ 2564 ชี้ไฟล์ ma64", d[0]["url"][-24:])
check(d[0]["url"] != d[1]["url"], "คณิตศาสตร์: สองลิงก์ไม่ใช่ไฟล์เดียวกันแล้ว")
check(d[0]["size"] == "1.7 MB", "คณิตศาสตร์: ขนาดไฟล์ 2564", d[0]["size"])
check(d[1]["url"].endswith("755613494128a0fa40e67608980195d0a9b0639ea5a53ed1a9c0481824d1e756.pdf"),
      "คณิตศาสตร์: ลิงก์ 2569 ไม่ถูกแตะ")
check(rows["ไอที"]["title_en"] == "Information Technology", "ไอที: ชื่ออังกฤษ", rows["ไอที"]["title_en"])
check(rows["ชีวภาพ"]["title_en"] == "Biological Product Technology and Entrepreneurship",
      "ชีวภาพ: ชื่ออังกฤษ", rows["ชีวภาพ"]["title_en"])
sd = rows["สาธารณสุข"]["detail"]
check("tuition_per_semester" not in sd and "tuition_total" not in sd,
      "สาธารณสุข: ไม่มีข้อความงบประมาณในช่องค่าเล่าเรียนแล้ว", str(sorted(sd)))
gd = rows["เกษตร"]["detail"]
check(gd.get("tuition_per_semester") == "12,000 บาท", "เกษตร: ค่าเล่าเรียนมีหน่วย",
      str(gd.get("tuition_per_semester")))
check(gd.get("tuition_total") == "ประมาณ 96,000 บาท", "เกษตร: ยอดรวมมีคำว่าประมาณ",
      str(gd.get("tuition_total")))
check(rows["วิทยาการคอมพิวเตอร์"]["detail"].get("tuition_total") == "ประมาณ 96,000 บาท",
      "วิทยาการคอมพิวเตอร์: เติมยอดรวมแล้ว",
      str(rows["วิทยาการคอมพิวเตอร์"]["detail"].get("tuition_total")))
check("tuition_total" not in rows["แอนิเมชัน"]["detail"],
      "แอนิเมชัน: เว้นยอดรวมไว้ (ต้นทางไม่ได้ให้)")
check(rows["แพทย์แผนไทย"]["detail"].get("tuition_total") == "ประมาณ 240,000 บาท",
      "แพทย์แผนไทย: ยอดรวมมีคำว่าประมาณ")
n96 = [k for k in IDS if (rows[k]["detail"].get("tuition_total") == "ประมาณ 96,000 บาท")]
check(len(n96) == 9, "สาขาที่ยอดรวมเป็น ประมาณ 96,000 บาท ต้องมี 9 สาขา", str(len(n96)))
env = rows["สิ่งแวดล้อม"]["detail"]["documents"]
check(env[0]["name"].startswith("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม"),
      "สิ่งแวดล้อม: ชื่อเอกสาร 2560 ตามปก PDF", env[0]["name"][:52])
check(env[1]["name"].endswith("(ฉบับเต็ม).pdf") and env[2]["name"].endswith("(ฉบับสรุป).pdf"),
      "สิ่งแวดล้อม: เอกสาร 2565 อีกสองฉบับไม่ถูกแตะ")

print("\n── ข. หน่วยกิตคณิตศาสตร์แยกตามฉบับ ──")
for title, want in (("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)", "130 หน่วยกิต"),
                    ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2569)", "124 หน่วยกิต"),
                    ("คณิตศาสตร์", "130 หน่วยกิต")):
    got = program_facts(title).get("credits")
    check(got == want, f"program_facts({title[-12:]}) = {want}", str(got))
for title, want in (("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาการคอมพิวเตอร์ (พ.ศ. 2566)", "130 หน่วยกิต"),
                    ("หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาเทคโนโลยีสารสนเทศ (พ.ศ. 2566)", "130 หน่วยกิต")):
    got = program_facts(title).get("credits")
    check(got == want, f"สาขาอื่นไม่เปลี่ยน: {title[-28:-10]}", str(got))

print("\n── ค. ชื่อปริญญาและคำตอบค่าเทอมที่แชตใช้ ──")
f = program_facts("หลักสูตรศิลปศาสตรบัณฑิต สาขาวิชาการประกอบอาหารและการบริการอาหาร (พ.ศ. 2569)")
check(f.get("degree") == "ศศ.บ. 4 ปี", "course-facts: ชื่อปริญญาการประกอบอาหาร", str(f.get("degree")))
a = tuition_answer("ค่าเทอมสาขาการประกอบอาหารและการบริการอาหารเท่าไร")
check("ศศ.บ. 4 ปี" in a, "คำตอบค่าเทอม: แสดง ศศ.บ.")
check("ศิลปศาสตรบัณฑิต" in a and "วท.บ." in a,
      "คำตอบค่าเทอม: บอกที่มาของชื่อปริญญาและข้อขัดแย้งกับตาราง")
check("12,000" in a, "คำตอบค่าเทอม: อัตราค่าเทอมยังเป็น 12,000")
print("   ── คำตอบเต็ม ──")
for line in a.split("\n"):
    print("   | " + line)

print("\n── ง. สาขาอื่นต้องไม่เปลี่ยน ──")
b = tuition_answer("ค่าเทอมสาขาคณิตศาสตร์เท่าไร")
check("วท.บ. 4 ปี" in b, "คณิตศาสตร์: ยังเป็น วท.บ.")
check("ชื่อปริญญาอ้างจาก" not in b, "คณิตศาสตร์: ไม่มีบรรทัดหมายเหตุเพิ่มมา")
c = tuition_answer("ค่าเทอมแพทย์แผนไทยประยุกต์")
check("30,000" in c and "พทป.บ." in c, "แพทย์แผนไทย: คำตอบเหมือนเดิม")

print()
print(f"สรุป: ตก {len(fails)} ข้อ" + ("" if not fails else " — " + " · ".join(fails)))
raise SystemExit(1 if fails else 0)
