#!/bin/bash
# รันคำสั่งใน image ของ release รอบ 17 โดย **ไม่ mount โค้ดทับ** — ทดสอบจากโค้ดในอิมเมจจริง
# mount เฉพาะโฟลเดอร์สคริปต์ตรวจ (/app/eval) และที่เก็บผล (/out) ซึ่งไม่ใช่โค้ดของแอป
set -euo pipefail
ENVF=/home/ubuntu/course-advisor-system/.env
R=/home/ubuntu/release-round17
IMG=${IMG:-course-advisor-system-backend:items-round17}
APPROVED=$(cat $R/IMAGE_ID)
GOT=$(docker image inspect "$IMG" --format "{{.Id}}")
[ "$GOT" = "$APPROVED" ] || { echo "** หยุด ** $IMG ไม่ใช่ image ของ release นี้ ($GOT)"; exit 1; }
TESTURL=$(grep -m1 "^DATABASE_URL=" "$ENVF" | cut -d= -f2- | sed "s#/course_advisor\$#/course_advisor_test#")
case "$TESTURL" in *course_advisor_test) ;; *) echo "!! สร้าง URL ฐานทดสอบไม่ได้"; exit 2 ;; esac
mkdir -p $R/out && chmod 777 $R/out
exec docker run --rm --network course-advisor-system_default \
  --env-file "$ENVF" -e DATABASE_URL="$TESTURL" -e PYTHONUNBUFFERED=1 -e PYTHONPATH=/app/backend:/app \
  -v $R/eval:/app/eval -v $R/out:/out \
  -w /app/backend "$IMG" "$@"
