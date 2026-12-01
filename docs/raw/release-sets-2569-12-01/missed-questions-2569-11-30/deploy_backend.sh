#!/usr/bin/env bash
#
# ปล่อยการเก็บคำถามที่ระบบตอบพลาด — ส่วน backend (รัน ./deploy_db.sh ก่อน)
#
# ใช้ (รันบนเซิร์ฟเวอร์):
#   cd /home/ubuntu/release-missed-questions-2569-11-30 && ./deploy_backend.sh
#
# วิธี: build อิมเมจใหม่โดย **ซ้อนไฟล์ทับอิมเมจที่ production ใช้อยู่**
# (source-trailer-2569-11-30) ไม่ build จากซอร์สทั้งก้อน เพราะสายพัฒนายังมีงานค้าง
# ที่ยังไม่ได้ปล่อย — ถ้า build ทั้งก้อน งานค้างเหล่านั้นจะขึ้นไปด้วยโดยไม่มีใครตั้งใจ
#
# **scp ไฟล์แล้ว restart ไม่พอ** คอนเทนเนอร์รันโค้ดจากในอิมเมจ ต้อง build ใหม่
# และต้องตรวจในอิมเมจที่ build เสร็จว่าได้ไฟล์ใหม่จริง
#
# รอบนี้ **ไม่มี migration ไม่แตะข้อมูล** — ตัวนับที่ใช้เก็บคะแนนคือตารางเดิม
# (public.llm_usage_daily จาก migration 008) เพิ่มแค่ชื่อเหตุการณ์ใหม่
#
# ลำดับที่ถูกคือ backend ก่อน แล้วค่อยหน้าเว็บ (./deploy_web.sh)
# ถ้าสลับลำดับ หน้าเว็บจะยิงไปหาเส้นทางที่ยังไม่มี แล้วคะแนนช่วงนั้นหายเงียบ ๆ
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REL=${REL:-$HERE}
BASE_IMAGE=course-advisor-system-backend:source-trailer-2569-11-30
NEW_IMAGE=course-advisor-system-backend:missed-questions-2569-11-30
CONTAINER=course-advisor-system-backend-1
SITE=${SITE:-https://stpnru-advisor.duckdns.org}
OUT="$REL/deploy-$(date +%Y%m%d-%H%M%S)"
HEALTH_DEADLINE=${HEALTH_DEADLINE:-30}

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }

[ -d "$REL/backend-release/files" ]   || die "ไม่พบ $REL/backend-release/files"
[ -f "$REL/backend-release/Dockerfile" ] || die "ไม่พบ Dockerfile ของชุดนี้"
[ -f "$REL/compose-args.txt" ]        || die "ไม่พบ $REL/compose-args.txt (คัดลอกมาจากชุดปล่อยรอบก่อน)"
[ -f "$REL/compose.pin-backend-missed-questions.yml" ] || die "ไม่พบไฟล์ตรึงอิมเมจ"
for helper in verify_image_files.sh healthcheck.sh rollback_backend.sh; do
  [ -x "$HERE/$helper" ] || die "ไม่พบหรือรันไม่ได้: $HERE/$helper"
done

mkdir -p "$OUT"
STATUS="$OUT/health-status.txt"
echo "บันทึกผลของรอบนี้ไว้ที่ $OUT"

# ── 0. ไฟล์ในชุดต้องตรงกับที่ตรวจไว้ตอนเตรียม ─────────────────────────
echo
echo "[0/8] ตรวจไฟล์ในชุดด้วย SHA-256"
( cd "$REL/backend-release" && sha256sum -c SHA256SUMS ) | tee "$OUT/set-verify.txt"
# ตัดสินจาก exit status ของ sha256sum (ผ่าน PIPESTATUS เพราะต่อ tee ไว้)
[ "${PIPESTATUS[0]}" -eq 0 ] || die "ไฟล์ในชุดไม่ตรงกับที่บันทึกไว้"

# ── 1. ฐานต้องเป็นอิมเมจที่ production ใช้อยู่จริง ─────────────────────
echo
echo "[1/8] ตรวจอิมเมจฐานและอิมเมจที่รันอยู่"
docker image inspect "$BASE_IMAGE" >/dev/null 2>&1 || die "ไม่พบอิมเมจฐาน $BASE_IMAGE"
running=$(docker inspect "$CONTAINER" --format '{{.Config.Image}}')
echo "  อิมเมจที่รันอยู่ : $running"
echo "  อิมเมจฐานของชุด : $BASE_IMAGE"
[ "$running" = "$BASE_IMAGE" ] || die "อิมเมจที่รันอยู่ไม่ใช่ฐานของชุดนี้ — หยุดก่อน แล้วตรวจว่าใครเปลี่ยนไปเมื่อไหร่"
echo "$running" > "$OUT/image-before.txt"

# ── 2. health ก่อนปล่อย ────────────────────────────────────────────────
echo
echo "[2/8] health ก่อนปล่อย"
"$HERE/healthcheck.sh" before-deploy "$HEALTH_DEADLINE" "$STATUS" || die "ระบบยังไม่พร้อมตั้งแต่ก่อนปล่อย — ไม่ควรปล่อยทับ"

