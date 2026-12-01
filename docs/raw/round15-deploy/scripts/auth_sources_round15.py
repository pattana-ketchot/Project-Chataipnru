"""
ตรวจว่า /chat ที่ "ตรวจสิทธิ์" ส่งช่อง sources ได้ — รันในคอนเทนเนอร์ backend ของ production

ทำไมไม่ยิงผ่านโดเมน: Caddy ตั้ง `handle /api/chat` ให้ rewrite ไป `/chat-web` ซึ่งเป็นช่อง
สาธารณะที่คืนข้อความล้วน · เส้นทาง `/chat` ที่ต้องมี bearer token และคืน JSON พร้อมช่อง
source/sources จึงถูกบังอยู่หลัง rewrite นั้น จึงต้องยิงเข้า backend ตรงในคอนเทนเนอร์

ความปลอดภัย: ออก token ให้ "ผู้ใช้ที่มีอยู่แล้ว" ด้วยฟังก์ชันเดิมของระบบ ไม่สร้างบัญชี
ไม่แก้ role/status ไม่แตะรหัสผ่าน และ **ไม่พิมพ์ token หรืออีเมลลงผล**
"""
from __future__ import annotations

import json
import os
import sys
import time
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


def post(message: str, token: str | None, retry: bool = True):
    req = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"message": message}).encode("utf-8"),
        headers={"content-type": "application/json",
                 **({"authorization": "Bearer " + token} if token else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        if (e.code == 429 or "ถี่เกินไป" in body) and retry:
            print("    (ถูกจำกัดอัตรา — รอ 65 วินาทีแล้วลองอีกครั้ง)")
            time.sleep(65)
            return post(message, token, retry=False)
        return e.code, {"detail": body}


def shown(d: dict) -> str:
    out = []
    for s in d.get("sources") or []:
        out.append(f"{s.get('file')} หน้า {s.get('page_start')}"
                   f" [{s.get('claim_status')}]")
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
code, _ = post("วิชา 4121202 ชื่อว่าอะไร", None)
chk("ไม่ส่ง token ต้องถูกปฏิเสธ 401", code == 401, f"ได้ HTTP {code}")
code, _ = post("วิชา 4121202 ชื่อว่าอะไร", "not-a-real-token")
chk("token ปลอมต้องถูกปฏิเสธ 401", code == 401, f"ได้ HTTP {code}")

print("== ข. คุณสมบัติผู้เข้าศึกษา — ต้องส่ง sources ของฉบับที่อ้าง ==")
time.sleep(4)
code, d = post("คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร", token)
reply = d.get("reply") or ""
print(f"    HTTP {code} · status={d.get('status')} · sources: {shown(d)}")
print(f"    คำตอบ (ย่อ): {' '.join(reply.split())[:200]}")
chk("HTTP 200", code == 200, f"ได้ {code}")
chk("มีสามข้อ (ม.ปลาย · ปวส. · ปริญญาตรี)",
    all(k in reply for k in ("มัธยมศึกษาตอนปลาย", "ปวส", "ปริญญาตรี")))
chk("บอกขอบเขตว่าเป็นข้อมูลจากเล่มหลักสูตร", "ไม่ใช่ประกาศรับสมัครของปีปัจจุบัน" in reply)
srcs = d.get("sources") or []
chk("ช่อง sources ไม่ว่าง", bool(srcs), shown(d))
chk("sources อ้าง it66.pdf หน้า 16",
    any(s.get("file") == "it66.pdf" and s.get("page_start") == 16 for s in srcs), shown(d))
chk("sources บอกชื่อหลักสูตรของฉบับที่อ้าง",
    any("เทคโนโลยีสารสนเทศ" in (s.get("course_title") or "") for s in srcs),
    str([s.get("course_title") for s in srcs])[:120])
chk("ไม่มี citations (ไม่ได้มาจากการค้นเอกสาร)", not (d.get("citations") or []),
    f"citations={len(d.get('citations') or [])}")

print("== ค. คำตอบสาย RAG — sources ต้องมีสถานะการตรวจข้ออ้าง ==")
time.sleep(4)
RAG_Q = "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 มีกิจกรรมเสริมหลักสูตรอะไรบ้าง"
code, d = post(RAG_Q, token)
reply = d.get("reply") or ""
srcs = d.get("sources") or []
print(f"    HTTP {code} · status={d.get('status')} · top_score={d.get('top_score')}"
      f" · citations={len(d.get('citations') or [])}")
print(f"    sources: {shown(d)}")
print(f"    คำตอบ (ท้าย): {' '.join(reply.split())[-200:]}")
chk("HTTP 200", code == 200, f"ได้ {code}")
if d.get("status") == "answered" and (d.get("citations") or []):
    chk("ช่อง sources ไม่ว่าง", bool(srcs), shown(d))
    chk("ทุกรายการมีไฟล์และเลขหน้า",
        all(s.get("file") and s.get("page_start") for s in srcs), shown(d))
    chk("ทุกรายการบอกสถานะการตรวจข้ออ้าง",
        all("claim_status" in s for s in srcs), str([s.get("claim_status") for s in srcs]))
    chk("สถานะเป็นค่าใดค่าหนึ่งที่ระบบนิยามไว้",
        all(s.get("claim_status") in ("รองรับครบ", "รองรับบางส่วน", "ยืนยันไม่ได้",
                                      "ไม่มีข้ออ้างที่ตรวจได้") for s in srcs),
        str([s.get("claim_status") for s in srcs]))
else:
    print("    (คำตอบนี้ไม่ได้มาจากการค้นเอกสาร — ข้ามข้อตรวจของสาย RAG)")
    chk("คำตอบนี้ควรมาจากการค้นเอกสาร", False,
        f"status={d.get('status')} citations={len(d.get('citations') or [])}")

print("== ง. คำตอบหน่วยกิตจากฐาน — sources ต้องยังมีเหมือนเดิม ==")
time.sleep(4)
code, d = post("หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต", token)
srcs = d.get("sources") or []
print(f"    HTTP {code} · sources: {shown(d)}")
chk("HTTP 200", code == 200, f"ได้ {code}")
chk("มีตัวเลข 130 ในคำตอบ", "130" in (d.get("reply") or ""))
chk("sources อ้าง cs61.pdf หน้า 6",
    any(s.get("file") == "cs61.pdf" and s.get("page_start") == 6 for s in srcs), shown(d))

print()
print(f"สรุป: ผ่าน {PASS} · ตก {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
