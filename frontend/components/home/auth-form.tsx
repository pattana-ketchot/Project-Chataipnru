"use client";
/** ฟอร์มเข้าสู่ระบบ/สมัครสมาชิกของหน้าแรก — ปุ่มเดียวสลับสองโหมดด้วย state ภายใน */
import { useState } from "react";
import { ApiError, api } from "@/lib/api";
import { translateError } from "@/lib/errors";
import type { User } from "@/lib/types";

export function AuthForm({ onSuccess }: { onSuccess(token: string, user: User): void }) {
  const [register, setRegister] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoading(true);
    setError("");
    const f = new FormData(e.currentTarget);
    try {
      // โหมดสมัคร: สร้างบัญชีก่อนแล้วเข้าสู่ระบบต่อด้วยรหัสเดิมทันที ผู้ใช้จึงไม่ต้องกรอกซ้ำ
      if (register) await api.register({ email: String(f.get("email")), password: String(f.get("password")), full_name: String(f.get("name")) });
      const pair = await api.login(String(f.get("email")), String(f.get("password")));
      const u = await api.me(pair.access_token);
      onSuccess(pair.access_token, u);
    } catch (err) {
      setError(err instanceof ApiError ? translateError(err) : "เชื่อมต่อระบบไม่ได้ กรุณาตรวจสอบ Backend");
    } finally {
      setLoading(false);
    }
  }

  return <section className="mx-auto max-w-md px-5 py-16">
    <div className="panel p-7 md:p-10">
      <p className="text-sm font-bold text-sage">ยินดีต้อนรับ</p>
      <h1 className="mt-2 text-3xl font-black">{register ? "สร้างบัญชี" : "เข้าสู่ระบบ"}</h1>
      <p className="mt-2 text-sm text-ink/55">{register ? "เริ่มค้นหาหลักสูตรที่เหมาะกับคุณ" : "กลับมาวางแผนการเรียนของคุณต่อ"}</p>
      {error && <div role="alert" className="mt-5 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      <form className="mt-7 space-y-4" onSubmit={submit}>
        {register && <label><span className="label">ชื่อ</span><input className="field" name="name" autoComplete="name"/></label>}
        <label><span className="label">อีเมล</span><input className="field" name="email" type="email" autoComplete="email" required/></label>
        <label><span className="label">รหัสผ่าน</span><input className="field" name="password" type="password" minLength={8} autoComplete={register ? "new-password" : "current-password"} required/><span className="mt-1 block text-xs text-ink/45">อย่างน้อย 8 ตัวอักษร</span></label>
        <button className="btn-primary w-full" disabled={loading}>{loading ? "กำลังดำเนินการ…" : register ? "สมัครสมาชิก" : "เข้าสู่ระบบ"}</button>
      </form>
      <button className="mt-5 w-full text-sm font-bold text-sage" onClick={() => { setRegister(!register); setError(""); }}>{register ? "มีบัญชีแล้ว? เข้าสู่ระบบ" : "ยังไม่มีบัญชี? สมัครสมาชิก"}</button>
    </div>
  </section>;
}
