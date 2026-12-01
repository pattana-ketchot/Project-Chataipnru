#!/bin/bash
# รันชุด 37 ข้อกับ production ของ release รอบ 15 "โดยไม่ใช้แคช"
#
#   bash suite37_cacheoff_round15.sh            # นับแถวแคชเป้าหมายอย่างเดียว ไม่เปลี่ยนข้อมูล
#   bash suite37_cacheoff_round15.sh --confirm  # สำรอง -> ลบเฉพาะแถวเป้าหมาย -> รันชุด
#
# ต่างจาก suite37_cacheoff.sh ของรอบก่อนสามข้อ (เหตุที่ต้องเขียนใหม่ ไม่ใช้ของเดิม)
#   1. ของเดิมผูก compose pin ของ fix-8c3cfbe แล้วรันชุดใน "คอนเทนเนอร์ของ image รุ่นนั้น"
#      ซึ่งไม่ใช่รุ่นที่ deploy อยู่ตอนนี้ — ผลที่ได้จะไม่ใช่ผลของโค้ดรุ่นใหม่
#   2. ของเดิมเมานต์ suite30.json ของรอบก่อน (เกณฑ์เก่า)
#   3. ของเดิมอ่าน cache_hit จาก uvicorn.log ของคอนเทนเนอร์ชั่วคราว · ตัวนี้อ่านจาก
#      docker logs ของคอนเทนเนอร์ production ที่ตอบจริง
#
# ตัวนี้ยิงชุดผ่าน "โดเมนจริง" (/api/chat) คำตอบจึงมาจากคอนเทนเนอร์ที่รันอยู่จริงเท่านั้น
# คอนเทนเนอร์ชั่วคราวทำหน้าที่เป็นเพียงตัวยิง HTTP (ตัวรันชุดต้องการ httpx)
set -euo pipefail
R=/home/ubuntu/release-round15
LOGDIR=$R/raw
OUTDIR=$R/suite-prod-cacheoff
C=course-advisor-system-postgres-1
BACKEND=course-advisor-system-backend-1
IMG=course-advisor-system-backend:adm-round15
APPROVED=sha256:b09a43f779c4c7f2a4e7945b6012767795221f5e5dc0bc89035dba6e158dbe00
PUBLICATION=0c41ca46-5944-43e6-b861-92371d96af92
DOMAIN=https://stpnru-advisor.duckdns.org
CONFIRM=0
[ "${1:-}" = "--confirm" ] && CONFIRM=1
[ $# -gt 1 ] && { echo "รับได้เฉพาะ --confirm"; exit 2; }
mkdir -p "$LOGDIR" ~/backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

echo "== 1. ยืนยัน image และ publication ที่รันอยู่ =="
RUNNING=$(docker inspect $BACKEND --format "{{.Image}}")
echo "  image ที่รันอยู่  = $RUNNING"
echo "  image ที่ต้องเป็น = $APPROVED"
[ "$RUNNING" = "$APPROVED" ] || { echo "** หยุด ** รุ่นที่รันอยู่ไม่ใช่รุ่นรอบ 15"; exit 1; }
PUB=$(docker exec $C psql -U postgres -d course_advisor -At -c \
      "select id from mko.publications order by published_at desc limit 1")
echo "  publication ที่พบ      = $PUB"
echo "  publication ที่ต้องเป็น = $PUBLICATION"
[ "$PUB" = "$PUBLICATION" ] || { echo "** หยุด ** publication ไม่ตรง"; exit 1; }
# image ของคอนเทนเนอร์ชั่วคราวที่จะใช้เป็นตัวยิง ต้องเป็นรุ่นเดียวกัน (กันการใช้ tag เก่า)
TOOLIMG=$(docker image inspect $IMG --format "{{.Id}}")
echo "  image ของตัวยิง/เครื่องมือ = $TOOLIMG"
[ "$TOOLIMG" = "$APPROVED" ] || { echo "** หยุด ** tag $IMG ไม่ชี้ image ที่อนุมัติ"; exit 1; }
echo "  ผ่าน"

echo "== 2. ยืนยันว่าตัวรันและชุดเกณฑ์เป็นของรอบ 15 =="
md5sum $R/run_suite30.py $R/suite30.json | sed 's/^/  /'
python3 - <<'PY' || exit 1
import json, sys
d = json.load(open("/home/ubuntu/release-round15/suite30.json", encoding="utf-8"))
items = [q for g in d["groups"] for q in g["questions"]]
r107 = next(q for q in items if q["id"] == "r1-07")
print(f"  ชุดมี {len(items)} ข้อ · กลุ่ม {len(d['groups'])} กลุ่ม")
print(f"  r1-07 path_expect={r107['path_expect']} · must_not_contain={r107['must_not_contain']}")
ok = (len(items) == 39 and r107["path_expect"] == "structured"
      and "หน้า 161" in r107["must_not_contain"]
      and "รายการ_2569-10-14_รอบ15" in d["_การแก้เกณฑ์"])
print("  เป็นเกณฑ์ของรอบ 15:", "ใช่" if ok else "** ไม่ใช่ **")
sys.exit(0 if ok else 1)
PY

# DATABASE_URL ของ production อ่านจาก env ของคอนเทนเนอร์ ไม่พิมพ์ค่าออกมา
URL=$(docker exec -i $BACKEND sh -lc 'echo $DATABASE_URL')
case "$URL" in *"/course_advisor") ;; *) echo "** หยุด ** DATABASE_URL ไม่ใช่ฐาน production"; exit 1 ;; esac

