# ตรวจบัญชี Tester@gmail.com ที่ล็อกอินไม่ผ่าน — 2569-10-13

ตรวจจากฐาน production แบบ **อ่านอย่างเดียว** และอ่านโค้ดจากในคอนเทนเนอร์ที่รันจริง
**ยังไม่ได้ตั้งรหัสใหม่ ยังไม่ได้แก้ฐานข้อมูล**

สคริปต์ที่ใช้ (ผ่าน `py_compile` ทั้งสามไฟล์):

| ไฟล์ | หน้าที่ | sha256 (8 ไบต์แรก) |
|---|---|---|
| [tools/account/check_account.py](tools/account/check_account.py) | ตรวจบัญชีแบบอ่านอย่างเดียว | `e9c8668e8503a030` |
| [tools/account/reset_password.py](tools/account/reset_password.py) | ตั้งรหัสใหม่ ถามยืนยันก่อนเขียน | `7a5b630ab750402f` |
| [tools/account/login_probe.py](tools/account/login_probe.py) | ทดสอบล็อกอิน รายงานแค่สถานะ HTTP | `a2ec52754e55f475` |

---

## 1. สรุปคำตอบ

**บัญชีไม่ได้มีปัญหา — รหัสผ่านที่กรอกไม่ตรงกับที่เก็บไว้**

ตัวนับรหัสผิดของบัญชีนี้ขยับขึ้นเป็น 2 แล้ว ซึ่งโค้ดจะบันทึกค่านี้
**เฉพาะเมื่อหาแถวผู้ใช้เจอและ `verify_password` คืนค่าไม่ผ่าน** เท่านั้น
([auth.py](backend/app/api/routes/auth.py) ใน container: `record_login_failure`
อยู่ในเงื่อนไข `if user is not None and not ok`)

ดังนั้นตัดสาเหตุเหล่านี้ออกได้ด้วยหลักฐาน ไม่ใช่ด้วยการเดา:

| สาเหตุที่สงสัยไว้ | ผลตรวจ | สรุป |
|---|---|---|
| อีเมลสะกดตัวพิมพ์ไม่ตรง | คอลัมน์เป็น `citext` ทั้งในฐานและใน model · ค้นด้วย `Tester@` และ `tester@` เจอทั้งคู่ | **ไม่ใช่สาเหตุ** |
| ไม่มีบัญชีนี้ในฐาน | พบ 1 แถว จาก 204 บัญชี | **ไม่ใช่สาเหตุ** |
| `is_active = False` | `True` | **ไม่ใช่สาเหตุ** |
| สิทธิ์ไม่พอ | `role = admin` · `status = approved` · `is_admin = True` | **ไม่ใช่สาเหตุ** |
| บัญชีถูกล็อก | `locked_until = None` · ถ้าถูกล็อกจะได้ **429** ไม่ใช่ 401 | **ไม่ใช่สาเหตุ** |
| hash เป็นรูปแบบที่โค้ดอ่านไม่ได้ | `$2b$` ยาว 60 · `password_scheme = bcrypt_sha256` ตรงกัน และเคยล็อกอินผ่านด้วยคู่นี้เมื่อ 11 ต.ค. | **ไม่ใช่สาเหตุ** |
| **รหัสผ่านไม่ตรง** | ตัวนับรหัสผิด = 2 | **คือสาเหตุ** |

---

## 2. ค่าที่อ่านได้จากฐาน production

```
id                 : 4ad26503-1822-48ce-a39d-25895d00cfd4
email              : Tester@gmail.com        (คอลัมน์เป็น citext)
full_name          : Owner
is_active          : True
is_admin           : True
role               : admin
status             : approved
password_scheme    : bcrypt_sha256
failed_login_count : 2
locked_until       : None
last_login_at      : 2026-10-11 23:51:59+00  <- ล็อกอินด้วยรหัสผ่านสำเร็จครั้งสุดท้าย
email_verified_at  : 2026-09-05 15:49:16+00
supabase_user_id   : 8789928c-1955-46cd-ae03-fcd392629288   <- ย้ายมาจาก Supabase
created_at         : 2026-09-29 07:53:16+00
updated_at         : 2026-10-13 11:26:41+00  <- การบันทึกรหัสผิดของวันนี้
hash               : ยาว 60 ตัว ขึ้นต้น $2b$
เซสชันที่ยังใช้ได้  : 2 ใบ (ทั้งหมด 8 ใบ · ออกใบล่าสุด 2026-10-13 11:25:14+00)
```

**ไม่ได้แสดง hash และไม่ได้แสดงรหัสผ่าน** — รายงานแค่ความยาวกับตัวขึ้นต้น

---

## 3. ทำไมเบราว์เซอร์เดิมยังเข้า dashboard ได้

ไม่ขัดกันเลย เพราะเป็นสองกลไกที่แยกกัน

