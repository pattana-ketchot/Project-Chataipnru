#!/usr/bin/env bash
#
# ย้อน backend กลับเป็นอิมเมจก่อนรอบนี้ (source-trailer-2569-11-30)
#
# ใช้ (รันบนเซิร์ฟเวอร์):
#   cd /home/ubuntu/release-missed-questions-2569-11-30 && ./rollback_backend.sh
#
# deploy_backend.sh เรียกสคริปต์นี้เองเมื่อ health หลังสลับไม่ผ่าน โดยตั้ง
# ROLLBACK_YES=1 เพื่อไม่ต้องรอคนพิมพ์ยืนยันกลางเหตุ
#
# ย้อนด้วยการสลับ compose override กลับไปตรึงอิมเมจเดิม
# **ไม่ลบอิมเมจใหม่** เผื่อต้องปล่อยซ้ำจะได้ไม่ต้อง build ใหม่
#
# ไม่ต้องย้อนฐานข้อมูล — รอบนี้ไม่มี migration และไม่ได้แก้ข้อมูลใด
# ส่วนหน้าเว็บย้อนแยกด้วย ./rollback_web.sh (ดูหัวข้อ "ลำดับการย้อน" ใน README)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REL=${REL:-$HERE}
OLD_IMAGE=course-advisor-system-backend:source-trailer-2569-11-30
CONTAINER=course-advisor-system-backend-1
HEALTH_DEADLINE=${1:-30}
STATUS_FILE=${2:-$REL/rollback-health-$(date +%Y%m%d-%H%M%S).txt}

die() { echo "** ล้มเหลว: $* **" >&2; exit 1; }

docker image inspect "$OLD_IMAGE" >/dev/null 2>&1 || die "ไม่พบอิมเมจเดิม $OLD_IMAGE"
[ -f "$REL/compose.rollback-backend-source-trailer.yml" ] || die "ไม่พบไฟล์ rollback ใน $REL"
[ -f "$REL/compose-args.txt" ] || die "ไม่พบ $REL/compose-args.txt"

echo "จะย้อน backend กลับเป็น $OLD_IMAGE"
if [ "${ROLLBACK_YES:-0}" != "1" ]; then
  printf 'พิมพ์ YES เพื่อยืนยัน: '
  read -r ok
  [ "$ok" = "YES" ] || die "ยกเลิกแล้ว"
fi

ARGS=$(cat "$REL/compose-args.txt")
# shellcheck disable=SC2086
docker compose $ARGS -f "$REL/compose.rollback-backend-source-trailer.yml" \
  up -d --no-build --no-deps backend

now=$(docker inspect "$CONTAINER" --format '{{.Config.Image}}')
echo "อิมเมจที่รันอยู่ : $now"
[ "$now" = "$OLD_IMAGE" ] || die "ยังไม่กลับเป็นอิมเมจเดิม"

# ต้องยืนยัน health หลังย้อนด้วย — การย้อนที่ยังไม่พร้อมให้บริการ ไม่ใช่การย้อนที่สำเร็จ
echo "รอให้ระบบพร้อมหลังย้อนกลับ (ไม่เกิน ${HEALTH_DEADLINE}s)"
"$HERE/healthcheck.sh" after-rollback "$HEALTH_DEADLINE" "$STATUS_FILE" \
  || die "ย้อนกลับแล้วแต่ health ยังไม่ผ่าน — ต้องเข้าไปดูด้วยคนทันที (สถานะใน $STATUS_FILE)"

echo
echo "ย้อน backend เรียบร้อย · สถานะ health อยู่ใน $STATUS_FILE"
echo
echo "ผลที่ตามมา"
echo "  · /api/site/answer-feedback หายไป หน้าเว็บที่ยังเป็นรุ่นใหม่จะยิงแล้วได้ 404"
echo "    ปุ่มยังกดได้และยังขึ้นคำขอบคุณ (ฝั่งหน้าเว็บกลืนข้อผิดพลาดไว้) แต่ไม่มีอะไรถูกนับ"
echo "  · ถ้าตั้งใจย้อนทั้งชุด ให้ย้อนหน้าเว็บด้วย: ./rollback_web.sh --run <web-run-...>"
echo "  · ตัวเลขที่นับไปแล้วยังอยู่ในฐานข้อมูล ไม่ได้ถูกลบ"
