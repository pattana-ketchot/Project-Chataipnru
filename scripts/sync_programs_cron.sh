#!/bin/bash
# งานตั้งเวลา: ดึงข้อมูลหลักสูตรจากเว็บคณะเข้าคิวรอตรวจ
#
# วางไว้ที่ /home/ubuntu/sync-programs.sh แล้วเรียกจาก crontab
#
#   # 03:00 เวลาไทย = 20:00 UTC — cron ของเครื่องนี้เดินด้วย UTC
#   0 20 * * * /bin/bash /home/ubuntu/sync-programs.sh
#
# ทำไมต้องมีสคริปต์ห่อ ไม่เขียนคำสั่งยาวในบรรทัด cron
# -------------------------------------------------
# 1. flock — cron รอบก่อนยังไม่จบแล้วรอบใหม่มาถึง ต้องข้าม ไม่ใช่รันซ้อน
#    (รูปแบบเดียวกับ phase4-sync-news.sh ที่ใช้อยู่บนเครื่องนี้)
# 2. ประทับเวลาลง log ให้ตรงกันทุกบรรทัด เวลา UTC เหมือนนาฬิกาของเครื่อง
#
# flock กันได้แค่ cron ชนกันเอง · การชนกับปุ่ม "ตรวจข้อมูลล่าสุด" ของผู้ดูแลเป็นคนละ
# โปรเซสที่ flock มองไม่เห็น จึงกันอีกชั้นด้วย advisory lock ในฐานข้อมูล
# (backend/app/services/site_sync.py · _RUN_LOCK_KEY)
set -uo pipefail

APP_DIR="${APP_DIR:-/home/ubuntu/course-advisor-system}"
LOG="${LOG:-/home/ubuntu/logs/sync_programs.log}"
LOCK="${LOCK:-/tmp/sync-programs.lock}"
# ไฟล์ compose ที่ใช้งานจริงถูกตรึงรุ่นไว้ ตั้งค่าทับได้จาก env เวลาเปลี่ยนรุ่น
COMPOSE_ARGS="${COMPOSE_ARGS:-}"

mkdir -p "$(dirname "$LOG")"

stamp() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }
log() { echo "$(stamp) $*" >>"$LOG"; }

exec 9>"$LOCK"
if ! flock -n 9; then
    log "ข้ามรอบนี้ — รอบก่อนยังทำงานอยู่"
    exit 0
fi

cd "$APP_DIR" || { log "เข้าโฟลเดอร์ $APP_DIR ไม่ได้"; exit 1; }

log "เริ่มรอบตรวจข้อมูลหลักสูตร"
# shellcheck disable=SC2086
docker compose $COMPOSE_ARGS exec -T backend \
    python -m app.jobs.sync_programs >>"$LOG" 2>&1
rc=$?
log "จบรอบ rc=$rc"
exit $rc