- `POST /auth/refresh` ต่ออายุด้วย **refresh token** ไม่ต้องใช้รหัสผ่าน
  และหมุนใบใหม่ทุกครั้ง ([auth.py](backend/app/api/routes/auth.py) `def refresh`)
- หลักฐาน: ใบล่าสุดใน `auth_sessions` ออกเมื่อ **13 ต.ค. 11:25:14**
  แต่ `last_login_at` ยังเป็น **11 ต.ค. 23:51** → **วันนี้ไม่มีการล็อกอินด้วยรหัสผ่านสำเร็จเลย**
  ใบของวันนี้มาจากการต่ออายุ ไม่ใช่การล็อกอิน

สรุป: เบราว์เซอร์นั้นถือใบต่ออายุที่ยังไม่หมดอายุ จึงใช้งานต่อได้เรื่อย ๆ
โดยไม่เคยต้องรู้รหัสผ่าน — ไม่ได้เป็นหลักฐานว่ารหัสผ่านยังถูก

---

## 4. ข้อแก้ความเข้าใจผิดสองข้อ

**4.1 `/admin/login` ไม่ได้ใช้ Supabase อีกแล้ว**

เว็บที่ deploy อยู่บนโดเมนคือ SPA ใน `/srv/web` ตรวจไฟล์ที่ build แล้วพบว่า

- มีสตริง `auth/login` → ยิงมาที่ backend ผ่าน `/api/auth/login`
- **ไม่มี** `supabase.co` และ **ไม่มี** `signInWithPassword` เลย

ฐานผู้ใช้ของ `/admin/login` กับของชุดประเมิน **เป็นที่เดียวกัน** คือ `public.users`
ใน PostgreSQL การตั้งรหัสใหม่ครั้งเดียวจึงแก้ได้ทั้งสองทาง

(โค้ดเก่าใน `ProjectPnru/src/lib/adminAuth.js` ที่ยังเรียก Supabase **ไม่ใช่ตัวที่ deploy อยู่**
อย่าใช้ไฟล์นั้นตัดสินพฤติกรรมของเว็บจริง)

**4.2 โค้ดใน branch `mko-phase1` ไม่ใช่โค้ดที่รันอยู่**

ฐาน production มีคอลัมน์ `role, status, password_scheme, failed_login_count,
locked_until, last_login_at, email_verified_at, supabase_user_id` ซึ่ง
`backend/app/models/user.py` ใน working tree นี้ **ไม่มี** และ `auth.py` ใน working tree
ก็ไม่มีระบบล็อกบัญชี/refresh/logout เลย

ของจริงที่รันคือ image `course-advisor-system-backend:2fdc6f2` ซึ่งเป็นโค้ด Phase 4
มีครบทั้ง `/auth/refresh`, `/auth/logout`, `/auth/password-reset/*`, การล็อกบัญชี
และการรองรับสอง scheme

**ตรวจพฤติกรรมของ production ต้องอ่านจากในคอนเทนเนอร์** เช่น

```bash
ssh -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec course-advisor-system-backend-1 sed -n '1,200p' /app/backend/app/api/routes/auth.py"
```

---

## 5. กฎการล็อกบัญชีที่ต้องระวังก่อนลองต่อ

จาก `app/services/auth_service.py` ในคอนเทนเนอร์

| ใส่รหัสผิดครบ | ผลลัพธ์ |
|---|---|
| 5 ครั้ง | ล็อก 15 นาที (ได้ **429** พร้อม `Retry-After`) |
| 10 ครั้ง | ล็อก 60 นาที |

ตอนนี้นับไว้ **2** → **เหลือลองได้อีก 3 ครั้งก่อนถูกล็อก**
อย่าเดารหัสเพิ่ม ให้ตั้งรหัสใหม่เลย (สคริปต์จะล้างตัวนับเป็น 0 ให้ด้วย)

---

## 6. ขั้นตั้งรหัสใหม่ — รันเมื่อคุณยืนยันแล้วเท่านั้น

สคริปต์จะแสดงข้อมูลบัญชีและรายการค่าที่จะเปลี่ยน แล้ว **ถามยืนยันด้วยการพิมพ์ `yes`
ก่อนเขียนฐานข้อมูล** กรอกรหัสสองครั้งแบบซ่อน ไม่พิมพ์รหัสหรือ hash ออกมา

| คอลัมน์ | เปลี่ยนเป็น | เหตุผล |
|---|---|---|
| `password_hash` | รหัสใหม่ผ่าน `hash_password()` ของระบบ | ตามที่สั่งว่าให้ใช้วิธี hash ตามโค้ดปัจจุบัน |
| `password_scheme` | `bcrypt_sha256` | hash ใหม่สร้างด้วยวิธีนี้ ต้องระบุให้ตรง |
| `failed_login_count` | `0` | เป็นผลพวงของรหัสเดิมที่เลิกใช้แล้ว |
| `locked_until` | `NULL` | เหตุผลเดียวกัน |
| `role`, `status`, `is_active`, `is_admin` | **ไม่แตะ** | ตามที่สั่ง |
| `auth_sessions` | **ไม่เพิกถอน** (ใส่ `--revoke-sessions` ถ้าต้องการ) | ค่าเริ่มต้นคือไม่เตะเบราว์เซอร์ที่กำลังใช้งานออก |