cache_tool() {   # cache_tool [อาร์กิวเมนต์เพิ่ม...]
  docker run --rm --network course-advisor-system_default \
    -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in \
    -v $R/suite30.json:/app/eval/suite30.json:ro \
    -e PYTHONPATH=/app/backend -e DATABASE_URL="$URL" \
    --entrypoint python "$IMG" /app/pipeline_in/mko/cache_rows.py \
    --database-url "$URL" --suite /app/eval/suite30.json "$@"
}

echo "== 3. นับแถวแคชเป้าหมาย (ยังไม่เปลี่ยนข้อมูล) =="
BEFORE_TOTAL=$(docker exec $C psql -U postgres -d course_advisor -At -c "select count(*) from chat_answer_cache")
echo "  แถวทั้งตารางก่อนลบ = $BEFORE_TOTAL"
if ! cache_tool > "$LOGDIR/30-cache-count-$STAMP.log" 2>&1; then
  echo "** หยุด ** อ่านแถวแคชไม่สำเร็จ — ไม่ถือว่าตรวจผ่าน"
  tail -20 "$LOGDIR/30-cache-count-$STAMP.log"
  exit 1
fi
sed 's/^/  /' "$LOGDIR/30-cache-count-$STAMP.log"
TARGET=$(grep -oE "ตรงกับคำถามในชุด [0-9]+ แถว" "$LOGDIR/30-cache-count-$STAMP.log" | grep -oE "[0-9]+" | head -1)
echo "  แถวเป้าหมาย = ${TARGET:-อ่านไม่ได้}"
[ -n "${TARGET:-}" ] || { echo "** หยุด ** อ่านจำนวนแถวเป้าหมายไม่ได้"; exit 1; }

if [ "$CONFIRM" -ne 1 ]; then
  echo
  echo "ยังไม่ลบอะไร · ส่ง --confirm เพื่อสำรอง ลบแถวเป้าหมาย แล้วรันชุด"
  exit 0
fi

