#!/bin/bash
# ตรวจรับหลัง deploy — วัดผ่านโดเมนจริง ไม่แสดงคีย์ใด ๆ
set -e
D=https://stpnru-advisor.duckdns.org
echo "== 1. image ที่รันอยู่ =="
docker inspect course-advisor-system-backend-1 --format "  {{.Config.Image}} | {{.Image}}"

echo "== 2. ชื่อโมเดลจาก config (ไม่แสดงคีย์) =="
docker exec course-advisor-system-backend-1 sh -lc 'echo "  LLM_PROVIDER=$LLM_PROVIDER"; echo "  GEMINI_MODEL=$GEMINI_MODEL"; echo "  RAG_TIME_BUDGET_S=${RAG_TIME_BUDGET_S:-ค่าตั้งต้น 30}"; echo "  มีคีย์ไหม: $([ -n "$GEMINI_API_KEY" ] && echo ใช่ || echo ไม่)"'

echo "== 3. สามคำถามผ่านโดเมนจริง (เป้า 5 วินาทีต่อข้อ) =="
ask() {
  printf '  %-52s ' "$1"
  S=$(date +%s.%N)
  OUT=$(curl -s -m 90 -H 'content-type: application/json' \
        --data-binary "{\"messages\":[{\"role\":\"user\",\"content\":\"$1\"}]}" \
        "$D/api/chat" || echo "คำขอล้ม")
  E=$(date +%s.%N)
  T=$(echo "$E - $S" | bc)
  printf '%6.2fs  %s\n' "$T" "$(echo "$OUT" | head -c 90 | tr '\n' ' ')"
}
ask "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"
ask "หลักสูตรคณิตศาสตร์ต้องเรียนทั้งหมดกี่หน่วยกิต"
ask "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2566 เรียนกี่หน่วยกิต"
ask "หลักสูตรปริญญาโทการจัดการเทคโนโลยีการเกษตรเรียนกี่หน่วยกิต"
ask "หลักสูตรปริญญาเอกวิทยาการคอมพิวเตอร์เรียนกี่หน่วยกิต"

echo "== 4. timing log ของคำขอล่าสุด — ต้องไม่มีการเรียกโมเดล =="
docker logs --since 3m course-advisor-system-backend-1 2>&1 | grep "timing /chat-web" | tail -5 | sed 's/^/  /'

echo "== 5. ต้องไม่มีคำขอล้มกลางสตรีม =="
N=$(docker logs --since 3m course-advisor-system-backend-1 2>&1 | grep -c "ล้มกลางคัน" || true)
V=$(docker logs --since 3m course-advisor-system-backend-1 2>&1 | grep -c "different Context" || true)
echo "  ล้มกลางคัน = $N ครั้ง (ต้องเป็น 0)"
echo "  ValueError ข้ามบริบท = $V ครั้ง (ต้องเป็น 0)"
if [ "$N" != "0" ] || [ "$V" != "0" ]; then echo "  ** ไม่ผ่าน — ให้ย้อนกลับด้วย rollback.sh **"; exit 1; fi
echo "ตรวจรับผ่าน"
