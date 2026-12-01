#!/bin/bash
# สร้าง image ของ release รอบ 15 โดยเริ่มจากโค้ดของ image ที่รัน production แล้วซ้อนเฉพาะ
# ไฟล์ของงานสายนี้ — เพื่อให้ artifact ต่างจาก production เฉพาะสิ่งที่อนุมัติ ไม่พาฟีเจอร์อื่นขึ้นไปด้วย
#
# ที่มาของวิธีนี้: 14 ต.ค. 2569 ตรวจพบว่า image ที่ build จาก working tree ทั้งก้อนมีไฟล์
# ของฟีเจอร์คิวตรวจไฟล์ (crawl_review x3 + staging_store + main.py) ที่ยังไม่เคย deploy
# ติดไปด้วย และมีไฟล์ 40 กว่าไฟล์ที่ต่างกันเพียง CRLF
set -e
R=/home/ubuntu/release-round15
BASE_IMG=${BASE_IMG:-course-advisor-system-backend:fix-8c3cfbe}
TAG=${TAG:-course-advisor-system-backend:adm-round15}

APP_FILES="
backend/app/services/answer_claims.py
backend/app/services/answer_evidence.py
backend/app/services/chat.py
backend/app/services/curriculum_facts.py
backend/app/services/program_match.py
backend/app/services/structured_intent.py
backend/app/services/structured_shadow.py
backend/app/services/tuition.py
backend/app/data/tuition.json
backend/app/schemas/chat.py
llm/prompts.py
"
TEST_FILES="
test_admission_from_db test_answer_claims test_answer_evidence test_audit_fixes_round2
test_chatweb_stream_budget test_model_outage_n1 test_rag_sources_shown
test_rationale_evidence test_sse_format
"

echo "== 1. แปลง CRLF เป็น LF ในโค้ดที่ส่งมาจากเครื่องพัฒนา =="
find $R/src -type f \( -name "*.py" -o -name "*.json" -o -name "*.yml" -o -name "*.sql" -o -name "*.txt" -o -name "Dockerfile" \) -exec sed -i 's/\r$//' {} +
echo "  ไฟล์ที่ยังมี CR: $(grep -rlI $(printf '\r') $R/src | wc -l)"

echo "== 2. ฐาน = โค้ดใน image ที่รัน production =="
rm -rf $R/ctx && mkdir -p $R/ctx
docker run --rm --entrypoint sh "$BASE_IMG" -lc 'cd /app && tar cf - --exclude=__pycache__ backend llm' | tar xf - -C $R/ctx
echo "  $(find $R/ctx -type f | wc -l) ไฟล์"

echo "== 3. ซ้อนเฉพาะไฟล์ของงานสายนี้ =="
cd $R/src
for f in $APP_FILES; do cp "$f" "$R/ctx/$f"; echo "  $f"; done
for t in $TEST_FILES; do cp "backend/tests/$t.py" "$R/ctx/backend/tests/$t.py"; done
echo "  ชุดทดสอบ $(echo $TEST_FILES | wc -w) ไฟล์"

echo "== 4. build =="
cd $R/ctx
docker build -f backend/Dockerfile -t "$TAG" . > $R/raw/01-build-backend.log 2>&1
docker image inspect "$TAG" --format "  image_id = {{.Id}}"

echo "== 5. ไฟล์ที่ต่างจาก image ที่รัน production (ต้องมีเฉพาะรายการข้างบน) =="
docker run --rm --entrypoint sh "$BASE_IMG" -lc 'cd /app && find backend llm -type f -not -path "*__pycache__*" | sort | xargs md5sum' > $R/raw/md5-base.txt
docker run --rm --entrypoint sh "$TAG" -lc 'cd /app && find backend llm -type f -not -path "*__pycache__*" | sort | xargs md5sum' > $R/raw/md5-new.txt
diff $R/raw/md5-base.txt $R/raw/md5-new.txt | grep "^[<>]" | awk '{print $3}' | sort -u | sed 's/^/  /'
echo "  รวม $(diff $R/raw/md5-base.txt $R/raw/md5-new.txt | grep '^[<>]' | awk '{print $3}' | sort -u | wc -l) ไฟล์"
