#!/bin/bash
# ขึ้นระบบจริง: เปลี่ยนเฉพาะ backend เป็น image items-round17 (งานรอบ 17 เท่านั้น)
# ไม่แตะ frontend, webapi, caddy, postgres, ollama และไม่แตะ .env หรือคีย์
#
# ยังไม่ได้รับอนุมัติให้รัน — มีไว้ให้ตรวจก่อนอนุมัติ
# ด่านตรวจเหมือนรอบ 15 (set -euo pipefail · ตรวจ dry-run ว่าแตะเฉพาะ backend · ตรวจไฟล์สำรอง)
set -euo pipefail
R=/home/ubuntu/release-round17
LOGDIR=$R/raw
mkdir -p "$LOGDIR"
NEW=course-advisor-system-backend:items-round17
APPROVED=$(cat $R/IMAGE_ID)
# รุ่นที่รันอยู่ก่อน release นี้ = ปลายทางของการย้อนกลับ (release รอบ 15)
CURRENT=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml -f /home/ubuntu/release-fix-8c3cfbe/compose.pin-backend-fix-8c3cfbe.yml -f /home/ubuntu/release-round15/compose.pin-backend-adm-round15.yml"
PIN="-f $R/compose.pin-backend-items-round17.yml"
BACKEND=course-advisor-system-backend-1
OTHER_SERVICES="frontend webapi caddy postgres ollama db-viewer"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

echo "== 1. ยืนยัน image ที่จะขึ้น =="
GOT=$(docker image inspect $NEW --format "{{.Id}}")
echo "  tag $NEW"
echo "  image_id ที่พบ    = $GOT"
echo "  image_id ที่อนุมัติ = $APPROVED"
[ "$GOT" = "$APPROVED" ] || { echo "** หยุด ** image_id ไม่ตรงกับที่อนุมัติ"; exit 1; }
echo "  ตรงกัน ผ่าน"

echo "== 2. ยืนยันว่ารุ่นที่รันอยู่คือรุ่นที่แผนย้อนกลับเขียนไว้ =="
RUNNING=$(docker inspect $BACKEND --format "{{.Image}}")
echo "  image ที่รันอยู่ = $RUNNING"
echo "  ที่แผนเขียนไว้  = $CURRENT"
[ "$RUNNING" = "$CURRENT" ] || { echo "** หยุด ** รุ่นที่รันอยู่ไม่ตรงกับแผนย้อนกลับ"; exit 1; }
docker tag "$RUNNING" course-advisor-system-backend:rollback-before-items-round17
echo "  ตั้ง tag rollback-before-items-round17 = $RUNNING"

echo "== 3. สำรองฐานข้อมูล =="
mkdir -p ~/backups
F=~/backups/prod_pre_items-round17_$STAMP.dump
docker exec course-advisor-system-postgres-1 sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
SIZE=$(stat -c %s "$F")
echo "  ไฟล์สำรอง $F ($SIZE ไบต์)"
[ "$SIZE" -ge 1000000 ] || { echo "** หยุด ** ไฟล์สำรองเล็กผิดปกติ"; exit 1; }

echo "== 4. พิสูจน์ว่าแตะเฉพาะ backend (dry-run) =="
cd ~/course-advisor-system
DRY=$LOGDIR/dryrun-$STAMP.log
if ! docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps --dry-run backend > "$DRY" 2>&1; then
  echo "** หยุด ** dry-run ล้ม"; sed 's/^/  /' "$DRY"; exit 1
fi
sed 's/^/  /' "$DRY"
TOUCHED=$(grep -oE "Container [A-Za-z0-9_.-]+" "$DRY" | awk '{print $2}' | sort -u || true)
# compose เปลี่ยนชื่อคอนเทนเนอร์เดิมเป็น "<hex>_<ชื่อเดิม>" ระหว่างสร้างใหม่ — ยังเป็นตัวเดิม
STRAY=$(printf '%s
' "$TOUCHED" | grep -vE "^([0-9a-f]+_)?$BACKEND\$" | grep -v "^\$" || true)
[ -n "$TOUCHED" ] || { echo "** หยุด ** dry-run ไม่ได้บอกว่าจะแตะคอนเทนเนอร์ใด"; exit 1; }
[ -z "$STRAY" ] || { echo "** หยุด ** dry-run จะแตะคอนเทนเนอร์อื่น: $STRAY"; exit 1; }
for svc in $OTHER_SERVICES; do
  if grep -qE "(^|[^a-z-])$svc([^a-z-]|\$)" "$DRY"; then
    echo "** หยุด ** ผล dry-run เอ่ยถึงบริการ $svc"; exit 1
  fi
done
echo "  dry-run แตะเฉพาะ $BACKEND ผ่าน"

echo "== 5. ขึ้นจริง =="
UP=$LOGDIR/up-$STAMP.log
if ! docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps backend > "$UP" 2>&1; then
  echo "** ไม่ผ่าน ** คำสั่งขึ้นระบบล้ม — ให้ย้อนกลับด้วย $R/rollback.sh"; sed 's/^/  /' "$UP"; exit 1
fi
sed 's/^/  /' "$UP"

echo "== 6. image ที่รันอยู่หลังขึ้น =="
sleep 4
docker inspect $BACKEND --format "  {{.Config.Image}} | {{.Image}}"
GOT2=$(docker inspect $BACKEND --format "{{.Image}}")
[ "$GOT2" = "$APPROVED" ] || { echo "** ไม่ผ่าน ** รุ่นที่รันอยู่ไม่ใช่รุ่นที่อนุมัติ — ย้อนกลับด้วย $R/rollback.sh"; exit 1; }
echo "  ตรงกับที่อนุมัติ ผ่าน"
echo "เสร็จ — ขั้นต่อไปรัน $R/verify.sh · $R/verify_subjects.sh · $R/verify_round17.sh"
