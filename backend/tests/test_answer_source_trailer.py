"""
ทดสอบที่มาที่ /chat-web ส่งต่อท้ายสตรีม (api/routes/web_compat.py)

    cd backend && python tests/test_answer_source_trailer.py

ไม่ต่อฐานข้อมูล ไม่เรียกโมเดล — ใช้ session จำลองและเหตุการณ์ SSE จำลอง

สิ่งที่ต้องพิสูจน์ เรียงตามความสำคัญ
----------------------------------
1. ที่มาต้องมาจาก document_id ที่หลังบ้านยืนยัน ไม่ใช่จากข้อความที่ AI เขียน
   (คำตอบที่เขียนว่า "cs61.pdf หน้า 129" แต่ไม่มี metadata ต้องไม่ได้ปุ่ม)
2. ต้องส่งต่อท้ายเฉพาะเมื่อผู้เรียกขอ — ผู้เรียกรุ่นเก่าต้องได้สตรีมเหมือนเดิมทุกตัวอักษร
3. ที่อยู่ต้นทางของไฟล์ (crawl_sources) เป็นข้อมูลประกอบ ไม่ใช่ที่มาแทนเอกสาร
4. อ่าน crawl_sources ไม่ได้ ต้องไม่ทำให้คำตอบพัง
"""
import base64
import json
import os
import sys
import traceback
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("JWT_SECRET", "ชุดทดสอบไม่ได้ออก token")

from app.api.routes import web_compat as wc  # noqa: E402

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  [ผ่าน] {label}")
    else:
        print(f"  [ไม่ผ่าน] {label}" + (f" — {detail}" if detail else ""))
        FAILURES.append(label)


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _FakeDb:
    """session จำลองเท่าที่ _document_origins ใช้ · raises=True เพื่อจำลองอ่านไม่ได้"""

    def __init__(self, rows=(), raises=False):
        self._rows = list(rows)
        self.raises = raises
        self.params = None

    def execute(self, _sql, params=None):
        self.params = params
        if self.raises:
            raise RuntimeError("ไม่มีสิทธิ์อ่านตารางนี้")
        return _Result(self._rows)


def decode_trailer(text: str) -> dict:
    at = text.index(wc._SOURCES_TRAILER) + len(wc._SOURCES_TRAILER)
    body = text[at:text.index(">>>", at)]
    return json.loads(base64.b64decode(body).decode("utf-8"))


RAG_SOURCES = [
    {"file": "cs61.pdf", "page_start": 129, "page_end": 129,
     "course_title": "หลักสูตร…วิทยาการคอมพิวเตอร์ (พ.ศ. 2561)",
     "document_id": "doc-1", "answer_coverage": 0.42},
    {"file": "cs66.pdf", "page_start": 7, "page_end": 7,
     "course_title": "หลักสูตร…วิทยาการคอมพิวเตอร์ (พ.ศ. 2566)",
     "document_id": "doc-2", "answer_coverage": 0.11},
]


def test_items_need_verified_document_id() -> None:
    print("\nที่มาต้องมาจากรหัสเอกสารที่ยืนยันแล้ว")
    db = _FakeDb()
    items = wc._trailer_items(db, RAG_SOURCES)
    check("แปลงครบทุกฉบับที่มีรหัส", [i["id"] for i in items] == ["doc-1", "doc-2"], f"ได้ {items}")
    check("เก็บเลขหน้าไว้", items[0].get("page") == 129, f"ได้ {items[0]}")
    check("เก็บชื่อไฟล์และชื่อหลักสูตร", items[0].get("file") == "cs61.pdf" and items[0].get("programme"))
    check("ติดป้ายชนิดเป็น document", all(i["type"] == "document" for i in items))

    # ชิ้นที่ไม่มี document_id = เปิดเอกสารไม่ได้ = ไม่ใช่ที่มา
    no_id = wc._trailer_items(db, [{"file": "cs61.pdf", "page_start": 129, "document_id": None}])
    check("ไม่มีรหัสเอกสาร -> ไม่มีที่มา", no_id == [], f"ได้ {no_id}")

    # ข้อความที่ AI เขียนไม่ใช่ที่มา — ส่งสตริงเปล่า ๆ เข้ามาก็ต้องไม่เกิดรายการ
    check("ส่งค่าที่ไม่ใช่รายการ -> ไม่มีที่มา", wc._trailer_items(db, None) == []
          and wc._trailer_items(db, "cs61.pdf หน้า 129") == [])

    dup = wc._trailer_items(db, RAG_SOURCES + RAG_SOURCES)
    check("ฉบับ/หน้าเดียวกันไม่ซ้ำ", len(dup) == 2, f"ได้ {len(dup)}")


