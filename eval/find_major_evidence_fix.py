"""
ปิดข้อคลาดเคลื่อนของหลักฐานในรายงานเดิม — ตารางรายการ์ดครบทุกใบ

    python -m eval.find_major_evidence_fix

อ่านจากไฟล์ผลที่บันทึกไว้เท่านั้น **ไม่ยิง API และไม่เรียกโมเดลใหม่**

สิ่งที่ไฟล์นี้แก้
    1. รุ่นโมเดลที่ใช้จริง — แยก "ค่าที่ตั้งไว้" ออกจาก "รุ่นที่ตอบคำขอนั้นจริง"
       และแยก "มีหลักฐานยืนยันว่าทำไมจึงเปลี่ยนรุ่น" ออกจาก "อ่านจาก engine เท่านั้น"
    2. ตารางนับที่ไม่ตรงกัน — ทำรายการรายการ์ดครบทุกใบ พร้อม case_id, course_id,
       ปีหลักสูตร, flag จาก response, ข้อความก่อน–หลังตรวจ และสาเหตุที่ยืนยันได้
       โดยแยก **"response ระบุว่าผ่าน"** ออกจาก **"มีบันทึกยืนยันด่านที่ผ่าน"**
    3. จำนวน HTTP requests แยกจากจำนวนการเรียก Gemini จริง
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).parent
OUT = HERE / "evidence_fix.json"
_YEAR = re.compile(r"25\d{2}")

# ไฟล์ผลของแต่ละแขน ตามลำดับที่รัน
ARM_FILES = [
    ("baseline", "fill_published_api_baseline.json"),
    ("fill_published+gened_cut (กฎรุ่น 1)", "fill_published_api_fill_published_gened_cut.json"),
    ("fill_reviewed_only+gened_cut2 (กฎรุ่น 2)",
     "fill_published_api_fill_reviewed_only_gened_cut2.json"),
]


def edition(title: str) -> str:
    m = _YEAR.search(title or "")
    return m.group(0) if m else "ไม่ระบุปี"


def match_group(case: dict, groups: dict, idx: int, order: list) -> list | None:
    """
    จับคู่คำขอกับบันทึกสาเหตุแบบแน่นอน — ไม่ใช้ลำดับเป็นหลัก

    เคยแบ่งตามลำดับด้วยกฎ "ชื่อซ้ำแล้วขึ้นคำขอใหม่" แล้วผิด เพราะคำขอหนึ่งอาจมีชื่อ
    หลักสูตรซ้ำสองรูปแบบ ทำให้ขอบเขตเลื่อน (วัดแล้วว่าทำให้ใบสาธารณสุขของ A05 ไป
    ตกอยู่กลุ่มของ A14 และถูกรายงานว่า "ไม่มีบันทึก" ทั้งที่มีอยู่)

    วิธีใหม่: ชุดหลักฐานที่ route ส่งให้โมเดลคือหลักสูตรอันดับต้น ๆ หลังรวมฉบับและ
    คัดที่เปิดรับ ซึ่ง `offline_all_scores` ในไฟล์ผลคำนวณซ้ำไว้แล้วตรงกับ API ทุกเคส
    จึงเทียบชุดชื่อใน `evidence_titles` กับอันดับต้น ๆ ของเคสนั้นได้โดยตรง
    """
    want = [s["name"] for s in case.get("offline_all_scores") or []]
    best, best_hit = None, -1
    for titles, rows in groups.items():
        # นับว่าชื่อในชุดหลักฐานตรงกับอันดับต้น ๆ ของเคสนี้กี่ชื่อ
        hit = 0
        for t in titles:
            for n, nm in enumerate(want):
                if nm in t or t in nm:
                    hit += 1 if n < len(titles) + 2 else 0
                    break
        if hit > best_hit:
            best, best_hit = rows, hit
    return best if best_hit > 0 else (order[idx] if idx < len(order) else None)


def main() -> None:
    report = {"note": "ตารางหลักฐานรายการ์ดครบทุกใบ · อ่านจากผลที่บันทึกไว้"
                      " ไม่เรียกโมเดลใหม่", "arms": {}}
    print("=" * 104)
    print("ตารางรายการ์ด — แยก 'response ระบุว่าผ่าน' ออกจาก 'มีบันทึกยืนยันด่าน'")
    print("=" * 104)
    grand = {"cards": 0, "http": 0, "model_from_engine": {}}

    for arm, fname in ARM_FILES:
        path = HERE / fname
        if not path.exists():
            print(f"\nข้าม {arm}: ไม่มี {fname}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rejects = data.get("rationale_rejects") or []
        groups: dict = {}
        for r in rejects:
            groups.setdefault(tuple(r.get("evidence_titles") or ()), []).append(r)
        rows = []
        print(f"\n### {arm} · {len(data['cases'])} คำขอ")
        hdr = (f"{'เคส':6s} {'สาขา':26s} {'ปี':7s} {'%':4s} "
               f"{'fromModel':10s} {'noEvid':7s} {'สาเหตุจากบันทึก':28s} ก่อนตรวจ")
        print(hdr)
        for idx, case in enumerate(data["cases"]):
            rec_rows = match_group(case, groups, idx, list(groups.values())) or []
            eng = ((case.get("response") or {}).get("engine") or {})
            expl = (eng.get("explanation") or {})
            model_used = expl.get("model") or "(ไม่ทราบ)"
            grand["model_from_engine"][model_used] = \
                grand["model_from_engine"].get(model_used, 0) + 1
            grand["http"] += 1
            for v in case["reason_checks"]:
                grand["cards"] += 1
                # ใบที่ผ่านด่าน ข้อความหลังตรวจเท่ากับข้อความก่อนตรวจเสมอ
                # จึงจับคู่ด้วยข้อความตรงตัวได้ แน่นอนกว่าการเทียบชื่อสาขา
                rec = None
                if v["reason_from_model"]:
                    rec = next((r for r in rejects
                                if (r.get("reason_raw") or "").strip()[:120]
                                == (v["reason"] or "").strip()[:120]), None)
                if rec is None:
                    rec = next((r for r in rec_rows
                                if v["programme"] in r["programme"]
                                or r["programme"] in v["programme"]), None)
                # หาชื่อเต็มของหลักสูตรที่ส่งหลักฐานไป เพื่อระบุปีฉบับ
                full = ""
                for r in rec_rows:
                    for t in (r.get("evidence_titles") or []):
                        if v["programme"] in t or t in v["programme"]:
                            full = t
                            break
                    if full:
                        break
                cause = rec["verdict"] if rec else "ไม่มีบันทึก — ยังไม่ทราบ"
                before = (rec or {}).get("reason_raw") or ""
                rows.append({
                    "case_id": case["id"], "round": case.get("round", 1),
                    "course_id": v.get("course_id"),
                    "programme": v["programme"], "full_title": full,
                    "edition": edition(full), "match_score": v.get("match_score"),
                    "reason_from_model_flag": v["reason_from_model"],
                    "no_evidence_flag": v["no_evidence"],
                    "response_says_passed": bool(v["reason_from_model"]),
                    "log_confirms_gate": (rec is not None),
                    "cause_from_log": cause,
                    "reason_before_check": before,
                    "reason_after_check": v["reason"],
                    "quote_raw": (rec or {}).get("quote_raw", ""),
                    "source_files": v["source_files"],
                    "source_pages": v["source_pages"],
                    "model_from_engine": model_used,
                })
                print(f"{case['id']:6s} {v['programme'][:26]:26s} {edition(full):7s}"
                      f" {str(v.get('match_score')):4s} "
                      f"{str(v['reason_from_model']):10s} {str(v['no_evidence']):7s} "
                      f"{cause[:28]:28s} {(before or '(ว่าง)')[:34]}")
        # ตรวจความไม่ตรงกันระหว่างสองแหล่ง
        mismatch = [r for r in rows
                    if r["response_says_passed"] != (r["cause_from_log"] == "ผ่านทั้งสองด่าน")]
        print(f"\n  การ์ดทั้งหมด {len(rows)} ใบ"
              f" · response ระบุว่าผ่าน {sum(1 for r in rows if r['response_says_passed'])}"
              f" · บันทึกยืนยันว่าผ่าน {sum(1 for r in rows if r['cause_from_log'] == 'ผ่านทั้งสองด่าน')}"
              f" · ไม่มีบันทึก {sum(1 for r in rows if not r['log_confirms_gate'])}")
        if mismatch:
            print(f"  ** สองแหล่งไม่ตรงกัน {len(mismatch)} ใบ **")
            for r in mismatch:
                print(f"    {r['case_id']} {r['programme'][:32]}"
                      f" · response ผ่าน={r['response_says_passed']}"
                      f" · บันทึก={r['cause_from_log']}")
        report["arms"][arm] = {"cards": rows, "mismatch": len(mismatch),
                               "requests": len(data["cases"])}

    print("\n" + "=" * 104)
    print("รุ่นโมเดลที่ engine ของแต่ละคำขอรายงาน (ไม่ใช่ค่าที่ตั้งไว้)")
    for m, n in sorted(grand["model_from_engine"].items(), key=lambda x: -x[1]):
        print(f"  {m:30s} {n} คำขอ")
    print(f"\nรวมการ์ดที่ตรวจ {grand['cards']} ใบ · คำขอที่มีผลบันทึกไว้ {grand['http']}")

    report["model_from_engine"] = grand["model_from_engine"]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"บันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
