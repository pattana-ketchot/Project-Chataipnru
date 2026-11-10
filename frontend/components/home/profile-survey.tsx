"use client";
/**
 * แบบสอบถามโปรไฟล์ของหน้าแรก
 *
 * โหลดโปรไฟล์เดิมมาเติมให้ก่อน แล้วบันทึกกลับเมื่อกดส่ง · งบประมาณกับรูปแบบการเรียน
 * ไม่ได้อยู่ในโปรไฟล์ แต่เก็บเป็น "ความต้องการ" แยกรายการ จึงมี state ของตัวเอง
 */
import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { Field } from "@/components/field";
import { Loading } from "@/components/feedback";
import { api } from "@/lib/api";
import type { Profile } from "@/lib/types";

const emptyProfile: Profile = { education_level: "", field_of_study: "", current_role: "", career_goal: "", skills: [], interests: [], language_preference: "th" };

export function ProfileSurvey({ token, onDone }: { token: string; onDone(): void }) {
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [budget, setBudget] = useState("");
  const [mode, setMode] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // โปรไฟล์ที่ยังไม่เคยกรอกจะได้ 404 — ถือว่าเริ่มจากฟอร์มเปล่า ไม่ใช่ข้อผิดพลาด
  useEffect(() => {
    api.profile(token).then(p => setProfile({ ...emptyProfile, ...p })).catch(() => {}).finally(() => setLoading(false));
  }, [token]);

  const update = (key: keyof Profile, value: string) => setProfile(p => ({ ...p, [key]: value }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api.saveProfile(token, profile);
      for (const [req_type, req_value] of [["budget", budget], ["learning_mode", mode]])
        if (req_value) await api.addRequirement(token, { req_type, req_value, priority: 4 });
      onDone();
    } catch {
      setError("บันทึกข้อมูลไม่สำเร็จ กรุณาลองใหม่");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loading/>;

  return <section className="mx-auto max-w-3xl px-5 py-10">
    <div className="mb-8">
      <span className="text-sm font-bold text-sage">ขั้นตอน 1 จาก 1</span>
      <h1 className="mt-2 text-4xl font-black">มารู้จักคุณให้มากขึ้น</h1>
      <p className="mt-2 text-ink/55">ข้อมูลนี้ช่วยให้คำแนะนำแม่นยำขึ้น และแก้ไขภายหลังได้</p>
    </div>
    <form className="panel grid gap-5 p-6 md:grid-cols-2 md:p-9" onSubmit={save}>
      {error && <div role="alert" className="md:col-span-2 rounded-xl bg-red-50 p-3 text-red-700">{error}</div>}
      <Field label="ระดับการศึกษา">
        <select className="field" value={profile.education_level ?? ""} onChange={e => update("education_level", e.target.value)}>
          <option value="">เลือกคำตอบ</option>
          <option>มัธยมศึกษา</option>
          <option>ปริญญาตรี</option>
          <option>ปริญญาโทขึ้นไป</option>
        </select>
      </Field>
      <Field label="สาขาที่เรียน">
        <input className="field" value={profile.field_of_study ?? ""} onChange={e => update("field_of_study", e.target.value)} placeholder="เช่น บริหารธุรกิจ"/>
      </Field>
      <Field label="อาชีพ/บทบาทปัจจุบัน">
        <input className="field" value={profile.current_role ?? ""} onChange={e => update("current_role", e.target.value)} placeholder="เช่น นักศึกษา, นักการตลาด"/>
      </Field>
      <Field label="รูปแบบการเรียน">
        <select className="field" value={mode} onChange={e => setMode(e.target.value)}>
          <option value="">ไม่จำกัด</option>
          <option value="online">ออนไลน์</option>
          <option value="onsite">เรียนในสถานที่</option>
          <option value="hybrid">ผสมผสาน</option>
        </select>
      </Field>
      <Field label="ทักษะที่มี (คั่นด้วยเครื่องหมายจุลภาค)">
        <input className="field" value={profile.skills.join(", ")} onChange={e => setProfile(p => ({ ...p, skills: e.target.value.split(",").map(x => x.trim()).filter(Boolean) }))} placeholder="Excel, Python, การนำเสนอ"/>
      </Field>
      <Field label="สิ่งที่สนใจ">
        <input className="field" value={profile.interests.join(", ")} onChange={e => setProfile(p => ({ ...p, interests: e.target.value.split(",").map(x => x.trim()).filter(Boolean) }))} placeholder="Data, Design, Business"/>
      </Field>
      <div className="md:col-span-2">
        <Field label="เป้าหมายด้านอาชีพ">
          <textarea className="field min-h-28" value={profile.career_goal ?? ""} onChange={e => update("career_goal", e.target.value)} placeholder="เล่าถึงงานหรือทักษะที่อยากไปให้ถึง"/>
        </Field>
      </div>
      <Field label="งบประมาณ">
        <input className="field" value={budget} onChange={e => setBudget(e.target.value)} placeholder="เช่น ไม่เกิน 10,000 บาท"/>
      </Field>
      <div className="flex items-end">
        <button className="btn-primary w-full" disabled={saving}>{saving ? "กำลังบันทึก…" : "บันทึกและดูคำแนะนำ"}<ArrowRight size={18}/></button>
      </div>
    </form>
  </section>;
}
