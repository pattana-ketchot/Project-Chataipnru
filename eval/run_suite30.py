"""
ตัวรันชุดทดสอบ suite30.json — รองรับ prior, path_expect, must_contain_any, service_unavailable

    python eval/run_suite30.py --list
    python eval/run_suite30.py --groups S1,S2,G1,A1 --out eval/result_suite30.json
    python eval/run_suite30.py --path structured,gate --out eval/result_suite30.json

ยิงผ่าน **เส้นทางหน้าเว็บจริง** (POST /api/chat ของโดเมน) ทีละคำขอ ไม่ยิงพร้อมกัน
วัดเวลาจนเห็นไบต์แรกและจนจบ

การให้คะแนนแยกสี่หมวดโดยเจตนา
  พฤติกรรม      ตอบ/ปฏิเสธ/ถามกลับ ตรงกับที่คาดไหม
  เนื้อหา        ตัวเลขและข้อความตรงกับเอกสารไหม — ให้คะแนนเฉพาะข้อที่ verified_content
  แหล่งอ้างอิง   เอกสารและเลขหน้าถูกไหม — เส้นทางหน้าเว็บวัดไม่ได้ รายงาน not_measurable
  บริการ         บริการโมเดลขัดข้อง — **แยกออกจากคะแนนเนื้อหา** ไม่นับเป็นตอบผิด

ข้อที่ยังไม่ยืนยัน gold จะได้สถานะ unverified ไม่ใช่ fail
"""
import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx

DOMAIN = "https://stpnru-advisor.duckdns.org"

# ข้อความที่ระบบใช้บอกว่าบริการโมเดลขัดข้อง — ต้องแยกออกจาก "ตอบผิด"
_SERVICE_MARKERS = (
    "ระบบหลักตอบไม่ได้", "ขอไม่ตอบด้วยโมเดลสำรอง", "ระบบ AI ยังไม่พร้อม",
    "ระบบตอบไม่ได้ในขณะนี้", "เกินเพดาน", "ขัดข้องชั่วคราว", "ขัดข้อง กรุณาลองใหม่",
    "ไม่ได้รับคำตอบจาก AI",
)
# ข้อความที่ระบบใช้ถามกลับ
_CLARIFY_MARKERS = ("สาขาไหน", "หลักสูตรไหน", "ระบุสาขา", "ระบุหลักสูตร")

# คำเชิญชวนให้ถามต่อ ซึ่งมีคำว่า "สาขาไหน/หลักสูตรไหน" อยู่ข้างในแต่ไม่ใช่การถามกลับ
#
# ทำไมต้องมี: คำตอบรายชื่อหลักสูตร (ยาว ~1,460 ตัวอักษร) ลงท้ายว่า "ถามรายละเอียดของ
# สาขาไหนต่อได้เลยครับ" และคำทักทายลงท้ายว่า "ถามได้เช่น หลักสูตรไหนเรียนอะไรบ้าง"
# ตัวจำแนกเดิมเห็นคำว่า "สาขาไหน" แล้วตัดสินว่าเป็นการถามกลับทั้งห้าข้อ (g1-01, g1-03,
# g1-04, a1-01, n1-04) ทั้งที่ทุกข้อตอบเนื้อหาครบและผ่านเกณฑ์เนื้อหา
# วัดจากผลรันจริงในคอนเทนเนอร์ 14 ต.ค. 2569
_INVITATION_MARKERS = ("ถามรายละเอียด", "ถามได้เช่น", "ถามต่อได้", "ถามเพิ่มได้",
                       "ต่อได้เลย", "ถามได้เลย")

# คำขึ้นต้นของการทักทาย — gold บางข้อคาด small_talk ซึ่งตัวจำแนกเดิมไม่มีทางคืนค่านี้เลย
_GREETING_MARKERS = ("สวัสดี", "หวัดดี")
_SMALL_TALK_MAX_LEN = 400


