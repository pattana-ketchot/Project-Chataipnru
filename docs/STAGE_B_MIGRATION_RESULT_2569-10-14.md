# ผลขั้น B — รัน migration 002 บน production และการตรวจรับ

14 ตุลาคม 2569 · ฐาน `course_advisor` บนเซิร์ฟเวอร์ production · อนุมัติเฉพาะขั้น B
**ยังไม่เผยแพร่ข้อมูลขั้น C · ไม่ลบแคช production**

---

## 1. สรุป

migration 002 ขึ้นเรียบร้อยและ **ตรวจรับผ่านทุกข้อ** · ไม่ต้องย้อนกลับ

| รายการ | ผล | exit |
|---|---|---|
| สำรองฐานใหม่ | `prod_pre_migrate002_20261014T091133Z.dump` · 54,103,448 ไบต์ | 0 |
| ทดสอบกู้คืน dump นั้นลงฐานชั่วคราว | กู้ขึ้นจริง ยอดตรงทั้ง 6 ตาราง แล้วลบฐานชั่วคราว | 0 |
| รัน `migrate_002.sh` | สร้าง 2 ตาราง 2 วิว 1 คอลัมน์ · บันทึกแถว migration | **0** |
| ตรวจรับโครงสร้าง | ครบทุกข้อ · วิวรายวิชาทั้งสอง **0 แถว** | 0 |
| ของเดิมไม่ถูกแตะ | ทุกตารางยอดเท่าเดิม | 0 |
| `verify.sh` หลัง migration | **ผ่าน** — เนื้อหา 0 · ช้า 0 · ขัดข้อง 0 | **0** |
| โครงสร้างเทียบฐานทดสอบ | 57 คอลัมน์ ตรงกันทุกบรรทัด | 0 |

---

## 2. แก้สคริปต์สองจุดก่อนรัน (จำเป็นกับขั้นนี้)

**ก. `rollback_002.sh` ส่ง SQL ไม่ถึง psql** — ใช้ `docker exec` **ไม่มี `-i`** กับ heredoc
ซึ่งเป็นข้อบกพร่องเดียวกับที่พบใน `rollback_publish.sh` รอบที่แปด · ถ้าต้องย้อนขั้น B
จริง สคริปต์จะไม่ลบอะไรเลยแต่คืนสถานะ 0 แล้วพิมพ์ว่า "ย้อนกลับแล้ว" · นี่คือทางถอย
ของขั้นที่กำลังจะรัน จึงต้องแก้ก่อน

```diff
-docker exec $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 <<'SQL'
+docker exec -i $C psql -U postgres -d course_advisor -v ON_ERROR_STOP=1 <<'SQL'
```

**ข. `migrate_002.sh` นับแถว migration ด้วย `like '002%'`** — บน production มีแถว
`002_mko_review_publish` อยู่แล้วจากเดือนกันยายน การนับแบบนี้จึงได้ 1 **ตั้งแต่ก่อนรัน**
อ่านผิดได้ว่า migration นี้รันไปแล้ว · เปลี่ยนเป็นเทียบชื่อเต็ม
`version = '002_mko_subjects_published'` ซึ่งได้ 0 ก่อนรันและ 1 หลังรัน

พร้อมกันนั้นเพิ่มการตรวจรับที่ **ยืนยันผล** แทนการพิมพ์ให้คนอ่าน: นับตาราง วิว คอลัมน์
`prereq_checked_page` (ทั้งในตารางและในวิว) ข้อบังคับ CHECK แถว migration จำนวนแถว
ในวิวทั้งสอง และยอดของตารางเดิมเจ็ดตาราง · ข้อใดไม่ผ่านให้คืนสถานะ 1 และบอกให้ย้อนกลับ

diff: [docs/raw/round9/scripts.diff](raw/round9/scripts.diff) · สำเนาบนเซิร์ฟเวอร์กับใน
ที่เก็บ md5 ตรงกันทั้งสองไฟล์ (`80f5ecb4…` `8d9bd82b…`)

---

## 3. สำรองและทดสอบกู้คืนก่อน migration

```
== B.1.1 สำรองฐาน production ==
  สถานะออกของ pg_dump = 0
  54103448 ไบต์ /home/ubuntu/backups/prod_pre_migrate002_20261014T091133Z.dump
== B.1.2 ทดสอบกู้คืน dump นี้ลงฐานชั่วคราว ==
  sha256 24 ตัวแรก: 95e3c9e8518a203481416c04
  จำนวนรายการในสารบัญ: 340 · ตารางหลักที่พบ: 3 (ต้องได้ 3)
  กู้ลงฐานชั่วคราว restore_check_20261014091141
  สถานะออกของ pg_restore: 0 · บรรทัด error: 0 · warning: 0
```

