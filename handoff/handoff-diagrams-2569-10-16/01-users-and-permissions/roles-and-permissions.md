# ผู้ใช้ สิทธิ์ และหน้าที่ของแต่ละบทบาท (สำหรับทำ Use Case Diagram)

เขียนจากโค้ดในอิมเมจที่ deploy จริง `course-advisor-system-backend:qafix-2569-10-16`
(`sha256:62ff8b1c…`) และจากไฟล์หน้าเว็บที่วางอยู่บนเซิร์ฟเวอร์จริง
ไฟล์ต้นทางอยู่ในโฟลเดอร์ `code/` ข้าง ๆ ไฟล์นี้

> **กฎการอ่านเอกสารนี้** ทุกข้อที่เขียนไว้มีเลขบรรทัดกำกับให้เปิดดูได้
> ส่วนที่ไม่มีเลขบรรทัด อยู่ในหัวข้อ 6 "ยังยืนยันไม่ได้" ห้ามนำไปวาดเป็นของจริง

---

## 1. บทบาททั้งหมดที่ระบบมี

ฐานข้อมูลบังคับค่าไว้แค่สามบทบาทและสามสถานะ (`03-database/schema-only.sql` บรรทัด 1101–1102)

| คอลัมน์ | ค่าที่ยอมรับ | ค่าเริ่มต้นเมื่อสมัครใหม่ |
|---|---|---|
| `role` | `admin` · `editor` · `user` | `user` |
| `status` | `pending` · `approved` · `rejected` | `pending` |

**สิทธิ์เกิดจาก role คู่กับ status เสมอ ไม่ใช่ role เดี่ยว ๆ** — `code/auth_service.py` บรรทัด 59–81

| ฟังก์ชันตัดสินสิทธิ์ | เงื่อนไข | ใช้ที่ |
|---|---|---|
| `can_access_admin(role,status)` | `role` เป็น admin หรือ editor **และ** `status = approved` | `code/deps.py:64` (`require_staff`) |
| `can_edit(role,status)` | เหมือน `can_access_admin` ทุกประการ | `code/auth_service.py:69` |
| `can_delete(role,status)` | `role = admin` **และ** `status = approved` | `code/deps.py:71` (`require_admin_role`) |

ดังนั้นในไดอะแกรมมี **4 actor** ที่ต่างกันจริง

1. **ผู้เยี่ยมชม (ไม่มีบัญชี)** — ใช้ได้ทุกอย่างที่เป็นการอ่านและการถาม AI
2. **ผู้ใช้ที่สมัครแล้ว** (`role=user`) — เพิ่มได้แค่การจัดการบัญชีและโปรไฟล์ของตัวเอง
3. **ผู้ดูแลเนื้อหา** (`role=editor`, `status=approved`) — เพิ่ม/แก้เนื้อหาได้ **แต่ลบไม่ได้**
4. **ผู้ดูแลระบบ** (`role=admin`, `status=approved`) — ลบได้ และจัดการบัญชีผู้อื่นได้

> ผู้ที่สมัครแล้วแต่ `status=pending` หรือ `rejected` ถึงจะตั้ง role เป็น editor ก็ยังเข้าส่วนผู้ดูแลไม่ได้

**สถานะจริงบนฐานข้อมูล production วันที่ 16 ต.ค. 2569** (นับจำนวนเท่านั้น ไม่มีข้อมูลผู้ใช้)
`admin/approved` 1 บัญชี · `user/approved` 204 บัญชี · `user/pending` 1 บัญชี
→ **ยังไม่มีบัญชี `editor` จริงในระบบ** บทบาท editor มีอยู่ในโค้ดและฐานข้อมูลแต่ยังไม่ถูกใช้

---

## 2. สิ่งที่ "ผู้เยี่ยมชมที่ไม่มีบัญชี" ทำได้

ทั้งหมดนี้ไม่มีด่านตรวจตัวตนเลย มีแต่ตัวจำกัดความถี่ต่อ IP

