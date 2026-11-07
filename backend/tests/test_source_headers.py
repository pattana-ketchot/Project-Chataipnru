"""
header ที่มาของคำตอบ: คำตอบที่อ้างหลายฉบับต้องมีปุ่มเอกสารครบทุกฉบับ

    python -m tests.test_source_headers

ไม่ต้องใช้ฐานข้อมูล — ทุกข้อเรียกฟังก์ชันประกอบ header ตรง ๆ

อาการที่ชุดนี้คุมไว้ (ตรวจเจอ 3 พ.ย. 2569 บนเว็บจริง)

    ถาม : คณิตศาสตร์เรียนกี่หน่วยกิต
    ตอบ : … (พ.ศ. 2569) ไม่น้อยกว่า 124 หน่วยกิต · (พ.ศ. 2564) ไม่น้อยกว่า 130 หน่วยกิต
          ที่มา: ma69.pdf หน้า 1; ma64.pdf หน้า 6

คำตอบมีที่มาครบสองฉบับ แต่กล่อง "ข้อมูลเพิ่มเติม" ใต้คำตอบหายทั้งแถว เพราะ
`X-Source-Document` ส่งได้ฉบับเดียว พอคำตอบอ้างสองฉบับ หลังบ้านจึงไม่ส่ง header ใดเลย
"""
from __future__ import annotations

import base64
import json
import sys

from app.api.routes.web_compat import (_MAX_SOURCE_BUTTONS, _all_sources_header,
                                       _source_headers)

MA69 = {"course_id": "c1", "course_title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2569)",
        "file": "ma69.pdf", "page_start": 1, "page_end": 1,
        "document_id": "11111111-1111-1111-1111-111111111111"}
MA64 = {"course_id": "c2", "course_title": "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (พ.ศ. 2564)",
        "file": "ma64.pdf", "page_start": 6, "page_end": 7,
        "document_id": "22222222-2222-2222-2222-222222222222"}
NO_ID = {"course_id": "c3", "course_title": "เล่มที่ยังไม่มีรหัสเอกสาร",
         "file": "x.pdf", "page_start": 2, "page_end": 2, "document_id": None}


def check(no, name, cond, detail=""):
    if not cond:
        raise AssertionError(f"ข้อ {no} ({name}) ไม่ผ่าน — {detail}")
    print(f"  ผ่าน  ข้อ {no} {name}")


def decoded(headers: dict) -> list:
    raw = headers["X-Sources"]
    return json.loads(base64.b64decode(raw).decode("utf-8"))


def main(argv=None) -> int:
    # ── 1. สองฉบับ ต้องได้ครบสองรายการ ───────────────────────────────
    h = _all_sources_header([MA69, MA64])
    items = decoded(h)
    check(1, "ได้ครบสองฉบับ", len(items) == 2, items)
    check(1, "รหัสเอกสารตรงตามลำดับที่อ้าง",
          [i["id"] for i in items] == [MA69["document_id"], MA64["document_id"]], items)
    check(1, "มีเลขหน้าของแต่ละฉบับ", [i["page"] for i in items] == [1, 6], items)
    check(1, "มีชื่อไฟล์ของแต่ละฉบับ",
          [i["file"] for i in items] == ["ma69.pdf", "ma64.pdf"], items)
    check(1, "ภาษาไทยในชื่อหลักสูตรรอดการหุ้ม base64",
          items[0]["programme"].endswith("(พ.ศ. 2569)"), items[0]["programme"])

    # ── 2. จุดที่เป็นบั๊กจริง — ไม่มี "ฉบับเดียว" ก็ยังต้องส่ง ───────
    h = _source_headers(None, None, [MA69, MA64])
    check(2, "ไม่มี source เดี่ยวก็ยังมี X-Sources", "X-Sources" in h, h)
    check(2, "ไม่ส่ง X-Source-Document ปลอม ๆ มาด้วย",
          "X-Source-Document" not in h, h)
    check(2, "สองฉบับครบในนั้น", len(decoded(h)) == 2, h)

    # ── 3. ของเดิมต้องไม่เปลี่ยน ─────────────────────────────────────
    check(3, "ไม่มีที่มาเลย คืนว่างเหมือนเดิม", _source_headers(None, None, None) == {}, "")
    check(3, "source ไม่ใช่ dict ก็ไม่พัง", _source_headers(None, "x", None) == {}, "")
    check(3, "sources ไม่ใช่รายการก็ไม่พัง", _all_sources_header("x") == {}, "")
    check(3, "รายการว่างคืนว่าง", _all_sources_header([]) == {}, "")

    # ── 4. ฉบับที่ไม่มีรหัสเอกสาร ต้องไม่ถูกส่งไปทำปุ่ม ─────────────
    items = decoded(_all_sources_header([MA69, NO_ID]))
    check(4, "ตัดฉบับที่ไม่มีรหัสออก", len(items) == 1 and items[0]["id"] == MA69["document_id"],
          items)
    check(4, "เหลือศูนย์ก็ไม่ส่ง header", _all_sources_header([NO_ID]) == {}, "")

    # ── 5. จำกัดจำนวนปุ่ม ────────────────────────────────────────────
    many = [dict(MA69, document_id=f"{i}" * 8) for i in range(_MAX_SOURCE_BUTTONS + 3)]
    check(5, f"ส่งมากสุด {_MAX_SOURCE_BUTTONS} ฉบับ",
          len(decoded(_all_sources_header(many))) == _MAX_SOURCE_BUTTONS, "")

    # ── 6. header ยาวเกินต้องไม่ถูกส่ง ───────────────────────────────
    fat = [dict(MA69, course_title="ก" * 900), dict(MA64, course_title="ข" * 900)]
    check(6, "ยาวเกินขีดก็ไม่ส่งเลย ไม่ส่งของที่ถูกตัดครึ่ง",
          _all_sources_header(fat) == {}, "")

    # ── 7. คุมกลุ่ม — ฉบับเดียวยังได้รายการเดียว ────────────────────
    items = decoded(_all_sources_header([MA64]))
    check(7, "ฉบับเดียวได้หนึ่งรายการ", len(items) == 1 and items[0]["file"] == "ma64.pdf", items)

    print("\nผ่านทุกข้อ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
