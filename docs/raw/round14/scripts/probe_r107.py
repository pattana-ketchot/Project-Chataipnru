"""วัดอัตราของข้อ r1-07 ซ้ำหลายรอบ — ขั้นที่โมเดลตัดสินต้องรายงานเป็นอัตรา ไม่ใช่ผลรันเดียว

รันในคอนเทนเนอร์ของ image ที่จะปล่อย (ไม่ซ้อนโค้ด) ปิดแคชด้วยการสลับฟังก์ชัน ไม่แตะฐาน
"""
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import chat as C  # noqa: E402

C.cache_lookup = lambda db, q, v: None
C.cache_store = lambda *a, **k: None
CLIENT = TestClient(app)

Q = "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร"
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
PAGES = re.compile(r"([a-z0-9_]+\.pdf) หน้า (\d+)")

tally = {"มี ปวส": 0, "มี ปริญญาตรี": 0, "มี จำคุก": 0, "อ้างหน้า 161": 0,
         "สถานะรองรับบางส่วน": 0, "ไม่มีบรรทัดที่มา": 0}
for i in range(1, ROUNDS + 1):
    t0 = time.perf_counter()
    r = CLIENT.post("/chat-web", json={"messages": [{"role": "user", "content": Q}]})
    took = time.perf_counter() - t0
    body = r.text.strip()
    cited = PAGES.findall(body)
    line = next((ln for ln in body.splitlines() if "ที่มา" in ln or "หน้าที่ใกล้เคียง" in ln), "")
    print("-" * 95)
    print(f"[{i}/{ROUNDS}] {took:.2f}s · รหัสสถานะ {r.status_code}")
    print("  คำตอบ:", " ".join(body.split())[:300])
    print("  หน้าที่อ้าง:", cited, "| บรรทัดสถานะ:", line[:110])
    tally["มี ปวส"] += ("ปวส" in body)
    tally["มี ปริญญาตรี"] += ("ปริญญาตรี" in body)
    tally["มี จำคุก"] += ("จำคุก" in body)
    tally["อ้างหน้า 161"] += any(p == "161" for _f, p in cited)
    tally["สถานะรองรับบางส่วน"] += ("รองรับบางส่วน" in body or "ยังยืนยันคำตอบไม่ได้" in body)
    tally["ไม่มีบรรทัดที่มา"] += (not cited)
    time.sleep(4)   # ด่านจำกัดอัตรา 20 คำขอ/นาที/IP

print("=" * 95)
print(f"สรุปจาก {ROUNDS} รอบ")
for k, v in tally.items():
    print(f"  {k}: {v}/{ROUNDS}")