เทียบยอดกับ production (อ่านอย่างเดียวทั้งสองฝั่ง)

| ตาราง | ต้นทาง | กู้คืน | ผล |
|---|---|---|---|
| `courses` | 24 | 24 | ตรง |
| `course_documents` | 31 | 31 | ตรง |
| `course_chunks` | 9039 | 9039 | ตรง |
| `mko.publications` | 4 | 4 | ตรง |
| `mko.published_values` | 398 | 398 | ตรง |
| `mko.published_list_items` | 330 | 330 | ตรง |

ลบฐานชั่วคราวเรียบร้อย · `verify_backup.sh` คืนสถานะ **0** จึงเดินต่อ
(ถ้าไม่ผ่าน สคริปต์จะหยุดก่อนรัน migration ตามที่สั่ง)

`migrate_002.sh` สำรองฐานอีกชุดเองในขั้นที่ 1 คือ
`prod_pre_migrate002_20261014T091203Z.dump` (54,103,448 ไบต์) จึงมีสำรองก่อน
migration สองชุดจากสถานะเดียวกัน

---

## 4. ผล migration

```
== 2. สถานะก่อนรัน ==
  แถวของ 002_mko_subjects_published ก่อนรัน: 0 (คาดว่า 0)
== 3. รัน migration ==
CREATE VIEW
CREATE VIEW
INSERT 0 1
COMMIT
```

บรรทัด `CREATE TABLE` ถูกตัดออกเพราะสคริปต์ส่งผล psql ผ่าน `tail -4` · จึงอ่านโครงสร้าง
จริงจากฐานมาเป็นหลักฐานแทนการเชื่อข้อความจากคำสั่ง (ข้อ 5)

### ตรวจรับที่สคริปต์ยืนยันเอง

| ข้อ | ต้องได้ | ได้จริง |
|---|---|---|
| ตารางใหม่ | 2 | **2** (`published_subjects`, `published_subject_prerequisites`) |
| วิวใหม่ | 2 | **2** (`v_live_subjects`, `v_live_subject_prerequisites`) |
| คอลัมน์ `prereq_checked_page` ในตาราง | 1 | **1** |
| คอลัมน์ `prereq_checked_page` ในวิว | 1 | **1** |
| ข้อบังคับ CHECK ของคอลัมน์นั้น | 1 | **1** |
| แถว `002_mko_subjects_published` | 1 | **1** |
| แถวใน `schema_migrations` ทั้งหมด | 8 (เดิม 7) | **8** |
| `v_live_subjects` | 0 แถว | **0** |
| `v_live_subject_prerequisites` | 0 แถว | **0** |

ตาราง `mko.subjects` ที่โผล่ในรายการชื่อ **ไม่ใช่ของ migration นี้** — เป็นตารางเดิมจาก
migration 001 ที่เข้าเงื่อนไขค้นชื่อ `%subject%` เท่านั้น

### ของเดิมไม่ถูกแตะ (อ่านหลัง migration)

| ตาราง | จำนวนแถว |
|---|---|
| `mko.publications` | 4 |
| `mko.published_values` | 398 |
| `mko.published_list_items` | 330 |
| `courses` | 24 |
| `course_documents` | 31 |
| `course_chunks` | 9039 |
| `chat_answer_cache` | 168 (ไม่ลบแคชตามที่สั่ง) |

---

## 5. โครงสร้างที่อ่านจากฐานจริง

`mko.published_subjects` — 17 คอลัมน์ · `prereq_checked_page` อยู่ **ท้ายสุด**

```
1. publication_id uuid      7. hours_pattern text     13. page_start integer
2. course_id uuid           8. requirement text       14. page_end integer
3. code text                9. section text           15. quote text
4. name_th text            10. category_path ARRAY    16. reviewed_by text
5. name_en text            11. document_id uuid       17. prereq_checked_page integer
6. credits smallint        12. source_filename text
```

`mko.v_live_subjects` — 18 คอลัมน์ · `prereq_checked_page` อยู่ตำแหน่งที่ **18 (ท้ายสุด)**
ตามข้อจำกัดของ `CREATE OR REPLACE VIEW` ที่เพิ่มคอลัมน์ได้เฉพาะท้ายรายการ

