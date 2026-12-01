# ซ้อนเฉพาะไฟล์ของ release นี้ทับอิมเมจที่ production ใช้อยู่
#
# ฐานคืออิมเมจของ 30 พ.ย. (ที่มาของคำตอบท้ายสตรีม) ที่ deploy ไปแล้ว
# **ไม่ build จากซอร์สทั้งก้อน** เพราะสายพัฒนายังมีงานค้างที่ยังไม่ได้ปล่อย
FROM course-advisor-system-backend:source-trailer-2569-11-30

# เก็บคำถามที่ระบบตอบพลาด (ผู้ใช้กดว่าไม่ช่วย / ระบบตอบว่าไม่พบข้อมูล)
COPY --chown=appuser:appuser files/missed_questions.py /app/backend/app/services/missed_questions.py
COPY --chown=appuser:appuser files/site.py             /app/backend/app/api/routes/site.py
COPY --chown=appuser:appuser files/site_admin.py       /app/backend/app/api/routes/site_admin.py
COPY --chown=appuser:appuser files/web_compat.py       /app/backend/app/api/routes/web_compat.py
# ชุดทดสอบของ release นี้ — ติดไปเพื่อรันตรวจในอิมเมจจริงได้
COPY --chown=appuser:appuser files/test_missed_questions.py /app/backend/tests/test_missed_questions.py
COPY --chown=appuser:appuser files/test_answer_feedback.py  /app/backend/tests/test_answer_feedback.py
# ไฟล์ migration ติดไปเพื่อให้ชุดทดสอบอ่านเทียบกับโค้ดได้ — อิมเมจไม่ได้รัน migration เอง
COPY --chown=appuser:appuser files/013_missed_questions.sql      /app/db/migrations/013_missed_questions.sql
COPY --chown=appuser:appuser files/013_missed_questions_down.sql /app/db/migrations/rollback/013_missed_questions_down.sql
