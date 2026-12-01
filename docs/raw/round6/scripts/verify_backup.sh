#!/bin/bash
# ตรวจว่า dump ที่สำรองไว้ "กู้คืนได้จริง" โดยกู้ลงฐานชั่วคราว ไม่แตะฐาน production
#
#   bash verify_backup.sh ~/backups/prod_pre_migrate002_<stamp>.dump
#
# ขั้นนี้สร้างฐานชื่อ restore_check_<stamp> แล้วลบทิ้งเมื่อตรวจจบ
# ไม่เขียนอะไรลงฐาน course_advisor เลย
set -e
F="${1:-}"
[ -f "$F" ] || { echo "ไม่พบไฟล์ dump: $F"; exit 1; }
C=course-advisor-system-postgres-1
DB="restore_check_$(date -u +%Y%m%d%H%M%S)"

echo "== 1. ไฟล์ที่จะตรวจ =="
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'
sha256sum "$F" | cut -c1-24 | sed 's/^/  sha256 24 ตัวแรก: /'

echo "== 2. ตรวจว่าอ่าน dump ได้และมีสารบัญครบ (ไม่เขียนอะไร) =="
docker cp "$F" $C:/tmp/check.dump
docker exec $C pg_restore -l /tmp/check.dump > /tmp/toc.txt
echo "  จำนวนรายการในสารบัญ: $(grep -c ';' /tmp/toc.txt)"
grep -cE "TABLE DATA public (courses|course_documents|course_chunks)" /tmp/toc.txt \
  | sed 's/^/  ตารางหลักที่พบในสารบัญ: /'

echo "== 3. กู้ลงฐานชั่วคราว $DB =="
docker exec $C psql -U postgres -c "CREATE DATABASE \"$DB\"" > /dev/null
docker exec $C pg_restore -U postgres -d "$DB" --no-owner --no-privileges /tmp/check.dump > /tmp/restore.log 2>&1 || true
echo "  บรรทัดที่มีคำว่า error: $(grep -ci error /tmp/restore.log || true)"

echo "== 4. เทียบยอดกับฐาน production (อ่านอย่างเดียวทั้งสองฝั่ง) =="
for t in "courses" "course_documents" "mko.published_values" "mko.published_list_items"; do
  a=$(docker exec $C psql -U postgres -d course_advisor -At -c "select count(*) from $t" 2>/dev/null || echo "-")
  b=$(docker exec $C psql -U postgres -d "$DB" -At -c "select count(*) from $t" 2>/dev/null || echo "-")
  printf "  %-30s production=%-8s กู้คืน=%-8s %s\n" "$t" "$a" "$b" "$([ "$a" = "$b" ] && echo ตรง || echo "** ไม่ตรง **")"
done

echo "== 5. ลบฐานชั่วคราว =="
docker exec $C psql -U postgres -c "DROP DATABASE \"$DB\"" > /dev/null
docker exec $C rm -f /tmp/check.dump
echo "เสร็จ — ถ้ายอดตรงทุกบรรทัดและ error เป็น 0 แปลว่า dump นี้กู้คืนได้"
