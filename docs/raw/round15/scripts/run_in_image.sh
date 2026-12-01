#!/bin/bash
# รันคำสั่งใน image ของ release รอบ 15 โดยตรง — ไม่ซ้อนโค้ดจาก host (ทดสอบตัว artifact จริง)
set -e
ENVF=/home/ubuntu/course-advisor-system/.env
R=/home/ubuntu/round15
IMG=${IMG:-course-advisor-system-backend:adm-round15}
TESTURL=$(grep -m1 "^DATABASE_URL=" "$ENVF" | cut -d= -f2- | sed "s#/course_advisor\$#/course_advisor_test#")
case "$TESTURL" in *course_advisor_test) ;; *) echo "!! สร้าง URL ฐานทดสอบไม่ได้ — หยุด"; exit 2 ;; esac
exec docker run --rm --network course-advisor-system_default \
  --env-file "$ENVF" -e DATABASE_URL="$TESTURL" -e PYTHONUNBUFFERED=1 -e PYTHONPATH=/app/backend:/app \
  -v $R/eval:/app/eval -v $R/out:/out \
  -w /app/backend "$IMG" "$@"