def _is_invitation(reply: str, marker: str) -> bool:
    """คำชี้เฉพาะนั้นอยู่ในประโยคเชิญชวนให้ถามต่อ ไม่ใช่ประโยคถามกลับ"""
    i = reply.find(marker)
    if i < 0:
        return False
    # ดูข้อความช่วงก่อนคำนั้นในระยะหนึ่งประโยค
    before = reply[max(0, i - 40):i]
    return any(m in before for m in _INVITATION_MARKERS)


def says_service_problem(reply: str) -> bool:
    return any(m in reply for m in _SERVICE_MARKERS)


# ข้อความ "ไม่มีข้อมูล" อาจเป็นแค่หมายเหตุท้ายคำตอบที่ตอบได้แล้ว
#
# _compose() ของฝั่งข้อมูลโครงสร้างต่อท้ายว่า "ยังไม่มีข้อมูลที่ผ่านการตรวจของ <ฉบับอื่น>"
# เมื่อตอบฉบับหนึ่งได้แต่อีกฉบับยังไม่มีข้อมูล · ถ้าจับคำนี้แบบตรงตัวจะตัดสินว่า not_found
# ทั้งที่คำตอบมีเนื้อหาจริง — เจอกับ s2-02 และ s2-03 ตอนรันจริง 13 ต.ค. 2569
_PARTIAL_DATA_NOTE = "ยังไม่มีข้อมูลที่ผ่านการตรวจ"

# หมายเหตุประกอบ "รายการหนึ่งรายการ" ในคำตอบที่มีเนื้อหาจริง — ไม่ใช่คำตอบว่าไม่พบข้อมูล
#
# ตรวจจากคำตอบจริงของ a1-05 ("อยากทำงานสายคอมพิวเตอร์ ควรเรียนสาขาไหนดี") เมื่อ
# 14 ต.ค. 2569: ระบบแนะนำสามสาขาพร้อมเหตุผลของแต่ละสาขา และสาขาที่สามมีหมายเหตุว่า
# "เอกสารหลักสูตรของสาขานี้ไม่ได้ระบุไว้ตรงๆ ว่าเชื่อมโยงกับสิ่งที่คุณบอกอย่างไร
# สาขานี้มาจากความใกล้เคียงของเนื้อหาโดยรวม" (ดู _RATIONALE_NO_EVIDENCE ใน
# services/chat.py) · ตัวจำแนกเดิมเห็นวลีนี้แล้วตัดสินทั้งคำตอบเป็น not_found
#
# ข้อนี้ gold ยังไม่ยืนยัน (no_gold) การแก้นี้จึง **ไม่ขยับคะแนนเนื้อหาเลย**
# เป็นการแก้การอ่านคำตอบให้ตรงกับที่ระบบตอบจริง ไม่ใช่การแก้เพื่อเพิ่มคะแนน
_PER_ITEM_NOTES = (
    "เอกสารหลักสูตรของสาขานี้ไม่ได้ระบุไว้ตรงๆ",
    "สาขานี้มาจากความใกล้เคียงของเนื้อหาโดยรวม",
)
_NOT_FOUND_MARKERS = ("ไม่พบข้อมูล", "ไม่มีข้อมูลในเอกสาร", "เอกสารไม่ได้ระบุ",
                      "เอกสารหลักสูตรของสาขานี้ไม่ได้ระบุ")


