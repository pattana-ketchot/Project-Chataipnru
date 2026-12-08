#!/usr/bin/env bash
# รันชุดประเมินหนึ่งรอบแบบ "ทีละกลุ่มคำถาม" กับ backend ชั่วคราว aida-eval-backend (ฐานสำเนา aida_eval)
#
#   bash run_round_groups.sh <เลขรอบ>
#
# ทำไมไม่ใช้ run_round.sh ต่อ
#   วันที่ 8 ธ.ค. 2569 Google ตอบ 503 ที่โมเดลหลักราว 1 ใน 10 ครั้ง และโมเดลสำรองโควตารายวันหมด
#   chat_eval.py หยุดทั้งชุดเมื่อเจอ 503 แล้ว run_round.sh ถามใหม่ตั้งแต่ข้อแรก ข้อที่ระบบไม่เก็บแคช
#   (กลุ่ม B C D) จึงถูกถามซ้ำทุกครั้งและกินเพดานต่อนาทีจนไปไม่ถึงกลุ่มหลัง
#   สคริปต์นี้รันทีละกลุ่มด้วย --groups กลุ่มที่จบแล้วไม่ถามซ้ำ
#
# สิ่งที่วัดเหมือนเดิม: ล้างแคชครั้งเดียวตอนเริ่มรอบ ทุกข้อได้คำตอบที่เขียนใหม่ในรอบนั้น
# ข้อที่ตอบไปแล้วในการลองครั้งก่อนของรอบเดียวกันได้คำตอบเดิมจากแคช ไม่ถูกสุ่มใหม่
export MSYS_NO_PATHCONV=1
here="$(cd "$(dirname "$0")" && pwd)"
n="$1"
[ -n "$n" ] || { echo "ต้องระบุเลขรอบ"; exit 1; }
[ -f "$here/round$n.end" ] && { echo "รอบ $n จบแล้ว"; exit 0; }

if [ ! -f "$here/round$n.start" ]; then
  docker exec aida-local-db-1 psql -U postgres -d aida_eval -v ON_ERROR_STOP=1 -qc "truncate chat_answer_cache" || exit 1
  date -u +%FT%TZ > "$here/round$n.start"
fi
gdir="round$n.groups"
mkdir -p "$here/$gdir"

# ลำดับเดียวกับ eval/questions.json
for g in A1 A2 A3 A4 A5 A6 A7 B C D A8 A9 A10 A11 A12 A13; do
  [ -f "$here/$gdir/$g.done" ] && continue
  for attempt in $(seq 1 30); do
    log="$here/$gdir/$g.attempt$attempt.log"
    [ -f "$log" ] && continue
    docker exec -w /evalsrc aida-eval-backend python -u -m eval.chat_eval \
      --api http://127.0.0.1:8000 --groups "$g" --out "/evalout/$gdir/$g.json" > "$log" 2>&1
    rc=$?
    echo "$(date -u +%FT%TZ) กลุ่ม $g ครั้งที่ $attempt exit=$rc $(grep -c '^  ผ่าน\|^  ไม่ผ่าน' "$log") ข้อ" >> "$here/round$n.attempts"
    if [ $rc -eq 0 ]; then touch "$here/$gdir/$g.done"; break; fi
    sleep 70   # โมเดลหลักถูกพัก 60 วินาทีหลังเจอ 503
  done
  [ -f "$here/$gdir/$g.done" ] || { echo "กลุ่ม $g ของรอบ $n ไม่จบใน 30 ครั้ง"; exit 2; }
done

# ส่ง "." ไม่ส่ง $here: MSYS_NO_PATHCONV=1 ทำให้ python ของ Windows ได้พาธแบบ /d/... ซึ่งเปิดไม่ได้
cd "$here" && python - . "$n" <<'EOF' || exit 3
import json, sys
from pathlib import Path
here, n = Path(sys.argv[1]), sys.argv[2]
order = "A1 A2 A3 A4 A5 A6 A7 B C D A8 A9 A10 A11 A12 A13".split()
records = []
for g in order:
    records += json.loads((here / f"round{n}.groups" / f"{g}.json").read_text(encoding="utf-8"))
assert len(records) == 118, len(records)
(here / f"round{n}.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
EOF
date -u +%FT%TZ > "$here/round$n.end"
echo "รอบ $n จบ"
