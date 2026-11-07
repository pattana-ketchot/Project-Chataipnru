"""
ตรวจความถูกต้องของชุดทดสอบ find_major_cases.json — ไม่ต่อเน็ต ไม่เรียกโมเดล

    python -m eval.find_major_cases_check

ทำไมต้องมีชุดตรวจนี้
--------------------
ชุดทดสอบเดิม (match_cases.json) วัดผ่าน /match ซึ่งมีช่องข้อความอิสระ `extra`
แต่แบบสอบถามบนหน้าเว็บไม่มีช่องนั้น ผลที่วัดได้จึงไม่ใช่ความแม่นของเส้นทางที่
นักเรียนใช้จริง (18 จาก 25 โปรไฟล์ของชุดเดิมใส่ข้อความอิสระ)

ชุดใหม่ตั้งกติกาว่า **ทุกคำตอบต้องเป็นตัวเลือกที่กดได้จริงบนหน้าเว็บ** ซึ่งเป็น
กติกาที่คนอ่านแล้วเผลอละเมิดได้ง่ายเวลาเพิ่มเคส ชุดตรวจนี้จึงบังคับให้อัตโนมัติ
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent

# ตัวเลือกที่หน้าเว็บมีจริง — คัดจาก src/pages/FindMajor*.jsx ของ frontend
#
# เก็บเป็นรหัส ไม่ใช่ข้อความไทย เพราะหน้าเว็บส่งรหัสมา (ยกเว้นข้อวิชาที่ชอบและเพศ
# ซึ่งส่งข้อความไทยตรง ๆ) หลังบ้านแปลรหัสเป็นข้อความด้วย OPTION_LABELS
OPTIONS = {
    "track": {"sci-math", "art-cal", "art-lang", "voc", "other"},
    "gender": {"ชาย", "หญิง", "ไม่ต้องการระบุ"},
    "subjects": {"คณิตศาสตร์", "คอมพิวเตอร์", "ฟิสิกส์", "เคมี", "ชีววิทยา", "ศิลปะ",
                 "คหกรรม", "เกษตร", "สุขศึกษา", "ภาษา", "สังคมศึกษา", "อื่นๆ"},
    "interests": {"tech", "science", "health", "environment", "food", "agriculture",
                  "industry", "innovation"},
    "skills": {"math", "programming", "creative", "teamwork", "research", "practical",
               "analysis", "communication"},
    "goals": {"career-growth", "high-income", "help-people", "innovation",
              "international", "business"},
    "environment": {"office", "remote", "outdoor", "flexible", "collaborative"},
}
MULTI = {"subjects", "interests", "skills", "goals"}
SINGLE = {"track", "gender", "environment"}

# ขั้นต่ำที่ถือว่าสาขาหนึ่ง "ถูกวัดจริง" ไม่ใช่แค่โผล่มาข้อเดียว
_MIN_CASES_PER_PROGRAMME = 3

fails: list[str] = []


def check(no: str, name: str, cond: bool, detail: object = "") -> None:
    if cond:
        print(f"  ผ่าน  {no} {name}")
    else:
        fails.append(f"{no} ({name}) — {detail}")
        print(f"  ไม่ผ่าน  {no} {name} — {detail}")


def main(argv=None) -> int:
    doc = json.loads((HERE / "find_major_cases.json").read_text(encoding="utf-8"))
    offered = set(json.loads(
        (HERE / "find_major_programmes.json").read_text(encoding="utf-8"))["programmes"])
    cases = doc["cases"]

    # ── 1. ทุกคำตอบต้องเป็นตัวเลือกที่กดได้จริงบนหน้าเว็บ ────────────
    bad = []
    for c in cases:
        a = c["answers"]
        for field in SINGLE:
            if a.get(field) not in OPTIONS[field]:
                bad.append(f'{c["id"]}.{field}={a.get(field)!r}')
        for field in MULTI:
            values = a.get(field) or []
            if not isinstance(values, list):
                bad.append(f'{c["id"]}.{field} ไม่ใช่รายการ')
                continue
            for v in values:
                if v not in OPTIONS[field]:
                    bad.append(f'{c["id"]}.{field}={v!r}')
    check("1", "ทุกคำตอบเป็นตัวเลือกที่หน้าเว็บมีจริง", not bad, bad[:5])

    # ── 2. จุดสำคัญที่สุด — ห้ามมีช่องที่หน้าเว็บไม่มี ──────────────
    allowed = set(OPTIONS)
    extra = sorted({k for c in cases for k in c["answers"] if k not in allowed})
    check("2", "ไม่มีช่องคำตอบนอกเหนือจากที่แบบสอบถามมี (เช่น extra)", not extra, extra)

    # ── 3. เฉลยต้องชี้ไปสาขาที่คณะเปิดรับจริง ───────────────────────
    unknown = sorted({
        p
        for c in cases
        for p in ([c["expect_top"]] if c["expect_top"] else []) + c["expect_in_top3"]
        + c["ambiguous_with"]
        if p not in offered
    })
    check("3", "สาขาในเฉลยอยู่ในรายการที่เปิดรับสมัคร", not unknown, unknown)

    # ── 4. โครงสร้างของชุด ──────────────────────────────────────────
    ids = [c["id"] for c in cases]
    check("4", "รหัสเคสไม่ซ้ำ", len(ids) == len(set(ids)))
    sets = {c["set"] for c in cases}
    check("4", "มีทั้งชุดปรับค่าและชุดวัดผล", sets == {"tune", "holdout"}, sets)
    overlap = ({json.dumps(c["answers"], ensure_ascii=False, sort_keys=True)
                for c in cases if c["set"] == "tune"}
               & {json.dumps(c["answers"], ensure_ascii=False, sort_keys=True)
                  for c in cases if c["set"] == "holdout"})
    check("4", "ไม่มีโปรไฟล์ซ้ำข้ามสองชุด", not overlap, len(overlap))

    # ── 5. เคสที่วัดอันดับ 1 ต้องบอกเหตุผลที่ตั้งเฉลยไว้ ────────────
    no_basis = [c["id"] for c in cases if not str(c.get("expect_basis") or "").strip()]
    check("5", "ทุกเคสเขียนเหตุผลของเฉลยไว้ให้ตรวจค้านได้", not no_basis, no_basis[:5])
    inconsistent = [
        c["id"] for c in cases
        if c["expect_top"] and c["expect_top"] not in c["expect_in_top3"]
    ]
    check("5", "สาขาที่คาดว่าอันดับ 1 ต้องอยู่ในรายการติด 3 อันดับแรกด้วย",
          not inconsistent, inconsistent[:5])

    # ── 6. โปรไฟล์ควบคุมต้องไม่มีเฉลย ───────────────────────────────
    ctrl = [c for c in cases if c["kind"] == "control"]
    check("6", "มีโปรไฟล์ควบคุมอย่างน้อยสองข้อ", len(ctrl) >= 2, len(ctrl))
    check("6", "โปรไฟล์ควบคุมไม่มีเฉลย",
          all(not c["expect_top"] and not c["expect_in_top3"] for c in ctrl))

    # ── 7. ทุกสาขาต้องถูกวัด ไม่ใช่วัดแต่สาขายอดนิยม ────────────────
    count = {p: 0 for p in offered}
    for c in cases:
        for p in set(([c["expect_top"]] if c["expect_top"] else []) + c["expect_in_top3"]):
            count[p] += 1
    thin = sorted(p for p, n in count.items() if n < _MIN_CASES_PER_PROGRAMME)
    check("7", f"ทุกสาขาถูกคาดหวังอย่างน้อย {_MIN_CASES_PER_PROGRAMME} เคส", not thin, thin)
    for s in ("tune", "holdout"):
        hit = {p for c in cases if c["set"] == s
               for p in set(([c["expect_top"]] if c["expect_top"] else []) + c["expect_in_top3"])}
        check("7", f"ชุด {s} ครอบคลุมครบทุกสาขา", hit == offered, sorted(offered - hit))

    # ── 8. เฉลยยังเป็นร่าง ต้องไม่ถูกนำไปอ้างว่าอาจารย์รับรองแล้ว ───
    reviewed = [c["id"] for c in cases
                if (c.get("advisor_review") or {}).get("status") == "confirmed"]
    print(f"\n  เฉลยที่อาจารย์ยืนยันแล้ว {len(reviewed)} จาก {len(cases)} ข้อ")
    if len(reviewed) < len(cases):
        print("  หมายเหตุ: ยังมีเฉลยที่เป็นร่าง — รายงานผลต้องระบุข้อนี้ทุกครั้ง")

    # ── สรุป ─────────────────────────────────────────────────────────
    scored = [c for c in cases if c["kind"] == "scored"]
    print(f"\n  เคสทั้งหมด {len(cases)} | วัดคะแนน {len(scored)} | ควบคุม {len(ctrl)}")
    for s in ("tune", "holdout"):
        g = [c for c in cases if c["set"] == s]
        print(f"    {s:8s} {len(g):3d} ข้อ · วัดอันดับ 1 ได้ "
              f"{sum(1 for c in g if c['expect_top']):2d} ข้อ · วัดติด 3 อันดับแรกได้ "
              f"{sum(1 for c in g if c['expect_in_top3']):2d} ข้อ")

    if fails:
        print("\nไม่ผ่าน:")
        for f in fails:
            print("  -", f)
        return 1
    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
