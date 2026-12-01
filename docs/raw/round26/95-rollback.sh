#!/bin/bash
# ย้อนเว็บกลับรุ่นรอบ 25 (ก่อนงานระยะอีเมล + ช่องตำแหน่งเสริม)
#
# คืน index.html ของรอบ 25 ซึ่งชี้ js ชุดเดิมที่ยังอยู่ครบ
# สลับด้วยไฟล์ชั่วคราว + rename เหมือนตอนขึ้น และตรวจสิ่งที่เสิร์ฟจริงก่อนจบ
set -euo pipefail
WEB=/home/ubuntu/course-advisor-system/web
BAK=/home/ubuntu/web-backup-2569-10-15-r26
SITE=https://stpnru-advisor.duckdns.org
OLD_JS=index-3zGc5QkB.js
CSS=index-CmT3E8tu.css
OLD_HTML_MD5=0b52eec66380b96ae4bc12c9be13745f
OLD_JS_MD5=1fd8282873781d95b013565cf561f5c4

md5of() { md5sum "$1" | cut -d" " -f1; }
must() {
  if [ "$1" = "$2" ]; then echo "   ผ่าน  $3"
  else echo "** ล้ม ** $3 — ได้ $1 ต้องเป็น $2"; exit 1; fi
}

[ -d "$BAK" ] || { echo "** ล้ม ** ไม่พบโฟลเดอร์สำรอง $BAK"; exit 1; }
must "$(md5of "$BAK/index.html")" "$OLD_HTML_MD5" "index.html ในสำรองเป็นรุ่นรอบ 25 จริง"

echo "== 1. คืน js และ css ของรอบ 25 =="
install -m 644 "$BAK/assets/$OLD_JS" "$WEB/assets/$OLD_JS"
install -m 644 "$BAK/assets/$CSS"    "$WEB/assets/$CSS"
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js รอบ 25 บนเซิร์ฟเวอร์"

echo "== 2. สลับ index.html กลับแบบ atomic =="
TMP="$WEB/.index.html.rollback26.$$"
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

echo
echo "ย้อนกลับรุ่นรอบ 25 เรียบร้อย — ไม่ได้ลบไฟล์ของรอบ 26"
