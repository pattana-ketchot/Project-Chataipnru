"""
ซ้อมสามคำถามผ่าน **หน้าเว็บจริง** — เส้นทางเดียวกับที่ผู้ใช้เข้ามา

    python eval/web_three_questions.py
    python eval/web_three_questions.py --out eval/web_three_2569-10-13.json

ยิง POST https://<โดเมน>/api/chat ซึ่ง Caddy เปลี่ยนเส้นทางไปที่ /chat-web ของหลังบ้าน
ไม่ต้องเข้าสู่ระบบ (เส้นทางนี้ไม่บังคับ) และคืนข้อความดิบแบบสตรีม ไม่มี JSON

**มีผลต่อระบบจริง**: เรียกโมเดลและบันทึกบทสนทนาลงบัญชีกลางของหน้าเว็บ
หากสำเร็จครบโดยไม่ retry จะเพิ่มประมาณ 3 บทสนทนา จำนวนจริงขึ้นกับการประมวลผลและ retry

ให้คะแนนเฉพาะ **หมวดเนื้อหา** เพราะ /chat-web ส่งกลับแต่ข้อความ ตัดที่มาออกทั้งหมด
หมวดแหล่งอ้างอิงวัดจากเส้นทางนี้ไม่ได้ และรายงานเป็น not_measurable ไม่ใช่ fail
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))

import httpx  # noqa: E402

import chat_eval as ce  # noqa: E402

DOMAIN = "https://stpnru-advisor.duckdns.org"
QUESTIONS = [
    "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต",
    "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 ต้องเรียนทั้งหมดกี่หน่วยกิต",
    "หลักสูตรคณิตศาสตร์ต้องเรียนทั้งหมดกี่หน่วยกิต",
]

p = argparse.ArgumentParser()
p.add_argument("--domain", default=DOMAIN)
p.add_argument("--out", default="")
p.add_argument("--timeout", type=float, default=180.0)
args = p.parse_args()

gold_map = {}
for entry in json.loads((Path(__file__).parent / "eval_gold.json").read_text(encoding="utf-8")):
    if isinstance(entry, dict) and entry.get("q"):
        gold_map[entry["q"]] = entry

print(f"ซ้อมผ่านหน้าเว็บจริง: {args.domain}/api/chat")
print("เส้นทางนี้ไม่มีที่มาของเอกสารในคำตอบ จึงวัดได้แค่หมวดเนื้อหา")
print("=" * 78)

records = []
with httpx.Client(timeout=args.timeout, follow_redirects=True) as client:
    for q in QUESTIONS:
        t0 = time.time()
        status_code = 0
        reply = ""
        error = ""
        try:
            r = client.post(f"{args.domain}/api/chat",
                            json={"messages": [{"role": "user", "content": q}]})
            status_code = r.status_code
            reply = r.text.strip()
        except httpx.HTTPError as exc:
            error = f"{type(exc).__name__}: {exc}"

        seconds = round(time.time() - t0, 1)
        gold = gold_map.get(q, {})
        if error or status_code != 200:
            content, content_why = "service_error", error or f"HTTP {status_code}"
        else:
            content, content_why = ce.check_content(reply, gold)

        records.append({
            "question": q, "http_status": status_code, "seconds": seconds,
            "content": content, "content_detail": content_why,
            "citation": "not_measurable",
            "citation_detail": "/chat-web ส่งกลับแต่ข้อความ ไม่มี citations/sources ให้ตรวจ",
            "reply": reply, "error": error,
        })

        print(f"\n{q}")
        print(f"  HTTP {status_code} · {seconds}s")
        print(f"  เนื้อหา : {content}" + (f" — {content_why}" if content_why else ""))
        print(f"  คำตอบ  : {reply[:300]}")

graded = [r for r in records if r["content"] in ("pass", "fail")]
passed = [r for r in graded if r["content"] == "pass"]
print("\n" + "=" * 78)
print(f"หมวดเนื้อหา   : ผ่าน {len(passed)}/{len(graded)} ที่นับคะแนน")
print(f"หมวดแหล่งอ้างอิง: วัดจากเส้นทางนี้ไม่ได้ ({len(records)} ข้อ) — ต้องวัดผ่าน /chat ที่ต้องเข้าสู่ระบบ")
errors = [r for r in records if r["content"] == "service_error"]
if errors:
    print(f"ข้อผิดพลาดบริการ: {len(errors)} ข้อ")

if args.out:
    out = Path(args.out)
    out.write_text(json.dumps({
        "meta": {
            "ran_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "domain": args.domain,
            "route": "POST /api/chat -> rewrite /chat-web (ไม่ต้องเข้าสู่ระบบ)",
            "measurable": "เนื้อหาเท่านั้น · เส้นทางนี้ไม่ส่งที่มาของเอกสาร",
            "questions": len(records),
        },
        "records": records,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nบันทึกผลไว้ที่ {out}")
