#!/bin/bash
# ตรวจรับหลังขั้น C (เผยแพร่ข้อมูล) — วัดผ่านโดเมนจริงทีละคำขอ
#
# ครอบ: รายวิชา · วิชาบังคับก่อนทั้งสองกรณี · คำถามต่อเนื่อง · การเปรียบเทียบ ·
#       แหล่งอ้างอิง (header X-Source-*) · การรักษาข้อมูลเดิม
#
# ไม่เขียนอะไรลงฐาน นอกจากบทสนทนาที่ระบบบันทึกตามปกติของการใช้งาน
set -uo pipefail
D=https://stpnru-advisor.duckdns.org
C=course-advisor-system-postgres-1
PASS=0; FAIL=0; THROTTLE=0

# ด่านจำกัดอัตรายอม 20 คำขอ/นาที/IP · การโดนจำกัดคือ "บริการขัดข้องชั่วคราว"
# ไม่ใช่ "เนื้อหาผิด" — จึงรอแล้วลองอีกครั้ง แล้วนับแยกถ้ายังโดนอยู่
hit() {  # hit "<คำถาม>" -> พิมพ์เนื้อคำตอบออก stdout
  local body out
  body=$(printf '{"messages":[{"role":"user","content":"%s"}]}' "$1")
  out=$(curl -s -m 90 -H 'content-type: application/json' --data-binary "$body" "$D/api/chat" || echo "คำขอล้ม")
  case "$out" in
    *ถี่เกินไป*)
      sleep 65
      out=$(curl -s -m 90 -H 'content-type: application/json' --data-binary "$body" "$D/api/chat" || echo "คำขอล้ม") ;;
  esac
  printf '%s' "$out"
}

ask() {  # ask "<คำถาม>" "<ข้อความที่ต้องมี>" ["<ข้อความที่ต้องไม่มี>"]
  local q="$1" need="$2" avoid="${3:-}"
  local out t0 t1 ok
  t0=$(date +%s.%N)
  out=$(hit "$q")
  t1=$(date +%s.%N)
  case "$out" in
    *ถี่เกินไป*)
      THROTTLE=$((THROTTLE+1)); printf "  [โดนจำกัดอัตรา] %s\n" "$q"; return ;;
  esac
  ok=1
  case "$out" in *"$need"*) ;; *) ok=0 ;; esac
  if [ -n "$avoid" ]; then case "$out" in *"$avoid"*) ok=0 ;; esac; fi
  if [ $ok -eq 1 ]; then PASS=$((PASS+1)); printf "  [ผ่าน] "; else FAIL=$((FAIL+1)); printf "  [ตก]  "; fi
  printf "%.2fs  %s\n" "$(echo "$t1 - $t0" | bc)" "$q"
  if [ $ok -eq 0 ]; then
    echo "        ต้องมี: $need"
    [ -n "$avoid" ] && echo "        ต้องไม่มี: $avoid"
    echo "        ได้: $(echo "$out" | head -c 220)"
  fi
  sleep 4
}

echo "== 1. รายวิชา =="
ask "วิชา 4121202 ชื่อว่าอะไร" "การเขียนโปรแกรมภาษาคอมพิวเตอร์" 
ask "วิชา 4121202 ชื่อว่าอะไร" "cs66.pdf หน้า 16"
ask "วิชา 4124814 ชื่อว่าอะไร" "กลุ่มที่ต้องเลือกให้ครบหน่วยกิตขั้นต่ำ"
ask "วิชา 9999999 ชื่อว่าอะไร" "ยังไม่พบรายวิชารหัส 9999999 ในข้อมูลของระบบ"

echo "== 2. วิชาบังคับก่อน — สองกรณีต้องต่างกัน =="
ask "วิชา 4121204 มีวิชาบังคับก่อนอะไร" "4121202"
ask "วิชา 4121204 มีวิชาบังคับก่อนอะไร" "หน้า 40"
ask "วิชาระบบฐานข้อมูลของวิทยาการคอมพิวเตอร์มีวิชาบังคับก่อนไหม" "เอกสารที่ตรวจแล้วไม่ได้ระบุวิชาบังคับก่อนของวิชานี้" "ยังสรุปไม่ได้"
ask "วิชา 0010102 มีวิชาบังคับก่อนไหม" "ยังไม่มีหลักฐานว่าได้ตรวจคำอธิบายรายวิชาของวิชานี้" "เอกสารที่ตรวจแล้วไม่ได้ระบุ"

