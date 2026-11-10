"use client";
/** หน้าสนทนา — คุยต่อเนื่องได้ผ่าน /chat โดยส่ง session_id กลับไปทุกครั้ง */
import { useEffect, useRef, useState } from "react";
import { ArrowRight, BookOpen, MessageCircle } from "lucide-react";
import { ApiError, chatStream, type ChatMeta } from "@/lib/api";
import { translateError } from "@/lib/errors";
import type { ChatTurn } from "@/lib/types";

const CHAT_SUGGESTIONS = ["หลักสูตรวิทยาการคอมพิวเตอร์เรียนอะไรบ้าง", "ต้องเรียนกี่หน่วยกิต", "จบไปทำงานอะไรได้บ้าง"];

export function AdvisorChat({ token, name }: { token: string; name: string }) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  // คำตอบที่กำลังทยอยมา ยังไม่จบ — เก็บแยกจาก turns เพื่อไม่ให้ประวัติมีเทิร์นที่ยังไม่สมบูรณ์
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  // เลื่อนลงล่างสุดทุกครั้งที่มีข้อความใหม่ ให้เหมือนแอปแชตทั่วไป
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [turns, loading, pending]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || loading) return;
    setInput(""); setError(""); setLoading(true); setPending("");
    setTurns(t => [...t, { role: "user", content: message }]);
    try {
      let meta: ChatMeta | null = null;
      let full = "";
      await chatStream(token, message, sessionId, {
        onMeta(m) { meta = m; setSessionId(m.session_id); },   // เทิร์นถัดไปจะคุยต่อในบทสนทนาเดิม
        onToken(t) { full += t; setPending(full); },
      });
      setTurns(t => [...t, { role: "assistant", content: full.trim(), citations: meta?.citations, inScope: meta?.in_scope }]);
    } catch (err) {
      setError(err instanceof ApiError ? translateError(err) : "ที่ปรึกษายังไม่พร้อม กรุณาลองใหม่");
    } finally {
      setLoading(false);
      setPending("");
    }
  }

  return <section className="mx-auto max-w-3xl px-5 py-10">
    <div className="mb-5 flex items-end justify-between gap-4">
      <div>
        <span className="inline-flex rounded-full bg-lime px-3 py-1 text-xs font-black">AI COURSE ADVISOR</span>
        <h1 className="mt-4 text-3xl font-black">สวัสดี {name}</h1>
        <p className="mt-1 text-sm text-ink/55">ถามเรื่องหลักสูตรของมหาวิทยาลัยได้เลย ถามต่อเนื่องได้</p>
      </div>
      {turns.length > 0 && <button className="btn-secondary !px-4 !py-2 shrink-0" onClick={() => { setTurns([]); setSessionId(null); setError(""); }}>เริ่มใหม่</button>}
    </div>

    <div className="panel flex h-[560px] flex-col overflow-hidden">
      <div className="flex items-center gap-3 border-b border-ink/10 px-6 py-4">
        <span className="grid h-9 w-9 place-items-center rounded-full bg-sage text-white"><MessageCircle size={18}/></span>
        <div><strong>ที่ปรึกษาหลักสูตร</strong><p className="text-xs text-sage">ตอบจากเอกสารหลักสูตรจริง</p></div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-6" aria-live="polite">
        {turns.length === 0 && !loading && <div className="grid h-full place-items-center text-center text-ink/45">
          <div>
            <BookOpen className="mx-auto mb-3"/>
            <p>เริ่มถามได้เลย เช่น</p>
            <div className="mt-4 space-y-2">{CHAT_SUGGESTIONS.map(s => <button key={s} onClick={() => send(s)} className="block w-full rounded-2xl border border-ink/10 bg-white px-4 py-2.5 text-left text-sm text-ink/75 hover:border-sage">{s}</button>)}</div>
          </div>
        </div>}

        {turns.map((t, i) => <div key={i} className={t.role === "user" ? "flex justify-end" : "flex justify-start"}>
          <div className={t.role === "user"
            ? "max-w-[80%] rounded-2xl rounded-br-sm bg-ink px-4 py-3 text-sm leading-6 text-white"
            : "max-w-[85%] rounded-2xl rounded-bl-sm bg-cream px-4 py-3 text-sm leading-6"}>
            <p className="whitespace-pre-wrap">{t.content}</p>
            {/* แสดงที่มาของคำตอบ เพื่อให้ผู้ใช้ตรวจสอบย้อนกลับไปยังเอกสารได้ */}
            {t.role === "assistant" && t.inScope && t.citations && t.citations.length > 0 && <details className="mt-3 border-t border-ink/10 pt-2">
              <summary className="cursor-pointer text-xs font-bold text-sage">อ้างอิงจากเอกสาร {t.citations.length} รายการ</summary>
              <ul className="mt-2 space-y-1 text-xs text-ink/55">
                {t.citations.map(c => <li key={c.chunk_id}>{c.course_title}{c.page_number ? ` — หน้า ${c.page_number}` : ""}</li>)}
              </ul>
            </details>}
          </div>
        </div>)}

        {/* ระหว่างรอ: ก่อนตัวอักษรแรกมาถึงบอกว่ากำลังค้นอยู่ พอเริ่มมาแล้วแสดงข้อความจริงเลย */}
        {loading && <div className="flex justify-start"><div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-cream px-4 py-3 text-sm leading-6 text-ink/55">
          {pending
            ? <p className="whitespace-pre-wrap text-ink">{pending}<span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-sage align-text-bottom"/></p>
            : "กำลังค้นเอกสารและเรียบเรียงคำตอบ…"}
        </div></div>}
        {error && <div role="alert" className="rounded-2xl bg-red-50 p-4 text-sm text-red-700">{error}</div>}
        <div ref={endRef}/>
      </div>

      <form onSubmit={e => { e.preventDefault(); send(input); }} className="flex gap-2 border-t border-ink/10 p-4">
        <input aria-label="คำถามถึงที่ปรึกษา" className="field" value={input} onChange={e => setInput(e.target.value)} maxLength={1000} disabled={loading} placeholder="เช่น หลักสูตรเทคโนโลยีสารสนเทศเรียนอะไรบ้าง"/>
        <button aria-label="ส่งคำถาม" className="btn-primary !px-4" disabled={loading || !input.trim()}><ArrowRight size={19}/></button>
      </form>
    </div>
  </section>;
}
