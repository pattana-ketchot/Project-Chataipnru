"""
ทดสอบส่วนที่ไม่แตะฐานข้อมูลของ subjects_db.py

    python pipeline/mko/test_subjects_publish.py

ไม่ต่อฐาน ไม่ต่อเน็ต — ทดสอบการอ่าน/รวมไฟล์ แผนการยกหลักสูตรที่เผยแพร่อยู่มาด้วย เกณฑ์ตรวจรับ
ต่อไฟล์ และการปฏิเสธไฟล์ที่ผู้ตรวจยังไม่ยืนยัน · ส่วนที่เขียนฐาน (INSERT/คัดลอก/ตรวจหลังเผยแพร่)
**ไม่ได้ถูกทดสอบที่นี่** ต้องซ้อมกับฐานทดสอบก่อนใช้จริง

สิ่งที่ตั้งใจพิสูจน์
--------------------
1. cs66_subjects.json ผ่านเกณฑ์ตรวจรับ และเข้มเท่าเดิม (ยอด 96 · ขั้นต่ำกลุ่ม 7/5 · รหัสที่ต้องพบ)
2. เกณฑ์มาจาก `_gates` ของไฟล์ ไม่ใช่ค่าคงที่ของ cs66 — แก้ข้อมูลให้ผิด ต้องตก
3. เผยแพร่หลักสูตรใหม่ ต้องไม่ทำให้หลักสูตรที่เผยแพร่อยู่หาย (plan_publication)
4. ไฟล์ที่ `_gates.reviewed` ไม่เป็น true ถูกปฏิเสธเมื่อจะเผยแพร่ แต่ซ้อมได้
"""
from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import subjects_db as P  # noqa: E402

CS66 = HERE / "published-data" / "cs66_subjects.json"
GROUP = "กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา"
N = 0


def check(name: str, cond: bool, detail: object = "") -> None:
    global N
    N += 1
    if not cond:
        raise AssertionError(f"ข้อ {N} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {N} {name}")


def failures(f: dict, publish: bool = False) -> list[str]:
    """ข้อที่ไม่ผ่านของการตรวจรับหนึ่งไฟล์ (เก็บข้อความที่ตัวตรวจพิมพ์ไว้ ไม่ให้รกผลทดสอบ)"""
    P.CHECKS, P.FAILURES[:] = 0, []
    with redirect_stdout(io.StringIO()):
        P.review_file(f, publish)
    return list(P.FAILURES)


def cs66() -> dict:
    return P.load_subject_files([str(CS66)])[0]


def broken(change) -> list[str]:
    f = copy.deepcopy(cs66())
    change(f)
    return failures(f)


def t1_load() -> None:
    """อ่านและรวมไฟล์"""
    f = cs66()
    check("อ่าน cs66 ได้ครบ", (len(f["subjects"]), len(f["prerequisites"]), f["title"])
          == (83, 6, "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาการคอมพิวเตอร์ (พ.ศ. 2566)"))
    check("เกณฑ์ของ cs66 อยู่ในไฟล์", f["gates"] == {
        "reviewed": True, "required_credits": 96, "group_floors": {GROUP: [7, 5]},
        "expect_subjects": ["4121202"], "expect_prerequisites": [["4121204", "4121202"]]}, f["gates"])
    check("รหัสซ้ำถูกยุบเหลือแถวแรก (83 แถว -> 82 รหัส)", len(P.unique_subjects(f["subjects"])) == 82)
    first = [s for s in f["subjects"] if s["code"] == "0010302"][0]
    check("แถวที่เก็บคือแถวแรกของรหัสนั้น",
          [s for s in P.unique_subjects(f["subjects"]) if s["code"] == "0010302"][0] is first)
    check("คู่วิชาบังคับก่อนซ้ำถูกยุบ",
          len(P.unique_prerequisites(f["prerequisites"] + f["prerequisites"][:2])) == 6)
    try:
        P.load_subject_files([str(CS66), str(CS66)])
        raised = False
    except ValueError:
        raised = True
    check("ส่งหลักสูตรเดียวกันสองไฟล์ = ผิดพลาด ไม่เขียนทับกันเงียบ ๆ", raised)
    with tempfile.TemporaryDirectory() as tmp:
        other = Path(tmp) / "x_subjects.json"
        payload = json.loads(CS66.read_text(encoding="utf-8"))
        payload["_อ่านก่อนใช้"]["หลักสูตร"] = "หลักสูตรทดสอบ (พ.ศ. 2500)"
        del payload["_gates"]
        other.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        both = P.load_subject_files([str(CS66), str(other)])
        check("หลายไฟล์ = หลายหลักสูตร เรียงตามที่ส่ง",
              [b["name"] for b in both] == ["cs66_subjects.json", "x_subjects.json"]
              and both[1]["gates"] == {})
        check("ไฟล์ที่ไม่มี _gates: ซ้อมตรวจรับได้ (ไม่มีเกณฑ์เฉพาะเล่ม)", failures(both[1]) == [],
              failures(both[1]))
        check("แต่ถูกปฏิเสธเมื่อจะเผยแพร่", any("reviewed" in x for x in failures(both[1], publish=True)))


