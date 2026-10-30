"""
ตรวจเส้นทาง GET /site-sync/runs ผ่าน HTTP จริง — บนฐานทดสอบเท่านั้น

    python -m tests.test_site_sync_runs_route --database-url postgresql+psycopg://.../course_advisor_test

ความเสี่ยงที่ต้องปิด: /{staging_id} ประกาศไว้ด้วย ถ้าลำดับผิด คำว่า "runs"
จะถูกตีความเป็น uuid แล้วได้ 422 แทนรายการประวัติ
"""
import argparse
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.deps import rate_limiter, require_admin
from app.api.routes import site_sync as routes
from app.db.session import get_db

_ap = argparse.ArgumentParser()
_ap.add_argument("--database-url", required=True)
url = _ap.parse_args().database_url
if not url.rstrip("/").endswith("_test"):
    print("ปฏิเสธ — ต้องเป็นฐานทดสอบที่ลงท้ายด้วย _test")
    sys.exit(2)

engine = create_engine(url, future=True)
Session = sessionmaker(bind=engine, future=True)


class FakeAdmin:
    email = "route-check@example.com"
    role = "admin"


def _db():
    db = Session()
    try:
        yield db
    finally:
        db.close()


app = FastAPI()
app.include_router(routes.router)
app.dependency_overrides[get_db] = _db
app.dependency_overrides[require_admin] = lambda: FakeAdmin()
app.dependency_overrides[rate_limiter] = lambda: None

guarded = FastAPI()
guarded.include_router(routes.router)
guarded.dependency_overrides[get_db] = _db

c = TestClient(app)
g = TestClient(guarded, raise_server_exceptions=False)
fails = []


def check(no, name, cond, detail=""):
    if cond:
        print(f"  ผ่าน  ข้อ {no} {name}")
    else:
        fails.append(no)
        print(f"  ไม่ผ่าน ข้อ {no} {name} — {detail}")


r = c.get("/site-sync/runs")
check(1, "GET /site-sync/runs ตอบ 200 ไม่ใช่ 422", r.status_code == 200,
      f"{r.status_code} {r.text[:120]}")
rows = r.json() if r.status_code == 200 else []
check(2, "คืนรายการเป็น list", isinstance(rows, list), type(rows))
check(3, "มีรอบที่บันทึกไว้จากการทดสอบก่อนหน้า", len(rows) > 0, len(rows))
if rows:
    keys = set(rows[0])
    need = {"id", "started_at", "finished_at", "ran_by", "ok", "reason",
            "pages_ok", "pages_failed", "inserted", "skipped", "details"}
    check(4, "ช่องครบตามที่หน้าแอดมินใช้", need <= keys, need - keys)
    check(5, "เรียงรอบล่าสุดขึ้นก่อน",
          all(rows[i]["started_at"] >= rows[i + 1]["started_at"]
              for i in range(len(rows) - 1)),
          [r_["started_at"] for r_ in rows[:3]])
    dry = [x for x in rows if x["details"].get("dry_run")]
    check(6, "แยกรอบ dry-run ออกจากรอบจริงได้", len(dry) > 0, len(dry))
    busy = [x for x in rows if x["ok"] is False]
    check(7, "เก็บรอบที่ไม่สำเร็จไว้ด้วย ไม่ใช่เฉพาะรอบที่สำเร็จ", len(busy) > 0, len(busy))

check(8, "จำกัดจำนวนด้วย limit ได้", c.get("/site-sync/runs?limit=1").json().__len__() == 1)
check(9, "ไม่ใช่ผู้ดูแลเข้าไม่ได้", g.get("/site-sync/runs").status_code in (401, 403),
      g.get("/site-sync/runs").status_code)
check(10, "/{staging_id} ยังทำงาน (uuid ที่ไม่มีจริง = 404)",
      c.get("/site-sync/00000000-0000-0000-0000-000000000000").status_code == 404,
      c.get("/site-sync/00000000-0000-0000-0000-000000000000").status_code)

print("\nผ่านทั้งหมด" if not fails else f"\nไม่ผ่าน: {fails}")
sys.exit(1 if fails else 0)
