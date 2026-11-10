/**
 * แปลข้อผิดพลาดจาก API เป็นข้อความที่ผู้ใช้ทั่วไปอ่านรู้เรื่อง
 *
 * แยกจาก `message()` ของหน้า /crawl-review โดยตั้งใจ — หน้านั้นเป็นเครื่องมือของ
 * ผู้ดูแลและต้องอธิบายเรื่องสิทธิ์ (401/403) คนละแบบกับที่บอกผู้ใช้ทั่วไป
 */
import { ApiError } from "@/lib/api";

export function translateError(e: ApiError): string {
  if (e.status === 401) return "อีเมลหรือรหัสผ่านไม่ถูกต้อง";
  if (e.status === 409) return "อีเมลนี้ถูกใช้งานแล้ว";
  if (e.status === 429) return "ส่งคำขอบ่อยเกินไป กรุณารอสักครู่";
  return e.message;
}
