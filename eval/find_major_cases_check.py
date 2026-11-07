"""
ตรวจความถูกต้องของชุดทดสอบ find_major_cases.json — ไม่ต่อเน็ต ไม่เรียกโมเดล

    python -m eval.find_major_cases_check

ทำไมต้องมีชุดตรวจนี้
--------------------
ชุดทดสอบจะวัดของจริงได้ก็ต่อเมื่อ **คำขอที่ส่งออกไปเหมือนที่หน้าเว็บส่งจริง**
ซึ่งมีสองส่วนที่พลาดง่ายและพลาดแบบเงียบ ๆ

    1. **รูปแบบค่า** — หน้าเว็บส่ง "ข้อความบนปุ่ม" ไม่ใช่รหัสตัวเลือก ยกเว้นสายการเรียน
       ที่ส่งรหัส · ถ้าส่งรหัสไปแทน หลังบ้านจะแปลด้วยตาราง OPTION_LABELS ซึ่งข้อความ
       ไม่ตรงกับปุ่มใน 7 จาก 8 ตัวเลือกความถนัด ได้ข้อความคนละแบบ เวกเตอร์คนละตัว
       และอันดับคนละชุด โดยที่ยังตอบ 200 ทุกครั้ง
    2. **เงื่อนไขบังคับตอบ** — ทั้ง 7 ข้อของแบบสอบถามบังคับตอบหมด เคสที่เว้นข้อบังคับ
       จึงไม่ใช่สิ่งที่ผู้ใช้สร้างได้ ต้องแยกเป็นชุดทดสอบ API ไม่ปนกับตัวหารของ
       ตัวชี้วัดการแนะนำ

หลักฐานของข้อ 1 อยู่ที่ docs/raw/findmajor-testset-2569-11-07/real-payload-capture.json
(ดัก body จริงจากเบราว์เซอร์บนเว็บ production)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent

# ── สิ่งที่หน้าเว็บส่งจริง — คัดจาก src/pages/FindMajor*.jsx และยืนยันด้วย payload ที่ดักมา ──
#
# สายการเรียนส่ง track.id ส่วนข้ออื่นส่ง option.label ทั้งหมด
TRACK_IDS = {"sci-math", "art-cal", "art-lang", "voc", "other"}
GENDER = {"ชาย", "หญิง", "ไม่ต้องการระบุ"}
SUBJECTS = {"คณิตศาสตร์", "คอมพิวเตอร์", "ฟิสิกส์", "เคมี", "ชีววิทยา", "ศิลปะ",
            "คหกรรม", "เกษตร", "สุขศึกษา", "ภาษา", "สังคมศึกษา", "อื่นๆ"}
INTERESTS = {"เทคโนโลยีและคอมพิวเตอร์", "วิทยาศาสตร์และการทดลอง", "คณิตศาสตร์และการวิเคราะห์",
             "ธุรกิจและการจัดการ", "เกษตรและสิ่งแวดล้อม", "อาหารและโภชนาการ",
             "การออกแบบและสื่อสร้างสรรค์", "สุขภาพและการแพทย์"}
SKILLS = {"วิเคราะห์ แยกแยะและหาสาเหตุของปัญหา", "ตัวเลข การคิดคำนวนและการแก้โจทย์ปัญหา",
          "ชอบเขียนโค้ด พัฒนาโปรแกรม", "การเขียน เรียบเรียงและสื่อสารความคิด",
          "ทดลอง สังเกตและค้นหาคำตอบด้วยตัวเอง", "คิดไอเดียใหม่ๆออกแบบสร้างสรรค์ผลงาน",
          "การทำงานเป็นทีม ประสานงานและช่วยเหลือผู้อื่น", "การพูด นำเสนอข้อมูลต่อหน้าคนหมู่มาก"}
GOALS = {"ทำงานในบริษัทขนาดใหญ่", "เป็นเจ้าของธุรกิจ", "สร้างสรรค์นวัตกรรม",
         "ทำงานเพื่อสังคม", "ฟรีแลนซ์", "ศึกษาต่อ"}
ENVIRONMENT = {"ออฟฟิศ", "ทำงานภาคสนาม", "ทำงานที่ไหนก็ได้", "ทำงานเป็นทีม",
               "ทำงานเดี่ยวโฟกัสกับงาน"}

OPTIONS = {"track": TRACK_IDS, "gender": GENDER, "subjects": SUBJECTS,
           "interests": INTERESTS, "skills": SKILLS, "goals": GOALS,
           "environment": ENVIRONMENT}
MULTI = {"subjects", "interests", "skills", "goals"}
SINGLE = {"track", "gender", "environment"}

# ทุกข้อของแบบสอบถามบังคับตอบ — ข้อเลือกหลายข้อบังคับอย่างน้อยหนึ่ง
# (FindMajor.jsx:46-57 · Step2.jsx:51 · Step3.jsx:50 · Step4.jsx:64-71)
REQUIRED_FIELDS = ("track", "gender", "subjects", "interests", "skills", "goals", "environment")

# ช่องที่เข้าสูตรจัดอันดับจริง (build_match_query) — ใช้ตรวจความซ้ำข้ามชุด
SCORED_FIELDS = ("subjects", "interests", "skills", "goals")

_MIN_CASES_PER_PROGRAMME = 3

fails: list[str] = []


def check(no: str, name: str, cond: bool, detail: object = "") -> None:
    if cond:
        print(f"  ผ่าน  {no} {name}")
    else:
        fails.append(f"{no} ({name}) — {detail}")
        print(f"  ไม่ผ่าน  {no} {name} — {detail}")


def ranking_key(answers: dict) -> str:
    """
    ตัวแทนของ "ข้อความที่เข้าสูตรจัดอันดับ" ของโปรไฟล์หนึ่ง

    ใช้เฉพาะช่องที่เข้าสูตร และเรียงค่าในแต่ละช่อง เพราะหลังบ้านเรียงให้คงที่อยู่แล้ว
    (canonical_labels) โปรไฟล์ที่ต่างกันแค่ลำดับการกด เพศ สายการเรียน หรือสภาพแวดล้อม
    จึงได้คีย์เดียวกัน — ซึ่งเป็นสิ่งที่ต้องจับให้ได้ เพราะคู่แบบนั้นไม่ใช่เคสอิสระ
    """
    return json.dumps({f: sorted(answers.get(f) or []) for f in SCORED_FIELDS},
                      ensure_ascii=False, sort_keys=True)


def main(argv=None) -> int:
    doc = json.loads((HERE / "find_major_cases.json").read_text(encoding="utf-8"))
    offered = set(json.loads(
        (HERE / "find_major_programmes.json").read_text(encoding="utf-8"))["programmes"])
    cases = doc["cases"]
    web = [c for c in cases if c["set"] in ("tune", "holdout")]
    api = [c for c in cases if c["set"] == "api"]

    # ── 1. รูปแบบค่าต้องเป็นสิ่งที่หน้าเว็บส่งจริง ──────────────────
    bad = []
    for c in cases:
        a = c["answers"]
        for field in SINGLE:
            if field in a and a[field] not in OPTIONS[field]:
                bad.append(f'{c["id"]}.{field}={a[field]!r}')
        for field in MULTI:
            if field not in a:
                continue
            if not isinstance(a[field], list):
                bad.append(f'{c["id"]}.{field} ไม่ใช่รายการ')
                continue
            for v in a[field]:
                if v not in OPTIONS[field]:
                    bad.append(f'{c["id"]}.{field}={v!r}')
    check("1", "ทุกคำตอบเป็นค่าที่หน้าเว็บส่งจริง (ข้อความบนปุ่ม · สายการเรียนเป็นรหัส)",
          not bad, bad[:5])

    # ── 2. ไม่มีช่องที่แบบสอบถามไม่มี เช่น extra ────────────────────
    extra = sorted({k for c in cases for k in c["answers"] if k not in OPTIONS})
    check("2", "ไม่มีช่องคำตอบนอกเหนือจากที่แบบสอบถามมี (เช่น extra)", not extra, extra)

    # ── 3. เงื่อนไขบังคับตอบ ────────────────────────────────────────
    incomplete = []
    for c in web:
        a = c["answers"]
        for field in REQUIRED_FIELDS:
            value = a.get(field)
            if field in MULTI:
                if not value:
                    incomplete.append(f'{c["id"]}.{field} ว่าง')
            elif not value:
                incomplete.append(f'{c["id"]}.{field} ไม่ได้ตอบ')
    check("3", "เคสของหน้าเว็บตอบครบทุกข้อบังคับ (7 ข้อ)", not incomplete, incomplete[:5])

    wrong_set = [c["id"] for c in web
                 if any(not c["answers"].get(f) for f in REQUIRED_FIELDS)]
    check("3", "เคสที่เว้นข้อบังคับต้องอยู่ในชุด api เท่านั้น", not wrong_set, wrong_set)
    check("3", "ชุด api ทุกเคสระบุไว้ว่าเว้นข้อใด",
          all(c.get("omits_required") for c in api))
    really_omits = [c["id"] for c in api
                    if not any(not c["answers"].get(f) for f in REQUIRED_FIELDS)]
    check("3", "เคสชุด api เว้นข้อบังคับจริงตามที่ประกาศไว้", not really_omits, really_omits)

    # ── 4. เฉลยต้องชี้ไปสาขาที่คณะเปิดรับจริง ───────────────────────
    unknown = sorted({p for c in cases
                      for p in c["acceptable_programmes"] + c["required_programmes"]
                      + c["ambiguous_with"] if p not in offered})
    check("4", "สาขาในเฉลยอยู่ในรายการที่เปิดรับสมัคร", not unknown, unknown)
    no_acc = [c["id"] for c in web if c["kind"] == "scored" and not c["acceptable_programmes"]]
    check("4", "เคสที่วัดคะแนนต้องมีสาขาที่ยอมรับได้อย่างน้อยหนึ่ง", not no_acc, no_acc)
    check("4", "ชุด api ไม่มีเฉลยสาขา",
          all(not c["acceptable_programmes"] and not c["required_programmes"] for c in api))

    # ── 5. โครงสร้างของชุด ──────────────────────────────────────────
    ids = [c["id"] for c in cases]
    check("5", "รหัสเคสไม่ซ้ำ", len(ids) == len(set(ids)))
    check("5", "มีครบสามชุด", {c["set"] for c in cases} == {"tune", "holdout", "api"})
    no_basis = [c["id"] for c in cases if not str(c.get("expect_basis") or "").strip()]
    check("5", "ทุกเคสเขียนเหตุผลของเฉลยไว้ให้ตรวจค้านได้", not no_basis, no_basis[:5])

    # ── 6. ความซ้ำ — ดูจากข้อมูลที่เข้าสูตรจริง ไม่ใช่คำตอบทั้งก้อน ──
    #
    # จุดที่ชุดตรวจรุ่นก่อนพลาด: เทียบคำตอบทั้งก้อน โปรไฟล์ที่ต่างกันแค่เพศ
    # สายการเรียน หรือสภาพแวดล้อม จึงดูเหมือนเป็นคนละเคส ทั้งที่ข้อความที่เข้าสูตร
    # เหมือนกันทุกตัวอักษร และจะได้อันดับเดียวกันเสมอ
    by_key: dict[str, list[str]] = {}
    for c in web:
        by_key.setdefault(ranking_key(c["answers"]), []).append(f'{c["id"]}({c["set"]})')
    dup_any = {k: v for k, v in by_key.items() if len(v) > 1}
    cross = {k: v for k, v in dup_any.items()
             if len({x.split("(")[1] for x in v}) > 1}
    check("6", "ไม่มีโปรไฟล์ที่ข้อความเข้าสูตรซ้ำกันข้ามชุดปรับค่า/ชุดวัดผล",
          not cross, list(cross.values())[:3])
    check("6", "ไม่มีโปรไฟล์ที่ข้อความเข้าสูตรซ้ำกันภายในชุดเดียวกัน",
          not dup_any, list(dup_any.values())[:3])

    # ── 7. โปรไฟล์ควบคุม ────────────────────────────────────────────
    ctrl = [c for c in web if c["kind"] == "control"]
    check("7", "มีโปรไฟล์ควบคุมอย่างน้อยสองข้อ", len(ctrl) >= 2, len(ctrl))
    check("7", "โปรไฟล์ควบคุมไม่มีเฉลย",
          all(not c["acceptable_programmes"] and not c["required_programmes"] for c in ctrl))
    check("7", "โปรไฟล์ควบคุมยังตอบครบทุกข้อบังคับ",
          all(all(c["answers"].get(f) for f in REQUIRED_FIELDS) for c in ctrl))

    # ── 8. ทุกสาขาต้องถูกวัด ────────────────────────────────────────
    count = {p: 0 for p in offered}
    for c in web:
        for p in set(c["acceptable_programmes"] + c["required_programmes"]):
            count[p] += 1
    thin = sorted(p for p, n in count.items() if n < _MIN_CASES_PER_PROGRAMME)
    check("8", f"ทุกสาขาถูกคาดหวังอย่างน้อย {_MIN_CASES_PER_PROGRAMME} เคส", not thin, thin)
    for s in ("tune", "holdout"):
        hit = {p for c in web if c["set"] == s
               for p in set(c["acceptable_programmes"] + c["required_programmes"])}
        check("8", f"ชุด {s} ครอบคลุมครบทุกสาขา", hit == offered, sorted(offered - hit))

    # ── 9. สถานะการตรวจของอาจารย์ ───────────────────────────────────
    reviewed = [c["id"] for c in web
                if (c.get("advisor_review") or {}).get("status") == "confirmed"]
    print(f"\n  เฉลยที่อาจารย์ยืนยันแล้ว {len(reviewed)} จาก {len(web)} ข้อ")
    if len(reviewed) < len(web):
        print("  หมายเหตุ: ยังมีเฉลยที่เป็นร่าง — รายงานผลต้องระบุข้อนี้ทุกครั้ง")

    # ── สรุป ─────────────────────────────────────────────────────────
    print(f"\n  เคสทั้งหมด {len(cases)}")
    for s in ("tune", "holdout", "api"):
        g = [c for c in cases if c["set"] == s]
        print(f"    {s:8s} {len(g):3d} ข้อ · วัด top1/hit@3 ได้ "
              f"{sum(1 for c in g if c['acceptable_programmes']):2d} ข้อ · วัด required ได้ "
              f"{sum(1 for c in g if c['required_programmes']):2d} ข้อ · ควบคุม "
              f"{sum(1 for c in g if c['kind'] == 'control')} ข้อ")

    if fails:
        print("\nไม่ผ่าน:")
        for f in fails:
            print("  -", f)
        return 1
    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
