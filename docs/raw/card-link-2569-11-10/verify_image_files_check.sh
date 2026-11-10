#!/usr/bin/env bash
#
# ตรวจด่าน verify_image_files.sh ด้วยรายการ hash สมมติ
#
# ใช้:
#   ./verify_image_files_check.sh
#
# ไม่ต้องมี docker ไม่ต้องมีฐานข้อมูล ไม่เรียกโมเดล — สร้างไฟล์รายการ hash เอง
# แล้วดูว่าด่านผ่านหรือหยุดตามที่ควร
#
# ที่ต้องตรวจคือทั้งสองทาง: กรณีที่ถูกต้องต้อง **ผ่าน** (ซึ่งเป็นข้อที่พลาดมาก่อน
# เพราะ exit status 1 ของ diff ทำให้ด่านล้มทั้งที่ไฟล์ถูก) และกรณีที่ผิดต้อง **หยุด**
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
GATE="$HERE/verify_image_files.sh"
ALLOWED=app/services/web_compat.py
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

CHECKS=0
FAILURES=()

check() {  # check <ชื่อข้อ> <ผลที่คาด: pass|stop> <ไฟล์ฐาน> <ไฟล์ใหม่>
  local label=$1 expect=$2 base=$3 new=$4 status=0 output
  CHECKS=$((CHECKS + 1))
  output=$("$GATE" "$base" "$new" "$ALLOWED" 2>&1) || status=$?
  local got="pass"
  [ "$status" != "0" ] && got="stop"
  local word="ผ่าน"
  [ "$got" = "stop" ] && word="หยุด"
  if [ "$got" = "$expect" ]; then
    echo "  [ผ่าน] $label — ด่าน$word (exit $status)"
  else
    FAILURES+=("$label (คาด $expect ได้ $got)")
    echo "  [ตก]  $label — คาด $expect ได้ $got (exit $status)"
  fi
  printf '%s\n' "$output" | tail -2 | sed 's/^/         /'
}

hash_of() { printf '%064d' "$1"; }   # hash ปลอมที่อ่านง่าย ใช้แทนค่าจริง

write_list() {  # write_list <ไฟล์> <บรรทัด "พาธ:หมายเลขhash" ...>
  local out=$1; shift
  : > "$out"
  for entry in "$@"; do
    printf '%s  %s\n' "$(hash_of "${entry##*:}")" "${entry%%:*}" >> "$out"
  done
}

echo "ตรวจด่าน verify_image_files.sh"

# 1. ต่างเฉพาะไฟล์ที่อนุญาต → ต้องผ่าน (กรณีของชุดปล่อยจริง)
write_list "$WORK/base1" "app/main.py:1" "$ALLOWED:2" "app/services/tuition.py:3"
write_list "$WORK/new1"  "app/main.py:1" "$ALLOWED:9" "app/services/tuition.py:3"
check "ต่างเฉพาะ $ALLOWED" pass "$WORK/base1" "$WORK/new1"

# 2. ต่างไฟล์อื่นด้วย → ต้องหยุด
write_list "$WORK/new2" "app/main.py:7" "$ALLOWED:9" "app/services/tuition.py:3"
check "ต่างไฟล์อื่นปนมาด้วย" stop "$WORK/base1" "$WORK/new2"

# 3. ต่างเฉพาะไฟล์อื่น ไม่ใช่ไฟล์ที่อนุญาต → ต้องหยุด
write_list "$WORK/new3" "app/main.py:7" "$ALLOWED:2" "app/services/tuition.py:3"
check "ต่างไฟล์อื่นไฟล์เดียว" stop "$WORK/base1" "$WORK/new3"

# 4. เหมือนกันทุกไฟล์ → ต้องหยุด (แปลว่าไม่ได้ซ้อนไฟล์ลงไป)
check "เหมือนกันทุกไฟล์" stop "$WORK/base1" "$WORK/base1"

# 5. มีไฟล์เพิ่มในอิมเมจใหม่ → ต้องหยุด
write_list "$WORK/new5" "app/main.py:1" "$ALLOWED:9" "app/services/tuition.py:3" \
           "app/services/ของแปลก.py:4"
check "มีไฟล์เพิ่มในอิมเมจใหม่" stop "$WORK/base1" "$WORK/new5"

# 6. มีไฟล์หายไปจากอิมเมจใหม่ → ต้องหยุด
write_list "$WORK/new6" "app/main.py:1" "$ALLOWED:9"
check "มีไฟล์หายไปจากอิมเมจใหม่" stop "$WORK/base1" "$WORK/new6"

# 7. ไฟล์รายการไม่มีอยู่ → ต้องหยุด (ไม่ใช่ผ่านเพราะไม่มีอะไรให้เทียบ)
check "ไฟล์รายการ hash ไม่มีอยู่" stop "$WORK/base1" "$WORK/ไม่มีไฟล์นี้"

# 8. ไฟล์รายการว่าง → ต้องหยุด
: > "$WORK/empty"
check "ไฟล์รายการ hash ว่าง" stop "$WORK/base1" "$WORK/empty"

echo
echo "ตรวจ $CHECKS ข้อ · ตก ${#FAILURES[@]} ข้อ"
for item in ${FAILURES+"${FAILURES[@]}"}; do echo "  - $item"; done
[ ${#FAILURES[@]} -eq 0 ] || exit 1
echo "ผ่านทุกข้อ"
