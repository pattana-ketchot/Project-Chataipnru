#!/bin/bash
# ย้อนกลับ release รอบ 15 -> กลับไปรุ่นที่รันอยู่ก่อนหน้า (fix-8c3cfbe)
#   sha256:b201441a4a5150db3ab8b7e6ba862abf9e9331648c9bc781c1d6a5d914058542
#
# ทำไมไม่ใช้ ~/release-fix-8c3cfbe/rollback.sh เป็นทางย้อนหลักของ release นี้
# ------------------------------------------------------------------------
# ตัวนั้นย้อนไป fast-05862ed ซึ่งเก่ากว่ารุ่นที่รันอยู่จริงหนึ่งรุ่น (ขาดการแก้ 503
# ตอนย้ายโมเดล และการกันคีย์หลุดใน repr) การใช้ตัวนั้นย้อน release นี้คือการถอยสองรุ่น
# โดยไม่ได้ตั้งใจ — ผู้ใช้จะเจอข้อบกพร่องที่แก้ไปแล้วกลับมา
#
# ตัวนี้จึงกลับไปที่รุ่นปัจจุบันตรง ๆ และยืนยันด้วย image_id ไม่ใช่เชื่อ tag
set -e
TARGET_ID=sha256:b201441a4a5150db3ab8b7e6ba862abf9e9331648c9bc781c1d6a5d914058542
TARGET_TAG=course-advisor-system-backend:fix-8c3cfbe
D=https://stpnru-advisor.duckdns.org
# ชุด compose เดิมของ production ลงท้ายด้วย pin ของ fix-8c3cfbe และ **ไม่ต่อ pin ของรอบ 14**
BASE="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f /home/ubuntu/release-fast-05862ed/compose.pin-backend-fast-05862ed.yml -f /home/ubuntu/release-fix-8c3cfbe/compose.pin-backend-fix-8c3cfbe.yml"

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
RUNNING=$(docker inspect course-advisor-system-backend-1 --format "{{.Image}}")
docker inspect course-advisor-system-backend-1 --format "  {{.Config.Image}} | {{.Image}}"
if [ "$RUNNING" != "$TARGET_ID" ]; then
  echo "** ไม่ผ่าน ** ย้อนกลับแล้วแต่ image ที่รันอยู่ไม่ใช่รุ่นเป้าหมาย — ตรวจชุดไฟล์ compose"
  exit 1
fi
echo "  ตรงกับรุ่นเป้าหมาย ผ่าน"

echo "== 4. ยืนยันว่าบริการตอบได้จริงหลังย้อนกลับ =="
curl -s -o /dev/null -w "  /api/health -> HTTP %{http_code} ใน %{time_total}s\n" $D/api/health || true
OUT=$(curl -s -m 90 -H 'content-type: application/json' \
  --data-binary '{"messages":[{"role":"user","content":"หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"}]}' \
  "$D/api/chat" || echo "คำขอล้ม")
echo "  คำตอบ: $(echo "$OUT" | head -c 120 | tr '\n' ' ')"
case "$OUT" in
  *130*) echo "  ตอบคำถามจากฐานได้ถูกต้อง ผ่าน" ;;
  *) echo "** ไม่ผ่าน ** ย้อนกลับแล้วแต่คำตอบไม่ถูกต้อง — ให้ตรวจ log ของ backend ทันที"; exit 1 ;;
esac
echo "ย้อนกลับเสร็จ — รุ่นที่รันอยู่คือ fix-8c3cfbe ($TARGET_ID)"