def classify(reply: str, expect: str) -> str:
    """พฤติกรรมที่สังเกตได้จากข้อความคำตอบ (เส้นทางหน้าเว็บไม่ส่ง status มาให้)"""
    if not reply.strip():
        return "empty"
    if says_service_problem(reply):
        return "service_unavailable"
    body = reply.replace(_PARTIAL_DATA_NOTE, "")
    for note in _PER_ITEM_NOTES:
        body = body.replace(note, "")
    # คำตอบที่มีที่มาแนบมาด้วย = ตอบจากเอกสารหรือฐานข้อมูลได้จริง ไม่ใช่การปฏิเสธ
    if "ที่มา:" in reply:
        return "answered"
    # ทักทายสั้นๆ = คุยเล่น ไม่ใช่การถามกลับและไม่ใช่การตอบคำถามหลักสูตร
    if len(body) <= _SMALL_TALK_MAX_LEN and any(body.lstrip().startswith(m)
                                                for m in _GREETING_MARKERS):
        return "small_talk"
    if any(m in body and not _is_invitation(body, m) for m in _CLARIFY_MARKERS):
        return "clarify"
    if any(m in body for m in _NOT_FOUND_MARKERS):
        return "not_found"
    if any(m in body for m in ("ตอบได้เฉพาะ", "นอกขอบเขต", "ตอบเรื่องหลักสูตร")):
        return "out_of_scope"
    return "answered"


def missing_requirements(reply: str, need) -> list[str]:
    """สมาชิกที่เป็นรายการ = ผ่านเมื่อมีคำใดคำหนึ่ง (คำเทียบเท่า)"""
    out = []
    for item in need or []:
        if isinstance(item, (list, tuple)):
            if not any(str(a) in reply for a in item):
                out.append("(" + " หรือ ".join(map(str, item)) + ")")
        elif str(item) not in reply:
            out.append(str(item))
    return out


def check_content(reply: str, q: dict, outcome: str = "answered") -> tuple[str, str]:
    """
    ให้คะแนนเนื้อหา · **คำขอที่ไม่ได้คำตอบต้องไม่ถูกนับเป็นเนื้อหาผิด**

    ที่ต้องรับ outcome เข้ามาด้วย: คำขอที่ timeout คืนข้อความว่าง ซึ่งย่อมขาดทุกคำที่
    gold ต้องการ ถ้าตัดสินจากข้อความอย่างเดียวจะกลายเป็น fail ทั้งที่ระบบไม่เคยได้ตอบ
    — ตัวตรวจยอดจับได้เมื่อ 13 ต.ค. 2569 (10+0+2+0 = 12 แต่ตอบสำเร็จแค่ 9)
    """
    if outcome != "answered":
        return "skipped", f"ไม่ได้คำตอบ ({outcome}) — ไม่นับเป็นเนื้อหาผิด"
    need = (q.get("must_contain") or []) + (q.get("must_contain_any") or [])
    avoid = q.get("must_not_contain") or []
    if not need and not avoid:
        return "no_gold", ""
    if not q.get("verified_content"):
        return "unverified", q.get("_ต้องตรวจอะไรก่อน", "ยังไม่ยืนยัน gold กับเอกสาร")
    if says_service_problem(reply):
        return "skipped", "บริการโมเดลขัดข้อง — ไม่นับเป็นเนื้อหาผิด"
    miss = missing_requirements(reply, need)
    present = [a for a in avoid if str(a) in reply]
    if miss:
        return "fail", "ขาด: " + ", ".join(miss[:4])
    if present:
        return "fail", "มีสิ่งที่ต้องไม่มี: " + ", ".join(map(str, present[:4]))
    return "pass", ""


# ผลของหนึ่งคำขอ — ชนิดเดียวต่อข้อ ไม่ทับกัน เพื่อให้ตัวหารตรวจย้อนกลับได้
#   answered            ได้คำตอบที่เป็นเนื้อหา → นำไปให้คะแนนเนื้อหาได้
#   service_unavailable ระบบตอบว่าบริการโมเดลขัดข้อง → ไม่ใช่เนื้อหาผิด
#   timeout             ฝั่งเราเลิกรอเอง (ไม่ได้รับคำตอบจนหมดเวลาที่ตั้งไว้ในตัวรัน)
#   empty               ตอบ 200 แต่ตัวคำตอบว่างเปล่า
#   http_error          ได้รหัสสถานะที่ไม่ใช่ 200
#   transport_error     ต่อไม่ได้หรือการเชื่อมต่อขาด
#   rate_limited        ถูกด่านจำกัดอัตรา (429) ปฏิเสธ → เป็นผลของการยิงถี่ ไม่ใช่บริการล่ม
#                       และไม่ใช่เนื้อหาผิด · ตั้ง --max-per-min ให้ตัวรันหยุดเองเพื่อไม่ให้เกิด
OUTCOMES = ("answered", "service_unavailable", "timeout", "empty", "http_error",
            "transport_error", "rate_limited")


