#!/bin/bash
# สร้าง image ของ release รอบ 17 — ซ้อนเฉพาะไฟล์ของงานรอบ 17 บนโค้ดของ image ที่รัน production
#
# วิธีเดียวกับรอบ 15 (ดู release-round15/build.sh และ memory เรื่อง release image):
# ฐานคือโค้ดใน image ที่รันอยู่จริง ไม่ใช่ working tree ทั้งก้อน เพื่อไม่ให้งานของสายอื่น
# ที่ยังไม่เคย deploy (ฟีเจอร์คิวตรวจไฟล์ crawl_review ฯลฯ) ติดขึ้นไปด้วย
set -euo pipefail
R=/home/ubuntu/release-round17
SRC=${SRC:-/home/ubuntu/round15}          # ต้นทางโค้ดรอบ 17 (โฟลเดอร์ที่ใช้ทดสอบ)
BASE_IMG=${BASE_IMG:-course-advisor-system-backend:adm-round15}
BASE_ID=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
TAG=${TAG:-course-advisor-system-backend:items-round17}
FILES="
backend/app/services/answer_evidence.py
backend/app/services/answer_claims.py
backend/app/services/chat.py
backend/tests/test_source_items.py
"
mkdir -p "$R/raw"

echo "== 1. ยืนยันว่าฐานคือ image ที่รัน production อยู่จริง =="
GOT=$(docker image inspect "$BASE_IMG" --format "{{.Id}}")
RUNNING=$(docker inspect course-advisor-system-backend-1 --format "{{.Image}}")
echo "  tag ฐาน      $BASE_IMG = $GOT"
echo "  image ที่รันอยู่            = $RUNNING"
echo "  image ที่คาดไว้ (production) = $BASE_ID"
[ "$GOT" = "$BASE_ID" ] || { echo "** หยุด ** tag ฐานไม่ชี้ image ของ production"; exit 1; }
[ "$RUNNING" = "$BASE_ID" ] || { echo "** หยุด ** รุ่นที่รันอยู่ไม่ใช่ $BASE_ID"; exit 1; }

echo "== 2. เตรียม build context จากโค้ดในอิมเมจฐาน =="
rm -rf "$R/ctx" && mkdir -p "$R/ctx"
docker run --rm --entrypoint sh "$BASE_IMG" -lc 'cd /app && tar cf - --exclude=__pycache__ backend llm' | tar xf - -C "$R/ctx"
echo "  ฐาน $(find "$R/ctx" -type f | wc -l) ไฟล์"

echo "== 3. ซ้อนเฉพาะไฟล์ของรอบ 17 (แปลง CRLF เป็น LF ก่อน) =="
for f in $FILES; do
  [ -f "$SRC/$f" ] || { echo "** หยุด ** ไม่พบ $SRC/$f"; exit 1; }
  sed 's/\r$//' "$SRC/$f" > "$R/ctx/$f"
  echo "  $f  md5=$(md5sum "$R/ctx/$f" | cut -d' ' -f1)"
done

echo "== 4. build =="
cd "$R/ctx"
docker build -f backend/Dockerfile -t "$TAG" . > "$R/raw/01-build.log" 2>&1
NEW_ID=$(docker image inspect "$TAG" --format "{{.Id}}")
echo "  image_id ใหม่ = $NEW_ID"

echo "== 5. ไฟล์ที่ต่างจาก image ของ production (ต้องมีเฉพาะสี่ไฟล์ข้างบน) =="
docker run --rm --entrypoint sh "$BASE_IMG" -lc 'cd /app && find backend llm -type f -not -path "*__pycache__*" | sort | xargs md5sum' > "$R/raw/md5-base.txt"
docker run --rm --entrypoint sh "$TAG" -lc 'cd /app && find backend llm -type f -not -path "*__pycache__*" | sort | xargs md5sum' > "$R/raw/md5-new.txt"
# diff คืนสถานะ 1 เมื่อไฟล์ต่างกัน ซึ่งเป็นกรณีปกติที่นี่ — ต้องกันไม่ให้ pipefail หยุดสคริปต์
{ diff "$R/raw/md5-base.txt" "$R/raw/md5-new.txt" || true; }   | grep "^[<>]" | awk '{print $3}' | sort -u > "$R/raw/changed-files.txt"
sed 's/^/  /' "$R/raw/changed-files.txt"
COUNT=$(wc -l < "$R/raw/changed-files.txt")
WANT=$(echo $FILES | wc -w)
echo "  รวม $COUNT ไฟล์ (ต้องเป็น $WANT)"
[ "$COUNT" -eq "$WANT" ] || { echo "** หยุด ** จำนวนไฟล์ที่ต่างไม่ตรงกับงานที่รายงาน"; exit 1; }
for f in $FILES; do
  grep -qx "$f" "$R/raw/changed-files.txt" || { echo "** หยุด ** $f ไม่อยู่ในรายการที่ต่าง"; exit 1; }
done
echo "  ตรงกับงานที่รายงาน ผ่าน"
echo "$NEW_ID" > "$R/IMAGE_ID"