echo "== 3. รายการวิชาบังคับ — ห้ามนับวิชาที่ต้องเลือกจากกลุ่ม =="
ask "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 มีวิชาบังคับอะไรบ้าง" "กลุ่มวิชาบังคับ" "วิชาบังคับก่อน"
ask "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 มีวิชาบังคับอะไรบ้าง" "ไม่ใช่วิชาที่ต้องเรียนทุกวิชา"

echo "== 4. การเปรียบเทียบ =="
ask "หลักสูตรวิทยาการคอมพิวเตอร์ฉบับ 2561 กับ 2566 หน่วยกิตต่างกันไหม" "เท่ากัน"
ask "หลักสูตรวิทยาการคอมพิวเตอร์ฉบับ 2561 กับ 2566 หน่วยกิตต่างกันไหม" "ไม่ได้หมายความว่ารายวิชา"
ask "คณิตศาสตร์ กับ คณิตศาสตร์ประยุกต์ ต่างกันไหม" "ยังไม่พบหลักสูตรคณิตศาสตร์ประยุกต์ ในข้อมูลของระบบ" "ไม่มีหลักสูตร"

echo "== 5. ข้อมูลที่ยังไม่พบ ต้องใช้ถ้อยคำเดียวกัน =="
ask "หลักสูตรคณิตศาสตร์ พ.ศ. 2554 เรียนกี่หน่วยกิต" "ยังไม่พบ" "ไม่มีหลักสูตร"
ask "หลักสูตรปริญญาเอกวิทยาการคอมพิวเตอร์เรียนกี่หน่วยกิต" "ยังไม่พบ" "130"

echo "== 6. อาชีพคณิตศาสตร์ (ข้อมูลใหม่ที่เผยแพร่) =="
ask "จบคณิตศาสตร์ไปทำงานอะไรได้บ้าง" "นักวิชาการด้านคณิตศาสตร์"
ask "จบคณิตศาสตร์ไปทำงานอะไรได้บ้าง" "ma64.pdf หน้า 7"

echo "== 7. คำถามต่อเนื่อง (ส่งประวัติไปด้วย) =="
FU=$(curl -s -m 90 -H 'content-type: application/json' --data-binary '{"messages":[{"role":"user","content":"หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 ต้องเรียนกี่หน่วยกิต"},{"role":"assistant","content":"หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาการคอมพิวเตอร์ (พ.ศ. 2566) มีจำนวนหน่วยกิตรวมตลอดหลักสูตร ไม่น้อยกว่า 130 หน่วยกิต"},{"role":"user","content":"สาขานี้มีวิชาบังคับอะไรบ้าง"}]}' "$D/api/chat" || echo "คำขอล้ม")
case "$FU" in
  *ถี่เกินไป*) THROTTLE=$((THROTTLE+1)); echo "  [โดนจำกัดอัตรา] คำถามต่อเนื่อง" ;;
  *"กลุ่มวิชาบังคับ"*) PASS=$((PASS+1)); echo "  [ผ่าน] คำถามต่อเนื่องได้รายการวิชาบังคับของหลักสูตรที่คุยอยู่" ;;
  *) FAIL=$((FAIL+1)); echo "  [ตก]  คำถามต่อเนื่อง — ได้: $(echo "$FU" | head -c 200 | tr '\n' ' ')" ;; esac
sleep 3

echo "== 8. แหล่งอ้างอิงแบบมีโครงสร้าง (header X-Source-*) =="
H=$(curl -s -D- -o /dev/null -m 90 -H 'content-type: application/json' \
   --data-binary '{"messages":[{"role":"user","content":"หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"}]}' "$D/api/chat" | tr -d '\r')
