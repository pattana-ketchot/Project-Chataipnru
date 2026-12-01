#!/bin/bash
# รันชุด 37 ข้อบน production "โดยปิดแคช" แล้วแยกบริการขัดข้องออกจากคะแนนเนื้อหา
#
#   bash suite37_cacheoff.sh            # ดูอย่างเดียว: นับว่ามีแถวแคชของคำถามในชุดกี่แถว
#   bash suite37_cacheoff.sh --confirm  # ลบแถวแคชของคำถามในชุด แล้วรันชุด
#
# ทำไมต้องลบแถวแคช: ระบบไม่มีสวิตช์ปิดแคชด้วย env (ไม่เพิ่มในรอบนี้) และคำตอบจากแคช
# ทำให้วัดพฤติกรรมของโค้ดใหม่ไม่ได้ · ตาราง chat_answer_cache เป็น **ข้อมูลอนุมาน**
# ที่ระบบสร้างใหม่เองเมื่อถูกถามซ้ำ การลบจึงไม่ทำให้ข้อมูลต้นทางหาย
# แต่ยังถือเป็นการเปลี่ยนข้อมูล production จึงต้องส่ง --confirm อย่างตั้งใจ
set -e
R=/home/ubuntu/release-fix-8c3cfbe
C=course-advisor-system-postgres-1
CONFIRM="${1:-}"

echo "== 1. คำถามในชุดที่มีแถวแคชอยู่ (อ่านอย่างเดียว) =="
python3 - "$R/suite30.json" > /tmp/suite_questions.txt <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
for g in d["groups"]:
    for q in g["questions"]:
        if q["id"] not in ("n1-05", "n1-06"):
            print(q["q"])
PY
docker cp /tmp/suite_questions.txt $C:/tmp/q.txt > /dev/null
docker exec $C psql -U postgres -d course_advisor -At -c \
  "create temporary table _q(q text); \copy _q from '/tmp/q.txt'
   select 'แถวแคชที่ตรงกับคำถามในชุด: '||count(*) from chat_answer_cache c
    where exists (select 1 from _q where c.question_key = md5(btrim(lower(_q.q))))" 2>/dev/null \
  || docker exec $C psql -U postgres -d course_advisor -At -c \
     "select 'แถวแคชทั้งตาราง: '||count(*) from chat_answer_cache"

if [ "$CONFIRM" != "--confirm" ]; then
  echo
  echo "ยังไม่ลบอะไร · ส่ง --confirm เพื่อลบแถวแคชของคำถามในชุดแล้วรันชุด"
  echo "ทางเลือกที่ไม่แตะข้อมูล: รันชุดตามปกติแล้วอ่าน cache_hit จาก timing log"
  echo "  แล้วรันซ้ำเฉพาะข้อที่เป็น cache hit ด้วย --id <ข้อ>"
  exit 0
fi

echo "== 2. สำรองตารางแคชก่อนลบ =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
docker exec $C sh -lc 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -t chat_answer_cache -Fc' \
  > ~/backups/chat_answer_cache_$STAMP.dump
ls -la ~/backups/chat_answer_cache_$STAMP.dump | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 3. ลบแถวแคชของคำถามในชุดเท่านั้น =="
docker exec $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 -c \
  "create temporary table _q(q text); \copy _q from '/tmp/q.txt'
   delete from chat_answer_cache c
    where exists (select 1 from _q where c.question_key = md5(btrim(lower(_q.q))));"

echo "== 4. รันชุด 37 ข้อผ่าน /chat-web ในคอนเทนเนอร์ของ image ที่ขึ้นแล้ว =="
cd ~/course-advisor-system
B="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f $R/compose.pin-backend-fix-8c3cfbe.yml"
rm -rf $R/suite-prod && mkdir -p $R/suite-prod && chmod 777 $R/suite-prod
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -e PYTHONPATH=/app/backend -e OUT=/out \
  -v $R/run_suite30.py:/app/eval/run_suite30.py \
  -v $R/suite30.json:/app/eval/suite30.json \
  -v $R/run_suite_in_container.sh:/app/run_suite_in_container.sh \
  -v $R/suite-prod:/out \
  --entrypoint sh backend /app/run_suite_in_container.sh | tail -40

echo "== 5. ยืนยันว่าไม่ได้ตอบจากแคช และแยกบริการขัดข้องออกจากคะแนน =="
echo "  cache_hit ในรอบนี้: $(grep -c cache_hit $R/suite-prod/uvicorn.log 2>/dev/null || echo 0) ครั้ง (ต้องเป็น 0)"
echo "  ValueError ข้ามบริบท: $(grep -c 'different Context' $R/suite-prod/uvicorn.log 2>/dev/null || echo 0) ครั้ง (ต้องเป็น 0)"
echo "  ตัวรันแยก service_unavailable ออกจากคะแนนเนื้อหาให้แล้ว — อ่านบรรทัด"
echo "  'ข้ามเพราะบริการขัดข้อง (skipped)' และ 'บริการมีปัญหา' ในสรุปข้างบน"
echo "  **ห้ามนับข้อที่บริการขัดข้องเป็นเนื้อหาผิด และห้ามแก้ gold เพื่อให้ผ่าน**"
