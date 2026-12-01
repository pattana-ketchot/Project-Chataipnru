"""
ให้คะแนนผลที่รันไว้แล้วอีกครั้งด้วยเกณฑ์ปัจจุบัน — ไม่ยิงเซิร์ฟเวอร์ ไม่เรียกโมเดล

    python eval/regrade_result.py eval/result_smoke_2569-10-13.json

มีไว้ทำสองอย่าง
  1. ดูว่าเกณฑ์ที่แก้ใหม่ตัดสินคำตอบชุดเดิมว่าอย่างไร โดยไม่ต้องรันใหม่
     (รันใหม่เปลืองเวลา เพิ่มบทสนทนาในฐาน และคำตอบอาจต่างจากเดิมเพราะแคช)
  2. แยกคะแนนสองหมวดให้ชัด: ความถูกต้องของตัวเลข กับความถูกต้องของแหล่งอ้างอิง

**ไม่ใช่การรันชุดประเมินใหม่** — คำตอบที่ใช้ตัดสินคือคำตอบเดิมในไฟล์ผล
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))

import chat_eval as ce  # noqa: E402

path = Path(sys.argv[1] if len(sys.argv) > 1 else "eval/result_smoke_2569-10-13.json")
data = json.loads(path.read_text(encoding="utf-8"))

gold_map = {}
for entry in json.loads((Path(__file__).parent / "eval_gold.json").read_text(encoding="utf-8")):
    if isinstance(entry, dict) and entry.get("q"):
        gold_map[entry["q"]] = entry

print(f"ไฟล์ผล      : {path.name}")
print(f"รันเมื่อ      : {data['meta'].get('started_utc')}  ({data['meta'].get('api')})")
print(f"คำตอบที่นำมาตัดสินใหม่ : {len(data['records'])} ข้อ")
print("=" * 78)

tally = {"content": {}, "citation": {}}
for rec in data["records"]:
    q = rec["question"]
    gold = gold_map.get(q, {})
    reply = rec.get("reply", "")
    # ไฟล์ผลรุ่นเก่าเก็บเฉพาะ citations ส่วนรุ่นใหม่เก็บ references ที่รวมสองช่องแล้ว
    refs = rec.get("references")
    if refs is None:
        refs, _ = ce.reference_entries({"citations": rec.get("citations") or []})

    content, content_why = ce.check_content(reply, gold)
    citation, citation_why = ce.check_citations(refs, gold)
    tally["content"][content] = tally["content"].get(content, 0) + 1
    tally["citation"][citation] = tally["citation"].get(citation, 0) + 1

    print(f"\n{q}")
    print(f"  พฤติกรรม   : คาด {rec['expect']} · ได้ {rec['got']}")
    print(f"  เนื้อหา     : {content}" + (f" — {content_why}" if content_why else ""))
    print(f"  แหล่งอ้างอิง : {citation}" + (f" — {citation_why}" if citation_why else ""))
    print(f"  คำตอบ      : {reply[:150].replace(chr(10), ' / ')}")

print("\n" + "=" * 78)
for dim, name in (("content", "ความถูกต้องของตัวเลข/เนื้อหา"), ("citation", "ความถูกต้องของแหล่งอ้างอิง")):
    counts = tally[dim]
    graded = counts.get("pass", 0) + counts.get("fail", 0)
    detail = " · ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    print(f"{name}: ผ่าน {counts.get('pass', 0)}/{graded} ที่นับคะแนน   ({detail})")
print("\nหมายเหตุ: pass/fail คือที่นับคะแนน · unverified = ยังไม่ยืนยัน gold จึงไม่นับ ·")
print("          no_gold = ไม่มีเกณฑ์สำหรับข้อนั้น")
