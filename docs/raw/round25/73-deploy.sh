#!/bin/bash
# ขึ้นรุ่นเว็บ static รอบ 25 (เฉพาะงานการ์ดคณาจารย์ + ช่องตำแหน่งหลายบรรทัด)
#
# ลำดับสำคัญ: วาง assets ใหม่ก่อน แล้วค่อยสลับ index.html
# เพราะ index.html คือไฟล์ที่ชี้ว่าให้โหลด assets ตัวไหน ถ้าสลับก่อนจะมีช่วงที่
# ผู้ใช้ได้ index.html ใหม่แต่ไฟล์ที่มันชี้ยังไม่มี
#
# index.html สลับด้วยการเขียนไฟล์ชั่วคราว "ในโฟลเดอร์เดียวกัน" แล้ว mv ทับ
# mv ภายใน filesystem เดียวกันคือ rename ซึ่งเป็น atomic — ไม่มีเสี้ยววินาทีที่
# ผู้ใช้ได้ไฟล์ที่เขียนยังไม่ครบ (ถ้าเขียนทับตรง ๆ จะมีช่วงไฟล์ว่างหรือครึ่งเดียว)
#
# ไฟล์เก่าไม่ถูกลบ — ชื่อไฟล์มีรหัสเนื้อหาอยู่แล้ว เก็บไว้ทั้งคู่ได้ และทำให้
# แท็บที่เปิดค้างอยู่ก่อน deploy ยังโหลด asset เดิมได้ไม่พัง
#
# ทุกขั้นที่ไม่ผ่าน = exit ไม่ใช่ศูนย์ ไม่มีขั้นใดแค่พิมพ์ค่าแล้วผ่านไป
set -euo pipefail
WEB=/home/ubuntu/course-advisor-system/web
SRC=/home/ubuntu/release-web-round25
BAK=/home/ubuntu/web-backup-2569-10-15
SITE=https://stpnru-advisor.duckdns.org

NEW_JS=index-3zGc5QkB.js
NEW_CSS=index-CmT3E8tu.css
OLD_JS=index-BJ4iLcmO.js
OLD_CSS=index-BHkpgChU.css
OLD_JS_MD5=9060bc4eb1352ed7aca8f6db16ce970a
OLD_CSS_MD5=2f41847c372537891cf79bf2fe721106
OLD_HTML_MD5=bcb353876555ab3dd767becf436c9335
NEW_JS_MD5=1fd8282873781d95b013565cf561f5c4
NEW_CSS_MD5=e5a22d4a3373fd061a06431e1b9b661c
NEW_HTML_MD5=0b52eec66380b96ae4bc12c9be13745f

md5of() { md5sum "$1" | cut -d" " -f1; }
must() { # must <ค่าที่ได้> <ค่าที่ต้องเป็น> <ชื่อข้อตรวจ>
  if [ "$1" = "$2" ]; then echo "   ผ่าน  $3"
  else echo "** ล้ม ** $3 — ได้ $1 ต้องเป็น $2"; exit 1; fi
}

echo "== 1. ต้องมีสำรองที่ตรวจแล้วก่อน =="
[ -d "$BAK" ] || { echo "** ล้ม ** ยังไม่ได้สำรอง — รัน backup.sh ก่อน"; exit 1; }
must "$(md5of "$BAK/index.html")" "$OLD_HTML_MD5" "index.html ในสำรองเป็นรุ่นเดิมจริง"
must "$(md5of "$BAK/assets/$OLD_JS")" "$OLD_JS_MD5" "js ในสำรองเป็นรุ่นเดิมจริง"
must "$(md5of "$BAK/assets/$OLD_CSS")" "$OLD_CSS_MD5" "css ในสำรองเป็นรุ่นเดิมจริง"

echo "== 2. รุ่นที่ให้บริการอยู่ต้องตรงกับที่คาดไว้ =="
must "$(md5of "$WEB/index.html")" "$OLD_HTML_MD5" "index.html ที่ให้บริการอยู่"
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js ที่ให้บริการอยู่"
must "$(md5of "$WEB/assets/$OLD_CSS")" "$OLD_CSS_MD5" "css ที่ให้บริการอยู่"

echo "== 3. ไฟล์ที่จะขึ้นต้องตรงกับที่อนุมัติ =="
must "$(md5of "$SRC/assets/$NEW_JS")" "$NEW_JS_MD5" "js ที่จะขึ้น"
must "$(md5of "$SRC/assets/$NEW_CSS")" "$NEW_CSS_MD5" "css ที่จะขึ้น"
must "$(md5of "$SRC/index.html")" "$NEW_HTML_MD5" "index.html ที่จะขึ้น"