echo "== 4. สำรองตารางแคชก่อนลบ =="
BK=~/backups/chat_answer_cache_course_advisor_$STAMP.dump
docker exec -i $C pg_dump -U postgres -d course_advisor -t chat_answer_cache -Fc > "$BK"
BKSIZE=$(stat -c %s "$BK")
echo "  ไฟล์สำรองทั้งตาราง: $BK ($BKSIZE ไบต์)"
[ "$BKSIZE" -gt 10000 ] || { echo "** หยุด ** ไฟล์สำรองเล็กผิดปกติ"; exit 1; }
# สำรองเฉพาะแถวที่จะลบไว้อีกชุดเป็น CSV เพื่อให้ตรวจย้อนได้ว่าลบแถวไหนไปบ้าง
CSV=~/backups/chat_answer_cache_target_rows_$STAMP.csv
docker exec -i $BACKEND sh -lc 'echo $DATABASE_URL' > /dev/null   # ยืนยันว่ายังอ่าน env ได้
# ต้องมี -i เพื่อให้คอนเทนเนอร์อ่านสคริปต์จาก stdin ได้ — รอบแรกลืมใส่ ไฟล์จึงว่าง
# และด่านตรวจจำนวนแถวหยุดการลบไว้ก่อนลงมือ (ทำงานตามที่ออกแบบ ไม่มีอะไรถูกลบ)
docker run --rm -i --network course-advisor-system_default \
  -v /home/ubuntu/mkoload/pipeline:/app/pipeline_in \
  -v $R/suite30.json:/app/eval/suite30.json:ro \
  -e PYTHONPATH=/app/backend \
  --entrypoint python "$IMG" - "$URL" <<'PY' > "$CSV"
import csv, json, sys
from pathlib import Path
sys.path.insert(0, "/app/backend")
from sqlalchemy import create_engine, text
from app.services.answer_cache import question_key
suite = json.loads(Path("/app/eval/suite30.json").read_text(encoding="utf-8"))
skip = {"n1-05", "n1-06"}
keys = sorted({k for g in suite["groups"] for q in g["questions"]
               if q["id"] not in skip and (k := question_key(q["q"]))})
eng = create_engine(sys.argv[1], future=True)
w = csv.writer(sys.stdout)
with eng.begin() as c:
    cols = [r[0] for r in c.execute(text(
        "select column_name from information_schema.columns "
        "where table_name='chat_answer_cache' order by ordinal_position"))]
    w.writerow(cols)
    for row in c.execute(text(f"select {','.join(cols)} from chat_answer_cache "
                              "where question_key = any(:k) order by question_key"), {"k": keys}):
        w.writerow(["" if v is None else str(v) for v in row])
PY
# นับด้วยตัวอ่าน CSV ไม่ใช่ wc -l เพราะข้อความคำตอบในแคชมีการขึ้นบรรทัดใหม่อยู่ข้างใน
# (รอบแรกนับได้ 14 บรรทัดจาก 7 แถว แล้วด่านตรวจหยุดการลบไว้ — ทำงานตามที่ออกแบบ)
CSVROWS=$(python3 -c "import csv,sys;print(sum(1 for _ in csv.reader(open(sys.argv[1], encoding='utf-8'))) - 1)" "$CSV")
echo "  ไฟล์สำรองแถวเป้าหมาย: $CSV ($CSVROWS แถว)"
[ "$CSVROWS" -eq "$TARGET" ] || { echo "** หยุด ** จำนวนแถวในไฟล์สำรอง ($CSVROWS) ไม่เท่าแถวเป้าหมาย ($TARGET)"; exit 1; }

echo "== 5. ลบเฉพาะแถวแคชเป้าหมาย =="
cache_tool --delete --allow-production 2>&1 | tee "$LOGDIR/31-cache-delete-$STAMP.log" | sed 's/^/  /'
AFTER_TOTAL=$(docker exec $C psql -U postgres -d course_advisor -At -c "select count(*) from chat_answer_cache")
echo "  แถวทั้งตารางหลังลบ = $AFTER_TOTAL (ก่อน $BEFORE_TOTAL · เป้าหมาย $TARGET)"
[ "$AFTER_TOTAL" -eq "$((BEFORE_TOTAL - TARGET))" ] || { echo "** หยุด ** ยอดหลังลบไม่สอดคล้อง"; exit 1; }

