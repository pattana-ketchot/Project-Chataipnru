/**
 * ไอคอนประจำหลักสูตร เลือกจากคำในชื่อ
 *
 * เว็บของคณะใช้โลโก้ที่แต่ละสาขาออกแบบเอง ซึ่งเราไม่มีไฟล์และไม่ควรหยิบของเขามาใช้
 * จึงใช้ไอคอนกลางๆ ที่สื่อความหมายแทน ได้ผลใกล้เคียงกันคือแยกใบการ์ดออกจากกันได้
 * ตั้งแต่ยังไม่ทันอ่านชื่อ
 */
import { BookOpen, Calculator, ChefHat, Clapperboard, Cpu, FlaskConical, HeartPulse, Leaf, Microscope, Server, Sprout, Stethoscope, Utensils } from "lucide-react";

/**
 * คำในชื่อหลักสูตร → ไอคอน
 *
 * เรียงจากคำเฉพาะไปคำกว้าง เพราะชื่อหลายหลักสูตรมีคำกว้างปนอยู่ด้วย เช่น
 * "เทคโนโลยีสารสนเทศ" มีคำว่า "เทคโนโลยี" ที่หลักสูตรอื่นก็มี
 */
const PROGRAM_ICONS: [string, typeof Cpu][] = [
  ["แอนิเมชัน", Clapperboard], ["สารสนเทศ", Server], ["คอมพิวเตอร์", Cpu],
  ["คณิตศาสตร์", Calculator], ["เครื่องสำอาง", FlaskConical], ["แพทย์", Stethoscope],
  ["สุขภาพ", HeartPulse], ["อาหาร", Utensils], ["คหกรรม", ChefHat],
  ["เกษตร", Sprout], ["สิ่งแวดล้อม", Leaf], ["ชีวภาพ", Microscope],
];

/** ไอคอนของหลักสูตรนี้ — คืน BookOpen เมื่อไม่มีคำใดตรงเลย */
export function programIcon(title: string) {
  return PROGRAM_ICONS.find(([word]) => title.includes(word))?.[1] ?? BookOpen;
}