| ความสามารถ | เส้นทางที่หน้าเว็บเรียก | ไฟล์ที่ทำงาน | ด่าน |
|---|---|---|---|
| ดูรายการสาขาทั้งหมด | `GET /api/site/courses` | `code/site.py:53` | ไม่มี |
| ดูรายละเอียดสาขา | `GET /api/site/courses/{id}` | `code/site.py:74` | ไม่มี |
| ดูข่าวของคณะ | `GET /api/site/news` · `/api/site/external-news` | `code/site.py:108,143` | ไม่มี |
| **ถาม AI ในหน้าแชต** | `POST /api/chat` → `/chat-web` | `04-ai-chat-flow/code/route_web_compat.py:172` | `web_rate_limiter` |
| **เปรียบเทียบสองสาขา** | `POST /api/compare-courses` | `route_web_compat.py:347` | `web_rate_limiter` |
| **ให้ระบบแนะนำสาขา** | `POST /api/recommend-major` | `route_web_compat.py:398` | `web_rate_limiter` |
| ดูข้อมูลสรุปของหลักสูตร | `GET /api/course-facts?title=…` | `route_web_compat.py:260` | ไม่มี |
| ดูรายการอาชีพ | `GET /api/career-lists` | `route_web_compat.py:279` | ไม่มี |

`web_rate_limiter` คือเพดาน **20 คำขอ/นาที และ 200 คำขอ/ชั่วโมง ต่อหนึ่ง IP**
(`code/deps.py:141`) เกินแล้วได้ HTTP 429 พร้อมข้อความไทย (`code/deps.py:169`)

---

## 3. สิ่งที่ "ผู้ใช้ที่สมัครแล้ว" ทำได้เพิ่ม

| ความสามารถ | เส้นทาง | ไฟล์ | ด่าน |
|---|---|---|---|
| สมัครบัญชี | `POST /api/auth/register` | `code/auth.py:103` | `login_rate_limiter` |
| เข้าสู่ระบบ | `POST /api/auth/login` | `code/auth.py:131` | `login_rate_limiter` |
| ต่ออายุ token | `POST /api/auth/refresh` | `code/auth.py:173` | ตรวจ refresh token |
| ออกจากระบบ (เครื่องนี้ / ทุกเครื่อง) | `POST /api/auth/logout` · `/logout-all` | `code/auth.py:194,206` | — / `get_current_user` |
| ดูข้อมูลบัญชีตัวเอง | `GET /api/auth/me` · `GET /users/me` | `code/auth.py:212` · `code/users.py:18` | `get_current_user` |
| แก้โปรไฟล์ตัวเอง | `PUT /api/auth/me` · `PUT /users/me/profile` | `code/auth.py:321` · `code/users.py:23` | `get_current_user` |
| เปลี่ยนรหัสผ่าน | `POST /api/auth/password/change` | `code/auth.py:336` | `get_current_user` |
| ขอลิงก์ตั้งรหัสใหม่ | `POST /api/auth/password-reset/request` | `code/auth.py:217` | `login_rate_limiter` |
| ตั้งรหัสใหม่ด้วยลิงก์ | `POST /api/auth/password-reset/confirm` | `code/auth.py:242` | ตรวจ token ในคำขอ |
| ยืนยันอีเมล | `POST /api/auth/email/verify` | `code/auth.py:267` | ตรวจ token ในคำขอ |
| บันทึกเงื่อนไขที่ต้องการ | `POST/GET /users/me/requirements` | `code/users.py:52,65` | `get_current_user` |
| ถาม AI แบบมีประวัติเก็บไว้ | `POST /chat` · `/chat/stream` · `GET /chat/sessions` | `04-ai-chat-flow/code/route_chat.py:51,67,108` | `get_current_user` + `rate_limiter` |

**ข้อควรระวังสำหรับไดอะแกรม** หน้าเว็บที่ deploy อยู่ **ไม่ได้เรียก `/chat` ที่เก็บประวัติ**
มันเรียก `/api/chat` ซึ่ง Caddy ส่งไปที่ `/chat-web` ซึ่งไม่ต้องล็อกอินและไม่ผูกกับบัญชี
(`02-architecture/Caddyfile` บรรทัด 20–23)
เส้นทาง `/chat` จึงเป็นของชุดประเมินและนักพัฒนา ไม่ใช่เส้นทางที่ผู้ใช้เว็บใช้

