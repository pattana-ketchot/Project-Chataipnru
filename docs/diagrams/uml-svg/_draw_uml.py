"""ตัววาด UML เป็น SVG ขาวดำ — ใช้กับ Use Case และ Activity Diagram

Use Case
  actor      รูปคนก้างปลา
  usecase    วงรี
  boundary   กรอบขอบเขตระบบ
  assoc      เส้นตรงไม่มีหัวลูกศร
  dashed     เส้นประหัวลูกศรโปร่ง พร้อมป้าย «include» หรือ «extend»

Activity
  lane       ช่องว่ายน้ำแนวตั้ง มีหัวช่อง
  start/end  วงกลมทึบ และวงกลมซ้อน
  action     สี่เหลี่ยมมุมมน
  decision   สี่เหลี่ยมข้าวหลามตัด
  flow       เส้นหักฉากหัวลูกศรทึบ
"""
import io
import os

FONT = "Tahoma, 'Leelawadee UI', sans-serif"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Canvas:
    def __init__(self, title, w, h, sub=""):
        self.title, self.sub, self.w, self.h = title, sub, w, h
        self.back, self.line, self.lab, self.shape = [], [], [], []

    # ── ข้อความ ───────────────────────────────────────────────────────
    def t(self, x, y, s, size=15, weight="normal", anchor="middle",
          dest=None, fill="#111"):
        (self.shape if dest is None else dest).append(
            '<text x="%g" y="%g" font-family="%s" font-size="%g" '
            'font-weight="%s" text-anchor="%s" fill="%s">%s</text>'
            % (x, y, FONT, size, weight, anchor, fill, esc(s)))

    def lines(self, cx, cy, txt, size=14, lh=18, dest=None):
        ls = txt.split("|")
        y0 = cy - (len(ls) - 1) * lh / 2.0 + size * 0.35
        for i, l in enumerate(ls):
            self.t(cx, y0 + i * lh, l, size, dest=dest)

    # ── Use Case ──────────────────────────────────────────────────────
    def actor(self, cx, cy, name, size=19):
        r, top = 13, cy - 46
        hy = top + r
        neck, hip = hy + r, hy + r + 34
        self.shape.append('<circle cx="%g" cy="%g" r="%g" fill="#fff" '
                          'stroke="#111" stroke-width="2"/>' % (cx, hy, r))
        for x1, y1, x2, y2 in [(cx, neck, cx, hip),
                               (cx - 22, neck + 12, cx + 22, neck + 12),
                               (cx, hip, cx - 18, hip + 30),
                               (cx, hip, cx + 18, hip + 30)]:
            self.shape.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                              'stroke="#111" stroke-width="2" '
                              'stroke-linecap="round"/>' % (x1, y1, x2, y2))
        self.t(cx, hip + 50, name, size, "bold")
        return (cx, neck + 12)

    def uc(self, cx, cy, text, rx=150, ry=30, size=17):
        self.shape.append('<ellipse cx="%g" cy="%g" rx="%g" ry="%g" '
                          'fill="#fff" stroke="#111" stroke-width="2"/>'
                          % (cx, cy, rx, ry))
        self.lines(cx, cy, text, size, 21)
        return {"cx": cx, "cy": cy, "rx": rx, "ry": ry}

    def boundary(self, x, y, w, h, name):
        self.back.append('<rect x="%g" y="%g" width="%g" height="%g" '
                         'fill="none" stroke="#111" stroke-width="1.6"/>'
                         % (x, y, w, h))
        self.back.append('<text x="%g" y="%g" font-family="%s" font-size="19" '
                         'font-weight="bold" text-anchor="middle" fill="#111">'
                         '%s</text>' % (x + w / 2.0, y + 30, FONT, esc(name)))

    def assoc(self, a, b):
        """เส้นเชื่อม actor กับ usecase — ตัดให้จบที่ขอบวงรี"""
        ax, ay = a if isinstance(a, tuple) else (a["cx"], a["cy"])
        bx = b["cx"] - b["rx"] if b["cx"] > ax else b["cx"] + b["rx"]
        self.line.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                         'stroke="#111" stroke-width="1.5"/>'
                         % (ax, ay, bx, b["cy"]))

    def dashed(self, a, b, kind="include", lab_dx=0, lab_dy=-8):
        """เส้นประจาก usecase a ไป b พร้อมป้าย «include» / «extend»"""
        if b["cx"] > a["cx"]:
            x1, x2 = a["cx"] + a["rx"], b["cx"] - b["rx"]
        else:
            x1, x2 = a["cx"] - a["rx"], b["cx"] + b["rx"]
        y1, y2 = a["cy"], b["cy"]
        self.line.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                         'stroke-width="1.4" stroke-dasharray="7 5" '
                         'marker-end="url(#open)"/>' % (x1, y1, x2, y2))
        mx, my = (x1 + x2) / 2.0 + lab_dx, (y1 + y2) / 2.0 + lab_dy
        txt = "«%s»" % kind
        wd = len(txt) * 8.8 + 12
        self.lab.append('<rect x="%g" y="%g" width="%g" height="17" '
                        'fill="#fff"/>' % (mx - wd / 2.0, my - 13, wd))
        self.t(mx, my, txt, 15.5, dest=self.lab)

    # ── Activity ──────────────────────────────────────────────────────
    def lane(self, x, y, w, h, name):
        self.back.append('<rect x="%g" y="%g" width="%g" height="%g" '
                         'fill="#fff" stroke="#111" stroke-width="1.6"/>'
                         % (x, y, w, h))
        self.back.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                         'stroke="#111" stroke-width="1.6"/>'
                         % (x, y + 44, x + w, y + 44))
        self.back.append('<text x="%g" y="%g" font-family="%s" font-size="20" '
                         'font-weight="bold" text-anchor="middle" fill="#111">'
                         '%s</text>' % (x + w / 2.0, y + 30, FONT, esc(name)))

    def start(self, cx, cy, r=13):
        self.shape.append('<circle cx="%g" cy="%g" r="%g" fill="#111"/>'
                          % (cx, cy, r))
        return {"cx": cx, "cy": cy, "w": r * 2, "h": r * 2}

    def end(self, cx, cy, r=14):
        self.shape.append('<circle cx="%g" cy="%g" r="%g" fill="#fff" '
                          'stroke="#111" stroke-width="2"/>' % (cx, cy, r))
        self.shape.append('<circle cx="%g" cy="%g" r="%g" fill="#111"/>'
                          % (cx, cy, r - 5))
        return {"cx": cx, "cy": cy, "w": r * 2, "h": r * 2}

    def action(self, cx, cy, text, w=270, h=62, size=16.5):
        self.shape.append('<rect x="%g" y="%g" width="%g" height="%g" rx="14" '
                          'ry="14" fill="#fff" stroke="#111" stroke-width="2"/>'
                          % (cx - w / 2.0, cy - h / 2.0, w, h))
        self.lines(cx, cy, text, size, 17)
        return {"cx": cx, "cy": cy, "w": w, "h": h}

    def decision(self, cx, cy, text, w=230, h=96, size=16):
        self.shape.append('<path d="M %g %g L %g %g L %g %g L %g %g Z" '
                          'fill="#fff" stroke="#111" stroke-width="2"/>'
                          % (cx, cy - h / 2.0, cx + w / 2.0, cy,
                             cx, cy + h / 2.0, cx - w / 2.0, cy))
        self.lines(cx, cy, text, size, 16)
        return {"cx": cx, "cy": cy, "w": w, "h": h}

    def flow(self, a, b, label="", via=None, lab_dx=0, lab_dy=-9,
             lab_x=None, lab_y=None):
        """เส้นทางเดิน — via คือจุดหักกลาง (x, y) ใส่ได้หลายจุด"""
        # ถ้ามีจุดหัก ให้เลือกขอบของรูปทรงจากทิศของจุดหักแรกและจุดหักสุดท้าย
        # ไม่ใช่ทิศของปลายทาง ไม่งั้นเส้นจะออกผิดด้านแล้วลากทแยง
        v = list(via) if via else []
        ref_a = {"cx": v[0][0], "cy": v[0][1]} if v else b
        ref_b = {"cx": v[-1][0], "cy": v[-1][1]} if v else a
        pts = [self._port(a, ref_a, True)] + v + [self._port(b, ref_b, False)]
        d = " ".join(("M %g %g" if i == 0 else "L %g %g") % p
                     for i, p in enumerate(pts))
        self.line.append('<path d="%s" fill="none" stroke="#111" '
                         'stroke-width="1.6" marker-end="url(#solid)"/>' % d)
        if label:
            mx = (lab_x if lab_x is not None
                  else (pts[0][0] + pts[-1][0]) / 2.0 + lab_dx)
            my = (lab_y if lab_y is not None
                  else (pts[0][1] + pts[-1][1]) / 2.0 + lab_dy)
            wd = len(label) * 9.2 + 16
            self.lab.append('<rect x="%g" y="%g" width="%g" height="17" '
                            'fill="#fff"/>' % (mx - wd / 2.0, my - 13, wd))
            self.t(mx, my, label, 16, dest=self.lab)

    @staticmethod
    def _port(n, other, out):
        """เลือกขอบของรูปทรงที่เส้นจะออกหรือเข้า

        จุดที่แตะขอบจะเลื่อนไปตามตำแหน่งของจุดหักที่กำหนดไว้ ไม่ใช่กึ่งกลางเสมอ
        ถ้าใช้กึ่งกลาง เส้นหลายเส้นที่เข้ากล่องเดียวกันจะมารวมที่จุดเดียวแล้ว
        กางออกเป็นพัด ซึ่งอ่านไม่ออกว่าเส้นไหนเป็นเส้นไหน
        """
        dx, dy = other["cx"] - n["cx"], other["cy"] - n["cy"]
        m = 10          # กันไม่ให้จุดแตะเลื่อนไปจนถึงมุมกล่อง
        if abs(dy) >= abs(dx):
            lo, hi = n["cx"] - n["w"] / 2.0 + m, n["cx"] + n["w"] / 2.0 - m
            x = min(max(other["cx"], lo), hi)
            return (x, n["cy"] + (n["h"] / 2.0 if dy > 0 else -n["h"] / 2.0))
        lo, hi = n["cy"] - n["h"] / 2.0 + m, n["cy"] + n["h"] / 2.0 - m
        y = min(max(other["cy"], lo), hi)
        return (n["cx"] + (n["w"] / 2.0 if dx > 0 else -n["w"] / 2.0), y)

    # ── Architecture ──────────────────────────────────────────────────
    def box(self, cx, cy, text, w=380, h=90, size=19, bold_first=True):
        """กล่องสี่เหลี่ยมธรรมดา บรรทัดแรกเป็นตัวหนา"""
        self.shape.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff" '
                          'stroke="#111" stroke-width="2"/>'
                          % (cx - w / 2.0, cy - h / 2.0, w, h))
        ls = text.split("|")
        lh = size + 6
        y0 = cy - (len(ls) - 1) * lh / 2.0 + size * 0.35
        for i, l in enumerate(ls):
            wt = "bold" if (i == 0 and bold_first) else "normal"
            self.t(cx, y0 + i * lh, l, size if i == 0 else size - 2, wt)
        return {"cx": cx, "cy": cy, "w": w, "h": h}

    def group(self, x, y, w, h, label):
        """กรอบกลุ่มเส้นประ พร้อมป้ายชื่อมุมบนซ้าย"""
        self.back.append('<rect x="%g" y="%g" width="%g" height="%g" fill="none" '
                         'stroke="#111" stroke-width="1.5" '
                         'stroke-dasharray="9 6"/>' % (x, y, w, h))
        self.back.append('<text x="%g" y="%g" font-family="%s" font-size="23" '
                         'font-weight="bold" fill="#111">%s</text>'
                         % (x + 18, y + 34, FONT, esc(label)))

    # ── Sequence ──────────────────────────────────────────────────────
    def lifeline(self, cx, top, bottom, name, w=300, h=70):
        """หัวผู้ร่วมเหตุการณ์กับเส้นประแนวตั้ง คืนค่าแกน x ไว้ใช้ส่งข้อความ"""
        self.back.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff" '
                         'stroke="#111" stroke-width="2"/>'
                         % (cx - w / 2.0, top, w, h))
        self.lines(cx, top + h / 2.0, name, 18, 22, dest=self.back)
        self.back.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                         'stroke-width="1.3" stroke-dasharray="8 7"/>'
                         % (cx, top + h, cx, bottom))
        return cx

    def bar(self, cx, y1, y2, w=18):
        """แท่งแสดงช่วงที่ผู้ร่วมเหตุการณ์กำลังทำงาน"""
        self.shape.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#fff" '
                          'stroke="#111" stroke-width="1.6"/>'
                          % (cx - w / 2.0, y1, w, y2 - y1))

    def msg(self, x1, x2, y, text, dashed=False, no=None, size=16.5):
        """ข้อความระหว่างผู้ร่วมเหตุการณ์ — dashed ใช้กับข้อความตอบกลับ"""
        d = ' stroke-dasharray="8 6"' if dashed else ""
        off = 8 if x2 > x1 else -8
        self.line.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
                         'stroke-width="1.5"%s marker-end="url(#solid)"/>'
                         % (x1 + off, y, x2 - off, y, d))
        label = ("%d. %s" % (no, text)) if no else text
        self.lines((x1 + x2) / 2.0, y - 22, label, size, 21, dest=self.lab)

    def frame(self, x, y, w, h, label):
        """กรอบ alt / opt ครอบช่วงข้อความที่เป็นทางเลือก"""
        self.back.append('<rect x="%g" y="%g" width="%g" height="%g" fill="none" '
                         'stroke="#111" stroke-width="1.3" '
                         'stroke-dasharray="6 5"/>' % (x, y, w, h))
        tw = len(label) * 9.6 + 24
        self.back.append('<path d="M %g %g L %g %g L %g %g L %g %g Z" fill="#fff" '
                         'stroke="#111" stroke-width="1.3"/>'
                         % (x, y, x + tw, y, x + tw - 16, y + 32, x, y + 32))
        self.back.append('<text x="%g" y="%g" font-family="%s" font-size="17" '
                         'font-weight="bold" fill="#111">%s</text>'
                         % (x + 11, y + 23, FONT, esc(label)))

    # ── ออกไฟล์ ───────────────────────────────────────────────────────
    def svg(self):
        defs = ('<defs>'
                '<marker id="solid" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path d="M 0 0 L 10 5 L 0 10 z" fill="#111"/></marker>'
                '<marker id="open" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
                '<path d="M 0 0 L 10 5 L 0 10" fill="none" stroke="#111" '
                'stroke-width="1.4"/></marker></defs>')
        head = ('<svg xmlns="http://www.w3.org/2000/svg" width="%g" height="%g" '
                'viewBox="0 0 %g %g"><rect width="100%%" height="100%%" '
                'fill="#fff"/>' % (self.w, self.h, self.w, self.h))
        t = ('<text x="%g" y="46" font-family="%s" font-size="28" '
             'font-weight="bold" text-anchor="middle" fill="#111">%s</text>'
             % (self.w / 2.0, FONT, esc(self.title)))
        if self.sub:
            t += ('<text x="%g" y="82" font-family="%s" font-size="20" '
                  'text-anchor="middle" fill="#444">%s</text>'
                  % (self.w / 2.0, FONT, esc(self.sub)))
        return (head + defs + t + "".join(self.back) + "".join(self.line)
                + "".join(self.lab) + "".join(self.shape) + "</svg>")

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        io.open(path, "w", encoding="utf-8", newline="\n").write(self.svg())
