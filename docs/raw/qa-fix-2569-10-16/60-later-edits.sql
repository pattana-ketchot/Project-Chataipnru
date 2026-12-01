-- จำลองว่าผู้ดูแลกรอกข้อมูลเพิ่มหลังรันสคริปต์แก้
\set ON_ERROR_STOP on
update web.site_courses
   set detail = jsonb_set(detail, '{faculty}', (detail->'faculty') ||
        jsonb_build_array(jsonb_build_object('name','อาจารย์ใหม่ หลังแก้','positionTh','อาจารย์','email','new@pnru.ac.th')))
 where id = '3a6e8085-6bcd-45a7-a6c5-5d6d0206dcd7';
update web.site_courses
   set detail = jsonb_set(detail, '{documents}', (detail->'documents') ||
        jsonb_build_array(jsonb_build_object('name','เอกสารแนบใหม่ หลังแก้.pdf','url','/api/uploads/course-doc/zz/new.pdf','type','PDF','size','1 KB')))
 where id = '3b104f6a-7d4b-4ec3-9b0b-c71316c78c37';
update web.site_courses set detail = jsonb_set(detail,'{admission_note}', to_jsonb('รับสมัครรอบที่ 2'::text), true)
 where id = 'eb3812e5-24ee-42f9-9448-bc538deb207f';
update web.site_courses set detail = jsonb_set(detail,'{about}', to_jsonb('คำอธิบายที่ผู้ดูแลแก้หลังรันสคริปต์'::text), true)
 where id = '3aaea8f8-977f-4341-bdc1-7a0827f3ecb3';
