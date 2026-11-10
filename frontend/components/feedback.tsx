/**
 * กล่องบอกสถานะว่าง ๆ ที่ใช้ซ้ำในหน้าแรก
 *
 * แยกจาก `Status` ของหน้า /crawl-review โดยตั้งใจ — สองหน้านั้นหน้าตาคนละแบบ
 * (ที่นี่อยู่ในกรอบ .panel ส่วนของผู้ดูแลเป็นข้อความเปล่ากลางหน้า) การยุบรวมกัน
 * จะเปลี่ยนหน้าตาของหน้าใดหน้าหนึ่ง
 */

/** กำลังโหลดข้อมูล — ยังไม่รู้ว่าจะมีผลลัพธ์หรือไม่ */
export function Loading() {
  return <div role="status" className="grid min-h-64 place-items-center text-sm text-ink/50">กำลังโหลด…</div>;
}

/** โหลดเสร็จแล้วแต่ไม่มีอะไรให้แสดง หรือโหลดไม่สำเร็จ */
export function Empty({ text }: { text: string }) {
  return <div className="panel mt-8 grid min-h-64 place-items-center p-8 text-center text-ink/55">{text}</div>;
}
