"""
ทดสอบแหล่งข้อมูลจากหน้าเว็บคณะ (ข่าว SCI Connect) ในแชต — สวิตช์ WEB_SOURCES

    cd backend && python tests/test_web_sources.py

ไม่ต่อฐานข้อมูล ไม่เรียกโมเดล ไม่ต่อเน็ต — ใช้ session จำลองและตัวแปลงเวกเตอร์จำลองทั้งหมด

สิ่งที่ต้องพิสูจน์ เรียงตามความสำคัญ
----------------------------------
1. ที่มาชนิดเว็บขึ้นได้เฉพาะชิ้นที่ (ก) อยู่ในผลค้นของคำถามนี้ (ข) answer_evidence.supporting()
   คัดว่ารองรับคำตอบ และ (ค) URL อ่านจากแถวในฐานข้อมูลด้วยรหัสชิ้น — URL ที่ AI เขียนเอง
   ในคำตอบต้องไม่กลายเป็นที่มา
2. สวิตช์ปิด = ไม่ค้นเว็บเลย ผลเท่าเดิมทุกชิ้น พรอมต์เท่าเดิมทุกตัวอักษร
3. ชิ้นจากหน้าเว็บไม่เข้า citations และคำตอบที่ผลค้นมีชิ้นเว็บไม่เก็บแคช
4. ท้ายสตรีมส่งรายการเว็บโดยไม่มีช่อง id และรับเฉพาะ URL ของเว็บคณะ
5. ตัวแบ่งข้อความ และการข้ามข่าวที่ข้อความไม่เปลี่ยนใน refresh
"""
import logging
import os
import sys
import traceback
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("JWT_SECRET", "ชุดทดสอบไม่ได้ออก token")

from app.api.routes import web_compat as wc  # noqa: E402
from app.schemas.chat import ChatCitation  # noqa: E402
from app.schemas.course import SearchResultChunk  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services import vector_search as vs  # noqa: E402
from app.services import web_chunks as wchunks  # noqa: E402
from app.services.vector_search import WebChunk  # noqa: E402

from llm.prompts import (CHAT_FACULTY_NEWS_NOTE, SCOPE_CHECK_FACULTY_NEWS_NOTE,  # noqa: E402
                         SCOPE_CHECK_SYSTEM_PROMPT)

# กรณีที่จงใจทำให้อ่านตาราง/ทำ embedding ล้ม จะเขียน log เตือน — ไม่ต้องพิมพ์ปนผลทดสอบ
logging.getLogger("course_advisor").addHandler(logging.NullHandler())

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


@contextmanager
def patched(module, **names):
    """เปลี่ยนชื่อในโมดูลชั่วคราวแล้วคืนของเดิมเสมอ"""
    saved = {k: getattr(module, k) for k in names}
    for k, v in names.items():
        setattr(module, k, v)
    try:
        yield
    finally:
        for k, v in saved.items():
            setattr(module, k, v)


def switch(on: bool):
    return patched(wchunks, enabled=lambda: on)


class _Result:
    def __init__(self, rows=()):
        self._rows = list(rows)
        self.rowcount = len(self._rows)

    def mappings(self):
        return self

    def all(self):
        return self._rows

    def one(self):
        return self._rows[0]


class _Savepoint:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# ---- ข้อมูลตัวอย่าง ----
NEWS_TITLE = "คณะวิทยาศาสตร์และเทคโนโลยีจัดโครงการอบรมการใช้ปัญญาประดิษฐ์"
NEWS_BODY = ("คณะวิทยาศาสตร์และเทคโนโลยีจัดโครงการอบรมเชิงปฏิบัติการการใช้ปัญญาประดิษฐ์เพื่อการเรียนรู้ "
             "สำหรับนักศึกษาชั้นปีที่หนึ่ง ณ ห้องประชุมอาคารวิทยาศาสตร์ โดยมีวิทยากรจากภาคอุตสาหกรรม"
             "มาบรรยายและพานักศึกษาลงมือทำโครงงานขนาดเล็กตลอดทั้งวัน")
NEWS_URL = "https://sci.pnru.ac.th/sciconnect_detail.php?slug=ai-workshop"
NEWS_REPLY = ("คณะวิทยาศาสตร์และเทคโนโลยีจัดโครงการอบรมเชิงปฏิบัติการการใช้ปัญญาประดิษฐ์เพื่อการเรียนรู้ "
              "สำหรับนักศึกษาชั้นปีที่หนึ่ง ณ ห้องประชุมอาคารวิทยาศาสตร์ครับ")
NEWS_Q = "คณะมีกิจกรรมอบรมอะไรบ้าง"

CS_TITLE = "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาการคอมพิวเตอร์ (พ.ศ. 2566)"
DOC_BODY = ("ปรัชญาของหลักสูตร มุ่งผลิตบัณฑิตที่มีความรู้ความสามารถด้านวิทยาการคอมพิวเตอร์ "
            "มีทักษะการคิดวิเคราะห์ แก้ปัญหาอย่างเป็นระบบ และมีคุณธรรมจริยธรรมในวิชาชีพ")
