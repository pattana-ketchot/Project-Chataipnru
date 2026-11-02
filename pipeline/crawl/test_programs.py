"""
ทดสอบตัวอ่านหน้าเว็บหลักสูตร — ไม่ต่อเน็ต ไม่แตะฐานข้อมูล

    python -m pipeline.crawl.test_programs

ไม่ใช้ pytest เพราะโมดูลนี้ต้องรันได้ทั้งบนเครื่องและในคอนเทนเนอร์ที่ไม่มี pytest
ทุกข้อเป็น assert ธรรมดา ล้มแล้วหยุดทันทีพร้อมบอกว่าข้อไหน

สิ่งที่ตั้งใจพิสูจน์
--------------------
1. อ่านหน้าปกติได้ครบทุกช่อง
2. "ไม่พบช่อง" ไม่เท่ากับ "ช่องว่าง" และไม่เท่ากับ "อ่านหน้าไม่สำเร็จ"
3. โครงหน้าเปลี่ยน ต้องบอกว่าเปลี่ยน ไม่ใช่คืนหน้าที่ทุกช่องว่าง
4. ไม่เดาปีหลักสูตร และไม่เดาระดับเมื่อแปลงคำไม่ได้
5. โทกับเอกของสาขาเดียวกันไม่ปนกัน
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pipeline.crawl.programs import (  # noqa: E402
    EMPTY, FOUND, MISSING, PAGE_OK, PAGE_STRUCTURE_CHANGED,
    parse_detail, parse_index, program_id_of,
)

URL = "https://sci.pnru.ac.th/program_detail.php?id=2"
NOW = "2569-10-30T00:00:00+00:00"

# ── หน้าปกติ ย่อจากโครงจริงของ sci.pnru.ac.th (ตรวจ 30 ต.ค. 2569) ────────
FULL = """
<h1>คณิตศาสตร์</h1>
<img class="detail-cover" src="/uploads/programs/cover.jpg" alt="คณิตศาสตร์">
<div class="content-block">
  <h2>รายละเอียดหลักสูตร</h2>
  <p>ศึกษาหลักสูตรพื้นฐานและขั้นสูงทางคณิตศาสตร์</p>
  <h3>ปรัชญา</h3>
  <p>มุ่งผลิตบัณฑิตด้านคณิตศาสตร์</p>
  <h3>อาชีพที่สามารถประกอบได้</h3>
  <p>1. นักวิชาการ<br /> 2. นักสถิติ<br /> 3. นักวิจัย</p>
  <h3>คุณสมบัติผู้สมัคร</h3>
  <p>ม.6 หรือเทียบเท่า<br /> ใช้เกรดเฉลี่ยสะสม</p>
</div>
<aside>
  <ul class="info-list">
    <li><span>ระดับ</span><strong>bachelor</strong></li>
    <li><span>ระยะเวลาเรียน</span><strong>4 years</strong></li>
    <li><span>ค่าเล่าเรียน</span><strong class="multiline-value">12,000 บาท/ภาคการศึกษา</strong></li>
  </ul>
  <a class="btn" href="/uploads/programs/abc.pdf">ดาวน์โหลดหลักสูตร</a>
</aside>
<article class="lecturer-card">
  <img src="/uploads/lecturers/a.png" alt="ก">
  <h3>ปกรชัย เมืองโคตร</h3>
  <p>ผู้ช่วยศาสตราจารย์</p>
  <a class="lecturer-email" href="mailto:a@example.com">a@example.com</a>
</article>
<article class="lecturer-card">
  <img src="/uploads/lecturers/b.png" alt="ข">
  <h3>ปรีชา จั่นกล้า</h3>
