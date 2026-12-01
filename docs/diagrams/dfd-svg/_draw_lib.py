"""วาดแผนภาพการไหลของข้อมูลเป็น SVG — ฉบับปรับรูปแบบเพื่อการนำเสนอ

ทรงที่ใช้
  ผู้ใช้และระบบภายนอก  สี่เหลี่ยมธรรมดา
  กระบวนการ            สี่เหลี่ยมมุมมน มีเส้นแบ่งช่องหมายเลขด้านบน
  แหล่งเก็บข้อมูล      สี่เหลี่ยมปิด มีช่องเล็กด้านซ้ายใส่รหัส D

การจัดวาง  คอลัมน์ซ้าย = ผู้ใช้ · กลาง = กระบวนการ · ขวา = แหล่งข้อมูลและระบบภายนอก
เส้นเดินแบบหักฉาก แต่ละเส้นใช้แนวตั้งคนละตำแหน่งเพื่อไม่ให้ทับกัน
"""
import io
import os

FONT = "Tahoma, 'Leelawadee UI', sans-serif"
TITLE = "แผนภาพกระแสข้อมูล (Data Flow Diagram)"

# ชื่อหัวข้อย่อยไทย–อังกฤษ ใช้ชุดเดียวกับไฟล์ Mermaid ใน mermaid-present
EN = {
    "แผนภาพบริบทของระบบ": "Context Diagram",
    "ส่วนแสดงหลักสูตร ข่าว และอาชีพ": "Catalog, News and Careers",
    "ส่วนตอบคำถามด้วย AI": "AI Question Answering",
    "ส่วนแนะนำสาขา": "Programme Recommendation",
    "ส่วนเปรียบเทียบสาขา": "Programme Comparison",
    "ส่วนผู้ดูแล": "Administration",
    "งานปฏิบัติการ — การนำเข้าและเผยแพร่": "Operations — Ingestion and Publishing",
}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Box:
    def __init__(self, kind, code, text, x, y, w, h):
        self.kind, self.code, self.text = kind, code, text
        self.x, self.y, self.w, self.h = x, y, w, h

    @property
    def l(self): return self.x

    @property
    def r(self): return self.x + self.w

    @property
    def cy(self): return self.y + self.h / 2.0


