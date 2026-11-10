#!/usr/bin/env bash
#
# ปล่อยตัวแก้การจับคู่การ์ดสาขา — ส่วน backend เท่านั้น
#
# ใช้ (รันบนเซิร์ฟเวอร์):
#   cd /home/ubuntu/release-card-link-2569-11-10 && ./deploy_backend.sh
#
# วิธี: build อิมเมจใหม่โดย **ซ้อนไฟล์ทับอิมเมจที่ production ใช้อยู่**
# (tuition-compare-2569-11-03) ไม่ build จากซอร์สทั้งก้อน เพราะที่ทำงานยังมีงานค้าง
# ที่ยังไม่ได้ปล่อย — ถ้า build ทั้งก้อน งานค้างเหล่านั้นจะขึ้นไปด้วยโดยไม่มีใครตั้งใจ
#
# **scp ไฟล์แล้ว restart ไม่พอ** คอนเทนเนอร์รันโค้ดจากในอิมเมจ ต้อง build ใหม่
# และต้องตรวจในคอนเทนเนอร์ที่รันจริงว่าได้ไฟล์ใหม่แล้ว
#
# รอบนี้ **ไม่แตะข้อมูล ไม่มี migration และไม่มีงานหน้าเว็บ** จึงไม่ build/deploy frontend
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REL=${REL:-/home/ubuntu/release-card-link-2569-11-10}
BASE_IMAGE=course-advisor-system-backend:tuition-compare-2569-11-03
NEW_IMAGE=course-advisor-system-backend:cardlink-2569-11-10
SERVICE_FILE=/app/backend/app/services/web_compat.py
STAGED_FILE="$REL/stage/backend/app/services/web_compat.py"
PROJ=/home/ubuntu/course-advisor-system
OUT="$REL/deploy-$(date +%Y%m%d-%H%M%S)"
HEALTH_DEADLINE=${HEALTH_DEADLINE:-30}

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }

[ -f "$STAGED_FILE" ]   || die "ไม่พบไฟล์ที่จะซ้อน $STAGED_FILE"
[ -f "$REL/Dockerfile" ] || die "ไม่พบ $REL/Dockerfile"
[ -f "$REL/compose-args.txt" ] || die "ไม่พบ $REL/compose-args.txt"
for helper in verify_image_files.sh healthcheck.sh rollback_backend.sh; do
  [ -x "$HERE/$helper" ] || die "ไม่พบหรือรันไม่ได้: $HERE/$helper"
done
mkdir -p "$OUT"
STATUS="$OUT/health-status.txt"
echo "บันทึกผลของรอบนี้ไว้ที่ $OUT"

# ── 0. ไฟล์ในชุดต้องตรงกับที่ตรวจไว้ ───────────────────────────────────
echo
echo "[0/7] ตรวจไฟล์ในชุดด้วย SHA-256"
# ตัดสินจาก **exit status ของ pipeline** ไม่ใช่จากข้อความ FAILED/OK ที่พิมพ์ออกมา
#
# ข้อความขึ้นกับภาษาและรุ่นของ coreutils ส่วนสถานะไม่ขึ้น · `sha256sum -c` คืนสถานะ
# ไม่เป็นศูนย์ทั้งกรณี hash ไม่ตรง และกรณีไฟล์ในรายการอ่านไม่ได้หรือหายไป
# ใต้ `pipefail` สถานะของ pipeline คือสถานะของ `sha256sum -c` (ส่วน `tee` คืน 0)
# เก็บสถานะไว้ในตัวแปรเพื่อให้ `set -e` ไม่จบสคริปต์ก่อนที่จะได้แจ้งเหตุผล
# สถานะไม่เป็นศูนย์ = **หยุดเสมอ** ไม่มีทางผ่านด้วยการอ่านข้อความ
verify_status=0
( cd "$REL" && sha256sum -c SHA256SUMS ) | tee "$OUT/files-verify.txt" || verify_status=$?
[ "$verify_status" = "0" ] \
  || die "ไฟล์ในชุดไม่ตรงกับ SHA256SUMS (สถานะ $verify_status) — ดู $OUT/files-verify.txt"

# ── 1. อิมเมจฐานต้องเป็นตัวที่รันอยู่จริง ───────────────────────────────
echo
echo "[1/7] ตรวจอิมเมจฐาน"
running=$(docker inspect course-advisor-system-backend-1 --format '{{.Config.Image}}')
echo "  อิมเมจที่รันอยู่      : $running"
echo "  อิมเมจฐานที่จะซ้อนทับ : $BASE_IMAGE"
[ "$running" = "$BASE_IMAGE" ] \
  || die "อิมเมจที่รันอยู่ไม่ตรงกับฐานของชุดนี้ — ต้องสร้างชุดใหม่จากอิมเมจที่รันจริง"