def t2_cs66_review() -> None:
    """cs66 ผ่าน และเกณฑ์เข้มเท่าเดิม"""
    check("cs66 ผ่านเกณฑ์ตรวจรับ (ซ้อม)", failures(cs66()) == [], failures(cs66()))
    check("cs66 ผ่านเกณฑ์ตรวจรับ (จะเผยแพร่)", failures(cs66(), publish=True) == [])
    n = P.CHECKS
    # เดิม 14 จุด (หลักฐาน รหัส/ชื่อ needs_review ข้อกำหนด รหัสซ้ำ ยอด 96 กลุ่ม 3 วิชาบังคับก่อน 3 หลักฐานการตรวจ 2)
    # เพิ่ม: ชื่อหลักสูตร · ไฟล์หลักฐานเดียวกัน · รหัสที่ต้องพบ 2 · ผู้ตรวจยืนยัน — ไม่มีข้อใดหายไป
    check("จุดตรวจของ cs66 ครบ 14 จุดเดิม + 5 จุดใหม่", n == 19, n)

    def one(what, change, word):
        got = broken(change)
        check(f"{what} -> ตก", any(word in x for x in got), got)

    one("แก้หน่วยกิตวิชาบังคับ (ยอดไม่เท่า 96)",
        lambda f: f["subjects"][0].__setitem__("credits", 2), "หน่วยกิตรวมของวิชาบังคับ")
    one("จัด 4124813 เป็น required (ยอดเป็น 98 และกลุ่มไม่มีฝั่งต้องเรียน)",
        lambda f: [s.__setitem__("requirement", "required") for s in f["subjects"] if s["code"] == "4124813"],
        "หน่วยกิตรวมของวิชาบังคับ")
    one("ตัวเลือกในกลุ่มเหลือตัวเดียว",
        lambda f: f.__setitem__("subjects", [s for s in f["subjects"] if s["code"] != "4124815"])
        or f.__setitem__("prerequisites", [p for p in f["prerequisites"] if p["subject_code"] != "4124815"]),
        "ครบทั้งสองฝั่ง")
    one("ตัวเลือกต่ำกว่าขั้นต่ำ 5",
        lambda f: [s.__setitem__("credits", 4) for s in f["subjects"] if s["code"] == "4124814"],
        "ตัวเลือกทุกตัว")
    one("ชื่อกลุ่มใน _gates ไม่ตรงกับข้อมูล (เดิมข้ามเงียบ)",
        lambda f: f["gates"].__setitem__("group_floors", {"กลุ่มที่ไม่มี": [7, 5]}), "กลุ่มที่ไม่มี")
    one("แถว needs_review", lambda f: f["subjects"][3].__setitem__("status", "needs_review"), "needs_review")
    one("ข้อกำหนดนอกสี่ค่า", lambda f: f["subjects"][3].__setitem__("requirement", "optional"), "สี่ค่า")
    one("หลักฐานขาดข้อความ", lambda f: f["subjects"][3]["evidence"].__setitem__("quote", " "), "หลักฐาน")
    one("แถวอ้างไฟล์หลักฐานคนละไฟล์",
        lambda f: f["subjects"][3]["evidence"].__setitem__("file", "other.pdf"), "ไฟล์หลักฐานเดียวกัน")
    one("ชื่อไทยว่าง", lambda f: f["subjects"][3].__setitem__("name_th", None), "ชื่อไทย")
    one("รหัสซ้ำที่ไม่ได้รายงาน", lambda f: f["subjects"].append(copy.deepcopy(f["subjects"][5])), "รหัสซ้ำ")
    one("วิชาบังคับก่อนอ้างรหัสนอกรายการ",
        lambda f: f["prerequisites"][0].__setitem__("prerequisite_code", "9999999"), "อ้างรหัสที่อยู่ในรายการ")
    one("วิชาบังคับก่อนอ้างตัวเอง",
        lambda f: f["prerequisites"][0].__setitem__("prerequisite_code", f["prerequisites"][0]["subject_code"]),
        "ของตัวเอง")
    one("เจ้าของวิชาบังคับก่อนไม่มีหลักฐานว่าตรวจคำอธิบายแล้ว",
        lambda f: [s.__setitem__("prereq_checked_page", None) for s in f["subjects"] if s["code"] == "4121204"],
        "ตรวจคำอธิบายของวิชานั้นแล้ว")
    one("รหัสที่ไฟล์ระบุว่าต้องพบหายไป",
        lambda f: f["gates"].__setitem__("expect_subjects", ["1234567"]), "ต้องพบ")
    one("วิชาบังคับก่อนที่ไฟล์ระบุว่าต้องพบหายไป",
        lambda f: f.__setitem__("prerequisites", f["prerequisites"][1:]), "ต้องพบ")
    one("จำนวนรหัสไม่ตรงกับ _gates.unique_codes",
        lambda f: f["gates"].__setitem__("unique_codes", 81), "รหัสไม่ซ้ำ")
    one("จำนวนวิชาบังคับก่อนไม่ตรงกับ _gates.prerequisites",
        lambda f: f["gates"].__setitem__("prerequisites", 7), "จำนวนวิชาบังคับก่อน")
    one("ไม่มีชื่อหลักสูตร", lambda f: f.__setitem__("title", None), "ชื่อหลักสูตร")


