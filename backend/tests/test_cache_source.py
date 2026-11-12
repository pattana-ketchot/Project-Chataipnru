"""
ทดสอบที่มาของคำตอบที่หยิบจากแคช (services/answer_cache.py + routes/web_compat.py)

    cd backend && python tests/test_cache_source.py

ไม่ต่อฐานข้อมูล ไม่เรียกโมเดล — ใช้ session จำลองทั้งหมด

ปัญหาที่ชุดนี้คุ้มไว้
--------------------
คำตอบที่หยิบจากแคชไม่มีชิ้นเอกสารให้คิดที่มาใหม่ได้ ถ้าไม่เก็บที่มาที่ยืนยันแล้วไปพร้อม
คำตอบ ผู้ใช้ที่ได้คำตอบจากแคชจะไม่มีปุ่มเปิดเอกสารและถูกนับเป็น cited=false ทั้งที่
ตอนคำตอบนั้นถูกสร้างครั้งแรก ระบบยืนยันที่มาไว้เรียบร้อยแล้ว

สิ่งที่ต้องพิสูจน์ เรียงตามความสำคัญ
----------------------------------
1. **ห้ามเดา document_id จากชื่อไฟล์ในข้อความ** — แถวแคชเก่าที่ไม่มีที่มาต้องได้
   รายการว่าง ไม่ใช่ที่มาที่ประกอบขึ้นเองจากบรรทัด "ที่มา: cs61.pdf หน้า 129"
2. ที่มาที่เก็บไว้ต้องกลับมาครบ รวมถึงที่อยู่ต้นทางของไฟล์
3. แถวรูปเก่า (อาร์เรย์ล้วน) ต้องยังอ่านได้ ระบบไม่พัง
4. ไม่มี migration — ยังเขียนลงช่อง jsonb เดิมช่องเดียว
"""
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
from app.services import answer_cache as ac  # noqa: E402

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


VERIFIED_SOURCES = [
    {"file": "cs61.pdf", "page_start": 129, "page_end": 129, "document_id": "doc-1",
     "course_title": "หลักสูตร…วิทยาการคอมพิวเตอร์ (พ.ศ. 2561)", "answer_coverage": 0.42},
    {"file": "cs66.pdf", "page_start": 7, "page_end": 7, "document_id": "doc-2",
     "course_title": "หลักสูตร…วิทยาการคอมพิวเตอร์ (พ.ศ. 2566)", "answer_coverage": 0.2},
]
CITATIONS = [{"chunk_id": "ch-1", "score": 0.72, "file": "cs61.pdf", "page_start": 129, "page_end": 129}]
REPLY = "เรียน 4 ปี\n\nที่มา: cs61.pdf หน้า 129"


class _Row:
    def __init__(self, status, reply, citations):
        self.status, self.reply, self.citations = status, reply, citations


class _FakeDb:
    """session จำลองเท่าที่ answer_cache ใช้ — จับ SQL กับพารามิเตอร์ไว้ตรวจ"""

    def __init__(self, row=None):
        self.row = row
        self.sql = []
        self.params = []
        self.committed = False

    def execute(self, sql, params=None):
        self.sql.append(str(sql))
        self.params.append(params)
        return self

    def one_or_none(self):
        return self.row

    def commit(self):
        self.committed = True

    def rollback(self):
        pass


# ── Test 1 — เขียนแคชพร้อมที่มา ───────────────────────────────────────
def test_cache_write_keeps_sources() -> None:
    print("\nTest 1 · เขียนแคชต้องเก็บที่มาที่ยืนยันแล้วไปด้วย")
    db = _FakeDb()
    ac.store(db, "เรียนกี่ปี", "v1", "answered", REPLY, CITATIONS, VERIFIED_SOURCES)
    stored = json.loads(db.params[-1]["citations"])
    check("เก็บเป็นออบเจกต์ที่มีสองช่อง", set(stored) == {"citations", "sources"}, f"ได้ {list(stored)}")
    check("ที่มาครบสองฉบับ", [s["document_id"] for s in stored["sources"]] == ["doc-1", "doc-2"])
    check("เก็บเลขหน้าและชื่อไฟล์", stored["sources"][0]["page_start"] == 129
          and stored["sources"][0]["file"] == "cs61.pdf")
    check("citations เดิมยังอยู่", stored["citations"] == CITATIONS)
    check("ยังเขียนลงช่อง jsonb เดิมช่องเดียว (ไม่มีคอลัมน์ใหม่)",
          "citations" in db.sql[-1] and "ALTER" not in db.sql[-1].upper())

    db2 = _FakeDb()
    ac.store(db2, "เรียนกี่ปี", "v1", "answered", REPLY, CITATIONS)
    stored2 = json.loads(db2.params[-1]["citations"])
    check("ไม่ส่งที่มามา -> เก็บรายการว่าง ไม่พัง", stored2["sources"] == [])


