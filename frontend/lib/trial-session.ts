/**
 * บัญชีชั่วคราวของหน้าทดลองระบบ (/match และ /compare)
 *
 * สองหน้านั้นมีไว้ให้กดลองได้ทันที ไม่ควรบังคับให้สมัครสมาชิกก่อนทุกครั้ง จึงสร้าง
 * บัญชีแบบใช้แล้วทิ้งให้เอง แล้วเอา token มาเรียก API ที่ต้องเข้าสู่ระบบ
 *
 * ทำไมเรียก fetch ตรงแทนที่จะใช้ lib/api.ts
 * ---------------------------------------
 * lib/api.ts ยิงไปที่ NEXT_PUBLIC_API_URL ซึ่งตั้งค่าแยกได้ ส่วนหน้าทดลองต้องผ่าน
 * พร็อกซี /api ของ Next เสมอ (ดูเหตุผลใน next.config.ts) การเปลี่ยนไปใช้ตัวนั้นจะ
 * เปลี่ยนปลายทางของคำขอ จึงคงเส้นทางเดิมไว้ตรงนี้
 */

/** สร้างบัญชีชั่วคราวแล้วคืน access token · ผู้เรียกเป็นคนจัดการข้อผิดพลาดเอง */
export async function createTrialToken(): Promise<string> {
  const email = `try-${Math.random().toString(36).slice(2, 8)}@example.com`;
  const body = JSON.stringify({ email, password: "password123" });
  const headers = { "Content-Type": "application/json" };
  await fetch("/api/auth/register", { method: "POST", headers, body });
  const response = await fetch("/api/auth/login", { method: "POST", headers, body });
  return (await response.json()).access_token;
}