def t3_reviewed_flag() -> None:
    """ไฟล์ที่ผู้ตรวจยังไม่ยืนยัน"""
    for value in (False, None, "true", 1):
        f = cs66()
        f["gates"]["reviewed"] = value
        check(f"reviewed = {value!r}: ซ้อมได้", failures(f) == [])
        check(f"reviewed = {value!r}: ถูกปฏิเสธเมื่อจะเผยแพร่",
              [x for x in failures(f, publish=True) if "ปฏิเสธการเผยแพร่" in x] != [])
    extracted = sorted(p for p in CS66.parent.glob("*_subjects.json") if p.name != CS66.name)
    for path in extracted:
        f = P.load_subject_files([str(path)])[0]
        if f["gates"].get("reviewed") is True:
            # ผู้ตรวจยืนยันแล้ว ต้องมีบันทึกว่าตรวจอะไร และผ่านเกณฑ์ตรวจรับเมื่อจะเผยแพร่
            check(f"{path.name}: ยืนยันแล้ว มีบันทึกการตรวจ และผ่านเกณฑ์ตรวจรับเมื่อเผยแพร่",
                  bool(f["gates"].get("review_note")) and failures(f, publish=True) == [],
                  failures(f, publish=True))
            continue
        check(f"{path.name}: ออกจากตัวสกัดโดยยังไม่ยืนยัน (reviewed = false) จึงเผยแพร่ไม่ได้",
              f["gates"].get("reviewed") is False
              and any("ปฏิเสธการเผยแพร่" in x for x in failures(f, publish=True)))
        if (f["payload"].get("_ผลด่านสกัด") or {}).get("พร้อมให้ตรวจ"):
            check(f"{path.name}: ไฟล์ที่ตัวสกัดบอกว่าพร้อมให้ตรวจ ผ่านเกณฑ์ตรวจรับของตัวเผยแพร่ด้วย",
                  failures(f) == [], failures(f))


def t4_plan() -> None:
    """แผนการเผยแพร่: ส่งมา + ยกของที่เผยแพร่อยู่มา"""
    live = {"cs66": (82, 6), "ma64": (70, 10)}
    plan = P.plan_publication({"cs61": (72, 12)}, live)
    check("เผยแพร่หลักสูตรใหม่: ของที่เผยแพร่อยู่ถูกยกมาครบ",
          plan == {"replace": [], "new": ["cs61"], "carry": ["cs66", "ma64"],
                   "expected": {"cs66": (82, 6), "ma64": (70, 10), "cs61": (72, 12)}}, plan)
    plan = P.plan_publication({"cs66": (81, 5), "cs61": (72, 12)}, live)
    check("ส่งหลักสูตรที่มีอยู่แล้วมาอีก: แทนที่ ไม่ยกแถวเดิมมา และใช้จำนวนของไฟล์",
          plan["replace"] == ["cs66"] and plan["new"] == ["cs61"] and plan["carry"] == ["ma64"]
          and plan["expected"] == {"ma64": (70, 10), "cs66": (81, 5), "cs61": (72, 12)}, plan)
    plan = P.plan_publication({}, live)
    check("รอบที่ไม่ส่งรายวิชาเลย (เช่นเผยแพร่เฉพาะรายการอาชีพ): ยกมาทั้งหมด ไม่มีอะไรหาย",
          plan["carry"] == ["cs66", "ma64"] and plan["expected"] == live, plan)
    plan = P.plan_publication({"cs66": (82, 6)}, {})
    check("ฐานที่ยังไม่มีรายวิชาเลย", plan == {"replace": [], "new": ["cs66"], "carry": [],
                                             "expected": {"cs66": (82, 6)}}, plan)
    f = cs66()
    check("จำนวนที่ใช้วางแผนของ cs66 = รหัสไม่ซ้ำ 82 · วิชาบังคับก่อน 6",
          (len(P.unique_subjects(f["subjects"])), len(P.unique_prerequisites(f["prerequisites"]))) == (82, 6))


def main() -> int:
    print("ทดสอบส่วนที่ไม่แตะฐานของ subjects_db.py")
    for fn in (t1_load, t2_cs66_review, t3_reviewed_flag, t4_plan):
        print(f"\n[{fn.__name__}] {fn.__doc__ or ''}".rstrip())
        fn()
    print(f"\nผ่านทั้ง {N} ข้อ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
