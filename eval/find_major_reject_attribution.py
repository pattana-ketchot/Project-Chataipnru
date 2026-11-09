"""
แยกสาเหตุที่คำอธิบายถูกปฏิเสธ **เฉพาะการ์ดที่ผู้ใช้เห็น** ออกจากคีย์ที่โมเดลตอบเกินมา

    python -m eval.find_major_reject_attribution

อ่านจากผลที่บันทึกไว้แล้วเท่านั้น — **ไม่ยิง API และไม่เรียกโมเดลใหม่**

วิธีจับคู่
---------
บันทึกแต่ละแถวใน `rationale_reject` มีช่อง `evidence_titles` = รายชื่อหลักสูตรที่
**ส่งหลักฐานไปให้โมเดลจริงในคำขอนั้น** (สามใบ) จึงใช้เป็นกุญแจระบุคำขอได้
และใช้ตัดสินว่าแถวนั้นเป็น "การ์ดที่ผู้ใช้เห็น" หรือ "คีย์ที่โมเดลเพิ่มมาเอง"

    การ์ดที่ผู้ใช้เห็น   ชื่อหลักสูตรของแถวอยู่ใน evidence_titles ของคำขอนั้น
    คีย์ที่เกินมา        ไม่อยู่ใน evidence_titles — พรอมต์สั่งห้ามเพิ่ม แต่โมเดลเพิ่ม

เทียบกับอันดับที่ API คืนมาด้วย `courseId` → ชื่อการ์ด และปีฉบับจากชื่อหลักสูตร
เพื่อยืนยันว่าแถวที่นับเป็นการ์ดคือใบเดียวกับที่แสดงจริง
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).parent
OUT = HERE / "reject_attribution.json"
_YEAR = re.compile(r"25\d{2}")
ARMS = {"baseline": "fill_published_api_baseline.json",
        "fill_published+gened_cut": "fill_published_api_fill_published_gened_cut.json",
        "fill_reviewed_only+gened_cut2":
            "fill_published_api_fill_reviewed_only_gened_cut2.json"}


def edition(title: str) -> str:
    m = _YEAR.search(title or "")
    return m.group(0) if m else "ไม่ระบุปี"


def main() -> None:
    report = {"note": "แยกสาเหตุปฏิเสธเฉพาะการ์ดที่ผู้ใช้เห็น"
                      " · อ่านจากผลที่บันทึกไว้ ไม่เรียกโมเดลใหม่", "arms": {}}
    for arm, fname in ARMS.items():
        path = HERE / fname
        if not path.exists():
            print(f"ข้าม {arm}: ไม่มี {fname}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rejects = data.get("rationale_rejects") or []
        print("=" * 92)
        print(f"ARM {arm} · บันทึกสาเหตุ {len(rejects)} แถว"
              f" · คำขอ {len(data['cases'])} รายการ")

        # แบ่งบันทึกเป็นคำขอ **ตามลำดับที่เขียนลงไฟล์** ไม่ใช่ตามชุดหลักฐาน
        #
        # เคยแบ่งด้วย evidence_titles แล้วผิด เพราะสองคำขอของเคสต่างกันได้หลักสูตร
        # แปดใบชุดเดียวกันพอดี กุญแจจึงชนกันและนับซ้ำ (วัดแล้วว่าทำให้หายไป
        # 2 แถวที่เป็น quote/claims ตรวจไม่ผ่าน) · คำขอใหม่เริ่มเมื่อชื่อหลักสูตร
        # ซ้ำกับที่เจอแล้วในกลุ่มปัจจุบัน เพราะหนึ่งคำขอมีชื่อละหนึ่งครั้ง
        groups: list[list] = []
        cur: list = []
        seen: set[str] = set()
        for r in rejects:
            name = r.get("programme", "")
            if name in seen:
                groups.append(cur)
                cur, seen = [], set()
            cur.append(r)
            seen.add(name)
        if cur:
            groups.append(cur)
        print(f"แบ่งบันทึกได้ {len(groups)} คำขอ"
              f" (ขนาดกลุ่ม {[len(g) for g in groups]})")

        # ชุดหลักฐานของแต่ละเคส ดูจากที่มาของการ์ดใน response
        arm_rows, tally_cards, tally_extra = [], Counter(), Counter()
        for case in data["cases"]:
            shown = [v["programme"] for v in case["reason_checks"]]
            # หาคำขอที่ตรงกับเคสนี้: ชุด evidence_titles ที่ครอบชื่อการ์ดทั้งสาม
            idx = data["cases"].index(case)
            rows = groups[idx] if idx < len(groups) else None
            titles = tuple(rows[0].get("evidence_titles") or ()) if rows else ()
            match = (titles, rows) if rows else None
            print(f"\n--- เคส {case['id']} รอบ {case.get('round', 1)}"
                  f" · HTTP {case['http_status']} ---")
            print(f"  อันดับที่ผู้ใช้เห็น: {' > '.join(case['api_order'])}")
            if match is None:
                print("  ** จับคู่คำขอกับบันทึกสาเหตุไม่ได้ — ยังไม่ทราบสาเหตุรายใบ **")
                arm_rows.append({"case": case["id"], "matched": False})
                continue
            titles, rows = match
            print(f"  หลักฐานที่ส่งให้โมเดลจริง ({len(titles)} หลักสูตร):")
            for t in titles:
                print(f"      {t[:72]}")

            # สามชั้นที่ต้องแยก — เคยนับรวมกันจึงสรุปผิดในรายงานก่อนหน้า
            #   การ์ดที่ผู้ใช้เห็น      อยู่ใน reason_checks (route ตัดเหลือ 1+_MAX_ALTERNATIVES)
            #   ส่งหลักฐานแต่ไม่แสดง    อยู่ใน evidence_titles แต่ไม่ได้แสดง
            #   คีย์ที่โมเดลเพิ่มมาเอง   ไม่อยู่ใน evidence_titles เลย (พรอมต์ห้ามไว้)
            shown_names = [v["programme"] for v in case["reason_checks"]]

            def is_shown(name: str) -> bool:
                return any(s in name or name in s for s in shown_names)

            cards, sent_hidden, extra = [], [], []
            for r in rows:
                in_evidence = any(r["programme"] in t or t in r["programme"]
                                  for t in titles)
                if is_shown(r["programme"]):
                    cards.append(r)
                elif in_evidence:
                    sent_hidden.append(r)
                else:
                    extra.append(r)
            print(f"\n  โมเดลถูกถาม {len(titles)} หลักสูตร · หน้าเว็บแสดง"
                  f" {len(shown_names)} ใบ · ส่งหลักฐานแต่ไม่แสดง {len(sent_hidden)}")
            print(f"  การ์ดที่ผู้ใช้เห็น {len(cards)} ใบ")
            for v in case["reason_checks"]:
                rec = next((r for r in cards
                            if v["programme"] in r["programme"]
                            or r["programme"] in v["programme"]), None)
                # หาชื่อเต็มของหลักสูตรที่ส่งหลักฐานไป เพื่อระบุปีฉบับ
                full = next((t for t in titles
                             if v["programme"] in t or t in v["programme"]), "")
                verdict = rec["verdict"] if rec else "** ไม่มีบันทึกสาเหตุของใบนี้ **"
                print(f"    {v['programme'][:38]:40s} ฉบับ {edition(full):9s}"
                      f" {v['match_score']}% → {verdict}")
                print(f"      ข้อความก่อนตรวจ: "
                      f"{(rec['reason_raw'][:110] if rec and rec['reason_raw'] else '(ว่าง)')}")
                print(f"      ข้อความหลังตรวจ: {v['reason'][:110]}")
                if rec and rec.get("quote_raw"):
                    print(f"      ข้อความอ้างอิงที่ยกมา: {rec['quote_raw'][:100]}")
                print(f"      หลักฐานที่ส่งเข้าไปจริง: {len(rec['evidence_used']) if rec else 0}"
                      f" ตัวอักษร · ที่มาที่แสดง {v['source_files']} น.{v['source_pages']}")
                tally_cards[verdict] += 1
                arm_rows.append({
                    "case": case["id"], "matched": True, "kind": "การ์ดที่ผู้ใช้เห็น",
                    "programme": v["programme"], "full_title": full,
                    "edition": edition(full), "match_score": v["match_score"],
                    "verdict": verdict,
                    "reason_before_check": (rec or {}).get("reason_raw", ""),
                    "reason_after_check": v["reason"],
                    "quote_raw": (rec or {}).get("quote_raw", ""),
                    "evidence_used_chars": len((rec or {}).get("evidence_used", "")),
                    "source_files": v["source_files"], "source_pages": v["source_pages"],
                    "reason_from_model": v["reason_from_model"],
                    "no_evidence": v["no_evidence"]})

            print(f"\n  ส่งหลักฐานแต่ไม่แสดง {len(sent_hidden)} หลักสูตร"
                  f" — ผู้ใช้ไม่เห็นผลของใบเหล่านี้")
            for k, n in Counter(r["verdict"] for r in sent_hidden).most_common():
                print(f"    {k:44s} {n}")
            print(f"  คีย์ที่โมเดลเพิ่มมาเอง (พรอมต์ห้ามไว้) {len(extra)} คีย์")
            for r in extra:
                tally_extra[r["verdict"]] += 1
            for k, n in Counter(r["verdict"] for r in extra).most_common():
                print(f"    {k:44s} {n}")
            arm_rows += [{"case": case["id"], "matched": True, "kind": kind,
                          "programme": r["programme"], "verdict": r["verdict"]}
                         for kind, grp in (("ส่งหลักฐานแต่ไม่แสดง", sent_hidden),
                                           ("คีย์ที่โมเดลเพิ่มมาเอง", extra))
                         for r in grp]

        print(f"\n### สรุปของแขน {arm}")
        print("  เฉพาะการ์ดที่ผู้ใช้เห็น:")
        for k, n in tally_cards.most_common():
            print(f"    {k:44s} {n}")
        print("  คีย์ที่โมเดลเพิ่มมาเอง:")
        for k, n in tally_extra.most_common():
            print(f"    {k:44s} {n}")
        report["arms"][arm] = {"cards": dict(tally_cards), "extra_keys": dict(tally_extra),
                               "rows": arm_rows}

    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nบันทึกลง {OUT.name}")


if __name__ == "__main__":
    main()