DOC_REPLY = ("หลักสูตรมุ่งผลิตบัณฑิตที่มีความรู้ความสามารถด้านวิทยาการคอมพิวเตอร์ "
             "มีทักษะการคิดวิเคราะห์ แก้ปัญหาอย่างเป็นระบบ และมีคุณธรรมจริยธรรมในวิชาชีพครับ")


def web_chunk(score: float = 0.7, content: str = NEWS_BODY, title: str = NEWS_TITLE,
              url: str = "https://sci.pnru.ac.th/ค่าที่ติดมากับผลค้น-ห้ามใช้เป็นที่มา") -> WebChunk:
    return WebChunk(chunk_id=uuid.uuid4(), course_title=title, content=content, score=score,
                    source_url=url, published_text="27 พ.ย. 2569")


def doc_chunk(score: float = 0.6, content: str = DOC_BODY, page: int = 7) -> SearchResultChunk:
    return SearchResultChunk(chunk_id=uuid.uuid4(), course_id=uuid.uuid4(), course_title=CS_TITLE,
                             page_number=page, content=content, score=score)


class SourceDb:
    """
    ฐานข้อมูลจำลองเท่าที่ _with_rag_sources ใช้ · จดไว้ว่าถูกถามตารางไหนบ้าง

    web_rows คือแถวของ web.page_chunks ตามรหัสชิ้น — ที่มาชนิดเว็บต้องมาจากที่นี่เท่านั้น
    """

    def __init__(self, docs=(), web_rows=None, web_raises=False):
        self.docs = {str(c.chunk_id): c for c in docs}
        self.doc_ids = {cid: uuid.uuid4() for cid in self.docs}
        self.web_rows = dict(web_rows or {})
        self.web_raises = web_raises
        self.web_queries: list[list[str]] = []

    def begin_nested(self):
        return _Savepoint()

    def execute(self, stmt, params=None):
        sql = str(stmt)
        if "web.page_chunks" in sql:
            self.web_queries.append(list(params["ids"]))
            if self.web_raises:
                raise RuntimeError("relation web.page_chunks does not exist")
            return _Result([dict(row, id=cid) for cid, row in self.web_rows.items()
                            if cid in set(params["ids"])])
        if "original_filename" in sql:
            return _Result([{"chunk_id": cid, "document_id": self.doc_ids[cid], "file": "cs66.pdf"}
                            for cid in params["ids"] if cid in self.docs])
        if "string_agg" in sql:
            docs, pages = set(params["docs"]), set(params["pages"])
            return _Result([{"document_id": self.doc_ids[cid], "page_number": c.page_number,
                             "page_text": c.content}
                            for cid, c in self.docs.items()
                            if str(self.doc_ids[cid]) in docs and c.page_number in pages])
        raise AssertionError(f"คำสั่งที่ไม่ได้เตรียมไว้: {sql[:60]}")


def web_row(url: str = NEWS_URL, title: str = NEWS_TITLE) -> dict:
    return {"source_url": url, "page_title": title, "published_text": "27 พ.ย. 2569",
            "fetched_at": datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)}


def prepared(chunks, question: str):
    return SimpleNamespace(status="answered", retrieved=tuple(chunks), citations=[],
                           sources=[], search_query=question)


# ─────────────────────────── 1. ที่มาชนิดเว็บ ───────────────────────────

def test_web_source_needs_retrieved_picked_and_db_row() -> None:
    print("\nที่มาชนิดเว็บ: ต้องค้นได้ + ถูกคัดว่ารองรับ + URL จากแถวในฐานข้อมูล")
    news = web_chunk()
    db = SourceDb(web_rows={str(news.chunk_id): web_row()})
    text, sources = C._with_rag_sources(db, prepared([news], NEWS_Q), NEWS_REPLY)
    check("ได้ที่มาหนึ่งรายการ ชนิด web", [s.get("type") for s in sources] == ["web"], str(sources))
    src = sources[0] if sources else {}
    check("URL มาจากแถวในฐานข้อมูล ไม่ใช่ค่าที่ติดมากับผลค้น", src.get("url") == NEWS_URL, str(src.get("url")))
    check("ชื่อหน้า/วันเผยแพร่/เวลาที่อ่าน มาจากแถวเดียวกัน",
          src.get("title") == NEWS_TITLE and src.get("published_text") == "27 พ.ย. 2569"
          and src.get("fetched_at") == "2026-11-28T03:00:00+00:00", str(src))
    check("ไม่มีรหัสเอกสาร (document_id เป็น None) และไม่มีช่อง id",
          "document_id" in src and src["document_id"] is None and "id" not in src)
    check("มี answer_coverage จากชั้นคัดหลักฐาน", isinstance(src.get("answer_coverage"), float))
    check("ถามฐานข้อมูลด้วยรหัสของชิ้นที่ค้นได้เท่านั้น", db.web_queries == [[str(news.chunk_id)]],
          str(db.web_queries))
    check("บรรทัดที่มาเป็น 'ที่มา: <ชื่อหน้า> (เว็บไซต์คณะ)'",
          text.endswith(f"ที่มา: {NEWS_TITLE} (เว็บไซต์คณะ)"), text[-90:])
    check("คำตอบที่มีแต่ที่มาเว็บ ไม่ได้ข้อความ 'ยังจับคู่กับหน้าเอกสารไม่ได้'",
          C._NO_EVIDENCE_NOTE not in text)
    check("ไม่มี URL ในข้อความที่ผู้ใช้เห็น", "http" not in text)