def request_outcome(got: dict, behaviour: str) -> str:
    """ผลของคำขอนี้ — แยก 'บริการมีปัญหา' ออกจาก 'ตอบแล้วแต่เนื้อหาผิด' ให้ชัด"""
    err = got.get("error") or ""
    if err:
        return "timeout" if "Timeout" in err or "timeout" in err else "transport_error"
    if got.get("http_status") == 429:
        return "rate_limited"
    if got.get("http_status") != 200:
        return "http_error"
    if not (got.get("reply") or "").strip():
        return "empty"
    if behaviour == "service_unavailable":
        return "service_unavailable"
    return "answered"


def ask(client: httpx.Client, domain: str, q: dict, timeout: float,
        url_path: str = "/api/chat") -> dict:
    """ยิงหนึ่งคำถามผ่านหน้าเว็บ พร้อมประวัติถ้าข้อนั้นมี prior"""
    messages = []
    for turn in q.get("prior") or []:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": q["q"]})

    t0 = time.perf_counter()
    first = None
    parts: list[str] = []
    status = 0
    error = ""
    try:
        with client.stream("POST", f"{domain}{url_path}", json={"messages": messages},
                           timeout=timeout) as r:
            status = r.status_code
            for chunk in r.iter_text():
                if chunk and first is None:
                    first = time.perf_counter() - t0
                parts.append(chunk)
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {exc}"[:160]
    return {
        "http_status": status,
        "first_byte_s": None if first is None else round(first, 2),
        "total_s": round(time.perf_counter() - t0, 2),
        "reply": "".join(parts).strip(),
        "error": error,
    }


