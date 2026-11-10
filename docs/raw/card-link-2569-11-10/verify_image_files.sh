#!/usr/bin/env bash
#
# ด่านตรวจว่าอิมเมจใหม่ต่างจากอิมเมจฐาน "เฉพาะไฟล์ที่ตั้งใจแก้" เท่านั้น
#
# ใช้:
#   ./verify_image_files.sh <รายการ hash ของอิมเมจฐาน> <ของอิมเมจใหม่> <พาธที่อนุญาต>
#
# ไฟล์รายการ hash คือผลของ `sha256sum` รูปแบบ "<hash>  <พาธ>" บรรทัดละไฟล์
#
# ผ่าน (exit 0) เมื่อครบสามข้อ
#   1. diff บอกว่า "มีความต่าง" (ไม่ใช่เหมือนกันทุกไฟล์ ซึ่งแปลว่าไม่ได้ซ้อนไฟล์ลงไป)
#   2. รายชื่อไฟล์ของสองอิมเมจตรงกัน — ไม่มีไฟล์เพิ่มหรือหายไป
#   3. ไฟล์ที่ hash ต่างมีพาธเดียว และเป็นพาธที่อนุญาต
#
# ทำไมต้องแยก exit status ของ diff ออกมาเอง (แก้ 10 พ.ย. 2569)
# -----------------------------------------------------------
# `diff` คืน **1 เมื่อพบความต่าง** ซึ่งที่นี่เป็นผลที่เราคาดไว้ ไม่ใช่ความล้มเหลว
# รุ่นแรกของด่านนี้เขียนเป็น `diff ... | grep ...` อยู่ใน `set -euo pipefail`
# pipefail จึงหยิบสถานะ 1 ของ diff มาเป็นสถานะของทั้ง pipeline แล้วด่านนี้
# "ไม่ผ่าน" ทั้งที่ไฟล์ถูกต้องทุกไบต์ · ตอนนี้จึงรับผลและ exit status แยกกัน
#     0 = ไม่ต่างเลย · 1 = มีความต่าง ให้ตรวจต่อ · มากกว่า 1 = คำสั่งผิดพลาดจริง
set -uo pipefail

BASE_HASHES=${1:?ต้องระบุไฟล์รายการ hash ของอิมเมจฐาน}
NEW_HASHES=${2:?ต้องระบุไฟล์รายการ hash ของอิมเมจใหม่}
ALLOWED_PATH=${3:?ต้องระบุพาธของไฟล์ที่อนุญาตให้ต่าง}
DIFF_OUT=${4:-}

fail() { echo "** ด่านตรวจไฟล์ในอิมเมจไม่ผ่าน: $* **" >&2; exit 1; }

[ -s "$BASE_HASHES" ] || fail "ไม่พบหรือไฟล์ว่าง: $BASE_HASHES"
[ -s "$NEW_HASHES" ]  || fail "ไม่พบหรือไฟล์ว่าง: $NEW_HASHES"

# รับผล diff และ exit status แยกกัน ไม่ต่อ pipeline
diff_status=0
diff_text=$(diff "$BASE_HASHES" "$NEW_HASHES") || diff_status=$?
[ -n "$DIFF_OUT" ] && printf '%s\n' "$diff_text" > "$DIFF_OUT"

case "$diff_status" in
  0) fail "สองอิมเมจเหมือนกันทุกไฟล์ — ไฟล์ของชุดปล่อยไม่ได้ถูกซ้อนลงไป" ;;
  1) : ;;  # มีความต่างตามที่คาด — ไปตรวจว่าต่างที่ไหน
  *) fail "คำสั่ง diff ผิดพลาด (exit $diff_status)" ;;
esac

# พาธอยู่หลัง hash และช่องว่างสองช่องของ sha256sum
paths_of() { cut -d' ' -f3- "$1" | sort; }
if [ "$(paths_of "$BASE_HASHES")" != "$(paths_of "$NEW_HASHES")" ]; then
  only_base=$(comm -23 <(paths_of "$BASE_HASHES") <(paths_of "$NEW_HASHES") | tr '\n' ' ')
  only_new=$(comm -13 <(paths_of "$BASE_HASHES") <(paths_of "$NEW_HASHES") | tr '\n' ' ')
  fail "รายชื่อไฟล์ของสองอิมเมจไม่ตรงกัน · เฉพาะในอิมเมจฐาน [${only_base% }]"\
" · เฉพาะในอิมเมจใหม่ [${only_new% }]"
fi

# บรรทัดที่มีเฉพาะในอิมเมจใหม่ = ไฟล์ที่ hash เปลี่ยน (รายชื่อไฟล์ตรงกันแล้วจากด่านบน)
changed_paths=$(comm -13 <(sort "$BASE_HASHES") <(sort "$NEW_HASHES") | cut -d' ' -f3- | sort -u)
count=$(printf '%s\n' "$changed_paths" | grep -c . || true)

echo "  ไฟล์ที่ hash ต่างจากอิมเมจฐาน: $count ไฟล์"
printf '%s\n' "$changed_paths" | sed 's/^/     /'

[ "$count" = "1" ] || fail "ต้องต่างไฟล์เดียว แต่ต่าง $count ไฟล์"
[ "$changed_paths" = "$ALLOWED_PATH" ] \
  || fail "ไฟล์ที่ต่างไม่ใช่ $ALLOWED_PATH แต่เป็น $changed_paths"

echo "  ผ่าน: ต่างเฉพาะ $ALLOWED_PATH"