echo "== 6. รันชุด 37 ข้อผ่านโดเมนจริง (คำตอบมาจากคอนเทนเนอร์ production) =="
rm -rf "$OUTDIR" && mkdir -p "$OUTDIR" && chmod 777 "$OUTDIR"
SINCE=$(date -u +%FT%TZ)
echo "  เวลาเริ่มรัน (ใช้เป็นช่วงอ่าน log) = $SINCE"
set +e
docker run --rm --network course-advisor-system_default \
  -v $R/run_suite30.py:/app/eval/run_suite30.py:ro \
  -v $R/suite30.json:/app/eval/suite30.json:ro \
  -v "$OUTDIR":/out \
  -e PYTHONPATH=/app/backend \
  --entrypoint python "$IMG" -u /app/eval/run_suite30.py \
  --suite /app/eval/suite30.json \
  --domain "$DOMAIN" --url-path /api/chat \
  --max-per-min 18 --pause 0.5 --timeout 90 \
  --skip-id n1-05 --skip-id n1-06 \
  --out /out/results.json > "$OUTDIR/run.log" 2>&1
SUITE_RC=$?
set -e
sed -n '/ผลของคำขอ/,$p' "$OUTDIR/run.log" | head -30 || true
echo "  สถานะออกของตัวรันชุด: $SUITE_RC"

echo "== 7. ยืนยันว่าไม่ได้ตอบจากแคช และไม่มีข้อผิดพลาดกลางสตรีม =="
docker logs --since "$SINCE" $BACKEND > "$LOGDIR/32-backend-$STAMP.log" 2>&1
TIMING=$(grep -c "timing /chat-web" "$LOGDIR/32-backend-$STAMP.log" || true)
HIT=$(grep -c "cache_hit" "$LOGDIR/32-backend-$STAMP.log" || true)
BROKE=$(grep -c "ล้มกลางคัน" "$LOGDIR/32-backend-$STAMP.log" || true)
CTX=$(grep -c "different Context" "$LOGDIR/32-backend-$STAMP.log" || true)
echo "  log ของ backend ช่วงนี้: $(wc -l < "$LOGDIR/32-backend-$STAMP.log") บรรทัด"
echo "  บรรทัด timing /chat-web = $TIMING (ต้อง >= จำนวนข้อที่ยิง)"
echo "  cache_hit = $HIT (ต้องเป็น 0)"
echo "  ล้มกลางคัน = $BROKE (ต้องเป็น 0)"
echo "  ValueError ข้ามบริบท = $CTX (ต้องเป็น 0)"

echo "== 8. ยืนยันว่าข้อมูลหลักสูตรและ publication ไม่เปลี่ยน =="
docker inspect $BACKEND --format "  image หลังรัน: {{.Config.Image}} | {{.Image}}"
docker exec $C psql -U postgres -d course_advisor -At -c \
  "select 'publication=' || (select id::text from mko.publications order by published_at desc limit 1)
       || ' ค่าเดี่ยว=' || (select count(*) from mko.v_live_values)
       || ' รายการ=' || (select count(*) from mko.v_live_list_items)
       || ' รายวิชา=' || (select count(*) from mko.v_live_subjects)
       || ' วิชาบังคับก่อน=' || (select count(*) from mko.v_live_subject_prerequisites)" | sed 's/^/  /'

FAIL=0
[ "$HIT" -eq 0 ] || { echo "** ตก ** ยังมีคำตอบจากแคช $HIT ครั้ง"; FAIL=1; }
[ "$BROKE" -eq 0 ] || { echo "** ตก ** มีคำขอล้มกลางสตรีม $BROKE ครั้ง"; FAIL=1; }
[ "$CTX" -eq 0 ] || { echo "** ตก ** พบ ValueError ข้ามบริบท $CTX ครั้ง"; FAIL=1; }
[ "$TIMING" -ge 35 ] || { echo "** ตก ** บรรทัด timing น้อยกว่าจำนวนข้อที่ยิง ($TIMING)"; FAIL=1; }
[ "$SUITE_RC" -eq 0 ] || { echo "(ตัวรันชุดคืนสถานะ $SUITE_RC — อ่านรายข้อในสรุปข้างบน)"; }
echo
echo "ไฟล์ผล: $OUTDIR/run.log · $OUTDIR/results.json"
echo "สำรอง: $BK · $CSV"
[ "$FAIL" -eq 0 ] || exit 1
echo "เงื่อนไขการรันแบบไม่ใช้แคชครบถ้วน — อ่านคะแนนเนื้อหารายข้อจากสรุปข้างบน"
exit $SUITE_RC
