# หน้าเว็บ เส้นทาง และ API ที่แต่ละหน้าเรียก

## 0. ยืนยันว่าเป็นซอร์สของรุ่นที่ deploy จริง

ซอร์สในโฟลเดอร์นี้คัดลอกมาจาก `D:\workspace\LastProject` ซึ่งเป็นโปรเจกต์ที่ build
ไฟล์ที่เสิร์ฟอยู่บนเซิร์ฟเวอร์จริง ยืนยันสองชั้น

1. ไฟล์ที่ build ไว้ในเครื่อง (`dist/`) มี md5 **ตรงกับไฟล์ที่เสิร์ฟอยู่จริงทุกไฟล์**
   `index.html` = `582568556923908ffb3d6244b396874e` ·
   `assets/index-VoqZ65Zz.js` = `4962dd74ac5ed556ba694c998a20a7d4` ·
   `assets/index-CmT3E8tu.css` = `e5a22d4a3373fd061a06431e1b9b661c`
2. **ไม่มีไฟล์ซอร์สใดมีเวลาแก้ไขใหม่กว่าไฟล์ที่ build** (ตรวจด้วย `find -newer`)
   แปลว่าซอร์สชุดนี้ยังไม่ได้ถูกแก้หลังจาก build ที่ขึ้นเว็บไป

> ไฟล์ `.env`, `.env.local`, `.env.example` ของโปรเจกต์หน้าเว็บ **ไม่ได้รวมมาโดยเจตนา**
> และตรวจแล้วว่าซอร์สไม่ได้อ่าน `import.meta.env` เลย จึงไม่มีค่าตั้งใดฝังอยู่ในไฟล์เหล่านี้

---

## 1. เทคโนโลยี

React + Vite + Tailwind CSS · เส้นทางจัดการด้วย `react-router-dom` ในเบราว์เซอร์
(ดู `package.json` และ `vite.config.js`)
ผลลัพธ์คือ **ไฟล์นิ่งสามไฟล์** ไม่ใช่เซิร์ฟเวอร์ — Caddy เสิร์ฟตรงจากโฟลเดอร์

---

## 2. เส้นทางทั้งหมดในหน้าเว็บ (`src/App.jsx`)

### เส้นทางสาธารณะ — มี Header/Footer ครอบ

| เส้นทาง | ไฟล์หน้า | API ที่เรียก |
|---|---|---|
| `/` | `pages/Home.jsx` | **ไม่เรียกเอง** — คอมโพเนนต์ลูกเรียก: `CourseCarousel.jsx` และ `HomeQuickLinks.jsx` → `/api/site/courses` · `SciConnectNews.jsx` → `/api/site/external-news` |
| `/find-major` → `/step2` → `/step3` → `/step4` | `pages/FindMajor.jsx`, `FindMajorStep2–4.jsx` | ไม่เรียก (เก็บคำตอบไว้ในเบราว์เซอร์) |
| `/find-major/result` | `pages/FindMajorResult.jsx` | `POST /api/recommend-major` · `/api/site/courses` |
| `/courses` | `pages/AllCourses.jsx` | `/api/site/courses` (ผ่าน `fetchSiteCourses`) |
| `/courses/:id` | `pages/CourseDetail.jsx` | `/api/site/courses/{id}` (ผ่าน `fetchSiteCourse`) และ `/api/course-facts?title=…` (บรรทัด 106) |
| `/compare` | `pages/CompareCourses.jsx` | `/api/site/courses` |
| `/compare/result` | `pages/CompareResult.jsx` | `POST /api/compare-courses` · `/api/site/courses` |
| `/careers` | `pages/Careers.jsx` | `/api/career-lists` (บรรทัด 27) · `/api/site/courses` · ลิงก์เปิดไฟล์ `/api/documents/{id}/pdf#page=…` (บรรทัด 143) |
| **`/chat`** | **`pages/ChatAdvisor.jsx`** | **`POST /api/chat`** (สตรีม) |
| `/sci-connect`, `/sci-connect/:slug` | `pages/SciConnectAll.jsx`, `SciConnectDetail.jsx` | `/api/site/external-news` |

### เส้นทางของผู้ดูแล — ไม่มี Header/Footer

