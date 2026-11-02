"""นับว่าหนึ่งคำถามของผู้ใช้กินคำขอไปที่โมเดลกี่ครั้ง

วิธีนับ: อ่าน log ของคอนเทนเนอร์ก่อนและหลังยิงหนึ่งคำขอ แล้วนับบรรทัด
"HTTP Request:" ที่ httpx พิมพ์ออกมา แยกตามปลายทาง (Gemini บนคลาวด์ / Ollama ในเครื่อง)

นับจากของจริง ไม่ได้ไล่อ่านโค้ดเดา เพราะจำนวนขึ้นกับว่าคำถามผ่านด่านไหนบ้าง
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
CONTAINER = sys.argv[2]


def log_lines():
    out = subprocess.run(["docker", "logs", CONTAINER],
                         capture_output=True, text=True, errors="replace")
    return (out.stdout + out.stderr).splitlines()


def post(path, body, timeout=180):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 method="POST")
    req.add_header("content-type", "application/json")
    req.add_header("x-forwarded-for", f"198.51.100.{int(time.time()) % 250 + 1}")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return time.perf_counter() - t0, r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return time.perf_counter() - t0, e.code, e.read().decode("utf-8", "replace")


def measure(name, path, body):
    before = len(log_lines())
    took, status, text = post(path, body)
    new = log_lines()[before:]
    reqs = [l for l in new if "HTTP Request:" in l]
    # แยกตาม "ปลายทางในระบบ" ไม่ใช่ตามโฮสต์ เพราะเครื่องนี้ไม่มีกุญแจ Gemini
    # ขั้นฝังเวกเตอร์วิ่งไป Ollama ทั้งบนเครื่องนี้และบน production เหมือนกัน
    # ส่วนขั้นเขียน/ตัดสินคือขั้นที่บน production วิ่งไป Gemini และกินโควตา
    embed = sum(1 for l in reqs if "/api/embed" in l)
    gen = sum(1 for l in reqs if "/api/chat" in l or "/api/generate" in l
              or "generativelanguage" in l)
    gemini, ollama, other = gen, embed, len(reqs) - gen - embed
    print(f"{name:<42} | {status:>3} | {took:>6.1f}s | "
          f"เขียน/ตัดสิน {gemini:>2} | ฝังเวกเตอร์ {ollama:>2} | อื่น {other:>2}")
    return {"name": name, "status": status, "seconds": round(took, 1),
            "generate": gemini, "embed": ollama, "other": other,
            "reply_head": text[:120]}


CASES = [
    ("ทักทาย", "/chat-web", {"messages": [{"role": "user", "content": "สวัสดีครับ"}]}),
    ("ถามรายชื่อสาขา", "/chat-web",
     {"messages": [{"role": "user", "content": "คณะมีสาขาอะไรบ้าง"}]}),
    ("ถามค่าเทอม", "/chat-web",
     {"messages": [{"role": "user", "content": "ค่าเทอมเท่าไร"}]}),
    ("ถามข้อเท็จจริงจากเอกสาร", "/chat-web",
     {"messages": [{"role": "user",
                    "content": "วิทยาการคอมพิวเตอร์ต้องเรียนกี่หน่วยกิต"}]}),
    ("ถามข้อเท็จจริง (คำถามเดิมซ้ำ = แคช)", "/chat-web",
     {"messages": [{"role": "user",
                    "content": "วิทยาการคอมพิวเตอร์ต้องเรียนกี่หน่วยกิต"}]}),
    ("ขอให้แนะนำสาขาในแชท", "/chat-web",
     {"messages": [{"role": "user",
                    "content": "สาขาไหนเหมาะกับคนชอบคำนวณและตัวเลข"}]}),
]

# แบบสอบถามส่งรายชื่อสาขาที่หน้าเว็บโหลดไว้มาด้วย จึงต้องดึงของจริงมาก่อน
with urllib.request.urlopen(BASE + "/site/courses", timeout=60) as _r:
    _all = json.loads(_r.read())["courses"]
_courses = [{"id": c["id"], "title": c["title"],
             "description": c.get("description") or "",
             "careers": c.get("careers") or []} for c in _all]
CASES.append(("แบบสอบถามแนะนำสาขา (/recommend-major)", "/recommend-major",
              {"answers": {"track": "sci-math",
                           "subjects": ["คณิตศาสตร์", "คอมพิวเตอร์"],
                           "interests": ["คณิตศาสตร์และการวิเคราะห์"],
                           "skills": ["คิดเป็นระบบ"],
                           "goals": ["สร้างสรรค์นวัตกรรม"]},
               "courses": _courses}))

print(f"{'กรณี':<42} | {'รหัส':>3} | {'เวลา':>7} | ขั้นที่กินโควตา | ฝังเวกเตอร์ | อื่น")
print("-" * 95)
rows = [measure(*c) for c in CASES]
print()
json.dump(rows, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"เขียนผลดิบไว้ที่ {sys.argv[3]}")
