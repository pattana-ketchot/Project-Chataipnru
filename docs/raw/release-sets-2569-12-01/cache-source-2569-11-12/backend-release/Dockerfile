# ซ้อนเฉพาะไฟล์ของ release นี้ทับอิมเมจที่ production ใช้อยู่
#
# ฐานคืออิมเมจของ 11 พ.ย. (ปุ่มให้คะแนนคำตอบ) ที่ deploy ไปแล้ว
# **ไม่ build จากซอร์สทั้งก้อน** เพราะสายพัฒนายังมีงานค้างที่ยังไม่ได้ปล่อย
# (ที่มาของคำตอบท้ายสตรีม · นโยบายฉบับหลักสูตร · program_match)
FROM course-advisor-system-backend:answer-feedback-2569-11-11

# เก็บที่มาที่ยืนยันแล้วไว้ในแคช แล้วหยิบกลับมาตอนใช้ซ้ำ
COPY --chown=appuser:appuser files/answer_cache.py /app/backend/app/services/answer_cache.py
# ขาอ่าน/ขาเขียนของแคช + ใส่ช่อง source ให้คำตอบจากแคช
COPY --chown=appuser:appuser files/chat.py        /app/backend/app/services/chat.py
# ชุดทดสอบของ release นี้ — ติดไปเพื่อรันตรวจในอิมเมจจริงได้
COPY --chown=appuser:appuser files/test_cache_source.py /app/backend/tests/test_cache_source.py
