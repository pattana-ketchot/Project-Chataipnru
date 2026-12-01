#!/bin/bash
# ขึ้นระบบจริง: เปลี่ยนเฉพาะ backend เป็น image fix-8c3cfbe
# ไม่แตะ frontend, webapi, caddy, postgres, ollama และไม่แตะ .env หรือคีย์
set -e
R=/home/ubuntu/release-fix-8c3cfbe
NEW=course-advisor-system-backend:fix-8c3cfbe
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml"
PIN="-f $R/compose.pin-backend-fix-8c3cfbe.yml"

echo "== 1. ยืนยัน image ที่จะขึ้น =="
# ตรึงด้วย image_id ที่อนุมัติ ไม่ใช่เชื่อ tag เพียงอย่างเดียว — tag ชี้ไป image ใหม่ได้
# ถ้ามีใคร build ทับ · ถ้าไม่ตรงให้หยุดทันที ไม่ขึ้นระบบ
APPROVED=sha256:b201441a4a5150db3ab8b7e6ba862abf9e9331648c9bc781c1d6a5d914058542
GOT=$(docker image inspect $NEW --format "{{.Id}}")
echo "  tag $NEW"
echo "  image_id ที่พบ    = $GOT"
echo "  image_id ที่อนุมัติ = $APPROVED"
if [ "$GOT" != "$APPROVED" ]; then
  echo "** หยุด ** image_id ไม่ตรงกับที่อนุมัติ — อย่าขึ้นระบบ ให้ตรวจว่ามีการ build ทับหรือไม่"
  exit 1
fi
echo "  ตรงกัน ผ่าน"

echo "== 2. ตั้ง tag ย้อนกลับจาก container ที่รันอยู่ =="
CUR=$(docker inspect course-advisor-system-backend-1 --format "{{.Image}}")
docker tag "$CUR" course-advisor-system-backend:rollback-before-fix-8c3cfbe
echo "  rollback-before-fix-8c3cfbe = $CUR"

echo "== 3. สำรองฐานข้อมูล =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/prod_pre_fix-8c3cfbe_$STAMP.dump
docker exec course-advisor-system-postgres-1 sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 4. พิสูจน์ว่าแตะเฉพาะ backend (dry-run) =="
cd ~/course-advisor-system
docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps --dry-run backend 2>&1 | sed 's/^/  /'

echo "== 5. ขึ้นจริง =="
docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps backend 2>&1 | sed 's/^/  /'

echo "== 6. image ที่รันอยู่หลังขึ้น =="
sleep 4
docker inspect course-advisor-system-backend-1 --format "  {{.Config.Image}} | {{.Image}}"
echo "เสร็จ — ขั้นต่อไปรัน ~/release-fix-8c3cfbe/verify.sh"
