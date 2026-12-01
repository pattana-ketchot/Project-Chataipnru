#!/bin/bash
# รันคำสั่งทดสอบในคอนเทนเนอร์ของ image ปัจจุบัน โดยซ้อนโค้ดรอบ 14 ทับ และชี้ไปฐานทดสอบ
#
# ไม่พิมพ์ค่าในไฟล์ .env ลง log เลย — ค่าทั้งหมดส่งผ่าน --env-file และตัวแปรที่ไม่ถูก echo
set -e
ENVF=/home/ubuntu/course-advisor-system/.env
R=/home/ubuntu/round14
IMG=${IMG:-course-advisor-system-backend:fix-8c3cfbe}
# ฐานทดสอบ = ฐานเดียวกับ production แต่เปลี่ยนชื่อฐานท้าย URL (ไม่แสดงค่า)
TESTURL=$(grep -m1 "^DATABASE_URL=" "$ENVF" | cut -d= -f2- | sed "s#/course_advisor\$#/course_advisor_test#")
case "$TESTURL" in *course_advisor_test) ;; *) echo "!! สร้าง URL ฐานทดสอบไม่ได้ — หยุด"; exit 2 ;; esac
exec docker run --rm --network course-advisor-system_default \
  --env-file "$ENVF" -e DATABASE_URL="$TESTURL" -e PYTHONUNBUFFERED=1 -e PYTHONPATH=/app/backend:/app \
  -v $R/backend:/app/backend -v $R/llm:/app/llm \
  ${EXTRA_MOUNT:+-v $EXTRA_MOUNT} \
  -w /app/backend "$IMG" "$@"