การล็อกบัญชีเมื่อใส่รหัสผิด — ผิด 5 ครั้งล็อก 15 นาที · ผิด 10 ครั้งล็อก 60 นาที
(`code/auth_service.py:28–31`) และจำกัดการลองเข้าสู่ระบบ **10 ครั้ง/นาที, 60 ครั้ง/ชั่วโมง ต่อ IP**
(`code/deps.py:80`)

---

## 4. สิ่งที่ "ผู้ดูแลเนื้อหา (editor)" และ "ผู้ดูแลระบบ (admin)" ทำได้

ทุกเส้นทางอยู่ใต้ `/site-admin` (`code/site_admin.py:37`) หน้าเว็บเรียกผ่าน `/api/site-admin/…`

| ความสามารถ | เส้นทาง | editor | admin | บรรทัด |
|---|---|---|---|---|
| ดูรายการสาขา (รวมร่าง) | `GET /site-admin/courses` | ได้ | ได้ | 77 |
| ดูสาขารายตัว | `GET /site-admin/courses/{id}` | ได้ | ได้ | 83 |
| เพิ่มสาขา | `POST /site-admin/courses` | ได้ | ได้ | 90 |
| แก้สาขา | `PUT /site-admin/courses/{id}` | ได้ | ได้ | 106 |
| **ลบสาขา** | `DELETE /site-admin/courses/{id}` | **ไม่ได้** | ได้ | 126 |
| ดู/เพิ่ม/แก้ข่าว | `GET/POST/PUT /site-admin/news[/{id}]` | ได้ | ได้ | 163–192 |
| **ลบข่าว** | `DELETE /site-admin/news/{id}` | **ไม่ได้** | ได้ | 208 |
| ดู/เพิ่ม/แก้คลังความรู้ | `GET/POST/PUT /site-admin/knowledge[/{id}]` | ได้ | ได้ | 227–255 |
| **ลบคลังความรู้** | `DELETE /site-admin/knowledge/{id}` | **ไม่ได้** | ได้ | 271 |
| ดู/ตั้งค่าโมเดล AI | `GET/PUT /site-admin/ai-settings` | ได้ | ได้ | 283, 291 |
| สั่งดึงข่าวจากเว็บคณะ | `POST /site-admin/sync-news` | ได้ | ได้ | 382 |
| **ดูรายชื่อผู้ใช้ทั้งระบบ** | `GET /site-admin/users` | **ไม่ได้** | ได้ | 317 |
| **เปลี่ยน role ของผู้อื่น** | `PUT /site-admin/users/{id}/role` | **ไม่ได้** | ได้ | 326 |
| **อนุมัติ/ปฏิเสธบัญชีผู้อื่น** | `PUT /site-admin/users/{id}/status` | **ไม่ได้** | ได้ | 340 |
| **ออกลิงก์ตั้งรหัสใหม่ให้ผู้อื่น** | `POST /api/auth/admin/reset-link` | **ไม่ได้** | ได้ | `code/auth.py:286` |
| อัปโหลดรูป/ไฟล์ของเนื้อหา | `POST /api/uploads/{category}` | ได้ | ได้ | `code/uploads.py:51` |

สรุปเป็นประโยคเดียวสำหรับวาดไดอะแกรม
**editor = อ่านและเขียนเนื้อหาได้ · admin = ทุกอย่างของ editor + ลบ + จัดการบัญชีผู้อื่น**

ข้อความในโค้ดย้ำไว้ว่าหน้าเว็บซ่อนปุ่มลบจาก editor ก็จริง
แต่ **การซ่อนปุ่มไม่ใช่ด่าน** ด่านจริงอยู่ที่ `require_admin_role` ฝั่ง backend
(`code/site_admin.py` บรรทัด 17 และ `code/deps.py:69`)

เส้นทางผู้ดูแลเห็นข้อมูลที่ยังเป็นร่างด้วย ส่วนเส้นทางสาธารณะ (`code/site.py`)
กรองเฉพาะที่เผยแพร่แล้วเสมอ จึงแยกไว้คนละไฟล์ (`code/site_admin.py` บรรทัด 19–23)

---

