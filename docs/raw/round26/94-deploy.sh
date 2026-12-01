#!/bin/bash
# ขึ้นรุ่นเว็บ static รอบ 26 — ระยะอีเมลบนการ์ด + ช่องตำแหน่งเสริมของอาจารย์
#
# โครงเดียวกับรอบ 25: สำรองก่อน · เทียบ md5 ทุกจุดแล้วหยุดเองถ้าไม่ตรง ·
# วาง asset ใหม่ก่อน · สลับ index.html ด้วยไฟล์ชั่วคราว + rename (atomic) ·
# ไม่ลบไฟล์เก่า · ไม่ restart คอนเทนเนอร์
#
# รอบนี้ css ไม่เปลี่ยน (ยังเป็น index-CmT3E8tu.css ชุดเดิมบนเซิร์ฟเวอร์)
# จึงไม่มีการเขียนทับไฟล์ css แต่ยังตรวจว่ามันอยู่ครบและถูกต้อง
set -euo pipefail
WEB=/home/ubuntu/course-advisor-system/web
SRC=/home/ubuntu/release-web-round26
BAK=/home/ubuntu/web-backup-2569-10-15-r26
SITE=https://stpnru-advisor.duckdns.org

NEW_JS=index-B071A5UG.js
OLD_JS=index-3zGc5QkB.js
CSS=index-CmT3E8tu.css
OLD_HTML_MD5=0b52eec66380b96ae4bc12c9be13745f
OLD_JS_MD5=1fd8282873781d95b013565cf561f5c4
CSS_MD5=e5a22d4a3373fd061a06431e1b9b661c
NEW_HTML_MD5=f44232014d849ded046419c6efbc0ecd
NEW_JS_MD5=cbe603f0f849527a4f6fbf8ae5031946

md5of() { md5sum "$1" | cut -d" " -f1; }
must() {
  if [ "$1" = "$2" ]; then echo "   ผ่าน  $3"
  else echo "** ล้ม ** $3 — ได้ $1 ต้องเป็น $2"; exit 1; fi
}

echo "== 1. สำรองของที่ให้บริการอยู่ แล้วตรวจไฟล์สำรองทีละไฟล์ =="
[ -e "$BAK" ] && { echo "** ล้ม ** มี $BAK อยู่แล้ว"; exit 1; }
cp -a "$WEB" "$BAK"
tar -czf "$BAK.tar.gz" -C "$(dirname "$WEB")" "$(basename "$WEB")"
LIVE_N=$(find "$WEB" -type f | wc -l); BAK_N=$(find "$BAK" -type f | wc -l)
must "$BAK_N" "$LIVE_N" "จำนวนไฟล์ในสำรองเท่าของจริง ($LIVE_N ไฟล์)"
FAIL=0
while read -r f; do
  rel=${f#"$WEB/"}
  [ "$(md5of "$f")" = "$(md5of "$BAK/$rel")" ] || { echo "   ต่าง: $rel"; FAIL=1; }
done < <(find "$WEB" -type f)
must "$FAIL" "0" "ทุกไฟล์ในสำรองตรงกับของจริงทุกไบต์"

echo "== 2. รุ่นที่ให้บริการอยู่ต้องเป็นรุ่นรอบ 25 =="
must "$(md5of "$WEB/index.html")" "$OLD_HTML_MD5" "index.html ที่ให้บริการอยู่"
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js ที่ให้บริการอยู่"
must "$(md5of "$WEB/assets/$CSS")" "$CSS_MD5" "css ที่ให้บริการอยู่ (รอบนี้ไม่เปลี่ยน)"

echo "== 3. ไฟล์ที่จะขึ้นต้องตรงกับที่อนุมัติ =="
must "$(md5of "$SRC/assets/$NEW_JS")" "$NEW_JS_MD5" "js ที่จะขึ้น"
must "$(md5of "$SRC/index.html")" "$NEW_HTML_MD5" "index.html ที่จะขึ้น"
grep -q "$CSS" "$SRC/index.html" || { echo "** ล้ม ** index.html ใหม่ไม่ได้ชี้ css เดิม"; exit 1; }
echo "   ผ่าน  index.html ใหม่ยังชี้ css ชุดเดิมที่อยู่บนเซิร์ฟเวอร์แล้ว"

echo "== 4. วาง js ใหม่ (ยังไม่มีใครเรียกจนกว่าจะสลับ index.html) =="
install -m 644 "$SRC/assets/$NEW_JS" "$WEB/assets/$NEW_JS"
must "$(md5of "$WEB/assets/$NEW_JS")" "$NEW_JS_MD5" "js ที่วางแล้วบนเซิร์ฟเวอร์"

echo "== 5. js ใหม่ต้องเสิร์ฟได้ถูกต้องก่อนสลับหน้า =="
code=$(curl -s -o /tmp/dl.$$ -w "%{http_code}" "$SITE/assets/$NEW_JS")
must "$code" "200" "HTTP ของ /assets/$NEW_JS"
must "$(md5of /tmp/dl.$$)" "$NEW_JS_MD5" "เนื้อหาที่เสิร์ฟของ /assets/$NEW_JS"
rm -f /tmp/dl.$$

echo "== 6. สลับ index.html แบบ atomic =="
TMP="$WEB/.index.html.round26.$$"
install -m 644 "$SRC/index.html" "$TMP"
must "$(md5of "$TMP")" "$NEW_HTML_MD5" "ไฟล์ชั่วคราวก่อน rename"
sync
mv -f "$TMP" "$WEB/index.html"
must "$(md5of "$WEB/index.html")" "$NEW_HTML_MD5" "index.html หลัง rename"

echo "== 7. ไฟล์เดิมต้องยังอยู่ครบ (ใช้ย้อนกลับ) =="
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js รอบ 25 ยังอยู่ไม่ถูกแก้"
must "$(md5of "$WEB/assets/$CSS")" "$CSS_MD5" "css ยังอยู่ไม่ถูกแก้"

echo "== 8. ตรวจสิ่งที่ผู้ใช้ได้รับจริงผ่านโดเมน =="
code=$(curl -s -o /tmp/home.$$ -w "%{http_code}" "$SITE/")
must "$code" "200" "HTTP ของหน้าแรก"
must "$(md5of /tmp/home.$$)" "$NEW_HTML_MD5" "เนื้อหาหน้าแรกที่เสิร์ฟ"
grep -q "$NEW_JS" /tmp/home.$$ || { echo "** ล้ม ** หน้าแรกไม่ได้ชี้ $NEW_JS"; exit 1; }
grep -q "$CSS"    /tmp/home.$$ || { echo "** ล้ม ** หน้าแรกไม่ได้ชี้ $CSS"; exit 1; }
echo "   ผ่าน  หน้าแรกชี้ js ใหม่และ css เดิม"
rm -f /tmp/home.$$
for p in "/courses" "/admin/login" "/chat"; do
  code=$(curl -s -o /dev/null -w "%{http_code}" "$SITE$p")
  must "$code" "200" "HTTP ของเส้นทาง $p"
done
code=$(curl -s -o /dev/null -w "%{http_code}" "$SITE/assets/$OLD_JS")
must "$code" "200" "js รอบ 25 ยังเสิร์ฟได้ (แท็บที่เปิดค้างไม่พัง)"

echo
echo "== เสร็จ — ไม่ได้ restart คอนเทนเนอร์ใด =="
md5sum "$WEB/index.html" "$WEB/assets/$NEW_JS" "$WEB/assets/$CSS"
