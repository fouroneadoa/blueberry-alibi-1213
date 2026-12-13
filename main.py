#!/usr/bin/env python3
"""Mabel's Bakery: a perfectly innocent cat, one blueberry pie, no alibi.
Pure stdlib. Renders at 2048x2048, box-downsamples to 1024x1024 PNG."""
import math, os, random, struct, zlib

S = 2                 # supersample factor
W = 1024 * S
RNG = random.Random(1213)

def C(hexs):
    h = hexs.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

_BLEND_CACHE = {}

def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(x0)); x1 = min(W, int(x1))
        if x1 <= x0:
            return
        i = (y * W + x0) * 3
        self.buf[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)

    def span_a(self, y, x0, x1, col, a):
        if y < 0 or y >= W or a <= 0:
            return
        x0 = max(0, int(x0)); x1 = min(W, int(x1))
        if x1 <= x0:
            return
        buf = self.buf
        key = (col, round(a, 3))
        tables = _BLEND_CACHE.get(key)
        if tables is None:
            ia = 1.0 - a
            tables = tuple(bytes(int(v * ia + col[ch] * a) for v in range(256))
                           for ch in range(3))
            _BLEND_CACHE[key] = tables
        i = (y * W + x0) * 3; j = (y * W + x1) * 3
        seg = bytes(buf[i:j])
        buf[i:j:3] = seg[0::3].translate(tables[0])
        buf[i + 1:j:3] = seg[1::3].translate(tables[1])
        buf[i + 2:j:3] = seg[2::3].translate(tables[2])

    def rect(self, x, y, w, h, col):
        x0, x1 = int(x * S), int((x + w) * S)
        for yy in range(int(y * S), int((y + h) * S)):
            self.span(yy, x0, x1, col)

    def rect_a(self, x, y, w, h, col, a):
        x0, x1 = int(x * S), int((x + w) * S)
        for yy in range(int(y * S), int((y + h) * S)):
            self.span_a(yy, x0, x1, col, a)

    def vgrad(self, x, y, w, h, top, bot):
        x0, x1 = int(x * S), int((x + w) * S)
        y0, y1 = int(y * S), int((y + h) * S)
        for yy in range(y0, y1):
            t = (yy - y0) / max(1, y1 - y0 - 1)
            self.span(yy, x0, x1, mix(top, bot, t))

    def ellipse(self, cx, cy, rx, ry, col, a=1.0):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        y0, y1 = int(cy - ry), int(cy + ry) + 1
        for yy in range(y0, y1):
            dy = (yy + 0.5 - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            if a >= 1:
                self.span(yy, cx - dx, cx + dx, col)
            else:
                self.span_a(yy, cx - dx, cx + dx, col, a)

    def circle(self, cx, cy, r, col, a=1.0):
        self.ellipse(cx, cy, r, r, col, a)

    def poly(self, pts, col, a=1.0):
        P = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in P]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(P)
        for yy in range(y0, y1):
            yc = yy + 0.5
            xs = []
            for i in range(n):
                x1, y1e = P[i]; x2, y2e = P[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    xs.append(x1 + (yc - y1e) / (y2e - y1e) * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                if a >= 1:
                    self.span(yy, xs[i], xs[i + 1], col)
                else:
                    self.span_a(yy, xs[i], xs[i + 1], col, a)

    def line(self, p1, p2, width, col, a=1.0):
        x1, y1 = p1; x2, y2 = p2
        d = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(d / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, col, a)

    def path(self, pts, width, col, a=1.0, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            self.line(seq[i], seq[i + 1], width, col, a)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, a=1.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
        self.path(pts, width, col, a)

    def rrect(self, x, y, w, h, r, col, a=1.0):
        self.rect(x + r, y, w - 2 * r, h, col) if a >= 1 else self.rect_a(x + r, y, w - 2 * r, h, col, a)
        self.rect(x, y + r, w, h - 2 * r, col) if a >= 1 else self.rect_a(x, y + r, w, h - 2 * r, col, a)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col, a)

    def blob_pts(self, cx, cy, rx, ry, wob=0.0, seed=1, n=64, flat=0.0):
        rnd = random.Random(seed)
        ph = [rnd.uniform(0, 6.28) for _ in range(3)]
        pts = []
        for i in range(n):
            t = 2 * math.pi * i / n
            k = 1 + wob * (0.5 * math.sin(3 * t + ph[0]) + 0.3 * math.sin(5 * t + ph[1])
                           + 0.2 * math.sin(8 * t + ph[2]))
            x = cx + rx * k * math.cos(t)
            y = cy + ry * k * math.sin(t)
            if flat and y > cy + ry * flat:
                y = cy + ry * flat + (y - cy - ry * flat) * 0.25
            pts.append((x, y))
        return pts

    def blob(self, cx, cy, rx, ry, col, a=1.0, wob=0.0, seed=1, flat=0.0):
        self.poly(self.blob_pts(cx, cy, rx, ry, wob, seed, flat=flat), col, a)

    def outline(self, pts, width, col, a=1.0):
        self.path(pts, width, col, a, closed=True)

# ---- stroke font: unit box x 0..0.7, y 0..1 (top..bottom) ----
FONT = {
 'A': [[(0,1),(.35,0),(.7,1)], [(.16,.62),(.54,.62)]],
 'B': [[(0,0),(0,1)], [(0,0),(.42,0),(.58,.14),(.58,.34),(.42,.48),(0,.48)],
       [(0,.48),(.46,.48),(.62,.63),(.62,.86),(.46,1),(0,1)]],
 'E': [[(.62,0),(0,0),(0,1),(.62,1)], [(0,.5),(.5,.5)]],
 'F': [[(.62,0),(0,0),(0,1)], [(0,.48),(.48,.48)]],
 'G': [[(.64,.22),(.48,.04),(.24,.02),(.06,.2),(.02,.5),(.06,.8),(.24,.98),(.5,.98),(.66,.82),(.66,.56),(.42,.56)]],
 'I': [[(.35,0),(.35,1)], [(.12,0),(.58,0)], [(.12,1),(.58,1)]],
 'K': [[(0,0),(0,1)], [(.62,0),(0,.52)], [(.18,.38),(.66,1)]],
 'L': [[(0,0),(0,1),(.62,1)]],
 'M': [[(0,1),(0,0),(.35,.55),(.7,0),(.7,1)]],
 'O': [[(.35,0),(.58,.06),(.68,.3),(.68,.7),(.58,.94),(.35,1),(.12,.94),(.02,.7),(.02,.3),(.12,.06),(.35,0)]],
 'P': [[(0,1),(0,0),(.44,0),(.62,.16),(.62,.38),(.44,.54),(0,.54)]],
 'R': [[(0,1),(0,0),(.44,0),(.62,.16),(.62,.38),(.44,.54),(0,.54)], [(.36,.54),(.66,1)]],
 'S': [[(.62,.16),(.46,.02),(.2,.04),(.06,.2),(.1,.4),(.3,.5),(.52,.58),(.64,.74),(.56,.94),(.34,1),(.1,.94),(.04,.82)]],
 'T': [[(0,0),(.7,0)], [(.35,0),(.35,1)]],
 'U': [[(0,0),(0,.72),(.12,.94),(.35,1),(.58,.94),(.7,.72),(.7,0)]],
 'Y': [[(0,0),(.35,.44),(.7,0)], [(.35,.44),(.35,1)]],
 "'": [[(.2,0),(.1,.24)]],
 ' ': [],
}

def _adv(ch, size):
    return size * (0.48 if ch == "'" else 0.82)

def text_w(txt, size):
    return sum(_adv(ch, size) for ch in txt) - size * 0.12

def draw_text(cv, cx, y, size, col, txt, width=None):
    w = width or max(2.2, size * 0.15)
    x = cx - text_w(txt, size) / 2
    for ch in txt.upper():
        for stroke in FONT.get(ch, []):
            pts = [(x + px * size, y + py * size) for px, py in stroke]
            if len(pts) > 1:
                cv.path(pts, w, col)
        x += _adv(ch, size)

def pawprint(cv, cx, cy, s, col, a=1.0, ang=0.0):
    ca, sa = math.cos(ang), math.sin(ang)
    def rot(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
    px, py = rot(0, 0.22 * s)
    cv.ellipse(px, py, 0.52 * s, 0.42 * s, col, a)
    for dx, dy, r in ((-0.62, -0.28, 0.24), (-0.22, -0.52, 0.26),
                      (0.22, -0.52, 0.26), (0.62, -0.28, 0.24)):
        tx, ty = rot(dx * s, dy * s)
        cv.circle(tx, ty, r * s, col, a)

# ---------------- scene helpers ----------------
INK = C('#6b3d22'); PURPLE = C('#4b1d7a'); PURPLE_D = C('#2e0f4e')
PURPLE_L = C('#8a4fc0'); CREAM = C('#fff3dd'); TERRA = C('#c65b3a')
TEAL = C('#3f7d74'); GOLD = C('#f2b95e')

def berry(cv, x, y, r):
    cv.circle(x, y, r, C('#5b2a8c'))
    cv.circle(x - r * 0.35, y - r * 0.4, r * 0.32, C('#a97fd4'), 0.85)
    cv.circle(x + r * 0.25, y + r * 0.3, r * 0.22, C('#351257'))

def jar(cv, x, y, w, h, content, label):
    cv.rrect(x, y, w, h, 12, C('#f6e3bb'))
    cv.rrect(x + 5, y + h * 0.34, w - 10, h * 0.6, 9, content)
    cv.rrect(x - 3, y - 12, w + 6, 18, 7, TERRA)
    cv.line((x + 11, y + 14), (x + 11, y + h * 0.4), 5, C('#ffffff'), 0.55)
    cv.rrect(x + 4, y + h * 0.42, w - 8, 30, 5, C('#fff8e8'))
    draw_text(cv, x + w / 2, y + h * 0.42 + 7, 15, INK, label)

def loaf(cv, x, y, w):
    cv.blob(x, y, w / 2, w * 0.3, C('#d9903f'), wob=0.03, seed=int(x))
    cv.blob(x - w * 0.08, y - w * 0.1, w * 0.36, w * 0.18, C('#eda855'), wob=0.03, seed=int(y))
    for dx in (-0.22, 0, 0.22):
        cv.line((x + dx * w - 9, y - w * 0.16), (x + dx * w + 9, y - w * 0.02), 5, C('#fff0d0'), 0.8)

def background(cv):
    cv.vgrad(0, 0, 1024, 640, C('#f9df9e'), C('#f0c078'))
    # wallpaper dots, far layer paler
    for gy in range(28, 600, 52):
        for gx in range(24 + (gy // 52 % 2) * 26, 1024, 52):
            cv.circle(gx, gy, 4, C('#e8b96e'), 0.55)
    cv.rect(0, 528, 1024, 84, C('#c96f4a'))
    cv.rect(0, 528, 1024, 10, C('#a85434'))
    for gx in range(40, 1024, 92):
        cv.line((gx, 542), (gx, 606), 5, C('#a85434'), 0.6)
    # window, upper left: golden afternoon
    cv.rrect(34, 44, 308, 384, 18, C('#8a4f2c'))
    cv.rrect(52, 62, 272, 348, 12, C('#ffe9a8'))
    cv.vgrad(52, 62, 272, 348, C('#fff3c0'), C('#ffc978'))
    cv.circle(138, 150, 52, C('#fff8d8'))
    cv.circle(138, 150, 38, C('#ffdf7e'))
    cv.blob(128, 398, 92, 46, C('#d98e4e'), wob=0.05, seed=7)
    cv.blob(272, 404, 74, 40, C('#c47a3e'), wob=0.05, seed=9)
    cv.rect(34, 410, 308, 18, C('#8a4f2c'))
    for bx, by in ((228, 128), (268, 104), (300, 140)):
        cv.arc(bx - 13, by, 13, 8, 3.4, 5.9, 4, INK)
        cv.arc(bx + 13, by, 13, 8, 3.4, 5.9, 4, INK)
    cv.rect(180, 62, 14, 348, C('#8a4f2c'))
    cv.rect(52, 226, 272, 14, C('#8a4f2c'))
    # curtains
    for side, x0 in ((0, 34), (1, 342)):
        pts = [(x0, 44), (x0 + (66 if side == 0 else -66), 44)]
        for i in range(7):
            t = i / 6
            pts.append((x0 + (58 - 34 * t) * (1 if side == 0 else -1), 44 + 330 * t))
        pts.append((x0, 392))
        cv.poly(pts, TERRA)
        for i in range(4):
            cv.line((x0 + (14 + i * 13) * (1 if side == 0 else -1), 58),
                    (x0 + (10 + i * 6) * (1 if side == 0 else -1), 360), 5, C('#a85434'), 0.7)
    cv.rect(24, 420, 328, 20, C('#8a4f2c'))
    # sun rays slanting right-down (one light direction)
    cv.poly([(90, 90), (330, 120), (760, 640), (430, 640)], C('#fff0b0'), 0.13)
    cv.poly([(70, 250), (320, 300), (640, 640), (330, 640)], C('#fff0b0'), 0.10)
    # hanging sign
    cv.line((560, 0), (560, 52), 5, INK); cv.line((820, 0), (820, 52), 5, INK)
    cv.rrect(468, 50, 444, 118, 20, C('#7c4a2a'))
    cv.rrect(480, 62, 420, 94, 14, C('#96603a'))
    draw_text(cv, 690, 74, 44, C('#ffeec2'), "MABEL'S")
    draw_text(cv, 690, 126, 26, GOLD, "B A K E R Y")
    # shelves right with named jars + loaves (far layer)
    for sy in (300, 424):
        cv.rect(452, sy, 540, 16, C('#8a4f2c'))
        cv.rect(452, sy + 16, 540, 7, C('#6f3d20'))
    jar(cv, 452, 196, 86, 104, C('#fff6e0'), 'FLOUR')
    jar(cv, 544, 200, 82, 100, C('#ffffff'), 'SUGAR')
    jar(cv, 668, 196, 104, 104, C('#5b2a8c'), 'BERRIES')
    loaf(cv, 852, 268, 140); loaf(cv, 954, 274, 96)
    jar(cv, 482, 330, 80, 94, C('#e8a15c'), 'OATS')
    # cake stand + small cakes on lower shelf
    cv.ellipse(660, 392, 86, 16, TEAL); cv.rect(652, 392, 16, 26, TEAL)
    cv.ellipse(660, 422, 42, 9, TEAL)
    for dx, col in ((-44, C('#f6c6d8')), (0, C('#fff3dd')), (44, C('#c9a0e8'))):
        cv.rrect(660 + dx - 26, 348, 52, 42, 9, col)
        berry(cv, 660 + dx, 344, 11)
    loaf(cv, 862, 392, 150); loaf(cv, 962, 398, 88)
    cv.rrect(66, 452, 118, 70, 8, C('#7c4a2a'))
    cv.rrect(76, 462, 98, 50, 5, C('#fff8e8'))
    berry(cv, 112, 492, 17); berry(cv, 140, 486, 14); berry(cv, 126, 504, 12)
    cv.blob(150, 470, 18, 8, TEAL, wob=0.1, seed=4)
    # wall clock, hands only (no decorative numbers)
    cv.circle(408, 300, 46, C('#fff8e8')); cv.arc(408, 300, 46, 46, 0, 6.29, 9, TERRA)
    cv.line((408, 300), (408, 268), 7, INK); cv.line((408, 300), (434, 312), 7, INK)
    cv.circle(408, 300, 7, TERRA)

def counter(cv):
    cv.vgrad(0, 604, 1024, 340, C('#b57a48'), C('#8a552f'))
    for i, gx in enumerate(range(-160, 1200, 150)):
        cv.line((gx, 944), (512 + (gx - 512) * 0.72, 604), 6, C('#6f3d20'), 0.55)
    for gy in (664, 742, 838):
        cv.line((0, gy), (1024, gy), 4, C('#6f3d20'), 0.35)
    rnd = random.Random(44)
    for _ in range(46):
        x, y = rnd.uniform(20, 1000), rnd.uniform(630, 925)
        cv.arc(x, y, rnd.uniform(26, 70), 7, 0.15, 2.9, 3, C('#7c4a2a'), 0.4)
    cv.rect(0, 600, 1024, 12, C('#96603a'))
    # checker-tile counter front
    for row in range(2):
        for colx in range(16):
            col = C('#fff3dd') if (row + colx) % 2 == 0 else TERRA
            cv.rect(colx * 64, 944 + row * 40, 64, 40, col)
    cv.rect(0, 944, 1024, 8, C('#6f3d20'))
    # warm light pool on counter, left
    cv.ellipse(300, 760, 380, 150, C('#ffdf8e'), 0.22)

def pie(cv, cx, cy, rx, ry):
    # scalloped cloth under the dish
    for i in range(26):
        t = 2 * math.pi * i / 26
        cv.circle(cx + (rx + 34) * math.cos(t), cy + (ry + 26) * math.sin(t), 30, TERRA)
    cv.ellipse(cx, cy + 8, rx + 42, ry + 32, TERRA)
    cv.ellipse(cx, cy + 4, rx + 26, ry + 20, C('#e8e0c8'))
    for i in range(30):
        t = 2 * math.pi * i / 30
        cv.circle(cx + (rx + 8) * math.cos(t), cy + 6 + (ry + 8) * math.sin(t), 7, TEAL, 0.8)
    # long shadow to the right (sun from upper left)
    cv.ellipse(cx + rx * 0.42, cy + ry * 0.78, rx * 0.95, ry * 0.42, C('#4a2a14'), 0.30)
    # dish + crust
    cv.ellipse(cx, cy + 16, rx + 14, ry + 12, C('#7d8a8f'))
    cv.ellipse(cx, cy + 8, rx + 10, ry + 8, C('#c8d2d4'))
    cv.ellipse(cx, cy, rx, ry, C('#c47a2e'))
    for i in range(34):                       # crimped rim
        t = 2 * math.pi * i / 34
        x, y = cx + (rx - 20) * math.cos(t), cy + (ry - 16) * math.sin(t)
        cv.circle(x, y, ry * 0.145, C('#e09a42') if i % 2 else C('#d9903f'))
        cv.circle(x - 5, y - 6, ry * 0.07, GOLD, 0.8)
    cv.ellipse(cx, cy - 4, rx - 34, ry - 28, PURPLE)
    cv.ellipse(cx - rx * 0.18, cy - ry * 0.3, rx * 0.62, ry * 0.5, C('#5b2a8c'), 0.75)
    # glossy filling highlights
    cv.ellipse(cx - rx * 0.42, cy - ry * 0.42, rx * 0.3, ry * 0.16, C('#c9a0e8'), 0.5)
    cv.ellipse(cx + rx * 0.5, cy + ry * 0.34, rx * 0.2, ry * 0.11, C('#c9a0e8'), 0.4)
    # berries around the edge, centre kept clear for the paw print
    rnd = random.Random(9)
    for i in range(30):
        t = 2 * math.pi * i / 30 + rnd.uniform(-0.06, 0.06)
        rr = rnd.uniform(0.78, 0.92)
        berry(cv, cx + (rx - 44) * rr * math.cos(t), cy - 4 + (ry - 36) * rr * math.sin(t),
              rnd.uniform(13, 19))
    # THE paw print, pressed deep into the filling: pale displaced rim, dark pads
    s = ry * 0.92
    pawprint(cv, cx + 4, cy + 6, s, PURPLE_L, 0.95, ang=0.18)
    pawprint(cv, cx, cy - 2, s, PURPLE_D, 1.0, ang=0.18)
    pawprint(cv, cx - 3, cy - 6, s * 0.82, C('#3d145e'), 0.9, ang=0.18)
    # purple splatters on crust
    for dx, dy, r in ((-0.7, 0.55, 13), (0.62, -0.6, 11), (0.8, 0.3, 9), (-0.45, -0.72, 10)):
        cv.blob(cx + dx * rx, cy + dy * ry, r, r * 0.7, PURPLE, wob=0.25, seed=int(dx * 100 + 50))

def cat(cv, cx, base, scale=1.0):
    """Sitting bolt-upright, paws together, eyes serenely shut. Too calm."""
    u = scale
    def X(dx): return cx + dx * u
    def Y(dy): return base + dy * u
    # long shadow right-down
    cv.ellipse(X(120), Y(-18), 230 * u, 52 * u, C('#4a2a14'), 0.32)
    cv.poly([(X(-60), Y(-330)), (X(150), Y(-300)), (X(330), Y(-6)), (X(40), Y(-6))],
            C('#4a2a14'), 0.16)
    body = cv.blob_pts(cx, Y(-190), 178 * u, 205 * u, wob=0.015, seed=3, flat=0.86)
    # tail curling round the front, ginger stripes
    tail = [(X(150), Y(-120)), (X(215), Y(-60)), (X(190), Y(-14)),
            (X(90), Y(2)), (X(-30), Y(4)), (X(-120), Y(-8))]
    cv.path(tail, 52 * u, C('#f0d7ae'))
    cv.path(tail, 40 * u, CREAM)
    for tx, ty in ((205, -52), (168, -18), (96, -2), (8, 0)):
        cv.line((X(tx - 8), Y(ty - 20)), (X(tx + 10), Y(ty + 16)), 13 * u, C('#e8a15c'))
    cv.path(tail, 5 * u, INK, 0.55)
    # body with hand-drawn outline
    cv.poly(body, CREAM)
    cv.ellipse(X(88), Y(-185), 105 * u, 190 * u, C('#f0d7ae'), 0.75)   # shaded side
    cv.ellipse(X(-52), Y(-210), 92 * u, 150 * u, C('#fffaf0'), 0.9)    # lit side
    cv.blob(X(128), Y(-300), 58 * u, 74 * u, C('#e8a15c'), 0.85, wob=0.08, seed=5)  # ginger patch
    cv.outline(body, 6 * u, INK, 0.8)
    # haunches
    for sgn in (-1, 1):
        cv.ellipse(X(sgn * 138), Y(-72), 72 * u, 88 * u, CREAM)
        cv.arc(X(sgn * 138), Y(-72), 72 * u, 88 * u,
               2.6 if sgn < 0 else -0.6, 4.4 if sgn < 0 else 1.2, 5 * u, INK, 0.6)
    # chest tuft
    cv.poly([(X(-46), Y(-318)), (X(0), Y(-252)), (X(46), Y(-318)),
             (X(24), Y(-330)), (X(0), Y(-292)), (X(-24), Y(-330))], C('#fffaf0'))
    cv.ellipse(cx, Y(-128), 104 * u, 128 * u, C('#e8cf9f'), 0.55)
    # front legs: perfectly parallel, perfectly neat
    for sgn in (-1, 1):
        cv.rrect(X(sgn * 52) - 34 * u, Y(-238), 68 * u, 224 * u, 30 * u, CREAM)
        cv.rrect(X(sgn * 52) + (8 if sgn > 0 else -30) * u, Y(-238), 22 * u, 224 * u, 10 * u,
                 C('#f0d7ae'), 0.8)
        cv.line((X(sgn * 52 - 34), Y(-220)), (X(sgn * 52 - 34), Y(-40)), 5 * u, INK, 0.55)
        cv.line((X(sgn * 52 + 34), Y(-220)), (X(sgn * 52 + 34), Y(-40)), 5 * u, INK, 0.55)
        cv.arc(X(sgn * 52), Y(-30), 36 * u, 20 * u, 0.2, 2.94, 5 * u, INK, 0.5)
        cv.ellipse(X(sgn * 52), Y(-16), 44 * u, 26 * u, C('#fffaf0'))
        cv.arc(X(sgn * 52), Y(-16), 44 * u, 26 * u, 0.15, 2.99, 5 * u, INK, 0.65)
        for tx in (-16, 0, 16):
            cv.line((X(sgn * 52 + tx), Y(-34)), (X(sgn * 52 + tx), Y(-16)), 4 * u, INK, 0.6)
    # one front paw is purple. The other is spotless. She has no comment.
    cv.ellipse(X(-52), Y(-18), 40 * u, 22 * u, PURPLE, 0.88)
    for tx in (-70, -52, -34):
        cv.ellipse(X(tx), Y(-32), 12 * u, 9 * u, PURPLE_D)
    cv.circle(X(-84), Y(-6), 8 * u, PURPLE)
    # teal neckerchief
    cv.poly([(X(-86), Y(-352)), (X(86), Y(-352)), (X(0), Y(-262))], TEAL)
    cv.poly([(X(-86), Y(-352)), (X(86), Y(-352)), (X(0), Y(-262))], C('#35665e'), 0.35)
    for dx, dy in ((-40, -330), (0, -312), (40, -330), (-18, -292), (20, -294)):
        cv.circle(X(dx), Y(dy), 6 * u, C('#fff3dd'), 0.9)
    cv.circle(X(0), Y(-352), 17 * u, TERRA)
    # head
    hy = Y(-452)
    for sgn in (-1, 1):   # ears, pricked with total confidence
        ear = [(X(sgn * 118), hy - 62 * u), (X(sgn * 96), hy - 178 * u), (X(sgn * 22), hy - 112 * u)]
        cv.poly(ear, CREAM); cv.path(ear + [ear[0]], 6 * u, INK, 0.8)
        cv.poly([(X(sgn * 98), hy - 82 * u), (X(sgn * 88), hy - 148 * u), (X(sgn * 46), hy - 108 * u)],
                C('#f2a7b8'))
    head = cv.blob_pts(cx, hy, 148 * u, 128 * u, wob=0.012, seed=8)
    cv.poly(head, CREAM)
    cv.ellipse(X(80), hy + 6 * u, 82 * u, 112 * u, C('#f0d7ae'), 0.7)
    cv.ellipse(X(-56), hy - 34 * u, 84 * u, 86 * u, C('#fffaf0'), 0.9)
    cv.blob(X(-96), hy - 84 * u, 52 * u, 44 * u, C('#e8a15c'), 0.9, wob=0.08, seed=6)
    for sgn in (-1, 1):   # cheek tufts
        for i in range(3):
            cv.poly([(X(sgn * 132), hy + (18 + i * 30) * u),
                     (X(sgn * 178), hy + (34 + i * 30) * u),
                     (X(sgn * 128), hy + (52 + i * 30) * u)], CREAM)
    cv.outline(head, 6 * u, INK, 0.8)
    for dx in (-34, 0, 34):   # forehead stripes
        cv.line((X(dx), hy - 122 * u), (X(dx * 0.8), hy - 88 * u), 9 * u, C('#e8a15c'), 0.85)
    # raised brows + serenely closed eyes, gaze averted up-left
    for sgn in (-1, 1):
        cv.arc(X(sgn * 58), hy - 52 * u, 34 * u, 20 * u, 3.5, 5.9, 6 * u, INK, 0.75)
        cv.arc(X(sgn * 58), hy - 18 * u, 36 * u, 24 * u, 0.35, 2.8, 9 * u, INK)
        for lx in (-24, 0, 24):
            cv.line((X(sgn * 58 + lx), hy + 2 * u), (X(sgn * 58 + lx * 1.2), hy + 14 * u),
                    5 * u, INK, 0.8)
    # blush of innocence
    cv.ellipse(X(-102), hy + 42 * u, 30 * u, 17 * u, C('#f2a7b8'), 0.55)
    cv.ellipse(X(104), hy + 42 * u, 30 * u, 17 * u, C('#f2a7b8'), 0.55)
    # THE purple mouth: smeared chin, drips, one berry stuck to a whisker
    cv.blob(cx, hy + 74 * u, 66 * u, 42 * u, PURPLE, 0.92, wob=0.16, seed=12)
    cv.blob(X(-30), hy + 62 * u, 34 * u, 24 * u, PURPLE_L, 0.8, wob=0.2, seed=13)
    for dx, ln in ((-38, 34), (-6, 48), (30, 30)):
        cv.line((X(dx), hy + 96 * u), (X(dx), hy + (96 + ln) * u), 13 * u, PURPLE)
        cv.circle(X(dx), hy + (100 + ln) * u, 10 * u, PURPLE)
    cv.poly([(X(-15), hy + 34 * u), (X(15), hy + 34 * u), (cx, hy + 52 * u)], C('#e87a92'))
    cv.arc(X(-17), hy + 48 * u, 17 * u, 13 * u, 0.2, 2.7, 6 * u, INK)
    cv.arc(X(17), hy + 48 * u, 17 * u, 13 * u, 0.45, 2.95, 6 * u, INK)
    for sgn in (-1, 1):
        for i, dy in enumerate((-6, 12, 30)):
            cv.line((X(sgn * 44), hy + (40 + dy) * u),
                    (X(sgn * 196), hy + (18 + dy * 1.7) * u), 4.5 * u, C('#8a6a4a'), 0.85)
    berry(cv, X(168), hy + 66 * u, 19 * u)
    # fur stipple, seeded
    rnd = random.Random(21)
    for _ in range(150):
        t = rnd.uniform(0, 6.28); rr = rnd.uniform(0.72, 0.97)
        x, y = cx + 172 * u * rr * math.cos(t), Y(-190) + 198 * u * rr * math.sin(t)
        if y > Y(-30):
            continue
        cv.line((x, y), (x + rnd.uniform(-7, 7) * u, y + 11 * u), 3.2 * u, C('#e3c491'), 0.65)

def props(cv, layout):
    # flour sack left, behind the pie
    cv.blob(96, 636, 80, 80, C('#e8dcc0'), wob=0.04, seed=31, flat=0.8)
    cv.rrect(52, 548, 88, 34, 12, C('#d8c8a4'))
    cv.line((52, 566), (140, 566), 6, C('#b8a47e'))
    cv.rrect(52, 612, 88, 44, 6, C('#fff8e8'))
    draw_text(cv, 96, 624, 19, INK, 'FLOUR')
    cv.ellipse(96, 700, 96, 22, C('#ffffff'), 0.5)
    # rolling pin, lower right foreground
    cv.line((96, 982), (356, 952), 42, C('#d8a868'))
    cv.line((96, 982), (356, 952), 28, C('#eac088'))
    cv.line((52, 988), (102, 980), 16, C('#8a4f2c'))
    cv.line((350, 954), (398, 948), 16, C('#8a4f2c'))
    cv.blob(238, 962, 38, 12, PURPLE, 0.75, wob=0.3, seed=17)  # purple on the pin too
    # bowl of berries, right foreground
    cv.ellipse(952, 818, 76, 30, TEAL)
    cv.poly([(880, 818), (1024, 818), (992, 884), (912, 884)], TEAL)
    cv.ellipse(952, 884, 44, 12, C('#35665e'))
    rnd = random.Random(3)
    for _ in range(14):
        berry(cv, 952 + rnd.uniform(-56, 56), 806 + rnd.uniform(-16, 12), rnd.uniform(13, 19))
    # scattered berries + flour dust foreground
    for x, y, r in ((120, 946, 15), (196, 962, 12), (660, 946, 14), (724, 962, 11)):
        berry(cv, x, y, r)
    for x, y, rx in ((240, 940, 90), (620, 922, 70), (90, 900, 60)):
        cv.ellipse(x, y, rx, 18, C('#ffffff'), 0.42)
def finish(cv):
    # diagonal warm light wash, same direction as window rays
    cv.poly([(0, 0), (620, 0), (1024, 760), (1024, 1024), (300, 1024), (0, 420)],
            C('#ffdf8e'), 0.04)
    # vignette corners
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        cv.ellipse(cx, cy, 430, 430, C('#5a3010'), 0.10)
        cv.ellipse(cx, cy, 280, 280, C('#5a3010'), 0.10)
    # hand-drawn grain: seeded stipple, sparse enough to stay under 1 MiB
    rnd = random.Random(777)
    for _ in range(5200):
        x, y = rnd.uniform(0, 1022), rnd.uniform(0, 1022)
        col = C('#fff6e0') if rnd.random() < 0.5 else C('#7a4a22')
        cv.rect_a(x, y, rnd.uniform(1.2, 2.6), 1.4, col, 0.16)

LAYOUTS = {
 'A': dict(cat=(716, 902, 1.03), pie=(290, 836, 294, 160),
           trail=[(602, 784, 42, -0.5), (638, 834, 34, -0.7)]),
 'B': dict(cat=(512, 802, 0.82), pie=(512, 898, 336, 122),
           trail=[(238, 742, 34, 0.7), (302, 792, 36, 0.9), (782, 742, 34, -0.7),
                  (720, 792, 36, -0.9)]),
}

def render(layout='A'):
    L = LAYOUTS[layout]
    cv = Canvas()
    background(cv)
    counter(cv)
    props_back = layout
    cat(cv, *L['cat'])
    pie(cv, *L['pie'])
    for x, y, s, ang in L['trail']:   # purple pawprints in spilt flour: pie -> cat
        cv.ellipse(x, y + 6, s * 1.25, s * 0.95, C('#ffffff'), 0.5)
        pawprint(cv, x, y, s, PURPLE, 0.97, ang)
    props(cv, L)
    finish(cv)
    return cv

def downsample(cv):
    """2048 -> 1024 box average, returns rows of RGB bytes."""
    buf, rows = cv.buf, []
    stride = W * 3
    for y in range(1024):
        r0 = buf[(2 * y) * stride:(2 * y + 1) * stride]
        r1 = buf[(2 * y + 1) * stride:(2 * y + 2) * stride]
        out = bytearray(3072)
        j = 0
        for i in range(0, stride, 6):
            out[j] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3] + 2) // 4
            out[j + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4] + 2) // 4
            out[j + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5] + 2) // 4
            j += 3
        rows.append(bytes(out))
    return rows

def write_png(path, rows, w=1024, h=1024):
    raw = b''.join(b'\x00' + r for r in rows)
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw, 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)
    return len(png)

def main():
    layout = os.environ.get('DRAFT', 'A').upper()
    if layout not in LAYOUTS:
        layout = 'A'
    out_dir = (os.environ.get('MAKEFUN_OUTPUT_DIR')
               or os.environ.get('OUT_DIR') or '/output')
    os.makedirs(out_dir, exist_ok=True)
    cv = render(layout)
    n = write_png(os.path.join(out_dir, 'entry.png'), downsample(cv))
    print(f'entry.png 1024x1024 {n} bytes layout={layout}')

if __name__ == '__main__':
    main()
