/** ป้ายกำกับคู่กับช่องกรอก — ใช้คลาส .label กับ .field ที่ globals.css ตั้งไว้ */
export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label><span className="label">{label}</span>{children}</label>;
}
