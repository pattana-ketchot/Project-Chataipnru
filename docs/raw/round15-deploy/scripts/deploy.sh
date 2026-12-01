#!/bin/bash
# ขึ้นระบบจริง: เปลี่ยนเฉพาะ backend เป็น image adm-round15
# ไม่แตะ frontend, webapi, caddy, postgres, ollama และไม่แตะ .env หรือคีย์
#
# สองจุดที่แก้เมื่อ 15 ต.ค. 2569 ตามที่เจ้าของโครงการสั่งก่อนอนุมัติ deploy
#   1. เดิมใช้ `set -e` กับคำสั่งที่ต่อ `| sed` — สถานะของ pipeline คือสถานะของ sed
#      ถ้า docker compose ล้ม สคริปต์จะเดินต่อเหมือนไม่มีอะไรเกิดขึ้น · เปลี่ยนเป็น
#      `set -euo pipefail` และเขียนผลลง log แล้วค่อยจัดย่อหน้าแสดง ไม่ต่อ pipe กับคำสั่งหลัก
#   2. เดิมพิมพ์ผล dry-run ให้คนอ่านเอง ไม่ได้ตรวจ · ตอนนี้ตรวจว่าแตะเฉพาะ
#      course-advisor-system-backend-1 และไม่เอ่ยถึงบริการอื่นเลย ถ้าไม่ผ่านให้หยุด
set -euo pipefail
R=/home/ubuntu/release-round15
LOGDIR=$R/raw
mkdir -p "$LOGDIR"
NEW=course-advisor-system-backend:adm-round15
APPROVED=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
# รุ่นที่รันอยู่ก่อน release นี้ — ต้องตรงกับที่ rollback.sh จะย้อนกลับไป
CURRENT=sha256:b201441a4a5150db3ab8b7e6ba862abf9e9331648c9bc781c1d6a5d914058542
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml -f /home/ubuntu/release-fix-8c3cfbe/compose.pin-backend-fix-8c3cfbe.yml"
PIN="-f $R/compose.pin-backend-adm-round15.yml"
BACKEND=course-advisor-system-backend-1
OTHER_SERVICES="frontend webapi caddy postgres ollama db-viewer"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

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
RUNNING=$(docker inspect $BACKEND --format "{{.Image}}")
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
F=~/backups/prod_pre_adm-round15_$STAMP.dump
# ไม่ต่อ pipe กับคำสั่งสำรอง เพื่อให้สถานะล้มของ pg_dump ส่งถึงสคริปต์ตรง ๆ
docker exec course-advisor-system-postgres-1 sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
SIZE=$(stat -c %s "$F")
echo "  ไฟล์สำรอง $F"
echo "  ขนาด $SIZE ไบต์"
# ไฟล์ว่างหรือเล็กผิดปกติ = สำรองไม่สำเร็จ แม้คำสั่งจะคืนสถานะ 0
if [ "$SIZE" -lt 1000000 ]; then
  echo "** หยุด ** ไฟล์สำรองเล็กผิดปกติ (< 1 MB) — อย่าขึ้นระบบจนกว่าจะสำรองได้จริง"
  exit 1
fi
echo "  สำรองผ่าน"

echo "== 4. พิสูจน์ว่าแตะเฉพาะ backend (dry-run) =="
cd ~/course-advisor-system
DRY=$LOGDIR/dryrun-$STAMP.log
if ! docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps --dry-run backend > "$DRY" 2>&1; then
  echo "** หยุด ** dry-run ล้ม — ดู $DRY"
  sed 's/^/  /' "$DRY"
  exit 1
fi
sed 's/^/  /' "$DRY"
# คอนเทนเนอร์ทุกตัวที่ dry-run เอ่ยถึงต้องเป็น backend ตัวเดียว
#
# compose เปลี่ยนชื่อคอนเทนเนอร์เดิมเป็น "<hex>_<ชื่อเดิม>" ระหว่างสร้างใหม่ — ซ้อม dry-run จริง
# เมื่อ 15 ต.ค. 2569 ได้ 5a121edef00b_course-advisor-system-backend-1 ชื่อแบบนี้ยังเป็น backend
# ตัวเดิม ไม่ใช่บริการอื่น ถ้าไม่ยอมรับคำนำหน้านี้ ด่านตรวจจะหยุด deploy โดยไม่มีเหตุจริง
TOUCHED=$(grep -oE "Container [A-Za-z0-9_.-]+" "$DRY" | awk '{print $2}' | sort -u || true)
STRAY=$(printf '%s\n' "$TOUCHED" | grep -vE "^([0-9a-f]+_)?$BACKEND\$" | grep -v "^\$" || true)
if [ -z "$TOUCHED" ]; then
  echo "** หยุด ** dry-run ไม่ได้บอกว่าจะแตะคอนเทนเนอร์ใดเลย — ตรวจชุดไฟล์ compose ก่อน"
  exit 1
fi
if [ -n "$STRAY" ]; then
  echo "** หยุด ** dry-run จะแตะคอนเทนเนอร์อื่นด้วย:"
  printf '    %s\n' "$STRAY"
  exit 1
fi
# กันอีกชั้น: ห้ามมีชื่อบริการอื่นปรากฏในผล dry-run เลย
for svc in $OTHER_SERVICES; do
  if grep -qE "(^|[^a-z-])$svc([^a-z-]|\$)" "$DRY"; then
    echo "** หยุด ** ผล dry-run เอ่ยถึงบริการ $svc ซึ่งไม่ควรถูกแตะ — ดู $DRY"
    exit 1
  fi
done
echo "  dry-run แตะเฉพาะ $BACKEND ผ่าน"

echo "== 5. ขึ้นจริง =="
UP=$LOGDIR/up-$STAMP.log
if ! docker compose -p course-advisor-system $BASE $PIN up -d --no-build --no-deps backend > "$UP" 2>&1; then
  echo "** ไม่ผ่าน ** คำสั่งขึ้นระบบล้ม — ให้ย้อนกลับด้วย $R/rollback.sh"
  sed 's/^/  /' "$UP"
  exit 1
fi
sed 's/^/  /' "$UP"

echo "== 6. image ที่รันอยู่หลังขึ้น =="
sleep 4
docker inspect $BACKEND --format "  {{.Config.Image}} | {{.Image}}"
GOT2=$(docker inspect $BACKEND --format "{{.Image}}")
if [ "$GOT2" != "$APPROVED" ]; then
  echo "** ไม่ผ่าน ** รุ่นที่รันอยู่ไม่ใช่รุ่นที่อนุมัติ — ให้ย้อนกลับด้วย $R/rollback.sh"
  exit 1
fi
echo "  ตรงกับที่อนุมัติ ผ่าน"
echo "เสร็จ — ขั้นต่อไปรัน $R/verify.sh แล้วตามด้วย $R/verify_subjects.sh"
