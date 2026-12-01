#!/bin/bash
# รันชุด 37 ข้อกับ image ของ release รอบ 14 โดยตรง (ไม่ซ้อนโค้ดจาก host) บนฐานทดสอบ
# ไม่พิมพ์ค่าในไฟล์ .env ลง log
set -e
ENVF=/home/ubuntu/course-advisor-system/.env
R=/home/ubuntu/round14
IMG=${IMG:-course-advisor-system-backend:ev-round14}
TESTURL=$(grep -m1 "^DATABASE_URL=" "$ENVF" | cut -d= -f2- | sed "s#/course_advisor\$#/course_advisor_test#")
case "$TESTURL" in *course_advisor_test) ;; *) echo "!! สร้าง URL ฐานทดสอบไม่ได้ — หยุด"; exit 2 ;; esac
exec docker run --rm --network course-advisor-system_default \
  --env-file "$ENVF" -e DATABASE_URL="$TESTURL" -e PYTHONUNBUFFERED=1 -e OUT=/out \
  -v $R/eval:/app/eval -v $R/out:/out \
  -w /app/backend "$IMG" sh /app/eval/run_suite_in_container.sh "$@"