def test_retrieved_but_not_supporting_is_not_a_source() -> None:
    print("\nข่าวอยู่ในผลค้น แต่ไม่ได้รองรับคำตอบ -> ไม่เป็นที่มา")
    news, doc = web_chunk(score=0.9), doc_chunk()
    db = SourceDb(docs=[doc], web_rows={str(news.chunk_id): web_row()})
    text, sources = C._with_rag_sources(db, prepared([news, doc], "ปรัชญาของหลักสูตรคืออะไร"), DOC_REPLY)
    check("ที่มามีแต่เอกสาร", sources and all(s.get("type") != "web" for s in sources), str(sources))
    check("รายการเอกสารมีช่องเดิมครบ ไม่มีช่อง type",
          bool(sources) and set(sources[0]) == {"file", "page_start", "page_end", "course_title",
                                               "document_id", "answer_coverage", "claim_status",
                                               "unverified_claims"}, str(sources[:1]))
    check("บรรทัดที่มาไม่มีคำว่าเว็บไซต์คณะ", "เว็บไซต์คณะ" not in text and "cs66.pdf หน้า 7" in text,
          text[-80:])


def test_url_written_by_ai_is_never_a_source() -> None:
    print("\nAI เขียน URL เองในคำตอบ แต่ไม่มีชิ้นเว็บในผลค้น -> ไม่มีที่มาเว็บ")
    doc = doc_chunk()
    db = SourceDb(docs=[doc], web_rows={str(uuid.uuid4()): web_row()})
    reply = DOC_REPLY + f" ดูเพิ่มที่ {NEWS_URL}"
    _text, sources = C._with_rag_sources(db, prepared([doc], "ปรัชญาของหลักสูตรคืออะไร"), reply)
    check("ไม่มีที่มาชนิด web", all(s.get("type") != "web" for s in sources), str(sources))
    check("ไม่ได้ถามตาราง web.page_chunks เลย", db.web_queries == [], str(db.web_queries))


def test_no_db_row_means_no_source() -> None:
    print("\nชิ้นเว็บถูกคัด แต่ฐานข้อมูลไม่มีแถว / URL ไม่ใช่เว็บคณะ / อ่านตารางไม่ได้ -> ไม่เดา")
    news = web_chunk()
    text, sources = C._with_rag_sources(SourceDb(), prepared([news], NEWS_Q), NEWS_REPLY)
    check("ไม่มีแถว -> ไม่มีที่มา และบอกตรง ๆ ว่ายังยืนยันไม่ได้",
          sources == [] and C._NO_EVIDENCE_NOTE in text, str(sources))

    foreign = SourceDb(web_rows={str(news.chunk_id): web_row(url="https://sci.pnru.ac.th.evil.example/x")})
    _t, sources = C._with_rag_sources(foreign, prepared([news], NEWS_Q), NEWS_REPLY)
    check("URL นอกเว็บคณะในแถว -> ไม่เป็นที่มา", sources == [], str(sources))

    broken = SourceDb(web_rows={str(news.chunk_id): web_row()}, web_raises=True)
    text, sources = C._with_rag_sources(broken, prepared([news], NEWS_Q), NEWS_REPLY)
    check("อ่านตารางไม่ได้ -> คำตอบไม่พัง ไม่มีที่มา", sources == [] and NEWS_REPLY in text)


def test_mixed_document_and_web() -> None:
    print("\nคำตอบที่ใช้ทั้งเอกสารและข่าว")
    news, doc = web_chunk(), doc_chunk()
    db = SourceDb(docs=[doc], web_rows={str(news.chunk_id): web_row()})
    reply = DOC_REPLY + " " + NEWS_REPLY
    text, sources = C._with_rag_sources(db, prepared([doc, news], "หลักสูตรและกิจกรรมของคณะ"), reply)
    kinds = sorted(s.get("type", "document") for s in sources)
    check("ได้ทั้งที่มาเอกสารและที่มาเว็บ", kinds == ["document", "web"], str(sources))
    last = text.strip().split("\n\n")[-1]
    check("บรรทัดที่มามีทั้งไฟล์+หน้า และชื่อหน้าเว็บ",
          "cs66.pdf หน้า 7" in last and f"{NEWS_TITLE} (เว็บไซต์คณะ)" in last, last)