# ── Test 2 — อ่านแคชกลับมา ────────────────────────────────────────────
def test_cache_read_returns_sources() -> None:
    print("\nTest 2 · อ่านแคชต้องได้ที่มากลับมาครบ")
    packed = json.dumps({"citations": CITATIONS, "sources": VERIFIED_SOURCES}, ensure_ascii=False)
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, packed)), "เรียนกี่ปี", "v1")
    check("ได้ที่มาสองฉบับ", [s["document_id"] for s in hit["sources"]] == ["doc-1", "doc-2"],
          f"ได้ {hit}")
    check("ได้ citations เดิม", hit["citations"] == CITATIONS)
    check("ได้ข้อความคำตอบเดิม", hit["reply"] == REPLY)

    # ไดรเวอร์บางตัวคืน jsonb เป็นโครงสร้างแล้ว ไม่ใช่ข้อความ
    hit2 = ac.lookup(_FakeDb(_Row("answered", REPLY, {"citations": CITATIONS, "sources": VERIFIED_SOURCES})),
                     "เรียนกี่ปี", "v1")
    check("รับ jsonb ที่เป็นโครงสร้างได้ด้วย", len(hit2["sources"]) == 2)


# ── Test 3 · 4 · 7 — แคชที่ไม่มีที่มา ห้ามเดา ─────────────────────────
def test_old_cache_has_no_sources() -> None:
    print("\nTest 3/4/7 · แคชที่ไม่มีที่มาที่ยืนยันแล้ว ต้องไม่มีที่มา และห้ามเดา")
    # รูปเก่า: อาร์เรย์ของ citations ล้วน ๆ · ข้อความมีบรรทัด "ที่มา: cs61.pdf หน้า 129"
    old = ac.lookup(_FakeDb(_Row("answered", REPLY, json.dumps(CITATIONS))), "เรียนกี่ปี", "v1")
    check("แถวรูปเก่ายังอ่านได้ ระบบไม่พัง", old is not None and old["citations"] == CITATIONS)
    check("ที่มาเป็นรายการว่าง ไม่ใช่ที่มาที่เดาจากข้อความ", old["sources"] == [], f"ได้ {old['sources']}")

    # แปลงต่อเป็นรายการที่หน้าเว็บใช้ -> ต้องไม่มีปุ่ม (ไม่มี document_id)
    items = wc._trailer_items(_FakeDbForOrigins(), old["sources"])
    check("ไม่มีปุ่มเอกสาร -> cited=false", items == [], f"ได้ {items}")

    # รูปเก่าแบบที่เก็บเป็นออบเจกต์แต่ sources เพี้ยน
    weird = ac.lookup(_FakeDb(_Row("answered", REPLY, json.dumps({"citations": CITATIONS, "sources": "cs61.pdf"}))),
                      "x", "v1")
    check("sources ที่ไม่ใช่รายการ -> ว่าง", weird["sources"] == [])
    broken = ac.lookup(_FakeDb(_Row("answered", REPLY, "ไม่ใช่ json")), "x", "v1")
    check("ค่าที่อ่านไม่ออก -> ว่าง ไม่ throw", broken["sources"] == [] and broken["citations"] == [])


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _FakeDbForOrigins:
    """session จำลองสำหรับ _document_origins"""

    def __init__(self, rows=()):
        self._rows = list(rows)

    def execute(self, _sql, params=None):
        return _Result(self._rows)


# ── Test 5 — หลายฉบับ ไม่ซ้ำ ─────────────────────────────────────────
def test_multiple_documents_no_duplicate() -> None:
    print("\nTest 5 · แคชที่มีหลายฉบับต้องแสดงครบและไม่ซ้ำ")
    packed = json.dumps({"citations": CITATIONS, "sources": VERIFIED_SOURCES + VERIFIED_SOURCES})
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, packed)), "x", "v1")
    items = wc._trailer_items(_FakeDbForOrigins(), hit["sources"])
    check("เหลือสองฉบับ ไม่ซ้ำ", [i["id"] for i in items] == ["doc-1", "doc-2"], f"ได้ {items}")
    check("เลขหน้าถูกของใครของมัน", items[0].get("page") == 129 and items[1].get("page") == 7)


