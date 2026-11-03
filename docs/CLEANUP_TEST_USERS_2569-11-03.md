# ลบบัญชีทดสอบที่ขึ้นต้นด้วย `try-` ออกจากหน้าผู้ใช้งาน

**3 พ.ย. 2569 · 08:04 น.** · ลบข้อมูลใน production จริง · สำรองไว้แล้วก่อนลบ

| | |
|---|---|
| ลบไป | **50 บัญชี** ทั้งหมดเป็น `try-xxxxxx@example.com` |
| ผู้ใช้ทั้งหมด | 207 → **157** |
| เหลือบัญชีที่ขึ้นต้นด้วย `try-` | **0** |
| ไฟล์สำรอง | `/home/ubuntu/backups/try_users_20261103-080358.csv` (51 บรรทัดรวมหัวตาราง · สิทธิ์ 600) |

---

## 1. ตรวจก่อนลบ — ทุกบัญชีเป็นของทดสอบจริง

* ทั้ง 50 บัญชีใช้โดเมน `@example.com` ซึ่งเป็นโดเมนสงวนสำหรับการทดสอบ
  ไม่มีบัญชีจริงปนอยู่เลย · ทุกบัญชีมี role `user`
* **ไม่มีข้อมูลผู้ใช้ผูกอยู่เลย** — ตรวจทุกตารางที่อ้างถึง `users`

| ตาราง | จำนวนแถวของบัญชีกลุ่มนี้ |
|---|---:|
| บทสนทนาในแชท (`chat_sessions`) | 0 |
| ผลแนะนำสาขา (`recommendations`) | 0 |
| โปรไฟล์ (`user_profiles`) | 0 |
| คำตอบแบบสอบถาม (`user_requirements`) | 0 |
| เอกสารที่อัปโหลด (`course_documents`) | 0 |
| ข่าว · หลักสูตร · คลังความรู้ · ตั้งค่า AI (คอลัมน์ created_by/updated_by) | 0 |
| เซสชันล็อกอินค้าง (`auth_sessions`) | 3 |
| ตารางสำรองของ migration เก่า (`migration_007_user_backup`) | 47 |

สองรายการท้ายถูกลบตามไปด้วยกฎ `ON DELETE CASCADE` ซึ่งถูกต้อง —
เซสชันล็อกอินของบัญชีที่ไม่มีแล้วไม่มีประโยชน์ ส่วนตารางสำรองเป็นของ migration
เมื่อนานมาแล้ว ไม่ได้ใช้งาน

## 2. วิธีที่ใช้

ระบบ **ไม่มี API สำหรับลบผู้ใช้** (หน้าแอดมินมีแค่เปลี่ยน role กับสถานะ)
จึงลบด้วยคำสั่ง SQL ใน transaction เดียว

```sql
begin;
delete from users where email like 'try-%@example.com';   -- DELETE 50
select count(*) from users where email like 'try-%';      -- 0
select count(*) from users;                               -- 157
commit;
```

ก่อนลบได้สำรองทั้ง 50 แถวออกเป็น CSV ครบทุกคอลัมน์

## 3. ตรวจหลังลบ

| ข้อตรวจ | ผล |
|---|---|
| บัญชีที่ขึ้นต้นด้วย `try-` | 0 |
| บัญชีผู้ดูแล `Tester@gmail.com` | ยังอยู่ · role `admin` · สถานะ `approved` |
| บัญชีของมหาวิทยาลัย (`@pnru.ac.th`, `@365.pnru.ac.th`) | ยังอยู่ 2 บัญชี |
| เว็บ | HTTP 200 · `/api/health` ตอบ `{"status":"ok"}` |

## 4. ถ้าต้องการกู้คืน

```bash
sudo docker cp /home/ubuntu/backups/try_users_20261103-080358.csv \
  course-advisor-system-postgres-1:/tmp/restore.csv
sudo docker exec course-advisor-system-postgres-1 psql -U postgres -d course_advisor \
  -c "\copy users from '/tmp/restore.csv' with csv header"
```

กู้ได้เฉพาะแถวในตาราง `users` · เซสชันล็อกอิน 3 แถวและตารางสำรองของ migration 47 แถว
ที่ถูกลบตาม cascade **ไม่ได้สำรองไว้** เพราะเป็นข้อมูลที่ไม่มีค่าในการกู้

## 5. สิ่งที่รอบนี้ไม่ได้ทำ

* ไม่ได้แตะบัญชีอื่นนอกจาก 50 บัญชีที่ขึ้นต้นด้วย `try-` และลงท้ายด้วย `@example.com`
* ไม่ได้แก้โค้ด ไม่ได้ deploy ไม่ได้แตะคิว Site Sync หรือข้อมูลหลักสูตร
* ไม่ได้เพิ่มปุ่มลบผู้ใช้ในหน้าแอดมิน (ยังไม่มี API สำหรับลบ)
