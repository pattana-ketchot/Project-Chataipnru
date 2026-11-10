"use client";
/** ผลแนะนำจากแบบสอบถาม — เรียก /recommend ครั้งเดียวตอนเปิดหน้า */
import { useEffect, useState } from "react";
import { MessageCircle } from "lucide-react";
import { Empty } from "@/components/feedback";
import { ApiError, api } from "@/lib/api";
import { translateError } from "@/lib/errors";
import type { Recommendation } from "@/lib/types";

export function RecommendationList({ token, onChat }: { token: string; onChat(): void }) {
  const [items, setItems] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.recommend(token, "")
      .then(r => setItems(r.recommendations))
      .catch(err => setError(err instanceof ApiError ? translateError(err) : "ยังวิเคราะห์ไม่ได้ กรุณาตรวจสอบว่าระบบ AI พร้อมทำงาน"))
      .finally(() => setLoading(false));
  }, [token]);

  return <section className="mx-auto max-w-5xl px-5 py-10">
    <p className="text-sm font-bold text-sage">ผลการวิเคราะห์</p>
    <h1 className="mt-2 text-4xl font-black">หลักสูตรที่เหมาะกับคุณ</h1>
    <p className="mt-2 text-ink/55">จัดอันดับจากโปรไฟล์และเงื่อนไขที่คุณกรอก พร้อมเหตุผลประกอบ</p>
    {/* ระหว่างรอใช้ข้อความของตัวเอง ไม่ใช่ Loading กลาง เพราะขั้นนี้ใช้เวลานานกว่าปกติมาก */}
    {loading
      ? <div role="status" className="panel mt-8 grid min-h-64 place-items-center p-8 text-center text-ink/55">กำลังค้นหาและวิเคราะห์หลักสูตร…<br/><span className="mt-2 block text-sm">ขั้นตอนนี้ใช้เวลาสักครู่</span></div>
      : error
        ? <Empty text={error}/>
        : items.length === 0
          ? <Empty text="ยังไม่พบหลักสูตรที่ตรงกับเงื่อนไข ลองปรับแบบสอบถามแล้วส่งใหม่"/>
          : <div className="mt-8 space-y-4">
              {items.map((r, i) => <article key={r.course.id} className="panel p-6">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="text-xs font-black text-sage">อันดับ {i + 1} · {r.course.code ?? r.course.provider ?? "หลักสูตร"}</p>
                    <h2 className="mt-1 text-xl font-black">{r.course.title}</h2>
                  </div>
                  <span className="shrink-0 rounded-full bg-lime px-3 py-1 text-sm font-black">{Math.round(r.score * 100)}%</span>
                </div>
                <p className="mt-3 text-sm leading-6 text-ink/65">{r.rationale}</p>
              </article>)}
            </div>}
    <button className="btn-primary mt-8" onClick={onChat}><MessageCircle size={18}/>สอบถามเพิ่มเติมกับที่ปรึกษา</button>
  </section>;
}
