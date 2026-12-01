"""วาดแผนภาพยูสเคสเป็น SVG — actor เป็นรูปคนก้างปลาแบบ UML

ทรงที่ใช้
  actor      รูปคนก้างปลา หัวเป็นวงกลม ลำตัว แขน ขา ชื่ออยู่ใต้รูป
  use case   วงรี
  ขอบเขตระบบ สี่เหลี่ยมโปร่ง ชื่อระบบอยู่มุมซ้ายบน
  ความสัมพันธ์ เส้นตรงไม่มีหัวลูกศร ตามแบบ association ของ UML

ชื่อภาพด้านบนเป็นไทยและอังกฤษในบรรทัดเดียว
"""
import io
import os

FONT = "Tahoma, 'Leelawadee UI', sans-serif"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class UseCase:
    def __init__(self, title, w, h):
        self.title, self.w, self.h = title, w, h
        self.lines, self.shapes = [], []

    # ── ข้อความ ───────────────────────────────────────────────────────
    def _t(self, x, y, s, size=14, weight="normal", fill="#111"):
        self.shapes.append(
            '<text x="%g" y="%g" font-family="%s" font-size="%g" '
            'font-weight="%s" text-anchor="middle" fill="%s">%s</text>'
            % (x, y, FONT, size, weight, fill, esc(s)))

    # ── รูปคนก้างปลา ──────────────────────────────────────────────────
    # (cx, cy) คือจุดกลางลำตัว ใช้เป็นจุดต่อเส้นด้วย
    def actor(self, cx, cy, name):
        r = 13                      # รัศมีหัว
        top = cy - 46               # ยอดหัว
        hy = top + r                # จุดกลางหัว
        neck = hy + r               # คอ
        hip = neck + 34             # เอว
        s = ['<circle cx="%g" cy="%g" r="%g" fill="#fff" stroke="#111" '
             'stroke-width="2"/>' % (cx, hy, r)]
        for x1, y1, x2, y2 in [
                (cx, neck, cx, hip),                      # ลำตัว
                (cx - 22, neck + 12, cx + 22, neck + 12),  # แขน
                (cx, hip, cx - 18, hip + 30),              # ขาซ้าย
                (cx, hip, cx + 18, hip + 30)]:             # ขาขวา
            s.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                     'stroke-width="2" stroke-linecap="round"/>'
                     % (x1, y1, x2, y2))
        self.shapes.extend(s)
        self._t(cx, hip + 50, name, 15, "bold")
        return (cx, neck + 12)      # ต่อเส้นที่ระดับแขน

    # ── วงรี ──────────────────────────────────────────────────────────
    def uc(self, cx, cy, text, rx=158, ry=31):
        self.shapes.append('<ellipse cx="%g" cy="%g" rx="%g" ry="%g" '
                           'fill="#fff" stroke="#111" stroke-width="2"/>'
                           % (cx, cy, rx, ry))
        self._t(cx, cy + 5, text, 14.5)
        return (cx - rx, cy)

    # ── ขอบเขตระบบ ────────────────────────────────────────────────────
    def boundary(self, x, y, w, h, name):
        self.shapes.insert(0, '<rect x="%g" y="%g" width="%g" height="%g" '
                              'fill="none" stroke="#111" stroke-width="1.6"/>'
                              % (x, y, w, h))
        self.shapes.insert(1, '<text x="%g" y="%g" font-family="%s" '
                              'font-size="15" font-weight="bold" fill="#111">'
                              '%s</text>' % (x + 16, y + 26, FONT, esc(name)))

    # ── เส้นความสัมพันธ์ ──────────────────────────────────────────────
    def link(self, a, b):
        self.lines.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                          'stroke="#111" stroke-width="1.5"/>'
                          % (a[0], a[1], b[0], b[1]))

    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="%g" '
                'height="%g" viewBox="0 0 %g %g">'
                '<rect width="100%%" height="100%%" fill="#fff"/>'
                '<text x="%g" y="40" font-family="%s" font-size="20" '
                'font-weight="bold" text-anchor="middle" fill="#111">%s</text>'
                % (self.w, self.h, self.w, self.h, self.w / 2.0, FONT,
                   esc(self.title))
                + "".join(self.lines) + "".join(self.shapes) + "</svg>")

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        io.open(path, "w", encoding="utf-8", newline="\n").write(self.svg())
