-- ย้อนข้อมูลหน้าเว็บกลับค่าก่อนชุดแก้ QA 2569-10-16
--
-- คืน **เฉพาะคอลัมน์และคีย์ที่สคริปต์แก้ของรอบนี้เปลี่ยน** เท่านั้น
--   · ไม่ TRUNCATE และไม่เขียนทับทั้งแถว
--   · ไม่แตะคีย์อื่นใน detail เลย เช่น faculty, documents ใบอื่น, about, careers
--   · ข้อมูลที่ผู้ดูแลกรอกเพิ่มหลังแก้ (เช่น เพิ่มอาจารย์ เพิ่มเอกสาร) จึงยังอยู่ครบ
--
-- ทุกขั้นมีเงื่อนไขว่า "ค่าปัจจุบันต้องเป็นค่าหลังแก้ของรอบนี้" ถ้าไม่ใช่แปลว่า
-- มีคนแก้ต่อไปแล้ว จะไม่ย้อนทับ และจะ RAISE EXCEPTION ให้ตรวจก่อน
\set ON_ERROR_STOP on
begin;

do $$
declare
  n int;
begin
  -- ① คณิตศาสตร์ — คืนลิงก์เอกสารใบแรกกลับเป็นไฟล์เดิม (ma69) และขนาดเดิม
  update web.site_courses set detail = jsonb_set(jsonb_set(jsonb_set(
      detail,
      '{documents,0,url}',  to_jsonb('/api/uploads/course-doc/75/755613494128a0fa40e67608980195d0a9b0639ea5a53ed1a9c0481824d1e756.pdf'::text)),
      '{documents,0,path}', to_jsonb('course-doc/75/755613494128a0fa40e67608980195d0a9b0639ea5a53ed1a9c0481824d1e756.pdf'::text)),
      '{documents,0,size}', to_jsonb('661 KB'::text))
   where id = '3b104f6a-7d4b-4ec3-9b0b-c71316c78c37'
     and detail->'documents'->0->>'url' like '%4d0f18fce1fa15aa%'
     and detail->'documents'->0->>'size' = '1.7 MB';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '① ย้อนลิงก์คณิตศาสตร์: แก้ % แถว ต้องเป็น 1 (ค่าปัจจุบันอาจถูกแก้ต่อแล้ว)', n; end if;

  -- ② เทคโนโลยีสารสนเทศ — คืนชื่ออังกฤษเดิม
  update web.site_courses set title_en = 'Bachelor of Science'
   where id = '3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7' and title_en = 'Information Technology';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '② ย้อน IT title_en: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ③ เทคโนโลยีผลิตภัณฑ์ชีวภาพฯ — คืนชื่ออังกฤษเดิม
  update web.site_courses set title_en = 'Bioproduct Technology and Business Entrepreneurship'
   where id = '3aaea8f8-977f-4341-bdc1-7a0827f3ecb3'
     and title_en = 'Biological Product Technology and Entrepreneurship';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '③ ย้อนชีวภาพ title_en: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ④ สาธารณสุขศาสตร์ — ใส่สองคีย์กลับด้วยข้อความเดิมทุกตัวอักษร
  update web.site_courses set detail = jsonb_set(jsonb_set(
      detail, '{tuition_per_semester}',
      to_jsonb('ค่าใช้จ่ายต่อคนต่อปีประมาณ 30,000 บาท ตามหมายเหตุในงบประมาณตามแผนของหลักสูตร'::text), true),
              '{tuition_total}', to_jsonb('ไม่ระบุ'::text), true)
   where id = 'b64e613b-f14a-4bfd-8bf3-c047848dfeb2'
     and not (detail ? 'tuition_per_semester') and not (detail ? 'tuition_total');
  get diagnostics n = row_count;
  if n <> 1 then raise exception '④ ย้อนสาธารณสุข: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑤ เทคโนโลยีการเกษตรสมัยใหม่ — คืนค่าที่ไม่มีหน่วย
  update web.site_courses set detail = jsonb_set(jsonb_set(
      detail, '{tuition_per_semester}', to_jsonb('12,000'::text)),
              '{tuition_total}',        to_jsonb('96,000'::text))
   where id = 'eb3812e5-24ee-42f9-9448-bc538deb207f'
     and detail->>'tuition_per_semester' = '12,000 บาท'
     and detail->>'tuition_total' = 'ประมาณ 96,000 บาท';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑤ ย้อนเกษตร: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑥ วิทยาการคอมพิวเตอร์ — เอายอดรวมที่เพิ่มไว้ออก (เดิมไม่มีคีย์นี้)
  update web.site_courses set detail = detail - 'tuition_total'
   where id = '20c3ca9c-ff08-4e0a-8685-f782fafdc580'
     and detail->>'tuition_total' = 'ประมาณ 96,000 บาท';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑥ ย้อนวิทยาการคอมพิวเตอร์: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑦ เจ็ดสาขาที่เติมคำว่าประมาณ — คืนเป็น "96,000 บาท"
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('96,000 บาท'::text))
   where id in ('a3fafaf6-98b7-4b16-9820-b317f2df092f',
                '3b104f6a-7d4b-4ec3-9b0b-c71316c78c37',
                '3ba89209-e915-4271-be19-36837a292d39',
                '1bda2d03-402a-4f64-b5b7-1291a9ea9cf7',
                '7a7e017a-e1bc-4722-bf88-6d070e3a09f5',
                '3aaea8f8-977f-4341-bdc1-7a0827f3ecb3',
                '3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7')
     and detail->>'tuition_total' = 'ประมาณ 96,000 บาท';
  get diagnostics n = row_count;
  if n <> 7 then raise exception '⑦ ย้อนยอดรวมเจ็ดสาขา: แก้ % แถว ต้องเป็น 7', n; end if;

  -- ⑧ การแพทย์แผนไทยประยุกต์
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('240,000 บาท'::text))
   where id = '61dab43c-3bff-44ef-985a-efde94ba24c1'
     and detail->>'tuition_total' = 'ประมาณ 240,000 บาท';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑧ ย้อนแพทย์แผนไทย: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑨ คอมพิวเตอร์แอนิเมชันฯ — ใส่ยอดรวมเดิมกลับ
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('96,000 บาท'::text), true)
   where id = 'f1ba7709-2c8b-489a-ad6a-8c9ea10e5c5b' and not (detail ? 'tuition_total');
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑨ ย้อนแอนิเมชัน: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑩ เอกสารสิ่งแวดล้อม 2560 — คืนชื่อแสดงเดิม
  update web.site_courses
     set detail = jsonb_set(detail, '{documents,0,name}',
         to_jsonb('หลักสูตรการจัดการสิ่งแวดล้อมและทรัพยากรธรรมชาติ พ.ศ. 2560.pdf'::text))
   where id = 'a3fafaf6-98b7-4b16-9820-b317f2df092f'
     and detail->'documents'->0->>'name' like 'หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม%';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑩ ย้อนชื่อเอกสารสิ่งแวดล้อม: แก้ % แถว ต้องเป็น 1', n; end if;

  raise notice 'ย้อนครบ 10 ขั้น จำนวนแถวตรงตามที่คาด';
