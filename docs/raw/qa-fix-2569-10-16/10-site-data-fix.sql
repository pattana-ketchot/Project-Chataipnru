-- แก้ข้อมูลหน้าเว็บตามรายงาน QA_WEBSITE_REVIEW_2569-10-16
--
-- ทุกขั้นตรวจ "จำนวนแถวที่ถูกแก้" เทียบกับที่คาดไว้ ถ้าไม่ตรง RAISE EXCEPTION
-- ทั้ง DO block เป็นคำสั่งเดียว ข้อยกเว้นจึงย้อนการแก้ทุกขั้นในบล็อกนี้
-- และ psql (ON_ERROR_STOP=1) จะไม่ไปถึง COMMIT — ธุรกรรมทั้งก้อนถูกยกเลิก
--
-- เงื่อนไขค่าปัจจุบันกำกับทุกคำสั่ง จึงไม่เขียนทับข้อมูลที่ถูกแก้ไปแล้วเงียบ ๆ
-- ไม่แตะหลักสูตรอื่นนอกจาก id ที่ระบุ และไม่แตะคีย์อื่นใน detail
\set ON_ERROR_STOP on
begin;

do $$
declare
  n int;
begin
  -- ① คณิตศาสตร์ — ลิงก์ "พ.ศ. 2564" ชี้ไฟล์ ma69 (ฉบับ 2569) ให้ชี้ ma64 ของจริง
  --    ma64.pdf sha256 4d0f18fc… · 161 หน้า · 1,801,912 ไบต์ → "1.7 MB" ตามสูตรของเว็บ
  update web.site_courses set detail = jsonb_set(jsonb_set(jsonb_set(
      detail,
      '{documents,0,url}',  to_jsonb('/api/uploads/course-doc/4d/4d0f18fce1fa15aa3bb75940cfc0c9e48c7216a38eee4b289b8f1fff1d91d686.pdf'::text)),
      '{documents,0,path}', to_jsonb('course-doc/4d/4d0f18fce1fa15aa3bb75940cfc0c9e48c7216a38eee4b289b8f1fff1d91d686.pdf'::text)),
      '{documents,0,size}', to_jsonb('1.7 MB'::text))
   where id = '3b104f6a-7d4b-4ec3-9b0b-c71316c78c37'
     and detail->'documents'->0->>'name' like '%2564%'
     and detail->'documents'->0->>'url' like '%755613494128a0fa%';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '① คณิตศาสตร์ ลิงก์เอกสาร 2564: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ② เทคโนโลยีสารสนเทศ — ชื่ออังกฤษเป็นชื่อปริญญา ให้เป็นชื่อสาขาตาม มคอ.2 2566
  update web.site_courses set title_en = 'Information Technology'
   where id = '3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7' and title_en = 'Bachelor of Science';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '② IT title_en: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ③ เทคโนโลยีผลิตภัณฑ์ชีวภาพฯ — ชื่ออังกฤษให้ตรงกับ มคอ.2 2568
  update web.site_courses set title_en = 'Biological Product Technology and Entrepreneurship'
   where id = '3aaea8f8-977f-4341-bdc1-7a0827f3ecb3'
     and title_en = 'Bioproduct Technology and Business Entrepreneurship';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '③ ชีวภาพ title_en: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ④ สาธารณสุขศาสตร์ — เอาข้อความงบประมาณต่อคนต่อปีออกจากช่องค่าเล่าเรียนต่อภาค
  --    ไม่แปลงเป็นค่าเทอม · เมื่อไม่มีคีย์ หน้าเว็บจะแสดง "ไม่ระบุ" ตามรูปแบบเดิม
  update web.site_courses
     set detail = (detail - 'tuition_per_semester') - 'tuition_total'
   where id = 'b64e613b-f14a-4bfd-8bf3-c047848dfeb2'
     and detail->>'tuition_per_semester' like 'ค่าใช้จ่ายต่อคนต่อปี%'
     and detail->>'tuition_total' = 'ไม่ระบุ';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '④ สาธารณสุข ลบข้อความงบประมาณ: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑤ เทคโนโลยีการเกษตรสมัยใหม่ — เติมหน่วยบาท และกำกับว่ายอดรวมเป็นประมาณการ
  update web.site_courses set detail = jsonb_set(jsonb_set(
      detail, '{tuition_per_semester}', to_jsonb('12,000 บาท'::text)),
              '{tuition_total}',        to_jsonb('ประมาณ 96,000 บาท'::text))
   where id = 'eb3812e5-24ee-42f9-9448-bc538deb207f'
     and detail->>'tuition_per_semester' = '12,000' and detail->>'tuition_total' = '96,000';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑤ เกษตร เติมหน่วยบาท: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑥ วิทยาการคอมพิวเตอร์ — เติมยอดรวมตามที่เว็บคณะระบุ (~ 96,000 บาท)
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('ประมาณ 96,000 บาท'::text), true)
   where id = '20c3ca9c-ff08-4e0a-8685-f782fafdc580' and detail->'tuition_total' is null;
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑥ วิทยาการคอมพิวเตอร์ เติมยอดรวม: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑦ ยอดรวมที่เว็บคณะเขียน "~" กำกับ ให้แสดงคำว่าประมาณ (7 สาขาที่ยอด 96,000)
  --    ไม่รวมแอนิเมชัน เพราะต้นทางไม่ได้ให้ยอดรวมไว้ (ดูข้อ ⑨)
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('ประมาณ 96,000 บาท'::text))
   where id in ('a3fafaf6-98b7-4b16-9820-b317f2df092f',
                '3b104f6a-7d4b-4ec3-9b0b-c71316c78c37',
                '3ba89209-e915-4271-be19-36837a292d39',
                '1bda2d03-402a-4f64-b5b7-1291a9ea9cf7',
                '7a7e017a-e1bc-4722-bf88-6d070e3a09f5',
                '3aaea8f8-977f-4341-bdc1-7a0827f3ecb3',
                '3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7')
     and detail->>'tuition_total' = '96,000 บาท';
  get diagnostics n = row_count;
  if n <> 7 then raise exception '⑦ ยอดรวม 96,000 → ประมาณ: แก้ % แถว ต้องเป็น 7', n; end if;

  -- ⑧ การแพทย์แผนไทยประยุกต์ — ต้นทางเขียน "~ 240,000 บาท"
  update web.site_courses
     set detail = jsonb_set(detail, '{tuition_total}', to_jsonb('ประมาณ 240,000 บาท'::text))
   where id = '61dab43c-3bff-44ef-985a-efde94ba24c1' and detail->>'tuition_total' = '240,000 บาท';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑧ แพทย์แผนไทย ยอดรวม: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑨ คอมพิวเตอร์แอนิเมชันฯ — เว็บคณะให้เฉพาะ "24,000 บาท/ปี หรือประมาณ 12,000 บาท/ภาคการศึกษา"
  --    ไม่ได้ระบุยอดตลอดหลักสูตร · ช่องนี้สั้นเกินกว่าจะอธิบายที่มาของยอดคำนวณได้
  --    จึงเว้นยอดรวมไว้ (หน้าเว็บจะแสดง "ไม่ระบุ") แทนการแสดงตัวเลขที่ต้นทางไม่ได้ให้
  update web.site_courses set detail = detail - 'tuition_total'
   where id = 'f1ba7709-2c8b-489a-ad6a-8c9ea10e5c5b' and detail->>'tuition_total' = '96,000 บาท';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑨ แอนิเมชัน เว้นยอดรวม: แก้ % แถว ต้องเป็น 1', n; end if;

  -- ⑩ เอกสารสิ่งแวดล้อม พ.ศ. 2560 — ตั้งชื่อแสดงตามชื่อหลักสูตรบนปก PDF
  --    ยังไม่อ้างว่าเป็นชื่อเดิมของหลักสูตรปัจจุบัน เพราะไม่มีหลักฐานเชื่อมโยงสองชื่อ
  update web.site_courses
     set detail = jsonb_set(detail, '{documents,0,name}',
         to_jsonb('หลักสูตรวิทยาศาสตรบัณฑิต สาขาวิชาวิทยาศาสตร์และเทคโนโลยีสิ่งแวดล้อม (ปรับปรุง พ.ศ. 2560).pdf'::text))
   where id = 'a3fafaf6-98b7-4b16-9820-b317f2df092f'
     and detail->'documents'->0->>'name' = 'หลักสูตรการจัดการสิ่งแวดล้อมและทรัพยากรธรรมชาติ พ.ศ. 2560.pdf';
  get diagnostics n = row_count;
  if n <> 1 then raise exception '⑩ สิ่งแวดล้อม ชื่อเอกสาร 2560: แก้ % แถว ต้องเป็น 1', n; end if;

  raise notice 'ทุกขั้นแก้ได้จำนวนแถวตามที่คาด (รวม 16 แถว จาก 10 ขั้น)';