docker inspect "$BASE_IMAGE" --format '{{.Id}}' | tee "$OUT/base-image-id.txt"

# ── 2. build อิมเมจใหม่ ────────────────────────────────────────────────
echo
echo "[2/7] build อิมเมจ $NEW_IMAGE"
if ! docker build -t "$NEW_IMAGE" "$REL" 2>&1 | tail -5 | tee "$OUT/build.log"; then
  die "build อิมเมจไม่สำเร็จ — ดู $OUT/build.log"
fi
docker inspect "$NEW_IMAGE" --format '{{.Id}}' | tee "$OUT/new-image-id.txt"

# ── 3. ไฟล์ในอิมเมจใหม่ต้องเป็นไฟล์ของชุดนี้ และไฟล์อื่นต้องไม่เปลี่ยน ──
echo
echo "[3/7] ตรวจไฟล์ในอิมเมจใหม่"
want=$(sha256sum "$STAGED_FILE" | cut -d' ' -f1)
got=$(docker run --rm --entrypoint sha256sum "$NEW_IMAGE" "$SERVICE_FILE" | cut -d' ' -f1)
echo "  $SERVICE_FILE"
echo "     คาด $want"
echo "     ได้  $got"
[ "$want" = "$got" ] || die "ไฟล์ในอิมเมจไม่ตรงกับชุดที่ตรวจไว้"

list_app_hashes() {  # list_app_hashes <อิมเมจ>
  docker run --rm --entrypoint sh "$1" -c \
    'cd /app/backend && find app -type f \( -name "*.py" -o -name "*.json" \) | sort | xargs sha256sum'
}
list_app_hashes "$BASE_IMAGE" > "$OUT/hashes-base.txt"
list_app_hashes "$NEW_IMAGE"  > "$OUT/hashes-new.txt"

# ด่านนี้แยกไปอยู่ verify_image_files.sh เพราะ `diff` คืนสถานะ 1 เมื่อ "พบความต่าง"
# ซึ่งที่นี่คือผลที่คาดไว้ ไม่ใช่ความล้มเหลว · การต่อ diff เข้า pipeline ใต้
# set -euo pipefail ทำให้ด่านนี้ล้มทั้งที่ไฟล์ถูกต้องทุกไบต์ (แก้ 10 พ.ย. 2569)
# สคริปต์นั้นรับผลกับ exit status แยกกัน และมีชุดตรวจของตัวเองที่
# verify_image_files_check.sh
"$HERE/verify_image_files.sh" "$OUT/hashes-base.txt" "$OUT/hashes-new.txt" \
  app/services/web_compat.py "$OUT/hashes-diff.txt" \
  || die "ไฟล์ในอิมเมจใหม่ไม่เป็นไปตามที่ตั้งใจ — ดู $OUT/hashes-diff.txt"

# ── 4. ชุดทดสอบในอิมเมจใหม่ บนฐานทดสอบ ก่อนแตะ production ──────────────
echo
echo "[4/7] รันชุดทดสอบในอิมเมจใหม่ (ฐานทดสอบ)"
URL=$(grep -E "^DATABASE_URL=" "$PROJ/.env" | head -1 | cut -d= -f2-)
[ -n "$URL" ] || die "อ่าน DATABASE_URL จาก $PROJ/.env ไม่ได้"
TESTURL=${URL%/course_advisor}/course_advisor_test
for t in test_match_by_link test_card_link_level; do
  echo "  --- $t ---"
  docker run --rm --network course-advisor-system_default \
    --env-file "$PROJ/.env" -e DATABASE_URL="$TESTURL" \
    -e PYTHONPATH=/app/backend -e PYTHONIOENCODING=utf-8 -w /app/backend \
    -v "$REL/tests/$t.py:/app/backend/tests/$t.py:ro" \
    --entrypoint python "$NEW_IMAGE" "tests/$t.py" > "$OUT/$t.log" 2>&1 \
    || die "$t ไม่ผ่าน ดู $OUT/$t.log"
  tail -2 "$OUT/$t.log"
done