# ── Test 6 — ที่อยู่ต้นทางของไฟล์ยังอยู่ ─────────────────────────────
def test_origin_metadata_survives_cache() -> None:
    print("\nTest 6 · ที่อยู่ต้นทางของไฟล์ต้องยังอยู่ และยังเป็นที่มาแบบเอกสาร")
    packed = json.dumps({"citations": CITATIONS, "sources": VERIFIED_SOURCES})
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, packed)), "x", "v1")
    db = _FakeDbForOrigins([{"document_id": "doc-1",
                             "source_url": "https://www.scipnru.com/upload/cs61.pdf",
                             "page_url": "https://www.scipnru.com/bachelor.php"}])
    items = wc._trailer_items(db, hit["sources"])
    check("มีที่อยู่ไฟล์ต้นทาง", items[0].get("origin_url", "").endswith("cs61.pdf"), f"ได้ {items[0]}")
    check("มีหน้าที่เผยแพร่ไฟล์", items[0].get("origin_page_url", "").endswith("bachelor.php"))
    check("ยังติดป้ายเป็น document ไม่ใช่ website", all(i["type"] == "document" for i in items))


def test_cached_answer_uses_stored_sources_not_parsed_line() -> None:
    """
    จุดเชื่อมที่สำคัญที่สุด — เส้นทางคำตอบจากแคชต้องหยิบที่มาที่เก็บไว้ ไม่ใช่ที่มาที่
    แกะจากบรรทัดข้อความ

    `_with_rag_sources` เป็นด่านที่ตัดสินเรื่องนี้: คำตอบจากแคชไม่มี p.retrieved
    จึงเข้าทางลัดด้านบนของฟังก์ชัน
    """
    print("\nเส้นทางคำตอบจากแคชใน _with_rag_sources")
    from app.services import chat as chat_service

    class _P:
        def __init__(self, sources, citations):
            self.status = "answered"
            self.retrieved = ()
            self.sources = sources
            self.citations = citations
            self.search_query = ""

    # มีที่มาที่เก็บไว้ -> ต้องได้ของนั้น และต้องไม่แตะข้อความคำตอบ
    reply, sources = chat_service._with_rag_sources(None, _P(VERIFIED_SOURCES, CITATIONS), REPLY)
    check("ได้ที่มาที่เก็บไว้ พร้อม document_id",
          [s["document_id"] for s in sources] == ["doc-1", "doc-2"], f"ได้ {sources}")
    check("ไม่แก้ข้อความคำตอบ", reply == REPLY)

    # ไม่มีที่มาที่เก็บไว้ (แถวเก่า) -> ที่ได้ต้องไม่มี document_id จึงไม่กลายเป็นปุ่ม
    _, old_sources = chat_service._with_rag_sources(None, _P([], CITATIONS), REPLY)
    has_id = [s for s in old_sources if s.get("document_id")]
    check("แถวเก่าไม่ได้ document_id มาแบบเดา", has_id == [], f"ได้ {old_sources}")
    check("แถวเก่าจึงไม่มีปุ่มเอกสาร",
          wc._trailer_items(_FakeDbForOrigins(), old_sources) == [])


def test_no_new_table_or_column() -> None:
    print("\nยืนยันว่าไม่ได้เพิ่มตาราง/คอลัมน์ใหม่")
    db = _FakeDb()
    ac.store(db, "q", "v1", "answered", REPLY, CITATIONS, VERIFIED_SOURCES)
    sql = " ".join(db.sql).upper()
    check("ไม่มี CREATE TABLE / ALTER TABLE ในเส้นทางเขียนแคช",
          "CREATE TABLE" not in sql and "ALTER TABLE" not in sql)
    check("ยังเป็นตาราง chat_answer_cache เดิม", "CHAT_ANSWER_CACHE" in sql)


def main() -> int:
    print("=" * 70)
    print("ที่มาของคำตอบที่หยิบจากแคช")
    print("=" * 70)
    for fn in (test_cache_write_keeps_sources, test_cache_read_returns_sources,
               test_old_cache_has_no_sources, test_multiple_documents_no_duplicate,
               test_origin_metadata_survives_cache,
               test_cached_answer_uses_stored_sources_not_parsed_line,
               test_no_new_table_or_column):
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