## 5. ด่านตรวจตัวตนมีสองระบบที่แยกกันอยู่จริง

เรื่องนี้ต้องวาดให้ถูก เพราะง่ายที่จะเข้าใจผิดว่ามีระบบเดียว

| ระบบ | ใช้กับเส้นทาง | วิธีตรวจ | ไฟล์ |
|---|---|---|---|
| **JWT ของเราเอง** | `/auth/*` `/users/*` `/site-admin/*` `/chat*` `/uploads/*` | ถอด JWT ตรวจลายเซ็นและวันหมดอายุ แล้วอ่านแถวจาก `public.users` | `code/deps.py:29–48` |
| **Supabase** | `/api/admin/*` ของบริการ `webapi` เท่านั้น | ถาม Supabase ด้วย `auth.getUser(token)` ทุกครั้ง ไม่ถอด JWT เอง | `02-architecture/webapi/auth.mjs:15–18` |

บริการ `webapi` รับผิดชอบ **5 เส้นทางเท่านั้น** (`02-architecture/webapi/server.mjs:48–54`)

| เส้นทาง | ระดับสิทธิ์ที่ประกาศไว้ |
|---|---|
| `/api/sci-connect-news` | `PUBLIC` |
| `/api/sci-connect-news-detail` | `PUBLIC` |
| `/api/admin/extract-file` | `EDITOR` (= admin หรือ editor ที่ approved) |
| `/api/admin/ingest` | `EDITOR` |
| `/api/admin/sync-sci-news` | `EDITOR` |

**แต่หน้าเว็บที่ deploy อยู่ไม่ได้เรียกเส้นทางเหล่านี้เลย**
ยืนยันด้วยการค้นในไฟล์ที่เสิร์ฟจริง `/srv/web/assets/index-VoqZ65Zz.js`
พบ `/api/site-admin/` 4 ครั้ง · `/api/chat` 1 ครั้ง · `/api/auth/` 2 ครั้ง · `/api/uploads/` 2 ครั้ง
แต่พบ `/api/admin/` **0 ครั้ง** และ `/api/sci-connect-news` **0 ครั้ง**

→ ในไดอะแกรม `webapi` ยังเป็นบริการที่ทำงานอยู่และ Caddy ยังส่งคำขอไปให้
แต่ยังไม่มีหน้าจอใดในรุ่นที่ deploy เรียกใช้ ควรวาดเป็นบริการที่มีอยู่ และกำกับว่า
"หน้าเว็บรุ่นนี้ไม่เรียก"

---

## 6. ยังยืนยันไม่ได้ในรอบนี้ — ห้ามวาดเป็นของจริง

| เรื่อง | ทำไมยังไม่ยืนยัน | ถ้าต้องใช้ ให้ทำอะไร |
|---|---|---|
| หน้าจอผู้ดูแลมีเมนูอะไรจริงบ้าง | มีซอร์สที่ `05-frontend/src/pages/Admin/*` แต่ยังไม่ได้เปิดดูทุกหน้าจอด้วยบัญชี admin | เข้าหน้าเว็บจริงด้วยบัญชี admin แล้วบันทึกภาพหน้าจอ |
| เส้นทาง `/documents/{id}/pdf` มีด่านอะไร | ไม่ได้รวม `routes/documents.py` มาในชุดนี้ | ขอไฟล์ `backend/app/api/routes/documents.py` เพิ่ม |
| `/chat/sessions` เก็บประวัติแชตอย่างไร | ตารางมีใน schema แต่ยังไม่ได้ไล่โค้ดการเขียน และ **ไม่ได้ส่งข้อมูลแชตมาด้วยโดยเจตนา** | อ่าน `03-database/models/chat.py` ประกอบ |
| Edge Function ของ Supabase ที่ `sync-sci-news` เรียกต่อ | อยู่นอกเครื่องนี้ ไม่มีซอร์สในระบบที่ deploy | ถามเจ้าของงานเดิม |
| บทบาท `editor` ใช้งานจริงแล้วหรือยัง | ฐานข้อมูลยังไม่มีบัญชี editor (นับเมื่อ 16 ต.ค. 2569) | ถือว่า "มีในระบบ แต่ยังไม่มีผู้ใช้" |
