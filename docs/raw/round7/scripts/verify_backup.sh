#!/bin/bash
# ตรวจว่า dump ที่สำรองไว้ "กู้คืนได้จริง" โดยกู้ลงฐานชั่วคราว ไม่แตะฐานต้นทาง
#
#   bash verify_backup.sh ~/backups/prod_pre_migrate002_<stamp>.dump
#   bash verify_backup.sh <ไฟล์ dump> --compare-db test    # เทียบยอดกับฐานทดสอบ
#
# สร้างฐานชื่อ restore_check_<stamp> กู้ลงฐานนั้น เทียบยอด แล้วลบฐานชั่วคราวทิ้ง
# (ลบให้ด้วยเมื่อหยุดกลางทาง) ฝั่งที่นำมาเทียบถูกอ่านอย่างเดียว ไม่มีการเขียนใด ๆ
#
# สิ่งที่แก้รอบนี้ — ของเดิมกลบความล้มเหลวสามทาง
#   1. pg_restore ต่อท้าย `|| true` ทำให้กู้ไม่สำเร็จก็ยังรายงานว่าเสร็จ
#   2. ยอดที่อ่านไม่ได้ถูกแทนด้วย "-" แล้ว "-" = "-" ถูกนับว่า "ตรง"
#   3. คืนสถานะ 0 เสมอ แม้ยอดไม่ตรงหรือกู้ไม่ขึ้น
set -euo pipefail
C=course-advisor-system-postgres-1
F=""
CMP=course_advisor
while [ $# -gt 0 ]; do
  case "$1" in
    --compare-db) case "${2:-}" in
            test) CMP=course_advisor_test ;;
            production) CMP=course_advisor ;;
            *) echo "--compare-db รับได้เฉพาะ test หรือ production"; exit 2 ;;
          esac; shift 2 ;;
    -*) echo "อาร์กิวเมนต์ไม่รู้จัก: $1"; exit 2 ;;
    *) F="$1"; shift ;;
  esac
done
[ -n "$F" ] && [ -f "$F" ] || { echo "ไม่พบไฟล์ dump: ${F:-(ไม่ได้ระบุ)}"; exit 1; }

STAMP=$(date -u +%Y%m%d%H%M%S)
DB="restore_check_$STAMP"
TMPF="check_$STAMP.dump"
# กันชี้ผิดฐานแบบเด็ดขาด: ฐานชั่วคราวต้องขึ้นต้น restore_check_ เท่านั้น
case "$DB" in restore_check_*) ;; *) echo "ชื่อฐานชั่วคราวผิดรูป"; exit 1 ;; esac
[ "$DB" != "course_advisor" ] && [ "$DB" != "course_advisor_test" ] || { echo "ชื่อฐานชั่วคราวชนฐานจริง"; exit 1; }

cleanup() {
  docker exec -i $C psql -U postgres -At -c "DROP DATABASE IF EXISTS \"$DB\"" >/dev/null 2>&1 || true
  docker exec -i $C rm -f "/tmp/$TMPF" >/dev/null 2>&1 || true
}
trap cleanup EXIT

cnt() {   # cnt <ฐาน> <ตาราง> -> จำนวน | MISSING | ERROR
  local db="$1" t="$2" out rc
  set +e
  out=$(docker exec -i $C psql -U postgres -d "$db" -At -v ON_ERROR_STOP=1 \
          -c "select count(*) from $t" 2>&1)
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then printf '%s' "$out"; return 0; fi
  case "$out" in *"does not exist"*) printf 'MISSING' ;; *) printf 'ERROR' ;; esac
}

FAIL=0

echo "== 1. ไฟล์ที่จะตรวจ =="
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'
sha256sum "$F" | cut -c1-24 | sed 's/^/  sha256 24 ตัวแรก: /'

echo "== 2. อ่านสารบัญ dump (ยังไม่เขียนอะไร) =="
docker cp "$F" "$C:/tmp/$TMPF" >/dev/null
if ! docker exec -i $C pg_restore -l "/tmp/$TMPF" > "/tmp/toc_$STAMP.txt" 2>"/tmp/toce_$STAMP.txt"; then
  echo "** ตก ** อ่านสารบัญ dump ไม่ได้ — ไฟล์เสียหรือไม่ใช่รูปแบบ custom"
  tail -5 "/tmp/toce_$STAMP.txt" | sed 's/^/    /'
  exit 1
fi
TOC=$(grep -c ';' "/tmp/toc_$STAMP.txt" || true)
MAIN=$(grep -cE "TABLE DATA public (courses|course_documents|course_chunks)" "/tmp/toc_$STAMP.txt" || true)
echo "  จำนวนรายการในสารบัญ: $TOC · ตารางหลักที่พบ: $MAIN (ต้องได้ 3)"
[ "$MAIN" -eq 3 ] || { echo "** ตก ** สารบัญไม่มีตารางหลักครบ"; FAIL=1; }

echo "== 3. กู้ลงฐานชั่วคราว $DB =="
docker exec -i $C psql -U postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"$DB\"" >/dev/null
set +e
docker exec -i $C pg_restore -U postgres -d "$DB" --no-owner --no-privileges "/tmp/$TMPF" \
  > "/tmp/restore_$STAMP.log" 2>&1
RC=$?
set -e
ERRN=$(grep -ci "^pg_restore: error" "/tmp/restore_$STAMP.log" || true)
WARN=$(grep -ci "warning" "/tmp/restore_$STAMP.log" || true)
echo "  สถานะออกของ pg_restore: $RC · บรรทัด error: $ERRN · warning: $WARN"
if [ "$RC" -ne 0 ] || [ "$ERRN" -ne 0 ]; then
  echo "** ตก ** กู้คืนไม่สำเร็จ (ไม่กลบด้วย || true เหมือนรุ่นก่อน)"
  tail -15 "/tmp/restore_$STAMP.log" | sed 's/^/    /'
  FAIL=1
fi

echo "== 4. เทียบยอดกับฐาน $CMP (อ่านอย่างเดียวทั้งสองฝั่ง) =="
for t in "courses" "course_documents" "course_chunks" "mko.publications" \
         "mko.published_values" "mko.published_list_items"; do
  a=$(cnt "$CMP" "$t"); b=$(cnt "$DB" "$t")
  if [ "$a" = "ERROR" ] || [ "$b" = "ERROR" ]; then
    v="** อ่านยอดไม่ได้ **"; FAIL=1
  elif [ "$a" = "MISSING" ] && [ "$b" = "MISSING" ]; then
    v="ไม่มีตารางนี้ทั้งสองฝั่ง"
  elif [ "$a" = "$b" ]; then
    v="ตรง"
  else
    v="** ไม่ตรง **"; FAIL=1
  fi
  printf "  %-30s ต้นทาง=%-9s กู้คืน=%-9s %s\n" "$t" "$a" "$b" "$v"
done

echo "== 5. ลบฐานชั่วคราว =="
cleanup
trap - EXIT
echo "  ลบ $DB แล้ว"

if [ "$FAIL" -ne 0 ]; then
  echo "** สรุป: dump นี้ยังตรวจไม่ผ่าน — อย่าใช้เป็นหลักประกันการกู้คืน **"
  exit 1
fi
echo "สรุป: กู้คืนขึ้นจริง ยอดตรงทุกตาราง — dump นี้ใช้กู้คืนได้"