# ─────────────────────────── 2. ขั้นค้นและสวิตช์ ───────────────────────────

class _Embedder:
    def __init__(self):
        self.texts: list[str] = []

    def embed(self, text):
        self.texts.append(text)
        return [0.1, 0.2, 0.3]


def test_switch_off_is_untouched() -> None:
    print("\nสวิตช์ปิด: ไม่ค้นเว็บ ผลเท่าเดิมทุกชิ้น")
    check("ค่าตั้งต้นของสวิตช์คือปิด", wchunks.enabled() is False)
    with patched(wchunks, get_settings=lambda: SimpleNamespace(web_sources=" ON ")):
        check("on (ไม่สนตัวพิมพ์/ช่องว่าง) = เปิด", wchunks.enabled() is True)
    with patched(wchunks, get_settings=lambda: SimpleNamespace(web_sources="yes")):
        check("ค่าที่พิมพ์ผิด = ปิด", wchunks.enabled() is False)

    docs = [doc_chunk(0.71), doc_chunk(0.66), doc_chunk(0.52)]
    calls: list = []

    def spy(*a, **k):
        calls.append(a)
        return [web_chunk(0.99)]

    with patched(C, resolve_scopes=lambda db, q: [], resolve_scope=lambda db, q: None,
                 search_similar_chunks=lambda db, v, top_k, course_ids=None: list(docs),
                 search_web_chunks=spy), switch(False):
        out = C._retrieve(object(), _Embedder(), "คณะมีข่าวอะไรบ้าง")
    check("ไม่เรียก search_web_chunks เลย", calls == [], str(len(calls)))
    check("ผลเท่ากับผลค้นเอกสารเดิมทุกชิ้นตามลำดับเดิม", out == docs)

    class _Chat:
        def chat(self, messages, **k):
            self.system = messages[0].content
            return '{"about_scope": true}'

    c = _Chat()
    with switch(False):
        C._is_about_scope(c, "คณะมีข่าวอะไรบ้าง")
    check("พรอมต์ด่านขอบเขตเท่าเดิมทุกตัวอักษร", c.system == SCOPE_CHECK_SYSTEM_PROMPT)
    with switch(True):
        C._is_about_scope(c, "คณะมีข่าวอะไรบ้าง")
    check("สวิตช์เปิด: พรอมต์เดิม + ข้อยกเว้นข่าวของคณะ",
          c.system == SCOPE_CHECK_SYSTEM_PROMPT + SCOPE_CHECK_FACULTY_NEWS_NOTE
          and "ของคณะ" in SCOPE_CHECK_FACULTY_NEWS_NOTE)

    check("ป้ายของชิ้นเอกสารเหมือนเดิม",
          C._format_chunks([docs[0]]).split("\n")[0].startswith(f"[หลักสูตร: {CS_TITLE}")
          and C._format_chunks([docs[0]]).split("\n")[0].endswith("| หน้า 7]"))


def test_switch_on_merges_by_score() -> None:
    print("\nสวิตช์เปิด: รวมผลตามคะแนน ไม่เกินจำนวนเดิม")
    k = C.TOP_K_CHUNKS
    docs = [doc_chunk(round(0.60 - i * 0.01, 2)) for i in range(k)]
    web = [web_chunk(0.82), web_chunk(0.41)]
    seen: dict = {}

    def web_search(db, vector, top_k):
        seen.update(vector=vector, top_k=top_k)
        return list(web)

    emb = _Embedder()
    with patched(C, resolve_scopes=lambda db, q: [], resolve_scope=lambda db, q: None,
                 search_similar_chunks=lambda db, v, top_k, course_ids=None: list(docs),
                 search_web_chunks=web_search), switch(True):
        out = C._retrieve(object(), emb, "คณะมีข่าวอะไรบ้าง")
    check("จำนวนชิ้นรวมเท่าเดิม", len(out) == k, str(len(out)))
    check("เรียงตามคะแนนจากมากไปน้อย", [c.score for c in out] == sorted((c.score for c in out), reverse=True))
    check("ชิ้นแรกคือคะแนนสูงสุดของทั้งสองแหล่ง (ค่าที่ใช้เป็น best_score)",
          out[0].score == max(c.score for c in [*docs, *web]) == 0.82)
    check("ชิ้นเว็บคะแนนต่ำไม่แย่งที่ชิ้นเอกสารที่คะแนนสูงกว่า",
          web[1] not in out and sum(1 for c in out if C._is_web(c)) == 1)
    check("แปลงคำถามเป็นเวกเตอร์ครั้งเดียว ใช้ค้นทั้งสองแหล่ง",
          len(emb.texts) == 1 and seen.get("vector") == [0.1, 0.2, 0.3] and seen.get("top_k") == k)

    calls: list = []
    scope = SimpleNamespace(search_text="วิชาบังคับ", course_ids=[uuid.uuid4()])
    with patched(C, resolve_scopes=lambda db, q: [scope], resolve_scope=lambda db, q: scope,
                 search_similar_chunks=lambda db, v, top_k, course_ids=None: list(docs),
                 search_web_chunks=lambda *a, **kw: calls.append(a) or list(web)), switch(True):
        out = C._retrieve(object(), _Embedder(), "วิทยาการคอมพิวเตอร์มีวิชาบังคับอะไร")
    check("คำถามที่ระบุสาขาได้ ไม่ค้นเว็บแม้สวิตช์เปิด", calls == [] and out == docs)

    label = C._format_chunks([web[0]]).split("\n")[0]
    check("ป้ายของชิ้นเว็บ", label == f"[เว็บไซต์คณะ: {NEWS_TITLE} | เผยแพร่ 27 พ.ย. 2569]", label)


