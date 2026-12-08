# รันระบบ A.I.D.A. PNRU บนคอมเครื่องเดียว

ชุดไฟล์นี้คือสำเนาของ `D:\workspace\aida-local` ที่ใช้รันระบบแทนเครื่อง Oracle ซึ่งถูกหยุดเมื่อ 30 พ.ย. 2569

| ไฟล์ | หน้าที่ |
|---|---|
| `compose.yml` | ฐานข้อมูล (service `db` volume `aida-local_pgdata`) + backend + webapi + Caddy ใช้ ollama ของโปรเจกต์ `course-advisor-system` ฐานข้อมูลแยกจากฐานพัฒนาตั้งแต่ 3 ธ.ค. 2569 |
| `backup.ps1` | สำรองฐานด้วย `pg_dump -Fc` ลง `backupsuto` เก็บ 14 ไฟล์ `start.ps1` เรียกทุกครั้งที่เปิดระบบ |
| `Caddyfile` | เส้นทางเดียวกับ production ฟังที่พอร์ต 80 แบบ http |
| `start.ps1` | เปิดทุกอย่างและเปิด Cloudflare quick tunnel แล้วพิมพ์ลิงก์สาธารณะ |
| `ollama-no-host-port.yml` | ซ้อนตอนเปิด ollama ไม่ให้เปิดพอร์ต 11434 ที่เครื่อง เพราะชนกับแอป Ollama ของ Windows แล้วคอนเทนเนอร์เปิดไม่ขึ้น |

ไฟล์ที่ **ไม่ได้เก็บไว้ที่นี่โดยเจตนา**: `.env` (รหัสผ่านฐานข้อมูล, JWT secret, คีย์ Gemini), `test-admin.txt`, `backups/`

## สิ่งที่ต้องมีก่อน

- Docker Desktop และ `cloudflared`
- โฟลเดอร์ข้างเคียง: `../cas-missed-questions` (ซอร์ส backend), `../course-advisor-system/samples` (ไฟล์ PDF)
- `./web` = ผล build ของหน้าเว็บ (`dist/`) และ `./webapi-build` = `webapi/` ของคลังนี้ + โฟลเดอร์ `api/_lib`, `api/admin`, `api/sci-connect-news*.js` จากคลังหน้าเว็บ
- ฐานข้อมูล `aida_local` ในคอนเทนเนอร์ `aida-local-db-1` ของชุดนี้เอง (เครื่องใหม่ต้องกู้จากไฟล์สำรองด้วย `pg_restore` ก่อน)

## ค่าใน `.env` ที่ต้องตั้งเอง

`POSTGRES_PASSWORD`, `ADVISOR_API_PASSWORD`, `ADVISOR_WEB_PASSWORD`, `JWT_SECRET`, `GEMINI_API_KEY`, `LLM_PROVIDER`, `GEMINI_MODEL`,
`LLM_MODEL`, `STRUCTURED_ANSWERS`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `GOOGLE_GENERATIVE_AI_API_KEY`, `WEB_SOURCES`, `PUBLIC_BASE_URL`

## ข้อจำกัดที่วัดได้บนเครื่องนี้ (RTX 5050, VRAM 8 GB)

- `qwen2.5:7b` ที่ `num_ctx` 32768 ใช้ 6.8 GB อยู่ร่วมกับ `bge-m3` ไม่ได้ โมเดลสลับโหลดจนเกินเพดาน 30 วินาที
- `qwen2.5:3b` (3.4 GB) อยู่ร่วมกันได้ ตอบราว 7 วินาที ใช้เป็นตัวสำรองเมื่อ Gemini ล่ม
- ใช้ Gemini เป็นตัวหลัก ตอบราว 3 วินาที