# ── 5. สลับอิมเมจของ production ────────────────────────────────────────
echo
echo "[5/7] สลับอิมเมจของ production"
echo "*** กำลังจะ restart backend ของ production ***"
printf 'พิมพ์ YES เพื่อยืนยัน: '
read -r ok
[ "$ok" = "YES" ] || die "ยกเลิกแล้ว"

ARGS=$(cat "$REL/compose-args.txt")
UPARGS="up -d --no-build --no-deps backend"   # --no-deps = แตะเฉพาะ backend

echo "  --- dry-run: ดูว่าจะแตะบริการใดบ้าง ---"
dry_run_ok=0
# shellcheck disable=SC2086
docker compose $ARGS -f "$REL/compose.pin-backend-cardlink.yml" $UPARGS --dry-run 2>&1 \
  | tee "$OUT/compose-dryrun.log" || dry_run_ok=$?
[ "$dry_run_ok" = "0" ] || die "compose --dry-run ไม่สำเร็จ — ดู $OUT/compose-dryrun.log"
for other in postgres ollama caddy frontend webapi; do
  grep -qiE "course-advisor-system-${other}-1" "$OUT/compose-dryrun.log" \
    && die "dry-run บอกว่าจะแตะบริการ $other ด้วย — หยุดก่อน"
done
echo "  dry-run: ไม่แตะบริการอื่น"

# shellcheck disable=SC2086
docker compose $ARGS -f "$REL/compose.pin-backend-cardlink.yml" $UPARGS 2>&1 \
  | tee "$OUT/compose-up.log" || up_status=$?
[ "${up_status:-0}" = "0" ] || die "สลับอิมเมจไม่สำเร็จ — ดู $OUT/compose-up.log"

# ── 6. คอนเทนเนอร์ที่รันอยู่ต้องได้ไฟล์ใหม่จริง ─────────────────────────
echo
echo "[6/7] ตรวจในคอนเทนเนอร์ที่รันจริง"
now=$(docker inspect course-advisor-system-backend-1 --format '{{.Config.Image}}')
echo "  อิมเมจที่รันอยู่ : $now"
[ "$now" = "$NEW_IMAGE" ] || die "คอนเทนเนอร์ยังใช้อิมเมจเดิม"
got=$(docker exec course-advisor-system-backend-1 sha256sum "$SERVICE_FILE" | cut -d' ' -f1)
echo "  $SERVICE_FILE ในคอนเทนเนอร์: $got"
[ "$want" = "$got" ] || die "คอนเทนเนอร์ที่รันอยู่ใช้ไฟล์คนละตัวกับชุดที่ตรวจไว้"

# ── 7. health check แบบรอให้ระบบพร้อม ถ้าไม่พร้อมให้ย้อนกลับ ────────────
echo
echo "[7/7] รอให้ระบบพร้อม (ไม่เกิน ${HEALTH_DEADLINE}s) แล้วตรวจ status=ok"
if "$HERE/healthcheck.sh" after-deploy "$HEALTH_DEADLINE" "$STATUS"; then
  echo
  echo "สำเร็จ · สถานะ health อยู่ใน $STATUS"
  echo "ขั้นถัดไป (ตรวจรับด้วยคนบนเว็บจริง):"
  echo "  1. หน้าแนะนำสาขา ตอบชุดเกษตร (A12) → ต้องเห็นการ์ด 'เทคโนโลยีการเกษตรสมัยใหม่'"
  echo "  2. docker logs --since 10m course-advisor-system-backend-1 | grep 'ทางสำรองการจับคู่'"
  echo "  3. คุมกลุ่ม: ตอบชุดคอมพิวเตอร์ (A01) → ต้องได้ วิทคอม > ไอที > คณิตศาสตร์"
  echo "  4. หน้าเปรียบเทียบ และคำถามค่าเทอมในแชท ต้องเหมือนก่อนปล่อย"
  echo "  ถ้าข้อใดไม่ผ่าน ย้อนกลับด้วย ./rollback_backend.sh"
  exit 0
fi

echo
echo "** health check ไม่ผ่านภายใน ${HEALTH_DEADLINE}s — ย้อนกลับตามแผน **" >&2
docker logs --tail 80 course-advisor-system-backend-1 > "$OUT/backend-logs-before-rollback.txt" 2>&1 || true
ROLLBACK_YES=1 "$HERE/rollback_backend.sh" "$HEALTH_DEADLINE" "$STATUS" \
  2>&1 | tee "$OUT/rollback.log"
die "ปล่อยไม่สำเร็จ ย้อนกลับแล้ว · ดูสถานะใน $STATUS และ log ใน $OUT"
