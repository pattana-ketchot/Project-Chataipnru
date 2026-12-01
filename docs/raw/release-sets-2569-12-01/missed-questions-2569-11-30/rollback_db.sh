#!/usr/bin/env bash
#
# ย้อน migration 013 — ลบตาราง public.missed_questions (คำถามที่เก็บไว้หายถาวร)
#
# ใช้ (รันบนเซิร์ฟเวอร์):
#   cd /home/ubuntu/release-missed-questions-2569-11-30 && ROLLBACK_DB_YES=1 ./rollback_db.sh
#
# ย้อน backend ก่อน (./rollback_backend.sh) แล้วค่อยย้อนฐาน
# ถ้าย้อนฐานก่อน backend รุ่นใหม่ยังทำงานได้ (กลืนข้อผิดพลาดของตารางนี้ไว้) แต่จะไม่มีอะไรถูกเก็บ
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PG=course-advisor-system-postgres-1
DB=${DB:-course_advisor}
OUT="$HERE/db-rollback-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }
qa() { docker exec "$PG" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 "$@"; }

echo "[1/2] สภาพก่อนย้อน"
qa -tAc "select 'แถวที่จะหาย: ' || count(*) from public.missed_questions" | tee "$OUT/before.txt"
echo "  อิมเมจ backend ที่รันอยู่: $(docker inspect course-advisor-system-backend-1 --format '{{.Config.Image}}')"

echo
echo "[2/2] ลบตาราง"
[ "${ROLLBACK_DB_YES:-0}" = "1" ] || die "ต้องตั้ง ROLLBACK_DB_YES=1 เพื่อยืนยัน"
docker exec -i "$PG" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 \
  < "$HERE/sql/013_missed_questions_down.sql" 2>&1 | tee "$OUT/rollback.txt"
qa -tAc "select 'ตาราง missed_questions: ' || coalesce(to_regclass('public.missed_questions')::text, 'ไม่มีแล้ว')" | tee -a "$OUT/rollback.txt"
