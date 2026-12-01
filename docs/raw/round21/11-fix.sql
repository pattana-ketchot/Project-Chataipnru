\set ON_ERROR_STOP on
\pset border 0
-- ลบเฉพาะสามคีย์ที่เป็นข้อมูลทดลอง เก็บ level/duration และคอลัมน์อื่นไว้ทั้งหมด
-- บล็อก DO ทำงานใน transaction ของตัวเอง — ถ้าจำนวนแถวไม่ใช่ 1 จะ RAISE EXCEPTION
-- แล้วการแก้ทั้งหมดถูกยกเลิก ไม่มีอะไรเปลี่ยน
DO $$
DECLARE n integer;
BEGIN
  UPDATE web.site_courses
     SET detail = detail - 'about' - 'highlights' - 'faculty',
         updated_at = now()
   WHERE id = '20c3ca9c-ff08-4e0a-8685-f782fafdc580'::uuid
     AND detail->>'about' = 'หฟกหฟกหฟกฟหก'
     AND detail->'highlights'->0->>'title' = 'หก'
     AND detail->'highlights'->0->>'description' = 'หฟก'
     AND detail->'faculty'->0->>'name' = 'sadsadsa';
  GET DIAGNOSTICS n = ROW_COUNT;
  RAISE NOTICE 'จำนวนแถวที่แก้ = %', n;
  IF n <> 1 THEN
    RAISE EXCEPTION 'ต้องกระทบหนึ่งแถวเท่านั้น แต่ได้ % — ยกเลิกการแก้ทั้งหมด', n;
  END IF;
END $$;
\echo == ค่าหลังแก้ ==
select jsonb_pretty(detail) from web.site_courses
 where id = '20c3ca9c-ff08-4e0a-8685-f782fafdc580';
\echo == แถวอื่นต้องไม่ถูกแตะ (detail ต้องเป็น NULL ทั้ง 11 แถว) ==
select 'แถวที่ detail ไม่เป็น NULL = ' || count(*) from web.site_courses where detail is not null;
select 'แถวทั้งหมด = ' || count(*) from web.site_courses;
