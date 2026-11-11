#!/usr/bin/env bash
#
# รอให้ backend พร้อมให้บริการ แล้วตอบว่าผ่านหรือไม่ผ่าน
#
# ใช้:
#   ./healthcheck.sh <ชื่อขั้นตอน> [วินาทีที่รอได้ทั้งหมด] [ไฟล์บันทึกสถานะ]
#
# ผ่านเมื่อ **ทั้งสองอย่างพร้อมกัน**
#   1. HTTP 200
#   2. body บอก status=ok
#
# ทำไมไม่ดูแค่ว่า curl รันสำเร็จ
# ------------------------------
# เส้นทางนี้มี Caddy อยู่หน้า FastAPI · ระหว่างที่คอนเทนเนอร์ backend เพิ่งเริ่ม
# พร็อกซีตอบ 502 กลับมาโดยที่ curl ยัง exit 0 และมี body ด้วย · การเช็ค exit code
# ของ curl อย่างเดียวจึง "ผ่าน" ทั้งที่ระบบยังตอบงานจริงไม่ได้
# ด่านนี้จึงอ่านทั้งรหัสสถานะและเนื้อคำตอบ
#
# ทุกคำขอมี timeout ของตัวเอง เพื่อไม่ให้คำขอเดียวค้างกินเวลาที่เหลือทั้งหมด
set -uo pipefail

STEP=${1:?ต้องระบุชื่อขั้นตอน เช่น after-deploy}
DEADLINE_SECONDS=${2:-30}
STATUS_FILE=${3:-}

URL=${HEALTH_URL:-https://stpnru-advisor.duckdns.org/api/health}
REQUEST_TIMEOUT=${HEALTH_REQUEST_TIMEOUT:-5}
SLEEP_BETWEEN=2

record() {  # record <ผลลัพธ์> <รายละเอียด>
  local line="$STEP $1 $2 (url=$URL deadline=${DEADLINE_SECONDS}s)"
  echo "  $line"
  [ -n "$STATUS_FILE" ] && echo "$(date -Is) $line" >> "$STATUS_FILE"
  return 0
}

started=$SECONDS
attempt=0
last="ยังไม่ได้ยิง"
while [ $((SECONDS - started)) -lt "$DEADLINE_SECONDS" ]; do
  attempt=$((attempt + 1))
  # ต่อ \n<รหัสสถานะ> ท้าย body เพื่ออ่านทั้งสองค่าจากคำขอเดียว
  raw=$(curl -s -m "$REQUEST_TIMEOUT" -w '\n%{http_code}' "$URL" 2>/dev/null) || raw=$'\n000'
  code=$(printf '%s' "$raw" | tail -n 1)
  body=$(printf '%s' "$raw" | sed '$d' | tr -d ' \n')
  if [ "$code" = "200" ] && printf '%s' "$body" | grep -q '"status":"ok"'; then
    record "ผ่าน" "ครั้งที่ $attempt · HTTP $code · body บอก status=ok"
    exit 0
  fi
  last="HTTP ${code} · body ${body:0:60}"
  echo "  $STEP: ยังไม่พร้อม (ครั้งที่ $attempt · $last) รออีก ${SLEEP_BETWEEN}s"
  sleep "$SLEEP_BETWEEN"
done

record "ไม่ผ่าน" "ครบ ${DEADLINE_SECONDS}s แล้วยังไม่พร้อม · ครั้งสุดท้าย $last"
exit 1
