#!/bin/bash
# ขึ้นระบบจริง: เปลี่ยนเฉพาะ backend เป็น image adm-round15
# ไม่แตะ frontend, webapi, caddy, postgres, ollama และไม่แตะ .env หรือคีย์
#
# ยังไม่ได้รับอนุมัติให้รัน — สคริปต์นี้มีไว้ให้ตรวจก่อนอนุมัติ
set -e
R=/home/ubuntu/release-round15
NEW=course-advisor-system-backend:adm-round15
APPROVED=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
# รุ่นที่รันอยู่ก่อน release นี้ — ต้องตรงกับที่ rollback.sh จะย้อนกลับไป
CURRENT=sha256:b201441a4a5150db3ab8b7e6ba862abf9e9331648c9bc781c1d6a5d914058542
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml -f /home/ubuntu/release-fix-8c3cfbe/compose.pin-backend-fix-8c3cfbe.yml"
PIN="-f $R/compose.pin-backend-adm-round15.yml"

echo "== 1. ยืนยัน image ที่จะขึ้น =="
# ตรึงด้วย image_id ที่อนุมัติ ไม่ใช่เชื่อ tag เพียงอย่างเดียว — tag ชี้ไป image ใหม่ได้
# ถ้ามีใคร build ทับ · ถ้าไม่ตรงให้หยุดทันที ไม่ขึ้นระบบ
GOT=$(docker image inspect $NEW --format "{{.Id}}")
echo "  tag $NEW"
echo "  image_id ที่พบ    = $GOT"
echo "  image_id ที่อนุมัติ = $APPROVED"
if [ "$GOT" != "$APPROVED" ]; then
  echo "** หยุด ** image_id ไม่ตรงกับที่อนุมัติ — อย่าขึ้นระบบ ให้ตรวจว่ามีการ build ทับหรือไม่"
  exit 1
fi
echo "  ตรงกัน ผ่าน"

echo "== 2. ยืนยันว่ารุ่นที่รันอยู่คือรุ่นที่แผนย้อนกลับเขียนไว้ =="
# ถ้าไม่ตรง แปลว่ามีการเปลี่ยน backend ระหว่างเตรียม release นี้ แผนย้อนกลับจะพาไปผิดรุ่น
RUNNING=$(docker inspect course-advisor-system-backend-1 --format "{{.Image}}")
echo "  image ที่รันอยู่ = $RUNNING"
echo "  ที่แผนเขียนไว้  = $CURRENT"
if [ "$RUNNING" != "$CURRENT" ]; then
  echo "** หยุด ** รุ่นที่รันอยู่ไม่ตรงกับแผนย้อนกลับ — ให้แก้แผนก่อน แล้วจึงขึ้นระบบ"
  exit 1
fi
docker tag "$RUNNING" course-advisor-system-backend:rollback-before-adm-round15
echo "  ตั้ง tag rollback-before-adm-round15 = $RUNNING"

echo "== 3. สำรองฐานข้อมูล =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/prod_pre_adm-round15_$STAMP.dump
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
GOT2=$(docker inspect course-advisor-system-backend-1 --format "{{.Image}}")
if [ "$GOT2" != "$APPROVED" ]; then
  echo "** ไม่ผ่าน ** รุ่นที่รันอยู่ไม่ใช่รุ่นที่อนุมัติ — ให้ย้อนกลับด้วย $R/rollback.sh"
  exit 1
fi
echo "เสร็จ — ขั้นต่อไปรัน $R/verify.sh แล้วตามด้วย $R/verify_subjects.sh"