def test_origin_is_extra_not_replacement() -> None:
    print("\nที่อยู่ต้นทางของไฟล์เป็นข้อมูลประกอบ")
    db = _FakeDb(rows=[{"document_id": "doc-1",
                        "source_url": "https://www.scipnru.com/upload/cs61.pdf",
                        "page_url": "https://www.scipnru.com/bachelor.php"}])
    items = wc._trailer_items(db, RAG_SOURCES)
    first = items[0]
    check("แนบที่อยู่ไฟล์ต้นทาง", first.get("origin_url", "").endswith("cs61.pdf"), f"ได้ {first}")
    check("แนบหน้าที่เผยแพร่ไฟล์", first.get("origin_page_url", "").endswith("bachelor.php"))
    check("ยังเป็นที่มาแบบเอกสารอยู่ ไม่ได้กลายเป็นเว็บไซต์", first["type"] == "document")
    check("ฉบับที่ไม่มีข้อมูลต้นทางก็ไม่มีช่องนั้น", "origin_url" not in items[1], f"ได้ {items[1]}")
    check("ส่ง id ของเอกสารเข้า query", db.params and db.params.get("ids") == ["doc-1", "doc-2"],
          f"ได้ {db.params}")


def test_origin_failure_is_silent() -> None:
    print("\nอ่านที่อยู่ต้นทางไม่ได้ ต้องไม่ทำให้ที่มาหายไป")
    items = wc._trailer_items(_FakeDb(raises=True), RAG_SOURCES)
    check("ยังได้ที่มาครบ", [i["id"] for i in items] == ["doc-1", "doc-2"], f"ได้ {items}")
    check("ไม่มีช่องที่อยู่ต้นทาง", all("origin_url" not in i for i in items))


def test_trailer_format() -> None:
    print("\nรูปของท้ายสตรีม")
    trailer = wc._sources_trailer(_FakeDb(), RAG_SOURCES)
    check("ขึ้นบรรทัดใหม่ก่อนเสมอ", trailer.startswith("\n"), f"ได้ {trailer[:20]!r}")
    check("มีตัวคั่นเปิดและปิด", wc._SOURCES_TRAILER in trailer and trailer.endswith(">>>"))
    payload = decode_trailer(trailer)
    check("ถอดกลับเป็น JSON ได้", [s["id"] for s in payload["sources"]] == ["doc-1", "doc-2"],
          f"ได้ {payload}")
    check("ไม่มีที่มา -> ไม่มีท้ายสตรีมเลย", wc._sources_trailer(_FakeDb(), []) == "")
    check("ที่มาที่ไม่มีรหัส -> ไม่มีท้ายสตรีม",
          wc._sources_trailer(_FakeDb(), [{"file": "cs61.pdf", "page_start": 1}]) == "")


def test_limits() -> None:
    print("\nเพดานจำนวนฉบับ")
    many = [dict(s, document_id=f"doc-{n}") for n, s in enumerate(RAG_SOURCES * 10)]
    items = wc._trailer_items(_FakeDb(), many)
    check(f"ไม่เกิน {wc._MAX_TRAILER_SOURCES} ฉบับ", len(items) == wc._MAX_TRAILER_SOURCES,
          f"ได้ {len(items)}")


def test_opt_in_only() -> None:
    print("\nส่งต่อท้ายเฉพาะผู้เรียกที่ขอ")
    default = wc.WebChatRequest(messages=[{"role": "user", "content": "x"}])
    check("ค่าเริ่มต้นคือไม่ส่ง", default.want_sources is False)
    asked = wc.WebChatRequest(messages=[{"role": "user", "content": "x"}], want_sources=True)
    check("ขอแล้วเป็น True", asked.want_sources is True)


def main() -> int:
    print("=" * 70)
    print("ที่มาของคำตอบที่ส่งต่อท้ายสตรีม")
    print("=" * 70)
    for fn in (test_items_need_verified_document_id, test_origin_is_extra_not_replacement,
               test_origin_failure_is_silent, test_trailer_format, test_limits, test_opt_in_only):
        try:
            fn()
        except Exception:
            FAILURES.append(fn.__name__)
            traceback.print_exc()
    print("\n" + "=" * 70)
    print(f"ตรวจ {CHECKS} ข้อ · ไม่ผ่าน {len(FAILURES)} ข้อ")
    for name in FAILURES:
        print(f"  - {name}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
