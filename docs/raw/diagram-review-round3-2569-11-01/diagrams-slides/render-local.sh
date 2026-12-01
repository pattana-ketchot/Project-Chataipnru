#!/bin/bash
# สร้างภาพสำหรับสไลด์ "ในเครื่อง" — ไม่ส่งไฟล์ออกนอกเครื่อง
#
#   bash docs/diagrams/slides/render-local.sh            สร้างทั้ง PNG และ SVG
#   bash docs/diagrams/slides/render-local.sh png        เฉพาะ PNG
#
# บน Windows ต้องเรียกด้วย **Git Bash** ไม่ใช่ bash ของ WSL
#   & "C:\Program Files\Git\bin\bash.exe" "D:/.../render-local.sh"
# เพราะ bash ของ WSL มองไม่เห็นไดรฟ์ D: ในรูปแบบ D:/...
#
# ใช้ plantuml.jar ที่ D:/workspace/tools/plantuml/plantuml.jar
#   เปลี่ยนได้ด้วย  PLANTUML_JAR=/path/to/plantuml.jar
#
# **PlantUML 1.2026.9 ต้องการ Java 11 ขึ้นไป** ส่วน java ที่อยู่ใน PATH ของเครื่องนี้
# เป็น Java 8 ซึ่งรันไม่ได้ (UnsupportedClassVersionError / class file version 55.0)
# สคริปต์จึงเลือก Java 17 ที่ติดมากับ Android Studio ให้เอง
#   เปลี่ยนได้ด้วย  JAVA_BIN=/path/to/java.exe
#
# วาดด้วย layout engine "smetana" ซึ่งเป็น Graphviz ที่พอร์ตเป็น Java อยู่ในตัว jar แล้ว
# จึง **ไม่ต้องติดตั้ง Graphviz** · ฟอนต์ไทยใช้ Tahoma ที่ติดมากับ Windows
set -u
cd "$(dirname "$0")" || exit 1

JAR="${PLANTUML_JAR:-D:/workspace/tools/plantuml/plantuml.jar}"
FORMATS="${1:-png svg}"

# ── เลือก java ที่เวอร์ชันพอ ────────────────────────────────────────────
pick_java() {
  [ -n "${JAVA_BIN:-}" ] && { echo "$JAVA_BIN"; return; }
  for c in "/c/Program Files/Android/Android Studio/jbr/bin/java.exe" \
           "/c/Program Files/Eclipse Adoptium"/*/bin/java.exe \
           "/c/Program Files/Java"/jdk-1[1-9]*/bin/java.exe \
           "/c/Program Files/Java"/jdk-2[0-9]*/bin/java.exe; do
    [ -x "$c" ] && { echo "$c"; return; }
  done
  command -v java
}
JAVA="$(pick_java)"

if [ ! -f "$JAR" ]; then
  echo "ไม่พบ plantuml.jar ที่ $JAR" >&2
  exit 1
fi
if [ -z "$JAVA" ]; then
  echo "ไม่พบ java ในเครื่อง" >&2
  exit 1
fi

echo "java:   $JAVA"
"$JAVA" -version 2>&1 | head -1
echo "ตัววาด: $JAR"
"$JAVA" -jar "$JAR" -version 2>&1 | head -1
echo

ok=0; fail=0
for fmt in $FORMATS; do
  echo "── $fmt ──────────────────────────────────────────"
  for f in *.puml; do
    out="${f%.puml}.$fmt"
    rm -f "$out"
    log=$("$JAVA" -Djava.awt.headless=true -DPLANTUML_LIMIT_SIZE=16384 \
                  -jar "$JAR" -charset UTF-8 -Playout=smetana -t"$fmt" \
                  -o . "$f" 2>&1)
    if [ -s "$out" ]; then
      printf "  %-26s -> %-26s %s ไบต์\n" "$f" "$out" "$(stat -c %s "$out")"
      ok=$((ok+1))
    else
      printf "  %-26s -> ล้มเหลว: %s\n" "$f" "$(printf '%s' "$log" | tr '\n' ' ' | head -c 220)"
      fail=$((fail+1))
    fi
  done
  echo
done

echo "สำเร็จ $ok ไฟล์ · ล้มเหลว $fail ไฟล์"
[ "$fail" -gt 0 ] && echo "ถ้าล้มเหลวเพราะ smetana ให้ตัด -Playout=smetana ออก แล้วติดตั้ง Graphviz"
exit 0