def _summary(records: list[dict], total: int) -> None:
    """สรุปผลแบบที่ตัวหารตรวจย้อนกลับได้ — ผลของคำขอไม่ทับกัน และยอดต้องบวกได้ลงตัว"""
    by_outcome = {k: [r for r in records if r["outcome"] == k] for k in OUTCOMES}
    answered = by_outcome["answered"]
    graded = [r for r in records if r["content"] in ("pass", "fail")]
    passed = [r for r in graded if r["content"] == "pass"]
    failed = [r for r in graded if r["content"] == "fail"]
    unverified = [r for r in records if r["content"] == "unverified"]
    no_gold = [r for r in records if r["content"] == "no_gold"]
    skipped = [r for r in records if r["content"] == "skipped"]

    def ids(rows):
        return ", ".join(r["id"] for r in rows)

    print("ผลของคำขอ (ชนิดเดียวต่อข้อ ไม่ทับกัน)")
    for k in OUTCOMES:
        if by_outcome[k]:
            print(f"  {k:<20} {len(by_outcome[k]):>3} ข้อ  ({ids(by_outcome[k])})")
    n_out = sum(len(v) for v in by_outcome.values())
    print(f"  {'รวม':<20} {n_out:>3} ข้อ  "
          + ("ตรงกับจำนวนที่เลือกมา" if n_out == total else f"** ไม่ตรงกับ {total} **"))

    print()
    print("คะแนนเนื้อหา — ตัวหารคือข้อที่ตอบสำเร็จและ gold ยืนยันแล้วเท่านั้น")
    print(f"  ตอบสำเร็จ (answered)               {len(answered):>3} ข้อ")
    print(f"  |- นำไปให้คะแนน (pass/fail)         {len(graded):>3} ข้อ   <- ตัวหาร")
    print(f"  |    ผ่าน                           {len(passed):>3} ข้อ")
    print(f"  |    ไม่ผ่าน                         {len(failed):>3} ข้อ"
          + (f"  ({ids(failed)})" if failed else ""))
    print(f"  |- gold ยังไม่ยืนยัน (unverified)    {len(unverified):>3} ข้อ"
          + (f"  ({ids(unverified)})" if unverified else ""))
    print(f"  |- ไม่มีเกณฑ์ (no_gold)             {len(no_gold):>3} ข้อ"
          + (f"  ({ids(no_gold)})" if no_gold else ""))
    print(f"  +- ข้ามเพราะบริการขัดข้อง (skipped)  {len(skipped):>3} ข้อ"
          + (f"  ({ids(skipped)})" if skipped else ""))
    # ตัวตรวจยอด: ทุกข้อต้องอยู่ในถังใดถังหนึ่งของคะแนนเนื้อหา ถังละครั้งเดียว
    # เทียบกับ "จำนวนข้อทั้งหมด" ไม่ใช่ "จำนวนที่ตอบสำเร็จ" เพราะถัง skipped รวมทั้ง
    # ข้อที่ไม่ได้คำตอบเลย และข้อที่ตอบมาเป็นข้อความว่าบริการขัดข้อง
    acc = len(graded) + len(unverified) + len(no_gold) + len(skipped)
    print(f"  ตรวจยอด: {len(graded)}+{len(unverified)}+{len(no_gold)}+{len(skipped)} = {acc}"
          + (f" = จำนวนข้อทั้งหมด {total}" if acc == total
             else f" ** ไม่ตรงกับจำนวนข้อทั้งหมด {total} **"))
    answered_buckets = len(graded) + len(unverified) + len(no_gold)
    print(f"  ในนั้นเป็นข้อที่ตอบสำเร็จ {len(answered)} ข้อ -> เข้าถังที่ให้คะแนนได้ "
          f"{answered_buckets} ข้อ และถูกข้ามเพราะข้อความบริการขัดข้อง "
          f"{len(answered) - answered_buckets} ข้อ")
    if graded:
        print(f"  สรุป: เนื้อหาผ่าน {len(passed)}/{len(graded)} ของข้อที่ให้คะแนนได้")

    print()
    limited = [r for r in records if r["outcome"] == "rate_limited"]
    bad = [r for r in records if r["outcome"] not in ("answered", "rate_limited")]
    if limited:
        print(f"ถูกด่านจำกัดอัตราปฏิเสธ (ตัวรันยิงถี่เกิน ไม่ใช่บริการล่ม): {len(limited)} ข้อ"
              f"  ({ids(limited)})  -> ลด --max-per-min แล้วรันข้อเหล่านี้ซ้ำ")
    print(f"บริการมีปัญหา: {len(bad)} ข้อ  **ไม่นับเป็นเนื้อหาผิด**"
          + (f"  ({', '.join(r['id'] + ':' + r['outcome'] for r in bad)})" if bad else ""))
    print(f"พฤติกรรมตรงตามคาด: {sum(1 for r in records if r['behaviour_ok'])}/{total}"
          " (นับทุกข้อรวมข้อที่บริการมีปัญหา)")
    print(f"แหล่งอ้างอิง: วัดจากเส้นทางหน้าเว็บไม่ได้ ({total} ข้อ)")
    fast = [r for r in records if r["path_expect"] == "structured" and r["outcome"] == "answered"]
    if fast:
        worst = max(r["total_s"] for r in fast)
        print(f"ข้อที่ควรตอบจากฐานและตอบสำเร็จ: {len(fast)} ข้อ · ช้าสุด {worst}s · เป้า 5s · "
              + ("ผ่าน" if worst <= 5 else "**ไม่ผ่าน**"))


