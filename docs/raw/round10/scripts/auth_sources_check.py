"""
ตรวจแหล่งอ้างอิงผ่าน /chat ที่ "ตรวจสิทธิ์" จริง — รันในคอนเทนเนอร์ backend

ทำไมไม่ยิงผ่านโดเมน: Caddy ตั้ง `handle /api/chat` ให้ rewrite ไป `/chat-web`
ซึ่งเป็นช่องสาธารณะที่คืนข้อความล้วน · เส้นทาง `/chat` ที่ต้องมี bearer token และคืน
JSON พร้อมช่อง source/sources จึงถูกบังอยู่หลัง rewrite นั้น การตรวจสิทธิ์และ sources
จึงยิงเข้า backend ตรงในเครือข่ายของคอนเทนเนอร์

ความปลอดภัย: ออก token ให้ "ผู้ใช้ที่มีอยู่แล้ว" ด้วยฟังก์ชันเดิมของระบบ
ไม่สร้างบัญชี ไม่แก้ role/status ไม่แตะรหัสผ่าน และ **ไม่พิมพ์ token หรืออีเมลลงผล**
"""
from __future__ import annotations

import json
import os
import time
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import create_engine, text

from app.core.security import create_access_token

BASE = "http://localhost:8000"
PASS = FAIL = 0


def chk(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  [ผ่าน] {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  [ตก]  {name}" + (f" — {detail}" if detail else ""))


def post(message: str, token: str | None, retry: bool = True) -> tuple[int, dict]:
    req = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"message": message}).encode("utf-8"),
        headers={"content-type": "application/json",
                 **({"authorization": "Bearer " + token} if token else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        # ด่านจำกัดอัตราคือ "บริการขัดข้องชั่วคราว" ไม่ใช่เนื้อหาผิด — รอแล้วลองอีกครั้ง
        if e.code == 429 or "ถี่เกินไป" in body:
            if retry:
                print("    (ถูกจำกัดอัตรา — รอ 65 วินาทีแล้วลองอีกครั้ง)")
                time.sleep(65)
                return post(message, token, retry=False)
            return 429, {"detail": body}
        return e.code, {"detail": body}


def src_text(d: dict) -> str:
    out = []
    for s in d.get("sources") or ([d["source"]] if d.get("source") else []):
        out.append(f"{s.get('file') or s.get('source_filename') or s.get('filename')}"
                   f" หน้า {s.get('page_start')}")
    return "; ".join(out) or "(ไม่มี)"


eng = create_engine(os.environ["DATABASE_URL"], future=True)
with eng.begin() as c:
    uid = c.execute(text("SELECT id FROM users WHERE is_active ORDER BY created_at LIMIT 1")).scalar()
if uid is None:
    print("** หยุด ** ไม่พบผู้ใช้ที่ใช้งานอยู่ในระบบ")
    raise SystemExit(1)
print("  ใช้บัญชีผู้ใช้ที่มีอยู่แล้วหนึ่งราย (ไม่แสดงอีเมลและไม่แสดง token)")
token = create_access_token(str(uid))

print("== ก. ต้องมี token จริงถึงจะเรียกได้ ==")
code, body = post("วิชา 4121202 ชื่อว่าอะไร", None)
chk("ไม่ส่ง token ต้องถูกปฏิเสธ 401", code == 401, f"ได้ HTTP {code}")
code, body = post("วิชา 4121202 ชื่อว่าอะไร", "not-a-real-token")   # ASCII เท่านั้น — HTTP header รับ latin-1
chk("token ปลอมต้องถูกปฏิเสธ 401", code == 401, f"ได้ HTTP {code}")

CASES = [
    ("วิชา 4121202 ชื่อว่าอะไร", "cs66.pdf", 16, "การเขียนโปรแกรมภาษาคอมพิวเตอร์"),
    ("วิชา 4121204 มีวิชาบังคับก่อนอะไร", "cs66.pdf", 40, "4121202"),
    ("จบคณิตศาสตร์ไปทำงานอะไรได้บ้าง", "ma64.pdf", 7, "นักวิชาการด้านคณิตศาสตร์"),
]
print("== ข. คำตอบและแหล่งอ้างอิงจาก /chat (มี token) ==")
for q, fname, page, need in CASES:
    time.sleep(4)   # กันชนเพดานจำกัดอัตรา 20 คำขอ/นาที/IP
    code, d = post(q, token)
    print(f"  ถาม: {q}")
    print(f"    HTTP {code} · status={d.get('status')} · ตอบ: {(d.get('reply') or '')[:150]}")
    print(f"    sources: {src_text(d)} · citations={len(d.get('citations') or [])}")
    if srcs0 := (d.get("sources") or []):
        print(f"    คีย์ในช่อง sources: {sorted(srcs0[0].keys())}")
    chk(f"HTTP 200 — {q[:28]}", code == 200, f"ได้ {code}")
    chk(f"เนื้อหามี {need[:24]}", need in (d.get("reply") or ""))
    srcs = d.get("sources") or ([d["source"]] if d.get("source") else [])
    names = {s.get("file") or s.get("source_filename") or s.get("filename") for s in srcs}
    pages = {s.get("page_start") for s in srcs}
    chk(f"ที่มาอ้าง {fname}", fname in names, f"ได้ {names or '(ไม่มี)'}")
    chk(f"ที่มาอ้างหน้า {page}", page in pages, f"ได้ {pages or '(ไม่มี)'}")
    chk("คำตอบจากฐานหลักสูตรไม่มี citations", not (d.get("citations") or []),
        f"citations={len(d.get('citations') or [])}")

print()
print(f"สรุป: ผ่าน {PASS} · ตก {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
