#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded cushion, no regrets.

Stdlib-only editorial cartoon renderer. Draws at 2x and box-downsamples
to a 1024x1024 PNG written to /output/entry.png (argv[1] overrides,
for local testing).
"""
import math
import os
import struct
import sys
import zlib

SS = 2                      # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS

# ---- palette: limited and punchy -------------------------------------------
INK    = (43, 32, 40)       # near-black plum outline
WALL   = (255, 226, 178)    # warm cream wall
WALL_D = (247, 205, 145)
FLOOR  = (176, 106, 66)     # wood floor
FLOOR_D = (150, 86, 52)
RUG    = (196, 64, 74)      # red rug
RUG_D  = (165, 48, 60)
SOFA   = (22, 122, 128)     # teal sofa
SOFA_D = (15, 92, 102)
SOFA_L = (42, 152, 156)
CUSH   = (240, 166, 60)     # burst cushion cover: mustard
CUSH_D = (205, 128, 38)
GOLD   = (238, 168, 62)     # retriever gold
GOLD_D = (206, 128, 40)     # ears / shading
GOLD_L = (250, 199, 105)
CREAM  = (255, 238, 205)    # muzzle / chest
FLUFF  = (255, 252, 246)
FLUFF_S = (228, 222, 210)   # fluff shadow
PINK   = (244, 114, 140)    # tongue / inner ear
NOSE   = (52, 36, 44)
WHITE  = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def _set_row(self, y, x0, x1, col):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def fill_all(self, col):
        self.px[:] = bytes(col) * (SW * SH)

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._set_row(y, int(x0 * SS), int(x1 * SS) - 1, col)

    def poly(self, pts, col):
        """Scanline polygon fill; pts in logical coords."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y_lo, y_hi = int(min(ys)), int(max(ys))
        n = len(p)
        edges = [(p[i], p[(i + 1) % n]) for i in range(n)]
        for y in range(max(0, y_lo), min(SH - 1, y_hi) + 1):
            yc = y + 0.5
            xs = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._set_row(y, int(xs[i]), int(xs[i + 1]), col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        if rot == 0.0:
            for y in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
                dy = (y / SS + 0.5 / SS - cy) / ry
                if abs(dy) >= 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                self._set_row(y, int((cx - dx) * SS), int((cx + dx) * SS), col)
        else:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(64):
                t = 2 * math.pi * i / 64
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(pts, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def line(self, a, b, width, col):
        """Thick round-capped segment."""
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.poly([(ax + nx, ay + ny), (bx + nx, by + ny),
                   (bx - nx, by - ny), (ax - nx, ay - ny)], col)
        self.circle(ax, ay, width / 2, col)
        self.circle(bx, by, width / 2, col)

    def polyline(self, pts, width, col, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            self.line(seq[i], seq[i + 1], width, col)

    def shape(self, pts, fill, outline=INK, ow=7):
        if fill is not None:
            self.poly(pts, fill)
        if outline is not None:
            self.polyline(pts, ow, outline, closed=True)

    def blob(self, cx, cy, rx, ry, fill, outline=INK, ow=7, rot=0.0):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, outline, rot)
        if fill is not None:
            self.ellipse(cx, cy, rx, ry, fill, rot)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=INK, ow=7):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for i in range(9):
                t = math.radians(a0 + i * 11.25)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        self.shape(pts, fill, outline, ow)


def bez(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def curve(segments):
    """Join cubic segments [(p0,p1,p2,p3), ...] into one point list."""
    pts = []
    for seg in segments:
        part = bez(*seg)
        pts.extend(part[1:] if pts else part)
    return pts


# ---- tiny stroke font (grid 4 wide, 6 tall) --------------------------------
GLYPHS = {
    'A': [[(0, 6), (2, 0), (4, 6)], [(0.9, 4), (3.1, 4)]],
    'C': [[(4, 1.2), (2.6, 0), (1, 0.4), (0, 2), (0, 4), (1, 5.6),
           (2.6, 6), (4, 4.8)]],
    'D': [[(0, 0), (0, 6)], [(0, 0), (2.6, 0.4), (4, 2.4), (4, 3.6),
                              (2.6, 5.6), (0, 6)]],
    'E': [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3.2, 3)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'I': [[(2, 0), (2, 6)], [(0.4, 0), (3.6, 0)], [(0.4, 6), (3.6, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    'O': [[(2, 0), (3.6, 0.8), (4, 3), (3.6, 5.2), (2, 6), (0.4, 5.2),
           (0, 3), (0.4, 0.8), (2, 0)]],
    'R': [[(0, 6), (0, 0), (2.8, 0), (4, 1.4), (2.8, 3), (0, 3)],
          [(2.2, 3), (4, 6)]],
    'S': [[(4, 1), (2.6, 0), (0.8, 0.6), (0, 2), (1.2, 3.2), (3.2, 3.8),
           (4, 4.8), (3, 6), (0.8, 6), (0, 5)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'U': [[(0, 0), (0, 4), (1, 6), (3, 6), (4, 4), (4, 0)]],
    '.': [[(2, 5.6), (2, 6)]],
    '!': [[(2, 0), (2, 4)], [(2, 5.6), (2, 6)]],
    ' ': [],
}


def draw_text(cv, text, cx, cy, size, col, width=9):
    """size = glyph height in logical px; centred on (cx, cy)."""
    unit = size / 6.0
    adv = 5.4 * unit
    total = adv * len(text) - 1.4 * unit
    x = cx - total / 2
    y = cy - size / 2
    for ch in text:
        for stroke in GLYPHS[ch]:
            pts = [(x + gx * unit, y + gy * unit) for gx, gy in stroke]
            cv.polyline(pts, width, col)
        x += adv


def fluff(cv, cx, cy, scale=1.0, seed=0):
    """A merged cloud of white puffs with one shared ink outline."""
    puffs = [(-46, 8, 34), (-18, -14, 42), (16, -18, 46), (48, 4, 36),
             (26, 18, 38), (-24, 20, 38), (0, 4, 48)]
    for dx, dy, r in puffs:
        cv.circle(cx + dx * scale, cy + dy * scale, (r + 5) * scale, INK)
    for dx, dy, r in puffs:
        cv.circle(cx + dx * scale, cy + dy * scale, r * scale, FLUFF)
    # soft shadow scoops so it reads as stuffing, not snowballs
    cv.polyline([(cx - 40 * scale, cy + 16 * scale),
                 (cx - 14 * scale, cy + 28 * scale),
                 (cx + 12 * scale, cy + 20 * scale)], 5 * scale, FLUFF_S)
    cv.polyline([(cx + 6 * scale, cy - 26 * scale),
                 (cx + 28 * scale, cy - 16 * scale)], 5 * scale, FLUFF_S)


def draw(cv):
    # ---------- room ----------
    cv.fill_all(WALL)
    cv.rect(0, 806, W, H, FLOOR)
    for i, y in enumerate(range(846, H, 44)):          # floor boards
        cv.line((0, y), (W, y), 4, FLOOR_D)
    cv.line((0, 806), (W, 806), 8, INK)
    # wallpaper dots, sparse
    for gy in range(70, 760, 118):
        for gx in range(60, 1000, 118):
            if (gx // 118 + gy // 118) % 2 == 0:
                cv.circle(gx, gy, 7, WALL_D)
    # rug
    cv.blob(512, 946, 470, 78, RUG, INK, 7)
    cv.ellipse(512, 946, 392, 56, RUG_D)
    cv.ellipse(512, 946, 318, 40, RUG)

    # crooked framed certificate, top-left: the "good boy" era is over
    frame = [(58, 74), (268, 44), (292, 238), (82, 268)]
    cv.shape(frame, (255, 248, 230), INK, 9)
    inner = [(84, 96), (250, 72), (268, 218), (102, 242)]
    cv.shape(inner, (255, 255, 255), GOLD_D, 5)
    # paw print in the frame
    cv.ellipse(178, 182, 34, 27, GOLD_D, rot=-0.15)
    for dx, dy in ((-42, -34), (-15, -48), (14, -48), (42, -32)):
        cv.ellipse(178 + dx, 182 + dy, 13, 17, GOLD_D, rot=dx / 90)

    # ---------- sofa ----------
    # back
    cv.rrect(118, 330, 906, 700, 70, SOFA, INK, 9)
    cv.rrect(150, 362, 874, 668, 54, SOFA_L, None)
    # back cushions (left one intact, right one slumped)
    cv.rrect(168, 384, 452, 640, 46, SOFA, INK, 8)
    cv.rrect(572, 384, 856, 640, 46, SOFA, INK, 8)
    for bx, by in ((310, 470), (310, 560), (714, 470), (714, 560)):
        cv.circle(bx, by, 10, SOFA_D)
    # seat base
    cv.rrect(96, 640, 928, 826, 44, SOFA_D, INK, 9)
    cv.rrect(140, 648, 884, 726, 34, SOFA, None)
    # armrests
    cv.rrect(64, 452, 212, 820, 62, SOFA, INK, 9)
    cv.rrect(812, 452, 960, 820, 62, SOFA, INK, 9)
    cv.ellipse(138, 486, 66, 34, SOFA_L)
    cv.ellipse(886, 486, 66, 34, SOFA_L)
    # little wooden feet
    cv.shape([(150, 820), (196, 820), (188, 862), (158, 862)], FLOOR_D, INK, 6)
    cv.shape([(828, 820), (874, 820), (866, 862), (836, 862)], FLOOR_D, INK, 6)

    # ---------- the exploded cushion (mustard cover, burst wide open) ----
    # torn cover flaps splayed either side of where the dog sits
    left_flap = curve([
        ((430, 606), (330, 540), (226, 556), (188, 648)),
        ((188, 648), (206, 736), (272, 788), (364, 796)),
        ((364, 796), (424, 796), (446, 706), (430, 606)),
    ])
    cv.shape(left_flap, CUSH, INK, 8)
    right_flap = curve([
        ((594, 606), (694, 540), (798, 556), (836, 648)),
        ((836, 648), (818, 736), (752, 788), (660, 796)),
        ((660, 796), (600, 796), (578, 706), (594, 606)),
    ])
    cv.shape(right_flap, CUSH, INK, 8)
    # jagged torn seams the stuffing burst through
    for pts in ([(214, 624), (254, 660), (228, 694), (276, 728), (252, 762)],
                [(810, 624), (770, 660), (796, 694), (748, 728), (772, 762)]):
        cv.polyline(pts, 8, CUSH_D)
    # stitching dashes along the surviving cover edges
    for sx in range(240, 420, 36):
        cv.line((sx, 776), (sx + 18, 772), 6, CUSH_D)
    for sx in range(624, 790, 36):
        cv.line((sx, 772), (sx + 18, 776), 6, CUSH_D)
    # cushion buttons, popped clean off
    cv.blob(316, 676, 15, 15, CUSH_D, INK, 5)
    cv.blob(708, 676, 15, 15, CUSH_D, INK, 5)
    # burst star-lines above the wreck, clear of the armrests
    for a, b in (((262, 548), (238, 496)), ((762, 548), (786, 496)),
                 ((300, 560), (268, 522)), ((724, 560), (756, 522))):
        cv.line(a, b, 10, INK)
    # small puffs still squeezing out of the torn seams
    fluff(cv, 262, 688, 0.34)
    fluff(cv, 762, 688, 0.34)

    # fluff erupting behind / beside the dog (kept off the torn cover)
    fluff(cv, 300, 596, 0.85)
    fluff(cv, 728, 592, 0.9)
    fluff(cv, 396, 716, 0.8)
    fluff(cv, 634, 720, 0.85)

    # ---------- tail: thumping, deeply unbothered ----------
    tail = curve([
        ((660, 726), (786, 742), (872, 690), (892, 584)),
        ((892, 584), (930, 690), (866, 792), (730, 812)),
        ((730, 812), (682, 812), (656, 780), (660, 726)),
    ])
    cv.shape(tail, GOLD, INK, 8)
    cv.polyline([(836, 664), (872, 620)], 7, GOLD_D)
    cv.polyline([(800, 712), (850, 676)], 7, GOLD_D)
    # thump motion arcs, tucked inside the frame
    for r in (40, 66):
        pts = [(892 + r * math.cos(math.radians(a)),
                612 + r * math.sin(math.radians(a)))
               for a in range(-58, 30, 8)]
        cv.polyline(pts, 8, INK)

    # ---------- dog body: planted proudly in the middle ----------
    body = curve([
        ((512, 428), (404, 428), (344, 528), (340, 650)),
        ((340, 650), (336, 764), (404, 824), (512, 824)),
        ((512, 824), (620, 824), (688, 764), (684, 650)),
        ((684, 650), (680, 528), (620, 428), (512, 428)),
    ])
    cv.shape(body, GOLD, INK, 9)
    # haunches
    cv.blob(372, 726, 86, 104, GOLD, INK, 8, rot=0.25)
    cv.blob(652, 726, 86, 104, GOLD, INK, 8, rot=-0.25)
    # cream chest bib
    chest = curve([
        ((512, 470), (446, 470), (420, 560), (428, 664)),
        ((428, 664), (434, 756), (466, 806), (512, 806)),
        ((512, 806), (558, 806), (590, 756), (596, 664)),
        ((596, 664), (604, 560), (578, 470), (512, 470)),
    ])
    cv.poly(chest, CREAM)
    cv.polyline([(452, 620), (472, 700), (462, 768)], 6, (238, 214, 170))
    cv.polyline([(572, 620), (552, 700), (562, 768)], 6, (238, 214, 170))

    # planted front leg (right), tapered; its paw lands on the fluff later
    leg = curve([
        ((560, 632), (612, 620), (638, 680), (640, 770)),
        ((640, 770), (640, 806), (556, 806), (556, 760)),
        ((556, 760), (554, 690), (560, 632), (560, 632)),
    ])
    cv.shape(leg, GOLD, INK, 8)
    # (the left front leg is the raised denial paw, drawn over the ear)

    # ---------- head ----------
    # long floppy ears first (behind skull)
    ear_l = curve([
        ((404, 252), (322, 268), (292, 380), (312, 500)),
        ((312, 500), (324, 572), (388, 588), (420, 530)),
        ((420, 530), (442, 430), (440, 320), (404, 252)),
    ])
    cv.shape(ear_l, GOLD_D, INK, 8)
    ear_r = curve([
        ((620, 252), (702, 268), (732, 380), (712, 500)),
        ((712, 500), (700, 572), (636, 588), (604, 530)),
        ((604, 530), (582, 430), (584, 320), (620, 252)),
    ])
    cv.shape(ear_r, GOLD_D, INK, 8)
    cv.polyline([(356, 330), (344, 460), (368, 540)], 7, (176, 104, 30))
    cv.polyline([(668, 330), (680, 460), (656, 540)], 7, (176, 104, 30))

    # skull
    skull = curve([
        ((512, 196), (416, 196), (368, 272), (372, 368)),
        ((372, 368), (376, 462), (436, 522), (512, 522)),
        ((512, 522), (588, 522), (648, 462), (652, 368)),
        ((652, 368), (656, 272), (608, 196), (512, 196)),
    ])
    cv.shape(skull, GOLD, INK, 9)
    # forehead tuft
    cv.polyline([(472, 214), (492, 182), (512, 210), (534, 180), (550, 214)],
                9, GOLD_D)

    # muzzle: cream, broad, faintly smiling
    cv.blob(512, 452, 108, 78, CREAM, INK, 8)
    # nose
    cv.blob(512, 408, 46, 34, NOSE, INK, 6)
    cv.ellipse(494, 394, 15, 9, (140, 118, 128), rot=-0.4)
    cv.line((512, 440), (512, 466), 7, INK)
    # smug asymmetric smirk, tongue lolling out one side
    smirk = bez((448, 470), (486, 502), (548, 502), (584, 456), 24)
    cv.polyline(smirk, 9, INK)
    tongue = curve([
        ((548, 486), (574, 484), (592, 506), (586, 540)),
        ((586, 540), (580, 570), (548, 570), (538, 542)),
        ((538, 542), (532, 510), (548, 486), (548, 486)),
    ])
    cv.shape(tongue, PINK, INK, 7)
    cv.line((562, 508), (560, 548), 6, (214, 82, 112))
    # one smug little fang-tooth poking over the smirk
    cv.shape([(470, 486), (494, 492), (484, 520), (472, 506)], WHITE, INK, 5)

    # half-lidded eyes, glancing sideways away from the evidence
    for ex in (446, 578):
        cv.blob(ex, 344, 34, 30, WHITE, INK, 7)
        cv.circle(ex - 13, 350, 15, NOSE)          # pupils averted left
        cv.circle(ex - 18, 344, 5, WHITE)
        # heavy smug eyelid
        lid = bez((ex - 38, 330), (ex - 10, 308), (ex + 22, 310),
                  (ex + 38, 334), 20)
        cv.polyline(lid, 11, INK)
        cv.poly([(ex - 38, 330), (ex + 38, 334), (ex + 30, 318),
                 (ex - 28, 316)], GOLD)
        cv.polyline(lid, 9, INK)
    # one brow raised in theatrical innocence
    cv.polyline(bez((404, 292), (436, 272), (472, 272), (492, 290), 16), 10, INK)
    cv.polyline(bez((536, 300), (566, 288), (600, 290), (620, 304), 16), 10, INK)
    # rosy cheek smudges
    cv.ellipse(404, 428, 26, 15, (246, 170, 120), rot=0.3)
    cv.ellipse(620, 428, 26, 15, (246, 170, 120), rot=-0.3)

    # red collar with a gold tag: a respectable dog, obviously
    collar = curve([
        ((414, 500), (470, 548), (554, 548), (610, 500)),
        ((610, 500), (612, 536), (556, 584), (512, 584)),
        ((512, 584), (468, 584), (412, 536), (414, 500)),
    ])
    cv.shape(collar, RUG, INK, 7)
    cv.blob(512, 592, 24, 24, CUSH, INK, 6)
    cv.circle(512, 592, 9, CUSH_D)

    # ---------- raised paw: the universal "wasn't me" ----------
    arm = curve([
        ((446, 612), (356, 580), (282, 492), (262, 402)),
        ((262, 402), (256, 352), (306, 330), (340, 372)),
        ((340, 372), (366, 458), (410, 530), (458, 562)),
        ((458, 562), (478, 614), (446, 612), (446, 612)),
    ])
    cv.shape(arm, GOLD, INK, 8)
    # paw pad facing the viewer, fluff stuck to it
    cv.blob(298, 344, 54, 60, GOLD_L, INK, 8, rot=-0.15)
    cv.ellipse(298, 364, 23, 18, PINK, rot=-0.15)
    for dx, dy in ((-34, -32), (-12, -44), (12, -44), (34, -30)):
        cv.ellipse(298 + dx, 344 + dy, 11, 15, PINK, rot=dx / 80)
    # denial wave arcs by the paw, swept to its left so they clear
    # both the framed certificate above and the ear behind
    for r in (76, 102):
        pts = [(298 + r * math.cos(math.radians(a)),
                344 + r * math.sin(math.radians(a)))
               for a in range(148, 224, 8)]
        cv.polyline(pts, 8, INK)

    # fluff worn as a hat, fluff on the muzzle: caught red-pawed
    fluff(cv, 512, 188, 0.62)
    fluff(cv, 618, 470, 0.34)
    fluff(cv, 402, 560, 0.4)
    fluff(cv, 262, 428, 0.36)

    # ---------- foreground fluff drifts ----------
    fluff(cv, 512, 856, 1.3)
    fluff(cv, 196, 884, 1.2)
    fluff(cv, 832, 888, 1.25)
    fluff(cv, 356, 950, 1.0)
    fluff(cv, 678, 954, 1.05)
    fluff(cv, 96, 976, 0.85)
    fluff(cv, 934, 972, 0.9)

    # torn-off corners of cushion cover, flung onto the fluff
    scrap = curve([
        ((330, 912), (392, 876), (462, 894), (468, 938)),
        ((468, 938), (470, 976), (398, 992), (356, 966)),
        ((356, 966), (322, 946), (318, 928), (330, 912)),
    ])
    cv.shape(scrap, CUSH, INK, 7)
    cv.polyline([(352, 926), (392, 948), (364, 966), (412, 972)], 7, CUSH_D)

    # paws planted proudly ON TOP of the fluff
    cv.blob(582, 818, 56, 31, GOLD_L, INK, 8)
    cv.blob(322, 824, 64, 31, GOLD_L, INK, 8, rot=0.1)
    cv.blob(726, 824, 62, 31, GOLD_L, INK, 8, rot=-0.1)
    for base, by in ((582, 818), (322, 824), (726, 824)):
        for dx in (-26, 0, 26):
            cv.line((base + dx, by - 18), (base + dx, by + 8), 6, INK)
    fluff(cv, 492, 798, 0.5)

    # ---------- airborne puffs ----------
    for px, py, s in ((150, 330, 0.5), (880, 320, 0.55), (238, 470, 0.42),
                      (806, 478, 0.45), (118, 560, 0.4), (916, 566, 0.42),
                      (330, 150, 0.4), (700, 132, 0.36)):
        fluff(cv, px, py, s)
    # loose mini-puffs still drifting between the big ones, so the
    # explosion fills the air instead of only ringing the sofa
    for tx, ty, ts in ((196, 420, 0.26), (852, 408, 0.28), (410, 104, 0.24),
                       (806, 232, 0.26), (96, 676, 0.24), (936, 684, 0.25)):
        fluff(cv, tx, ty, ts)
    # stray tuft clinging to the chest bib: caught wearing the evidence
    fluff(cv, 486, 696, 0.22)

    # ---------- speech bubble: the denial itself ----------
    cv.rrect(548, 40, 986, 196, 46, WHITE, INK, 9)
    # tail pointing down-left toward the dog's mouth
    cv.shape([(664, 188), (732, 188), (640, 292)], WHITE, None)
    cv.polyline([(664, 184), (640, 292)], 9, INK)
    cv.polyline([(732, 184), (640, 292)], 9, INK)
    draw_text(cv, "THE CUSHION", 767, 92, 40, INK, width=9)
    draw_text(cv, "STARTED IT.", 767, 150, 40, INK, width=9)


def downsample(cv):
    """2x2 box average from supersampled buffer to 1024x1024 rows."""
    src = cv.px
    rows = []
    stride = SW * 3
    for y in range(H):
        row = bytearray(W * 3)
        base0 = (2 * y) * stride
        base1 = base0 + stride
        for x in range(W):
            i0 = base0 + 6 * x
            i1 = base1 + 6 * x
            o = 3 * x
            row[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            row[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] +
                          src[i1 + 4] + 2) >> 2
            row[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] +
                          src[i1 + 5] + 2) >> 2
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    cv = Canvas()
    draw(cv)
    size = write_png(out, downsample(cv))
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
