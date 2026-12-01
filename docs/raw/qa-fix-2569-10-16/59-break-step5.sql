-- ทำให้ข้อมูลก่อนแก้ของขั้นที่ ⑤ ไม่ตรง เพื่อทดสอบว่าขั้นก่อนหน้าถูกย้อนด้วย
update web.site_courses
   set detail = jsonb_set(detail, '{tuition_per_semester}', to_jsonb('12000'::text))
 where id = 'eb3812e5-24ee-42f9-9448-bc538deb207f';
