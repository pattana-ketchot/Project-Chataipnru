"""
วัดการแนะนำสาขาของ "หน้าเว็บ" ตามเส้นทางที่นักเรียนใช้จริง

    python -m eval.find_major_eval --set tune                     # ยิงหลังบ้านในเครื่อง
    python -m eval.find_major_eval --set holdout --out result.json
    python -m eval.find_major_eval --set api                      # ทดสอบหลังบ้านเมื่อข้อมูลขาด

ต่างจาก eval/match_eval.py อย่างไร
---------------------------------
match_eval ยิง `/match` ซึ่งรับช่องข้อความอิสระ `extra` ด้วย และชุดทดสอบเดิม 18 จาก 25
โปรไฟล์ก็ใส่ข้อความนั้นไป **แต่แบบสอบถามบนหน้าเว็บไม่มีช่องนั้น** ตัวเลขที่ได้จึงไม่ใช่
ความแม่นของเส้นทางที่นักเรียนใช้

ชุดนี้ส่ง payload แบบเดียวกับที่หน้าเว็บส่งจริง ทั้งรูปแบบค่าและรูปร่างของ courses
(ดักมาจากเบราว์เซอร์จริง — docs/raw/findmajor-testset-2569-11-07/real-payload-capture.json)

ตัวชี้วัด — สามตัว ถามคนละคำถาม
------------------------------
* **top1_acceptable** สาขาอันดับ 1 อยู่ในกลุ่มที่ยอมรับได้หรือไม่
  (ไม่บังคับลำดับระหว่างสาขาในกลุ่มนั้น — ตัวเลือกในแบบสอบถามแยกบางสาขาไม่ออกอยู่แล้ว)
* **hit@3** มีสาขาที่ยอมรับได้อย่างน้อยหนึ่งสาขาใน 3 อันดับแรกหรือไม่
* **required_all_in_top3** สาขาที่กำหนดว่า "ต้องมี" อยู่ครบทุกสาขาใน 3 อันดับแรกหรือไม่
  ใช้เฉพาะเคสที่ตั้ง required_programmes ไว้ และรายงานแยกเสมอ ไม่รวมกับสองตัวบน

ความปลอดภัยและความซื่อตรงของตัวเลข
---------------------------------
* ค่าเริ่มต้นชี้ไปหลังบ้านในเครื่อง **ไม่ใช่เว็บจริง** ต้องใส่ `--allow-production` เอง
* **เคสที่เรียกไม่สำเร็จจะไม่หายไปเงียบ ๆ** — รายงานแยกพร้อมรหัสเคสและสาเหตุทุกครั้ง
  และระบุชัดว่าตัวหารของทุกตัวชี้วัดไม่รวมเคสเหล่านั้น
* **เฉลยทั้งหมดยังเป็นร่างจนกว่าอาจารย์จะยืนยัน** สคริปต์เตือนไว้ท้ายผลทุกครั้ง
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


# ชื่อช่องที่ห้ามหลุดลงไฟล์ผล — หลังบ้านไม่เคยส่งมาใน response ของเส้นทางนี้
# แต่ไฟล์ผลถูกส่งต่อและ commit จึงกรองไว้อีกชั้นแทนการเชื่อว่าจะไม่มีวันมี
_SECRET_HINTS = ("key", "token", "secret", "password", "authorization", "credential")


def sanitise(value):
    """คัดช่องที่ชื่อส่อว่าเป็นความลับออกจาก response ก่อนบันทึก — ทำซ้ำทุกชั้น"""
    if isinstance(value, dict):
        return {k: sanitise(v) for k, v in value.items()
                if not any(h in str(k).lower() for h in _SECRET_HINTS)}
    if isinstance(value, list):
        return [sanitise(v) for v in value]
    return value


def card_detail(card: dict, title: str) -> dict:
    """
    รายละเอียดของการ์ดหนึ่งใบเท่าที่ API ส่งมาจริง — ไม่เติมอะไรที่ไม่ได้ส่งมา

    เก็บข้อความเหตุผลและหลักฐานไว้ด้วย เพราะรอบ 7 พ.ย. 2569 เก็บแค่ว่า "ผ่านด่านตรวจ
    หรือไม่" แล้วตรวจย้อนหลังไม่ได้เลยว่าเหตุผลเขียนว่าอะไร อ้างไฟล์หน้าไหน
    และคะแนนสององค์ประกอบก่อนผสมเป็นเท่าไร
    """
    why = card.get("why") or {}
    return {
        "programme": title,
        "course_id": card.get("courseId"),
        "match_percent": card.get("matchScore"),
        "reason": card.get("reason"),
        "reason_from_model": why.get("reason_from_model"),
        "no_evidence": why.get("no_evidence"),
        # คะแนนสององค์ประกอบก่อนผสม — ที่มาของอันดับที่ตรวจย้อนหลังได้
        "content_similarity": why.get("content_similarity"),
        "title_similarity": why.get("title_similarity"),
        "title_weight": why.get("title_weight"),
        "blended_score": why.get("blended_score"),
        "percent_floor": why.get("percent_floor"),
        "percent_ceiling": why.get("percent_ceiling"),
        "chunks_used": why.get("chunks_used"),
        # ชิ้นข้อความที่ถูกเลือก พร้อมชื่อไฟล์ หน้า และความคล้าย
        "evidence": why.get("evidence"),
    }


def score(case: dict, ranked: list[str]) -> dict:
    """สามตัวชี้วัด — คืน None เมื่อเคสนั้นไม่ได้ตั้งเฉลยของตัวชี้วัดนั้นไว้"""
    acceptable = case.get("acceptable_programmes") or []
    required = case.get("required_programmes") or []
    top3 = ranked[:3]
    return {
        "top1_acceptable": (ranked[0] in acceptable) if (acceptable and ranked) else None,
        "hit@3": any(p in top3 for p in acceptable) if acceptable else None,
        "required_all_in_top3": all(p in top3 for p in required) if required else None,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:9000",
                    help="ฐานของ API — เว็บจริงคือ https://stpnru-advisor.duckdns.org/api")
    ap.add_argument("--set", dest="which", default="tune",
                    choices=["tune", "holdout", "api", "all"],
                    help="tune = ชุดปรับค่า (ค่าเริ่มต้น) · holdout = ชุดวัดผล ห้ามใช้ปรับค่า "
                         "· api = ทดสอบหลังบ้านเมื่อข้อมูลขาด")
    ap.add_argument("--out", help="ไฟล์ JSON สำหรับเก็บผลดิบ")
    ap.add_argument("--cases", default=str(HERE / "find_major_cases.json"))
    ap.add_argument("--allow-production", action="store_true",
                    help="ยืนยันว่าตั้งใจยิงเว็บจริง")
    ap.add_argument("--timeout", type=float, default=180.0)
    args = ap.parse_args(argv)

    # ── กันยิงเว็บจริงโดยไม่ตั้งใจ ────────────────────────────────────
    if ("duckdns.org" in args.api or args.api.startswith("https://")) \
            and not args.allow_production:
        print(f"ปฏิเสธ: {args.api} ดูเหมือนเว็บจริง · ถ้าตั้งใจให้ใส่ --allow-production")
        return 2

    doc = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    cases = [c for c in doc["cases"] if args.which == "all" or c["set"] == args.which]
    if not cases:
        print("ไม่มีเคสในชุดที่เลือก")
        return 1
    if args.which in ("holdout", "all"):
        print("** ชุดวัดผล — ห้ามนำผลนี้ไปปรับค่าคงที่หรือเลือกสูตร **\n")

    records: list[dict] = []
    problems: list[dict] = []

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

        for case in cases:
            t0 = time.time()
            status = None
            try:
                # ส่งแถวหลักสูตรทั้งก้อนเหมือนที่หน้าเว็บส่ง ไม่ย่อเหลือ id/title/level
                r = client.post("/recommend-major",
                                json={"answers": case["answers"], "courses": courses})
                status = r.status_code
                data = r.json() if status == 200 else None
            except httpx.HTTPError as e:
                problems.append({"id": case["id"], "set": case["set"],
                                 "reason": f"เรียกไม่สำเร็จ: {type(e).__name__}"})
                print(f'  ล้ม    {case["id"]} {case["name"]} — {type(e).__name__}')
                continue
            except json.JSONDecodeError:
                problems.append({"id": case["id"], "set": case["set"],
                                 "reason": f"HTTP {status} แต่อ่าน JSON ไม่ได้"})
                print(f'  ล้ม    {case["id"]} {case["name"]} — อ่าน JSON ไม่ได้')
                continue

            # ── เคสทดสอบหลังบ้านเมื่อข้อมูลขาด — วัดคนละอย่าง ────────
            if case["set"] == "api":
                ok = status < 500
                print(f'  {"ผ่าน " if ok else "ไม่ผ่าน"} {case["id"]} HTTP {status}  {case["name"]}')
                records.append({"id": case["id"], "set": "api", "kind": "api_robustness",
                                "name": case["name"], "omits_required": case.get("omits_required"),
                                "http_status": status, "not_5xx": ok,
                                "seconds": round(time.time() - t0, 1)})
                continue

            if status != 200 or not data:
                problems.append({"id": case["id"], "set": case["set"],
                                 "reason": f"HTTP {status}"})
                print(f'  ล้ม    {case["id"]} {case["name"]} — HTTP {status}')
                continue

            cards = [data["primary"], *data.get("alternatives", [])]
            ranked = [title_of.get(c["courseId"], c["courseId"]) for c in cards]
            percents = [c.get("matchScore") for c in cards]
            # คำอธิบายผ่านด่านตรวจหลักฐานหรือไม่ — ข้อมูลประกอบ ไม่ใช่เกณฑ์ตัดสิน
            grounded = [not (c.get("why") or {}).get("no_evidence", False) for c in cards]
            m = score(case, ranked)

            mark = "    " if m["top1_acceptable"] is None else (
                "ถูก " if m["top1_acceptable"] else "ผิด ")
            print(f'  {mark} {case["id"]} {time.time()-t0:5.1f}s  {case["name"][:40]:42s}'
                  f' {" > ".join(ranked[:3])}')

            records.append({
                "id": case["id"], "set": case["set"], "kind": case["kind"],
                "name": case["name"],
                "answers": case["answers"],
                "acceptable_programmes": case["acceptable_programmes"],
                "required_programmes": case["required_programmes"],
                "ambiguous_with": case["ambiguous_with"],
                "ranked": ranked, "percents": percents, "grounded": grounded,
                **m,
                "gap_1_to_3": (percents[0] - percents[2])
                if len(percents) >= 3 and None not in percents[:3] else None,
                "profile_text": data.get("profileText", ""),
                # ข้อความที่เข้าสูตรจัดอันดับจริง ต่างจาก profileText ที่รวมสายการเรียน
                # และสภาพแวดล้อมซึ่งไม่เข้าสูตร
                "query_text": (data.get("scoringDetail") or {}).get("queryText"),
                "answers_used": (data.get("scoringDetail") or {}).get("answersUsed"),
                "answers_not_scored": (data.get("scoringDetail") or {}).get("answersNotScored"),
                "cards": [card_detail(c, t) for c, t in zip(cards, ranked)],
                "summary": data.get("summary"),
                "engine": data.get("engine"),
                # response เต็มตามที่ API ส่งมา กรองเฉพาะชื่อช่องที่ส่อว่าเป็นความลับ
                "response": sanitise(data),
                "http_status": status, "seconds": round(time.time() - t0, 1),
            })

    # ── สรุป ─────────────────────────────────────────────────────────
    web = [r for r in records if r["set"] in ("tune", "holdout")]
    api = [r for r in records if r["set"] == "api"]

    if web:
        print()
        for key, label in (("top1_acceptable", "อันดับ 1 อยู่ในกลุ่มที่ยอมรับได้"),
                           ("hit@3", "มีสาขาที่ยอมรับได้ใน 3 อันดับแรก"),
                           ("required_all_in_top3", "สาขาที่กำหนดว่าต้องมี ติดครบใน 3 อันดับแรก")):
            g = [r for r in web if r.get(key) is not None]
            if not g:
                continue
            hit = sum(1 for r in g if r[key])
            lo, hi = wilson(hit, len(g))
            print(f"  {label:48s} {hit:2d}/{len(g):2d} = {hit/len(g)*100:3.0f}%"
                  f"   ช่วงความเชื่อมั่น 95% {lo*100:.0f}-{hi*100:.0f}%")

        ctrl = [r for r in web if r["kind"] == "control"]
        if ctrl:
            best = [r["percents"][0] for r in ctrl if r["percents"] and r["percents"][0] is not None]
            others = [r["percents"][0] for r in web
                      if r["kind"] == "scored" and r["percents"] and r["percents"][0] is not None]
            if best and others:
                print(f"\n  โปรไฟล์ควบคุม อันดับ 1 ได้ {best} "
                      f"· โปรไฟล์ที่มีเฉลยได้ {min(others)}-{max(others)}")
                print("  (ควบคุมควรต่ำกว่าอย่างเห็นได้ ถ้าสูงพอกันแปลว่าคะแนนไม่ได้สะท้อนความมั่นใจ)")

        top_counts: dict[str, int] = {}
        for r in web:
            if r["ranked"]:
                top_counts[r["ranked"][0]] = top_counts.get(r["ranked"][0], 0) + 1
        print("\n  สาขาที่ขึ้นอันดับ 1 บ่อยที่สุด (ดูอคติต่อหลักสูตรที่ถ้อยคำกว้าง)")
        for name, n in sorted(top_counts.items(), key=lambda kv: -kv[1])[:5]:
            print(f"    {n:2d} ครั้ง  {name}")

        ungrounded = sum(1 for r in web for g in r["grounded"] if not g)
        total_cards = sum(len(r["grounded"]) for r in web)
        if total_cards:
            print(f"\n  การ์ดที่คำอธิบายไม่ผ่านด่านตรวจหลักฐาน {ungrounded}/{total_cards}"
                  f" ({ungrounded/total_cards*100:.0f}%)")
            print("  (เป็นข้อมูลประกอบ ไม่ใช่เกณฑ์ตัดสินว่าสาขานั้นไม่เกี่ยวข้อง)")

    if api:
        bad = [r for r in api if not r["not_5xx"]]
        print(f"\n  ทดสอบหลังบ้านเมื่อข้อมูลขาด {len(api) - len(bad)}/{len(api)} เคสไม่ล้มด้วย 5xx")
        for r in bad:
            print(f"    HTTP {r['http_status']}  {r['id']} {r['name']} "
                  f"(เว้น {', '.join(r['omits_required'] or [])})")
        if bad:
            print("    หมายเหตุ: หน้าเว็บบังคับตอบครบทุกข้อ ผู้ใช้จึงสร้างคำขอแบบนี้ไม่ได้ "
                  "— เป็นข้อสังเกตสำหรับทีม ไม่ใช่ข้อบกพร่องที่ผู้ใช้เจอ")

    # ── เคสที่เรียกไม่สำเร็จ ต้องไม่หายไปจากสรุป ─────────────────────
    if problems:
        print(f"\n  ** เรียกไม่สำเร็จ {len(problems)} เคส — ตัวหารของทุกตัวชี้วัดข้างบนไม่รวมเคสเหล่านี้ **")
        for p in problems:
            print(f"    {p['id']} ({p['set']}) — {p['reason']}")
        print("    ถ้าเคสที่ล้มมีจำนวนมากหรือกระจุกในสาขาเดียว ตัวเลขข้างบนตีความไม่ได้")
    else:
        print("\n  เรียกสำเร็จทุกเคส")

    print("\n** เฉลยในชุดนี้ยังเป็นร่าง รอให้อาจารย์ยืนยัน · "
          "รายงานผลต้องระบุข้อนี้ วันที่วัด และสถานะคลังเอกสารเสมอ **")

    if args.out:
        Path(args.out).write_text(
            json.dumps({"api": args.api, "set": args.which, "cases_file": str(args.cases),
                        "records": records, "problems": problems},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"เก็บผลดิบไว้ที่ {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