# ── 3. build อิมเมจใหม่แบบซ้อนทับ ──────────────────────────────────────
echo
echo "[3/8] build $NEW_IMAGE (ซ้อนทับ $BASE_IMAGE)"
docker build -t "$NEW_IMAGE" "$REL/backend-release" 2>&1 | tee "$OUT/build.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "build ไม่สำเร็จ"
docker image inspect "$NEW_IMAGE" --format '{{.Id}}' | tee "$OUT/image-id.txt"

# ── 4. ไฟล์ในอิมเมจต้องตรงกับชุด ───────────────────────────────────────
echo
echo "[4/8] ตรวจไฟล์ในอิมเมจที่เพิ่ง build"
"$HERE/verify_image_files.sh" "$NEW_IMAGE" "$OUT/image-verify.txt" || die "ไฟล์ในอิมเมจไม่ตรงกับชุด"

# ── 5. ชุดทดสอบของ release นี้ ต้องผ่านในอิมเมจจริง ────────────────────
echo
echo "[5/8] รันชุดทดสอบในอิมเมจ"
docker run --rm --entrypoint sh "$NEW_IMAGE" -c \
  'cd /app/backend && DATABASE_URL=postgresql+psycopg://unused:unused@127.0.0.1:1/unused JWT_SECRET=x python tests/test_missed_questions.py && python tests/test_answer_feedback.py && python tests/test_answer_source_trailer.py' \
  2>&1 | tee "$OUT/tests.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "ชุดทดสอบในอิมเมจไม่ผ่าน — ไม่ปล่อย"

# ── 6. สลับอิมเมจ ──────────────────────────────────────────────────────
echo
echo "[6/8] สลับ backend ไปใช้ $NEW_IMAGE"
ARGS=$(cat "$REL/compose-args.txt")
# shellcheck disable=SC2086
docker compose $ARGS -f "$REL/compose.pin-backend-missed-questions.yml" \
  up -d --no-build --no-deps backend 2>&1 | tee "$OUT/swap.log"

now=$(docker inspect "$CONTAINER" --format '{{.Config.Image}}')
echo "  อิมเมจที่รันอยู่ตอนนี้ : $now"
echo "$now" > "$OUT/image-after.txt"
[ "$now" = "$NEW_IMAGE" ] || die "สลับแล้วแต่คอนเทนเนอร์ยังไม่ได้ใช้อิมเมจใหม่"

# ── 7. health หลังสลับ — ไม่ผ่าน = ย้อนทันที ───────────────────────────
echo
echo "[7/8] health หลังสลับ"
if ! "$HERE/healthcheck.sh" after-deploy "$HEALTH_DEADLINE" "$STATUS"; then
  echo "** health ไม่ผ่าน — ย้อนกลับอัตโนมัติ **" >&2
  ROLLBACK_YES=1 "$HERE/rollback_backend.sh" "$HEALTH_DEADLINE" "$OUT/rollback-health.txt"
  die "ปล่อยไม่สำเร็จ ย้อนกลับแล้ว (ดู $OUT)"
fi

# ── 8. ยิงเส้นทางใหม่ดูว่าตอบจริง ──────────────────────────────────────
#
# POST นี้ทำให้ตัวนับเพิ่มขึ้นหนึ่งครั้งจริง (feedback:down_uncited) — ยอมรับได้
# เพราะเป็นตัวนับแนวโน้ม ไม่ใช่บัญชี · บันทึกไว้ในรายงานว่ามีการยิงทดสอบหนึ่งครั้ง
echo
echo "[8/8] ยิงเส้นทางอ่านอย่างเดียวดูว่าแอปเสิร์ฟงานได้"
#
# รอบนี้ **ไม่ยิงเส้นทางที่เขียนข้อมูล** — ปุ่มให้คะแนนจะเพิ่มตัวนับจริง และงานรอบนี้
# ไม่เกี่ยวกับตัวนับ · การตรวจรับจริงของรอบนี้คือถามคำถามซ้ำบนหน้าเว็บ (Fresh -> Cache)
# ซึ่งทำหลังสคริปต์จบ
code=$(curl -s -o "$OUT/feedback-route.txt" -w '%{http_code}' -m 10 "$SITE/api/site/answer-feedback")
echo "  GET  /api/site/answer-feedback (เส้นทางรับ POST) -> $code"
[ "$code" = "405" ] || die "เส้นทางเดิมหาย (ได้ $code)"

code=$(curl -s -o "$OUT/admin-feedback.txt" -w '%{http_code}' -m 10 "$SITE/api/site-admin/answer-feedback")
echo "  GET  /api/site-admin/answer-feedback (ไม่ส่ง token) -> $code"
[ "$code" = "401" ] || [ "$code" = "403" ] || die "เส้นทางของผู้ดูแลไม่ได้กันคนนอก (ได้ $code)"

echo
echo "ปล่อย backend เรียบร้อย"
echo "  อิมเมจก่อน : $(cat "$OUT/image-before.txt")"
echo "  อิมเมจหลัง : $(cat "$OUT/image-after.txt")"
echo "  หลักฐาน    : $OUT"
echo
echo "ขั้นต่อไปคือหน้าเว็บ:  ./deploy_web.sh"
echo "ถ้าต้องย้อน backend:   ./rollback_backend.sh"