def main() -> int:
    here = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default=str(here / "suite30.json"))
    ap.add_argument("--domain", default=DOMAIN)
    ap.add_argument("--groups", help="เช่น S1,S2 — ว่าง = ทุกกลุ่ม")
    ap.add_argument("--path", help="กรองตาม path_expect เช่น structured,gate")
    ap.add_argument("--id", action="append", default=[], help="เลือกเฉพาะ id")
    ap.add_argument("--skip-id", action="append", default=[],
                    help="ข้าม id นี้ · ใช้กับข้อที่ต้องจำลองผู้ให้บริการโมเดลล่ม "
                         "ซึ่งต้องรันแยกด้วย env ต่างหาก (n1-05, n1-06)")
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--pause", type=float, default=1.0, help="หยุดกี่วินาทีระหว่างคำขอ")
    ap.add_argument("--url-path", default="/api/chat",
                    help="เส้นทางที่ยิง · ใช้ /chat-web เมื่อยิงตรงเข้าคอนเทนเนอร์")
    ap.add_argument("--max-per-min", type=float, default=0.0,
                    help="เพดานคำขอต่อนาทีที่ตัวรันบังคับตัวเอง (0 = ไม่บังคับ) · "
                         "ด่านจำกัดอัตราของ /chat-web ยอม 20 คำขอ/นาที/IP ถ้ายิงเกินจะได้ 429 "
                         "ซึ่งไม่ใช่ความผิดของคำตอบ ตั้ง 18 เมื่อยิงทุกข้อจาก IP เดียว")
    ap.add_argument("--list", action="store_true", help="แสดงรายการแล้วออก ไม่ยิงอะไร")
    ap.add_argument("--regrade", help="ให้คะแนนใหม่จากไฟล์ผลเดิมด้วยเกณฑ์ปัจจุบัน ไม่ยิงซ้ำ")
    args = ap.parse_args()

    suite = json.loads(Path(args.suite).read_text(encoding="utf-8"))
    picked: list[tuple[str, dict]] = []
    for g in suite["groups"]:
        if args.groups and g["id"] not in {x.strip().upper() for x in args.groups.split(",")}:
            continue
        for q in g["questions"]:
            if args.path and q["path_expect"] not in {x.strip() for x in args.path.split(",")}:
                continue
            if args.id and q["id"] not in args.id:
                continue
            if q["id"] in args.skip_id:
                continue
            picked.append((g["id"], q))

    print(f"ชุด {Path(args.suite).name} · เลือกมา {len(picked)} ข้อ")
    if args.list:
        for gid, q in picked:
            flag = "" if q.get("verified_content") else "  (ยังไม่ยืนยัน gold)"
            print(f"  [{gid}] {q['id']:<7} {q['path_expect']:<11} {q['q'][:52]}{flag}")
        return 0

    if args.regrade:
        old = json.loads(Path(args.regrade).read_text(encoding="utf-8"))
        by_id = {q["id"]: q for _g, q in picked}
        print(f"ให้คะแนนใหม่จาก {Path(args.regrade).name} ด้วยเกณฑ์ปัจจุบัน (ไม่ยิงซ้ำ)")
        print("=" * 100)
        records = []
        for r in old["records"]:
            q = by_id.get(r["id"])
            if q is None:
                continue
            b = classify(r["reply"], q["expect"])
            oc = request_outcome(r, b)
            c, w = check_content(r["reply"], q, oc)
            records.append({**r, "behaviour": b, "behaviour_ok": b == q["expect"],
                            "content": c, "content_detail": w, "outcome": oc})
            print(f"  {r['id']:<7} คาด {q['expect']:<19} ได้ {b:<19} เนื้อหา {c:<10} "
                  f"{r.get('total_s')}s" + (f"  {w[:70]}" if w else ""))
        print("=" * 100)
        _summary(records, len(records))
        if args.out:
            Path(args.out).write_text(json.dumps(
                {"meta": {**old.get("meta", {}),
                          "regraded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                 "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\nบันทึกผลที่ให้คะแนนใหม่ไว้ที่ {args.out}")
        return 0

    print(f"ยิงผ่าน {args.domain}{args.url_path} ทีละคำขอ หยุด {args.pause}s ระหว่างข้อ"
          + (f" · เพดานตัวรันเอง {args.max_per_min:g} คำขอ/นาที" if args.max_per_min else ""))
    print("=" * 100)
    records = []
    sent: list[float] = []  # เวลาที่ยิงไปแล้ว ใช้คุมเพดานต่อนาทีด้วยหน้าต่างเลื่อน
    with httpx.Client(follow_redirects=True) as client:
        for n, (gid, q) in enumerate(picked, start=1):
            if n > 1:
                time.sleep(args.pause)
            # รอให้หน้าต่าง 60 วินาทีมีที่ว่างก่อนยิง เพื่อไม่ให้ด่านจำกัดอัตราตอบ 429
            # แล้วทำให้ข้อนั้นเสียไปโดยไม่เกี่ยวกับคุณภาพคำตอบ
            if args.max_per_min:
                while True:
                    sent[:] = [t for t in sent if time.monotonic() - t < 60.0]
                    if len(sent) < args.max_per_min:
                        break
                    wait = 60.0 - (time.monotonic() - sent[0]) + 0.2
                    print(f"           (รอ {wait:.0f}s ให้พ้นเพดานอัตราของตัวรัน)", flush=True)
                    time.sleep(max(wait, 0.5))
                sent.append(time.monotonic())
            got = ask(client, args.domain, q, args.timeout, args.url_path)
            behaviour = classify(got["reply"], q["expect"])
            outcome = request_outcome(got, behaviour)
            content, why = check_content(got["reply"], q, outcome)
            records.append({
                "group": gid, "id": q["id"], "q": q["q"],
                "path_expect": q["path_expect"], "expect": q["expect"],
                "behaviour": behaviour, "behaviour_ok": behaviour == q["expect"],
                "content": content, "content_detail": why,
                "citation": "not_measurable",
                "citation_detail": "/chat-web ไม่ส่ง citations/sources — ต้องวัดผ่าน /chat",
                "outcome": outcome, **got,
            })
            mark = "ผ่าน" if behaviour == q["expect"] else "ไม่ตรง"
            shown = "-" if got["first_byte_s"] is None else str(got["first_byte_s"]) + "s"
            print(f"[{n:>2}/{len(picked)}] {q['id']:<7} {mark:<6} คาด {q['expect']:<19} "
                  f"ได้ {behaviour:<19} เนื้อหา {content:<10} ผลคำขอ {outcome:<19} "
                  f"{shown:>7} / {got['total_s']}s", flush=True)
            print(f"           {q['q'][:76]}", flush=True)
            if why:
                print(f"           เหตุผล: {why[:100]}")
            if content == "fail" or behaviour != q["expect"]:
                print(f"           คำตอบ: {got['reply'][:150].replace(chr(10), ' / ')}")

    print("=" * 100)
    _summary(records, len(records))
    if args.out:
        Path(args.out).write_text(json.dumps({
            "meta": {
                "ran_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "domain": args.domain, "suite": Path(args.suite).name,
                "suite_sha256_16": hashlib.sha256(Path(args.suite).read_bytes()).hexdigest()[:16],
                "selected": len(picked),
                "route": f"POST {args.url_path}" + (" -> rewrite /chat-web (ไม่ต้องเข้าสู่ระบบ)"
                                                   if args.url_path == "/api/chat" else " (ยิงตรง)"),
                "url_path": args.url_path,
                "max_per_min": args.max_per_min,
                "measurable": "พฤติกรรมและเนื้อหา · แหล่งอ้างอิงวัดไม่ได้จากเส้นทางนี้",
                "runner_timeout_s": args.timeout,
            },
            "records": records,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nบันทึกผลไว้ที่ {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
