"""ตรวจการเลือกฉบับตามปีที่ผู้เรียกระบุ — เส้นทาง /course-facts และผลกระทบต่อผู้เรียกอื่น

ที่แก้: services/web_compat.py::match_by_title
  · ชื่อที่ระบุปี → ใช้เล่มปีนั้นเท่านั้น
  · ชื่อที่ไม่ระบุปี → เลือกฉบับล่าสุด (พฤติกรรมเดิม)
  · ระบุปีที่ไม่มีเล่ม → ถือว่าจับคู่ไม่ได้ ไม่ถอยไปเล่มอื่น
"""
import sys
import urllib.parse

sys.path.insert(0, "/app/backend")
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.web_compat import match_by_title  # noqa: E402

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
MA = "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์"

print("\n── ก. /course-facts ตามปีที่ระบุ ──")
CASES = [
    (f"{MA} (พ.ศ. 2564)", "130 หน่วยกิต", "ระบุปี 2564 ต้องได้ของเล่ม 2564"),
    (f"{MA} (พ.ศ. 2569)", "124 หน่วยกิต", "ระบุปี 2569 ต้องได้ของเล่ม 2569"),
    ("คณิตศาสตร์", "124 หน่วยกิต", "ไม่ระบุปี → ฉบับล่าสุด (พฤติกรรมเดิม)"),
]
for title, want, why in CASES:
    r = client.get("/course-facts?title=" + urllib.parse.quote(title))
    got = r.json().get("credits") if r.status_code == 200 else f"HTTP {r.status_code}"
    check(got == want, f"{why}", str(got))

r = client.get("/course-facts?title=" + urllib.parse.quote(f"{MA} (พ.ศ. 2570)"))
body = r.json()
check(r.status_code == 200 and body == {},
      "ระบุปีที่ไม่มีเล่ม (2570) → ไม่คืนข้อมูลของปีอื่น", f"HTTP {r.status_code} {str(body)[:60]}")

print("\n── ข. สาขาอื่นที่ใช้เส้นทางเดียวกัน (ไม่ระบุปี) ต้องไม่เปลี่ยน ──")
for title, want in (("วิทยาการคอมพิวเตอร์", "130 หน่วยกิต"),
                    ("เทคโนโลยีสารสนเทศ", "130 หน่วยกิต"),
                    ("วิทยาศาสตร์เครื่องสำอาง", "130 หน่วยกิต"),
                    ("สาขาวิชาการประกอบอาหารและการบริการอาหาร", "128 หน่วยกิต"),
                    ("การแพทย์แผนไทยประยุกต์", "147 หน่วยกิต")):
    r = client.get("/course-facts?title=" + urllib.parse.quote(title))
    got = r.json().get("credits")
    check(got == want, f"/course-facts «{title}»", str(got))

print("\n── ค. ผู้เรียก match_by_title อีกสองเส้นทาง (ส่งชื่อไม่ระบุปี) ──")
sent = [{"id": "a", "title": "วิทยาการคอมพิวเตอร์"}, {"id": "b", "title": "เทคโนโลยีสารสนเทศ"},
        {"id": "c", "title": "คณิตศาสตร์"}]
matched, unmatched = match_by_title(db, sent)
check(len(matched) == 3 and not unmatched, "compare/recommend: จับคู่ได้ครบ 3 สาขา",
      f"จับคู่ได้ {len(matched)} · ไม่ได้ {len(unmatched)}")
titles = {m[0]["id"]: m[1].title for m in matched}
check("(พ.ศ. 2569)" in titles.get("c", ""), "คณิตศาสตร์ที่ไม่ระบุปี ยังได้ฉบับล่าสุด",
      titles.get("c", "")[-14:])

print("\n── ง. match_by_title กับชื่อที่ระบุปี ──")
for y, want_in in ((2564, "(พ.ศ. 2564)"), (2569, "(พ.ศ. 2569)")):
    m, u = match_by_title(db, [{"id": "x", "title": f"{MA} (พ.ศ. {y})"}])
    got = m[0][1].title if m else "(ไม่จับคู่)"
    check(want_in in got, f"ระบุ {y} → ได้เล่ม {y}", got[-14:])
m, u = match_by_title(db, [{"id": "x", "title": f"{MA} (พ.ศ. 2570)"}])
check(not m and len(u) == 1, "ระบุ 2570 ที่ไม่มีเล่ม → ไม่จับคู่ ไม่ถอยไปเล่มอื่น",
      f"จับคู่ได้ {len(m)} · ไม่ได้ {len(u)}")

print()
print(f"สรุป: ตก {len(fails)} ข้อ" + ("" if not fails else " — " + " · ".join(fails)))
raise SystemExit(1 if fails else 0)
