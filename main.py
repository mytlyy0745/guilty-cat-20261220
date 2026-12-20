#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

A single-frame cartoon rendered with nothing but the Python standard
library: a tiny supersampling raster canvas plus a hand-rolled PNG
encoder (zlib + struct). No PIL, no assets, no fonts on disk -- even the
caption lettering is a small bitmap font defined below.

Output: /output/entry.png (1024x1024), overridable with ENTRY_OUTPUT
for local testing.
"""

import math
import os
import struct
import zlib

W = H = 1024          # final image size
SS = 2                # supersampling factor (draw at 2048, box-downsample)

# ---------------------------------------------------------------- palette
INK      = (74, 36, 16)      # warm dark-brown outline
WALL_TOP = (255, 236, 199)
WALL_BOT = (255, 205, 150)
TILE     = (244, 190, 130)
TABLE    = (176, 101, 45)
TABLE_D  = (146, 78, 32)
TABLE_L  = (205, 133, 70)
ORANGE   = (245, 146, 42)
ORANGE_D = (214, 106, 24)
STRIPE   = (196, 88, 20)
CREAM    = (255, 240, 214)
PINK     = (244, 130, 145)
PINK_D   = (226, 96, 116)
WHITE    = (255, 252, 246)
MUG      = (206, 48, 49)
MUG_D    = (164, 32, 38)
COFFEE   = (92, 48, 22)
COFFEE_L = (140, 82, 40)
GOLD     = (250, 196, 52)
SWEAT    = (96, 184, 235)
SHADOW   = (120, 62, 26)


# ---------------------------------------------------------------- canvas
class Canvas:
    """RGB raster at supersampled resolution; coordinates in final px."""

    def __init__(self):
        self.w = W * SS
        self.h = H * SS
        self.px = bytearray(self.w * self.h * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = color
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i]     = int(px[i] * ia + r * a)
                px[i + 1] = int(px[i + 1] * ia + g * a)
                px[i + 2] = int(px[i + 2] * ia + b * a)

    # -- shapes (all coords in 1024-space) ------------------------------
    def rect(self, x, y, w, h, color, alpha=255):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, color, alpha)

    def gradient(self, y0, y1, top, bottom):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(yy, 0, self.w - 1, c)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        if rot:
            pts = []
            for i in range(72):
                a = 2 * math.pi * i / 72
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                            cy + ex * math.sin(rot) + ey * math.cos(rot)))
            self.polygon(pts, color, alpha)
            return
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._span(yy, int((cx - dx) * SS), int((cx + dx) * SS),
                       color, alpha)

    def polygon(self, pts, color, alpha=255):
        sp = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in sp]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(sp)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(n):
                x1, y1e = sp[i]
                x2, y2e = sp[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    nodes.append(x1 + (yc - y1e) / (y2e - y1e) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=255):
        """Thick round-capped segment, stamped along its length."""
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = (mt**3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t**3 * p3[0])
            y = (mt**3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t**3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        pts = []
        steps = max(8, int(abs(a1 - a0) * 28))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def rounded_rect(self, x, y, w, h, r, color, alpha=255):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    # -- output ----------------------------------------------------------
    def downsample(self):
        """Box-average SSxSS blocks -> final RGB bytes."""
        out = bytearray(W * H * 3)
        src, sw = self.px, self.w
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * sw + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += src[i]; g += src[i + 1]; b += src[i + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


# ---------------------------------------------------------------- caption
# 5x7 bitmap font, only the glyphs the caption needs.
FONT = {
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, scale, color):
    glyph_w = 6 * scale
    total = glyph_w * len(text) - scale
    x = cx - total / 2
    y = cy - 7 * scale / 2
    for ch in text:
        rows = FONT[ch]
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    cv.rounded_rect(x + rx * scale, y + ry * scale,
                                    scale, scale, scale * 0.32, color)
        x += glyph_w


# ---------------------------------------------------------------- helpers
def outlined_ellipse(cv, cx, cy, rx, ry, fill, width=9, rot=0.0):
    cv.ellipse(cx, cy, rx + width / 2, ry + width / 2, INK, rot=rot)
    cv.ellipse(cx, cy, rx - width / 2, ry - width / 2, fill, rot=rot)


def paw_print(cv, cx, cy, size, rot, alpha=235):
    """One damning coffee paw print: pad plus four toes."""
    def place(dx, dy):
        return (cx + dx * math.cos(rot) - dy * math.sin(rot),
                cy + dx * math.sin(rot) + dy * math.cos(rot))
    # pale halo pass first, so the dark print pops against the brown
    # tabletop (and the puddle edge) even at thumbnail size
    for grow, color, a in ((5, CREAM, 165), (0, COFFEE, alpha)):
        px, py = place(0, size * 0.25)
        cv.ellipse(px, py, size * 0.62 + grow, size * 0.48 + grow,
                   color, a, rot)
        for dx, dy in ((-0.85, -0.55), (-0.3, -0.85),
                       (0.3, -0.85), (0.85, -0.55)):
            tx, ty = place(dx * size, dy * size)
            cv.ellipse(tx, ty, size * 0.26 + grow, size * 0.34 + grow,
                       color, a, rot)


# ---------------------------------------------------------------- scene
def draw(cv):
    # ---- room: warm tiled wall, wooden tabletop -----------------------
    cv.gradient(0, 705, WALL_TOP, WALL_BOT)
    for x in range(0, 1025, 128):                    # faint tile grout
        cv.line(x, 0, x, 705, 3, TILE, 120)
    for y in range(0, 706, 128):
        cv.line(0, y, 1024, y, 3, TILE, 120)
    # window light patch, top right
    cv.polygon([(700, 0), (1024, 0), (1024, 330), (830, 430)],
               (255, 248, 220), 90)
    # hanging picture, top left: a fish, naturally
    cv.rounded_rect(52, 52, 190, 150, 14, INK)
    cv.rounded_rect(64, 64, 166, 126, 10, (214, 238, 245))
    cv.ellipse(140, 128, 52, 30, (86, 170, 205))
    cv.polygon([(186, 128), (222, 100), (222, 156)], (86, 170, 205))
    cv.circle(116, 120, 7, INK)
    cv.arc(96, 132, 14, 10, -0.9, 0.9, 5, INK)

    cv.rect(0, 700, 1024, 324, TABLE)
    cv.rect(0, 700, 1024, 16, TABLE_L)               # tabletop front lip
    for i, y in enumerate(range(770, 1024, 72)):     # planks
        cv.line(0, y, 1024, y, 5, TABLE_D, 150)
    for x, y in ((120, 800), (430, 872), (90, 945), (640, 790)):
        cv.ellipse(x, y, 34, 7, TABLE_D, 90)         # wood grain knots
    cv.line(0, 700, 1024, 700, 8, INK)

    # soft shadows on the table
    cv.ellipse(385, 862, 250, 46, SHADOW, 110)
    cv.ellipse(790, 838, 215, 40, SHADOW, 110)

    # ---- coffee puddle (under mug, spreading toward viewer) ----------
    def blob(cx, cy, rx, ry, wobble, phase):
        pts = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            k = 1 + wobble * math.sin(3 * a + phase) + 0.05 * math.sin(7 * a)
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        return pts
    cv.polygon(blob(795, 846, 192, 80, 0.10, 0.6), INK)
    cv.polygon(blob(795, 842, 186, 76, 0.10, 0.6), (112, 60, 28))
    cv.ellipse(760, 826, 110, 30, COFFEE_L, 120)    # glossy sheen
    cv.ellipse(700, 812, 58, 14, (214, 160, 102), 170)
    # bright rim light along the top edge so the spill reads as liquid,
    # not as a flat dark blob, at thumbnail size
    cv.arc(795, 844, 172, 64, math.pi * 1.04, math.pi * 1.78,
           11, (214, 160, 102), 150)
    # a drip running off toward the bottom edge
    cv.bezier((852, 908), (866, 952), (846, 986), (858, 1024),
              20, COFFEE)
    # splatter droplets flung clear of the puddle: just knocked over!
    for x, y, r in ((648, 736, 9), (624, 782, 7), (606, 820, 10),
                    (588, 856, 6), (958, 806, 9), (982, 852, 7),
                    (652, 914, 7), (912, 922, 8)):
        cv.circle(x, y, r + 2.5, INK)
        cv.circle(x, y, r, COFFEE)
        cv.circle(x - r * 0.3, y - r * 0.3, max(2.0, r * 0.28),
                  (214, 160, 102))

    # ---- cat tail, curling round the front-left ----------------------
    cv.bezier((225, 782), (78, 824), (86, 918), (238, 922), 62, INK)
    cv.bezier((225, 782), (78, 824), (86, 918), (238, 922), 44, ORANGE)
    for x, y in ((112, 862), (132, 900), (178, 918)):
        cv.line(x - 16, y - 12, x + 14, y + 14, 14, STRIPE)
    cv.circle(246, 922, 26, INK)
    cv.circle(246, 922, 18, CREAM)                   # cream tail tip

    # ---- cat body ------------------------------------------------------
    outlined_ellipse(cv, 378, 648, 205, 222, ORANGE, 10)
    # haunches
    outlined_ellipse(cv, 205, 782, 92, 104, ORANGE, 9, rot=0.35)
    outlined_ellipse(cv, 548, 782, 88, 100, ORANGE, 9, rot=-0.35)
    # body stripes
    for x, y, dx in ((212, 600, -26), (200, 668, -30), (548, 596, 26),
                     (556, 664, 28)):
        cv.line(x, y, x + dx, y + 34, 17, STRIPE)
    # cream belly
    cv.ellipse(378, 692, 122, 158, CREAM)
    # front feet on the table, one stained with coffee
    outlined_ellipse(cv, 282, 862, 66, 36, ORANGE, 8)
    outlined_ellipse(cv, 474, 862, 66, 36, ORANGE, 8)
    for fx in (282, 474):
        for dx in (-24, 0, 24):
            cv.line(fx + dx, 842, fx + dx, 864, 6, INK)
    cv.ellipse(492, 856, 30, 18, COFFEE, 200)        # coffee on the foot!

    # ---- damning paw-print trail: puddle -> cat's stained foot -------
    paw_print(cv, 638, 888, 37, -0.55)
    paw_print(cv, 560, 856, 35, 0.4)
    paw_print(cv, 502, 890, 33, -0.4)

    # ---- raised paw, frozen mid-air next to the mug -------------------
    cv.line(528, 592, 648, 492, 86, INK)             # arm outline
    cv.line(528, 592, 648, 492, 66, ORANGE)
    cv.line(572, 552, 596, 524, 16, STRIPE)          # arm stripe
    outlined_ellipse(cv, 676, 466, 56, 62, ORANGE, 9, rot=-0.4)
    # toe beans facing the viewer
    cv.ellipse(676, 486, 26, 20, PINK, rot=-0.4)
    for dx, dy in ((-34, -26), (-12, -40), (12, -40), (34, -24)):
        cv.ellipse(676 + dx, 466 + dy, 11, 14, PINK)
    cv.ellipse(700, 512, 20, 12, COFFEE, 210, rot=-0.4)   # coffee on paw!
    # tremble marks around the frozen paw
    for (x1, y1, x2, y2) in ((612, 396, 628, 428), (742, 392, 728, 426),
                             (770, 452, 738, 462)):
        cv.line(x1, y1, x2, y2, 9, INK)

    # ---- paw on chest: "who, me?" --------------------------------------
    cv.line(268, 668, 322, 606, 78, INK)
    cv.line(268, 668, 322, 606, 58, ORANGE)
    outlined_ellipse(cv, 330, 596, 50, 44, ORANGE, 8, rot=0.5)
    for dx in (-24, 0, 24):
        cv.arc(330 + dx, 622, 13, 11, math.pi * 1.05, math.pi * 1.95, 6, INK)

    # ---- ears, flattened back in guilt ---------------------------------
    for side in (-1, 1):
        base_x = 378 + side * 128
        tip_x = 378 + side * 234
        ear = [(base_x - side * 66, 262), (tip_x, 252),
               (base_x + side * 52, 392)]
        cv.polygon([(x + side * 5, y + 6) for x, y in ear], INK)
        cv.polygon(ear, ORANGE)
        inner = [(base_x - side * 34, 292), (378 + side * 196, 282),
                 (base_x + side * 30, 368)]
        cv.polygon(inner, PINK)

    # ---- head ------------------------------------------------------------
    outlined_ellipse(cv, 378, 392, 196, 178, ORANGE, 10)
    # forehead stripes
    for dx, tilt in ((-72, -14), (-26, -5), (22, 5), (70, 14)):
        cv.line(378 + dx, 232, 378 + dx + tilt, 292, 18, STRIPE)
    # cheek stripes
    for side in (-1, 1):
        cv.line(378 + side * 168, 420, 378 + side * 122, 436, 15, STRIPE)
        cv.line(378 + side * 164, 472, 378 + side * 124, 478, 15, STRIPE)
    # cream muzzle
    cv.ellipse(378, 492, 108, 72, CREAM)
    # blush
    cv.ellipse(238, 478, 34, 20, PINK, 150)
    cv.ellipse(518, 478, 34, 20, PINK, 150)

    # huge guilty eyes, pupils slid far away from the spill (to the left)
    for ex in (296, 460):
        outlined_ellipse(cv, ex, 392, 60, 76, WHITE, 8)
        cv.circle(ex - 34, 376, 21, INK)             # pupil, looking away
        cv.circle(ex - 41, 368, 7, WHITE)            # catchlight
        cv.circle(ex - 26, 388, 4, WHITE)
        # heavy guilty eyelid line across the top
        cv.arc(ex, 392, 60, 76, math.pi * 1.08, math.pi * 1.92, 13, INK)
    # raised, worried brows
    cv.arc(296, 322, 58, 34, math.pi * 1.12, math.pi * 1.88, 13, INK)
    cv.arc(460, 322, 58, 34, math.pi * 1.12, math.pi * 1.88, 13, INK)

    # nose + tiny wobbly "not me" mouth, shifted away from the crime
    cv.polygon([(356, 470), (400, 470), (378, 494)], INK)
    cv.polygon([(362, 473), (394, 473), (378, 490)], PINK_D)
    cv.bezier((378, 494), (378, 510), (356, 508), (346, 522),
              8, INK)
    cv.bezier((378, 494), (378, 510), (400, 508), (410, 522),
              8, INK)
    # whiskers, drooping
    for side in (-1, 1):
        for dy, droop in ((-14, 6), (8, 20), (30, 36)):
            cv.line(378 + side * 84, 488 + dy,
                    378 + side * 196, 488 + dy + droop, 6, INK)

    # ---- halo of innocence, tilted, not fooling anyone ------------------
    cv.ellipse(392, 168, 108, 30, GOLD, rot=-0.16)
    cv.ellipse(392, 168, 80, 17, WALL_TOP, rot=-0.16)
    cv.ellipse(392, 168, 108, 30, (255, 226, 130), 120, rot=-0.16)
    cv.ellipse(392, 168, 80, 17, WALL_TOP, rot=-0.16)

    # sweat drop flying off
    cv.polygon([(584, 322), (640, 322), (612, 240)], INK)
    cv.ellipse(612, 332, 35, 42, INK)
    cv.polygon([(590, 320), (634, 320), (612, 250)], SWEAT)
    cv.ellipse(612, 332, 29, 36, SWEAT)
    cv.ellipse(600, 340, 9, 16, WHITE, 200, rot=0.3)
    cv.circle(560, 300, 10, SWEAT)
    cv.circle(664, 282, 8, SWEAT)

    # ---- the mug, on its side, still rocking ----------------------------
    # handle first (behind body), arcing up on the right
    cv.arc(902, 668, 62, 74, -1.85, 1.55, 40, INK)
    cv.arc(902, 668, 62, 74, -1.85, 1.55, 24, MUG)
    # body: trapezoid lying on its side, mouth facing left/down
    body = [(700, 612), (902, 588), (922, 742), (716, 772)]
    cv.polygon([(x + 4, y + 6) for x, y in body], INK)
    cv.polygon(body, MUG)
    cv.polygon([(700, 612), (902, 588), (910, 646), (706, 668)], MUG_D)
    # white stripe + heart emblem on the mug
    cv.polygon([(742, 606), (782, 602), (790, 766), (750, 770)], WHITE)
    hx, hy = 846, 676
    cv.circle(hx - 17, hy - 10, 19, WHITE)
    cv.circle(hx + 17, hy - 10, 19, WHITE)
    cv.polygon([(hx - 34, hy - 2), (hx + 34, hy - 2), (hx, hy + 40)], WHITE)
    # rim + dark coffee still inside the mouth
    outlined_ellipse(cv, 706, 692, 34, 82, WHITE, 8, rot=0.1)
    cv.ellipse(706, 692, 22, 66, COFFEE, rot=0.1)
    cv.ellipse(700, 660, 10, 26, COFFEE_L, 160, rot=0.1)
    # coffee pouring out of the mouth into the puddle
    cv.bezier((692, 736), (664, 776), (668, 800), (700, 824),
              26, COFFEE)
    cv.bezier((700, 724), (686, 762), (692, 792), (716, 812),
              16, COFFEE_L)

    # steam curls rising off the fresh spill
    for (x, y, s) in ((726, 560, 1.0), (826, 520, 1.25), (916, 566, 0.9)):
        cv.bezier((x, y + 90 * s), (x - 42 * s, y + 48 * s),
                  (x + 42 * s, y + 40 * s), (x, y),
                  int(17 * s), WHITE, 190)

    # spoon, fellow casualty
    cv.line(884, 968, 964, 922, 13, (176, 186, 196))
    cv.ellipse(982, 914, 34, 20, (205, 214, 224), rot=-0.5)
    cv.ellipse(982, 914, 24, 13, (176, 186, 196), rot=-0.5)

    # ---- caption ---------------------------------------------------------
    cv.rounded_rect(202, 924, 620, 80, 40, INK)
    cv.rounded_rect(209, 931, 606, 66, 33, (58, 30, 14))
    draw_text(cv, "I WAS FRAMED.", 512, 964, 7.4, (255, 226, 160))


def main():
    cv = Canvas()
    draw(cv)
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    write_png(out, cv.downsample())


if __name__ == "__main__":
    main()