end $$;

-- ตรวจผลลัพธ์อีกชั้นก่อน commit — ถ้าค่าใดไม่เป็นไปตามที่ตั้งใจ ให้ยกเลิกทั้งหมด
do $$
declare bad text;
begin
  select string_agg(msg, ' · ') into bad from (
    select 'คณิตศาสตร์ลิงก์ 2564 ไม่ใช่ ma64' as msg
      from web.site_courses where id='3b104f6a-7d4b-4ec3-9b0b-c71316c78c37'
       and detail->'documents'->0->>'url' not like '%4d0f18fc%'
    union all
    select 'IT title_en ไม่ถูก' from web.site_courses
      where id='3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7' and title_en <> 'Information Technology'
    union all
    select 'ชีวภาพ title_en ไม่ถูก' from web.site_courses
      where id='3aaea8f8-977f-4341-bdc1-7a0827f3ecb3'
       and title_en <> 'Biological Product Technology and Entrepreneurship'
    union all
    select 'สาธารณสุขยังมีคีย์ค่าเล่าเรียน' from web.site_courses
      where id='b64e613b-f14a-4bfd-8bf3-c047848dfeb2'
       and (detail ? 'tuition_per_semester' or detail ? 'tuition_total')
    union all
    select 'แอนิเมชันยังมียอดรวม' from web.site_courses
      where id='f1ba7709-2c8b-489a-ad6a-8c9ea10e5c5b' and detail ? 'tuition_total'
    union all
    select 'ยอดรวมที่ยังไม่มีคำว่าประมาณ: ' || title from web.site_courses
      where detail->>'tuition_total' in ('96,000 บาท','240,000 บาท','96,000')
  ) t;
  if bad is not null then raise exception 'ตรวจหลังแก้ไม่ผ่าน: %', bad; end if;
  raise notice 'ตรวจค่าหลังแก้ผ่านทุกข้อ';
end $$;

select title, title_en, detail->>'tuition_per_semester' as per_term,
       detail->>'tuition_total' as total
  from web.site_courses where is_published order by title;

commit;
