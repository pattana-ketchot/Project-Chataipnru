"use client";
/** หน้าต้อนรับของหน้าแรก — ส่วนพาดหัว แถบหลักสูตรที่เปิดสอน และสามขั้นตอนการใช้งาน */
import { ArrowRight, Check, MessageCircle, Search, Sparkles, UserRound } from "lucide-react";
import { ProgramCarousel } from "@/components/home/program-carousel";

/** จุดขายสามข้อใต้ปุ่ม — ข้อความล้วน ไม่มีลิงก์ */
const PROMISES = ["ตอบจากเอกสารหลักสูตรจริง", "บอกที่มาของทุกคำตอบ", "ใช้งานฟรี"];

/** สามขั้นตอนการใช้งาน: ไอคอน, หัวข้อ, คำอธิบาย */
const STEPS: [typeof UserRound, string, string][] = [
  [UserRound, "รู้จักคุณ", "ตอบคำถามสั้น ๆ เกี่ยวกับพื้นฐานและเป้าหมาย"],
  [Search, "ค้นหาอย่างเข้าใจ", "ระบบค้นจากเนื้อหาหลักสูตร ไม่ใช่แค่ชื่อ"],
  [MessageCircle, "อธิบายทุกคำแนะนำ", "ถามต่อและดูเหตุผลว่าทำไมหลักสูตรจึงเหมาะ"],
];

export function Landing({ onStart, onCourses }: { onStart(): void; onCourses(): void }) {
  return <>
    <section className="bg-sage px-5 pb-20 pt-14 text-white">
      <div className="mx-auto grid max-w-7xl gap-10 lg:grid-cols-[1.1fr_.9fr] lg:items-center">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full bg-lime px-4 py-2 text-xs font-black uppercase tracking-widest text-ink"><Sparkles size={15}/>คณะวิทยาศาสตร์และเทคโนโลยี</span>
          <h1 className="mt-7 max-w-3xl text-5xl font-black leading-[1.05] tracking-[-.05em] md:text-7xl">หลักสูตรที่ใช่<br/><span className="text-lime">เริ่มจากตัวคุณ</span></h1>
          <p className="mt-6 max-w-xl text-lg leading-8 text-white/75">บอกเป้าหมาย ทักษะ และสิ่งที่คุณสนใจ ให้ AI ช่วยค้นหาและอธิบายหลักสูตรที่เหมาะกับคุณ จากเอกสารหลักสูตรจริงของคณะ</p>
          <div className="mt-9 flex flex-wrap gap-3">
            <a className="btn-primary !bg-lime !text-ink hover:!bg-white" href="/match">ค้นหาสาขาที่เหมาะกับฉัน <ArrowRight size={18}/></a>
            <button className="btn-secondary text-ink" onClick={onStart}>ทำแบบสอบถาม</button>
            <button className="btn-secondary text-ink" onClick={onCourses}><Search size={18}/>ดูหลักสูตรทั้งหมด</button>
          </div>
          <div className="mt-10 flex flex-wrap gap-5 text-sm text-white/70">{PROMISES.map(x => <span className="flex items-center gap-2" key={x}><Check className="text-lime" size={17}/>{x}</span>)}</div>
        </div>
        {/* การ์ดตัวอย่างผลลัพธ์ — ข้อความตายตัว ไม่ได้ดึงจาก API */}
        <div className="relative">
          <div className="panel rotate-2 bg-white p-8 text-ink">
            <p className="text-sm text-ink/55">ตัวอย่างผลการวิเคราะห์</p>
            <h2 className="mt-3 text-3xl font-black">วิทยาการคอมพิวเตอร์</h2>
            <p className="mt-5 leading-7 text-ink/65">ตรงกับความสนใจด้านเทคโนโลยีและความถนัดในการแก้โจทย์ปัญหาที่คุณเลือกไว้</p>
            <div className="mt-8 flex justify-between border-t border-ink/10 pt-5"><span>ความเหมาะสม</span><strong className="text-sage">สูง</strong></div>
          </div>
          <div className="absolute -bottom-5 -left-4 rounded-2xl bg-coral px-5 py-4 font-bold text-ink shadow-soft">เทียบกับสาขาอื่นได้ ✦</div>
        </div>
      </div>
    </section>
    <ProgramCarousel onSeeAll={onCourses}/>
    <section className="bg-ink px-5 py-16 text-white">
      <div className="mx-auto grid max-w-7xl gap-8 md:grid-cols-3">{STEPS.map(([Icon, title, text]) => <div key={title}><Icon className="mb-5 text-lime"/><h3 className="text-xl font-black">{title}</h3><p className="mt-2 text-sm leading-6 text-white/60">{text}</p></div>)}</div>
    </section>
  </>;
}
