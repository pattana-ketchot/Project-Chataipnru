#!/usr/bin/env bash
#
# ตรวจว่าไฟล์ "ในอิมเมจ" ตรงกับไฟล์ในชุดปล่อยจริง
#
# ใช้:
#   ./verify_image_files.sh <ชื่ออิมเมจ> [ไฟล์บันทึกผล]
#
# ทำไมต้องตรวจในอิมเมจ ไม่ใช่แค่ดูว่า build สำเร็จ
# ------------------------------------------------
# `docker build` สำเร็จไม่ได้แปลว่าไฟล์ที่เราตั้งใจซ้อนเข้าไปถูกตัว — COPY ผิดพาธ
# ชั้นแคชเก่า หรือ build context ผิดโฟลเดอร์ ล้วนทำให้ได้อิมเมจที่ "สร้างผ่าน"
# แต่ข้างในยังเป็นโค้ดเดิม · ด่านนี้จึงอ่าน hash จากในอิมเมจที่ build เสร็จแล้วจริง ๆ
#
# ตัดสินด้วย exit status ของ sha256sum -c ไม่ใช่การ grep หาคำว่า FAILED
# เพราะข้อความของเครื่องมือเปลี่ยนตามภาษา/รุ่นได้ แต่ exit status ไม่เปลี่ยน
set -euo pipefail

IMAGE=${1:?ต้องระบุชื่ออิมเมจ}
OUTFILE=${2:-}
HERE="$(cd "$(dirname "$0")" && pwd)"
SUMS="$HERE/backend-release/SHA256SUMS"

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }

[ -s "$SUMS" ] || die "ไม่พบ $SUMS"

# แปลงรายการในชุด (files/<ชื่อ>) เป็นพาธจริงในอิมเมจ
declare -A DEST=(
  [missed_questions.py]=/app/backend/app/services/missed_questions.py
  [site.py]=/app/backend/app/api/routes/site.py
  [site_admin.py]=/app/backend/app/api/routes/site_admin.py
  [web_compat.py]=/app/backend/app/api/routes/web_compat.py
  [test_missed_questions.py]=/app/backend/tests/test_missed_questions.py
  [test_answer_feedback.py]=/app/backend/tests/test_answer_feedback.py
  [013_missed_questions.sql]=/app/db/migrations/013_missed_questions.sql
  [013_missed_questions_down.sql]=/app/db/migrations/rollback/013_missed_questions_down.sql
)

expected=""
while read -r sum path; do
  name=$(basename "${path#\*}")
  target=${DEST[$name]:-}
  [ -n "$target" ] || die "ไม่รู้ว่าจะเทียบ $name กับพาธไหนในอิมเมจ"
  expected+="${sum}  ${target}"$'\n'
done < "$SUMS"

echo "ตรวจไฟล์ในอิมเมจ $IMAGE"
printf '%s' "$expected" | sed 's/^/  คาดว่า /'

# ส่งรายการ hash เข้าไปให้ sha256sum -c ตรวจในคอนเทนเนอร์เอง
# --entrypoint '' เพราะอิมเมจนี้ตั้ง entrypoint ไว้รันเซิร์ฟเวอร์
result=$(printf '%s' "$expected" | docker run --rm -i --entrypoint sh "$IMAGE" -c 'sha256sum -c -' 2>&1) && status=0 || status=$?

echo "$result" | sed 's/^/  /'
[ -n "$OUTFILE" ] && printf '%s\n' "$result" > "$OUTFILE"

[ "$status" -eq 0 ] || die "ไฟล์ในอิมเมจไม่ตรงกับชุดปล่อย (sha256sum -c คืนสถานะ $status)"
echo "ไฟล์ในอิมเมจตรงกับชุดปล่อยครบทุกไฟล์"
