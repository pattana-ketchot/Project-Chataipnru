# B2 — Author Identity Cross-Check (READ ONLY)

วันที่ตรวจ: 2026-10-02
วิธีตรวจ: Supabase MCP `execute_sql` (SELECT เท่านั้น) — ไม่มี INSERT / UPDATE / DELETE / DDL / Migration
การ hash: คำนวณภายใน PostgreSQL ด้วย `encode(extensions.digest(lower(btrim(email)),'sha256'),'hex')`
(ไม่มีการ SELECT email จริงหรือ UUID ออกมาจากฐานข้อมูล)

---

## 1. Author ของ courses / news

| ตัวชี้วัด | ค่า |
|---|---|
| courses_author_count (distinct created_by) | 1 |
| news_author_count (distinct created_by) | 1 |
| courses rows ที่ created_by IS NULL | 0 |
| news rows ที่ created_by IS NULL | 0 |
| same_account | **true** |

### author_email_sha256 (JOIN auth.users ภายใน DB)

| source | author_email_sha256 |
|---|---|
| courses | `716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571` |
| news | `716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571` |

ตรงกับ known author SHA-256 จาก verification ก่อนหน้า → **ยืนยันซ้ำได้ (reproducible)**

---

## 2. Owner-provided hash

Owner-provided SHA-256:
`66067ef9e155e39767ab7da916d84ee8ff70efe1459b4c0808fc776d52d85848`

| ตัวชี้วัด | ค่า |
|---|---|
| owner_hash_match_count (ใน auth.users) | **1** |
| owner_hash_is_courses_author | **false** |
| owner_hash_is_news_author | **false** |

### ข้อมูลประกอบ (read-only, ไม่เปิดเผย identity)

| ตัวชี้วัด | ค่า |
|---|---|
| auth.users ทั้งหมด | 3 |
| distinct email hashes ใน auth.users | 3 |
| author hash match count ใน auth.users | 1 |
| owner account = author account (same id) | **false** |
| owner_hash_is_courses_updater (updated_by) | false |
| owner_hash_is_news_updater (updated_by) | false |

---

## 3. Classification

### **B. DIFFERENT_SUPABASE_ACCOUNT**

เหตุผล:
- Owner-provided hash **มี** account อยู่จริงใน `auth.users` (match 1 account)
- แต่ account นั้น **ไม่ใช่** `created_by` ของ `public.courses` และ **ไม่ใช่** `created_by` ของ `public.news`
- `created_by` ของ courses และ news เป็น account เดียวกัน และ hash email ของ account นั้นคือ
  `716e...c571` ซึ่ง **ต่างจาก** owner-provided hash `6606...5848`

สรุปตรงตัว: project owner ที่เห็นใน Supabase Dashboard และ author ของข้อมูล courses/news
เป็น **สอง Supabase account ที่ต่างกัน** ภายใน project เดียวกัน

---

## 4. Recommended next step

1. **ยืนยันความตั้งใจก่อน**: ตัดสินใจว่าต้องการให้ author ของ courses/news เป็น owner account
   (`6606...5848`) หรือยอมรับว่า author เดิม (`716e...c571`) คือ account ที่ถูกต้องตามประวัติการสร้างข้อมูล
2. ถ้าต้องการให้ author = owner account:
   - ต้องมีการ **เขียน production** (UPDATE `created_by`) ซึ่ง **ยังไม่ได้ทำ** ในรอบนี้ และ
     **ต้องรออนุมัติจาก owner อย่างชัดเจน** ก่อนเท่านั้น
   - ควรทำผ่าน migration ที่ review แล้ว + backup ก่อน ไม่ใช่ ad-hoc SQL
3. ถ้ายอมรับ author เดิม: อัปเดตเอกสาร B2 ชุดก่อน (`B2_SUPABASE_AUTHOR_HASH.md`,
   `B2_USER_MAPPING_FINAL.md`) ให้ระบุชัดว่า owner account ≠ data author account
   เพื่อไม่ให้สับสนในการนำเสนอ
4. **ยังไม่ดำเนินการ Migration 005 / Data Migration ต่อ** — หยุดรอการตัดสินใจจาก owner

---

## 5. Safety statement

- ใช้คำสั่ง SELECT เท่านั้น (5 queries) — ไม่มี INSERT / UPDATE / DELETE / CREATE / ALTER / DROP / DDL
- ไม่มีการ apply migration, ไม่สร้าง user, ไม่แก้ `created_by`, ไม่แก้ `auth.users`
- ไม่มีการ deploy / commit / push / merge
- `extensions.digest()` ใช้งานได้ (pgcrypto ติดตั้งใน schema `extensions`) — ไม่ต้อง enable extension,
  ไม่เปลี่ยน `search_path`, ไม่ดึง email ออกมา hash ภายนอก
- เอกสารนี้ไม่มี email จริงหรือ Supabase UUID
