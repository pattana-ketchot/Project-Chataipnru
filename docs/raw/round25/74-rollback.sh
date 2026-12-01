#!/bin/bash
# ย้อนเว็บ static กลับรุ่นก่อนรอบ 25
#
# ย้อนด้วยการคืน index.html เดิม ซึ่งชี้ไปที่ assets ชุดเดิมที่ยังอยู่ครบ
# ผู้ใช้จึงกลับไปได้ภายในคำขอถัดไป ไม่ต้องรอ cache หมดอายุ (index.html เป็น no-cache)
# สลับด้วยไฟล์ชั่วคราว + rename เหมือนตอนขึ้น เพื่อไม่ให้มีช่วงที่ไฟล์เขียนไม่ครบ
#
# ไฟล์ของรุ่นใหม่ยังอยู่ในโฟลเดอร์ ไม่มีใครเรียกเพราะไม่มี index.html ชี้ถึง
set -euo pipefail
WEB=/home/ubuntu/course-advisor-system/web
BAK=/home/ubuntu/web-backup-2569-10-15
SITE=https://stpnru-advisor.duckdns.org
OLD_JS=index-BJ4iLcmO.js
OLD_CSS=index-BHkpgChU.css
OLD_HTML_MD5=bcb353876555ab3dd767becf436c9335
OLD_JS_MD5=9060bc4eb1352ed7aca8f6db16ce970a
OLD_CSS_MD5=2f41847c372537891cf79bf2fe721106

md5of() { md5sum "$1" | cut -d" " -f1; }
must() {
  if [ "$1" = "$2" ]; then echo "   ผ่าน  $3"
  else echo "** ล้ม ** $3 — ได้ $1 ต้องเป็น $2"; exit 1; fi
}

[ -d "$BAK" ] || { echo "** ล้ม ** ไม่พบโฟลเดอร์สำรอง $BAK"; exit 1; }
must "$(md5of "$BAK/index.html")" "$OLD_HTML_MD5" "index.html ในสำรองเป็นรุ่นเดิมจริง"

echo "== 1. คืน assets เดิม (เผื่อถูกแก้) =="
install -m 644 "$BAK/assets/$OLD_JS"  "$WEB/assets/$OLD_JS"
install -m 644 "$BAK/assets/$OLD_CSS" "$WEB/assets/$OLD_CSS"
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js เดิมบนเซิร์ฟเวอร์"
must "$(md5of "$WEB/assets/$OLD_CSS")" "$OLD_CSS_MD5" "css เดิมบนเซิร์ฟเวอร์"

echo "== 2. สลับ index.html กลับแบบ atomic =="
TMP="$WEB/.index.html.rollback.$$"
install -m 644 "$BAK/index.html" "$TMP"
must "$(md5of "$TMP")" "$OLD_HTML_MD5" "ไฟล์ชั่วคราวก่อน rename"
sync
mv -f "$TMP" "$WEB/index.html"
must "$(md5of "$WEB/index.html")" "$OLD_HTML_MD5" "index.html หลัง rename"

echo "== 3. ตรวจสิ่งที่ผู้ใช้ได้รับจริง =="
code=$(curl -s -o /tmp/rb.$$ -w "%{http_code}" "$SITE/")
must "$code" "200" "HTTP ของหน้าแรก"
must "$(md5of /tmp/rb.$$)" "$OLD_HTML_MD5" "เนื้อหาหน้าแรกที่เสิร์ฟ"
grep -q "$OLD_JS" /tmp/rb.$$ || { echo "** ล้ม ** หน้าแรกไม่ได้ชี้ $OLD_JS"; exit 1; }
rm -f /tmp/rb.$$
code=$(curl -s -o /dev/null -w "%{http_code}" "$SITE/assets/$OLD_JS")
must "$code" "200" "HTTP ของ /assets/$OLD_JS"

echo
echo "ย้อนกลับรุ่นเดิมเรียบร้อย — ไม่ได้ลบไฟล์ของรุ่นใหม่"
