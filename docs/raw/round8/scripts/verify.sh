#!/bin/bash
# ตรวจรับหลัง deploy ขั้น A — วัดผ่านโดเมนจริง ไม่แสดงคีย์ใด ๆ
#
# รุ่นนี้ "ยืนยันผล" ไม่ใช่พิมพ์คำตอบออกมาให้คนอ่านเอง · เกณฑ์ตามที่ระบุไว้ใน
# DEPLOY_READINESS_COMBINED: สี่ข้อแรกต้องมี "ไม่น้อยกว่า" และ "หน่วยกิต" ·
# ข้อห้า (ระดับปริญญาที่ไม่มี) ต้องใช้ถ้อยคำ "ยังไม่พบ…ในข้อมูลของระบบ" และห้ามมีเลข 130 ·
# timing log ต้องมาจากเส้นทางที่ยิงจริงและตอบจากฐานหลักสูตร ไม่ใช่เรียกโมเดล
#
# สองจุดที่แก้จากรุ่นก่อน
#   1. ข้อ 4 เดิม grep "timing /chat-web" แต่คำถามยิงเข้า /api/chat ซึ่งพิมพ์ว่า
#      "timing /chat" — คนละเส้นทาง จึงไม่เจออะไรแล้วผ่านโดยไม่มีหลักฐาน
#   2. ข้อ 3 เดิมพิมพ์คำตอบแล้วจบ ไม่ได้ตรวจเนื้อหา · ตอนนี้แยกสามถัง
#      BAD (เนื้อหาไม่ตรงเกณฑ์) · SLOW (เกิน 5 วินาที) · DOWN (บริการขัดข้อง)
set -uo pipefail
D=https://stpnru-advisor.duckdns.org
BAD=0; SLOW=0; DOWN=0

echo "== 1. image ที่รันอยู่ =="
docker inspect course-advisor-system-backend-1 --format "  {{.Config.Image}} | {{.Image}}"

echo "== 2. ชื่อโมเดลจาก config (ไม่แสดงคีย์) =="
docker exec course-advisor-system-backend-1 sh -lc 'echo "  LLM_PROVIDER=$LLM_PROVIDER"; echo "  GEMINI_MODEL=$GEMINI_MODEL"; echo "  RAG_TIME_BUDGET_S=${RAG_TIME_BUDGET_S:-ค่าตั้งต้น 30}"; echo "  มีคีย์ไหม: $([ -n "$GEMINI_API_KEY" ] && echo ใช่ || echo ไม่)"'

# จดเวลาไว้ก่อนยิงคำถาม เพื่อให้ข้อ 4 นับเฉพาะคำขอของรอบนี้ ไม่คาบการรันก่อนหน้า
SINCE=$(date -u +%Y-%m-%dT%H:%M:%S)
echo "== 3. ห้าคำถามผ่านโดเมนจริง (เป้า 5 วินาทีต่อข้อ) =="
ask() {   # ask <คำถาม> <credits|notfound>
  printf '  %-52s ' "$1"
  BODY=$(printf '{"messages":[{"role":"user","content":"%s"}]}' "$1")
  S=$(date +%s.%N)
  OUT=$(curl -s -m 90 -H 'content-type: application/json' --data-binary "$BODY" "$D/api/chat" || echo "คำขอล้ม")
  E=$(date +%s.%N)
  T=$(echo "$E - $S" | bc)
  printf '%6.2fs  %s\n' "$T" "$(echo "$OUT" | head -c 100)"
  if [ "$(echo "$T > 5.0" | bc)" = "1" ]; then
    echo "    ** เกินเวลา ** ใช้ $T วินาที (เกณฑ์ไม่เกิน 5)"; SLOW=$((SLOW+1))
  fi
  case "$OUT" in
    ""|*คำขอล้ม*)
      echo "    ** บริการขัดข้อง ** ไม่ได้คำตอบ"; DOWN=$((DOWN+1)); return ;;
    *ระบบกำลังมีคนใช้งานมาก*|*ขออภัย*ลองอีกครั้ง*)
      echo "    ** บริการขัดข้อง ** ได้ข้อความสำรอง"; DOWN=$((DOWN+1)); return ;;
  esac
  if [ "$2" = "credits" ]; then
    case "$OUT" in
      *ไม่น้อยกว่า*หน่วยกิต*) ;;
      *) echo "    ** ไม่ผ่าน ** ขาดคำว่า ไม่น้อยกว่า หรือ หน่วยกิต"; BAD=$((BAD+1)) ;;
    esac
  else
    case "$OUT" in
      *ยังไม่พบ*ข้อมูลของระบบ*) ;;
      *) echo "    ** ไม่ผ่าน ** ขาดถ้อยคำ ยังไม่พบ…ในข้อมูลของระบบ"; BAD=$((BAD+1)) ;;
    esac
    case "$OUT" in
      *130*) echo "    ** ไม่ผ่าน ** ตอบเลข 130 ของระดับอื่น"; BAD=$((BAD+1)) ;;
    esac
  fi
}
ask "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต" credits
ask "หลักสูตรคณิตศาสตร์ต้องเรียนทั้งหมดกี่หน่วยกิต" credits
ask "หลักสูตรเทคโนโลยีสารสนเทศ พ.ศ. 2566 เรียนกี่หน่วยกิต" credits
ask "หลักสูตรปริญญาโทการจัดการเทคโนโลยีการเกษตรเรียนกี่หน่วยกิต" credits
ask "หลักสูตรปริญญาเอกวิทยาการคอมพิวเตอร์เรียนกี่หน่วยกิต" notfound

