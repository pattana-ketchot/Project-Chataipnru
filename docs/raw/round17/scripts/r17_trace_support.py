"""ไล่สาเหตุว่าทำไมที่มาของข้อ r1-05 ได้หน้า 139 และไม่ได้หน้า 21

รันในสภาพแวดล้อมทดสอบ · อ่านอย่างเดียว ไม่เขียนอะไรลงฐาน
ข้อความคำตอบที่ใช้วิเคราะห์คือคำตอบจริงจากผลรอบ 16 (ส่งเข้ามาทาง argv ได้)
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/app")

from collections import Counter  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services import chat as C  # noqa: E402
from app.services import llm_client  # noqa: E402
from app.services.answer_evidence import (COMMON_SHARE, ENOUGH, GRAM, MIN_COVERAGE,  # noqa: E402
                                          MIN_GAIN, _grams, answer_body, supporting)

Q = "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม"
REPLY = (sys.argv[1] if len(sys.argv) > 1 else
         "หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาคณิตศาสตร์ (Bachelor of Science Program in "
         "Mathematics) พ.ศ. 2564 มีรายวิชาแคลคูลัส ได้แก่ แคลคูลัส 1 (Calculus 1), "
         "แคลคูลัส 2 (Calculus 2), แคลคูลัส 3 (Calculus 3) และแคลคูลัส 4 (Calculus 4)")

print(f"ค่าคงที่: GRAM={GRAM} MIN_COVERAGE={MIN_COVERAGE} MIN_GAIN={MIN_GAIN} "
      f"ENOUGH={ENOUGH} COMMON_SHARE={COMMON_SHARE}")
print(f"คำถาม: {Q}")
print(f"คำตอบที่วิเคราะห์ ({len(REPLY)} ตัวอักษร): {REPLY[:160]}…")
print()

with SessionLocal() as db:
    chunks = C._retrieve(db, llm_client.get_llm_connector(), Q)
    # ชื่อไฟล์ของแต่ละชิ้น เพื่อให้อ่านผลได้
    files = C._evidence_filenames(db, [c.chunk_id for c in chunks])
    label = {str(c.chunk_id): f"{(files.get(str(c.chunk_id)) or {}).get('file')} หน้า {c.page_number}"
             for c in chunks}

    print(f"== ชิ้นที่การค้นหยิบมา {len(chunks)} ชิ้น ==")
    for i, c in enumerate(chunks, 1):
        print(f"  {i:2}. {label[str(c.chunk_id)]:28} score={c.score:.4f} · {len(c.content)} ตัวอักษร")

    body = answer_body(REPLY)
    want0 = _grams(body)
    frame = _grams(Q)
    for c in chunks:
        frame |= _grams(c.course_title)
    want1 = (want0 - frame) or want0
    pools = [(c, _grams(c.content)) for c in chunks]
    df = Counter()
    for _, pool in pools:
        df.update(want1 & pool)
    cap = max(1, int(len(pools) * COMMON_SHARE))
    want2 = {g for g in want1 if df[g] <= cap} or want1
    print()
    print(f"== กราม n={GRAM} ของคำตอบ ==")
    print(f"  ทั้งคำตอบ {len(want0)} กราม · หลังตัดกรอบ(คำถาม+ชื่อหลักสูตร) {len(want1)} · "
          f"หลังตัดกรามที่โปล่เกิน {cap} ชิ้น {len(want2)}")
    for probe in ("แคลคูลัส1", "แคลคูลัส2", "แคลคูลัส3", "แคลคูลัส4",
                  "Calculus1", "Calculus4", "ScienceProgram", "Mathematics"):
        from app.services.answer_evidence import normalise
        n = normalise(probe)
        g = {n[i:i + GRAM] for i in range(max(1, len(n) - GRAM + 1))} if len(n) >= GRAM else {n}
        print(f"  '{probe}': กรามอยู่ในชุดที่ใช้วัด {len(g & want2)}/{len(g)} "
              f"(ก่อนตัด {len(g & want0)}/{len(g)})")

    print()
    print("== ไล่ขั้นตอน greedy set cover ==")
    covered: set = set()
    picked: list = []
    for step in range(1, 6):
        scored = []
        for c, pool in pools:
            if any(p is c for p in picked):
                continue
            hits = (want2 & pool) - covered
            scored.append((len(hits) / len(want2), c, hits))
        scored.sort(key=lambda t: -t[0])
        floor = MIN_COVERAGE if not picked else MIN_GAIN
        print(f"  ขั้นที่ {step} (เกณฑ์ขั้นต่ำ {floor}) — ผู้ท้าชิงห้าอันดับแรก")
        for gain, c, _h in scored[:5]:
            mark = "<= เลือก" if (gain, c) == (scored[0][0], scored[0][1]) and gain >= floor else ""
            print(f"      gain={gain:.4f}  {label[str(c.chunk_id)]:28} {mark}")
        if not scored or scored[0][0] < floor:
            print("      ไม่มีชิ้นใดถึงเกณฑ์ — หยุด")
            break
        gain, c, hits = scored[0]
        covered |= hits
        picked.append(c)
        print(f"      ครอบคลุมรวม {len(covered)}/{len(want2)} = {len(covered) / len(want2):.3f}")
        if len(covered) / len(want2) >= ENOUGH:
            print("      ถึง ENOUGH — หยุด")
            break

    print()
    print("== ผลจาก supporting() ของจริง ==")
    for s in supporting(REPLY, chunks, Q):
        print(f"  {label[str(s.chunk_id)]:28} coverage={s.coverage}")

    print()
    print("== ชิ้นที่มีคำว่า 'แคลคูลัส 4' อยู่ในผลการค้นหรือไม่ ==")
    from app.services.answer_evidence import normalise as nm
    for c in chunks:
        flat = nm(c.content)
        if "แคลคลส4" in flat or nm("แคลคูลัส 4") in flat or nm("4093408") in flat:
            print(f"  พบใน {label[str(c.chunk_id)]} (score={c.score:.4f})")
