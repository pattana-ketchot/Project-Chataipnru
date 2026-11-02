"""วัดเพดานความจุของเส้นทางที่ไม่เรียกโมเดล

ใช้ stdlib อย่างเดียว ไม่ต้องลงอะไรเพิ่ม

    python -X utf8 loadtest.py <ฐาน URL>

ทำไมต้องปลอม X-Forwarded-For ให้ไม่ซ้ำกัน
---------------------------------------
ตัวจำกัดคำขอนับต่อ IP ที่ 20 ครั้งต่อนาที ถ้ายิงจากไอพีเดียวจะได้ 429 ตั้งแต่คำขอที่ 21
แล้วจะวัดความจุของเครื่องไม่ได้เลย ได้แค่วัดตัวจำกัด · โค้ดอ่าน "ค่าท้ายสุด" ของ header นี้
และตอนยิงตรงเข้าคอนเทนเนอร์ (ไม่ผ่าน Caddy) ค่าที่เราใส่คือค่าท้ายสุด จึงสมมติเป็นคนละ
เครื่องได้ · การวัดตัวจำกัดเองทำแยกอีกข้อด้วยไอพีเดียว
"""
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = sys.argv[1].rstrip("/")


def one(method, path, body=None, ip=None, timeout=120):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("content-type", "application/json")
    if ip:
        req.add_header("x-forwarded-for", ip)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return time.perf_counter() - t0, r.status
    except urllib.error.HTTPError as e:
        e.read()
        return time.perf_counter() - t0, e.code
    except Exception:
        return time.perf_counter() - t0, 0


def sweep(name, method, path, body, levels, per_level):
    print(f"\n### {name}  [{method} {path}]")
    print(f"{'พร้อมกัน':>8} | {'สำเร็จ':>6} | {'ต่อวินาที':>9} | "
          f"{'p50 (ms)':>8} | {'p95 (ms)':>8} | {'ช้าสุด':>8} | สถานะอื่น")
    print("-" * 78)
    rows = []
    for c in levels:
        n = per_level
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=c) as ex:
            res = list(ex.map(
                lambda i: one(method, path, body, ip=f"10.{i % 250}.{(i // 250) % 250}.{i % 97 + 1}"),
                range(n)))
        wall = time.perf_counter() - t0
        ok = [d for d, s in res if s == 200]
        other = {}
        for _, s in res:
            if s != 200:
                other[s] = other.get(s, 0) + 1
        ms = sorted(d * 1000 for d in ok)
        p50 = statistics.median(ms) if ms else 0
        p95 = ms[int(len(ms) * 0.95) - 1] if len(ms) >= 20 else (ms[-1] if ms else 0)
        print(f"{c:>8} | {len(ok):>6} | {n / wall:>9.1f} | {p50:>8.0f} | {p95:>8.0f} | "
              f"{(ms[-1] if ms else 0):>8.0f} | {other or '-'}")
        rows.append((c, len(ok), n / wall, p50, p95))
    return rows


def limiter_check(path, body):
    """ยิงจากไอพีเดียว 25 ครั้งติด — ต้องโดน 429 ตั้งแต่ครั้งที่ 21"""
    print(f"\n### ตัวจำกัดคำขอ: ยิง 25 ครั้งจากไอพีเดียว  [{path}]")
    first_429 = None
    codes = []
    for i in range(25):
        _, s = one("POST", path, body, ip="203.0.113.77")
        codes.append(s)
        if s == 429 and first_429 is None:
            first_429 = i + 1
    print(f"  ครั้งแรกที่โดน 429: ครั้งที่ {first_429}")
    print(f"  จำนวนที่ผ่าน: {codes.count(200)} · โดนจำกัด: {codes.count(429)}")
    return first_429, codes.count(200)


if __name__ == "__main__":
    which = sys.argv[2] if len(sys.argv) > 2 else "all"
    GREET = {"messages": [{"role": "user", "content": "สวัสดีครับ"}]}
    LIST_Q = {"messages": [{"role": "user", "content": "คณะมีสาขาอะไรบ้าง"}]}
    FEE_Q = {"messages": [{"role": "user", "content": "ค่าเทอมเท่าไร"}]}

    if which in ("all", "health"):
        sweep("health (ไม่แตะฐานข้อมูล)", "GET", "/health", None, [15, 20, 25, 30], 150)
    if which in ("all", "greet"):
        sweep("ทักทาย (ตอบด้วยกฎ ไม่เรียกโมเดล)", "POST", "/chat-web", GREET,
              [15, 20, 25, 30], 150)
    if which in ("all", "list"):
        sweep("ถามรายชื่อสาขา (อ่านฐานข้อมูล ไม่เรียกโมเดล)", "POST", "/chat-web", LIST_Q,
              [1, 10, 40], 120)
    if which in ("all", "fee"):
        sweep("ถามค่าเทอม (อ่านตารางประกาศ ไม่เรียกโมเดล)", "POST", "/chat-web", FEE_Q,
              [1, 10, 40], 120)
    if which in ("all", "limiter"):
        limiter_check("/chat-web", GREET)
