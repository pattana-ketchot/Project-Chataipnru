"""คำถามคุณสมบัติผู้สมัครหลายสำนวน — ปิดแคช และทำให้โมเดลใช้ไม่ได้

โมเดลใช้ไม่ได้โดยเจตนา: คำตอบใดที่ยังออกมาได้ต้องมาจากชั้นข้อมูลที่ตรวจรับแล้วเท่านั้น
ถ้าสำนวนใดยังต้องพึ่งโมเดล จะเห็นเป็นข้อความบริการขัดข้อง — รายงานตามจริง ไม่ปิดบัง
"""
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from llm.connector import LLMConnectionError  # noqa: E402


class DeadModel:
    answer_token_cap = 2048

    def __init__(self):
        self.calls = []

    def _die(self, what):
        self.calls.append(what)
        raise LLMConnectionError("จำลองว่าโมเดลใช้ไม่ได้")

    def chat(self, *a, **k):
        return self._die("chat")

    def chat_stream(self, *a, **k):
        return self._die("chat_stream")

    def embed(self, *a, **k):
        return self._die("embed")


from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services import llm_client  # noqa: E402

C.cache_lookup = lambda db, q, v: None
C.cache_store = lambda *a, **k: None
DEAD = DeadModel()
llm_client._connector = DEAD
CLIENT = TestClient(app)

QS = [
    ("IT ไม่ระบุปี (ข้อ r1-07)", "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร"),
    ("IT ระบุปี 2566", "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2566 คุณสมบัติผู้สมัครมีอะไรบ้าง"),
    ("IT ระบุปี 2561 (ฉบับที่ยังไม่มีข้อมูล)", "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2561 คุณสมบัติผู้สมัครมีอะไรบ้าง"),
    ("ถามว่าใครสมัครได้", "ใครสมัครเรียนเทคโนโลยีสารสนเทศได้"),
    ("ภาษาพูด", "สมัครเรียนเทคโนโลยีสารสนเทศ ต้องจบอะไรมา"),
    ("คพ. (ไม่มีข้อมูลในฐาน)", "คุณสมบัติของผู้เข้าศึกษาหลักสูตรวิทยาการคอมพิวเตอร์มีอะไรบ้าง"),
    ("ชื่อสาขาที่มีหลายระดับปริญญา", "คุณสมบัติผู้เข้าศึกษาของการจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชนคืออะไร"),
    ("คณิตศาสตร์ (ไม่มีข้อมูล)", "คุณสมบัติผู้สมัครหลักสูตรคณิตศาสตร์มีอะไรบ้าง"),
]

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 1
for r in range(1, ROUNDS + 1):
    if ROUNDS > 1:
        print("#" * 100)
        print(f"รอบที่ {r}/{ROUNDS}")
    for label, q in QS:
        before = len(DEAD.calls)
        t0 = time.perf_counter()
        res = CLIENT.post("/chat-web", json={"messages": [{"role": "user", "content": q}]})
        took = time.perf_counter() - t0
        body = res.text.strip()
        print("-" * 100)
        print(f"[{label}] {q}")
        print(f"  {took:.2f}s · HTTP {res.status_code} · เรียกโมเดล {DEAD.calls[before:]}")
        print("  ปวส:", "ปวส" in body, "· ปริญญาตรี:", "ปริญญาตรี" in body,
              "· จำคุก:", "จำคุก" in body, "· หมายเหตุขอบเขต:", "ไม่ใช่ประกาศรับสมัคร" in body)
        print("  ตอบ:", " ".join(body.split())[:420])
