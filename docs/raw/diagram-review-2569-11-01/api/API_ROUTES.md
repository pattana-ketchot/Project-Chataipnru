# เส้นทาง API ของ backend และด่านสิทธิ์

สกัดจาก `backend/app/api/routes/*.py` — นับด่านสิทธิ์ทั้งที่ประกาศระดับ `APIRouter(...)`
ระดับ decorator และในพารามิเตอร์ของฟังก์ชัน

นิยามของ `require_staff` / `require_admin_role` / `get_current_user` อยู่ใน `permissions/deps.py`

| Method | Path | ไฟล์ | ฟังก์ชัน | ด่านสิทธิ์ |
|---|---|---|---|---|
| POST | `/auth/register` | `auth.py` | `register` | `rate_limiter` · `login_rate_limiter` |
| POST | `/auth/login` | `auth.py` | `login` | `rate_limiter` · `login_rate_limiter` |
| POST | `/auth/refresh` | `auth.py` | `refresh` | **ไม่มี** |
| POST | `/auth/logout` | `auth.py` | `logout` | **ไม่มี** |
| POST | `/auth/logout-all` | `auth.py` | `logout_all` | `get_current_user` |
| GET | `/auth/me` | `auth.py` | `me` | `get_current_user` |
| POST | `/auth/password-reset/request` | `auth.py` | `password_reset_request` | `rate_limiter` · `login_rate_limiter` |
| POST | `/auth/password-reset/confirm` | `auth.py` | `password_reset_confirm` | **ไม่มี** |
| POST | `/auth/email/verify` | `auth.py` | `email_verify` | **ไม่มี** |
| POST | `/auth/admin/reset-link` | `auth.py` | `admin_reset_link` | `require_admin_role` · `require_admin` |
| PUT | `/auth/me` | `auth.py` | `update_me` | `get_current_user` |
| POST | `/auth/password/change` | `auth.py` | `change_password` | `get_current_user` |
| POST | `/chat` | `chat.py` | `chat` | `get_current_user` · `rate_limiter` |
| POST | `/chat/stream` | `chat.py` | `chat_stream` | `get_current_user` · `rate_limiter` |
| GET | `/chat/sessions` | `chat.py` | `list_chat_sessions` | `get_current_user` |
| GET | `/chat/sessions/{session_id}` | `chat.py` | `get_chat_session` | `get_current_user` |
| POST | `/compare` | `compare.py` | `compare` | `get_current_user` · `rate_limiter` |
| GET | `/courses` | `courses.py` | `list_courses` | **ไม่มี** |
| GET | `/courses/{course_id}` | `courses.py` | `get_course` | **ไม่มี** |
| GET | `/crawl-review/pending` | `crawl_review.py` | `pending` | `require_admin` |
| GET | `/crawl-review/{crawl_source_id}` | `crawl_review.py` | `detail` | `require_admin` |
| GET | `/crawl-review/{crawl_source_id}/pdf` | `crawl_review.py` | `staged_pdf` | `require_admin` |
| POST | `/crawl-review/{crawl_source_id}/approve` | `crawl_review.py` | `approve` | `require_admin` |
| POST | `/crawl-review/{crawl_source_id}/ignore` | `crawl_review.py` | `ignore` | `require_admin` |
| POST | `/crawl-review/{crawl_source_id}/undo` | `crawl_review.py` | `undo` | `require_admin` |
| GET | `/documents/{document_id}/pdf` | `documents.py` | `document_pdf` | `rate_limiter` |
| POST | `/extract-file` | `extract.py` | `extract_file` | `require_staff` |
| POST | `/match` | `match.py` | `match` | `get_current_user` · `rate_limiter` |
| POST | `/recommend` | `recommend.py` | `recommend` | `get_current_user` · `rate_limiter` |
| POST | `/search` | `search.py` | `search_courses` | `get_current_user` · `rate_limiter` |
| GET | `/site/courses` | `site.py` | `list_courses` | **ไม่มี** |
| GET | `/site/courses/{course_id}` | `site.py` | `get_course` | **ไม่มี** |
| GET | `/site/news` | `site.py` | `list_news` | **ไม่มี** |
| GET | `/site/external-news` | `site.py` | `list_external_news` | **ไม่มี** |
| GET | `/site/external-news/{slug}` | `site.py` | `get_external_news` | **ไม่มี** |
| GET | `/site-admin/courses` | `site_admin.py` | `list_courses` | `require_staff` |
| GET | `/site-admin/courses/{item_id}` | `site_admin.py` | `get_course` | `require_staff` |
| POST | `/site-admin/courses` | `site_admin.py` | `create_course` | `require_staff` |
| PUT | `/site-admin/courses/{item_id}` | `site_admin.py` | `update_course` | `require_staff` |
| DELETE | `/site-admin/courses/{item_id}` | `site_admin.py` | `delete_course` | `require_admin_role` · `require_admin` |
| GET | `/site-admin/news` | `site_admin.py` | `list_news` | `require_staff` |
| GET | `/site-admin/news/{item_id}` | `site_admin.py` | `get_news` | `require_staff` |
| POST | `/site-admin/news` | `site_admin.py` | `create_news` | `require_staff` |
| PUT | `/site-admin/news/{item_id}` | `site_admin.py` | `update_news` | `require_staff` |
| DELETE | `/site-admin/news/{item_id}` | `site_admin.py` | `delete_news` | `require_admin_role` · `require_admin` |
| GET | `/site-admin/knowledge` | `site_admin.py` | `list_knowledge` | `require_staff` |
| GET | `/site-admin/knowledge/{item_id}` | `site_admin.py` | `get_knowledge` | `require_staff` |
| POST | `/site-admin/knowledge` | `site_admin.py` | `create_knowledge` | `require_staff` |
| PUT | `/site-admin/knowledge/{item_id}` | `site_admin.py` | `update_knowledge` | `require_staff` |
| DELETE | `/site-admin/knowledge/{item_id}` | `site_admin.py` | `delete_knowledge` | `require_admin_role` · `require_admin` |
| GET | `/site-admin/ai-settings` | `site_admin.py` | `get_ai_settings` | `require_staff` |
| PUT | `/site-admin/ai-settings` | `site_admin.py` | `update_ai_settings` | `require_staff` |
| POST | `/site-admin/ai-settings/check` | `site_admin.py` | `check_ai_settings` | `require_staff` |
| GET | `/site-admin/users` | `site_admin.py` | `list_users` | `require_admin_role` · `require_admin` |
| PUT | `/site-admin/users/{user_id}/role` | `site_admin.py` | `set_role` | `require_admin_role` · `require_admin` |
| PUT | `/site-admin/users/{user_id}/status` | `site_admin.py` | `set_status` | `require_admin_role` · `require_admin` |
| POST | `/site-admin/sync-news` | `site_admin.py` | `sync_news` | `require_staff` |
| POST | `/uploads/{category}` | `uploads.py` | `upload` | `require_staff` |
| GET | `/uploads/{relative_path:path}` | `uploads.py` | `download` | **ไม่มี** |
| GET | `/users/me` | `users.py` | `get_me` | `get_current_user` |
| PUT | `/users/me/profile` | `users.py` | `upsert_my_profile` | `get_current_user` |
| GET | `/users/me/profile` | `users.py` | `get_my_profile` | `get_current_user` |
| POST | `/users/me/requirements` | `users.py` | `add_requirement` | `get_current_user` |
| GET | `/users/me/requirements` | `users.py` | `list_requirements` | `get_current_user` |
| GET | `/ai-options` | `web_compat.py` | `ai_options` | **ไม่มี** |
| POST | `/chat-web` | `web_compat.py` | `chat_web` | `rate_limiter` |
| GET | `/course-facts` | `web_compat.py` | `course_facts_web` | **ไม่มี** |
| GET | `/career-lists` | `web_compat.py` | `career_lists_web` | **ไม่มี** |
| POST | `/compare-courses` | `web_compat.py` | `compare_courses_web` | `rate_limiter` |
| POST | `/recommend-major` | `web_compat.py` | `recommend_major_web` | `rate_limiter` |

รวม **70 เส้นทาง** · ไม่มีด่านสิทธิ์ **15 เส้นทาง**

> เส้นทางที่เปิดออกอินเทอร์เน็ตจริงต้องอ่านคู่กับ `config/Caddyfile`
> เพราะ caddy เป็นตัวตัดสินว่าเส้นทางไหนถูกส่งไป backend หรือ webapi
> เส้นทางที่ caddy ไม่ได้ proxy ไว้ จะเรียกจากภายนอกไม่ได้แม้จะไม่มีด่านสิทธิ์