| เส้นทาง | ไฟล์หน้า | ต้องล็อกอิน |
|---|---|---|
| `/admin/login` | `pages/Admin/Login.jsx` | ไม่ |
| `/admin/register` | `pages/Admin/Register.jsx` | ไม่ |
| `/admin/reset-password` | `pages/Admin/ResetPassword.jsx` | ไม่ |
| `/admin/dashboard` | `pages/Admin/Dashboard.jsx` | **ใช่** |
| `/admin/profile` | `pages/Admin/Profile.jsx` | **ใช่** |
| `/admin/users` | `pages/Admin/UserManagement.jsx` | **ใช่** |
| `/admin/ai-settings` | `pages/Admin/AiSettings.jsx` | **ใช่** |
| `/admin/settings` | `pages/Admin/Settings.jsx` | **ใช่** |
| `/admin/logs` | `pages/Admin/Logs.jsx` | **ใช่** |
| `/admin/courses/create`, `/admin/courses/edit/:id` | `pages/Admin/CourseForm.jsx` | **ใช่** |
| `/admin/news/create`, `/admin/news/edit/:id` | `pages/Admin/NewsForm.jsx` | **ใช่** |
| `/admin/knowledge`, `/knowledge/create`, `/knowledge/edit/:id` | `pages/Admin/KnowledgeBase.jsx`, `KnowledgeForm.jsx` | **ใช่** |

เส้นทางที่ต้องล็อกอินถูกครอบด้วย `components/admin/auth/ProtectedAdminRoute.jsx`

> **การ์ดฝั่งเบราว์เซอร์ไม่ใช่ด่านความปลอดภัย** ด่านจริงอยู่ที่ backend
> (`01-users-and-permissions/roles-and-permissions.md` หัวข้อ 4)
> ในไดอะแกรมควรแสดงว่าการตรวจสิทธิ์เกิดสองที่ และที่ตัดสินคือฝั่งเซิร์ฟเวอร์

---

## 3. ไฟล์ที่เป็นตัวกลางคุยกับ API

| ไฟล์ | หน้าที่ |
|---|---|
| `src/lib/apiAuth.js` | เข้าสู่ระบบ เก็บ token ต่ออายุ และแจ้งทุกหน้าเมื่อสถานะเปลี่ยน |
| `src/lib/adminAuth.js` | ตรวจว่า role/status ของผู้ที่ล็อกอินเข้าส่วนผู้ดูแลได้ไหม |
| `src/lib/siteCourses.js` | **ที่เดียวที่หน้าเว็บดึงข้อมูลหลักสูตร** |
| `src/lib/courseStorage.js` | อัปโหลดรูปคณาจารย์และโลโก้หลักสูตร |
| `src/lib/knowledgeStorage.js` | อัปโหลดไฟล์แนบของคลังความรู้ |
| `src/lib/findMajorAnswers.js` | เก็บคำตอบของแบบสอบถามค้นหาสาขา |
| `src/data/programmeLinks.js` | ตารางเชื่อมชื่อหลักสูตรในฐานข้อมูลกับสาขาบนหน้าเว็บ และลิงก์เว็บสาขา |
| `src/hooks/useAdminAuth.js` | hook ที่หน้าผู้ดูแลใช้อ่านสถานะการล็อกอิน |

**`src/data/programmeLinks.js` มีความหมายต่อ ER Diagram** — มันคือการจับคู่
"ชื่อหลักสูตรในฐานข้อมูล" กับ "สาขาบนหน้าเว็บ" **ที่เขียนไว้ในโค้ดหน้าเว็บ**
เพราะฐานข้อมูลไม่มี foreign key ระหว่างสองฝั่งนี้
(ดู `03-database/tables-and-relations.md` หัวข้อ 4)

---

## 4. ยังยืนยันไม่ได้ในรอบนี้

| เรื่อง | สถานะ |
|---|---|
| หน้า `/admin/logs` และ `/admin/settings` แสดงอะไรจริง | **ยังไม่ได้เปิดดู** — มีไฟล์อยู่ แต่ไม่ได้ทดลองใช้ด้วยบัญชี admin |
| คีย์ทั้งหมดในคอลัมน์ `detail` ที่ `CourseDetail.jsx` อ่าน | **ยังไม่ได้ทำรายการครบ** |
| หน้าใดใช้ `localStorage` เก็บอะไรบ้าง | ไม่ได้ไล่ครบในรอบนี้ |
