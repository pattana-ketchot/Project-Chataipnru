"""
ตรวจการตัดที่มาชนิดรองที่ติดมาเพราะคำซ้ำบังเอิญ (chat._drop_stray_kind)

    cd backend && python tests/test_web_stray_source.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
os.environ.setdefault("JWT_SECRET", "x" * 40)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ── ตัดที่มาชนิดรองที่ติดมาเพราะคำซ้ำบังเอิญ (_drop_stray_kind) ────────────
def _stray_kind_checks() -> int:
    from types import SimpleNamespace as NS
    from app.services.chat import _drop_stray_kind

    bad = 0

    def expect(label, got, want):
        nonlocal bad
        ok = got == want
        bad += 0 if ok else 1
        print(("ผ่าน  " if ok else "ไม่ผ่าน ") + label + ("" if ok else f" → ได้ {got} ต้องเป็น {want}"))

    web, doc, doc2 = NS(chunk_id="w1", coverage=0.43), NS(chunk_id="d1", coverage=0.06), NS(chunk_id="d2", coverage=0.30)
    ids = lambda xs: [s.chunk_id for s in xs]
    expect("ข่าวเป็นหลัก เล่มที่ครอบคลุมน้อยถูกตัด", ids(_drop_stray_kind((doc, web), {"w1"})), ["w1"])
    expect("เล่มที่ครอบคลุมเกินครึ่งอยู่ต่อ และลำดับไม่สลับ", ids(_drop_stray_kind((doc2, web), {"w1"})), ["d2", "w1"])
    expect("เล่มเป็นหลัก ข่าวที่ครอบคลุมน้อยถูกตัด",
           ids(_drop_stray_kind((NS(chunk_id="d9", coverage=0.5), NS(chunk_id="w1", coverage=0.1)), {"w1"})), ["d9"])
    expect("ชนิดเดียวกันไม่ถูกตัดแม้ครอบคลุมน้อย",
           ids(_drop_stray_kind((NS(chunk_id="d9", coverage=0.5), doc), {"w1"})), ["d9", "d1"])
    expect("ไม่มีชิ้นที่คัดได้ = ว่าง", ids(_drop_stray_kind((), {"w1"})), [])
    return bad


def _news_list_checks() -> int:
    from app.services import web_chunks as w

    bad = 0

    def expect(label, got, want):
        nonlocal bad
        ok = got == want
        bad += 0 if ok else 1
        print(("ผ่าน  " if ok else "ไม่ผ่าน ") + label + ("" if ok else f" → ได้ {got} ต้องเป็น {want}"))

    expect("ถามข่าวล่าสุด", w.asks_for_news_list("ข่าวล่าสุดของคณะมีอะไรบ้าง"), True)
    expect("ถามประชาสัมพันธ์ช่วงนี้", w.asks_for_news_list("ช่วงนี้มีประชาสัมพันธ์อะไร"), True)
    expect("ถามข่าวเรื่องเฉพาะ ไม่ใช่ขอรายการ", w.asks_for_news_list("คณะมีข่าวรับสมัครนักกีฬาไหม"), False)
    expect("คำถามหลักสูตรไม่โดนจับ", w.asks_for_news_list("วิชาเลือกมีอะไรบ้าง"), False)

    class Rows:
        def __init__(self, rows): self.rows = rows
        def mappings(self): return self
        def all(self): return self.rows

    class Db:
        def __init__(self, rows): self.rows = rows
        def begin_nested(self):
            from contextlib import nullcontext
            return nullcontext()
        def execute(self, *_a, **_k): return Rows(self.rows)

    rows = [
        {"source_url": "https://sci.pnru.ac.th/news/1", "page_title": "ข่าว ก", "published_text": "27 พ.ย. 2569", "fetched_at": None},
        {"source_url": "https://evil.example/x", "page_title": "ข่าวปลอม", "published_text": None, "fetched_at": None},
    ]
    text_out, sources = w.news_list_answer(Db(rows))
    expect("URL นอกเว็บคณะไม่ถูกแสดง", [s["url"] for s in sources], ["https://sci.pnru.ac.th/news/1"])
    expect("ชื่อและวันที่มาจากแถวในฐาน", "1. ข่าว ก (เผยแพร่ 27 พ.ย. 2569)" in text_out, True)
    expect("ที่มาชนิดเว็บไม่มี document_id", sources[0]["document_id"], None)
    expect("ไม่มีข่าว = None ให้คำถามไหลไปทางเดิม", w.news_list_answer(Db([])), None)
    return bad


if __name__ == "__main__":
    sys.exit(1 if (_stray_kind_checks() + _news_list_checks()) else 0)
