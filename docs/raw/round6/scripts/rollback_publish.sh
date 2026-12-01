#!/bin/bash
# ย้อนการเผยแพร่ข้อมูล — ลบ "เฉพาะชุดที่ระบุ" ไม่ใช่ชุดล่าสุด
#
# ทำไมต้องเจาะจง id: ถ้ามีการเผยแพร่ชุดอื่นเกิดขึ้นหลังจากนี้ (คนอื่นเผยแพร่ หรือรอบถัดไป)
# การลบ "ชุดล่าสุด" จะไปลบของคนอื่นทิ้ง · สคริปต์นี้จึงอ่าน id ที่ publish_data.sh
# จดไว้ และเตือนถ้าชุดล่าสุดตอนนี้ไม่ใช่ชุดนั้น
#
#   bash rollback_publish.sh                 # ใช้ id ที่ publish_data.sh จดไว้ล่าสุด
#   bash rollback_publish.sh <publication-id>  # ระบุเอง
set -e
C=course-advisor-system-postgres-1
REC=~/backups/published_publication_latest.txt
PUB="${1:-}"
if [ -z "$PUB" ]; then
  [ -f "$REC" ] || { echo "ไม่พบไฟล์ที่จด id ไว้ ($REC) — ระบุ id เป็นอาร์กิวเมนต์"; exit 1; }
  PUB=$(tr -d " \t\r\n" < "$REC")
fi
[ -n "$PUB" ] || { echo "ไม่ได้ id ของการเผยแพร่ที่จะย้อน"; exit 1; }
echo "จะย้อนการเผยแพร่: $PUB"

LIVE=$(docker exec $C psql -U postgres -d course_advisor -At -c "select id from mko.v_live_publication")
echo "ชุดที่ระบบใช้อยู่ตอนนี้: $LIVE"
if [ "$LIVE" != "$PUB" ]; then
  echo "** เตือน ** ชุดที่ใช้อยู่ไม่ใช่ชุดที่จะย้อน แปลว่ามีการเผยแพร่ชุดอื่นเกิดขึ้นหลังจากนี้"
  echo "   สคริปต์จะลบเฉพาะ $PUB เท่านั้น และจะไม่แตะชุดที่ใช้อยู่"
  echo "   ถ้าต้องการย้อนชุดที่ใช้อยู่ ให้ระบุ id ของชุดนั้นเองอย่างตั้งใจ"
fi

docker exec $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 -v pub="$PUB" <<'SQL'
BEGIN;
SELECT id AS จะลบชุดนี้, published_at, published_by FROM mko.publications WHERE id = :'pub';
SELECT count(*) AS ค่าเดี่ยวในชุดที่จะลบ   FROM mko.published_values            WHERE publication_id = :'pub';
SELECT count(*) AS รายการในชุดที่จะลบ      FROM mko.published_list_items        WHERE publication_id = :'pub';
SELECT count(*) AS รายวิชาในชุดที่จะลบ     FROM mko.published_subjects          WHERE publication_id = :'pub';
DELETE FROM mko.publications WHERE id = :'pub';
SELECT id AS ชุดที่ระบบใช้หลังย้อน, published_at FROM mko.v_live_publication;
SELECT count(*) AS ค่าเดี่ยวที่อ่านได้  FROM mko.v_live_values;
SELECT count(*) AS รายการที่อ่านได้     FROM mko.v_live_list_items;
SELECT count(*) AS รายวิชาที่อ่านได้    FROM mko.v_live_subjects;
COMMIT;
SQL
echo
echo "เกณฑ์ตรวจรับหลังย้อน: ค่าเดี่ยวต้องกลับเป็น 103 · รายการกลับเป็น 156 · รายวิชาเป็น 0"
echo "(ถ้าตัวเลขไม่ตรง อย่าทำอะไรต่อ ให้กู้จาก dump ที่ publish_data.sh สำรองไว้)"
