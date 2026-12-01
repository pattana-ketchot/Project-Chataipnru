"""วาด ER Diagram เป็น SVG ขาวดำ — เส้นความสัมพันธ์เป็นเส้นเปล่า

ไม่มีสัญลักษณ์ตีนกาที่ปลายเส้นตามที่สั่ง จำนวนความสัมพันธ์
(cardinality / optionality) จึงเขียนเป็นตัวเลขไว้บนเส้นแทน

ทรงที่ใช้
  ตาราง   สี่เหลี่ยม หัวตารางเป็นชื่อตาราง มีเส้นคั่น แล้วไล่รายการคอลัมน์
  ป้ายขวา ข้อจำกัดของคอลัมน์ — PK / FK / NOT NULL / UNIQUE / NULL
  หมายเหตุ กรอบเส้นประ ข้อความชิดซ้าย
  เส้น     หักฉาก แต่ละเส้นใช้แนวตั้งคนละตำแหน่งเพื่อไม่ให้ทับกัน
"""
import io
import os

FONT = "Tahoma, 'Leelawadee UI', sans-serif"
HDR = 30            # ความสูงหัวตาราง
ROW = 23            # ความสูงแถวคอลัมน์
PAD = 9             # ขอบล่างของตาราง


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Table:
    def __init__(self, name, rows, x, y, w, hdr=HDR, row=ROW, pad=PAD):
        self.name, self.rows = name, rows
        self.x, self.y, self.w = x, y, w
        self.hdr, self.row = hdr, row
        self.h = hdr + row * len(rows) + pad

    @property
    def l(self): return self.x

    @property
    def r(self): return self.x + self.w

    @property
    def b(self): return self.y + self.h