class _SearchDb:
    def __init__(self, rows=(), raises=False):
        self.rows, self.raises, self.savepoints = list(rows), raises, 0

    def begin_nested(self):
        self.savepoints += 1
        return _Savepoint()

    def execute(self, stmt, params=None):
        self.sql, self.params = str(stmt), params
        if self.raises:
            raise RuntimeError("relation web.page_chunks does not exist")
        return _Result(self.rows)


def test_search_web_chunks() -> None:
    print("\nsearch_web_chunks")
    cid = uuid.uuid4()
    db = _SearchDb([{"id": cid, "page_title": NEWS_TITLE, "content": NEWS_BODY,
                     "source_url": NEWS_URL, "published_text": None, "distance": 0.25}])
    out = vs.search_web_chunks(db, [0.5, 0.25], top_k=4)
    c = out[0]
    check("รูปร่างที่ชั้นคัดหลักฐานและ _format_chunks ใช้ครบ",
          (c.chunk_id, c.course_title, c.content, c.score, c.page_number, c.course_id, c.is_web)
          == (cid, NEWS_TITLE, NEWS_BODY, 0.75, None, None, True), repr(c))
    check("ค้นเฉพาะแถวที่ is_active ด้วยเวกเตอร์ที่ส่งมา ภายใน SAVEPOINT",
          "is_active" in db.sql and db.params == {"q": "[0.5, 0.25]", "k": 4} and db.savepoints == 1,
          str(db.params))
    check("ชิ้นเว็บใช้สร้าง ChatCitation ไม่ได้ (ไม่มี course_id)", _raises(lambda: ChatCitation(
        chunk_id=c.chunk_id, course_id=c.course_id, course_title=c.course_title,
        page_number=c.page_number, score=c.score)))
    with patched(vs, _web_search_warned=False):
        check("ตารางไม่มี/อ่านไม่ได้ -> คืนรายการว่าง ไม่โยนข้อผิดพลาด",
              vs.search_web_chunks(_SearchDb(raises=True), [0.1]) == [])
        check("เตือนครั้งเดียวต่อโปรเซส", vs._web_search_warned is True)


def _raises(fn) -> bool:
    try:
        fn()
    except Exception:  # noqa: BLE001
        return True
    return False


# ─────────────────────── 3. citations และแคช (ผ่าน prepare_answer) ───────────────────────

def _prepare(chunks, on: bool, question: str = NEWS_Q):
    """
    รัน prepare_answer จริงตั้งแต่ขั้นค้นถึงประกอบ Prepared โดยปิดด่านก่อนหน้าทั้งหมด
    (ด่านเหล่านั้นอ่านฐานข้อมูลจริง และไม่เกี่ยวกับสิ่งที่ชุดนี้วัด)
    """
    none = lambda *a, **k: None  # noqa: E731
    no = lambda *a, **k: False  # noqa: E731
    session = SimpleNamespace(id=uuid.uuid4())
    with patched(
        C, _load_session=lambda db, u, s: session, _load_history=lambda db, sid: [],
        corpus_version=lambda db, k, m="": "7301@x/k8/v34", answer_model_label=lambda c: "test",
        match_small_talk=none, asks_for_program_list=no, is_tuition_question=no,
        _refinement_of_recommendation=none, missing_degree_level=none, ambiguous_degree_level=none,
        missing_edition_year=none, resolve_scope=none, _asks_for_advice=no, _structured_fast=none,
        more_specific_unknown_name=none, admission_gap=none, answer_subject_question=none,
        cache_lookup=none, _recommendation_intent=none, _names_an_unknown_program=none,
        _needs_a_program_named=no, _names_a_program=no, _compares_programmes=no,
        _is_about_scope=lambda c, q: True, _can_answer_from=lambda *a, **k: True,
        _retrieve=lambda db, c, q: list(chunks),
    ), patched(wchunks, enabled=lambda: on, version_part=lambda db: "/w15@y"):
        return C.prepare_answer(object(), uuid.uuid4(), None, question, None, connector=object())


