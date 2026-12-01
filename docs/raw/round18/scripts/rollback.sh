#!/bin/bash
# ย้อนกลับ release รอบ 17 -> กลับไปรุ่นที่รันอยู่ก่อนหน้า = release รอบ 15
#   sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00 (tag adm-round15)
#
# **ไม่ใช้สคริปต์ย้อนกลับรุ่นเก่า** ที่ชี้ b201441a (fix-8c3cfbe) หรือ fast-05862ed
# เพราะทั้งสองเก่ากว่ารุ่นที่รันอยู่จริง — การใช้ตัวเหล่านั้นคือการถอยหลายรุ่นโดยไม่ตั้งใจ
set -euo pipefail
TARGET_ID=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
TARGET_TAG=course-advisor-system-backend:adm-round15
D=https://stpnru-advisor.duckdns.org
BACKEND=course-advisor-system-backend-1
# ชุด compose ของ production ลงท้ายด้วย pin ของรอบ 15 และ **ไม่ต่อ pin ของรอบ 17**
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml -f /home/ubuntu/release-fix-8c3cfbe/compose.pin-backend-fix-8c3cfbe.yml -f /home/ubuntu/release-round15/compose.pin-backend-adm-round15.yml"

echo "== 1. ยืนยันว่า tag ปลายทางยังชี้ image_id เดิม =="
GOT=$(docker image inspect $TARGET_TAG --format "{{.Id}}" 2>/dev/null || echo "ไม่พบ")
echo "  $TARGET_TAG = $GOT"
echo "  ที่ต้องการ    = $TARGET_ID"
if [ "$GOT" != "$TARGET_ID" ]; then
  echo "** หยุด ** tag ไม่ชี้ image_id ที่ต้องการ (ถูก build ทับหรือถูกลบ)"
  echo "   ถ้า image_id ยังอยู่ในเครื่อง ให้ตั้ง tag กลับก่อน:  docker tag $TARGET_ID $TARGET_TAG"
  docker images course-advisor-system-backend --format "   มีอยู่: {{.Tag}} {{.ID}}" | head -10
  exit 1
fi

echo "== 2. ย้อนกลับ (เปลี่ยนเฉพาะ backend ไม่ build ใหม่) =="
cd ~/course-advisor-system
docker compose -p course-advisor-system $BASE up -d --no-build --no-deps backend 2>&1 | sed 's/^/  /'
sleep 4

echo "== 3. ยืนยัน image ที่รันอยู่ =="
RUNNING=$(docker inspect $BACKEND --format "{{.Image}}")
docker inspect $BACKEND --format "  {{.Config.Image}} | {{.Image}}"
[ "$RUNNING" = "$TARGET_ID" ] || { echo "** ไม่ผ่าน ** image ที่รันอยู่ไม่ใช่รุ่นเป้าหมาย"; exit 1; }
echo "  ตรงกับรุ่นเป้าหมาย ผ่าน"

echo "== 4. ยืนยันว่าบริการตอบได้จริงหลังย้อนกลับ =="
curl -s -o /dev/null -w "  /api/health -> HTTP %{http_code} ใน %{time_total}s
" $D/api/health || true
OUT=$(curl -s -m 90 -H 'content-type: application/json'   --data-binary '{"messages":[{"role":"user","content":"หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"}]}'   "$D/api/chat" || echo "คำขอล้ม")
echo "  คำตอบ: $(echo "$OUT" | head -c 120 | tr '
' ' ')"
case "$OUT" in
  *130*) echo "  ตอบคำถามจากฐานได้ถูกต้อง ผ่าน" ;;
  *) echo "** ไม่ผ่าน ** ย้อนกลับแล้วแต่คำตอบไม่ถูกต้อง — ตรวจ log ของ backend ทันที"; exit 1 ;;
esac
echo "ย้อนกลับเสร็จ — รุ่นที่รันอยู่คือ adm-round15 ($TARGET_ID)"
