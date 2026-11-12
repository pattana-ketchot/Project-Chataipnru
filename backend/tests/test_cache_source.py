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



# งานท้ายสตรีม (_trailer_items/_sources_trailer) ยังไม่ได้ปล่อยขึ้น production
# ชุดนี้จึงต้องรันได้ทั้งบนฐานที่มีและไม่มีมัน — ข้อที่พึ่งมันจะถูกข้ามอย่างชัดเจน
HAS_TRAILER = hasattr(wc, "_trailer_items")


def skip_without_trailer(label: str) -> bool:
    if HAS_TRAILER:
        return False
    print(f"  [ข้าม] {label} — ฐานนี้ยังไม่มีงานท้ายสตรีม")
    return True


def decode_trailer(text: str) -> dict:
    """แกะ JSON ออกจากท้ายสตรีมที่ _sources_trailer ประกอบขึ้น"""
    import base64

    at = text.index(wc._SOURCES_TRAILER) + len(wc._SOURCES_TRAILER)
    body = text[at:text.index(">>>", at)]
    return json.loads(base64.b64decode(body).decode("utf-8"))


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
    if HAS_TRAILER:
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
    if skip_without_trailer("Test 5 หลายฉบับ"):
        return
    packed = json.dumps({"citations": CITATIONS, "sources": VERIFIED_SOURCES + VERIFIED_SOURCES})
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, packed)), "x", "v1")
    items = wc._trailer_items(_FakeDbForOrigins(), hit["sources"])
    check("เหลือสองฉบับ ไม่ซ้ำ", [i["id"] for i in items] == ["doc-1", "doc-2"], f"ได้ {items}")
    check("เลขหน้าถูกของใครของมัน", items[0].get("page") == 129 and items[1].get("page") == 7)


# ── Test 6 — ที่อยู่ต้นทางของไฟล์ยังอยู่ ─────────────────────────────
def test_origin_metadata_survives_cache() -> None:
    print("\nTest 6 · ที่อยู่ต้นทางของไฟล์ต้องยังอยู่ และยังเป็นที่มาแบบเอกสาร")
    if skip_without_trailer("Test 6 ที่อยู่ต้นทาง"):
        return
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
    if HAS_TRAILER:
        check("แถวเก่าจึงไม่มีปุ่มเอกสาร",
              wc._trailer_items(_FakeDbForOrigins(), old_sources) == [])


def test_psycopg_jsonb_loader() -> None:
    """
    ตัวถอด jsonb ของ psycopg เอง — ใช้ของจริงจากไลบรารี ไม่ต้องมีเซิร์ฟเวอร์

    นี่คือโค้ดเส้นเดียวกับที่ psycopg ใช้แปลงค่าในคอลัมน์ jsonb เป็นออบเจกต์ Python
    ตอนอ่านแถวจริง · ตรวจทั้งรูปเก่า (อาร์เรย์) และรูปใหม่ (ออบเจกต์) ทั้งโหมดข้อความ
    และโหมดไบนารี

    **ไม่ได้แปลว่าทดสอบกับ PostgreSQL จริงแล้ว** — ส่วนที่ยังไม่ได้พิสูจน์คือฝั่ง
    เซิร์ฟเวอร์รับค่าและเก็บลงคอลัมน์ (ดูข้อจำกัดในรายงาน)
    """
    print("\nตัวถอด jsonb ของ psycopg (ออฟไลน์)")
    from psycopg import pq
    from psycopg.adapt import Transformer

    JSONB_OID = 3802
    tx = Transformer()
    old_raw = b'[{"chunk_id":"chunk-1","score":0.9}]'
    new_raw = (b'{"citations":[{"chunk_id":"chunk-1","score":0.9}],'
               b'"sources":[{"document_id":"doc-1","file":"cs61.pdf",'
               b'"page_start":129,"page_end":129}]}')

    for fmt_name, fmt, prefix in (("ข้อความ", pq.Format.TEXT, b""), ("ไบนารี", pq.Format.BINARY, b"\x01")):
        loader = tx.get_loader(JSONB_OID, fmt)
        old = loader.load(prefix + old_raw)
        new = loader.load(prefix + new_raw)
        check(f"[{fmt_name}] รูปเก่าถอดเป็น list", isinstance(old, list), f"ได้ {type(old).__name__}")
        check(f"[{fmt_name}] รูปใหม่ถอดเป็น dict", isinstance(new, dict), f"ได้ {type(new).__name__}")
        # ต่อเข้ากับตัวแกะของเราเลย
        c_old, s_old = ac._unpack(old)
        c_new, s_new = ac._unpack(new)
        check(f"[{fmt_name}] รูปเก่า -> citations มี sources ว่าง", c_old and s_old == [])
        check(f"[{fmt_name}] รูปใหม่ -> ได้ทั้งสองช่อง",
              c_new and [s["document_id"] for s in s_new] == ["doc-1"])