`mko.published_subject_prerequisites` 10 คอลัมน์ ·
`mko.v_live_subject_prerequisites` 12 คอลัมน์ (มี `prerequisite_name_th` ให้ตอบชื่อวิชาได้)

ข้อบังคับของ `published_subjects` ที่อ่านได้จากฐาน

```
published_subjects_pkey                      PRIMARY KEY (publication_id, course_id, code)
published_subjects_prereq_checked_page_check CHECK (prereq_checked_page >= 1)
published_subjects_requirement_check         CHECK (requirement IN ('required','elective','choose_group'))
published_subjects_credits_check             CHECK (credits >= 0 AND credits <= 60)
published_subjects_page_start_check          CHECK (page_start >= 1)
published_subjects_page_end_check            CHECK (page_end >= 1)
published_subjects_check                     CHECK (page_end >= page_start)
published_subjects_quote_check               CHECK (length(btrim(quote)) > 0)
published_subjects_publication_id_fkey       FK -> mko.publications(id) ON DELETE CASCADE
published_subjects_course_id_fkey            FK -> courses(id) ON DELETE CASCADE
published_subjects_document_id_fkey          FK -> course_documents(id) ON DELETE SET NULL
```

แถว migration ใหม่: `002_mko_subjects_published | 2026-10-14 16:12:12.108954+07`

**เทียบกับฐานทดสอบที่ตรวจรับไว้แล้ว** — อ่านคอลัมน์ของสองตารางสองวิวจากทั้งสองฐาน
ได้ **57 คอลัมน์เท่ากัน และตรงกันทุกบรรทัด** (ชื่อตาราง ลำดับคอลัมน์ ชื่อคอลัมน์ ชนิดข้อมูล)

> หมายเหตุความถูกต้องของการตรวจ: การเทียบครั้งแรกของผมเขียน SQL ผิดจนได้ไฟล์ว่าง
> ทั้งสองฝั่ง แล้ว `diff` รายงานว่า "ตรงกัน" ซึ่งเป็นการกลบความล้มเหลวแบบเดียวกับที่
> ไล่แก้ในสคริปต์ release · แก้โดยเขียน SQL เป็นไฟล์แล้วบังคับว่าต้องอ่านได้ไม่น้อยกว่า
> 50 คอลัมน์ก่อนจะสรุปอะไร ผลที่รายงานข้างบนมาจากการตรวจที่แก้แล้ว
> ([docs/raw/round9/06-structure-vs-testdb.log](raw/round9/06-structure-vs-testdb.log))

---

## 6. ตรวจรับคำตอบหลัง migration

`verify.sh` คืนสถานะ **0** — เนื้อหาไม่ตรงเกณฑ์ 0 · เกิน 5 วินาที 0 · บริการขัดข้อง 0

| # | คำถาม | ผล | เวลาในเซิร์ฟเวอร์ | source |
|---|---|---|---|---|
| 1 | CS พ.ศ. 2561 กี่หน่วยกิต | ไม่น้อยกว่า 130 หน่วยกิต · `cs61.pdf` หน้า 6 | 17ms | structured |
| 2 | คณิตศาสตร์ กี่หน่วยกิต | แยกฉบับ 2569: 124 · 2564: 130 | 14ms | structured |
| 3 | IT พ.ศ. 2566 กี่หน่วยกิต | ไม่น้อยกว่า 130 หน่วยกิต · `it66.pdf` หน้า 5 | 14ms | structured |
| 4 | ปริญญาโทเกษตร กี่หน่วยกิต | ไม่น้อยกว่า 36 หน่วยกิต · `agri68_master.pdf` หน้า 6 | 13ms | structured |
| 5 | ปริญญาเอก CS กี่หน่วยกิต | "ยังไม่พบ…ในข้อมูลของระบบ" ไม่มีเลข 130 | 11ms | rag |

บรรทัด timing ของรอบนี้ 5 บรรทัดพอดี · **เรียกโมเดล 0 · ตอบจากแคช 0** ·
`ล้มกลางคัน` 0 · `ValueError` ข้ามบริบท 0

### พฤติกรรมคำถามรายวิชาเมื่อวิวมีแล้วแต่ยังว่าง

นี่คือความเสี่ยงเฉพาะของขั้นนี้: ด่านรายวิชา "ตื่น" ขึ้นมาแล้วเพราะวิวมีจริง แต่ยังไม่มี
ข้อมูล · ถ้าโค้ดอนุมานจากตารางว่าง จะตอบผิดว่า "ไม่มีวิชาบังคับก่อน"

