"""
วัดการแนะนำสาขาของ "หน้าเว็บ" ตามเส้นทางที่นักเรียนใช้จริง

    python -m eval.find_major_eval --set tune                    # ยิงหลังบ้านในเครื่อง
    python -m eval.find_major_eval --set holdout --out result.json

ต่างจาก eval/match_eval.py อย่างไร
---------------------------------
match_eval ยิง `/match` ซึ่งรับช่องข้อความอิสระ `extra` ด้วย และชุดทดสอบเดิม 18 จาก 25
โปรไฟล์ก็ใส่ข้อความนั้นไป **แต่แบบสอบถามบนหน้าเว็บไม่มีช่องนั้น** ตัวเลขที่ได้จึงไม่ใช่
ความแม่นของเส้นทางที่นักเรียนใช้

ชุดนี้ยิง `/recommend-major` ด้วย payload รูปแบบเดียวกับที่หน้าเว็บส่ง คือ
`{answers, courses}` โดย courses มาจาก `/site/courses` แล้วกรองบัณฑิตศึกษาออก
เหมือนที่ `src/pages/FindMajorResult.jsx` ทำ

ความปลอดภัย
-----------
ค่าเริ่มต้นชี้ไปหลังบ้านในเครื่อง **ไม่ใช่เว็บจริง** · ถ้าจะยิงเว็บจริงต้องใส่
`--allow-production` ด้วยตัวเอง เพราะทุกเคสเรียกโมเดลเขียนคำอธิบายหนึ่งครั้ง
52 เคสจึงกินโควตาจริงและใช้เวลาหลายนาที (ชุดนี้ไม่เขียนฐานข้อมูล)

อ่านผลอย่างไร
-------------
* **อันดับ 1 ถูก** วัดเฉพาะเคสที่ตั้ง `expect_top` ไว้ — เคสที่แบบสอบถามไม่มีตัวเลือก
  แยกสาขานั้นออกจากสาขาอื่นได้ จะไม่ถูกนับในตัวชี้วัดนี้โดยตั้งใจ
* **ติด 3 อันดับแรก** วัดทุกเคสที่มีเฉลย
* รายงานพร้อมช่วงความเชื่อมั่น 95% (Wilson) เสมอ — ตัวเลขเดี่ยวจากตัวอย่าง ~24 ข้อ
  ตีความผิดได้ง่าย
* **เฉลยทั้งหมดยังเป็นร่างจนกว่าอาจารย์จะยืนยัน** สคริปต์จะเตือนไว้ท้ายผลทุกครั้ง
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent

# ระดับที่หน้าเว็บตัดออกก่อนส่งให้จัดอันดับ (src/lib/courseLevels.js)
GRADUATE_LEVELS = {"ปริญญาโท", "ปริญญาเอก"}

# ชื่อที่เก็บในเฉลยตัดคำนำหน้านี้ออกแล้ว เพื่อให้คนอ่านง่าย
_TITLE_PREFIX = "สาขาวิชา"


def short(title: str) -> str:
    """ชื่อสาขาแบบที่ใช้ในเฉลย — ตัดคำนำหน้า 'สาขาวิชา' ที่บางแถวมีบางแถวไม่มี"""
    name = str(title or "").strip()
    return name[len(_TITLE_PREFIX):].strip() if name.startswith(_TITLE_PREFIX) else name


def wilson(hit: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """ช่วงความเชื่อมั่นของสัดส่วน — ใช้ Wilson เพราะตัวอย่างน้อยและสัดส่วนใกล้ขอบ"""
    if n == 0:
        return (0.0, 0.0)
    p = hit / n
    d = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((centre - half) / d, (centre + half) / d)


def undergraduate(courses: list[dict]) -> list[dict]:
    """กรองเหมือน forUndergraduateAdvice() — ตัดออกเท่านั้น ไม่เติมอะไรเข้ามา"""
    return [c for c in courses
            if str((c.get("detail") or {}).get("level") or "").strip() not in GRADUATE_LEVELS]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:9000",
                    help="ฐานของ API — เว็บจริงคือ https://stpnru-advisor.duckdns.org/api")
    ap.add_argument("--set", dest="which", default="tune",
                    choices=["tune", "holdout", "all"],
                    help="tune = ชุดปรับค่า (ค่าเริ่มต้น) · holdout = ชุดวัดผล ห้ามใช้ปรับค่า")
    ap.add_argument("--out", help="ไฟล์ JSON สำหรับเก็บผลดิบ")
    ap.add_argument("--cases", default=str(HERE / "find_major_cases.json"))
    ap.add_argument("--allow-production", action="store_true",
                    help="ยืนยันว่าตั้งใจยิงเว็บจริง")
    ap.add_argument("--timeout", type=float, default=180.0)
    args = ap.parse_args(argv)

    # ── กันยิงเว็บจริงโดยไม่ตั้งใจ ────────────────────────────────────
    is_prod = "duckdns.org" in args.api or args.api.startswith("https://")
    if is_prod and not args.allow_production:
        print(f"ปฏิเสธ: {args.api} ดูเหมือนเว็บจริง · ถ้าตั้งใจให้ใส่ --allow-production")
        return 2

    doc = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    cases = [c for c in doc["cases"] if args.which == "all" or c["set"] == args.which]
    if args.which == "holdout":
        print("** ชุดวัดผล — ห้ามนำผลนี้ไปปรับค่าคงที่หรือเลือกสูตร **\n")

    with httpx.Client(base_url=args.api.rstrip("/"), timeout=args.timeout) as client:
        courses = undergraduate((client.get("/site/courses").json() or {}).get("courses") or [])
        if not courses:
            print("ไม่พบหลักสูตรจาก /site/courses")
            return 1
        title_of = {c["id"]: short(c.get("title", "")) for c in courses}

        # รายการสาขาเปลี่ยนเมื่อไหร่ เฉลยที่เขียนไว้ก็อาจใช้ไม่ได้ ต้องเตือน ไม่ใช่เงียบ
        snapshot = set(json.loads(
            (HERE / "find_major_programmes.json").read_text(encoding="utf-8"))["programmes"])
        live = set(title_of.values())
        if live != snapshot:
            print("** รายการสาขาต่างจากตอนสร้างชุดทดสอบ — ต้องทบทวนเฉลยก่อนเชื่อผล **")
            print(f"   เพิ่มมา: {sorted(live - snapshot)}")
            print(f"   หายไป : {sorted(snapshot - live)}\n")

        payload_courses = [{"id": c["id"], "title": c.get("title", ""),
                            "level": (c.get("detail") or {}).get("level", "")}
                           for c in courses]

        records, failed = [], 0
        for case in cases:
            t0 = time.time()
            try:
                r = client.post("/recommend-major",
                                json={"answers": case["answers"], "courses": payload_courses})
            except httpx.HTTPError as e:
                print(f'  ล้ม   {case["id"]} {case["name"]} — {type(e).__name__}')
                failed += 1
                continue
            if r.status_code != 200:
                print(f'  ล้ม   {case["id"]} {case["name"]} — HTTP {r.status_code}')
                failed += 1
                continue

            data = r.json()
            cards = [data["primary"], *data.get("alternatives", [])]
            ranked = [title_of.get(c["courseId"], c["courseId"]) for c in cards]
            percents = [c.get("matchScore") for c in cards]
            # คำอธิบายผ่านด่านตรวจหลักฐานหรือไม่ — เก็บไว้ดูคู่กับอันดับ ไม่ใช่เกณฑ์ตัดสิน
            grounded = [not (c.get("why") or {}).get("no_evidence", False) for c in cards]

            want_top = case["expect_top"]
            want3 = case["expect_in_top3"]
            top1 = (ranked[0] == want_top) if want_top else None
            top3 = all(p in ranked[:3] for p in want3) if want3 else None

            mark = "    " if top1 is None else ("ถูก " if top1 else "ผิด ")
            print(f'  {mark} {case["id"]} {time.time()-t0:5.1f}s  {case["name"][:42]:44s}'
                  f' {" > ".join(ranked[:3])}')

            records.append({
                "id": case["id"], "set": case["set"], "kind": case["kind"],
                "name": case["name"], "expect_top": want_top, "expect_in_top3": want3,
                "ambiguous_with": case["ambiguous_with"],
                "ranked": ranked, "percents": percents, "grounded": grounded,
                "top1": top1, "top3": top3,
                "gap_1_to_3": (percents[0] - percents[2])
                if len(percents) >= 3 and None not in percents[:3] else None,
                "profile_text": data.get("profileText", ""),
                "seconds": round(time.time() - t0, 1),
            })

    # ── สรุป ─────────────────────────────────────────────────────────
    scored1 = [r for r in records if r["top1"] is not None]
    scored3 = [r for r in records if r["top3"] is not None]
    hit1 = sum(1 for r in scored1 if r["top1"])
    hit3 = sum(1 for r in scored3 if r["top3"])
    print()
    for label, hit, group in (("อันดับ 1 ถูก   ", hit1, scored1),
                              ("ติด 3 อันดับแรก", hit3, scored3)):
        if group:
            lo, hi = wilson(hit, len(group))
            print(f"  {label}  {hit:2d}/{len(group):2d} = {hit/len(group)*100:3.0f}%"
                  f"   ช่วงความเชื่อมั่น 95% {lo*100:.0f}-{hi*100:.0f}%")

    ctrl = [r for r in records if r["kind"] == "control"]
    if ctrl:
        best = [r["percents"][0] for r in ctrl if r["percents"] and r["percents"][0] is not None]
        others = [r["percents"][0] for r in records
                  if r["kind"] == "scored" and r["percents"] and r["percents"][0] is not None]
        if best and others:
            print(f"\n  โปรไฟล์ควบคุม อันดับ 1 ได้ {best} "
                  f"· โปรไฟล์ที่มีเฉลยได้ {min(others)}-{max(others)}")
            print("  (ควบคุมควรต่ำกว่าอย่างเห็นได้ ถ้าสูงพอกันแปลว่าคะแนนไม่ได้สะท้อนความมั่นใจ)")

    top_counts: dict[str, int] = {}
    for r in records:
        if r["ranked"]:
            top_counts[r["ranked"][0]] = top_counts.get(r["ranked"][0], 0) + 1
    print("\n  สาขาที่ขึ้นอันดับ 1 บ่อยที่สุด (ดูอคติต่อหลักสูตรที่ถ้อยคำกว้าง)")
    for name, n in sorted(top_counts.items(), key=lambda kv: -kv[1])[:5]:
        print(f"    {n:2d} ครั้ง  {name}")

    ungrounded = sum(1 for r in records for g in r["grounded"] if not g)
    total_cards = sum(len(r["grounded"]) for r in records)
    if total_cards:
        print(f"\n  การ์ดที่คำอธิบายไม่ผ่านด่านตรวจหลักฐาน {ungrounded}/{total_cards}"
              f" ({ungrounded/total_cards*100:.0f}%)")
        print("  (เป็นข้อมูลประกอบ ไม่ใช่เกณฑ์ตัดสินว่าสาขานั้นไม่เกี่ยวข้อง)")

    if failed:
        print(f"\n  เรียกไม่สำเร็จ {failed} เคส — ตัวเลขข้างบนไม่รวมเคสเหล่านี้")

    print("\n** เฉลยในชุดนี้ยังเป็นร่าง รอให้อาจารย์ยืนยัน · "
          "รายงานผลต้องระบุข้อนี้และวันที่วัดเสมอ **")

    if args.out:
        Path(args.out).write_text(
            json.dumps({"api": args.api, "set": args.which,
                        "cases_file": str(args.cases), "records": records},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"เก็บผลดิบไว้ที่ {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
