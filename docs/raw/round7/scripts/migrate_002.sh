#!/bin/bash
# ขั้นที่ 2 ของการขึ้นระบบ: รัน migration 002 บนฐาน production
#
# แยกจากการ deploy โค้ด เพราะโค้ดทนกับฐานที่ยังไม่มีวิวนี้ (ด่านรายวิชาเงียบสนิท)
# จึง deploy โค้ดก่อนได้ และยืนยันแล้วด้วยการรันชุดทดสอบทั้งหมดบนฐาน production
# ที่ยังไม่มีวิว (375 จุด ผ่านทั้งหมด)
#
# migration นี้ CREATE TABLE IF NOT EXISTS + CREATE OR REPLACE VIEW เท่านั้น
# ไม่ ALTER ไม่ DROP ไม่เขียนข้อมูลในตารางเดิม
set -e
C=course-advisor-system-postgres-1
SQL=/home/ubuntu/release-fix-8c3cfbe/002_mko_subjects_published.sql

echo "== 1. สำรองฐานข้อมูลก่อน =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/prod_pre_migrate002_$STAMP.dump
docker exec $C sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 2. สถานะก่อนรัน =="
docker exec $C psql -U postgres -d course_advisor -At -c \
  "select count(*) from mko.schema_migrations where version like '002%'" | sed 's/^/  migration 002 ที่มีอยู่: /'

echo "== 3. รัน migration =="
docker cp "$SQL" $C:/tmp/002.sql
docker exec $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 -f /tmp/002.sql | tail -4

echo "== 4. ตรวจรับ =="
docker exec $C psql -U postgres -d course_advisor -At -c \
  "select 'ตาราง '||tablename from pg_tables where schemaname='mko' and tablename like '%subject%'
   union all select 'วิว '||viewname from pg_views where schemaname='mko' and viewname like '%subject%'
   order by 1" | sed 's/^/  /'
docker exec $C psql -U postgres -d course_advisor -At -c \
  "select 'แถวในวิว v_live_subjects: '||count(*) from mko.v_live_subjects" | sed 's/^/  /'
echo "  (ต้องเป็น 0 แถว — ยังไม่ได้เผยแพร่ข้อมูล ซึ่งเป็นขั้นถัดไป)"
echo "เสร็จ — ขั้นต่อไป publish_data.sh"
