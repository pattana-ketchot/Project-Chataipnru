#!/bin/bash
# ขั้นที่ 2 ของการขึ้นระบบ: รัน migration 002 บนฐาน production
#
# แยกจากการ deploy โค้ด เพราะโค้ดทนกับฐานที่ยังไม่มีวิวนี้ (ด่านรายวิชาเงียบสนิท)
# จึง deploy โค้ดก่อนได้ และยืนยันแล้วด้วยการรันชุดทดสอบทั้งหมดบนฐาน production
# ที่ยังไม่มีวิว (375 จุด ผ่านทั้งหมด)
#
# migration นี้ CREATE TABLE IF NOT EXISTS + CREATE OR REPLACE VIEW เท่านั้น
# ไม่ ALTER ไม่ DROP ไม่เขียนข้อมูลในตารางเดิม
set -euo pipefail
FAIL=0
C=course-advisor-system-postgres-1
SQL=/home/ubuntu/release-fix-8c3cfbe/002_mko_subjects_published.sql

echo "== 1. สำรองฐานข้อมูลก่อน =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/prod_pre_migrate002_$STAMP.dump
docker exec $C sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 2. สถานะก่อนรัน =="
# เทียบชื่อเต็ม ไม่ใช่ like '002%' — บน production มีแถว 002_mko_review_publish อยู่แล้ว
# การนับด้วย like จึงได้ 1 ตั้งแต่ก่อนรัน อ่านผิดเป็นว่า migration นี้รันไปแล้ว
BEFORE=$(docker exec -i $C psql -U postgres -d course_advisor -At -c "select count(*) from mko.schema_migrations where version = '002_mko_subjects_published'")
echo "  แถวของ 002_mko_subjects_published ก่อนรัน: $BEFORE (คาดว่า 0)"

echo "== 3. รัน migration =="
docker cp "$SQL" $C:/tmp/002.sql
docker exec $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 -f /tmp/002.sql | tail -4

echo "== 4. ตรวจรับโครงสร้างที่ migration สร้าง =="
q() { docker exec -i $C psql -U postgres -d course_advisor -At -c "$1"; }

echo "  ตารางและวิวที่ชื่อเกี่ยวกับรายวิชา:"
q "select 'ตาราง '||tablename from pg_tables where schemaname='mko' and tablename like '%subject%' union all select 'วิว '||viewname from pg_views where schemaname='mko' and viewname like '%subject%' order by 1" | sed 's/^/    /'

NTAB=$(q "select count(*) from pg_tables where schemaname='mko' and tablename in ('published_subjects','published_subject_prerequisites')")
NVIEW=$(q "select count(*) from pg_views where schemaname='mko' and viewname in ('v_live_subjects','v_live_subject_prerequisites')")
NCOL=$(q "select count(*) from information_schema.columns where table_schema='mko' and table_name='published_subjects' and column_name='prereq_checked_page'")
NVCOL=$(q "select count(*) from information_schema.columns where table_schema='mko' and table_name='v_live_subjects' and column_name='prereq_checked_page'")
NCHK=$(q "select count(*) from pg_constraint where conrelid='mko.published_subjects'::regclass and contype='c' and pg_get_constraintdef(oid) like '%prereq_checked_page%'")
NMIG=$(q "select count(*) from mko.schema_migrations where version = '002_mko_subjects_published'")
NSUBJ=$(q "select count(*) from mko.v_live_subjects")
NPRE=$(q "select count(*) from mko.v_live_subject_prerequisites")
NOTHER=$(q "select count(*) from mko.schema_migrations")

echo "  ตารางใหม่ = $NTAB (ต้องได้ 2) · วิวใหม่ = $NVIEW (ต้องได้ 2)"
echo "  คอลัมน์ prereq_checked_page: ในตาราง = $NCOL · ในวิว = $NVCOL (ต้องได้ 1 ทั้งคู่) · CHECK = $NCHK (ต้องได้ 1)"
echo "  แถว migration ที่บันทึก = $NMIG (ต้องได้ 1) · แถวใน schema_migrations ทั้งหมด = $NOTHER (เดิม 7 จึงต้องได้ 8)"
echo "  แถวในวิว v_live_subjects = $NSUBJ · v_live_subject_prerequisites = $NPRE"
echo "  (ทั้งสองวิวต้องเป็น 0 แถว — ยังไม่ได้เผยแพร่ข้อมูล ซึ่งเป็นขั้นถัดไป)"

[ "$NTAB" = "2" ]  || { echo "  ** ไม่ผ่าน ** ตารางใหม่ไม่ครบสองตาราง"; FAIL=1; }
[ "$NVIEW" = "2" ] || { echo "  ** ไม่ผ่าน ** วิวใหม่ไม่ครบสองวิว"; FAIL=1; }
[ "$NCOL" = "1" ]  || { echo "  ** ไม่ผ่าน ** ไม่มีคอลัมน์ prereq_checked_page ในตาราง"; FAIL=1; }
[ "$NVCOL" = "1" ] || { echo "  ** ไม่ผ่าน ** วิวไม่มีคอลัมน์ prereq_checked_page"; FAIL=1; }
[ "$NCHK" = "1" ]  || { echo "  ** ไม่ผ่าน ** ไม่มี CHECK ของ prereq_checked_page"; FAIL=1; }
[ "$NMIG" = "1" ]  || { echo "  ** ไม่ผ่าน ** ไม่ได้บันทึกแถว migration"; FAIL=1; }
[ "$NSUBJ" = "0" ] || { echo "  ** ไม่ผ่าน ** วิวรายวิชาไม่ใช่ 0 แถว — มีข้อมูลโผล่มาโดยไม่ได้เผยแพร่"; FAIL=1; }
[ "$NPRE" = "0" ]  || { echo "  ** ไม่ผ่าน ** วิววิชาบังคับก่อนไม่ใช่ 0 แถว"; FAIL=1; }

echo "== 5. ของเดิมต้องไม่ถูกแตะ =="
for t in "mko.publications" "mko.published_values" "mko.published_list_items" "courses" "course_documents" "course_chunks" "chat_answer_cache"; do
  printf '    %-28s %s
' "$t" "$(q "select count(*) from $t")"
done

if [ "$FAIL" -ne 0 ]; then
  echo "** migration ตรวจรับไม่ผ่าน — ให้ย้อนด้วย rollback_002.sh แล้วรายงาน **"
  exit 1
fi
echo "เสร็จ — ตรวจรับขั้น B ผ่าน · ขั้นต่อไป (ยังไม่อนุมัติ) คือ publish_data.sh"
