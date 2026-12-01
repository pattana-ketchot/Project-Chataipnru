#!/bin/bash
# ย้อนการเผยแพร่ข้อมูล — ลบ "เฉพาะชุดที่ระบุ" ไม่ใช่ชุดล่าสุด
#
#   bash rollback_publish.sh                          # ฐาน production · id ที่จดไว้
#   bash rollback_publish.sh --db test                # ฐานทดสอบ
#   bash rollback_publish.sh --id <publication-id>    # ระบุ id เอง
#
# ทำไมต้องเจาะจง id: ถ้ามีการเผยแพร่ชุดอื่นเกิดขึ้นหลังจากนี้ การลบ "ชุดล่าสุด"
# จะไปลบของคนอื่น · สคริปต์นี้อ่าน id ที่ publish_data.sh จดไว้ และเตือนถ้าชุดที่ใช้อยู่
# ตอนนี้ไม่ใช่ชุดนั้น โดยยังลบเฉพาะ id ที่ระบุเท่านั้น
#
# ที่ต้องใช้ `docker exec -i`: ถ้าไม่มี -i คอนเทนเนอร์จะไม่ได้ stdin คำสั่ง SQL ที่ส่ง
# ทาง heredoc จะไม่ถึง psql เลย แล้ว psql จะจบแบบไม่ทำอะไรโดยไม่แจ้งข้อผิดพลาด
set -euo pipefail
C=course-advisor-system-postgres-1
DB=course_advisor
PUB=""
ID_GIVEN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --db) case "${2:-}" in
            test) DB=course_advisor_test ;;
            production) DB=course_advisor ;;
            *) echo "--db รับได้เฉพาะ test หรือ production"; exit 2 ;;
          esac; shift 2 ;;
    --id) PUB="${2:-}"; ID_GIVEN=1; shift 2 ;;
    *) echo "อาร์กิวเมนต์ไม่รู้จัก: $1"; exit 2 ;;
  esac
done
echo "ฐานข้อมูลเป้าหมาย: $DB"
if [ "$ID_GIVEN" -eq 1 ] && [ -z "$PUB" ]; then
  echo "** หยุด ** ส่ง --id มาแต่ค่าเป็นค่าว่าง — ไม่เดาไปใช้ id ที่จดไว้"
  exit 2
fi

if [ -z "$PUB" ]; then
  # ไฟล์จด id แยกตามฐาน กันการรันทดสอบเขียนทับ id ของ production
  REC=~/backups/published_publication_latest.txt
  [ "$DB" = "course_advisor" ] || REC=~/backups/published_publication_${DB}_latest.txt
  [ -f "$REC" ] || { echo "ไม่พบไฟล์ที่จด id ไว้ ($REC) — ส่ง --id <publication-id>"; exit 1; }
  PUB=$(tr -d " \t\r\n" < "$REC")
fi
[ -n "$PUB" ] || { echo "ไม่ได้ id ของการเผยแพร่ที่จะย้อน"; exit 1; }
echo "จะย้อนการเผยแพร่: $PUB"

# ต้องมี id นั้นอยู่จริง ไม่งั้นหยุด (กันพิมพ์ id ผิดแล้วคิดว่าสำเร็จ)
EXISTS=$(docker exec -i $C psql -U postgres -d "$DB" -At \
  -c "select count(*) from mko.publications where id = '$PUB'")
[ "$EXISTS" = "1" ] || { echo "** หยุด ** ไม่พบการเผยแพร่ id นี้ในฐาน $DB (พบ $EXISTS แถว)"; exit 1; }

LIVE=$(docker exec -i $C psql -U postgres -d "$DB" -At -c "select id from mko.v_live_publication")
echo "ชุดที่ระบบใช้อยู่ตอนนี้: $LIVE"
if [ "$LIVE" != "$PUB" ]; then
  echo "** เตือน ** ชุดที่ใช้อยู่ไม่ใช่ชุดที่จะย้อน แปลว่ามีการเผยแพร่ชุดอื่นเกิดขึ้นหลังจากนี้"
  echo "   จะลบเฉพาะ $PUB และไม่แตะชุดที่ใช้อยู่ ($LIVE)"
fi

docker exec -i $C psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 -v pub="$PUB" <<'SQL'
BEGIN;
SELECT id AS pub_to_delete, published_at, published_by FROM mko.publications WHERE id = :'pub';
SELECT count(*) AS values_in_pub   FROM mko.published_values     WHERE publication_id = :'pub';
SELECT count(*) AS items_in_pub    FROM mko.published_list_items WHERE publication_id = :'pub';
SELECT count(*) AS subjects_in_pub FROM mko.published_subjects    WHERE publication_id = :'pub';
DELETE FROM mko.publications WHERE id = :'pub';
COMMIT;
SQL

echo "--- สถานะหลังย้อน ---"
docker exec -i $C psql -U postgres -d "$DB" -At <<'SQL'
select 'live_publication=' || coalesce((select id::text from mko.v_live_publication), 'ไม่มี');
select 'values=' || (select count(*) from mko.v_live_values);
select 'list_items=' || (select count(*) from mko.v_live_list_items);
select 'subjects=' || (select count(*) from mko.v_live_subjects);
SQL
echo
echo "เกณฑ์ตรวจรับหลังย้อน (ฐาน production): values 103 · list_items 156 · subjects 0"
echo "(ถ้าตัวเลขไม่ตรง อย่าทำอะไรต่อ ให้กู้จาก dump ที่ publish_data.sh สำรองไว้)"