def test_citations_and_cache() -> None:
    print("\nชิ้นเว็บไม่เข้า citations · คำตอบที่ผลค้นมีชิ้นเว็บไม่เก็บแคช")
    news, d1, d2 = web_chunk(0.82), doc_chunk(0.71), doc_chunk(0.66, page=9)
    p = _prepare([news, d1, d2], on=True)
    check("ตอบได้ และชิ้นเว็บอยู่ในผลค้นที่ส่งต่อให้ชั้นคัดที่มา",
          p.status == "answered" and news in p.retrieved, p.status)
    check("citations มีเฉพาะชิ้นเอกสาร", [c.chunk_id for c in p.citations] == [d1.chunk_id, d2.chunk_id],
          str(p.citations))
    check("ทุก citation มี course_id จริง", all(isinstance(c.course_id, uuid.UUID) for c in p.citations))
    check("ไม่เก็บแคช", p.cacheable is False)
    check("best_score คือคะแนนสูงสุดของทั้งสองแหล่ง", p.best_score == 0.82, str(p.best_score))
    check("กุญแจรุ่นของแคชผูกกับชุดข่าว", p.corpus_version == "7301@x/k8/v34/w15@y", p.corpus_version)
    check("ขั้นเขียนคำตอบได้ข้อยกเว้นข่าวของคณะ และเห็นป้ายเว็บไซต์คณะ",
          p.messages[0].content.endswith(CHAT_FACULTY_NEWS_NOTE)
          and f"[เว็บไซต์คณะ: {NEWS_TITLE}" in p.messages[-1].content)

    low = _prepare([web_chunk(0.30)], on=True)
    check("ถูกตัดว่านอกเรื่องก็ไม่เก็บแคช ถ้าผลค้นมีชิ้นเว็บ",
          low.status == "out_of_scope" and low.cacheable is False, f"{low.status} {low.cacheable}")

    plain = _prepare([d1, d2], on=True)
    check("สวิตช์เปิดแต่ผลค้นไม่มีชิ้นเว็บ -> เก็บแคชได้ตามเดิม พรอมต์ไม่มีข้อยกเว้นข่าว",
          plain.cacheable is True and CHAT_FACULTY_NEWS_NOTE not in plain.messages[0].content)

    off = _prepare([d1, d2], on=False)
    check("สวิตช์ปิด: กุญแจรุ่นของแคชเท่าเดิม", off.corpus_version == "7301@x/k8/v34", off.corpus_version)
    check("สวิตช์ปิด: citations ครบทุกชิ้น เก็บแคชได้ พรอมต์เดิม",
          [c.chunk_id for c in off.citations] == [d1.chunk_id, d2.chunk_id] and off.cacheable is True
          and off.messages[0].content == C.CHAT_SYSTEM_PROMPT)


# ─────────────────────────── 4. ท้ายสตรีม ───────────────────────────

class _OriginDb:
    def __init__(self):
        self.params = None

    def execute(self, _sql, params=None):
        self.params = params
        return _Result([])


WEB_SOURCE = {"type": "web", "url": NEWS_URL, "title": NEWS_TITLE, "published_text": "27 พ.ย. 2569",
              "fetched_at": "2026-11-28T03:00:00+00:00", "answer_coverage": 0.6, "document_id": None}
DOC_SOURCE = {"file": "cs66.pdf", "page_start": 7, "page_end": 7, "course_title": CS_TITLE,
              "document_id": "doc-1", "answer_coverage": 0.4}


def test_trailer() -> None:
    print("\nท้ายสตรีมของ /chat-web")
    items = wc._trailer_items(_OriginDb(), [WEB_SOURCE])
    check("รายการเว็บผ่านได้ รูป {type,url,title,published_text}",
          items == [{"type": "web", "url": NEWS_URL, "title": NEWS_TITLE,
                     "published_text": "27 พ.ย. 2569"}], str(items))
    check("ไม่มีช่อง id (กันกลายเป็นลิงก์ PDF)", all("id" not in i for i in items))

    bad = [dict(WEB_SOURCE, url=u) for u in (
        "https://example.com/news", "http://sci.pnru.ac.th/x", "https://sci.pnru.ac.th.evil.example/x",
        "https://sci.pnru.ac.th", "javascript:alert(1)", "", None)]
    check("URL ที่ไม่ใช่ https://sci.pnru.ac.th/... ถูกตัดทิ้งทุกแบบ", wc._trailer_items(_OriginDb(), bad) == [],
          str(wc._trailer_items(_OriginDb(), bad)))
    check("รายการที่ไม่ได้ระบุ type=web และไม่มีรหัสเอกสาร ยังถูกตัดเหมือนเดิม",
          wc._trailer_items(_OriginDb(), [{"url": NEWS_URL, "title": "x"}]) == [])

    db = _OriginDb()
    mixed = wc._trailer_items(db, [DOC_SOURCE, WEB_SOURCE, dict(WEB_SOURCE)])
    check("รายการเอกสารเหมือนเดิมทุกช่อง และรายการเว็บซ้ำถูกรวม",
          mixed == [{"type": "document", "id": "doc-1", "page": 7, "file": "cs66.pdf",
                     "programme": CS_TITLE},
                    {"type": "web", "url": NEWS_URL, "title": NEWS_TITLE,
                     "published_text": "27 พ.ย. 2569"}], str(mixed))
    check("ถามที่อยู่ต้นทางเฉพาะรหัสเอกสาร", db.params == {"ids": ["doc-1"]}, str(db.params))

    many = [dict(WEB_SOURCE, url=f"{NEWS_URL}-{n}") for n in range(10)]
    check(f"ไม่เกิน {wc._MAX_TRAILER_SOURCES} รายการ",
          len(wc._trailer_items(_OriginDb(), many)) == wc._MAX_TRAILER_SOURCES)
    check("มีแต่รายการเว็บก็ได้ท้ายสตรีม", wc._sources_trailer(_OriginDb(), [WEB_SOURCE]).startswith(
        "\n" + wc._SOURCES_TRAILER))


