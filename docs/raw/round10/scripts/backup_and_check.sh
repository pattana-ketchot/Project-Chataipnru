#!/bin/bash
# ขั้น B.1 — สำรองฐาน production ใหม่ แล้วพิสูจน์ว่า dump นั้นกู้คืนได้จริง
# กู้ลงฐานชั่วคราวเท่านั้น ไม่เขียนอะไรลงฐาน production
set -uo pipefail
R=/home/ubuntu/release-fix-8c3cfbe
C=course-advisor-system-postgres-1
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=/home/ubuntu/backups/prod_pre_migrate002_$STAMP.dump

echo "== B.1.1 สำรองฐาน production =="
docker exec -i $C pg_dump -U postgres -Fc -d course_advisor > "$F"
RC=$?
echo "  สถานะออกของ pg_dump = $RC"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'
if [ "$RC" -ne 0 ]; then echo "** หยุด ** สำรองไม่สำเร็จ"; exit 1; fi

echo "== B.1.2 ทดสอบกู้คืน dump นี้ลงฐานชั่วคราว =="
bash $R/verify_backup.sh "$F"
VRC=$?
echo "  สถานะออกของ verify_backup.sh = $VRC"
if [ "$VRC" -ne 0 ]; then
  echo "** หยุด ** dump กู้คืนไม่ผ่าน — ยังไม่รัน migration"
  exit 1
fi
echo "ไฟล์สำรองที่ตรวจแล้ว: $F"
echo "ผ่าน — พร้อมรัน migration"
