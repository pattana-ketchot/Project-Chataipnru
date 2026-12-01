"""แปลง SVG เป็น PNG ด้วย Chrome headless

สองเรื่องที่ต้องระวัง ทั้งสองเคยทำให้ได้ภาพขาด
  1. เปิดไฟล์ SVG ตรง ๆ Chrome ใส่ขอบของตัวเอง จึงห่อด้วยหน้า HTML ที่ไม่มีขอบ
  2. ถ้าตั้งความสูงหน้าต่างเท่าภาพพอดี แถวล่างสุดจะไม่ถูกวาด (วัดได้ว่าหายจริง)
     จึงเผื่อความสูงไว้แล้วค่อยตัด PNG กลับให้เท่าขนาดจริง
  3. Chrome คืนค่ากลับมาก่อนเขียนไฟล์เสร็จ ต้องรอให้ขนาดไฟล์นิ่ง
"""
import glob
import io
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
SCALE = 3          # ความละเอียด 2 เท่า ให้คมบนสไลด์
PAD = 160          # ความสูงที่เผื่อไว้แล้วตัดทิ้ง
PROFILE = os.environ.get("TEMP", "C:/Windows/Temp") + "/chrome-svg-shot"


def _chunk(typ, data):
    return (struct.pack(">I", len(data)) + typ + data
            + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))


def crop_height(path, keep):
    """ตัด PNG ให้เหลือ keep แถวบน แล้วเขียนทับไฟล์เดิม"""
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
    if keep >= h:
        return
    raw = zlib.decompress(idat)
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[ct] * (bd // 8)
    stride = w * bpp
    out = raw[:keep * (stride + 1)]
    png = (b"\x89PNG\r\n\x1a\n"
           + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, keep, bd, ct, cm, fl, il))
           + _chunk(b"IDAT", zlib.compress(out, 9))
           + _chunk(b"IEND", b""))
    io.open(path, "wb").write(png)


ok = fail = 0
for svg in sorted(glob.glob(HERE + "*.svg")):
    name = os.path.basename(svg)[:-4]
    png = HERE + name + ".png"
    head = io.open(svg, encoding="utf-8").read(400)
    m = re.search(r'width="(\d+)"\s+height="(\d+)"', head)
    if not m:
        print("  ข้าม (อ่านขนาดไม่ได้)", name)
        continue
    w, h = int(m.group(1)), int(m.group(2))

    if os.path.exists(png):
        os.remove(png)
    wrap = HERE + "_shot_" + name + ".html"
    io.open(wrap, "w", encoding="utf-8", newline="\n").write(
        '<!doctype html><meta charset="utf-8">'
        '<style>html,body{margin:0;padding:0;background:#fff}'
        'img{display:block}</style>'
        '<img src="%s.svg" width="%d" height="%d">' % (name, w, h))
    subprocess.run([CHROME, "--headless=new", "--disable-gpu",
                    "--hide-scrollbars", "--no-sandbox",
                    "--user-data-dir=" + PROFILE,
                    "--force-device-scale-factor=%d" % SCALE,
                    "--default-background-color=FFFFFFFF",
                    "--window-size=%d,%d" % (w, h + PAD),
                    "--screenshot=" + png.replace("/", "\\"),
                    "file:///" + wrap], capture_output=True, timeout=120)
    os.remove(wrap)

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

    if os.path.exists(png) and os.path.getsize(png) > 2000:
        crop_height(png, h * SCALE)
        print("  %-22s %dx%d -> %d ไบต์"
              % (name, w * SCALE, h * SCALE, os.path.getsize(png)))
        ok += 1
    else:
        print("  %-22s ล้มเหลว" % name)
        fail += 1

print()
print("สำเร็จ", ok, "ไฟล์ · ล้มเหลว", fail, "ไฟล์")
