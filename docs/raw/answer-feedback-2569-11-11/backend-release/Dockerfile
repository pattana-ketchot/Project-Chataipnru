# ซ้อนเฉพาะไฟล์ของ release นี้ทับอิมเมจที่ production ใช้อยู่
#
# ฐานคืออิมเมจของ release 10 พ.ย. (ตัวแก้การจับคู่การ์ดสาขา) ที่ deploy ไปแล้ว
# **ไม่ build จากซอร์สทั้งก้อน** เพราะสายพัฒนายังมีงานค้างที่ยังไม่ได้ปล่อย
# (นโยบายฉบับหลักสูตร program_edition.py · program_match.py · web_compat.py)
# ถ้า build ทั้งก้อน งานเหล่านั้นจะขึ้น production ไปด้วยโดยไม่มีใครตั้งใจ
FROM course-advisor-system-backend:cardlink-2569-11-10

# ตัวจำกัดอัตราของปุ่มให้คะแนน (เพิ่มฟังก์ชัน ไม่แก้ของเดิม)
COPY --chown=appuser:appuser files/deps.py       /app/backend/app/api/deps.py
# POST /site/answer-feedback — รับการกดและเหตุผล
COPY --chown=appuser:appuser files/site.py       /app/backend/app/api/routes/site.py
# GET /site-admin/answer-feedback — สรุปให้หน้าแอดมินอ่าน
COPY --chown=appuser:appuser files/site_admin.py /app/backend/app/api/routes/site_admin.py

# ชุดทดสอบของ release นี้ — ติดไปในอิมเมจเพื่อให้รันตรวจซ้ำในคอนเทนเนอร์จริงได้
COPY --chown=appuser:appuser files/test_answer_feedback.py /app/backend/tests/test_answer_feedback.py