echo "== 4. timing log ของคำขอล่าสุด — ต้องตอบจากข้อมูล ไม่ใช่เรียกโมเดลหรือแคช =="
# เส้นทางที่ยิงจริง: curl ไปที่ /api/chat แต่ backend ได้รับเป็น /chat-web (proxy ตัด /api)
# จึงต้อง grep "/chat-web" · ตรวจจาก log ของจริงแล้ว ไม่ใช่เดาจาก URL
# หลักฐานว่าไม่เรียกโมเดล = ไม่มีขั้น condense หรือ decide ในบรรทัด
# หลักฐานว่าไม่ได้ตอบจากแคช = ไม่มีขั้น cache_hit
TL=$(docker logs --since "$SINCE" course-advisor-system-backend-1 2>&1 | grep "timing /chat-web" || true)
echo "$TL" | tail -6 | sed 's/^/  /'
NT=$(echo "$TL" | grep -c "timing /chat-web" || true)
NM=$(echo "$TL" | grep -cE "condense=|decide=" || true)
NC=$(echo "$TL" | grep -c "cache_hit=" || true)
NA=$(echo "$TL" | grep -c "status=answered" || true)
NX=$(echo "$TL" | grep -c "source=structured" || true)
echo "  บรรทัด timing ของรอบนี้ = ${NT:-0} (ต้องได้ 5) · เรียกโมเดล = ${NM:-0} (ต้องเป็น 0) · ตอบจากแคช = ${NC:-0} (ต้องเป็น 0)"
echo "  status=answered = ${NA:-0} · source=structured = ${NX:-0} (ข้อที่ห้าเป็น rag เพราะตอบจากด่านระดับปริญญา)"
if [ "${NT:-0}" -lt 5 ]; then
  echo "  ** ไม่ผ่าน ** ไม่พบบรรทัด timing ครบห้าคำขอ — ยืนยันไม่ได้ว่าคำตอบมาจากเส้นทางใด"; BAD=$((BAD+1))
fi
[ "${NM:-0}" -eq 0 ] || { echo "  ** ไม่ผ่าน ** มีคำขอที่เรียกโมเดล ${NM} ครั้ง"; BAD=$((BAD+1)); }
[ "${NC:-0}" -eq 0 ] || { echo "  ** ไม่ผ่าน ** มีคำขอที่ตอบจากแคช ${NC} ครั้ง"; BAD=$((BAD+1)); }
[ "${NA:-0}" -ge 5 ] || { echo "  ** ไม่ผ่าน ** มีคำขอที่ status ไม่ใช่ answered"; BAD=$((BAD+1)); }

echo "== 5. ต้องไม่มีคำขอล้มกลางสตรีม =="
N=$(docker logs --since "$SINCE" course-advisor-system-backend-1 2>&1 | grep -c "ล้มกลางคัน" || true)
V=$(docker logs --since "$SINCE" course-advisor-system-backend-1 2>&1 | grep -c "different Context" || true)
echo "  ล้มกลางคัน = ${N:-0} ครั้ง (ต้องเป็น 0)"
echo "  ValueError ข้ามบริบท = ${V:-0} ครั้ง (ต้องเป็น 0)"
[ "${N:-0}" = "0" ] || BAD=$((BAD+1))
[ "${V:-0}" = "0" ] || BAD=$((BAD+1))

echo
echo "== 6. สรุปเกณฑ์ตรวจรับ =="
echo "  เนื้อหาไม่ตรงเกณฑ์ (BAD) = $BAD"
echo "  เกิน 5 วินาที (SLOW)      = $SLOW"
echo "  บริการขัดข้อง (DOWN)      = $DOWN  — แยกจากคะแนนเนื้อหา"
if [ "$BAD" -ne 0 ] || [ "$SLOW" -ne 0 ] || [ "$DOWN" -ne 0 ]; then
  echo "  ** ตรวจรับไม่ผ่าน — ให้ย้อนกลับด้วย rollback.sh **"
  exit 1
fi
echo "ตรวจรับผ่าน"
