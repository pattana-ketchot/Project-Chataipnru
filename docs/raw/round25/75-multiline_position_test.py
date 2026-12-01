"""
ทดสอบว่า "ตำแหน่งภาษาไทยหลายบรรทัด" บันทึกผ่านหลังบ้านจริงแล้วเปิดกลับมาได้ครบ

เส้นทางที่ทดสอบ คือเส้นทางเดียวกับที่หน้าแอดมินและหน้าเว็บใช้จริง
  PUT  /site-admin/courses/{id}   หน้าแอดมินกดบันทึก
  GET  /site-admin/courses/{id}   หน้าแอดมินเปิดกลับมาแก้
  GET  /site/courses/{id}         หน้าเว็บสาธารณะแสดงการ์ดคณาจารย์

กันพลาด
  - หยุดทันทีถ้าไม่ได้ต่อกับฐานทดสอบ (ชื่อฐานต้องลงท้าย _test)
  - จำค่า detail เดิมไว้ แล้วคืนให้เหมือนเดิมเมื่อจบ ไม่ว่าจะผ่านหรือไม่
  - ไม่พิมพ์ token หรือค่าใน .env ลง log
"""
import json
import os
import sys
import uuid

sys.path.insert(0, "/app/backend")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.security import create_access_token  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

LINES = ["ผศ.", "ประธานสาขาวิชา", "อาจารย์ผู้รับผิดชอบหลักสูตร ฉบับ พ.ศ. 2566"]
POSITION = "\n".join(LINES)

fails = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(("ผ่าน  " if ok else "ตก    ") + label + (f"  — {detail}" if detail else ""))
    if not ok:
        fails.append(label)


db = SessionLocal()
dbname = db.execute(text("select current_database()")).scalar_one()
print(f"ฐานข้อมูลที่ต่ออยู่: {dbname}")
if not dbname.endswith("_test"):
    print("** หยุด ** ไม่ใช่ฐานทดสอบ")
    raise SystemExit(2)

# หลักสูตรที่ใช้ทดสอบ: แถวที่เผยแพร่และมีคณาจารย์อยู่แล้ว เพื่อให้เหมือนของจริงที่สุด
row = db.execute(text("""
    select id, title, detail from web.site_courses
    where is_published and detail ? 'faculty'
      and jsonb_array_length(coalesce(detail->'faculty', '[]'::jsonb)) > 0
    order by title limit 1
""")).mappings().first()
if row is None:
    row = db.execute(text("""
        select id, title, detail from web.site_courses
        where is_published order by title limit 1
    """)).mappings().first()
if row is None:
    print("** หยุด ** ฐานทดสอบไม่มีหลักสูตรให้ทดสอบ")
    raise SystemExit(2)

course_id = str(row["id"])
original = dict(row)
print(f"หลักสูตรที่ใช้ทดสอบ: {row['title']}  ({course_id})")

# ผู้ใช้ระดับผู้ดูแลที่อนุมัติแล้วในฐานทดสอบ — ใช้ token ที่ออกด้วยโค้ดของแอปเอง
staff = db.execute(text("""
    select id, email from users
    where role in ('admin', 'editor') and status = 'approved' and is_active
    order by role limit 1
""")).mappings().first()
if staff is None:
    print("** หยุด ** ฐานทดสอบไม่มีผู้ดูแลที่อนุมัติแล้ว")
    raise SystemExit(2)
print(f"ผู้ดูแลที่ใช้ยืนยันตัวตน: {staff['email']}")
headers = {"Authorization": "Bearer " + create_access_token(str(staff["id"]))}

client = TestClient(app)


def restore() -> None:
    s = SessionLocal()
    s.execute(text("update web.site_courses set detail = cast(:d as jsonb) where id = :i"),
              {"d": json.dumps(original["detail"], ensure_ascii=False)
                  if original["detail"] is not None else None,
               "i": course_id})
    s.commit()
    s.close()
    print("คืนค่า detail เดิมของแถวทดสอบแล้ว")


