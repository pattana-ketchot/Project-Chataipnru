"""
ทดสอบตัวแกะของ extract_all_subjects.py — ไม่เปิด PDF ไม่แตะฐานข้อมูล

    python pipeline/mko/test_extract_all_subjects.py

ทุกข้อเป็น assert ธรรมดา ล้มแล้วหยุดทันทีพร้อมบอกว่าข้อไหน (แบบเดียวกับ pipeline/crawl/test_programs.py)
บรรทัดทดสอบย่อจากรูปที่พบจริงในเล่ม (ระบุเล่ม/หน้าไว้ที่แต่ละข้อ)

สิ่งที่ตั้งใจพิสูจน์
--------------------
1. อักขระ Private Use และช่องว่างทุกชนิดถูกปรับก่อนเก็บ และนิคหิตความกว้างศูนย์กลับเป็นสระอำ
   โดยไม่แตะช่องว่างจริง
2. หัวข้อกลุ่มทุกรูปที่พบถูกอ่านชื่อ/หน่วยกิต/ไม่น้อยกว่า ถูก
3. รหัสอยู่บรรทัดเดียวกับชื่อ กับรหัสอยู่บรรทัดของตัวเอง ได้แถวเหมือนกัน
4. ชื่อที่ขึ้นบรรทัดใหม่ไม่ถูกต่อเอาเอง — ไม่มีหลักฐาน = needs_review
5. บรรทัดที่แกะไม่ได้ไม่หายเงียบ
6. วิชาบังคับก่อนที่ไม่ใช่รายการรหัสล้วน ไม่ออกแถว และไม่ถูกนับว่าตรวจแล้ว
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import extract_all_subjects as X  # noqa: E402

N = 0


def check(name: str, cond: bool, detail: object = "") -> None:
    global N
    N += 1
    if not cond:
        raise AssertionError(f"ข้อ {N} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {N} {name}")


def rows(*lines, page: int = 1) -> list:
    """บรรทัดทดสอบ: สตริง = ช่องเดียว · tuple = หลายช่อง · (int,) = เปลี่ยนหน้า"""
    out = []
    for line in lines:
        if isinstance(line, int):
            page = line
            continue
        out.append(X.Row(page, 0.0, list(line) if isinstance(line, tuple) else [line]))
    return out


def listing(*lines):
    subjects, roots, problems = X.parse_listing(rows(*lines))
    X.finish_groups(roots, {})
    X.finish_names(subjects, {})
    for s in subjects:
        s["requirement"], s["basis"] = X.requirement_of(s)
        s["status"] = "needs_review" if s["problems"] else "candidate"
    return subjects, roots, problems


def t1_text() -> None:
    """อักขระ Private Use · ช่องว่าง · สระอำ"""
    pua = "หนวยกิต กลุม วชา ปน ผูเรียน"
    check("แปลง PUA แล้วได้คำไทยมาตรฐาน", X.normalise(pua) == "หน่วยกิต กลุ่ม วิชา ปั้น ผู้เรียน",
          X.normalise(pua))
    check("ไม่มี PUA ของฟอนต์ไทยเหลือ", not X._PRIVATE.search(X.normalise(pua)))
    check("PUA ของฟอนต์สัญลักษณ์ไม่ถูกแปลง (ต้องถูกจับเป็นชื่อไม่สะอาด)",
          bool(X._PRIVATE.search(X.normalise("ชีววิทยา "))))
    check("ช่องว่างทุกชนิดถูกยุบ/ตัดตอนเทียบ",
          X.squeeze("ภาษา ไทย​ เพื่อ\n\tการ　สื่อสาร") == "ภาษาไทยเพื่อการสื่อสาร")
    check("ํ + า รวมเป็น ำ (รวมกรณีมีวรรณยุกต์คั่น)",
          X.normalise("สํา นํ้า") == "สำ น้ำ", X.normalise("สํา นํ้า"))

    def chars(text, zero_at=()):
        x, out = 0.0, []
        for i, ch in enumerate(text):
            w = 0.0 if i in zero_at else 5.0
            out.append({"c": ch, "bbox": (x, 0, x + w, 10)})
            x += w
        return out

    check("นิคหิตความกว้างศูนย์ + า = ำ (bio2568 หน้า 45 \"ค าอธิบาย\")",
          X._line_cells(chars("ค าอธิบายรายวิชา", zero_at={1}), 16) == ["คำอธิบายรายวิชา"])
    kept = X._line_cells(chars("ผู้น า ผู้ตาม"), 16)
    check("ช่องว่างจริงหน้า า ไม่ถูกแปลง (food66: \"เป็นผู้น า ผู้ตาม\")", kept == ["ผู้น า ผู้ตาม"], kept)
    check("และชื่อที่ยังมีรูปนั้นถูกจับ", bool(X._BAD_AM.search(kept[0])))
    check("ำ ในตำแหน่งที่เป็นไปไม่ได้ถูกจับ (ma64 \"กำรจัดกำรศึกษำ\")",
          bool(X._BAD_AM.search("กำรจัดกำรศึกษำ")) and not X._BAD_AM.search("การนำเสนอและกำหนดการ"))


def t2_headers() -> None:
    """หัวข้อกลุ่ม"""
    h = X.parse_header("1. หมวดวิชาศึกษาทั่วไป ไม่น้อยกว่า 30 หน่วยกิต")
    check("หมวด + ไม่น้อยกว่า", h and (h["name"], h["credits"], h["minimum"])
          == ("หมวดวิชาศึกษาทั่วไป", 30, True), h)
    h = X.parse_header("1.1 กลุ่มวิชาบังคับ 24 หน่วยกิต")
    check("หัวข้อมีจุด หน่วยกิตตายตัว", h and (h["number"], h["dotted"], h["name"], h["credits"],
                                               h["minimum"]) == ("1.1", True, "กลุ่มวิชาบังคับ", 24, False), h)
    h = X.parse_header("2.2.3) กลุ่มเทคโนโลยีและวิธีการทางซอฟต์แวร์ 24 หน่วยกิต")
    check("หัวข้อ 2.2.3)", h and h["number"] == "2.2.3" and h["credits"] == 24, h)
    h = X.parse_header("(2) กลุ่มวิชาเลือก 9 หน่วยกิต")
    check("หัวข้อ (2) (bio2568 หน้า 33)", h and (h["number"], h["name"]) == ("2", "กลุ่มวิชาเลือก"), h)
    h = X.parse_header("กลุ่มวิชาสิ่งทอและเครื่องนุ่งห่ม")
    check("หัวข้อไม่มีเลข (ds2564 หน้า 19)", h and h["number"] is None and h["credits"] is None, h)
    h = X.parse_header("2.4 กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา")
    check("หัวข้อที่หน่วยกิตตกไปบรรทัดถัดไป", h and h["credits"] is None and not h["minimum"], h)
    check("รหัสวิชาไม่ใช่หัวข้อ", X.parse_header("0010102 ภาษาไทยเพื่อการสื่อสาร 3(3-0-6)") is None)
    check("\"6 หน่วยกิต\" ไม่ใช่หัวข้อ (ds2564 หน้า 15)", X.parse_header("6 หน่วยกิต") is None)
    check("ข้อความกำกับมีเลขไม่ใช่กลุ่ม (ht61 หน้า 25)",
          X.parse_header("2.3.2 ให้เลือกศึกษาไม่น้อยกว่า 5 หน่วยกิต จากรายวิชาต่อไปนี้") is None)
    check("หมวดจากหัวข้อ ไม่ใช่จากรหัส", X.section_of("หมวดการศึกษาทั่วไป") == "หมวดวิชาศึกษาทั่วไป"
          and X.section_of("หมวดเลือกเสรี") == "หมวดวิชาเลือกเสรี" and X.section_of("หมวดอื่น") is None)
    check("หน่วยกิต 3(2-2-5) · 3(0-135) · 5(450) · ช่องว่างข้างใน",
          [X._split_credits(t)[1:] for t in ("ก 3(2-2-5)", "ก 3(0-135)", "ก 5(450)", "ก 3 ( 2 - 2 - 5 )")]
          == [("3(2-2-5)", 3), ("3(0-135)", 3), ("5(450)", 5), ("3(2-2-5)", 3)])
    check("รูปที่ไม่รู้จักไม่ถูกเดา (food66 หน้า 24 พิมพ์ \"21-2-3)\")", X._split_credits("21-2-3)")[1] is None)


HEAD = ("1. หมวดวิชาศึกษาทั่วไป ไม่น้อยกว่า 30 หน่วยกิต", "1.1 กลุ่มวิชาบังคับ 24 หน่วยกิต",
        "1) กลุ่มวิชาภาษาและการสื่อสาร 9 หน่วยกิต")


def t3_inline_and_standalone() -> None:
    """รหัสอยู่บรรทัดเดียวกับชื่อ กับรหัสอยู่บรรทัดของตัวเอง"""
    inline, _, p1 = listing(*HEAD,
                            ("0010102", "ภาษาไทยเพื่อการสื่อสาร", "3(3-0-6)"),
                            "Thai Language for Communication",
                            "0010202 ภาษาอังกฤษเพื่อพัฒนาทักษะการเรียน 3(3-0-6)",
                            "English for Study Skills Development")
    alone, _, p2 = listing(*HEAD,
                           "0010102", "ภาษาไทยเพื่อการสื่อสาร", "Thai Language for Communication", "3(3-0-6)",
                           "0010202", "ภาษาอังกฤษเพื่อพัฒนาทักษะการเรียน",
                           "English for Study Skills Development", "3(3-0-6)")
    pick = lambda ss: [(s["code"], s["name_th"], s["name_en"], s["credits"], s["hours"], s["status"],
                        s["group"].path(), s["requirement"]) for s in ss]
    check("สองรูปได้แถวเหมือนกัน", pick(inline) == pick(alone), (pick(inline), pick(alone)))
    check("ค่าที่ได้", pick(inline)[0] == (
        "0010102", "ภาษาไทยเพื่อการสื่อสาร", "Thai Language for Communication", 3, "3(3-0-6)", "candidate",
        ["หมวดวิชาศึกษาทั่วไป", "กลุ่มวิชาบังคับ", "กลุ่มวิชาภาษาและการสื่อสาร"], "required"), pick(inline)[0])
    check("ไม่มีปัญหาระดับหน้ารายการ", not p1 and not p2, (p1, p2))
    two, _, _ = listing(*HEAD, ("4124813", "การเตรียมความพร้อม", "2(90)"),
                        "Preparation for Professional Internship and Cooperative", "Education")
    check("ชื่ออังกฤษสองบรรทัดถูกต่อครบ (cs66 หน้า 19)",
          two[0]["name_en"] == "Preparation for Professional Internship and Cooperative Education")


def t4_wrapped_names() -> None:
    """ชื่อไทยขึ้นบรรทัดใหม่"""
    lines = (*HEAD, ("5001001", "ภาษาอังกฤษสำหรับการจัดการเทคโนโลยีการเกษตร", "3(3-0-6)"), "สมัยใหม่",
             "English for Modern Agricultural Technology Management")
    s = listing(*lines)[0][0]
    check("ไม่มีหลักฐานรอยต่อ = needs_review ไม่ต่อเอง (atm หน้า 22)",
          s["status"] == "needs_review" and s["name_th"] is None, s["problems"])
    parts = ["ภาษาอังกฤษสำหรับการจัดการเทคโนโลยีการเกษตร", "สมัยใหม่"]
    name, why = X.join_wrapped(parts, [("ภาษาอังกฤษสำหรับการจัดการเทคโนโลยีการเกษตรสมัยใหม่", "", 27)])
    check("ที่อื่นพิมพ์ติดกันในบรรทัดเดียว = ต่อไม่เว้นวรรค",
          name == "ภาษาอังกฤษสำหรับการจัดการเทคโนโลยีการเกษตรสมัยใหม่" and "27" in why, (name, why))
    name, _ = X.join_wrapped(["ความเป็นไทย วิถีชาติ", "และศาสตร์พระราชา"],
                             [("ความเป็นไทย วิถีชาติ และศาสตร์พระราชา", "", 30)])
    check("ที่อื่นพิมพ์เว้นวรรคที่รอยต่อ = ต่อโดยเว้นวรรค", name == "ความเป็นไทย วิถีชาติ และศาสตร์พระราชา", name)
    name, _ = X.join_wrapped(parts, [("ภาษาอังกฤษสำหรับการจัดการ", "เทคโนโลยีการเกษตรสมัยใหม่", 44)])
    check("ที่อื่นขึ้นบรรทัดใหม่คนละจุดก็ใช้เป็นหลักฐานได้",
          name == "ภาษาอังกฤษสำหรับการจัดการเทคโนโลยีการเกษตรสมัยใหม่", name)
    name, why = X.join_wrapped(parts, [(parts[0], parts[1], 44)])
    check("ที่อื่นขึ้นบรรทัดใหม่จุดเดียวกัน = ไม่ใช่หลักฐาน", name is None, why)
    name, why = X.join_wrapped(parts, [("".join(parts), "", 27), (" ".join(parts), "", 31)])
    check("หลักฐานขัดกัน = ไม่ต่อ", name is None and "ขัดกัน" in why, why)
    g = listing("1. หมวดวิชาเฉพาะ ไม่น้อยกว่า 94 หน่วยกิต", "2.2.5 กลุ่มวิชาบูรณาการทางการแพทย์แผน",
                "ไทยประยุกต์", ("6031201", "ธรรมานามัย", "2(1-2-3)"), "Dhammanamai")[0][0]
    check("ชื่อกลุ่มขึ้นบรรทัดใหม่และยืนยันไม่ได้ = แถวใต้กลุ่มเป็น needs_review (attm หน้า 21)",
          g["status"] == "needs_review", g["problems"])


def t5_nothing_dropped_silently() -> None:
    """บรรทัดที่แกะไม่ได้ต้องถูกรายงาน"""
    ss, _, problems = listing(*HEAD, "003010 เกษตรเพื่อการพัฒนาคุณภาพชีวิต 3(3-0-6)",
                              ("0010102", "ภาษาไทยเพื่อการสื่อสาร", "3(3-0-6)"),
                              "Thai Language for Communication")
    check("รหัสหกหลักไม่กลายเป็นรายวิชา แต่ถูกรายงาน (attm หน้า 18)",
          [s["code"] for s in ss] == ["0010102"] and len(problems) == 1 and "003010" in problems[0], problems)
    ss, _, problems = listing(*HEAD, ("0040101", "การตระหนักรู้และปรับตัว", "2(1-2-3)"),
                              ("0040102", "Awareness and Adaptation in Disruptive World", "2(1-2-3)"),
                              "องค์กรแห่งความสุข", "Happy Organization",
                              ("0040103", "ทักษะชีวิต", "2(1-2-3)"), "Life Skills")
    check("บรรทัดเหลื่อม: แถวที่ไม่มีชื่อไทยเป็น needs_review (atm หน้า 20)",
          ss[1]["status"] == "needs_review" and ss[1]["name_th"] is None, ss[1]["problems"])
    check("และแถวถัดไปจนถึงหัวข้อถัดไปถูกทำเครื่องหมายด้วย",
          ss[2]["status"] == "needs_review" and problems, ss[2]["problems"])
    ss, _, _ = listing(*HEAD, ("0010102", "ภาษาไทยเพื่อการสื่อสาร", "3(3-0-6)"), 2,
                       "Thai Language for Communication")
    check("รายการคร่อมหน้าเป็น needs_review", ss[0]["status"] == "needs_review", ss[0]["problems"])
    ss, _, problems = listing(*HEAD, "0010102 ภาษาไทย 3(3-0-6) 0010202 ภาษาอังกฤษ 3(3-0-6)")
    check("รหัสที่สองในบรรทัดเดียวกันถูกรายงาน", any("ไม่ได้อยู่ต้นบรรทัด" in p for p in problems), problems)


def t6_requirement() -> None:
    """ข้อกำหนดจากถ้อยคำในเล่ม"""
    ss, roots, _ = listing(
        "2. หมวดวิชาเฉพาะ ไม่น้อยกว่า 94 หน่วยกิต",
        "2.1 กลุ่มวิชาแกน 6 หน่วยกิต",
        ("4121101", "แคลคูลัส", "3(3-0-6)"), "Calculus",
        ("4121102", "สถิติ", "3(3-0-6)"), "Statistics",
        "2.3 กลุ่มวิชาเลือก ไม่น้อยกว่า 15 หน่วยกิต",
        "1) กลุ่มเครือข่าย",
        ("4123301", "เครือข่าย", "3(2-2-5)"), "Networks",
        "2.4 กลุ่มวิชาฝึกประสบการณ์วิชาชีพหรือสหกิจศึกษา", "ไม่น้อยกว่า 7 หน่วยกิต",
        ("4124813", "การเตรียมความพร้อม", "2(90)"), "Preparation",
        "ให้เลือกรายวิชาต่อไปนี้ ไม่น้อยกว่า 5 หน่วยกิต",
        ("4124814", "การฝึกประสบการณ์วิชาชีพ", "5(450)"), "Internship",
        ("4124815", "สหกิจศึกษา", "6(540)"), "Cooperative Education",
        "3. หมวดวิชาเลือกเสรี ไม่น้อยกว่า 6 หน่วยกิต",
        "เลือกจากรายวิชาที่เปิดสอนในมหาวิทยาลัย")
    check("บังคับ / เลือก / ต้องเรียนในกลุ่ม / ให้เลือกในกลุ่ม (รูปเดียวกับ cs66 หน้า 19)",
          [s["requirement"] for s in ss] == ["required", "required", "elective", "required_in_group",
                                             "choose_group", "choose_group"], [s["requirement"] for s in ss])
    g = ss[3]["group"]
    check("หน่วยกิตของหัวข้อที่ตกบรรทัดถูกเก็บ พร้อมขั้นต่ำของส่วนให้เลือก",
          (g.credits, g.minimum, g.note_floor) == (7, True, 5), (g.credits, g.minimum, g.note_floor))
    check("G5 ยอดกลุ่มบังคับตรงหัวข้อ", X.gate_structure(roots)[0] == X.PASS, X.gate_structure(roots))
    status, lines = X.gate_total(roots, 6 + 15 + 7 + 6)
    check("G7 บังคับ 6 + เลือก 15 + กลุ่มฝึก 7 + เสรี 6", status == X.PASS, lines)
    check("G7 ไม่ตรงยอดที่ตรวจแล้ว = ไม่ผ่าน", X.gate_total(roots, 130)[0] == X.FAIL)
    ss[1]["credits"] = 2
    check("G5 จับยอดไม่ตรง", X.gate_structure(roots)[0] == X.FAIL)
    alt, _, _ = listing("2. หมวดวิชาเฉพาะ ไม่น้อยกว่า 97 หน่วยกิต",
                        "2.3 กลุ่มวิชาฝึกประสบการณ์วิชาชีพ หรือสหกิจศึกษา 7 หน่วยกิต",
                        ("4193801", "การเตรียมฝึกประสบการณ์วิชาชีพ", "2(90)"), "Preparation",
                        ("4194801", "การฝึกประสบการณ์วิชาชีพ", "5(450)"), "Professional Internship", "หรือ",
                        ("4194802", "สหกิจศึกษา", "6(540)"), "Cooperative Education")
    check("บรรทัด \"หรือ\" คั่นสองวิชา = ให้เลือกอย่างใดอย่างหนึ่ง (bio2568 หน้า 39)",
          [s["requirement"] for s in alt] == ["required_in_group", "choose_group", "choose_group"],
          [s["requirement"] for s in alt])
    nested, _, problems = listing("2. หมวดวิชาเฉพาะ ไม่น้อยกว่า 97 หน่วยกิต",
                                  "2.2.1) วิชาเอกผลิตภัณฑ์จุลินทรีย์",
                                  "(1) กลุ่มวิชาบังคับ 3 หน่วยกิต", ("4191001", "จุลชีววิทยา", "3(2-2-5)"), "A",
                                  "(2) กลุ่มวิชาเลือก 9 หน่วยกิต",
                                  "(1) กลุ่มวิชาผลิตภัณฑ์จุลินทรีย์", ("4191002", "ยีสต์", "3(2-2-5)"), "B",
                                  "(2) กลุ่มวิชาการควบคุมคุณภาพ", ("4191003", "คุณภาพ", "3(2-2-5)"), "C")
    check("เลขเริ่ม 1 ใหม่ = ลูกของหัวข้อก่อนหน้า (bio2568 หน้า 33)",
          [s["requirement"] for s in nested] == ["required", "elective", "elective"]
          and nested[2]["group"].path()[-2:] == ["กลุ่มวิชาเลือก", "กลุ่มวิชาการควบคุมคุณภาพ"] and not problems,
          ([s["group"].path() for s in nested], problems))


def t7_sections() -> None:
    """หาช่วงหน้าจากหัวข้อ"""
    doc = rows("สารบัญ", "3.1.3 รายวิชา", "0010102 ก 3(3-0-6)", 2, "3.1.4) แผนการศึกษา", 3,
               "3.1.5 คำอธิบายรายวิชา", 4, "รายวิชา", "3.2 ชื่อ-สกุล ตำแหน่งและคุณวุฒิของอาจารย์", "หมวดที่ 4")
    found, why = X.locate_sections(doc)
    check("เจอหัวข้อครบและจบที่ 3.2 (คำลอย \"รายวิชา\" ในตารางไม่นับเมื่อมีหัวข้อที่มีเลข)",
          found == {"listing": 1, "plan": 3, "desc": 4, "desc_end": 6}, (found, why))
    found, why = X.locate_sections(doc + rows("3.1.3 รายวิชา", page=9))
    check("หัวข้อซ้ำ = ไม่เลือกให้เอง", found is None and "ต้องพบที่เดียว" in why[-1], why)
    found, why = X.locate_sections(doc[:5])
    check("ไม่มีจุดจบของคำอธิบาย = ไม่พร้อม", found is None, why)
    found, _ = X.locate_sections(rows("3.1.3 รำยวิชำ", "3.1.4 แผนกำรศึกษำ", "3.1.5 ค ำอธิบำยรำยวิชำ", "หมวดที่ 4"))
    check("หัวข้อที่ฟอนต์สลับ า/ำ ยังหาเจอ (ma64) — ตัวชื่อวิชาที่เสียจะตกด่าน G1/G4 เอง", found is not None)


def t8_prerequisites() -> None:
    """วิชาบังคับก่อน"""
    names = {"4121202": "การเขียนโปรแกรมภาษาคอมพิวเตอร์ 1", "4121204": "การเขียนโปรแกรมภาษาคอมพิวเตอร์ 2",
             "4122202": "โครงสร้างข้อมูล", "4123501": "การออกแบบและวิเคราะห์อัลกอริทึม",
             "4124814": "การฝึกประสบการณ์วิชาชีพ", "4124813": "การเตรียมความพร้อม",
             "4113301": "การวิเคราะห์การถดถอย", "4112204": "ความน่าจะเป็นและสถิติ", "4111101": "หลักสถิติ",
             "6032204": "เวชกรรมแผนไทย 2", "4132126": "อาหารเพื่อความงาม"}
    desc = rows(
        ("4121202", "การเขียนโปรแกรมภาษาคอมพิวเตอร์ 1", "3(2-2-5)"), "Computer Language Programming 1",
        "ขั้นตอนการเขียนและการพัฒนาโปรแกรม",
        "2.2.3) กลุ่มเทคโนโลยีและวิธีการทางซอฟต์แวร์ 24 หน่วยกิต",
        ("4121204", "การเขียนโปรแกรมภาษาคอมพิวเตอร์ 2", "3(2-2-5)"), "Computer Language Programming 2",
        "วิชาบังคับก่อน : 4121202 การเขียนโปรแกรม", "ภาษาคอมพิวเตอร์ 1", "การพัฒนาระบบงาน",
        2,
        ("4123501", "การออกแบบและวิเคราะห์อัลกอริทึม", "3(2-2-5)"), "Algorithms",
        "วิชาบังคับก่อน : 4122202 โครงสร้างข้อมูล และ", "4121204 การเขียนโปรแกรมภาษาคอมพิวเตอร์ 2", "เนื้อหา",
        ("4124814", "การฝึกประสบการณ์วิชาชีพ", "5(450)"), "Internship",
        "วิชาบังคับก่อน : 4124813 การเตรียมความพร้อม และนักศึกษามีคุณสมบัติตามที่คณะกำหนด",
        ("4113301", "การวิเคราะห์การถดถอย", "3(3-0-6)"), "Regression",
        "วิชาบังคับก่อน : 4112204 ความน่าจะเป็นและสถิติ หรือ 4111101 หลักสถิติ",
        ("6032204", "เวชกรรมแผนไทย 2", "2(1-2-3)"), "วิชาบังคับก่อน : เวชกรรมแผนไทย 1",
        ("4132126", "เครื่องมือปฏิบัติการสำหรับวิทยาศาสตร์เครื่องสำอาง", "3(1-4-4)"), "Laboratory Instruments",
        ("4122202", "โครงสร้างข้อมูล", "3(2-2-5)"), "Data Structures",
        "นักศึกษาต้องผ่านการเรียนไม่น้อยกว่า 90 หน่วยกิต")
    blocks, prereqs, notes = X.parse_descriptions(desc, names)
    pairs = [(p["subject_code"], p["prerequisite_code"]) for p in prereqs]
    check("รายการรหัสล้วนออกแถว รวมชื่อที่ขึ้นบรรทัดใหม่และ \"และ\" ข้ามบรรทัด (cs66 หน้า 40)",
          pairs == [("4121204", "4121202"), ("4123501", "4122202"), ("4123501", "4121204")], pairs)
    check("ข้อความยกมาอยู่หน้าเดียวกับบรรทัดเงื่อนไขและมีรหัสทั้งคู่",
          prereqs[0]["evidence"]["pdf_page"] == 1 and "4121204" in prereqs[0]["evidence"]["quote"]
          and "4121202" in prereqs[0]["evidence"]["quote"], prereqs[0]["evidence"])
    check("วิชาที่ไม่มีข้อความเงื่อนไข = ตรวจแล้ว (บล็อกจบที่หัวข้อกลุ่ม)", blocks["4121202"]["checked"] == 1)
    check("วิชาที่ออกแถว = ตรวจแล้ว", blocks["4121204"]["checked"] == 1 and blocks["4123501"]["checked"] == 2)
    for code, word in (("4124814", "เงื่อนไขอื่น"), ("4113301", "หรือ"), ("6032204", "ไม่มีรหัส"),
                       ("4132126", "ไม่ตรงกับชื่อในหน้ารายการ"), ("4122202", "แบบอื่น")):
        check(f"{code}: ไม่ออกแถว ไม่นับว่าตรวจแล้ว และถูกบันทึก ({word})",
              blocks[code]["checked"] is None and not any(o == code for o, _ in pairs)
              and any(n.startswith(code) and word in n for n in notes), notes)


def main() -> int:
    print("ทดสอบตัวแกะรายวิชา (extract_all_subjects.py)")
    for fn in (t1_text, t2_headers, t3_inline_and_standalone, t4_wrapped_names,
               t5_nothing_dropped_silently, t6_requirement, t7_sections, t8_prerequisites):
        print(f"\n[{fn.__name__}] {fn.__doc__ or ''}".rstrip())
        fn()
    print(f"\nผ่านทั้ง {N} ข้อ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
