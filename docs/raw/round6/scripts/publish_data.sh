#!/bin/bash
# ขั้นที่ 3 ของการขึ้นระบบ: เผยแพร่ข้อมูลรายวิชา CS 2566 และอาชีพคณิตศาสตร์ 2564
#
# ต้องรัน migrate_002.sh ก่อน · ขั้นนี้สร้าง "การเผยแพร่ครั้งใหม่" โดยคัดลอกของเดิม
# มาทั้งชุดก่อนแล้วจึงเพิ่มของใหม่ เพราะ mko.v_live_* อ่านการเผยแพร่ครั้งล่าสุด
# ครั้งเดียว — ถ้าไม่คัดลอก ค่าหน่วยกิตและรายการอาชีพเดิมจะหายไปทั้งหมดทันที
set -e
R=/home/ubuntu/release-fix-8c3cfbe
C=course-advisor-system-postgres-1
cd ~/course-advisor-system
B="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f $R/compose.pin-backend-fix-8c3cfbe.yml"
URL=$(docker exec course-advisor-system-backend-1 sh -lc 'echo $DATABASE_URL')

echo "== 1. สำรองฐานข้อมูลก่อน =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
F=~/backups/prod_pre_publish_subjects_$STAMP.dump
docker exec $C sh -lc 'pg_dump -U $POSTGRES_USER -Fc -d $POSTGRES_DB' > "$F"
ls -la "$F" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 2. จดการเผยแพร่ปัจจุบันไว้สำหรับย้อนกลับ =="
docker exec $C psql -U postgres -d course_advisor -At -c \
  "select id from mko.v_live_publication" | tee ~/backups/live_publication_before_$STAMP.txt | sed 's/^/  การเผยแพร่เดิม: /'

echo "== 3. ตรวจรับแล้วเผยแพร่ =="
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in -e PYTHONPATH=/app/backend \
  --entrypoint python backend /app/pipeline_in/mko/subjects_db.py \
  --database-url "$URL" \
  --subjects /app/pipeline_in/mko/out/cs66_subjects.json \
  --list-items /app/pipeline_in/mko/out/ma64_careers.json \
  --reviewer "เผยแพร่ production" --publish

echo "== 3.5 จด id ของการเผยแพร่ใหม่ไว้ให้ rollback ใช้ =="
# จำเป็นเพราะ rollback ต้องลบ "ชุดนี้" ไม่ใช่ "ชุดล่าสุด" — ถ้ามีการเผยแพร่อื่น
# เกิดขึ้นหลังจากนี้ การลบชุดล่าสุดจะไปลบของคนอื่น
NEWPUB=$(docker exec $C psql -U postgres -d course_advisor -At -c "select id from mko.v_live_publication")
echo "$NEWPUB" | tee ~/backups/published_publication_$STAMP.txt > ~/backups/published_publication_latest.txt
echo "  การเผยแพร่ใหม่: $NEWPUB (จดไว้ที่ ~/backups/published_publication_latest.txt)"

echo "== 4. ตรวจเนื้อหาหลังเผยแพร่ (ไม่ใช่นับแถวอย่างเดียว) =="
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in -e PYTHONPATH=/app/backend \
  --entrypoint python backend /app/pipeline_in/mko/verify_publish_content.py --database-url "$URL"
echo "เสร็จ — ขั้นต่อไป verify.sh และ verify_subjects.sh เพื่อวัดคำตอบผ่านโดเมนจริง"
echo "ย้อนกลับขั้นนี้: bash rollback_publish.sh   (ใช้ id ที่จดไว้ ไม่ลบชุดล่าสุดของคนอื่น)"
