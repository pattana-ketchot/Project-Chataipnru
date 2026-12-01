#!/bin/bash
# รันชุด 37 ข้อ "โดยปิดแคช" แล้วแยกบริการขัดข้องออกจากคะแนนเนื้อหา
#
#   bash suite37_cacheoff.sh                      # ฐาน production · นับแคชอย่างเดียว
#   bash suite37_cacheoff.sh --db test            # ฐานทดสอบ · นับอย่างเดียว
#   bash suite37_cacheoff.sh --db test --confirm  # ฐานทดสอบ · ลบแคชเป้าหมายแล้วรันชุด
#   bash suite37_cacheoff.sh --confirm            # ฐาน production (ต้องตั้งใจ)
#
# การเลือกแถวแคชใช้ฟังก์ชัน question_key ของแอปเองผ่าน pipeline/mko/cache_rows.py
# **ไม่เดาว่าเป็น md5** (ของจริงคือข้อความคำถามที่ตัดช่องว่าง/วรรคตอนแล้ว lowercase)
#
# ตาราง chat_answer_cache เป็นข้อมูลอนุมานที่ระบบสร้างใหม่เองเมื่อถูกถามซ้ำ การลบจึง
# ไม่ทำให้ข้อมูลต้นทางหาย แต่ยังถือเป็นการเปลี่ยนข้อมูล จึงต้องส่ง --confirm
set -euo pipefail
R=/home/ubuntu/release-fix-8c3cfbe
C=course-advisor-system-postgres-1
DBNAME=course_advisor
CONFIRM=0
while [ $# -gt 0 ]; do
  case "$1" in
    --db) case "${2:-}" in
            test) DBNAME=course_advisor_test ;;
            production) DBNAME=course_advisor ;;
            *) echo "--db รับได้เฉพาะ test หรือ production"; exit 2 ;;
          esac; shift 2 ;;
    --confirm) CONFIRM=1; shift ;;
    *) echo "อาร์กิวเมนต์ไม่รู้จัก: $1"; exit 2 ;;
  esac
done

cd ~/course-advisor-system
B="-f /home/ubuntu/course-advisor-system/docker-compose.prod.yml -f /home/ubuntu/course-advisor-system/docker-compose.staging.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-backend-2fdc6f2.yml -f /home/ubuntu/release-2fdc6f2/compose.pin-frontend-2fdc6f2.yml -f $R/compose.pin-backend-fix-8c3cfbe.yml"
BASEURL=$(docker exec -i course-advisor-system-backend-1 sh -lc 'echo $DATABASE_URL')
URL=$(printf '%s' "$BASEURL" | sed "s|/course_advisor\$|/$DBNAME|")
echo "ฐานข้อมูลเป้าหมาย: $DBNAME"

run_cache_tool() {   # run_cache_tool [อาร์กิวเมนต์เพิ่ม...]
  docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
    -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in \
    -v $R/suite30.json:/app/eval/suite30.json \
    -e PYTHONPATH=/app/backend \
    --entrypoint python backend /app/pipeline_in/mko/cache_rows.py \
    --database-url "$URL" --suite /app/eval/suite30.json "$@"
}

echo "== 1. นับแถวแคชของคำถามในชุด (ไม่เปลี่ยนข้อมูล) =="
# ไม่มี || fallback โดยเจตนา — ถ้าขั้นนี้ล้ม ต้องหยุดและรายงาน ไม่ใช่เปลี่ยนไปโชว์ยอดอื่น
if ! run_cache_tool 2>/tmp/cache_err.txt; then
  echo "** หยุด ** อ่านแถวแคชไม่สำเร็จ — ไม่ถือว่าตรวจผ่าน"
  tail -20 /tmp/cache_err.txt
  exit 1
fi

if [ "$CONFIRM" -ne 1 ]; then
  echo
  echo "ยังไม่ลบอะไร · ส่ง --confirm เพื่อลบแถวแคชเป้าหมายแล้วรันชุด"
  echo "ทางเลือกที่ไม่แตะข้อมูล: รันชุดตามปกติ อ่าน cache_hit จาก timing log"
  echo "  แล้วรันซ้ำเฉพาะข้อที่เป็น cache hit ด้วย --id <ข้อ>"
  exit 0