try:
    # ── 1. อ่านค่าเดิมผ่านเส้นทางของหน้าแอดมิน ───────────────────────────
    r = client.get(f"/site-admin/courses/{course_id}", headers=headers)
    check(r.status_code == 200, "GET /site-admin/courses/{id} อ่านค่าเดิมได้", f"HTTP {r.status_code}")
    before = r.json()
    detail = dict(before.get("detail") or {})
    faculty = list(detail.get("faculty") or [])
    if not faculty:
        faculty = [{"nameTh": "นางสาวทดสอบ ระบบ", "nameEn": "Test System"}]
    before_pos = faculty[0].get("positionTh")
    print(f"ตำแหน่งเดิมของคนแรก: {before_pos!r}")

    # ── 2. บันทึกตำแหน่งหลายบรรทัด (เหมือนหน้าแอดมินกดบันทึก) ──────────
    faculty[0] = {**faculty[0], "positionTh": POSITION}
    detail["faculty"] = faculty
    payload = {
        "title": before["title"],
        "title_en": before.get("title_en"),
        "description": before.get("description"),
        "logo_url": before.get("logo_url"),
        "careers": before.get("careers") or [],
        "detail": detail,
        "is_published": bool(before.get("is_published")),
        "course_id": before.get("course_id"),
    }
    r = client.put(f"/site-admin/courses/{course_id}", headers=headers, json=payload)
    check(r.status_code == 200, "PUT /site-admin/courses/{id} บันทึกสำเร็จ", f"HTTP {r.status_code}")

    saved = (r.json().get("detail") or {}).get("faculty", [{}])[0].get("positionTh")
    check(saved == POSITION, "คำตอบของ PUT คืนค่าตำแหน่งครบทุกบรรทัด",
          f"{saved!r}")

    # ── 3. เปิดกลับมาแก้ (หน้าแอดมินโหลดฟอร์มใหม่) ─────────────────────
    r = client.get(f"/site-admin/courses/{course_id}", headers=headers)
    check(r.status_code == 200, "GET /site-admin/courses/{id} หลังบันทึก", f"HTTP {r.status_code}")
    reopened = (r.json().get("detail") or {}).get("faculty", [{}])[0].get("positionTh")
    check(reopened == POSITION, "เปิดแก้ไขกลับมาได้ครบ 3 บรรทัด", f"{reopened!r}")
    check(reopened.count("\n") == 2 if isinstance(reopened, str) else False,
          "มีอักขระขึ้นบรรทัดใหม่ 2 ตัวจริงในค่าที่เก็บ",
          repr(reopened.count("\n")) if isinstance(reopened, str) else "ไม่ใช่ข้อความ")
    if isinstance(reopened, str):
        check(reopened.split("\n") == LINES, "แต่ละบรรทัดตรงกับที่กรอก",
              repr(reopened.split("\n")))

    # ── 4. หน้าเว็บสาธารณะ (ที่การ์ดคณาจารย์ใช้) ───────────────────────
    r = client.get(f"/site/courses/{course_id}")
    check(r.status_code == 200, "GET /site/courses/{id} (เส้นทางของหน้าเว็บ)", f"HTTP {r.status_code}")
    public = (r.json().get("detail") or {}).get("faculty", [{}])[0].get("positionTh")
    check(public == POSITION, "หน้าเว็บสาธารณะได้ค่าครบทุกบรรทัด", f"{public!r}")

    # ── 5. ค่าที่เก็บในฐานเป็นข้อความหลายบรรทัดจริง ไม่ใช่ \\n ที่ถูก escape ─
    raw = SessionLocal().execute(text("""
        select detail->'faculty'->0->>'positionTh' from web.site_courses where id = :i
    """), {"i": course_id}).scalar_one()
    check(raw == POSITION, "ค่าใน PostgreSQL เป็นข้อความหลายบรรทัดจริง", f"{raw!r}")

    # ── 6. ของเดิมที่เป็นบรรทัดเดียวต้องไม่เปลี่ยนพฤติกรรม ──────────────
    one_line = "อาจารย์ผู้รับผิดชอบหลักสูตร"
    faculty[0] = {**faculty[0], "positionTh": one_line}
    detail["faculty"] = faculty
    payload["detail"] = detail
    r = client.put(f"/site-admin/courses/{course_id}", headers=headers, json=payload)
    got = (r.json().get("detail") or {}).get("faculty", [{}])[0].get("positionTh")
    check(r.status_code == 200 and got == one_line,
          "ตำแหน่งบรรทัดเดียวยังบันทึกและอ่านกลับได้เหมือนเดิม", f"{got!r}")
finally:
    restore()

print()
print(f"สรุป: ตก {len(fails)} ข้อ" + ("" if not fails else " — " + " · ".join(fails)))
raise SystemExit(1 if fails else 0)