echo "== 4. วาง assets ใหม่ (ยังไม่มีใครเรียกจนกว่าจะสลับ index.html) =="
install -m 644 "$SRC/assets/$NEW_JS"  "$WEB/assets/$NEW_JS"
install -m 644 "$SRC/assets/$NEW_CSS" "$WEB/assets/$NEW_CSS"
must "$(md5of "$WEB/assets/$NEW_JS")" "$NEW_JS_MD5" "js ที่วางแล้วบนเซิร์ฟเวอร์"
must "$(md5of "$WEB/assets/$NEW_CSS")" "$NEW_CSS_MD5" "css ที่วางแล้วบนเซิร์ฟเวอร์"

echo "== 5. assets ใหม่ต้องเสิร์ฟได้ถูกต้องก่อนสลับหน้า =="
for pair in "$NEW_JS:$NEW_JS_MD5" "$NEW_CSS:$NEW_CSS_MD5"; do
  f=${pair%%:*}; want=${pair##*:}
  code=$(curl -s -o /tmp/dl.$$ -w "%{http_code}" "$SITE/assets/$f")
  must "$code" "200" "HTTP ของ /assets/$f"
  must "$(md5of /tmp/dl.$$)" "$want" "เนื้อหาที่เสิร์ฟของ /assets/$f"
  rm -f /tmp/dl.$$
done

echo "== 6. สลับ index.html แบบ atomic (เขียนไฟล์ชั่วคราวในโฟลเดอร์เดียวกันแล้ว rename) =="
TMP="$WEB/.index.html.round25.$$"
install -m 644 "$SRC/index.html" "$TMP"
must "$(md5of "$TMP")" "$NEW_HTML_MD5" "ไฟล์ชั่วคราวก่อน rename"
sync
mv -f "$TMP" "$WEB/index.html"
must "$(md5of "$WEB/index.html")" "$NEW_HTML_MD5" "index.html หลัง rename"

echo "== 7. ไฟล์เดิมต้องยังอยู่ครบ (ใช้ย้อนกลับ) =="
[ -f "$WEB/assets/$OLD_JS" ] && [ -f "$WEB/assets/$OLD_CSS" ] \
  || { echo "** ล้ม ** assets เดิมหาย"; exit 1; }
must "$(md5of "$WEB/assets/$OLD_JS")" "$OLD_JS_MD5" "js เดิมยังอยู่ไม่ถูกแก้"
must "$(md5of "$WEB/assets/$OLD_CSS")" "$OLD_CSS_MD5" "css เดิมยังอยู่ไม่ถูกแก้"

echo "== 8. ตรวจสิ่งที่ผู้ใช้ได้รับจริงผ่านโดเมน =="
code=$(curl -s -o /tmp/home.$$ -w "%{http_code}" "$SITE/")
must "$code" "200" "HTTP ของหน้าแรก"
must "$(md5of /tmp/home.$$)" "$NEW_HTML_MD5" "เนื้อหาหน้าแรกที่เสิร์ฟ"
grep -q "$NEW_JS"  /tmp/home.$$ || { echo "** ล้ม ** หน้าแรกไม่ได้ชี้ $NEW_JS"; exit 1; }
grep -q "$NEW_CSS" /tmp/home.$$ || { echo "** ล้ม ** หน้าแรกไม่ได้ชี้ $NEW_CSS"; exit 1; }
echo "   ผ่าน  หน้าแรกชี้ assets ของรุ่นใหม่ทั้งสองไฟล์"
rm -f /tmp/home.$$

# เส้นทางของ SPA ต้องยังคืน index.html (ไม่ใช่ 404) และ assets เดิมต้องยังเสิร์ฟได้
for p in "/courses" "/admin/login"; do
  code=$(curl -s -o /dev/null -w "%{http_code}" "$SITE$p")
  must "$code" "200" "HTTP ของเส้นทาง $p"
done
code=$(curl -s -o /dev/null -w "%{http_code}" "$SITE/assets/$OLD_JS")
must "$code" "200" "assets เดิมยังเสิร์ฟได้ (แท็บที่เปิดค้างไว้ไม่พัง)"

echo
echo "== เสร็จ — ไม่ได้ restart คอนเทนเนอร์ใด =="
md5sum "$WEB/index.html" "$WEB/assets/$NEW_JS" "$WEB/assets/$NEW_CSS"