</article>
"""


def check(no: int, name: str, cond: bool, detail: str = "") -> None:
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def t1_normal() -> None:
    p = parse_detail(FULL, URL, "2", NOW, level_hint=None)
    f = p.fields
    check(1, "อ่านหน้าปกติ", p.status == PAGE_OK, p.status)
    check(1, "ชื่อสาขา", f["title"]["value"] == "คณิตศาสตร์", f["title"])
    check(1, "คำโปรย", f["description"]["status"] == FOUND)
    check(1, "ปรัชญา", f["philosophy"]["status"] == FOUND)
    check(1, "อาชีพแตกเป็นรายการและตัดเลขลำดับ",
          f["careers"]["value"] == ["นักวิชาการ", "นักสถิติ", "นักวิจัย"], f["careers"]["value"])
    check(1, "คุณสมบัติ 2 บรรทัด", len(f["qualifications"]["value"]) == 2)
    check(1, "ระดับดิบ", f["level_raw"]["value"] == "bachelor")
    check(1, "ระดับไทย", f["level_th"]["value"] == "ปริญญาตรี")
    check(1, "ระยะเวลา", f["duration"]["value"] == "4 years")
    check(1, "ค่าเล่าเรียน", "12,000" in f["tuition"]["value"])
    check(1, "ลิงก์เอกสารเป็น URL เต็ม",
          f["documents"]["value"][0]["url"].endswith("/uploads/programs/abc.pdf"))
    check(1, "เวลาและที่มาติดมาด้วย", p.source_url == URL and p.fetched_at == NOW)


def t2_lecturers() -> None:
    p = parse_detail(FULL, URL, "2", NOW)
    lec = p.fields["lecturers"]["value"]
    check(2, "อ่านอาจารย์ครบทุกใบ", len(lec) == 2, len(lec))
    check(2, "ชื่อ ตำแหน่ง อีเมล รูป ครบในใบแรก",
          lec[0] == {"name": "ปกรชัย เมืองโคตร", "position": "ผู้ช่วยศาสตราจารย์",
                     "email": "a@example.com", "image_url": "/uploads/lecturers/a.png"}, lec[0])
    check(2, "ใบที่ไม่มีตำแหน่ง/อีเมล คืน None ไม่ใช่สตริงว่าง",
          lec[1]["position"] is None and lec[1]["email"] is None, lec[1])


def t3_missing_vs_empty() -> None:
    """หัวใจของข้อ 2 — สามความหมายต้องแยกกันได้"""
    # ก. ไม่มีหัวข้ออาชีพเลย
    no_careers = FULL.replace("<h3>อาชีพที่สามารถประกอบได้</h3>\n  <p>1. นักวิชาการ<br /> 2. นักสถิติ<br /> 3. นักวิจัย</p>", "")
    a = parse_detail(no_careers, URL, "2", NOW).fields["careers"]
    check(3, "ไม่พบหัวข้ออาชีพ = missing", a["status"] == MISSING, a)

    # ข. มีหัวข้อแต่เนื้อหาว่าง
    empty_careers = FULL.replace("<p>1. นักวิชาการ<br /> 2. นักสถิติ<br /> 3. นักวิจัย</p>", "<p></p>")
    b = parse_detail(empty_careers, URL, "2", NOW).fields["careers"]
    check(3, "มีหัวข้อแต่ว่าง = empty", b["status"] == EMPTY, b)

    # ค. ไม่มีกล่องข้อมูลสำคัญ
    no_info = FULL.replace('<ul class="info-list">', "<ul class='other'>")
    c = parse_detail(no_info, URL, "2", NOW).fields
    check(3, "ไม่พบกล่องข้อมูลสำคัญ = ระดับ/ระยะเวลา/ค่าเรียน เป็น missing",
          all(c[k]["status"] == MISSING for k in ("level_raw", "duration", "tuition")), c["level_raw"])

    # ง. ไม่มีการ์ดอาจารย์เลย
    no_lec = FULL.split('<article class="lecturer-card">')[0]
    d = parse_detail(no_lec, URL, "2", NOW).fields["lecturers"]
    check(3, "ไม่พบการ์ดอาจารย์ = missing ไม่ใช่รายการว่าง", d["status"] == MISSING, d)

    # จ. ไม่มีลิงก์ PDF
    no_pdf = FULL.replace('<a class="btn" href="/uploads/programs/abc.pdf">ดาวน์โหลดหลักสูตร</a>', "")
    e = parse_detail(no_pdf, URL, "2", NOW).fields["documents"]
    check(3, "ไม่พบลิงก์เอกสาร = missing", e["status"] == MISSING, e)

    # ฉ. ทุกช่องที่อ่านไม่เจอถูกรวมไว้ในหมายเหตุของหน้า
    page = parse_detail(no_info, URL, "2", NOW)
    check(3, "หน้าบอกรายชื่อช่องที่อ่านไม่เจอ",
          any("อ่านไม่เจอ" in n for n in page.notes), page.notes)


def t4_structure_changed() -> None:
    p = parse_detail("<html><body><div>ปิดปรับปรุง</div></body></html>", URL, "2", NOW)
    check(4, "โครงหน้าเปลี่ยน = structure_changed", p.status == PAGE_STRUCTURE_CHANGED, p.status)
    check(4, "ไม่คืนช่องข้อมูลปลอม ๆ มาให้เอาไปใช้ต่อ", p.fields == {}, p.fields)

    entries, notes = parse_index("<html><body>ไม่มีลิงก์อะไรเลย</body></html>")
    check(4, "หน้ารายการว่าง = ไม่มีรายการ + มีหมายเหตุเตือน",
          entries == [] and any("โครงหน้าอาจเปลี่ยน" in n for n in notes), notes)


def t5_no_year_no_guess() -> None:
    p = parse_detail(FULL, URL, "2", NOW)
    y = p.fields["curriculum_year"]
    check(5, "ไม่เดาปีหลักสูตร", y["status"] == MISSING and y["value"] is None, y)
    check(5, "บอกเหตุผลว่าทำไมไม่มีปี", "PDF" in (y["note"] or ""), y)

    odd = FULL.replace("<strong>bachelor</strong>", "<strong>ป.ตรี 4 ปี</strong>")
    lv = parse_detail(odd, URL, "2", NOW).fields
    check(5, "แปลงระดับไม่ได้ = missing ไม่เดา", lv["level_th"]["status"] == MISSING, lv["level_th"])
    check(5, "แต่ยังเก็บค่าดิบไว้ให้คนดู", lv["level_raw"]["value"] == "ป.ตรี 4 ปี", lv["level_raw"])


def t6_master_doctoral() -> None:
    index_html = """
    <a href="program_detail.php?id=26"><h3>(ปริญญาโท) การจัดการเทคโนโลยีการเกษตร</h3></a>
    <a href="program_detail.php?id=27"><h3>(ปริญญาเอก) การจัดการเทคโนโลยีการเกษตร</h3></a>
    """
    entries, _ = parse_index(index_html)
    check(6, "แยกสองรายการด้วยเลข id", {e.source_program_id for e in entries} == {"26", "27"})
    hints = {e.source_program_id: e.level_hint for e in entries}
    check(6, "อ่านระดับจากวงเล็บหน้าชื่อได้",
          hints == {"26": "ปริญญาโท", "27": "ปริญญาเอก"}, hints)

    master = FULL.replace("<strong>bachelor</strong>", "<strong>master</strong>")
    p = parse_detail(master, URL, "26", NOW, level_hint="ปริญญาโท")
    check(6, "ระดับตรงกันทั้งสองแหล่ง ไม่มีหมายเหตุขัดกัน",
          not any("ไม่ตรงกัน" in n for n in p.notes), p.notes)

    q = parse_detail(master, URL, "27", NOW, level_hint="ปริญญาเอก")
    check(6, "ระดับขัดกันต้องขึ้นหมายเหตุ ไม่เลือกข้างเอง",
          any("ไม่ตรงกัน" in n for n in q.notes), q.notes)


def t7_source_id() -> None:
    check(7, "อ่านเลข id จาก URL", program_id_of("https://x/program_detail.php?id=19") == "19")
    check(7, "ไม่มี id = None ไม่เดา", program_id_of("https://x/program_detail.php") is None)
    check(7, "id ที่ไม่ใช่ตัวเลข = None", program_id_of("https://x/program_detail.php?id=abc") is None)


def t8_bullet_markers() -> None:
    """ตัดเครื่องหมายหัวข้อย่อยหน้ารายการ โดยไม่แตะอักขระกลางข้อความ"""
    old = "<p>1. นักวิชาการ<br /> 2. นักสถิติ<br /> 3. นักวิจัย</p>"

    # ก. ดาวกับขีด แบบที่เว็บคณะใช้กับหลักสูตรปริญญาโท
    star = FULL.replace(old, "<p>* นักวิชาการ<br />- นักสถิติ<br />• นักวิจัย</p>")
    a = parse_detail(star, URL, "2", NOW).fields["careers"]["value"]
    check(8, "ตัด * - • ที่ต้นบรรทัด",
          a == ["นักวิชาการ", "นักสถิติ", "นักวิจัย"], a)

    # ข. อักขระจากฟอนต์ไอคอน (Private Use Area) แบบที่เจอจริงกับ id=27
    icon = FULL.replace(old, "<p> นักวิชาการ<br /> นักสถิติ<br /> นักวิจัย</p>")
    b = parse_detail(icon, URL, "2", NOW).fields["careers"]["value"]
    check(8, "ตัด U+F0FC ที่ต้นบรรทัด",
          b == ["นักวิชาการ", "นักสถิติ", "นักวิจัย"], b)
    check(8, "ไม่เหลือ U+F0FC ในผลลัพธ์",
          not any("" in x for x in b), b)

    # ข2. อักขระ Private Use ตัวอื่นที่ยังไม่ยืนยันว่าเป็นไอคอน ต้องไม่ถูกลบ
    #     ช่วงนี้ฟอนต์ไทยรุ่นเก่าใช้เก็บรูปสระด้วย ลบทั้งช่วงแล้วจะกินตัวอักษรจริง
    other = FULL.replace(old, "<p> นักวิชาการ<br /> นักสถิติ</p>")
    b2 = parse_detail(other, URL, "2", NOW).fields["careers"]["value"]
    check(8, "อักขระ Private Use ตัวอื่นไม่ถูกลบ",
          b2 == [" นักวิชาการ", " นักสถิติ"], b2)

    # ค. อักขระเดียวกันที่อยู่กลางข้อความต้องอยู่ครบ
    mid = FULL.replace(old, "<p>* เจ้าหน้าที่วิจัย-พัฒนา<br />* นักวิเคราะห์ระบบ • ฐานข้อมูล</p>")
    c = parse_detail(mid, URL, "2", NOW).fields["careers"]["value"]
    check(8, "ขีดกลางและบุลเล็ตกลางข้อความไม่ถูกแตะ",
          c == ["เจ้าหน้าที่วิจัย-พัฒนา", "นักวิเคราะห์ระบบ • ฐานข้อมูล"], c)

    # ง. เลขลำดับยังตัดได้เหมือนเดิม และตัดได้แม้มีบุลเล็ตนำหน้าเลข
    num = FULL.replace(old, "<p>* 1. นักวิชาการ<br />2) นักสถิติ</p>")
    d = parse_detail(num, URL, "2", NOW).fields["careers"]["value"]
    check(8, "บุลเล็ตนำหน้าเลขลำดับ ตัดได้ทั้งคู่",
          d == ["นักวิชาการ", "นักสถิติ"], d)

    # จ. บรรทัดที่มีแต่เครื่องหมาย ต้องไม่ทำให้ข้อมูลหาย
    only = FULL.replace(old, "<p>—<br />นักสถิติ</p>")
    e = parse_detail(only, URL, "2", NOW).fields["careers"]["value"]
    check(8, "บรรทัดที่มีแต่เครื่องหมาย เก็บไว้ ไม่ทิ้งเงียบ",
          e == ["—", "นักสถิติ"], e)


def main() -> int:
    print("ทดสอบตัวอ่านหน้าเว็บหลักสูตร")
    for fn in (t1_normal, t2_lecturers, t3_missing_vs_empty, t4_structure_changed,
               t5_no_year_no_guess, t6_master_doctoral, t7_source_id,
               t8_bullet_markers):
        print(f"\n[{fn.__name__}] {fn.__doc__ or ''}".rstrip())
        fn()
    print("\nผ่านทั้งหมด")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
