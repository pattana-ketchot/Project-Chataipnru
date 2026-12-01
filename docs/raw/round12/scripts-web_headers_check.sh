#!/bin/bash
# ตรวจสิ่งที่ผู้ใช้หน้าเว็บได้รับจริง: เนื้อข้อความ + header X-Source-*  (อ่านอย่างเดียว)
set -uo pipefail
D=https://stpnru-advisor.duckdns.org
one() {   # one <รหัสข้อ> <คำถาม>
  echo "---------------- $1 ----------------"
  local body hdr
  body=$(printf '{"messages":[{"role":"user","content":"%s"}]}' "$2")
  hdr=$(curl -s -D- -o /tmp/body.txt -m 120 -H 'content-type: application/json' --data-binary "$body" "$D/api/chat" | tr -d '\r')
  echo "  header X-Source-*:"
  echo "$hdr" | grep -i "^x-source" | sed 's/^/    /' || true
  if ! echo "$hdr" | grep -qi "^x-source"; then echo "    (ไม่มี header X-Source-* เลย)"; fi
  echo "  มีบรรทัด 'ที่มา' ในเนื้อคำตอบ: $(grep -c 'ที่มา' /tmp/body.txt)"
  echo "  ท้ายคำตอบ 160 ตัวอักษร: ...$(tail -c 160 /tmp/body.txt)"
  sleep 5
}
one r1-02 "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2566 โครงสร้างหลักสูตรแบ่งเป็นหมวดอะไร"
one r1-05 "หลักสูตรคณิตศาสตร์ พ.ศ. 2564 มีวิชาแคลคูลัสไหม"
one r1-06 "หลักสูตรวิทยาการคอมพิวเตอร์เรียนกี่ปี"
one r1-07 "คุณสมบัติผู้เข้าศึกษาของเทคโนโลยีสารสนเทศคืออะไร"
one c1-01 "วิทยาการคอมพิวเตอร์กับเทคโนโลยีสารสนเทศต่างกันอย่างไร"
echo "---------------- เทียบกับคำตอบจากฐาน (ควรมี header) ----------------"
one s1-01 "หลักสูตรวิทยาการคอมพิวเตอร์ พ.ศ. 2561 ต้องเรียนทั้งหมดกี่หน่วยกิต"
