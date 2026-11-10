#!/usr/bin/env bash
#
# ตรวจด่าน [0/7] ของ deploy_backend.sh — ด่านที่เทียบไฟล์ในชุดกับ SHA256SUMS
#
# ใช้:
#   ./verify_set_check.sh [โฟลเดอร์ชุดปล่อย]
#
# สิ่งที่ต้องเป็นจริง
#   · ชุดที่ไฟล์ครบและ hash ตรง  → ด่านผ่าน (สถานะ 0)
#   · ไฟล์ใดถูกแก้ (hash ไม่ตรง) → ด่านหยุด
#   · ไฟล์ใดหายไปจากชุด          → ด่านหยุด
#
# ทำไมต้องมี (แก้ 10 พ.ย. 2569)
# ----------------------------
# รุ่นก่อนของด่านนั้นเขียน `... | tee ... || true` แล้วตัดสินจากข้อความ FAILED/OK
# ที่ `sha256sum -c` พิมพ์ออกมา · ข้อความขึ้นกับภาษาและรุ่นของ coreutils ส่วน
# **exit status ไม่ขึ้น** · ด่านจึงต้องอ่านสถานะของ pipeline ตรง ๆ
# สคริปต์นี้ใช้โครงคำสั่งเดียวกับในสคริปต์ปล่อย เพื่อให้สิ่งที่ตรวจคือสิ่งที่จะรันจริง
#
# ไม่แตะชุดจริง — ทำสำเนาเฉพาะไฟล์ที่อยู่ใน SHA256SUMS ลงโฟลเดอร์ชั่วคราวแล้วทดลองที่นั่น
set -uo pipefail

REL=${1:-/home/ubuntu/release-card-link-2569-11-10}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

CHECKS=0
FAILURES=()

[ -f "$REL/SHA256SUMS" ] || { echo "ไม่พบ $REL/SHA256SUMS" >&2; exit 1; }

listed_paths() { sed 's/^[0-9a-f]* \*//' "$REL/SHA256SUMS"; }

copy_set() {  # copy_set <โฟลเดอร์ปลายทาง>
  local dest=$1 path
  mkdir -p "$dest"
  cp "$REL/SHA256SUMS" "$dest/SHA256SUMS"
  while read -r path; do
    mkdir -p "$dest/$(dirname "$path")"
    cp "$REL/$path" "$dest/$path"
  done < <(listed_paths)
}

# โครงเดียวกับขั้น [0/7] ของ deploy_backend.sh — คืน exit status ของ pipeline
verify_set() {  # verify_set <โฟลเดอร์ชุด> <ไฟล์เก็บผล>
  local dir=$1 out=$2 status=0
  # pipeline กับ tee เหมือนในสคริปต์ปล่อย · pipefail ทำให้สถานะของ pipeline
  # เป็นสถานะของ sha256sum -c (tee คืน 0 เสมอ)
  ( cd "$dir" && sha256sum -c SHA256SUMS ) 2>&1 | tee "$out" > /dev/null || status=$?
  return "$status"
}

check() {  # check <ชื่อข้อ> <pass|stop> <โฟลเดอร์ชุด>
  local label=$1 expect=$2 dir=$3 status=0 got
  CHECKS=$((CHECKS + 1))
  verify_set "$dir" "$WORK/out.txt" || status=$?
  if [ "$status" = "0" ]; then got=pass; else got=stop; fi
  if [ "$got" = "$expect" ]; then
    echo "  [ผ่าน] $label — ด่าน$([ "$got" = pass ] && echo ผ่าน || echo หยุด) (สถานะ $status)"
  else
    FAILURES+=("$label (คาด $expect ได้ $got)")
    echo "  [ตก]  $label — คาด $expect ได้ $got (สถานะ $status)"
  fi
  grep -E 'FAILED|No such file|could not be read' "$WORK/out.txt" | head -2 | sed 's/^/         /'
  return 0
}

echo "ตรวจด่าน SHA256SUMS ของ $REL"
echo "ไฟล์ในรายการ: $(listed_paths | wc -l) ไฟล์"

# 1. ชุดครบและ hash ตรง → ต้องผ่าน
copy_set "$WORK/intact"
check "ชุดครบและ hash ตรง" pass "$WORK/intact"

# ไฟล์ที่ตรวจต้องครบตามรายการ ไม่ใช่ผ่านเพราะตรวจไปไม่กี่ไฟล์
verify_set "$WORK/intact" "$WORK/out.txt" || true
CHECKS=$((CHECKS + 1))
ok_lines=$(grep -c ': OK$' "$WORK/out.txt" || true)
if [ "$ok_lines" = "$(listed_paths | wc -l)" ]; then
  echo "  [ผ่าน] ตรวจครบทุกไฟล์ในรายการ — $ok_lines ไฟล์"
else
  FAILURES+=("ตรวจไม่ครบ ($ok_lines จาก $(listed_paths | wc -l))")
  echo "  [ตก]  ตรวจไม่ครบ — $ok_lines จาก $(listed_paths | wc -l) ไฟล์"
fi

# 2. ไฟล์ถูกแก้ (hash ไม่ตรง) → ต้องหยุด
copy_set "$WORK/tampered"
printf '\n# ต่อท้ายเพื่อทดสอบ\n' >> "$WORK/tampered/healthcheck.sh"
check "มีไฟล์ที่ hash ไม่ตรง" stop "$WORK/tampered"

# 3. ไฟล์หายไปจากชุด → ต้องหยุด
copy_set "$WORK/missing"
rm -f "$WORK/missing/tests/test_match_by_link.py"
check "มีไฟล์ในรายการหายไป" stop "$WORK/missing"

# 4. ไฟล์บริการที่จะซ้อนลงอิมเมจถูกแก้ → ต้องหยุด (เป็นไฟล์ที่สำคัญที่สุดในชุด)
copy_set "$WORK/staged"
printf '\n' >> "$WORK/staged/stage/backend/app/services/web_compat.py"
check "ไฟล์ใน stage/ ถูกแก้" stop "$WORK/staged"

echo
echo "ตรวจ $CHECKS ข้อ · ตก ${#FAILURES[@]} ข้อ"
for item in ${FAILURES+"${FAILURES[@]}"}; do echo "  - $item"; done
[ ${#FAILURES[@]} -eq 0 ] || exit 1
echo "ผ่านทุกข้อ"