class ER:
    def __init__(self, title, w, h, sub="", k=1.0):
        self.title, self.w, self.h = title, w, h
        # sub = บรรทัดที่สองของหัวข้อ · k = ตัวคูณขนาดตัวอักษรและความสูงแถว
        # ฉบับสไลด์ใช้ k มากกว่า 1 เพื่อให้อ่านจากท้ายห้องได้
        self.sub, self.k = sub, k
        self.tables = {}
        self.lay_line, self.lay_lab, self.lay_box = [], [], []

    def _t(self, x, y, s, size=13, weight="normal", anchor="start", dest=None):
        (self.lay_box if dest is None else dest).append(
            '<text x="%g" y="%g" font-family="%s" font-size="%g" '
            'font-weight="%s" text-anchor="%s" fill="#111">%s</text>'
            % (x, y, FONT, size, weight, anchor, esc(s)))

    # ── ตาราง ─────────────────────────────────────────────────────────
    # rows = [(ชื่อคอลัมน์ : ชนิด [— ค่าที่ยอมรับ], ข้อจำกัด), ...]
    def table(self, key, name, rows, x, y, w=440):
        k = self.k
        t = Table(name, rows, x, y, w, HDR * k, ROW * k, PAD * k)
        self.tables[key] = t
        self.lay_box.append('<rect x="%g" y="%g" width="%g" height="%g" '
                            'fill="#fff" stroke="#111" stroke-width="2"/>'
                            % (t.x, t.y, t.w, t.h))
        self.lay_box.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                            'stroke="#111" stroke-width="2"/>'
                            % (t.x, t.y + t.hdr, t.r, t.y + t.hdr))
        self._t(t.x + t.w / 2.0, t.y + 21 * k, name, 17 * k, "bold", "middle")
        for i, (txt, tag) in enumerate(rows):
            yy = t.y + t.hdr + i * t.row + 16 * k
            self._t(t.x + 12 * k, yy, txt, 15 * k)
            if tag:
                self._t(t.r - 12 * k, yy, tag, 13 * k, "bold", "end")
        return t

    # ── กรอบหมายเหตุ ──────────────────────────────────────────────────
    def note(self, x, y, w, title, lines, lh=20):
        k = self.k
        h = (14 + (24 if title else 0) + len(lines) * lh + 8) * k
        self.lay_box.append('<rect x="%g" y="%g" width="%g" height="%g" '
                            'fill="#fff" stroke="#111" stroke-width="1.4" '
                            'stroke-dasharray="7 4"/>' % (x, y, w, h))
        yy = y + 26 * k
        if title:
            self._t(x + 14 * k, yy, title, 16 * k, "bold")
            yy += 24 * k
        for ln in lines:
            self._t(x + 14 * k, yy, ln, 15 * k)
            yy += lh * k
        return h

    # ── สัญลักษณ์ปลายเส้นแบบ Crow's Foot ──────────────────────────────
    # out = ทิศที่ชี้ออกจากตาราง (+1 ไปทางขวา · -1 ไปทางซ้าย)
    #   one        ขีดสองขีด        = หนึ่งเดียว
    #   zero_one   ขีดกับวงกลม      = ไม่มีหรือมีหนึ่ง
    #   many       ตีนกากับขีด      = อย่างน้อยหนึ่ง
    #   zero_many  ตีนกากับวงกลม    = ไม่มีหรือมีหลาย
    def _foot(self, x, y, out, kind):
        k = self.k
        g = self.lay_box.append

        def line(x1, y1, x2, y2):
            g('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#111" '
              'stroke-width="1.6"/>' % (x1, y1, x2, y2))

        def bar(d):
            line(x + out * d * k, y - 9 * k, x + out * d * k, y + 9 * k)

        def circ(d):
            g('<circle cx="%g" cy="%g" r="%g" fill="#fff" stroke="#111" '
              'stroke-width="1.6"/>' % (x + out * d * k, y, 6 * k))

        def crow():
            tip = x + out * 18 * k
            for dy in (-9, 0, 9):
                line(tip, y, x, y + dy * k)

        if kind == "one":
            bar(9); bar(18)
        elif kind == "zero_one":
            bar(10); circ(23)
        elif kind == "many":
            crow(); bar(25)
        elif kind == "zero_many":
            crow(); circ(28)

    # ── เส้นความสัมพันธ์ ──────────────────────────────────────────────
    def link(self, a, b, label, mx, dy_a=0, dy_b=0, lab_x=None, lab_y=None,
             ca=None, cb=None):
        A, B = self.tables[a], self.tables[b]
        x1 = A.l if mx < A.l else A.r
        x2 = B.r if mx > B.r else B.l
        y1, y2 = A.y + dy_a, B.y + dy_b
        self.lay_line.append(
            '<path d="M %g %g L %g %g L %g %g L %g %g" fill="none" '
            'stroke="#111" stroke-width="1.5"/>'
            % (x1, y1, mx, y1, mx, y2, x2, y2))
        if ca:
            self._foot(x1, y1, 1 if x1 == A.r else -1, ca)
        if cb:
            self._foot(x2, y2, 1 if x2 == B.r else -1, cb)
        if label:
            self._label(label,
                        lab_x if lab_x is not None else (x2 + mx) / 2.0,
                        lab_y if lab_y is not None else y2 - 9)

    # ── เส้นอ้อม 5 ช่วง ────────────────────────────────────────────────
    # ใช้เมื่อต้องข้ามคอลัมน์กลาง เดินออกข้าง ลงมาที่ช่องว่าง yc แล้วค่อยข้าม
    # ไม่งั้นเส้นจะลอดใต้กล่องและดูเหมือนขาดหายไป
    def linkc(self, a, b, label, mx1, yc, mx2, dy_a=0, dy_b=0,
              lab_x=None, lab_y=None, ca=None, cb=None):
        A, B = self.tables[a], self.tables[b]
        x1 = A.l if mx1 < A.l else A.r
        x2 = B.r if mx2 > B.r else B.l
        y1, y2 = A.y + dy_a, B.y + dy_b
        self.lay_line.append(
            '<path d="M %g %g L %g %g L %g %g L %g %g L %g %g L %g %g" '
            'fill="none" stroke="#111" stroke-width="1.5"/>'
            % (x1, y1, mx1, y1, mx1, yc, mx2, yc, mx2, y2, x2, y2))
        if ca:
            self._foot(x1, y1, 1 if x1 == A.r else -1, ca)
        if cb:
            self._foot(x2, y2, 1 if x2 == B.r else -1, cb)
        if label:
            self._label(label,
                        lab_x if lab_x is not None else (mx1 + mx2) / 2.0,
                        lab_y if lab_y is not None else yc - 9 * self.k)

    # ── วางตารางเรียงเป็นคอลัมน์ ─────────────────────────────────────
    def column(self, x, y0, gap, items, w=440):
        """items = [(key, ชื่อตาราง, แถว), ...] คืนขอบล่างสุด"""
        y = y0
        for key, name, rows in items:
            t = self.table(key, name, rows, x, y, w)
            y = t.b + gap
        return y - gap

    # ── เส้นจากตารางกลางแผ่ออกไปหาหลายตาราง ───────────────────────────
    def fan(self, hub, spokes, gap_l, gap_r, side=1):
        """แจกช่องแนวตั้งและตำแหน่งป้ายให้เองเพื่อไม่ให้เส้นทับกัน

        spokes = [(key, label, ca, cb, dy_b), ...] เรียงตามลำดับบนลงล่าง
        gap_l / gap_r = ขอบซ้ายและขวาของช่องว่างที่ใช้เดินเส้น
        side = 1 เส้นออกทางขวาของ hub · -1 ออกทางซ้าย
        """
        H = self.tables[hub]
        n = len(spokes)
        span = gap_r - gap_l
        labx = (gap_l + gap_r) / 2.0
        for i, sp in enumerate(spokes):
            key, label, ca, cb = sp[0], sp[1], sp[2], sp[3]
            dy_b = sp[4] if len(sp) > 4 else None
            B = self.tables[key]
            frac = (i + 1.0) / (n + 1.0)
            mx = gap_l + span * (frac if side > 0 else 1 - frac)
            y1 = H.y + H.h * frac
            yb = dy_b if dy_b is not None else B.h / 2.0
            self.link(hub, key, label, mx, y1 - H.y, yb,
                      lab_x=labx, lab_y=y1 - 9 * self.k, ca=ca, cb=cb)

    # ── เส้นแนวตั้งล้วน ───────────────────────────────────────────────
    def vlink(self, a, b, label, x, lab_dx=0):
        A, B = self.tables[a], self.tables[b]
        self.lay_line.append('<line x1="%g" y1="%g" x2="%g" y2="%g" '
                             'stroke="#111" stroke-width="1.5"/>'
                             % (x, A.b, x, B.y))
        if label:
            self._label(label, x + lab_dx, (A.b + B.y) / 2.0 + 4)

    def _label(self, text, lx, ly):
        k = self.k
        wd = (len(text) * 7.9 + 16) * k
        self.lay_lab.append('<rect x="%g" y="%g" width="%g" height="%g" '
                            'fill="#fff"/>'
                            % (lx - wd / 2.0, ly - 13 * k, wd, 18 * k))
        self._t(lx, ly, text, 14.5 * k, "normal", "middle", self.lay_lab)

    def svg(self):
        k = self.k
        head = ('<svg xmlns="http://www.w3.org/2000/svg" width="%g" '
                'height="%g" viewBox="0 0 %g %g">'
                '<rect width="100%%" height="100%%" fill="#fff"/>'
                % (self.w, self.h, self.w, self.h))
        t = ('<text x="%g" y="%g" font-family="%s" font-size="%g" '
             'font-weight="bold" text-anchor="middle" fill="#111">%s</text>'
             % (self.w / 2.0, 46 * k, FONT, 26 * k, esc(self.title)))
        if self.sub:
            t += ('<text x="%g" y="%g" font-family="%s" font-size="%g" '
                  'text-anchor="middle" fill="#333">%s</text>'
                  % (self.w / 2.0, 80 * k, FONT, 20 * k, esc(self.sub)))
        return (head + t + "".join(self.lay_line) + "".join(self.lay_lab)
                + "".join(self.lay_box) + "</svg>")

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        io.open(path, "w", encoding="utf-8", newline="\n").write(self.svg())
