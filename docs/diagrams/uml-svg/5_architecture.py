"""System Architecture Diagram — Frontend · Backend · AI · Database

ตรวจกับของจริงบนเซิร์ฟเวอร์เมื่อ 1 พ.ย. 2569
  docker ps        7 คอนเทนเนอร์ · caddy เป็นตัวเดียวที่ผูก 0.0.0.0:80 และ :443
  Caddyfile        /api/chat ถูก rewrite ไป /chat-web ของ backend
  ค่าแวดล้อมจริง    EMBED_MODEL=bge-m3 · LLM_MODEL=qwen2.5:3b
                   GEMINI_MODEL=gemini-3.5-flash-lite · LLM_PROVIDER=gemini
  ingest-worker    profiles ["worker"] และ restart "no" จึงสั่งรันเป็นครั้ง ๆ
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from _draw_uml import Canvas  # noqa: E402

W, H = 2620, 1520
c = Canvas("สถาปัตยกรรมระบบ (System Architecture)", W, H,
           sub="Frontend · Backend · AI · Database — SCI Advisor")

# ── ผู้ใช้และทางเข้า ──────────────────────────────────────────────────
user = c.box(250, 190, "ผู้ใช้ทั่วไป", 300, 76, 18)
adm = c.box(610, 190, "ผู้ดูแลระบบ", 300, 76, 18)
caddy = c.box(430, 360, "caddy|พอร์ต 80 / 443 — ทางเข้าเดียวจากภายนอก", 560, 100)

# ── Frontend ─────────────────────────────────────────────────────────
c.group(100, 470, 660, 210, "Frontend")
web = c.box(430, 590, "หน้าเว็บ React + Vite|build เป็นไฟล์ static ให้ caddy เสิร์ฟ",
            560, 100)

# ── Backend ──────────────────────────────────────────────────────────
c.group(830, 280, 740, 920, "Backend")
be = c.box(1200, 400, "backend — FastAPI|ตอบคำถาม จัดอันดับ เปรียบเทียบ", 620, 100)
job = c.box(1200, 580, "งานตามเวลา sync_sci_news|ดึงข่าวจากเว็บคณะ", 620, 100)
wrk = c.box(1200, 760, "ingest-worker|นำเข้าเอกสาร สั่งรันเป็นครั้ง ๆ", 620, 100)
api = c.box(1200, 940, "webapi — Node|เส้นทางของระบบเดิม 5 เส้นทาง", 620, 100)

# ── AI ───────────────────────────────────────────────────────────────
c.group(1660, 280, 700, 400, "AI")
ol = c.box(2010, 400, "ollama|bge-m3 สร้างเวกเตอร์ 1024 มิติ|qwen2.5:3b โมเดลสำรอง รันบน CPU",
           600, 120)
gm = c.box(2010, 580, "Google Gemini API|โมเดลหลักที่เขียนคำตอบ", 600, 100)

# ── Database ─────────────────────────────────────────────────────────
c.group(1660, 730, 700, 400, "Database")
pg = c.box(2010, 850, "PostgreSQL + pgvector|ข้อมูลทั้งหมดและเวกเตอร์ของเอกสาร",
           600, 110)
fs = c.box(2010, 1030, "ไฟล์เอกสารบนดิสก์|มคอ.2 และไฟล์ที่อัปโหลด", 600, 100)

fac = c.box(1200, 1290, "เว็บไซต์คณะ", 400, 80, 18)

# ── เส้นเชื่อม ───────────────────────────────────────────────────────
# กติกาที่ใช้กันเส้นพันกัน
#   1 ทุกเส้นที่เข้าฐานข้อมูลเข้าทางขอบซ้ายของกล่อง คนละระดับความสูง
#   2 แต่ละเส้นมีช่องแนวตั้งของตัวเอง ไล่จากซ้ายไปขวาตามลำดับกล่องต้นทาง
#   3 เส้นเดียวที่ต้องย้อนขึ้น (ingest-worker ไป ollama) อ้อมนอกทางขวา
c.flow(user, caddy, "HTTPS", via=[(250, 282), (430, 282)], lab_x=250, lab_y=262)
c.flow(adm, caddy, "HTTPS", via=[(610, 282), (430, 282)], lab_x=610, lab_y=262)

c.flow(caddy, web, "ไฟล์ static และเส้นทางที่เหลือ", lab_x=430, lab_y=492)
c.flow(caddy, be, "/api/chat · /api/site/*", via=[(760, 360), (760, 400)],
       lab_x=792, lab_y=292)
c.flow(caddy, api, "เส้นทางของระบบเดิม", via=[(700, 360), (700, 940)],
       lab_x=700, lab_y=790)

# ไปกลุ่ม AI
c.flow(be, ol, "สร้างเวกเตอร์", lab_x=1610, lab_y=372)
c.flow(be, gm, "เขียนคำตอบ (ตัวหลัก)", via=[(1572, 426), (1572, 580)],
       lab_x=1608, lab_y=556)
c.flow(wrk, ol, "สร้างเวกเตอร์ตอนนำเข้า",
       via=[(1544, 760), (1544, 700), (2452, 700), (2452, 400)],
       lab_x=2000, lab_y=688)

# ไปกลุ่ม Database — เข้าทางขอบซ้ายคนละระดับ ช่องแนวตั้งไล่จากซ้ายไปขวา
c.flow(be, pg, "อ่านเขียนข้อมูล", via=[(1600, 442), (1600, 806)],
       lab_x=1600, lab_y=784)
c.flow(job, pg, "", via=[(1628, 610), (1628, 840)])
c.flow(wrk, pg, "", via=[(1660, 790), (1660, 872)])
c.flow(api, pg, "", via=[(1692, 912), (1692, 898)])
c.flow(wrk, fs, "", via=[(1612, 800), (1612, 1030)])

c.flow(job, fac, "ดึงหน้าข่าว", via=[(858, 580), (858, 1290)],
       lab_x=858, lab_y=1264)

c.save(os.path.join(HERE, "uml-5-architecture.svg"))
print("เขียน uml-5-architecture.svg")
