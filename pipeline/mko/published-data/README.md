# ข้อมูลรายวิชาและรายการอาชีพที่เผยแพร่แล้ว

ไฟล์ในโฟลเดอร์นี้คือข้อมูลนำเข้าของ `pipeline/mko/subjects_db.py` ชุดเดียวกับที่เคยเผยแพร่บน production
(ดู `docs/raw/round6/scripts/publish_data.sh`) เก็บไว้ที่นี่เพราะโฟลเดอร์ `out/` ถูก `.gitignore` ตัดออก
และไฟล์ต้นฉบับเคยอยู่บนเครื่องนักพัฒนากับเซิร์ฟเวอร์เท่านั้น

| ไฟล์ | เนื้อหา |
|---|---|
| `cs66_subjects.json` | รายวิชาและวิชาบังคับก่อนของวิทยาการคอมพิวเตอร์ พ.ศ. 2566 (จาก `extract_subjects.py`) |
| `ma64_careers.json` | รายการอาชีพของคณิตศาสตร์ พ.ศ. 2564 (จาก `extract_list_items.py`) |

ต้องมี migration `002_mko_subjects_published` และ `009_subject_required_in_group` ก่อน และต้องต่อฐานด้วย role ที่เขียน
`mko.publications` ได้ (`advisor_ingest`) role `advisor_api` จะได้ `permission denied for table publications`

```bash
python pipeline/mko/subjects_db.py --database-url "$INGEST_DATABASE_URL" \
    --subjects pipeline/mko/published-data/cs66_subjects.json \
    --list-items pipeline/mko/published-data/ma64_careers.json \
    --reviewer "<ผู้ตรวจ>" --publish
```

ผลที่ควรได้ (รันกับฐาน `aida_local` เมื่อ 1 ธ.ค. 2569): รายวิชา 82 แถว วิชาบังคับก่อน 6 รายการ รายการอาชีพ 5 ข้อ จุดตรวจ 28 จุดผ่านทั้งหมด