end $$;

-- ตรวจว่ากลับเป็นค่าก่อนแก้จริงก่อน commit
do $$
declare bad text;
begin
  select string_agg(msg, ' · ') into bad from (
    select 'คณิตศาสตร์ลิงก์ 2564 ยังไม่กลับ' as msg from web.site_courses
      where id='3b104f6a-7d4b-4ec3-9b0b-c71316c78c37'
       and detail->'documents'->0->>'url' not like '%755613494128a0fa%'
    union all
    select 'IT title_en ยังไม่กลับ' from web.site_courses
      where id='3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7' and title_en <> 'Bachelor of Science'
    union all
    select 'ยังมีคำว่าประมาณเหลืออยู่: ' || title from web.site_courses
      where detail->>'tuition_total' like 'ประมาณ%'
    union all
    select 'สาธารณสุขยังไม่มีคีย์ค่าเล่าเรียนกลับมา' from web.site_courses
      where id='b64e613b-f14a-4bfd-8bf3-c047848dfeb2' and not (detail ? 'tuition_per_semester')
  ) t;
  if bad is not null then raise exception 'ตรวจหลังย้อนไม่ผ่าน: %', bad; end if;
  raise notice 'ตรวจค่าหลังย้อนผ่านทุกข้อ';
end $$;

commit;
