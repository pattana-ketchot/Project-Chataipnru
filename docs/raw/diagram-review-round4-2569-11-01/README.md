# ชุดไดอะแกรมสำหรับตรวจความถูกต้อง — SCI Advisor

จัดทำ 1 พฤศจิกายน 2569 · ส่งให้ผู้ตรวจอิสระเทียบกับระบบจริง

## โจทย์ของชุดนี้

**แก้เฉพาะที่มีหลักฐานรองรับ ไม่แก้ภาพเพื่อเดาให้ตรง**

รอบที่ 1–4 รวมแก้แล้ว **19 จาก 21 ภาพ** · อีก 2 ภาพตรวจแล้วไม่ต้องแก้
ทุกภาพผ่านการเทียบกับโค้ด DDL หรือ production แล้ว
ทุกการแก้มีเลขบรรทัดของโค้ดหรือ DDL กำกับ
ส่วนที่ยืนยันไม่ได้ **ไม่เติมขึ้นเอง** แต่เขียนไว้ว่าขาดอะไรและต้องรันอะไรถึงจะได้มา

> ## รอบที่ 4 — ตรวจครบทุกภาพแล้ว
>
> **ไม่มีภาพใดที่ยังไม่ได้ตรวจ** · ผ่าน 13 ภาพ · ผ่านแต่มีข้อจำกัด 8 ภาพ · ยังไม่รับรอง 0 ภาพ
>
> - **[DIAGRAM_STATUS_2569-11-01.md](DIAGRAM_STATUS_2569-11-01.md)** — สถานะรายภาพ พร้อมข้อจำกัดที่เหลือ
> - **[PRODUCTION_VERIFICATION_2569-11-01.md](PRODUCTION_VERIFICATION_2569-11-01.md)** — ผลตรวจ production พร้อมคำสั่งที่ใช้
> - **[CHANGES_ROUND2_2569-11-01.md](CHANGES_ROUND2_2569-11-01.md)** — รายการแก้ตอบผลตรวจทีละข้อ
> - **[IMAGE_FINGERPRINT.md](IMAGE_FINGERPRINT.md)** — sha256 คู่ `.puml` กับภาพ
> - **[SCHEMA_GAPS.md](SCHEMA_GAPS.md)** — ช่องว่างที่เหลือ
> - `diagrams-slides/DFD_REGISTER.md` — ทะเบียนหมายเลขกลาง
> - `schema/production__published_subjects.sql` — DDL จาก production ของสองตารางที่ repo ไม่มี
>
> **ภาพทุกไฟล์สร้างใหม่แล้วหลังแก้ครบ** ไม่มีภาพที่เก่ากว่าต้นฉบับเหลืออยู่
> **`diagrams-report/` เลิกใช้แล้ว** — `diagrams-slides/` เป็นต้นฉบับชุดเดียวทั้งสไลด์และรูปเล่ม

## อ่านตามลำดับนี้

1. **[DIAGRAM_INDEX.md](DIAGRAM_INDEX.md)** — ชื่อและคำอธิบายภาพทั้ง 21 ภาพ พร้อมสถานะว่าภาพไหนตรวจแล้ว
2. **[DIAGRAM_REVIEW_EVIDENCE.md](DIAGRAM_REVIEW_EVIDENCE.md)** — หลักฐานของทุกการแก้ · สิ่งที่ยังยืนยันไม่ได้ · คำถาม 6 ข้อที่อยากให้ตอบ
3. ไฟล์หลักฐานในโฟลเดอร์ย่อย

## โฟลเดอร์

| โฟลเดอร์ | เนื้อหา |
|---|---|
| `diagrams-slides/` | ชุดที่ใช้ในสไลด์ — `.puml` ต้นฉบับ + `.png` + `.svg` 21 ภาพ |
| `diagrams-report/` | ชุดที่ใช้ในเล่มรายงาน — ยังไม่ได้แก้ในรอบนี้ ป้ายบนเส้นเป็นเลขอ้างตาราง |
| `schema/` | `schema.sql` · migration ทั้ง 12 ไฟล์ · `TABLES_PK_FK.md` ที่สกัด PK/FK/UNIQUE ไว้แล้ว |
| `config/` | `Caddyfile` · compose ทั้ง prod/worker/local · `.env.example` |
| `api/` | `API_ROUTES.md` — 70 เส้นทาง พร้อมด่านสิทธิ์ของแต่ละเส้น |
| `permissions/` | `deps.py` · `007_web_auth.sql` · `20-roles.sh` |
| `schema/production__published_subjects.sql` | DDL จาก production ของ `mko.published_subjects` และ `published_subject_prerequisites` |

## ข้อควรรู้ก่อนเริ่มตรวจ

**อ่าน production แล้วเมื่อ 1 พ.ย. 2569 แบบอ่านอย่างเดียว** — 7 คอนเทนเนอร์ · โครงสร้างฐานข้อมูล
· คอลัมน์ `provider` · DDL ของสองตารางที่ repo ไม่มี · ตรวจว่า webapi ยังเรียก Supabase ได้จริง
ไม่ได้เปลี่ยนอะไร ไม่ได้ deploy ไม่ได้รันชุดทดสอบ ดู `PRODUCTION_VERIFICATION_2569-11-01.md`

**ภาพตรงกับต้นฉบับแล้วทุกไฟล์** ยืนยันด้วย sha256 ใน `IMAGE_FINGERPRINT.md`

**ค่าตั้งของ production ที่ยืนยันแล้ว** `LLM_MODEL=qwen2.5:3b` · `EMBED_MODEL=bge-m3` ·
`GEMINI_MODEL=gemini-3.5-flash-lite` · `CHAT_TOP_K=25` (ค่าตั้งต้นในโค้ดคือ 8) ·
`LLM_PROVIDER=gemini` · `STRUCTURED_ANSWERS=on`

**ตัวเลขฐานข้อมูลที่ถูกต้องคือของ production** — **43 ตาราง** (`public` 14 · `mko` 22 · `web` 7)
· คีย์นอก **73** · วิว **10** ตัวเลข 39/67 ที่เคยใช้คือจำนวนที่ DDL ใน repo ประกาศ ไม่ใช่ของจริง
และ `DATABASE_DIAGRAMS_AND_DICTIONARY.md` ที่เขียน 28 ตาราง · 6 วิว · 60 คีย์นอก **ไม่ตรง**

**layout ของภาพยังไม่ได้จัด** `dfd-level1` และ `dfd-level2-p2` เส้นตัดกันมาก
รอบนี้เน้นความถูกต้องของเนื้อหาก่อน จะจัด layout หลังเนื้อหาผ่านการตรวจ

## ไม่มีในชุดนี้

ข้อมูลผู้ใช้ · dump ข้อมูลจริง · `.env` ของ production · คีย์ API · ไฟล์ PDF ต้นฉบับ

`.env.example` ที่แนบมามีแต่ค่าตั้งต้นแบบ `change-me-*` ตรวจแล้วว่าไม่มีค่าลับจริง

## สร้างภาพใหม่จากต้นฉบับ

```bash
bash diagrams-slides/render-local.sh
```

ต้องมี Java 11 ขึ้นไป และ `plantuml.jar` วาดด้วย layout engine smetana ที่อยู่ในตัว jar
จึงไม่ต้องติดตั้ง Graphviz และไม่ส่งไฟล์ออกนอกเครื่อง