| คำถาม | คำตอบที่ได้ (เหมือนก่อน migration ทุกตัวอักษร) |
|---|---|
| วิชา 4121202 ชื่อว่าอะไร | "ผมไม่พบข้อมูลนี้ในเอกสารหลักสูตร (มคอ.2) ที่มีอยู่ครับ จึงยังตอบให้ไม่ได้" แล้วแนะช่องทางติดต่อ |
| วิชา 4121204 มีวิชาบังคับก่อนอะไร | ถามกลับว่าสนใจสาขาไหน พร้อมรายชื่อหลักสูตร 12 + 2 |

**ไม่มีการกุข้อมูลและไม่สรุปว่าไม่มีวิชาบังคับก่อน** · ถ้อยคำเฉพาะของรายวิชาจะใช้ได้
หลังขั้น C เมื่อมีข้อมูลเผยแพร่แล้ว

---

## 7. ถ้าต้องย้อนขั้น B

```bash
ssh -i ~/.ssh/oci.key ubuntu@161.118.237.37 bash /home/ubuntu/release-fix-8c3cfbe/rollback_002.sh
```

ลบเฉพาะสองตารางสองวิวที่ 002 สร้าง และลบแถว `002_mko_subjects_published` แถวเดียว
(ไม่แตะ `002_mko_review_publish`) · โค้ดทนกับการไม่มีวิวนี้อยู่แล้ว — ยืนยันจากการที่
ขั้น A ผ่านการตรวจรับทั้งหมดบนฐานที่ยังไม่มีวิว

ถ้าต้องกู้ฐานข้อมูล ใช้ `prod_pre_migrate002_20261014T091133Z.dump` ซึ่ง
**ทดสอบกู้คืนแล้วว่าใช้ได้จริง** (ข้อ 3) หรือ `prod_pre_migrate002_20261014T091203Z.dump`

---

## 8. สถานะขั้นต่อไป

| ขั้น | สถานะ |
|---|---|
| A โค้ด backend | ขึ้นแล้วและตรวจรับผ่าน · `sha256:b201441a…` |
| **B migration 002** | **ขึ้นแล้วและตรวจรับผ่าน (รายงานนี้)** |
| C เผยแพร่ข้อมูลรายวิชาและอาชีพ | **ยังไม่ทำ — รออนุมัติแยก** · `mko.publications` ยังเป็น 4 ชุด · วิวรายวิชายัง 0 แถว |

สิ่งที่ยังไม่ได้ทำอื่น ๆ

1. **ชุด 37 ข้อโดยปิดแคชบน production** ยังไม่รัน · นับไว้แล้วว่า **12 ข้อของชุดมีคำตอบ
   ค้างอยู่ในแคช** ถ้ารันโดยไม่ลบแคชก่อน คะแนนจะไม่ใช่ของ image นี้
2. `verify_subjects.sh` (20 ข้อตรวจ) ต้องรอหลังขั้น C
3. คำอธิบายรายวิชา 33 รหัสจาก 82 รหัสไม่ซ้ำยังไม่มีในเล่ม `cs66.pdf`
4. เปลี่ยนคีย์ Gemini · `g1-02`, `c1-05` ยังไม่ยืนยัน gold

---

## 9. หลักฐานดิบ

| ไฟล์ | เนื้อหา |
|---|---|
| [01-backup-and-restore-check.log](raw/round9/01-backup-and-restore-check.log) | สำรองใหม่ + ทดสอบกู้คืนลงฐานชั่วคราว |
| [02-migrate-002.log](raw/round9/02-migrate-002.log) | ผล migration และการตรวจรับ พร้อม `exit=0` |
| [03-verify-after-migration.log](raw/round9/03-verify-after-migration.log) | `verify.sh` หลัง migration พร้อม `exit=0` |
| [04-answers-after-migration.log](raw/round9/04-answers-after-migration.log) | คำตอบเต็มเจ็ดคำถามพร้อมที่มา |
| [05-structure.log](raw/round9/05-structure.log) | คอลัมน์ ข้อบังคับ และ `schema_migrations` ที่อ่านจากฐาน |
| [06-structure-vs-testdb.log](raw/round9/06-structure-vs-testdb.log) | เทียบโครงสร้าง production กับฐานทดสอบ 57 คอลัมน์ |
| [scripts.diff](raw/round9/scripts.diff) | diff ของ `migrate_002.sh` และ `rollback_002.sh` |