# ─────────────────────────── 5. ตัวแบ่งข้อความและ refresh ───────────────────────────

def test_split_text() -> None:
    print("\nตัวแบ่งข้อความ")
    check("ข้อความว่าง -> ไม่มีชิ้น", wchunks.split_text("") == [] and wchunks.split_text("   ") == [])
    check("ข้อความสั้น -> ชิ้นเดียวทั้งก้อน", wchunks.split_text(" ข่าวสั้น ") == ["ข่าวสั้น"])

    solid = "".join(chr(0x0E01 + (i % 40)) for i in range(2500))  # ไทยล้วน ไม่มีช่องว่าง
    pieces = wchunks.split_text(solid)
    check("ทุกชิ้นไม่เกิน 1000 ตัวอักษร", all(len(p) <= 1000 for p in pieces), str([len(p) for p in pieces]))
    check("ชิ้นถัดไปซ้อนกับชิ้นก่อนหน้า 150 ตัวอักษร",
          all(b.startswith(a[-150:]) for a, b in zip(pieces, pieces[1:])))
    rebuilt = pieces[0] + "".join(p[150:] for p in pieces[1:])
    check("ต่อกลับได้ข้อความเดิมครบ ไม่มีส่วนหาย", rebuilt == solid)

    words = " ".join(f"คำที่{i:04d}" for i in range(400))
    pieces = wchunks.split_text(words)
    check("มีช่องว่างให้ตัด -> ไม่ตัดกลางคำ",
          len(pieces) > 1 and all(p.split(" ")[-1].startswith("คำที่") and len(p.split(" ")[-1]) == 9
                                  for p in pieces[:-1]))
    check("overlap ใหญ่เกินชิ้นก็ไม่วนไม่จบ", len(wchunks.split_text("ก" * 50, size=10, overlap=20)) > 1)


class RefreshDb:
    """ฐานข้อมูลจำลองของ refresh — จดคำสั่งเขียนทุกคำสั่ง"""

    def __init__(self, news, have=()):
        self.news, self.have = list(news), list(have)
        self.writes: list[tuple[str, dict]] = []
        self.commits = self.rollbacks = 0

    def execute(self, stmt, params=None):
        sql = " ".join(str(stmt).split())
        if sql.startswith("select title"):
            return _Result(self.news)
        if sql.startswith("select distinct source_url"):
            return _Result(self.have)
        kind = sql.split(" ", 1)[0]
        if kind not in ("delete", "insert"):
            raise AssertionError(f"คำสั่งที่ไม่ได้เตรียมไว้: {sql[:60]}")
        self.writes.append((kind, dict(params)))
        return _Result()

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def news_row(slug: str, description: str = NEWS_BODY, url: str | None = None) -> dict:
    return {"title": f"ข่าว {slug}", "description": description,
            "detail_url": url or f"https://sci.pnru.ac.th/sciconnect_detail.php?slug={slug}",
            "published_text": "27 พ.ย. 2569", "published_at": datetime(2026, 11, 27, tzinfo=timezone.utc),
            "synced_at": datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)}


