#!/bin/bash
# สร้างภาพสำหรับสไลด์จาก .puml ในโฟลเดอร์นี้
#
#   bash docs/diagrams/slides/render.sh            สร้างทั้ง PNG และ SVG
#   bash docs/diagrams/slides/render.sh png        เฉพาะ PNG
#
# ใช้ kroki.io เหมือน docs/diagrams/render.sh เพราะ plantuml.com และ
# planttext.com ไม่มีฟอนต์ไทย (ทดสอบไว้ 19 ต.ค. 2569)
# สคริปต์นี้ **ส่งเนื้อหา .puml ขึ้น kroki.io** เพื่อให้เซิร์ฟเวอร์วาดภาพกลับมา
set -u
cd "$(dirname "$0")" || exit 1
FORMATS="${1:-png svg}"
ok=0; fail=0
for f in *.puml; do
  for fmt in $FORMATS; do
    out="${f%.puml}.$fmt"
    code=$(curl -sS -X POST -H "Content-Type: text/plain" --data-binary "@$f" \
                 -o "$out" -w "%{http_code}" "https://kroki.io/plantuml/$fmt")
    if [ "$code" = "200" ]; then
      printf "  %-26s -> %-26s %s ไบต์\n" "$f" "$out" "$(stat -c %s "$out")"
      ok=$((ok+1))
    else
      printf "  %-26s -> ล้มเหลว (http %s): %s\n" "$f" "$code" "$(head -c 200 "$out")"
      rm -f "$out"
      fail=$((fail+1))
    fi
  done
done
echo
echo "สำเร็จ $ok ไฟล์ · ล้มเหลว $fail ไฟล์"
