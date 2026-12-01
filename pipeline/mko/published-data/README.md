# ข้อมูลรายวิชาและรายการอาชีพที่เผยแพร่แล้ว

ไฟล์ในโฟลเดอร์นี้คือข้อมูลนำเข้าของ `pipeline/mko/subjects_db.py` ชุดเดียวกับที่เคยเผยแพร่บน production
(ดู `docs/raw/round6/scripts/publish_data.sh`) เก็บไว้ที่นี่เพราะโฟลเดอร์ `out/` ถูก `.gitignore` ตัดออก
และไฟล์ต้นฉบับเคยอยู่บนเครื่องนักพัฒนากับเซิร์ฟเวอร์เท่านั้น

| ไฟล์ | เนื้อหา |
|---|---|
| `cs66_subjects.json` | รายวิชาและวิชาบังคับก่อนของวิทยาการคอมพิวเตอร์ พ.ศ. 2566 (จาก `extract_subjects.py`) — เผยแพร่แล้ว |
| `ma64_careers.json` | รายการอาชีพของคณิตศาสตร์ พ.ศ. 2564 (จาก `extract_list_items.py`) — เผยแพร่แล้ว |
| `curriculum_pdf_map.tsv` | จับคู่ไฟล์ PDF กับชื่อไฟล์ในฐาน ชื่อหลักสูตรใน `courses.title` และหน่วยกิตรวมที่ตรวจแล้ว |
| `<ชื่อไฟล์ในฐาน>_subjects.json` (อีก 17 ไฟล์) | ผลของ `extract_all_subjects.py` — **ยังไม่ได้เผยแพร่ และยังไม่มีคนเทียบกับเล่ม** (`_gates.reviewed = false`) |
| `EXTRACTION_REPORT.md` | ผลด่านตรวจ G1–G8 ของแต่ละหลักสูตร อ่านก่อนเปิดไฟล์ JSON |

ต้องมี migration `002_mko_subjects_published` และ `009_subject_required_in_group` ก่อน และต้องต่อฐานด้วย role ที่เขียน
`mko.publications` ได้ (`advisor_ingest`) role `advisor_api` จะได้ `permission denied for table publications`

```bash
python pipeline/mko/subjects_db.py --database-url "$INGEST_DATABASE_URL" \
    --subjects pipeline/mko/published-data/cs66_subjects.json \
    --list-items pipeline/mko/published-data/ma64_careers.json \
    --reviewer "<ผู้ตรวจ>" --publish
```

ผลที่ควรได้ (รันกับฐาน `aida_local` เมื่อ 1 ธ.ค. 2569): รายวิชา 82 แถว วิชาบังคับก่อน 6 รายการ รายการอาชีพ 5 ข้อ จุดตรวจ 28 จุดผ่านทั้งหมด

## เพิ่มหลักสูตรอื่น

```bash
# 1) สกัดใหม่ทั้งชุด (ไม่แตะ cs66_subjects.json) แล้วอ่าน EXTRACTION_REPORT.md
python pipeline/mko/extract_all_subjects.py --samples <โฟลเดอร์ PDF>

# 2) ผู้ตรวจเทียบไฟล์ที่ "พร้อมให้ตรวจ" กับเล่ม แก้ `_gates.reviewed` เป็น true ด้วยมือ

# 3) ซ้อม (ไม่ส่ง --publish) แล้วจึงเผยแพร่ — ส่ง --subjects ได้หลายไฟล์ ไฟล์ละหนึ่งหลักสูตร
python pipeline/mko/subjects_db.py --database-url "$INGEST_DATABASE_URL"     --subjects pipeline/mko/published-data/cs61_subjects.json     --subjects pipeline/mko/published-data/ds2564_subjects.json     --reviewer "<ผู้ตรวจ>" --publish
python pipeline/mko/verify_publish_content.py --database-url "$INGEST_DATABASE_URL"     --subjects pipeline/mko/published-data/cs61_subjects.json     --subjects pipeline/mko/published-data/ds2564_subjects.json
```

หลักสูตรที่เผยแพร่อยู่แล้วและไม่ได้ส่งมาในรอบนั้น (เช่น cs66) ถูกยกมาในการเผยแพร่ใหม่โดยไม่แก้
หลักสูตรที่ส่งมาซ้ำถูกแทนที่ทั้งชุด · ไฟล์ที่ `_gates.reviewed` ไม่เป็น `true` ถูกปฏิเสธเมื่อส่ง `--publish`
เกณฑ์ตรวจรับเฉพาะเล่ม (ยอดหน่วยกิตบังคับ ขั้นต่ำของกลุ่ม รหัสที่ต้องพบ) อยู่ใน `_gates` ของแต่ละไฟล์

ทดสอบโดยไม่ต่อฐาน: `python pipeline/mko/test_subjects_publish.py` และ
`python pipeline/mko/test_extract_all_subjects.py`
