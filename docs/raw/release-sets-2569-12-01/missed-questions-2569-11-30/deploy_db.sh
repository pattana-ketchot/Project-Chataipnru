#!/usr/bin/env bash
#
# ขั้นที่ 1 ของ 3 — สร้างตาราง public.missed_questions บนฐาน production (migration 013)
#
# ใช้ (รันบนเซิร์ฟเวอร์):
#   cd /home/ubuntu/release-missed-questions-2569-11-30 && MIGRATE_YES=1 ./deploy_db.sh
#
# รันก่อน deploy_backend.sh · เป็นการ "เพิ่มตารางใหม่" อย่างเดียว ไม่แตะตารางหรือข้อมูลเดิม
# โค้ดรุ่นที่รันอยู่ไม่รู้จักตารางนี้ จึงไม่มีผลกับระบบจนกว่า backend รุ่นใหม่จะขึ้น
# ทุกคำสั่งอยู่ในทรานแซกชันเดียว ล้มกลางทาง = ฐานไม่ถูกแก้
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PG=course-advisor-system-postgres-1
DB=${DB:-course_advisor}
OUT="$HERE/db-run-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }
qa() { docker exec "$PG" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 "$@"; }

[ -s "$HERE/sql/013_missed_questions.sql" ] || die "ไม่พบไฟล์ migration"
( cd "$HERE/sql" && sha256sum -c SHA256SUMS ) || die "ไฟล์ SQL ไม่ตรงกับที่บันทึกไว้"

echo "[1/4] สภาพก่อนรัน"
qa -tAc "select 'migrations: ' || string_agg(version, ', ' order by version) from mko.schema_migrations" | tee "$OUT/before.txt"
qa -tAc "select 'ตาราง missed_questions: ' || coalesce(to_regclass('public.missed_questions')::text, 'ยังไม่มี')" | tee -a "$OUT/before.txt"
qa -tAc "select 'role advisor_api: ' || case when exists (select 1 from pg_roles where rolname='advisor_api') then 'มี' else 'ไม่มี' end" | tee -a "$OUT/before.txt"
grep -q "role advisor_api: มี" "$OUT/before.txt" || die "ไม่พบ role advisor_api — backend จะเขียนตารางใหม่ไม่ได้"
qa -tAc "select 'จำนวนตารางใน public/mko/web: ' || count(*) from information_schema.tables where table_schema in ('public','mko','web')" | tee "$OUT/tables-before.txt"

echo
echo "[2/4] รัน migration 013"
[ "${MIGRATE_YES:-0}" = "1" ] || die "ต้องตั้ง MIGRATE_YES=1 เพื่อยืนยันว่าจะแก้ฐาน production"
docker exec -i "$PG" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 \
  < "$HERE/sql/013_missed_questions.sql" > "$OUT/migration.txt" 2>&1 \
  || { cat "$OUT/migration.txt"; die "migration ล้ม — ฐานไม่ถูกแก้ (ทุกคำสั่งอยู่ในทรานแซกชันเดียว)"; }
cat "$OUT/migration.txt"

echo
echo "[3/4] ตรวจโครงสร้างและสิทธิ์"
qa -tAc "select column_name || ' ' || data_type || ' null=' || is_nullable from information_schema.columns where table_schema='public' and table_name='missed_questions' order by ordinal_position" | tee "$OUT/cols-after.txt"
[ "$(wc -l < "$OUT/cols-after.txt")" -eq 4 ] || die "คอลัมน์ไม่ครบ 4"
qa -tAc "select grantee || ': ' || string_agg(privilege_type, ',' order by privilege_type) from information_schema.role_table_grants where table_schema='public' and table_name='missed_questions' and grantee='advisor_api' group by grantee" | tee "$OUT/grants-after.txt"
grep -q "advisor_api: DELETE,INSERT,SELECT" "$OUT/grants-after.txt" || die "สิทธิ์ของ advisor_api ไม่ตรงที่ตั้งใจ"
qa -tAc "select 'บันทึกเลขรุ่น: ' || count(*) from mko.schema_migrations where version='013_missed_questions'" | tee -a "$OUT/grants-after.txt"

echo
echo "[4/4] ลองเขียน อ่าน ลบ ด้วยสิทธิ์ของ backend แล้วยกเลิกทั้งหมด (ไม่ทิ้งแถวไว้)"
docker exec -i "$PG" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 -tA <<'SQL' | tee "$OUT/probe.txt" || die "role advisor_api ใช้ตารางใหม่ไม่ได้"
BEGIN;
SET LOCAL ROLE advisor_api;
INSERT INTO public.missed_questions (kind, question) VALUES ('not_found', 'แถวทดสอบของ deploy_db.sh');
SELECT 'อ่านได้ ' || count(*) || ' แถว' FROM public.missed_questions WHERE question = 'แถวทดสอบของ deploy_db.sh';
DELETE FROM public.missed_questions WHERE created_at < now() - make_interval(days => 90);
ROLLBACK;
SQL
qa -tAc "select 'แถวในตารางหลังตรวจ: ' || count(*) from public.missed_questions" | tee -a "$OUT/probe.txt"
qa -tAc "select 'จำนวนตารางใน public/mko/web: ' || count(*) from information_schema.tables where table_schema in ('public','mko','web')" | tee "$OUT/tables-after.txt"

echo
echo "เสร็จขั้นที่ 1 — ต่อด้วย ./deploy_backend.sh"
echo "ถ้าต้องย้อนฐาน:  ROLLBACK_DB_YES=1 ./rollback_db.sh   (ข้อมูลในตารางนี้หายถาวร)"
