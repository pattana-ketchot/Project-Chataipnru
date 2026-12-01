"""เรนเดอร์ไฟล์ .mmd เป็น SVG และ PNG ด้วย Chrome headless

ใช้แทน @mermaid-js/mermaid-cli ซึ่งติดตั้งไม่ได้ในเครื่องนี้
ขั้นตอน
  1. ประกอบหน้า HTML ที่โหลด mermaid จาก cdnjs แล้ววาดไดอะแกรม
  2. รัน Chrome แบบ --dump-dom เพื่อดึง SVG ที่วาดเสร็จ และอ่านขนาดจริง
  3. รัน Chrome อีกรอบแบบ --screenshot ตามขนาดนั้น แล้วตัดขอบที่เกิน

ข้อควรระวังเดิมสองข้อยังใช้
  Chrome ไม่วาดแถวล่างสุดถ้าตั้งความสูงหน้าต่างเท่าภาพพอดี จึงเผื่อแล้วตัด
  Chrome คืนค่ากลับมาก่อนเขียนไฟล์เสร็จ ต้องรอให้ขนาดไฟล์นิ่ง
"""
import glob
import io
import json
import os
import re
import struct
import subprocess
import sys
import time
import zlib

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/") + "/"
MERMAID = "https://cdnjs.cloudflare.com/ajax/libs/mermaid/11.4.1/mermaid.min.js"
SCALE = 2
PAD = 160
PROFILE = os.environ.get("TEMP", "C:/Windows/Temp") + "/chrome-mmd"

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<style>html,body{margin:0;padding:0;background:#fff}
#out{display:inline-block}
#out svg{display:block;background:#fff}</style>
<script src="%s"></script></head><body><div id="out"></div>
<script>
const SRC = %s;
mermaid.initialize({startOnLoad:false, securityLevel:'loose',
                    er:{useMaxWidth:false}, flowchart:{useMaxWidth:false}});
(async () => {
  try {
    const {svg} = await mermaid.render('g', SRC);
    document.getElementById('out').innerHTML = svg;
    const s = document.querySelector('#out svg');
    const b = s.getBBox();
    const w = Math.ceil(s.width.baseVal.value || b.width);
    const h = Math.ceil(s.height.baseVal.value || b.height);
    s.setAttribute('width', w); s.setAttribute('height', h);
    document.title = 'SIZE ' + w + ' ' + h;
  } catch (e) { document.title = 'ERR ' + e.message; }
})();
</script></body></html>"""


def chrome(args, timeout=180):
    return subprocess.run([CHROME, "--headless=new", "--disable-gpu",
                           "--no-sandbox", "--hide-scrollbars",
                           "--user-data-dir=" + PROFILE,
                           "--virtual-time-budget=20000"] + args,
                          capture_output=True, timeout=timeout)


def _chunk(typ, data):
    return (struct.pack(">I", len(data)) + typ + data
            + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))


def crop(path, kw, kh):
    """ตัด PNG ให้เหลือ kw x kh พิกเซลมุมบนซ้าย"""
    d = io.open(path, "rb").read()
    i, idat = 8, b""
    while i < len(d):
        ln = struct.unpack(">I", d[i:i + 4])[0]
        typ, dat = d[i + 4:i + 8], d[i + 8:i + 8 + ln]
        if typ == b"IHDR":
            w, h, bd, ct, cm, fl, il = struct.unpack(">IIBBBBB", dat)
        elif typ == b"IDAT":
            idat += dat
        i += 12 + ln
    kw, kh = min(kw, w), min(kh, h)
    if (kw, kh) == (w, h):
        return
    raw = zlib.decompress(idat)
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[ct] * (bd // 8)
    stride, out = w * bpp, bytearray()
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        f = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        for x in range(stride):              # คลายตัวกรองให้เป็นพิกเซลดิบ
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        if y < kh:
            out += b"\x00" + bytes(line[:kw * bpp])
        prev = line
    io.open(path, "wb").write(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", kw, kh, bd, ct, cm, fl, il))
        + _chunk(b"IDAT", zlib.compress(bytes(out), 9))
        + _chunk(b"IEND", b""))


ok = fail = 0
targets = sys.argv[1:] or sorted(glob.glob(HERE + "*.mmd"))
for mmd in targets:
    name = os.path.basename(mmd)[:-4]
    src = io.open(mmd, encoding="utf-8").read()
    html = HERE + "_r_" + name + ".html"
    io.open(html, "w", encoding="utf-8", newline="\n").write(
        PAGE % (MERMAID, json.dumps(src, ensure_ascii=False)))

    dom = chrome(["--dump-dom", "file:///" + html]).stdout.decode(
        "utf-8", "replace")
    m = re.search(r"<title>SIZE (\d+) (\d+)</title>", dom)
    if not m:
        e = re.search(r"<title>ERR ([^<]*)</title>", dom)
        print("  %-16s ล้มเหลว — %s" % (name, e.group(1) if e else "ไม่ได้ขนาด"))
        fail += 1
        os.remove(html)
        continue
    w, h = int(m.group(1)), int(m.group(2))

    svg = re.search(r'(<svg [^>]*id="g"[^>]*>.*?</svg>)', dom, re.S)
    if svg:
        io.open(HERE + name + ".svg", "w", encoding="utf-8",
                newline="\n").write(svg.group(1))

    png = HERE + name + ".png"
    if os.path.exists(png):
        os.remove(png)
    chrome(["--force-device-scale-factor=%d" % SCALE,
            "--default-background-color=FFFFFFFF",
            "--window-size=%d,%d" % (w, h + PAD),
            "--screenshot=" + png.replace("/", "\\"),
            "file:///" + html])
    last, stable = -1, 0
    for _ in range(40):
        if os.path.exists(png):
            sz = os.path.getsize(png)
            if sz > 0 and sz == last:
                stable += 1
                if stable >= 2:
                    break
            else:
                stable = 0
            last = sz
        time.sleep(0.25)
    os.remove(html)

    if os.path.exists(png) and os.path.getsize(png) > 2000:
        crop(png, w * SCALE, h * SCALE)
        print("  %-16s %dx%d -> %d ไบต์"
              % (name, w * SCALE, h * SCALE, os.path.getsize(png)))
        ok += 1
    else:
        print("  %-16s ล้มเหลวตอนถ่ายภาพ" % name)
        fail += 1

print()
print("สำเร็จ", ok, "ไฟล์ · ล้มเหลว", fail, "ไฟล์")
