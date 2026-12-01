# ซ้อนเฉพาะไฟล์ของ release นี้ทับอิมเมจที่ production ใช้อยู่
#
# ฐานคืออิมเมจของ 12 พ.ย. (ที่มาของคำตอบจากแคช) ที่ deploy ไปแล้ว
# **ไม่ build จากซอร์สทั้งก้อน** เพราะสายพัฒนายังมีงานค้างที่ยังไม่ได้ปล่อย
FROM course-advisor-system-backend:cache-source-2569-11-12

# /chat-web ส่งที่มาของคำตอบต่อท้ายสตรีมเมื่อผู้เรียกขอ (want_sources)
COPY --chown=appuser:appuser files/web_compat.py /app/backend/app/api/routes/web_compat.py
# ชุดทดสอบของ release นี้ — ติดไปเพื่อรันตรวจในอิมเมจจริงได้
COPY --chown=appuser:appuser files/test_answer_source_trailer.py /app/backend/tests/test_answer_source_trailer.py
