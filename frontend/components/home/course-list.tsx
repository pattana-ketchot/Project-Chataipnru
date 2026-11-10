"use client";
/** รายการหลักสูตรทั้งหมดพร้อมช่องค้นหา — กรองในเครื่องจากรายการที่โหลดมาแล้ว */
import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { CourseCard } from "@/components/course-card";
import { Empty, Loading } from "@/components/feedback";
import { api } from "@/lib/api";
import type { Course } from "@/lib/types";

export function CourseList() {
  const [items, setItems] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    api.courses().then(setItems).catch(() => setError("โหลดหลักสูตรไม่ได้ กรุณาตรวจสอบการเชื่อมต่อ")).finally(() => setLoading(false));
  }, []);

  // ค้นจากชื่อ ผู้ให้บริการ และแท็กรวมกัน เพื่อให้พิมพ์คำไหนก็เจอโดยไม่ต้องเลือกช่องก่อน
  const shown = items.filter(c => `${c.title} ${c.provider ?? ""} ${c.tags.join(" ")}`.toLowerCase().includes(q.toLowerCase()));

  return <section className="mx-auto max-w-7xl px-5 py-10">
    <div className="flex flex-wrap items-end justify-between gap-5">
      <div>
        <p className="text-sm font-bold text-sage">คลังการเรียนรู้</p>
        <h1 className="mt-2 text-4xl font-black">สำรวจหลักสูตร</h1>
      </div>
      <label className="relative">
        <Search className="absolute left-4 top-3.5 text-ink/40" size={18}/>
        <input aria-label="ค้นหาหลักสูตร" className="field min-w-72 !pl-11" value={q} onChange={e => setQ(e.target.value)} placeholder="ค้นหาชื่อ ผู้ให้บริการ หรือแท็ก"/>
      </label>
    </div>
    {loading
      ? <Loading/>
      : error
        ? <Empty text={error}/>
        : shown.length === 0
          ? <Empty text="ไม่พบหลักสูตรที่ตรงกับคำค้น"/>
          : <div className="mt-8 grid gap-5 md:grid-cols-2 lg:grid-cols-3">{shown.map(c => <CourseCard key={c.id} course={c}/>)}</div>}
  </section>;
}
