#!/bin/bash
# ย้อนกลับไป image เดิม (fast-05862ed) ด้วยชุด compose เดิม 5 ไฟล์ ไม่ต่อ pin ใหม่
set -e
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml"
cd ~/course-advisor-system
echo "== ย้อนกลับ =="
docker compose -p course-advisor-system $BASE up -d --no-build --no-deps backend 2>&1 | sed 's/^/  /'
sleep 4
docker inspect course-advisor-system-backend-1 --format "  image ที่รันอยู่: {{.Config.Image}} | {{.Image}}"
echo "== ตรวจว่า API ตอบได้ =="
curl -s -o /dev/null -w "  /api/health -> HTTP %{http_code} ใน %{time_total}s\n" https://stpnru-advisor.duckdns.org/api/health || true
