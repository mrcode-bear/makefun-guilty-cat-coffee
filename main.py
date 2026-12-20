"""One wordless picture: a cat caught red-handed beside the coffee.

The gag, readable at a glance: a big orange tabby sits frozen on the
kitchen table next to a mug lying on its side, coffee still spreading
across the wood in a glossy puddle. The cat is working very hard to
look innocent -- eyes darted as far away from the mug as they will go,
ears flattened sideways, brows up, one paw raised in a "wasn't me"
gesture -- while its other paw is still resting on the mug, its tail
is puffed to twice its size, coffee paw prints trail out of the spill
straight to its feet, and one incriminating print is stamped on its
own cream belly. Nothing in the picture is a word; the sideways eyes
and the paw that forgot to let go carry the joke.

Pure standard library: a tiny scanline rasterizer draws the scene at
twice final size and box-downsamples it for smooth edges, then a small
PNG encoder (zlib + struct) writes /output/entry.png at 1024x1024.
Deterministic: every splash droplet comes from a seeded generator.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final picture is SIZE x SIZE
SS = 2               # supersampling factor while drawing
W = SIZE * SS        # canvas width/height in device pixels


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _blend_row(self, y, x0, x1, color, alpha):
        """Fill pixels [x0, x1) on row y, compositing with alpha 0..1."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        base = y * W * 3
        r, g, b = color
        if alpha >= 1.0:
            self.px[base + x0 * 3: base + x1 * 3] = bytes(color) * (x1 - x0)
        else:
            inv = 1.0 - alpha
            for x in range(x0, x1):
                i = base + x * 3
                self.px[i] = int(r * alpha + self.px[i] * inv)
                self.px[i + 1] = int(g * alpha + self.px[i + 1] * inv)
                self.px[i + 2] = int(b * alpha + self.px[i + 2] * inv)

    def rect(self, x, y, w, h, color, alpha=1.0):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._blend_row(yy, int(x * SS), int((x + w) * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            self._blend_row(yy, int((cx - half) * SS),
                            int((cx + half) * SS), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def poly(self, points, color, alpha=1.0):
        """Scanline polygon fill; points are (x, y) in picture space."""
        ys = [p[1] for p in points]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(points)
        for yy in range(y0, y1 + 1):
            y = yy / SS
            nodes = []
            for i in range(n):
                x1, yy1 = points[i]
                x2, yy2 = points[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    nodes.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._blend_row(yy, int(nodes[i] * SS),
                                int(nodes[i + 1] * SS), color, alpha)

    def line(self, p1, p2, width, color, alpha=1.0):
        """Thick round-capped segment, stamped as a chain of circles."""
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(2, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t,
                        width / 2.0, color, alpha)

    def path(self, points, width, color, alpha=1.0):
        for a, b in zip(points, points[1:]):
            self.line(a, b, width, color, alpha)

    def curve(self, p0, p1, p2, width, color, alpha=1.0):
        """Quadratic Bezier stroke."""
        pts = []
        for i in range(41):
            t = i / 40.0
            u = 1.0 - t
            pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
        self.path(pts, width, color, alpha)

    def arc(self, cx, cy, r, a1, a2, width, color, alpha=1.0):
        """Arc stroke; angles in degrees, 0 = east, growing clockwise."""
        steps = max(4, int(abs(a2 - a1) / 4))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a1 + (a2 - a1) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.path(pts, width, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=1.0):
        self.arc(cx, cy, r, 0, 360, width, color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0):
        """Ellipse rotated by deg, filled as a many-sided polygon."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, color, alpha)

    def blob(self, cx, cy, rx, ry, wobbles, color, alpha=1.0):
        """Irregular puddle: radius modulated by a list of wobble factors
        sampled evenly around the rim, smoothly interpolated."""
        pts = []
        n = len(wobbles)
        for i in range(96):
            t = 2 * math.pi * i / 96
            f = i / 96.0 * n
            k = int(f) % n
            frac = f - int(f)
            wob = wobbles[k] * (1 - frac) + wobbles[(k + 1) % n] * frac
            pts.append((cx + rx * wob * math.cos(t),
                        cy + ry * wob * math.sin(t)))
        self.poly(pts, color, alpha)


def write_png(canvas, path):
    """Box-downsample the supersampled canvas and encode a PNG."""
    raw = bytearray()
    px = canvas.px
    for y in range(SIZE):
        raw.append(0)  # filter: none
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            raw.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2)
            raw.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2)
            raw.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- palette

WALL_TOP = (250, 224, 182)
WALL_LOW = (238, 192, 140)
TILE_LINE = (226, 176, 126)
WINDOW = (186, 222, 232)
WINDOW_DEEP = (140, 196, 214)
SUN = (252, 216, 110)
WOOD = (168, 108, 62)
WOOD_DARK = (138, 84, 46)
WOOD_LINE = (118, 68, 38)
FUR = (242, 150, 64)
FUR_DARK = (214, 110, 40)
FUR_DEEP = (186, 88, 30)
CREAM = (255, 240, 216)
PINK = (248, 150, 150)
PINK_DEEP = (232, 108, 120)
INK = (52, 36, 30)
WHITE = (255, 252, 246)
MUG = (204, 48, 52)
MUG_DARK = (164, 32, 40)
MUG_LIGHT = (232, 96, 92)
COFFEE = (74, 42, 24)
COFFEE_DEEP = (52, 28, 16)
COFFEE_GLOSS = (150, 98, 58)
LEAF = (72, 150, 84)
LEAF_DARK = (48, 116, 64)
POT = (196, 104, 66)
PAPER = (252, 248, 238)
SWEAT = (120, 196, 232)
STEAM = (255, 246, 232)


class Rng:
    """Tiny seeded generator so two runs splash identical droplets."""

    def __init__(self, seed):
        self.state = seed

    def next(self):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state / 0x7FFFFFFF


def paw_print(c, cx, cy, size, deg, color, alpha=1.0):
    """A paw print: one pad ellipse and four toe beans, rotated deg."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    px, py = place(0, size * 0.28)
    c.rot_ellipse(px, py, size * 0.52, size * 0.42, deg, color, alpha)
    for dx, dy in [(-0.62, -0.34), (-0.22, -0.58), (0.22, -0.58),
                   (0.62, -0.34)]:
        tx, ty = place(dx * size, dy * size)
        c.rot_ellipse(tx, ty, size * 0.20, size * 0.27, deg, color, alpha)


# ---------------------------------------------------------------- scene

def draw():
    c = Canvas()
    rng = Rng(20261221)

    # Warm kitchen wall, graded down toward the table.
    for y in range(0, 700, 4):
        t = y / 700.0
        col = tuple(int(WALL_TOP[i] + (WALL_LOW[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, SIZE, 4, col)
    # Faint tile grid on the wall so it reads as a kitchen, not a void.
    for x in range(64, SIZE, 128):
        c.line((x, 0), (x, 700), 3, TILE_LINE, alpha=0.55)
    for y in range(64, 700, 128):
        c.line((0, y), (SIZE, y), 3, TILE_LINE, alpha=0.55)

    # Window top-right with morning sun: this was a peaceful breakfast
    # about four seconds ago.
    c.rect(736, 56, 232, 300, WHITE)
    c.rect(752, 72, 200, 268, WINDOW)
    c.rect(752, 240, 200, 100, WINDOW_DEEP)
    c.circle(896, 138, 40, SUN)
    c.circle(896, 138, 54, SUN, alpha=0.35)
    c.ellipse(806, 150, 44, 17, WHITE, alpha=0.9)
    c.ellipse(838, 136, 34, 15, WHITE, alpha=0.9)
    c.rect(844, 72, 14, 268, WHITE)
    c.rect(752, 196, 200, 14, WHITE)
    c.rect(724, 348, 256, 18, WOOD_DARK)            # sill
    # Sunlight pooling on the table under the window.
    c.poly([(724, 700), (1010, 700), (1024, 1024), (560, 1024)],
           SUN, alpha=0.13)

    # Shelf top-left with jars and a hanging plant, all still upright --
    # the mug is the only casualty and everybody knows whose fault it is.
    c.rect(36, 168, 300, 16, WOOD_DARK)
    c.poly([(58, 184), (82, 184), (58, 220)], WOOD_DARK)
    c.poly([(292, 184), (316, 184), (316, 220)], WOOD_DARK)
    for jx, jw, jh, col in [(56, 52, 84, (214, 120, 70)),
                            (124, 44, 64, (96, 150, 140)),
                            (182, 58, 96, (226, 178, 92))]:
        c.rect(jx, 168 - jh, jw, jh, col)
        c.rect(jx - 3, 168 - jh - 12, jw + 6, 14, WOOD_DARK)
        c.rect(jx + 8, 168 - jh + 12, 10, jh - 24, WHITE, alpha=0.35)
    # Hanging plant trailing off the shelf end.
    c.poly([(262, 96), (322, 96), (310, 140), (274, 140)], POT)
    c.rect(256, 86, 72, 14, POT)
    for vx, sway in [(272, -26), (292, 6), (312, 30)]:
        c.curve((vx, 100), (vx + sway, 190), (vx + sway * 0.4, 268),
                6, LEAF_DARK)
        for t in (0.25, 0.5, 0.75, 1.0):
            lx = vx + sway * math.sin(t * 2.4)
            ly = 100 + 168 * t
            c.rot_ellipse(lx - 13, ly, 17, 9, -35, LEAF)
            c.rot_ellipse(lx + 13, ly + 8, 17, 9, 35, LEAF_DARK)

    # The table: warm planks filling the lower third.
    c.rect(0, 700, SIZE, SIZE - 700, WOOD)
    c.rect(0, 700, SIZE, 14, WOOD_DARK)
    for y in (792, 884, 966):
        c.line((0, y), (SIZE, y), 5, WOOD_LINE, alpha=0.7)
    for gx in range(40, SIZE, 90):                  # wood grain streaks
        gy = 730 + (gx * 37) % 260
        c.curve((gx, gy), (gx + 34, gy + 5), (gx + 68, gy - 3),
                4, WOOD_LINE, alpha=0.35)

    # Scattered papers bottom-left, one already wearing a coffee ring:
    # the paperwork did not survive breakfast either.
    for (px, py, deg) in [(132, 934, -14), (208, 954, 9), (96, 972, 4)]:
        c.rot_ellipse(px, py + 8, 108, 62, deg, WOOD_LINE, alpha=0.35)
        pts = []
        a = math.radians(deg)
        for dx, dy in [(-104, -58), (104, -58), (104, 58), (-104, 58)]:
            pts.append((px + dx * math.cos(a) - dy * math.sin(a),
                        py + dx * math.sin(a) + dy * math.cos(a)))
        c.poly(pts, PAPER)
        for ln in range(4):
            ly = py - 34 + ln * 20
            c.line((px - 76, ly), (px + 76 - (ln % 2) * 34, ly),
                   6, (196, 190, 176))
    c.ring(208, 940, 34, 7, COFFEE_GLOSS, alpha=0.75)   # the coffee ring
    c.ring(208, 940, 27, 4, COFFEE, alpha=0.5)

    # A small plant knocked flat at the far right edge, soil spilled --
    # collateral damage, or a second crime scene.
    c.ellipse(952, 740, 66, 16, WOOD_LINE, alpha=0.4)
    c.blob(946, 732, 58, 15, [1.0, 0.8, 1.1, 0.85, 1.05, 0.9],
           (92, 62, 40))
    c.poly([(906, 686), (966, 670), (986, 720), (928, 736)], POT)
    c.poly([(906, 686), (966, 670), (972, 686), (914, 702)], (214, 128, 84))
    for ang, ln in [(-150, 74), (-115, 92), (-80, 82), (-45, 66)]:
        ex = 940 + ln * math.cos(math.radians(ang))
        ey = 686 + ln * math.sin(math.radians(ang))
        c.curve((940, 686), ((940 + ex) / 2, (686 + ey) / 2 - 18),
                (ex, ey), 9, LEAF_DARK)
        c.rot_ellipse(ex, ey, 26, 12, ang + 20, LEAF)

    # ---- The coffee spill: a glossy spreading puddle, foreground. ----
    c.blob(706, 912, 318, 86,
           [1.0, 0.88, 1.06, 0.92, 1.1, 0.9, 1.04, 0.94, 1.08, 0.9],
           COFFEE)
    c.blob(690, 900, 262, 64,
           [1.0, 0.92, 1.05, 0.9, 1.08, 0.94, 1.02, 0.92],
           COFFEE_DEEP, alpha=0.85)
    # Glossy highlights so the puddle reads wet, not like a rug.
    c.rot_ellipse(596, 884, 92, 15, -6, COFFEE_GLOSS, alpha=0.8)
    c.rot_ellipse(820, 936, 70, 12, 5, COFFEE_GLOSS, alpha=0.65)
    c.rot_ellipse(716, 862, 44, 9, -3, (214, 164, 112), alpha=0.7)
    # A drip escaping over the table's front edge.
    c.path([(884, 962), (890, 1006), (888, 1024)], 17, COFFEE)
    c.circle(888, 1002, 13, COFFEE)
    # Splash droplets flung around the puddle, seeded and deterministic.
    for _ in range(46):
        ang = rng.next() * 2 * math.pi
        dist = 0.92 + rng.next() * 0.45
        dx = 706 + 318 * dist * math.cos(ang)
        dy = 912 + 96 * dist * math.sin(ang)
        if 716 < dy < 1016 and dx > 330:
            c.circle(dx, dy, 3 + rng.next() * 7, COFFEE,
                     alpha=0.75 + rng.next() * 0.25)
    # A few heroic droplets still mid-air above the mug.
    for dx, dy, dr in [(648, 668, 9), (606, 622, 7), (684, 606, 6),
                       (560, 676, 6), (716, 640, 5)]:
        c.circle(dx, dy, dr, COFFEE)
        c.circle(dx - dr * 0.3, dy - dr * 0.3, dr * 0.35, COFFEE_GLOSS)

    # ---- The suspect. Big, centre frame, frozen mid-denial. ----
    c.ellipse(384, 930, 268, 44, WOOD_LINE, alpha=0.45)   # shadow

    # Tail puffed to twice its size, arcing up the left side with
    # spikes all round -- the tail has not got the memo about innocence.
    tail_pts = [(216, 884), (138, 782), (108, 660), (122, 540), (168, 448)]
    for (tx, ty), tr in zip(tail_pts, [58, 72, 78, 72, 56]):
        for k in range(10):
            a = 2 * math.pi * k / 10 + ty * 0.01
            tip = (tx + (tr + 30) * math.cos(a), ty + (tr + 30) * math.sin(a))
            base_a = a + 0.42
            base_b = a - 0.42
            c.poly([(tx + tr * 0.72 * math.cos(base_a),
                     ty + tr * 0.72 * math.sin(base_a)),
                    tip,
                    (tx + tr * 0.72 * math.cos(base_b),
                     ty + tr * 0.72 * math.sin(base_b))], FUR_DARK)
        c.circle(tx, ty, tr, FUR)
    for (tx, ty) in [(126, 700), (116, 590), (140, 492)]:
        c.arc(tx, ty, 52, 115, 245, 15, FUR_DEEP, alpha=0.8)  # tail stripes
    c.circle(176, 430, 34, CREAM)                            # tail tip

    # Sitting body: round haunches, cream belly.
    c.ellipse(384, 692, 224, 240, FUR)
    c.ellipse(196, 806, 92, 122, FUR)                        # haunches
    c.ellipse(572, 806, 92, 122, FUR)
    for sx, sgn in [(196, -1), (572, 1)]:                    # haunch stripes
        for off in (-46, 0, 46):
            c.curve((sx + sgn * 58, 736 + off),
                    (sx + sgn * 84, 786 + off),
                    (sx + sgn * 52, 838 + off), 13, FUR_DARK, alpha=0.75)
    c.ellipse(384, 746, 134, 170, CREAM)                     # belly
    # One coffee paw print stamped on the belly. Case closed, honestly.
    paw_print(c, 448, 798, 36, 24, COFFEE, alpha=0.9)
    # Hind paws planted either side, toes splayed.
    for hx in (252, 516):
        c.ellipse(hx, 918, 78, 36, FUR)
        c.ellipse(hx, 926, 62, 26, CREAM)
        for toe in (-36, -12, 12, 36):
            c.line((hx + toe, 904), (hx + toe, 928), 6, FUR_DEEP)

    # Left paw raised in the universal "wasn't me" gesture, pad out.
    c.path([(258, 652), (168, 574), (134, 492)], 66, FUR)
    c.curve((198, 604), (174, 580), (158, 548), 13, FUR_DARK, alpha=0.8)
    c.rot_ellipse(128, 458, 48, 58, -10, CREAM)
    c.ellipse(128, 474, 24, 19, PINK_DEEP)                   # main pad
    for tx, ty in [(96, 432), (122, 420), (148, 426), (166, 444)]:
        c.ellipse(tx, ty, 11, 14, PINK)                      # toe beans

    # Ears flattened sideways, aeroplane-style: pure guilt posture.
    c.poly([(272, 298), (66, 336), (142, 446), (256, 428)], FUR_DARK)
    c.poly([(238, 322), (118, 350), (166, 422), (238, 402)], PINK)
    c.poly([(496, 298), (702, 336), (626, 446), (512, 428)], FUR_DARK)
    c.poly([(530, 322), (650, 350), (602, 422), (530, 402)], PINK)

    # Head: big and round, cheek fluff spiking out at the sides.
    for sgn in (-1, 1):
        for k, fy in enumerate((420, 472, 524)):
            c.poly([(384 + sgn * 168, fy - 30),
                    (384 + sgn * (226 - k * 16), fy + 16),
                    (384 + sgn * 158, fy + 34)], FUR)
    c.ellipse(384, 388, 198, 180, FUR)
    # Forehead tabby stripes.
    for fx, tilt in [(322, -14), (384, 0), (446, 14)]:
        c.path([(fx + tilt, 222), (fx, 272), (fx - tilt // 2, 306)],
               15, FUR_DARK, alpha=0.85)
    # Chest fluff zigzag under the chin.
    c.poly([(300, 540), (336, 596), (368, 552), (400, 600), (432, 552),
            (464, 594), (472, 536), (384, 566)], CREAM)

    # Muzzle, nose, and a tiny caught-in-the-act gasp.
    c.ellipse(384, 494, 106, 68, CREAM)
    c.ellipse(240, 476, 34, 20, PINK, alpha=0.65)            # blush
    c.ellipse(528, 476, 34, 20, PINK, alpha=0.65)
    c.poly([(360, 458), (408, 458), (384, 488)], PINK_DEEP)  # nose
    c.ellipse(384, 522, 15, 19, INK)                         # little "o" mouth
    c.ellipse(384, 532, 10, 8, PINK_DEEP)                    # tongue tip
    c.curve((384, 488), (362, 502), (342, 496), 7, INK)      # wobbly lip
    c.curve((384, 488), (406, 502), (426, 496), 7, INK)
    # Whiskers drooping with shame.
    for sgn in (-1, 1):
        for wy, droop in [(470, 26), (494, 44), (518, 62)]:
            c.curve((384 + sgn * 62, wy), (384 + sgn * 150, wy + droop * 0.4),
                    (384 + sgn * 224, wy + droop), 6, WHITE, alpha=0.9)

    # THE EYES: huge, wide, and darted as far from the mug as anatomy
    # allows. The mug is on the right. The eyes have never seen a mug.
    for ex in (302, 466):
        c.ellipse(ex, 392, 56, 68, WHITE)
        c.ring(ex, 392, 60, 7, FUR_DEEP, alpha=0.55)
        c.circle(ex - 30, 374, 21, INK)                      # pupil, far left
        c.circle(ex - 37, 366, 7, WHITE)
        c.circle(ex - 22, 384, 4, WHITE, alpha=0.85)
    # Worried brows, inner ends hoisted high.
    c.path([(248, 314), (300, 292), (352, 284)], 14, FUR_DEEP)
    c.path([(520, 314), (468, 292), (416, 284)], 14, FUR_DEEP)
    # Sweat drops flying off: the performance is costing effort.
    for dx, dy, dr in [(604, 300, 17), (636, 372, 13), (164, 318, 14)]:
        c.poly([(dx - dr, dy + dr), (dx + dr, dy + dr), (dx, dy - dr * 1.7)],
               SWEAT)
        c.circle(dx, dy + dr * 0.55, dr, SWEAT)
        c.circle(dx - dr * 0.3, dy + dr * 0.3, dr * 0.32, WHITE, alpha=0.85)
    # (No trembling ticks: at this scale they read as floating sticks.
    # The sweat drops and flattened ears carry the panic on their own.)

    # ---- The mug, on its side, still draining into the puddle. ----
    c.arc(904, 790, 48, -78, 78, 26, MUG_DARK)               # handle
    c.poly([(724, 716), (856, 728), (904, 790), (856, 852), (724, 860)],
           MUG)
    c.poly([(724, 820), (856, 826), (880, 852), (724, 860)], MUG_DARK)
    c.poly([(788, 724), (820, 727), (828, 850), (796, 854)], WHITE,
           alpha=0.9)                                        # mug stripe
    c.poly([(724, 716), (856, 728), (872, 752), (724, 744)], MUG_LIGHT)
    # Open mouth of the mug, facing the cat, coffee still inside.
    c.ellipse(724, 788, 42, 72, WHITE)
    c.ellipse(724, 788, 34, 62, MUG_DARK)
    c.ellipse(718, 800, 26, 48, COFFEE_DEEP)
    c.ellipse(712, 776, 12, 22, COFFEE_GLOSS, alpha=0.8)
    # The last of the coffee pouring out onto the table.
    c.curve((706, 842), (668, 884), (648, 908), 30, COFFEE)
    c.curve((714, 826), (688, 866), (676, 892), 14, COFFEE_GLOSS, alpha=0.7)
    # Impact starburst where the mug hit: it went down HARD.
    for ang in range(0, 360, 45):
        a = math.radians(ang + 18)
        c.line((724 + 92 * math.cos(a), 788 + 92 * math.sin(a)),
               (724 + 122 * math.cos(a), 788 + 122 * math.sin(a)),
               9, SUN, alpha=0.9)

    # Right arm stretched out, paw STILL resting on the mug it has
    # definitely never touched. A drip falls from the guilty paw.
    c.path([(548, 664), (642, 698), (724, 722)], 64, FUR)
    c.curve((612, 664), (628, 692), (622, 720), 13, FUR_DARK, alpha=0.8)
    c.rot_ellipse(758, 732, 56, 38, 14, FUR)
    c.rot_ellipse(758, 740, 44, 28, 14, CREAM)
    for toe in (-30, -10, 10, 30):
        c.line((758 + toe, 712), (762 + toe, 738), 6, FUR_DEEP)
    c.circle(796, 782, 9, COFFEE)
    c.path([(796, 766), (796, 778)], 7, COFFEE)

    # Coffee paw prints: out of the puddle, across the table, straight
    # to the suspect's feet. The trail does not lie.
    paw_print(c, 706, 934, 34, -78, (222, 172, 112), alpha=0.95)
    paw_print(c, 596, 962, 30, -96, (205, 152, 98), alpha=0.9)
    paw_print(c, 492, 978, 28, -82, COFFEE, alpha=0.8)

    # (No steam wisps: translucent stamped strokes bead up like rope
    # over the dark table. The gloss, droplets and drip say "fresh".)

    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        write_png(draw(), path)
    except OSError:
        # Local run without a writable /output: write beside the program.
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "entry.png")
        write_png(draw(), path)
    print(path)


if __name__ == "__main__":
    main()
