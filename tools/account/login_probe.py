"""
ทดสอบล็อกอินกับ /auth/login — รันในคอนเทนเนอร์ backend

    python login_probe.py <อีเมล>

รับรหัสผ่านแบบซ่อน ไม่รับผ่าน argv จึงไม่ติดอยู่ใน shell history หรือ ps
รายงานแค่สถานะ HTTP และความยาว token ไม่พิมพ์ค่า token และไม่พิมพ์รหัสผ่าน
"""
import getpass
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx

BASE = "http://127.0.0.1:8000"

email = sys.argv[1] if len(sys.argv) > 1 else ""
if not email:
    raise SystemExit("ใช้: python login_probe.py <อีเมล>")

password = getpass.getpass(f"รหัสผ่านของ {email} (ไม่ขึ้นจอ): ")

try:
    r = httpx.post(f"{BASE}/auth/login", json={"email": email, "password": password}, timeout=30)
finally:
    del password

print(f"HTTP {r.status_code}")

if r.status_code == 200:
    try:
        data = r.json()
    except ValueError:
        raise SystemExit("ได้ 200 แต่ body ไม่ใช่ JSON")
    for key in ("access_token", "refresh_token"):
        value = data.get(key) or ""
        print(f"  {key} : <ยาว {len(value)} ตัวอักษร>" if value else f"  {key} : <ไม่มี>")
    print("ล็อกอินผ่าน")
else:
    try:
        print(f"  detail: {r.json().get('detail')}")
    except ValueError:
        print(f"  body ไม่ใช่ JSON ({len(r.text)} ตัวอักษร)")
    print("ล็อกอินไม่ผ่าน")
    if r.status_code == 401:
        print("  401 เกิดได้จากสามอย่าง: ไม่พบอีเมลแบบตรงตัวพิมพ์ · รหัสไม่ตรง · is_active=False")
    if r.status_code == 404:
        print("  404 แปลว่าไม่มีเส้นทางนี้ ให้ตรวจว่ายิงถูกพอร์ตและถูกคอนเทนเนอร์")