echo "$H" | grep -i "^x-source" | sed 's/^/    /' || true
case "$H" in
  *ถี่เกินไป*|*"429 Too Many"*) THROTTLE=$((THROTTLE+1)); echo "  [โดนจำกัดอัตรา] header X-Source-Document" ;;
  *[Xx]-[Ss]ource-[Dd]ocument*) PASS=$((PASS+1)); echo "  [ผ่าน] ส่ง header X-Source-Document" ;;
  *) FAIL=$((FAIL+1)); echo "  [ตก]  ไม่พบ header X-Source-Document" ;; esac

echo "== 9. การรักษาข้อมูลเดิมและข้อมูลใหม่ (อ่านฐานอย่างเดียว) =="
# ข้อนี้เดิมพิมพ์ยอดออกมาแล้วให้คนเทียบเกณฑ์เอง — ตอนนี้ยืนยันเองแล้วคืนสถานะ
dbq() { docker exec -i $C psql -U postgres -d course_advisor -At -c "$1"; }
chk() {  # chk <ชื่อ> <ค่าที่ได้> <ค่าที่ต้องได้>
  if [ "$2" = "$3" ]; then PASS=$((PASS+1)); printf "  [ผ่าน] %-34s %s\n" "$1" "$2"
  else FAIL=$((FAIL+1)); printf "  [ตก]  %-34s ได้ %s ต้องได้ %s\n" "$1" "$2" "$3"; fi
}
chk "ค่าเดี่ยวเดิม (v_live_values)" "$(dbq 'select count(*) from mko.v_live_values')" "103"
chk "รายการ (156 เดิม + 5 อาชีพ)" "$(dbq 'select count(*) from mko.v_live_list_items')" "161"
chk "รายวิชา (รหัสไม่ซ้ำ)" "$(dbq 'select count(*) from mko.v_live_subjects')" "82"
chk "วิชาบังคับก่อน" "$(dbq 'select count(*) from mko.v_live_subject_prerequisites')" "6"
chk "อาชีพคณิตศาสตร์" "$(dbq 'select count(*) from mko.v_live_list_items i join courses c on c.id=i.course_id where i.item_type=$$career$$ and c.title like $$%คณิตศาสตร์%$$')" "5"
chk "ตรวจคำอธิบายแล้ว (มีเลขหน้า)" "$(dbq 'select count(*) from mko.v_live_subjects where prereq_checked_page is not null')" "49"
chk "ยังไม่ตรวจคำอธิบาย" "$(dbq 'select count(*) from mko.v_live_subjects where prereq_checked_page is null')" "33"
chk "วิชาบังคับ (requirement=required)" "$(dbq 'select count(*) from mko.v_live_subjects where requirement=$$required$$')" "35"
chk "วิชาเลือก (elective)" "$(dbq 'select count(*) from mko.v_live_subjects where requirement=$$elective$$')" "44"
chk "วิชาเลือกจากกลุ่ม (choose_group)" "$(dbq 'select count(*) from mko.v_live_subjects where requirement=$$choose_group$$')" "3"
chk "หน่วยกิตรวมวิชาบังคับ" "$(dbq 'select coalesce(sum(credits),0) from mko.v_live_subjects where requirement=$$required$$')" "96"

echo
echo "สรุป: ผ่าน $PASS · เนื้อหาไม่ตรงเกณฑ์ $FAIL · ถูกจำกัดอัตรา $THROTTLE"
echo "(ถูกจำกัดอัตรา = ด่าน 20 คำขอ/นาที/IP ไม่ใช่เนื้อหาผิด แต่ก็ยังถือว่าตรวจไม่ครบ)"
if [ $FAIL -ne 0 ]; then
  echo "** มีข้อเนื้อหาไม่ตรงเกณฑ์ — ให้ย้อนกลับขั้นที่เกี่ยวข้องและรายงาน **"; exit 1
fi
if [ $THROTTLE -ne 0 ]; then
  echo "** ยังตรวจไม่ครบ — รอให้ด่านจำกัดอัตราผ่อนแล้วรันซ้ำ อย่าสรุปว่าผ่าน **"; exit 2
fi
echo "ตรวจรับผ่านทั้งหมด"
