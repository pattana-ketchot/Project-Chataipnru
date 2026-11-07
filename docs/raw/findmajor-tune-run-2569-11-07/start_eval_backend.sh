#!/usr/bin/env bash
# ตั้งหลังบ้านชั่วคราวที่ชี้ไปฐานทดสอบ course_advisor_test — ไม่แตะคอนเทนเนอร์ production
set -euo pipefail

BASE=/home/ubuntu/findmajor-eval-2569-11-07
IMG=$(docker inspect course-advisor-system-backend-1 --format '{{.Config.Image}}')
echo "อิมเมจเดียวกับ production: $IMG"

# คัดลอก env ของ production ทั้งชุด แล้วเปลี่ยนเฉพาะชื่อฐานข้อมูล
docker inspect course-advisor-system-backend-1 \
  --format '{{range .Config.Env}}{{println .}}{{end}}' \
  | grep -vE '^(PATH|PYTHON|LANG|GPG_KEY|HOSTNAME)=' \
  | grep -v '^$' > "$BASE/test.env.raw"

python3 - "$BASE/test.env.raw" "$BASE/test.env" <<'PY'
import sys, re
src, dst = sys.argv[1], sys.argv[2]
out = []
for line in open(src, encoding='utf-8'):
    line = line.rstrip('\n')
    if line.startswith('DATABASE_URL='):
        line = re.sub(r'/course_advisor(\b|$)', '/course_advisor_test', line)
    out.append(line)
open(dst, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
PY

echo "DATABASE_URL ที่จะใช้:"
grep '^DATABASE_URL=' "$BASE/test.env" | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'

docker rm -f cas-findmajor-eval-backend >/dev/null 2>&1 || true
docker run -d --name cas-findmajor-eval-backend \
  --network course-advisor-system_default \
  --env-file "$BASE/test.env" \
  -v "$BASE/eval:/app/eval" \
  "$IMG" >/dev/null

for i in $(seq 1 20); do
  sleep 3
  if docker exec cas-findmajor-eval-backend python -c "
import httpx,sys
try:
    r=httpx.get('http://127.0.0.1:8000/health',timeout=10)
    sys.exit(0 if r.status_code==200 else 1)
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    echo "หลังบ้านทดสอบพร้อมแล้ว (รอบที่ $i)"
    break
  fi
  [ "$i" = 20 ] && { echo "หลังบ้านทดสอบไม่พร้อม"; docker logs --tail 30 cas-findmajor-eval-backend; exit 1; }
done

echo "--- ยืนยันว่าชี้ฐานทดสอบจริง ---"
docker exec cas-findmajor-eval-backend python -c "
import httpx
r = httpx.get('http://127.0.0.1:8000/site/courses', timeout=30).json()
print('site/courses คืนมา', len(r.get('courses') or []), 'แถว')
"
docker exec cas-findmajor-eval-backend printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
echo "--- คอนเทนเนอร์ production ยังอยู่เหมือนเดิม ---"
docker ps --filter name=course-advisor-system-backend-1 --format '{{.Names}} {{.Status}}'