def test_end_to_end_cache_round_trip() -> None:
    """
    จำลองทั้งเส้นทาง: เขียนแคช → ค่าที่ลงฐาน → อ่านกลับ → Prepared → ที่มา → รายการของหน้าเว็บ

    จุดที่ต้องพิสูจน์คือ **ไม่มีช่องไหนหายระหว่างทาง** โดยเฉพาะ document_id · file ·
    page_start · course_title และที่อยู่ต้นทางของไฟล์
    """
    if skip_without_trailer("เส้นทางครบวงจร"):
        return
    print("\nเส้นทางครบวงจรของคำตอบจากแคช")
    from app.services import chat as chat_service

    # 1) คำตอบ RAG ใหม่ เขียนลงแคช
    writer = _FakeDb()
    ac.store(writer, "เรียนกี่ปี", "v1", "answered", REPLY, CITATIONS, VERIFIED_SOURCES)
    stored_param = writer.params[-1]["citations"]
    check("ค่าที่ส่งเข้าฐานเป็นข้อความ (ฝั่ง SQL cast เป็น jsonb เอง)", isinstance(stored_param, str))

    # 2) จำลองสิ่งที่ PostgreSQL+psycopg คืนกลับมา (ถอดด้วยตัวถอดของ psycopg เอง)
    from psycopg import pq
    from psycopg.adapt import Transformer
    returned = Transformer().get_loader(3802, pq.Format.TEXT).load(stored_param.encode("utf-8"))

    # 3) อ่านกลับผ่าน lookup จริง
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, returned)), "เรียนกี่ปี", "v1")

    # 4) เข้า Prepared แบบเดียวกับ prepare_answer (ใช้ .get เหมือนโค้ดจริง)
    class _P:
        status = "answered"
        retrieved = ()
        search_query = ""

        def __init__(self, hit):
            self.sources = list(hit.get("sources") or [])
            self.citations = hit["citations"]

    p = _P(hit)

    # 5) ที่มาของคำตอบ (เส้นทางแคชไม่คิดใหม่ ใช้ของที่เก็บไว้)
    _, sources = chat_service._with_rag_sources(None, p, REPLY)

    # 6) รายการที่หน้าเว็บจะได้ พร้อมที่อยู่ต้นทางของไฟล์
    origins = _FakeDbForOrigins([{"document_id": "doc-1",
                                  "source_url": "https://www.scipnru.com/upload/cs61.pdf",
                                  "page_url": "https://www.scipnru.com/bachelor.php"}])
    items = wc._trailer_items(origins, sources)
    trailer = wc._sources_trailer(origins, sources)

    check("ครบสองฉบับ", [i["id"] for i in items] == ["doc-1", "doc-2"], f"ได้ {items}")
    first = items[0]
    for field, want in (("page", 129), ("file", "cs61.pdf")):
        check(f"ช่อง {field} ไม่หายระหว่างทาง", first.get(field) == want, f"ได้ {first}")
    check("ชื่อหลักสูตรไม่หาย", first.get("programme", "").startswith("หลักสูตร"), f"ได้ {first}")
    check("origin_url ไม่หาย", first.get("origin_url", "").endswith("cs61.pdf"))
    check("origin_page_url ไม่หาย", first.get("origin_page_url", "").endswith("bachelor.php"))
    check("ยังเป็นที่มาแบบเอกสาร", all(i["type"] == "document" for i in items))

    # 7) ท้ายสตรีมที่หน้าเว็บจะได้รับ — ต้องถอดกลับเป็นรูปที่ answerSources.js รออยู่
    payload = decode_trailer(trailer)
    keys = set(payload["sources"][0])
    check("รูปของรายการตรงกับที่หน้าเว็บอ่าน",
          {"type", "id", "page", "file", "programme", "origin_url", "origin_page_url"} >= keys
          and {"id", "page", "file"} <= keys, f"ได้ {sorted(keys)}")

    # 8) คำตอบสดกับคำตอบจากแคชต้องให้รายการเดียวกัน
    fresh_items = wc._trailer_items(origins, VERIFIED_SOURCES)
    check("คำตอบจากแคชได้รายการเท่ากับคำตอบสด", items == fresh_items, f"แคช {items} · สด {fresh_items}")