class Diagram:
    GAP = 26

    def __init__(self, subtitle, w, h):
        self.sub, self.w, self.h = subtitle, w, h
        self.b, self.boxes = [], {}
        # plain = True คือไม่แสดงรหัส P / D ในภาพ
        # กระบวนการเหลือแต่ชื่อ แหล่งเก็บข้อมูลยังเป็นกรอบปิดแต่ไม่มีช่องรหัส
        self.plain = False
        self.lay_line, self.lay_lab = [], []

    # ── ข้อความ ───────────────────────────────────────────────────────
    def _t(self, x, y, s, size=15, w="normal", anchor="middle"):
        self.b.append('<text x="%g" y="%g" font-family="%s" font-size="%g" '
                      'font-weight="%s" text-anchor="%s" fill="#111">%s</text>'
                      % (x, y, FONT, size, w, anchor, esc(s)))

    def _lines(self, cx, cy, txt, size=15, lh=19, w="normal"):
        ls = txt.split("|")
        y0 = cy - (len(ls) - 1) * lh / 2.0 + size * 0.35
        for i, l in enumerate(ls):
            self._t(cx, y0 + i * lh, l, size, w)

    # ── รูปทรง ────────────────────────────────────────────────────────
    def ext(self, key, text, x, y, w=210, h=70):
        self.b.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff" '
                      'stroke="#111" stroke-width="2"/>' % (x, y, w, h))
        self._lines(x + w / 2.0, y + h / 2.0, text)
        self.boxes[key] = Box("ext", "", text, x, y, w, h)

    def proc(self, key, code, text, x, y, w=250, h=104):
        self.b.append('<rect x="%g" y="%g" width="%g" height="%g" rx="16" ry="16" '
                      'fill="#fff" stroke="#111" stroke-width="2"/>' % (x, y, w, h))
        if self.plain:
            self._lines(x + w / 2.0, y + h / 2.0, text, 15, 19)
        else:
            self.b.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                          'stroke-width="2"/>' % (x, y + 32, x + w, y + 32))
            self._t(x + w / 2.0, y + 22, code, 15, "bold")
            self._lines(x + w / 2.0, y + 32 + (h - 32) / 2.0, text, 14, 18)
        self.boxes[key] = Box("proc", code, text, x, y, w, h)

    def store(self, key, code, text, x, y, w=290, h=66, cell=54):
        self.b.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff" '
                      'stroke="#111" stroke-width="2"/>' % (x, y, w, h))
        if self.plain:
            self._lines(x + w / 2.0, y + h / 2.0, text, 14, 18)
        else:
            self.b.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                          'stroke-width="2"/>' % (x + cell, y, x + cell, y + h))
            self._t(x + cell / 2.0, y + h / 2.0 + 5, code, 14, "bold")
            self._lines(x + cell + (w - cell) / 2.0, y + h / 2.0, text, 13.5, 17)
        self.boxes[key] = Box("store", code, text, x, y, w, h)

    # ── เส้นข้อมูล ────────────────────────────────────────────────────
    def link(self, a, b, label, midx=None, dy_a=0, dy_b=0, lab_dy=-9):
        A, B = self.boxes[a], self.boxes[b]
        if A.r <= B.l:
            x1, x2 = A.r, B.l
        else:
            x1, x2 = A.l, B.r
        y1, y2 = A.cy + dy_a, B.cy + dy_b
        mx = midx if midx is not None else (x1 + x2) / 2.0
        pts = [(x1, y1), (mx, y1), (mx, y2), (x2, y2)]
        d = " ".join(("M %g %g" if i == 0 else "L %g %g") % p for i, p in enumerate(pts))
        self.lay_line.append('<path d="%s" fill="none" stroke="#111" '
                             'stroke-width="1.6" marker-end="url(#ah)"/>' % d)
        if label:
            ls = label.split("|")
            # วางป้ายบนช่วงแนวนอนฝั่งกล่องที่ไม่ใช่กระบวนการ
            # แต่ละกล่องอยู่คนละแถว ป้ายจึงไม่ทับกัน
            if A.kind != "proc":
                lx, ly = (x1 + mx) / 2.0, y1 + lab_dy
            elif B.kind != "proc":
                lx, ly = (mx + x2) / 2.0, y2 + lab_dy
            else:
                lx, ly = mx, (y1 + y2) / 2.0 + lab_dy
            wd = max(len(l) for l in ls) * 7.4 + 14
            # กันไม่ให้ป้ายล้ำเข้าไปใต้กล่องปลายทาง
            if A.kind != "proc" and A.r <= B.l:
                lx = max(lx, A.r + wd / 2.0 + 10)
            if B.kind != "proc" and A.r <= B.l:
                lx = min(lx, B.l - wd / 2.0 - 10)
            if A.kind != "proc" and A.r > B.l:
                lx = min(lx, A.l - wd / 2.0 - 10)
            if B.kind != "proc" and A.r > B.l:
                lx = max(lx, B.r + wd / 2.0 + 10)
            keep = len(self.b)
            self.b.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff"/>'
                          % (lx - wd / 2.0, ly - 15 * len(ls) + 3, wd, 17 * len(ls)))
            for i, l in enumerate(ls):
                self._t(lx, ly - 15 * (len(ls) - 1 - i), l, 12.5)
            self.lay_lab.extend(self.b[keep:])
            del self.b[keep:]

    def svg(self):
        head = ('<svg xmlns="http://www.w3.org/2000/svg" width="%g" height="%g" '
                'viewBox="0 0 %g %g">' % (self.w, self.h, self.w, self.h))
        defs = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path d="M 0 0 L 10 5 L 0 10 z" fill="#111"/></marker></defs>')
        t = ('<rect width="100%%" height="100%%" fill="#fff"/>'
             '<text x="%g" y="34" font-family="%s" font-size="19" font-weight="bold" '
             'text-anchor="middle" fill="#111">%s</text>'
             '<text x="%g" y="58" font-family="%s" font-size="15" '
             'text-anchor="middle" fill="#444">%s</text>'
             % (self.w / 2.0, FONT, esc(TITLE), self.w / 2.0, FONT,
                esc(self.sub + " (" + EN.get(self.sub, "") + ")")))
        return (head + defs + t + "".join(self.lay_line)
                + "".join(self.lay_lab) + "".join(self.b) + "</svg>")

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        io.open(path, "w", encoding="utf-8", newline="\n").write(self.svg())
