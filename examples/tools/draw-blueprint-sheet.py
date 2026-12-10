"""Draw Blueprint's background picture: a sheet of cobalt drafting paper with a fine and a coarse
grid, a few construction drawings in white line (a circle with its centre lines, arcs, a hexagon,
dimension lines with arrows) and a title block. Everything is drawn here, in code.

    python3 examples/tools/draw-blueprint-sheet.py examples/blueprint/sheet.webp

It lives here, not in examples/blueprint/, because a theme folder holds only what its gary-theme.json lists.
Needs Pillow (not part of the site)."""
import math, sys
from PIL import Image, ImageDraw, ImageFilter

W, H = 1920, 1200
S = 2  # drawn at twice the size, then scaled down for clean lines
BG = (12, 42, 91)
im = Image.new("RGB", (W * S, H * S), BG)
d = ImageDraw.Draw(im, "RGBA")

def line(p, q, a=60, w=1):
    d.line([(p[0] * S, p[1] * S), (q[0] * S, q[1] * S)], fill=(225, 238, 255, a), width=w * S)

# paper grain: faint diagonal hatching
for x in range(-H, W, 6):
    line((x, 0), (x + H, H), a=5)
# the grid: 16 px fine, 80 px coarse
for x in range(0, W + 1, 16):
    line((x, 0), (x, H), a=14 if x % 80 else 34)
for y in range(0, H + 1, 16):
    line((0, y), (W, y), a=14 if y % 80 else 34)

def circle(cx, cy, r, a=120, w=1, dash=0):
    if not dash:
        d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], outline=(235, 244, 255, a), width=w * S)
        return
    n = int(2 * math.pi * r / dash)
    for i in range(0, n, 2):
        t0, t1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        line((cx + r * math.cos(t0), cy + r * math.sin(t0)), (cx + r * math.cos(t1), cy + r * math.sin(t1)), a=a, w=w)

def arrow(p, q, a=110):
    line(p, q, a=a)
    ang = math.atan2(q[1] - p[1], q[0] - p[0])
    for end, sgn in ((q, 1), (p, -1)):
        for da in (0.35, -0.35):
            tip = (end[0] - sgn * 12 * math.cos(ang + da), end[1] - sgn * 12 * math.sin(ang + da))
            line(end, tip, a=a)

# a big part, lower right: a flange with bolt holes and centre lines
cx, cy = 1460, 760
circle(cx, cy, 300, a=130, w=2)
circle(cx, cy, 210, a=95)
circle(cx, cy, 90, a=130, w=2)
circle(cx, cy, 255, a=70, dash=10)
for k in range(8):
    t = k * math.pi / 4 + math.pi / 8
    circle(cx + 255 * math.cos(t), cy + 255 * math.sin(t), 18, a=120)
for (a_, b_) in (((cx - 360, cy), (cx + 360, cy)), ((cx, cy - 360), (cx, cy + 360))):
    # a centre line: long dash, short dash
    x0, y0 = a_; x1, y1 = b_
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    t = 0
    while t < L:
        for seg in (28, 6):
            line((x0 + ux * t, y0 + uy * t), (x0 + ux * min(L, t + seg), y0 + uy * min(L, t + seg)), a=90)
            t += seg + 8
arrow((cx - 300, cy + 380), (cx + 300, cy + 380))
line((cx - 300, cy + 300), (cx - 300, cy + 395), a=60); line((cx + 300, cy + 300), (cx + 300, cy + 395), a=60)

# upper left: a hexagon nut in two views, and an arc study
hx, hy, hr = 330, 280, 120
pts = [(hx + hr * math.cos(math.pi / 6 + k * math.pi / 3), hy + hr * math.sin(math.pi / 6 + k * math.pi / 3)) for k in range(7)]
for p, q in zip(pts, pts[1:]):
    line(p, q, a=120, w=2)
circle(hx, hy, 104, a=80)
circle(hx, hy, 55, a=120, w=2)
for k in range(6):
    p = pts[k]
    line((p[0], hy + 190), (p[0], hy + 290), a=70)
line((hx - hr, hy + 190), (hx + hr, hy + 190), a=110, w=2); line((hx - hr, hy + 290), (hx + hr, hy + 290), a=110, w=2)
for k in range(5):
    r = 90 + 34 * k
    box = [(760 - r) * S, (240 - r) * S, (760 + r) * S, (240 + r) * S]
    d.arc(box, 180, 270, fill=(235, 244, 255, 70 + 10 * k), width=S)
arrow((560, 60), (760, 60))

# a title block, lower left (lines only: the app's own text is on top of the picture)
bx, by = 40, 1040
for (p, q) in (((bx, by), (bx + 520, by)), ((bx, by + 120), (bx + 520, by + 120)), ((bx, by), (bx, by + 120)),
               ((bx + 520, by), (bx + 520, by + 120)), ((bx, by + 40), (bx + 520, by + 40)), ((bx + 340, by), (bx + 340, by + 120)),
               ((bx, by + 80), (bx + 340, by + 80))):
    line(p, q, a=110, w=1)

im = im.resize((W, H), Image.LANCZOS)
out = sys.argv[1]
im.save(out, "WEBP", quality=82, method=6)
print(out, im.size)
