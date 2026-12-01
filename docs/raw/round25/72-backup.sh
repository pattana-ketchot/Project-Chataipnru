#!/bin/bash
# สำรองเว็บ static ที่ให้บริการอยู่ ก่อนขึ้นรุ่นใหม่ — และ **ตรวจไฟล์สำรองว่าใช้ได้จริง**
#
# Caddy เสิร์ฟจาก /home/ubuntu/course-advisor-system/web ที่ bind เข้าคอนเทนเนอร์
# เป็น /srv/web แบบอ่านอย่างเดียว การสำรองจึงทำที่โฮสต์ ไม่ต้องแตะคอนเทนเนอร์
#
# "ตรวจไฟล์สำรอง" หมายถึงเทียบ md5 ของทุกไฟล์ในสำรองกับของจริงทีละไฟล์
# ไม่ใช่แค่ดูว่าโฟลเดอร์ถูกสร้างขึ้นมา — สำรองที่คัดลอกไม่ครบจะย้อนกลับไม่ได้
set -euo pipefail
WEB=/home/ubuntu/course-advisor-system/web
BAK=/home/ubuntu/web-backup-2569-10-15

[ -d "$WEB" ] || { echo "** ล้ม ** ไม่พบ $WEB"; exit 1; }
[ -e "$BAK" ] && { echo "** ล้ม ** มี $BAK อยู่แล้ว — ตั้งชื่อใหม่ก่อน"; exit 1; }

echo "== 1. คัดลอกทั้งโฟลเดอร์ =="
cp -a "$WEB" "$BAK"
tar -czf "$BAK.tar.gz" -C "$(dirname "$WEB")" "$(basename "$WEB")"

echo "== 2. ตรวจว่าสำรองครบทุกไฟล์และตรงกันทุกไบต์ =="
LIVE_N=$(find "$WEB" -type f | wc -l)
BAK_N=$(find "$BAK" -type f | wc -l)
[ "$LIVE_N" = "$BAK_N" ] || { echo "** ล้ม ** จำนวนไฟล์ไม่เท่ากัน (จริง $LIVE_N / สำรอง $BAK_N)"; exit 1; }

FAIL=0
while read -r f; do
  rel=${f#"$WEB/"}
  a=$(md5sum "$f" | cut -d" " -f1)
  b=$(md5sum "$BAK/$rel" 2>/dev/null | cut -d" " -f1 || true)
  if [ "$a" != "$b" ]; then echo "   ต่าง: $rel"; FAIL=1; fi
done < <(find "$WEB" -type f)
[ "$FAIL" = 0 ] || { echo "** ล้ม ** ไฟล์สำรองไม่ตรงกับของจริง"; exit 1; }
echo "   ตรงกันครบ $LIVE_N ไฟล์"

echo "== 3. ตรวจว่าไฟล์บีบอัดเปิดได้และมีไฟล์ครบ =="
TAR_N=$(tar -tzf "$BAK.tar.gz" | grep -vc "/$")
[ "$TAR_N" = "$LIVE_N" ] || { echo "** ล้ม ** ใน tar มี $TAR_N ไฟล์ ไม่เท่ากับ $LIVE_N"; exit 1; }

echo
echo "สำรองไว้ที่ $BAK และ $BAK.tar.gz — ตรวจครบแล้ว"
echo "--- md5 ของรุ่นที่ให้บริการอยู่ (ก่อนขึ้นรุ่นใหม่) ---"
md5sum "$BAK/index.html" "$BAK"/assets/index-*.js "$BAK"/assets/index-*.css