**6.1 ส่งสคริปต์**

```bash
scp -i "$HOME\.ssh\oci.key" "D:\workspace\course-advisor-system\tools\account\reset_password.py" ubuntu@161.118.237.37:/tmp/reset_password.py
```

**6.2 ตั้งรหัสใหม่** (ต้องมี `-t` ของ ssh และ `-it` ของ docker ไม่งั้นช่องกรอกแบบซ่อนใช้ไม่ได้)

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker cp /tmp/reset_password.py course-advisor-system-backend-1:/tmp/reset_password.py && docker exec -it -w /app/backend -e PYTHONPATH=/app/backend course-advisor-system-backend-1 python /tmp/reset_password.py Tester@gmail.com"
```

**6.3 ทดสอบล็อกอิน** (รับรหัสแบบซ่อน รายงานแค่สถานะ HTTP)

```bash
scp -i "$HOME\.ssh\oci.key" "D:\workspace\course-advisor-system\tools\account\login_probe.py" ubuntu@161.118.237.37:/tmp/login_probe.py
```

```bash
ssh -t -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker cp /tmp/login_probe.py course-advisor-system-backend-1:/tmp/login_probe.py && docker exec -it -w /app/backend -e PYTHONPATH=/app/backend course-advisor-system-backend-1 python /tmp/login_probe.py Tester@gmail.com"
```

**6.4 เก็บไฟล์ออกหลังเสร็จ**

```bash
ssh -i "$HOME\.ssh\oci.key" ubuntu@161.118.237.37 "docker exec course-advisor-system-backend-1 rm -f /tmp/check_account.py /tmp/reset_password.py /tmp/login_probe.py; rm -f /tmp/check_account.py /tmp/reset_password.py /tmp/login_probe.py"
```

---

## 7. ทางเลือก: ชุดประเมิน 3 ข้อรันได้โดยไม่ต้องล็อกอินเลย

`POST /chat-web` ไม่ต้องยืนยันตัวตน มีแค่ตัวจำกัดอัตราคำขอ และเป็นเส้นทางเดียวกับที่
หน้าเว็บจริงใช้ (Caddy: `handle /api/chat { rewrite * /chat-web }`)

| | `/chat` (ต้องล็อกอิน) | `/chat-web` (ไม่ต้อง) |
|---|---|---|
| พฤติกรรมการตอบ | วัดได้ | วัดได้ |
| ความถูกต้องของเนื้อหา | วัดได้ | วัดได้ |
| เอกสาร/เลขหน้า | วัดได้ | **วัดไม่ได้** — ส่งกลับแต่ข้อความ ตัด citations ทิ้ง |
| ตรงกับที่ผู้ใช้จริงเจอ | ไม่ตรง | ตรง |

ตอนนี้ `eval_gold.json` ยัง `verified_source: false` ทั้งสามข้อ (รอ `course_id`)
หมวดเอกสาร/เลขหน้าจึงยังไม่ให้คะแนนอยู่แล้ว

**แต่** ถ้าตั้งรหัสใหม่สำเร็จ ให้ใช้ `/chat` ตามแผนเดิมดีกว่า เพราะได้ `status`,
`top_score` และ `citations` มาด้วย ซึ่ง `chat_eval.py` ต้องใช้ — ตอนนี้มันอ่านได้
เฉพาะ JSON ของ `/chat` ยังไม่มีโหมดอ่านข้อความสตรีมของ `/chat-web`

---

## 8. สิ่งที่ยังไม่ได้ทำ

- **ยังไม่ได้ตั้งรหัสผ่าน ยังไม่ได้แก้ฐานข้อมูลใด ๆ** ทุกคำสั่งที่รันไปเป็นการอ่าน
- ยังไม่ได้รันชุดประเมิน 3 ข้อ
- ยังไม่ได้ดึง `course_id` ของ `ma69.pdf` / `cs61.pdf` / `cs66.pdf` มาเติม gold
  จึงยังเปลี่ยน `verified_source` เป็น `true` ไม่ได้
- ยังไม่ได้แตะ cron เก่า ไม่ได้หยุด webapi ไม่ได้เปลี่ยน Caddy ไม่ได้ลบ Supabase
- `chat_eval.py` ในเครื่องยังไม่ได้ตรวจกับ API รุ่นที่รันจริง — รอบนี้พบว่า
  `/auth/refresh` และ `/auth/logout` **มีอยู่จริงใน production** (ต่างจากโค้ดใน
  working tree) จึงควรทดสอบเส้นทางเหล่านั้นอีกรอบก่อนรันชุดเต็ม