def test_out_of_scope_cache() -> None:
    print("\nแคชของคำตอบนอกขอบเขต")
    db = _FakeDb()
    ac.store(db, "วันนี้อากาศเป็นไง", "v1", "out_of_scope", "ตอบเรื่องนี้ไม่ได้ครับ", [], [])
    stored = json.loads(db.params[-1]["citations"])
    check("เก็บได้ตามปกติ ไม่มีที่มา", stored == {"citations": [], "sources": []}, f"ได้ {stored}")
    hit = ac.lookup(_FakeDb(_Row("out_of_scope", "ตอบเรื่องนี้ไม่ได้ครับ", stored)), "x", "v1")
    if HAS_TRAILER:
        check("อ่านกลับแล้วไม่มีที่มา -> ไม่มีปุ่ม",
              wc._trailer_items(_FakeDbForOrigins(), hit["sources"]) == [])


def test_call_sites_pass_verified_sources() -> None:
    """
    ทั้ง /chat และ /chat-web ต้องส่งที่มาที่ผ่านการตรวจหลักฐานแล้วเข้าแคช
    ตรวจที่ตัวซอร์สโดยตรง เพราะสองจุดนี้ต้องใช้ตัวแปรเดียวกับที่ _with_rag_sources คืนมา
    """
    print("\nจุดที่เรียก cache_store ทั้งสองเส้นทาง")
    import inspect

    from app.services import chat as chat_service

    src = inspect.getsource(chat_service)
    import re

    blocks = re.findall(r"cache_store\((?:[^()]|\([^()]*\))*\)", src, re.S)
    check("มีจุดเรียกสองจุดตามที่รายงานไว้", len(blocks) == 2, f"ได้ {len(blocks)}")
    check("ทุกจุดส่งที่มาที่ผ่านการตรวจหลักฐานแล้ว (rag_sources) เข้าไป",
          all("rag_sources" in b for b in blocks),
          f"ได้ {[b.replace(chr(10), ' ')[:70] for b in blocks]}")
    check("ที่มาเป็นอาร์กิวเมนต์ตัวสุดท้าย ไม่สลับตำแหน่ง",
          all(b.rstrip().rstrip(")").rstrip().endswith("rag_sources,") for b in blocks),
          f"ได้ {[b.strip()[-40:] for b in blocks]}")
    check("ไม่มีการสร้างที่มาจากข้อความคำตอบในเส้นทางแคช",
          "_sources_from_line(reply_text)" not in src)


def test_cache_hit_produces_document_header() -> None:
    """
    ข้อที่พิสูจน์ผลลัพธ์ที่ผู้ใช้เห็นบนฐานที่ production ใช้อยู่

    /chat-web อ่านช่อง `source` (เอกพจน์) จาก meta ไปทำ header ของปุ่มเปิดเอกสาร
    ถ้าคำตอบจากแคชไม่ตั้งช่องนี้ ที่มาที่เก็บไว้จะไปไม่ถึงหน้าเว็บ แล้วผู้ใช้ก็ยังไม่มีปุ่ม
    """
    print("\nคำตอบจากแคชต้องได้ header ของปุ่มเปิดเอกสาร")
    packed = json.dumps({"citations": CITATIONS, "sources": VERIFIED_SOURCES}, ensure_ascii=False)
    hit = ac.lookup(_FakeDb(_Row("answered", REPLY, packed)), "เรียนกี่ปี", "v1")

    # ประกอบ Prepared แบบเดียวกับ prepare_answer (รวมบรรทัดที่เติมเข้ามา)
    source = (list(hit.get("sources") or []) or [None])[0]
    check("คำตอบจากแคชมีช่อง source", isinstance(source, dict), f"ได้ {source}")
    check("ช่อง source คือฉบับแรกของที่มาที่เก็บไว้", source.get("document_id") == "doc-1")

    headers = wc._source_headers(_FakeDbForOrigins(), source)
    check("ได้ header ของเอกสาร", headers.get("X-Source-Document") == "doc-1", f"ได้ {headers}")
    check("ได้เลขหน้า", headers.get("X-Source-Page") == "129", f"ได้ {headers}")

    # แถวเก่าที่ไม่มีที่มา ต้องไม่ได้ header และต้องไม่พัง
    old = ac.lookup(_FakeDb(_Row("answered", REPLY, json.dumps(CITATIONS))), "x", "v1")
    old_source = (list(old.get("sources") or []) or [None])[0]
    check("แถวเก่าไม่มีช่อง source", old_source is None)
    check("แถวเก่าจึงไม่มี header", wc._source_headers(_FakeDbForOrigins(), old_source) == {})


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
               test_psycopg_jsonb_loader, test_end_to_end_cache_round_trip,
               test_out_of_scope_cache, test_call_sites_pass_verified_sources,
               test_cache_hit_produces_document_header,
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
