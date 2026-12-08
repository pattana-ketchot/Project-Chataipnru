"""สรุปผลชุดประเมินหลายรอบจาก round<N>.json ในโฟลเดอร์นี้

    python summarize.py

พิมพ์: คะแนนรวมต่อรอบ ค่าเฉลี่ยและช่วง คะแนนต่อกลุ่ม ข้อที่ผลไม่เหมือนกันทุกรอบ
ข้อที่ไม่ผ่านทุกรอบ และข้อที่ตัวตรวจติดธง hallucinated (ต้องเปิดอ่านคำตอบจริงก่อนสรุป)
"""
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
here = Path(__file__).parent
rounds = {}
for p in sorted(here.glob("round*.json")):
    data = json.loads(p.read_text(encoding="utf-8"))
    if (here / (p.stem + ".end")).exists():  # นับเฉพาะรอบที่รันครบ
        rounds[p.stem] = data
names = list(rounds)
assert names, "ยังไม่มีรอบที่รันครบ"

totals = {n: sum(r["expect"] == r["got"] for r in rounds[n]) for n in names}
size = {n: len(rounds[n]) for n in names}
assert len(set(size.values())) == 1, f"จำนวนข้อไม่เท่ากันทุกรอบ: {size}"
N = size[names[0]]
vals = list(totals.values())
print(f"รอบที่รันครบ: {len(names)}  จำนวนข้อ: {N}")
for n in names:
    print(f"  {n}: {totals[n]}/{N} ({totals[n] / N:.1%})  ติดธง hallucinated {sum(r['got'] == 'hallucinated' for r in rounds[n])}")
print(f"เฉลี่ย {sum(vals) / len(vals):.1f}/{N}  ต่ำสุด {min(vals)}  สูงสุด {max(vals)}")

print("\nต่อกลุ่ม (ผ่าน/ทั้งหมด ของแต่ละรอบ)")
groups = list(dict.fromkeys(r["group"] for r in rounds[names[0]]))
for g in groups:
    cells = []
    for n in names:
        rs = [r for r in rounds[n] if r["group"] == g]
        cells.append(f"{sum(r['expect'] == r['got'] for r in rs)}/{len(rs)}")
    print(f"  {g:<4} " + "  ".join(cells))

per_q = defaultdict(list)
for n in names:
    for r in rounds[n]:
        per_q[(r["group"], r["question"], r["expect"])].append(r["got"])

unstable = {k: v for k, v in per_q.items() if len(set(v)) > 1}
always_fail = {k: v for k, v in per_q.items() if len(set(v)) == 1 and v[0] != k[2]}
always_pass = sum(1 for k, v in per_q.items() if all(x == k[2] for x in v))
print(f"\nผ่านทุกรอบ {always_pass} ข้อ · ไม่ผ่านทุกรอบ {len(always_fail)} ข้อ · ผลไม่เหมือนกันทุกรอบ {len(unstable)} ข้อ")
print("\nไม่ผ่านทุกรอบ (คาดหวัง -> ได้)")
for (g, q, e), v in always_fail.items():
    print(f"  [{g}] {e} -> {v[0]} | {q}")
print("\nผลไม่เหมือนกันทุกรอบ")
for (g, q, e), v in unstable.items():
    print(f"  [{g}] คาดหวัง {e} ได้ {' / '.join(v)} | {q}")
print("\nชนิดของผล (คาดหวัง, ได้) รวมทุกรอบ")
for (e, got), c in Counter((r["expect"], r["got"]) for n in names for r in rounds[n]).most_common():
    print(f"  {e:<11} -> {got:<13} {c}")
