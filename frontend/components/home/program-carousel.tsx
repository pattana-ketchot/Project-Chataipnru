"use client";
/**
 * แถบเลื่อนหลักสูตรที่เปิดสอน
 *
 * เลื่อนด้วย scrollBy ตามความกว้างของกรอบ ไม่ได้เก็บ index ของการ์ดปัจจุบันไว้ เพราะ
 * จำนวนการ์ดที่เห็นพร้อมกันเปลี่ยนตามขนาดจอ การนับเป็นใบจึงคลาดกับสิ่งที่ตาเห็น
 */
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Empty } from "@/components/feedback";
import { programIcon } from "@/components/program-icon";
import { api } from "@/lib/api";
import { latestEditions, shortTitle } from "@/lib/programs";
import type { Course } from "@/lib/types";

export function ProgramCarousel({ onSeeAll }: { onSeeAll(): void }) {
  const [items, setItems] = useState<Course[]>([]);
  const [error, setError] = useState(false);
  const rail = useRef<HTMLDivElement>(null);
  useEffect(() => { api.courses().then(cs => setItems(latestEditions(cs))).catch(() => setError(true)); }, []);
  const scroll = (dir: 1 | -1) => rail.current?.scrollBy({ left: dir * (rail.current.clientWidth * 0.8), behavior: "smooth" });

  return <section className="mx-auto max-w-7xl px-5 py-16">
    <div className="flex flex-wrap items-center justify-between gap-4">
      <div>
        <p className="text-sm font-black uppercase tracking-widest text-coral">Programs</p>
        <h2 className="mt-2 text-4xl font-black">หลักสูตรที่เปิดสอน</h2>
      </div>
      <button className="text-sm font-bold text-sage" onClick={onSeeAll}>ดูทั้งหมด →</button>
    </div>

    {error
      ? <Empty text="โหลดรายชื่อหลักสูตรไม่ได้ กรุณาลองใหม่อีกครั้ง"/>
      : <div className="relative mt-8">
          {/* ปุ่มเลื่อนซ่อนบนจอเล็ก เพราะปัดด้วยนิ้วได้อยู่แล้วและปุ่มจะไปบังการ์ด */}
          <button aria-label="เลื่อนไปทางซ้าย" onClick={() => scroll(-1)} className="absolute -left-4 top-1/2 z-10 hidden -translate-y-1/2 rounded-full bg-sage p-2 text-white shadow-soft md:block"><ChevronLeft size={20}/></button>
          <button aria-label="เลื่อนไปทางขวา" onClick={() => scroll(1)} className="absolute -right-4 top-1/2 z-10 hidden -translate-y-1/2 rounded-full bg-sage p-2 text-white shadow-soft md:block"><ChevronRight size={20}/></button>
          <div ref={rail} className="flex snap-x gap-5 overflow-x-auto pb-4">
            {items.map(c => { const I = programIcon(c.title); return (
              <article key={c.id} className="panel flex w-64 shrink-0 snap-start flex-col p-6">
                <div className="grid h-24 place-items-center rounded-2xl bg-cream"><I className="text-sage" size={40}/></div>
                <h3 className="mt-5 text-lg font-black leading-7">{shortTitle(c.title)}</h3>
                {/* ลิงก์ไปหน้าเปรียบเทียบโดยเลือกสาขานี้ไว้ให้แล้ว — ระบบยังไม่มีหน้า
                    รายละเอียดรายสาขา จึงเขียนป้ายตามสิ่งที่มันทำจริง */}
                <a className="mt-auto pt-5 text-sm font-bold text-sage" href={`/compare?course=${c.id}`}>เปรียบเทียบสาขานี้ →</a>
              </article>
            ); })}
            {items.length === 0 && <p className="py-10 text-sm text-ink/50">กำลังโหลดหลักสูตร…</p>}
          </div>
        </div>}
  </section>;
}
