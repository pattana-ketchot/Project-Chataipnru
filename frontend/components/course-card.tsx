/** การ์ดหลักสูตรในรายการ "สำรวจหลักสูตร" — แสดงข้อมูลที่ API ส่งมาตามที่มี */
import { BookOpen } from "lucide-react";
import type { Course } from "@/lib/types";

export function CourseCard({ course: c }: { course: Course }) {
  return <article className="panel flex flex-col p-6">
    <div className="flex justify-between">
      <span className="text-xs font-black text-sage">{c.code ?? "COURSE"}</span>
      <BookOpen size={19}/>
    </div>
    <h2 className="mt-4 text-xl font-black">{c.title}</h2>
    <p className="mt-1 text-sm text-ink/50">{c.provider ?? "ไม่ระบุผู้ให้บริการ"}</p>
    <p className="mt-4 line-clamp-3 text-sm leading-6 text-ink/65">{c.summary ?? "ดูรายละเอียดหลักสูตรเพื่อเรียนรู้เพิ่มเติม"}</p>
    {/* ป้ายล่างแสดงเฉพาะค่าที่มีจริง ไม่เติมคำว่า "ไม่ระบุ" ให้รกการ์ด */}
    <div className="mt-auto flex flex-wrap gap-2 pt-5">
      {c.mode && <span className="rounded-full bg-cream px-3 py-1 text-xs">{c.mode}</span>}
      {c.duration_weeks && <span className="rounded-full bg-cream px-3 py-1 text-xs">{c.duration_weeks} สัปดาห์</span>}
      {c.price != null && <span className="rounded-full bg-cream px-3 py-1 text-xs">{c.price.toLocaleString()} {c.currency}</span>}
    </div>
  </article>;
}
