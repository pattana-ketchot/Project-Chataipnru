#!/usr/bin/env bash
# รันชุดประเมิน 118 ข้อหนึ่งรอบกับ backend ชั่วคราว (aida-eval-backend) ที่ชี้ฐานสำเนา aida_eval
#
#   bash run_round.sh <เลขรอบ>
#
# ล้าง chat_answer_cache ของฐานสำเนาตอนเริ่มรอบ เพื่อให้ทุกรอบเขียนคำตอบใหม่ ไม่ได้อ่านจากแคชของรอบก่อน
# chat_eval.py หยุดทั้งชุดเมื่อฝั่งโมเดลตอบ 503 และเริ่มต่อจากข้อที่ค้างไม่ได้ จึงรันซ้ำทั้งชุดจนครบ
# โดยไม่ล้างแคชระหว่างการลองซ้ำ: ข้อที่ตอบไปแล้วได้คำตอบเดิมจากแคช จึงไม่ถูกสุ่มใหม่
# (ข้อที่ระบบไม่เก็บแคช เช่น "ไม่พบข้อมูล" ถูกถามใหม่ทุกครั้ง ผลที่บันทึกคือของการลองครั้งสุดท้าย)
export MSYS_NO_PATHCONV=1
here="$(cd "$(dirname "$0")" && pwd)"
n="$1"
[ -n "$n" ] || { echo "ต้องระบุเลขรอบ"; exit 1; }

if [ ! -f "$here/round$n.start" ]; then
  docker exec aida-local-db-1 psql -U postgres -d aida_eval -v ON_ERROR_STOP=1 -qc "truncate chat_answer_cache" || exit 1
  date -u +%FT%TZ > "$here/round$n.start"
fi

for attempt in $(seq 1 15); do
  [ -f "$here/round$n.end" ] && break
  log="$here/round$n.attempt$(ls "$here" | grep -c "^round$n\.attempt").log"
  docker exec -w /evalsrc aida-eval-backend python -u -m eval.chat_eval \
    --api http://127.0.0.1:8000 --out "/evalout/round$n.json" > "$log" 2>&1
  rc=$?
  echo "$(date -u +%FT%TZ) $(basename "$log") exit=$rc $(grep -c '^  ผ่าน\|^  ไม่ผ่าน' "$log") ข้อ" >> "$here/round$n.attempts"
  if [ $rc -eq 0 ]; then date -u +%FT%TZ > "$here/round$n.end"; break; fi
  sleep 120
done
tail -3 "$here/round$n.attempts"