fi

echo "== 2. สำรองตารางแคชก่อนลบ =="
mkdir -p ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
BK=~/backups/chat_answer_cache_${DBNAME}_$STAMP.dump
docker exec -i $C pg_dump -U postgres -d "$DBNAME" -t chat_answer_cache -Fc > "$BK"
ls -la "$BK" | awk '{print "  " $5 " ไบต์ " $9}'

echo "== 3. ลบแถวแคชเป้าหมาย =="
EXTRA=()
[ "$DBNAME" = "course_advisor" ] && EXTRA+=(--allow-production)
run_cache_tool --delete "${EXTRA[@]+"${EXTRA[@]}"}"

echo "== 4. รันชุด 37 ข้อผ่าน /chat-web =="
rm -rf $R/suite-cacheoff && mkdir -p $R/suite-cacheoff && chmod 777 $R/suite-cacheoff
set +e
docker compose -p course-advisor-system $B run --rm --no-deps -T --quiet-pull \
  -e PYTHONPATH=/app/backend -e OUT=/out -e DATABASE_URL="$URL" \
  -v $R/run_suite30.py:/app/eval/run_suite30.py \
  -v $R/suite30.json:/app/eval/suite30.json \
  -v $R/run_suite_in_container.sh:/app/run_suite_in_container.sh \
  -v $R/suite-cacheoff:/out \
  --entrypoint sh backend /app/run_suite_in_container.sh > $R/suite-cacheoff/run.log 2>&1
SUITE_RC=$?
set -e
sed -n '/ผลของคำขอ/,$p' $R/suite-cacheoff/run.log | head -26 || true
echo "  สถานะออกของตัวรันชุด: $SUITE_RC"

echo "== 5. ยืนยันว่าไม่ได้ตอบจากแคช และไม่มีคำขอล้มกลางสตรีม =="
# ถ้าไม่มีไฟล์ log หรือไฟล์ว่าง ต้องตกเกณฑ์ ไม่ใช่ไปนับเป็น 0 แล้วรายงานว่าผ่าน
# ยอด 0 ที่มาจากไฟล์ที่ไม่มี ไม่ใช่หลักฐานว่าไม่ได้ตอบจากแคช
LOG=$R/suite-cacheoff/uvicorn.log
if [ ! -s "$LOG" ]; then
  echo "** ตก ** ไม่พบ (หรือว่าง) $LOG — ยืนยันไม่ได้ว่าไม่ได้ตอบจากแคช"
  echo "  สถานะออกของตัวรันชุด: $SUITE_RC"
  exit 1
fi
HIT=$(grep -c cache_hit "$LOG" || true)
CTX=$(grep -c "different Context" "$LOG" || true)
HIT=${HIT:-0}; CTX=${CTX:-0}
echo "  ไฟล์ log: $(wc -l < "$LOG") บรรทัด"
echo "  cache_hit = $HIT (ต้องเป็น 0)"
echo "  ValueError ข้ามบริบท = $CTX (ต้องเป็น 0)"
echo
echo "ตัวรันแยก service_unavailable ออกจากคะแนนเนื้อหาให้แล้ว — อ่านบรรทัด"
echo "'ข้ามเพราะบริการขัดข้อง (skipped)' และ 'บริการมีปัญหา' ในสรุปข้างบน"
echo "**ห้ามนับข้อที่บริการขัดข้องเป็นเนื้อหาผิด และห้ามแก้ gold เพื่อให้ผ่าน**"

FAIL=0
[ "$HIT" -eq 0 ] || { echo "** ตก ** ยังมีคำตอบจากแคช $HIT ครั้ง"; FAIL=1; }
[ "$CTX" -eq 0 ] || { echo "** ตก ** พบ ValueError ข้ามบริบท $CTX ครั้ง"; FAIL=1; }
[ "$SUITE_RC" -eq 0 ] || { echo "** ตก ** ตัวรันชุดคืนสถานะ $SUITE_RC"; FAIL=1; }
[ "$FAIL" -eq 0 ] || exit 1
echo "ผ่านเกณฑ์การรันแบบปิดแคช"
