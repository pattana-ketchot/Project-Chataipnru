#!/bin/bash
# สร้างภาพสำหรับสไลด์และรูปเล่ม "ในเครื่อง" — ไม่ส่งไฟล์ออกนอกเครื่อง
#
#   bash render-local.sh              สร้างเฉพาะภาพที่ต้นฉบับใหม่กว่าภาพ
#   bash render-local.sh --all        บังคับสร้างใหม่ทุกไฟล์
#   bash render-local.sh png          เฉพาะ PNG
#
# บน Windows ต้องเรียกด้วย **Git Bash** ไม่ใช่ bash ของ WSL
#   & "C:\Program Files\Git\bin\bash.exe" "D:/.../render-local.sh"
# เพราะ bash ของ WSL มองไม่เห็นไดรฟ์ D: ในรูปแบบ D:/...
#
# ใช้ plantuml.jar ที่ D:/workspace/tools/plantuml/plantuml.jar
#   เปลี่ยนได้ด้วย  PLANTUML_JAR=/path/to/plantuml.jar
#
# PlantUML 1.2026.9 ต้องการ Java 11 ขึ้นไป ส่วน java ใน PATH ของเครื่องนี้เป็น Java 8
# สคริปต์จึงเลือก Java 17 ที่ติดมากับ Android Studio ให้เอง
#   เปลี่ยนได้ด้วย  JAVA_BIN=/path/to/java.exe
#
# วาดด้วย layout engine "smetana" ที่อยู่ในตัว jar แล้ว จึงไม่ต้องติดตั้ง Graphviz
# ฟอนต์ไทยใช้ Tahoma ที่ติดมากับ Windows
set -u
cd "$(dirname "$0")" || exit 1

JAR="${PLANTUML_JAR:-D:/workspace/tools/plantuml/plantuml.jar}"

ALL=0
FORMATS=""
for a in "$@"; do
  if [ "$a" = "--all" ]; then ALL=1; else FORMATS="$FORMATS $a"; fi
done
[ -z "$(echo "$FORMATS" | tr -d ' ')" ] && FORMATS="png svg"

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

[ -f "$JAR" ] || { echo "ไม่พบ plantuml.jar ที่ $JAR" >&2; exit 1; }
[ -n "$JAVA" ] || { echo "ไม่พบ java ในเครื่อง" >&2; exit 1; }

echo "java:   $JAVA"
"$JAVA" -version 2>&1 | head -1
echo "ตัววาด: $JAR"
[ "$ALL" = "1" ] && echo "โหมด:   สร้างใหม่ทุกไฟล์ (--all)" || echo "โหมด:   สร้างเฉพาะที่ต้นฉบับใหม่กว่าภาพ"
echo

ok=0; fail=0; skip=0
for fmt in $FORMATS; do
  echo "-- $fmt ------------------------------------------"
  for f in *.puml; do
    out="${f%.puml}.$fmt"
    if [ "$ALL" = "0" ] && [ -s "$out" ] && [ "$out" -nt "$f" ]; then
      skip=$((skip+1)); continue
    fi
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

echo "สร้างใหม่ $ok ไฟล์ · ข้ามที่ไม่เปลี่ยน $skip ไฟล์ · ล้มเหลว $fail ไฟล์"
[ "$ALL" = "0" ] && echo "(ใส่ --all เพื่อบังคับสร้างใหม่ทุกไฟล์)"
exit 0
