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

---

# รอบที่ 2 — ลบบัญชีทดสอบ `@example.com` ทั้งหมด

**3 พ.ย. 2569 · 08:09 น.** · เจ้าของระบบอนุมัติให้ลบทั้งหมดหลังเห็นผลกระทบแล้ว

| | |
|---|---|
| ลบไป | **145 บัญชี** ที่อีเมลลงท้าย `@example.com` (รวมชุด `try-` ของรอบแรกที่ลบไปก่อนหน้า) |
| ผู้ใช้ทั้งหมด | 157 → **12** |
| ประวัติแชทที่ถูกลบตาม cascade | เซสชัน 4,549 → **2,681** · ข้อความ 8,632 → **4,934** |
| ไฟล์สำรอง (สิทธิ์ 600) | `/home/ubuntu/backups/ex_users_20261103-080912.csv` (145 แถว) · `ex_sessions_…csv` (1,868 แถว) · `ex_messages_…csv` (3,698 แถว) |

## ผลกระทบที่แจ้งก่อนลงมือ

110 จาก 145 บัญชีมีประวัติแชทติดอยู่ รวม **1,868 เซสชัน · 3,698 ข้อความ**
คิดเป็นราว **43%** ของประวัติทั้งระบบ · แจ้งตัวเลขนี้ก่อนแล้วจึงได้รับอนุมัติให้ลบทั้งหมด
· รอบนี้จึงสำรอง **ทั้งสามตาราง** ไม่ใช่เฉพาะตารางผู้ใช้เหมือนรอบแรก

กลุ่มบัญชีที่ลบ: `eval-` 33 · `probe-` 31 · `behaviour-` 15 · `match-` 12 · `spec-` 5 ·
`dbg-` 3 · `v-` 3 · `test-` 2 · `chat-` 2 · `rep-` 2 · `fix-` 1 และชุด `try-` 50 จากรอบแรก
— ทั้งหมด role `user` ไม่มีบัญชีจริงปน

## บัญชีที่เหลือ 12 บัญชี

ผู้ดูแล `Tester@gmail.com` (admin) · บัญชีมหาวิทยาลัยสองบัญชี (`@pnru.ac.th`,
`@365.pnru.ac.th`) · **`public-web@stpnru.local` ซึ่งเป็นบัญชีที่หน้าเว็บสาธารณะใช้คุยกับแชท
ยังอยู่ครบ** · และบัญชีทดสอบเก่าที่ใช้โดเมนทั่วไปอีก 8 บัญชี (ไม่เข้าเงื่อนไข `@example.com`
จึงไม่ถูกลบ — ถ้าต้องการลบด้วยต้องสั่งแยก)

## ตรวจหลังลบ

| ข้อตรวจ | ผล |
|---|---|
| บัญชี `@example.com` คงเหลือ | 0 |
| เว็บ · `/api/health` | HTTP 200 · `{"status":"ok"}` |
| **แชทสาธารณะยังตอบได้** | ถามค่าเทอมวิทคอม ได้คำตอบปกติใน 0.26 วินาที |

## กู้คืน

ลำดับสำคัญ ต้องคืน `users` ก่อน แล้ว `chat_sessions` แล้วค่อย `chat_messages`
(ไฟล์ทั้งสามอยู่ในโฟลเดอร์ `/home/ubuntu/backups/` ชุดเวลา `20261103-080912`)

```bash
P=course-advisor-system-postgres-1
for f in ex_users ex_sessions ex_messages; do
  sudo docker cp /home/ubuntu/backups/${f}_20261103-080912.csv $P:/tmp/$f.csv
done
sudo docker exec $P psql -U postgres -d course_advisor   -c "\copy users from '/tmp/ex_users.csv' with csv header"   -c "\copy chat_sessions from '/tmp/ex_sessions.csv' with csv header"   -c "\copy chat_messages from '/tmp/ex_messages.csv' with csv header"
```

---

# ปล่อยตัวปิดหน้าตั้งค่า AI (frontend เท่านั้น)

**3 พ.ย. 2569 · 08:13 น.**

| | |
|---|---|
| คอมมิต | `4e8e14a` (สาขาพัฒนา) → cherry-pick เป็น `f1e5d39` ในชุด release (tag `rel/hide-ai-settings`) |
| บันเดิลก่อน | `index-C3bbgSew.js` |
| บันเดิลหลัง | **`index-DadpkUMf.js`** (CSS เดิม `index-DCsCTR8d.css` ไม่เปลี่ยน) |
| ย้อนกลับ | `cd /home/ubuntu/release-hide-ai-settings-2569-11-03 && ./rollback_web.sh --run web-run-20261103-081321` |

ต่างจากชุดที่ live อยู่ **2 ไฟล์ · +11 −4 บรรทัด** คือปิดเมนูด้วยธง `enabled: false`
ทำให้ตัวกรองเมนูอ่านธงนั้นจริง และเปลี่ยนเส้นทาง `/admin/ai-settings` ให้พาไปแดชบอร์ด

ตรวจในบันเดิลที่เว็บเสิร์ฟจริง: `enabled:!1` มี 1 รายการ (อีก 9 เมนูยังเปิด) ·
เส้นทาง ai-settings ชี้ไป `{to:"/admin/dashboard",replace:!0}` · ไม่มีช่องค้นหา Site Sync
ปุ่มยืนยัน หรืองาน AiSettings ที่ยังไม่อนุมัติติดขึ้นไปด้วย
