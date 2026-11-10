"use client";
/**
 * หน้าแรก — สลับเนื้อหาด้วย state ภายใน ไม่ใช่ route ของตัวเอง
 *
 * ไฟล์นี้ทำหน้าที่เดียวคือ **ตัดสินว่าจะแสดง view ไหนและใครเข้าถึงได้** ส่วนเนื้อหา
 * ของแต่ละ view อยู่ใน components/home/ แยกไฟล์ละหนึ่ง view
 *
 * ทำไมไม่แยกเป็น route จริง: แบบสอบถาม ผลลัพธ์ และบทสนทนาใช้ token กับสถานะที่คุย
 * ค้างไว้ร่วมกัน การย้ายไปเป็น route จะทำให้ทุกครั้งที่สลับหน้าต้องโหลดใหม่และเสีย
 * บทสนทนาที่ค้างอยู่ (ดูเหตุผลเพิ่มใน components/site-nav.tsx)
 */
import { useEffect, useState } from "react";
import { LogOut } from "lucide-react";
import { AdvisorChat } from "@/components/home/advisor-chat";
import { AuthForm } from "@/components/home/auth-form";
import { CourseList } from "@/components/home/course-list";
import { Landing } from "@/components/home/landing";
import { ProfileSurvey } from "@/components/home/profile-survey";
import { RecommendationList } from "@/components/home/recommendation-list";
import { SiteNav } from "@/components/site-nav";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

type View = "home" | "auth" | "survey" | "results" | "courses" | "chat";
const VIEWS: View[] = ["home", "auth", "survey", "results", "courses", "chat"];
/** view ที่ต้องเข้าสู่ระบบก่อน */
const GUARDED: View[] = ["survey", "chat"];
const TOKEN_KEY = "course_advisor_token";

/**
 * view ที่ขอมาทาง ?view= — คืน null ถ้าไม่ได้ระบุหรือระบุมาไม่ตรงกับที่มีจริง
 *
 * แถบเมนูบนหน้า /match กับ /compare กลับมาหน้านี้ด้วยลิงก์ จึงต้องบอกได้ว่าให้เปิด
 * ส่วนไหน ตรวจกับรายการที่มีจริงเสมอ ไม่เอาค่าจาก URL ไปตั้งเป็น state ตรงๆ
 */
function requestedView(): View | null {
  const raw = new URLSearchParams(window.location.search).get("view");
  return VIEWS.includes(raw as View) ? (raw as View) : null;
}

export default function App() {
  const [view, setView] = useState<View>("home");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const wanted = requestedView();
    const guard = (v: View | null) => v && setView(GUARDED.includes(v) ? "auth" : v);
    const saved = window.localStorage.getItem(TOKEN_KEY);
    if (!saved) { guard(wanted); return; }
    setToken(saved);
    api.me(saved)
      // ไม่มี ?view= แล้วเคยเข้าสู่ระบบไว้ ให้เปิดหน้าแชทเหมือนเดิม
      .then(u => { setUser(u); setView(wanted ?? "chat"); })
      .catch(() => { window.localStorage.removeItem(TOKEN_KEY); guard(wanted); });
  }, []);

  const navigate = (next: View) => { if (GUARDED.includes(next) && !token) setView("auth"); else setView(next); };
  const logout = () => { window.localStorage.removeItem(TOKEN_KEY); setToken(null); setUser(null); setView("home"); };

  return <main className="min-h-screen">
    <SiteNav
      active={view}
      onNavigate={v => navigate(v as View)}
      right={user
        /* ต้องระบุ text-ink เอง — ปุ่มพื้นขาวอยู่ในแถบเมนูที่ตั้ง text-white ไว้
           ถ้าปล่อยให้สืบทอดมา ตัวหนังสือจะขาวบนพื้นขาวจนหายไปทั้งปุ่ม */
        ? <button className="btn-secondary !px-4 !py-2 text-ink" onClick={logout}><LogOut size={16}/>ออกจากระบบ</button>
        : <button className="btn-secondary !px-4 !py-2 text-ink" onClick={() => setView("auth")}>เข้าสู่ระบบ</button>}
    />
    {view === "home" && <Landing onStart={() => navigate("survey")} onCourses={() => navigate("courses")}/>}
    {view === "auth" && <AuthForm onSuccess={(t, u) => { window.localStorage.setItem(TOKEN_KEY, t); setToken(t); setUser(u); setView("survey"); }}/>}
    {view === "survey" && token && <ProfileSurvey token={token} onDone={() => setView("results")}/>}
    {view === "results" && token && <RecommendationList token={token} onChat={() => setView("chat")}/>}
    {view === "courses" && <CourseList/>}
    {view === "chat" && token && <AdvisorChat token={token} name={user?.full_name ?? "คุณ"}/>}
  </main>;
}