def sha_of(row: dict) -> str:
    import hashlib
    body = wchunks.page_text(row["title"], row["published_text"], row["description"])
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def test_refresh() -> None:
    print("\nrefresh: ทำให้ web.page_chunks ตรงกับข่าวชุดปัจจุบัน")
    same, changed, fresh = news_row("a"), news_row("b", "เนื้อความใหม่ของข่าว ข"), news_row("c", "x" * 2300)
    foreign = news_row("d", url="https://www.facebook.com/somepage/posts/1")
    gone = "https://sci.pnru.ac.th/sciconnect_detail.php?slug=old"
    db = RefreshDb(
        news=[same, changed, fresh, foreign],
        have=[{"source_url": same["detail_url"], "content_sha256": sha_of(same)},
              {"source_url": changed["detail_url"], "content_sha256": "sha-เก่า"},
              {"source_url": gone, "content_sha256": "sha-ข่าวที่หลุดไปแล้ว"}])
    embedded: list[str] = []

    def embed(text):
        embedded.append(text)
        return [0.0] * 4

    counts = wchunks.refresh(db, embed)
    check("จำนวนที่รายงาน",
          counts == {"news": 4, "unchanged": 1, "pages_written": 2, "chunks_written": 4,
                     "pages_deleted": 1, "skipped": 1, "failed": 0}, str(counts))
    check("ข่าวที่ข้อความเท่าเดิม ไม่ทำ embedding ซ้ำและไม่เขียนอะไร",
          not any(same["title"] in t for t in embedded)
          and not any(p.get("url") == same["detail_url"] for _k, p in db.writes))
    inserts = [p for k, p in db.writes if k == "insert"]
    check("ข่าวที่เปลี่ยน: ลบชิ้นเดิมของ URL นั้นก่อน แล้วเขียนใหม่",
          db.writes[0] == ("delete", {"url": changed["detail_url"]})
          and db.writes[1][0] == "insert" and db.writes[1][1]["url"] == changed["detail_url"])
    long_parts = [p for p in inserts if p["url"] == fresh["detail_url"]]
    check("ข่าวยาวถูกแบ่งหลายชิ้น เลขชิ้นเรียง 0..n และใช้ sha ของทั้งหน้าเหมือนกันทุกชิ้น",
          [p["index"] for p in long_parts] == [0, 1, 2]
          and {p["sha"] for p in long_parts} == {sha_of(fresh)}, str([p["index"] for p in long_parts]))
    first = inserts[0]
    check("แถวที่เขียน: ชนิดแหล่ง ชื่อหน้า วันเผยแพร่ เวลาที่อ่าน และเวกเตอร์จากตัวแปลงที่ส่งมา",
          first["kind"] == "sci_connect" and first["title"] == changed["title"]
          and first["published_text"] == "27 พ.ย. 2569" and first["fetched_at"] == changed["synced_at"]
          and first["embedding"] == "[0.0, 0.0, 0.0, 0.0]", str({k: first[k] for k in ("kind", "title")}))
    check("ข้อความที่ทำ embedding มีชื่อข่าว วันเผยแพร่ และเนื้อความ",
          embedded[0] == f"{changed['title']}\nเผยแพร่ 27 พ.ย. 2569\nเนื้อความใหม่ของข่าว ข", embedded[0])
    check("URL ที่ไม่อยู่ในข่าวแล้วถูกลบ และ URL นอกเว็บคณะไม่ถูกเขียน",
          db.writes[-1] == ("delete", {"kind": "sci_connect", "urls": [gone]})
          and not any(p.get("url") == foreign["detail_url"] for _k, p in db.writes), str(db.writes[-1]))

    again = RefreshDb(news=[same], have=[{"source_url": same["detail_url"], "content_sha256": sha_of(same)}])
    calls: list[str] = []
    counts = wchunks.refresh(again, lambda t: calls.append(t) or [0.0])
    check("รันซ้ำโดยไม่มีอะไรเปลี่ยน -> ไม่ทำ embedding และไม่เขียนอะไรเลย",
          calls == [] and again.writes == [] and counts["unchanged"] == 1)

    def flaky(text):
        if "ข่าว b" in text:
            raise RuntimeError("โมเดล embedding ไม่ตอบ")
        return [0.0]

    partial = RefreshDb(news=[changed, news_row("e")],
                        have=[{"source_url": changed["detail_url"], "content_sha256": "sha-เก่า"}])
    counts = wchunks.refresh(partial, flaky)
    check("หน้าที่ทำ embedding ไม่สำเร็จ: ชิ้นเดิมไม่ถูกลบ หน้าอื่นทำต่อ",
          counts["failed"] == 1 and counts["pages_written"] == 1 and partial.rollbacks == 1
          and not any(p.get("url") == changed["detail_url"] for _k, p in partial.writes)
          and counts["pages_deleted"] == 0, str(counts))


def main() -> int:
    print("=" * 70)
    print("แหล่งข้อมูลจากหน้าเว็บคณะในแชต (WEB_SOURCES)")
    print("=" * 70)
    for fn in (test_web_source_needs_retrieved_picked_and_db_row,
               test_retrieved_but_not_supporting_is_not_a_source,
               test_url_written_by_ai_is_never_a_source, test_no_db_row_means_no_source,
               test_mixed_document_and_web, test_switch_off_is_untouched,
               test_switch_on_merges_by_score, test_search_web_chunks, test_citations_and_cache,
               test_trailer, test_split_text, test_refresh):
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
