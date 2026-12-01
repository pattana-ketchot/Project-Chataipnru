#!/bin/bash
# ขั้นที่ 3 ของการขึ้นระบบ: เผยแพร่ข้อมูลรายวิชา CS 2566 และอาชีพคณิตศาสตร์ 2564
#
# ต้องรัน migrate_002.sh ก่อน · ขั้นนี้สร้าง "การเผยแพร่ครั้งใหม่" โดยคัดลอกของเดิม
# มาทั้งชุดก่อนแล้วจึงเพิ่มของใหม่ เพราะ mko.v_live_* อ่านการเผยแพร่ครั้งล่าสุด
# ครั้งเดียว — ถ้าไม่คัดลอก ค่าหน่วยกิตและรายการอาชีพเดิมจะหายไปทั้งหมดทันที
set -euo pipefail
R=/home/ubuntu/release-fix-8c3cfbe
# เดิมผูกชื่อ course_advisor ไว้หลายจุด รันกับฐานทดสอบไม่ได้ จึงเปิดทางเลือกที่ต้องระบุชัด
DBNAME=course_advisor
DBLABEL=production
while [ $# -gt 0 ]; do
  case "$1" in
    --db) case "${2:-}" in
            test) DBNAME=course_advisor_test; DBLABEL=test ;;
            production) DBNAME=course_advisor; DBLABEL=production ;;
            *) echo "--db รับได้เฉพาะ test หรือ production"; exit 2 ;;
          esac; shift 2 ;;
    *) echo "อาร์กิวเมนต์ไม่รู้จัก: $1"; exit 2 ;;
  esac
done
C=course-advisor-system-postgres-1
cd ~/course-advisor-system
B="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f $R/compose.pin-backend-fix-8c3cfbe.yml"
BASEURL=$(docker exec -i course-advisor-system-backend-1 sh -lc 'echo $DATABASE_URL')
URL=$(printf '%s' "$BASEURL" | sed "s|/course_advisor$|/$DBNAME|")
echo "ฐานข้อมูลเป้าหมาย: $DBNAME"

echo "== 1. สำรองฐานข้อมูลก่อน =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/${DBNAME}_pre_publish_subjects_$STAMP.dump
docker exec -i $C pg_dump -U postgres -Fc -d "$DBNAME" > "$F"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 2. จดการเผยแพร่ปัจจุบันไว้สำหรับย้อนกลับ =="
docker exec -i $C psql -U postgres -d "$DBNAME" -At -c \
  "select id from mko.v_live_publication" | tee ~/backups/live_publication_before_${DBNAME}_$STAMP.txt | sed 's/^/  การเผยแพร่เดิม: /'

echo "== 3. ตรวจรับแล้วเผยแพร่ =="
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in -e PYTHONPATH=/app/backend \
  --entrypoint python backend /app/pipeline_in/mko/subjects_db.py \
  --database-url "$URL" \
  --subjects /app/pipeline_in/mko/out/cs66_subjects.json \
  --list-items /app/pipeline_in/mko/out/ma64_careers.json \
  --reviewer "เผยแพร่ $DBNAME" --publish

echo "== 3.5 จด id ของการเผยแพร่ใหม่ไว้ให้ rollback ใช้ =="
# จำเป็นเพราะ rollback ต้องลบ "ชุดนี้" ไม่ใช่ "ชุดล่าสุด" — ถ้ามีการเผยแพร่อื่น
# เกิดขึ้นหลังจากนี้ การลบชุดล่าสุดจะไปลบของคนอื่น
NEWPUB=$(docker exec -i $C psql -U postgres -d "$DBNAME" -At -c "select id from mko.v_live_publication")
# ชื่อไฟล์จด id แยกตามฐาน เพราะถ้าใช้ไฟล์เดียวกัน การรันกับฐานทดสอบ
# จะทับ id ของ production แล้ว rollback ที่ไม่ส่ง --id จะชี้ผิดชุด
REC=~/backups/published_publication_latest.txt
[ "$DBNAME" = "course_advisor" ] || REC=~/backups/published_publication_${DBNAME}_latest.txt
echo "$NEWPUB" | tee ~/backups/published_publication_${DBNAME}_$STAMP.txt > "$REC"
echo "  การเผยแพร่ใหม่: $NEWPUB (จดไว้ที่ $REC)"

echo "== 4. ตรวจเนื้อหาหลังเผยแพร่ (ไม่ใช่นับแถวอย่างเดียว) =="
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in -e PYTHONPATH=/app/backend \
  --entrypoint python backend /app/pipeline_in/mko/verify_publish_content.py --database-url "$URL"
echo "เสร็จ — ขั้นต่อไป verify.sh และ verify_subjects.sh เพื่อวัดคำตอบผ่านโดเมนจริง"
echo "ย้อนกลับขั้นนี้: bash rollback_publish.sh --db $DBLABEL   (ใช้ id ที่จดไว้ ไม่ลบชุดล่าสุดของคนอื่น)"
