#!/usr/bin/env python3
"""Houston, We Have a Slurp — a cheerful corgi astronaut slurping ramen
in zero gravity beside a big round window overlooking Earth.

Pure Python stdlib. Renders procedurally at 2x supersample, downsamples
to 1024x1024, writes PNG to /output/entry.png (fallback ./output/entry.png).
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = 1024 * S
H = 1024 * S

# palette
INK = (43, 32, 54)
WALL_TOP = (38, 64, 96)
WALL_BOT = (20, 34, 58)
PANEL = (52, 86, 118)
PANEL_D = (34, 58, 84)
METAL = (176, 192, 208)
METAL_D = (110, 130, 152)
SPACE = (8, 14, 38)
EARTH = (42, 128, 224)
EARTH_D = (24, 84, 180)
LAND = (74, 190, 110)
LAND_D = (44, 150, 88)
CLOUD = (245, 250, 255)
ORANGE = (238, 146, 52)
ORANGE_D = (204, 104, 32)
ORANGE_L = (252, 182, 96)
CREAM = (255, 244, 224)
PINK = (248, 150, 158)
BLUSH = (250, 140, 130)
SUIT = (246, 248, 252)
SUIT_SH = (196, 208, 226)
RED = (228, 64, 72)
TEAL = (32, 188, 196)
YELLOW = (252, 196, 52)
NOODLE = (252, 206, 96)
NOODLE_D = (232, 164, 52)
BROTH = (244, 150, 48)
CUP = (232, 72, 64)
CUP_D = (188, 44, 48)
BROWN = (122, 76, 40)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0); x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[i:i + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = col
            px = self.px
            for k in range(i, i + n * 3, 3):
                px[k] = int(px[k] * ia + r * a)
                px[k + 1] = int(px[k + 1] * ia + g * a)
                px[k + 2] = int(px[k + 2] * ia + b * a)

    def rect(self, x, y, w, h, col, alpha=255):
        for yy in range(int(y * S), int((y + h) * S)):
            self.span(yy, int(x * S), int((x + w) * S) - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255, clip=None):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            x0, x1 = int(cx - dx), int(cx + dx)
            if clip:
                ccx, ccy, cr = clip[0] * S, clip[1] * S, clip[2] * S
                dy = y - ccy
                if abs(dy) > cr:
                    continue
                cdx = math.sqrt(cr * cr - dy * dy)
                x0 = max(x0, int(ccx - cdx)); x1 = min(x1, int(ccx + cdx))
            self.span(y, x0, x1, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=255):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        ext = math.sqrt(rx * rx + ry * ry)
        A = (c / rx) ** 2 + (s / ry) ** 2
        for y in range(max(0, int(cy - ext)), min(H - 1, int(cy + ext)) + 1):
            dy = y - cy
            B = 2 * dy * c * s * (1 / (rx * rx) - 1 / (ry * ry))
            C = dy * dy * ((s / rx) ** 2 + (c / ry) ** 2) - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            x0 = int(cx + (-B - sq) / (2 * A))
            x1 = int(cx + (-B + sq) / (2 * A))
            self.span(y, x0, x1, col, alpha)

    def polygon(self, pts, col, alpha=255):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        d = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(d / max(1.0, width * 0.55)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def polyline(self, pts, width, col, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, col, alpha)

    def arc(self, cx, cy, r, a0, a1, width, col, alpha=255):
        steps = max(8, int(abs(a1 - a0) * r / 16))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, col, alpha)

    def ring(self, cx, cy, r, width, col, alpha=255):
        self.arc(cx, cy, r, 0, 360, width, col, alpha)


def bez(p0, p1, p2, p3, n=60):
    pts = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


FONT = {
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'G': ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    ' ': ["00000"] * 7,
}


def text(cv, x, y, s, scale, col):
    cx = x
    for ch in s:
        glyph = FONT.get(ch, FONT[' '])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == '1':
                    cv.rect(cx + c * scale, y + r * scale, scale, scale, col)
        cx += 6 * scale
    return cx - x


def outlined_rot(cv, cx, cy, rx, ry, deg, col, ow=5):
    cv.rot_ellipse(cx, cy, rx + ow, ry + ow, deg, INK)
    cv.rot_ellipse(cx, cy, rx, ry, deg, col)


def outlined_ellipse(cv, cx, cy, rx, ry, col, ow=5, alpha=255):
    cv.ellipse(cx, cy, rx + ow, ry + ow, INK)
    cv.ellipse(cx, cy, rx, ry, col, alpha)


def sparkle(cv, x, y, r, col=(255, 255, 255)):
    cv.line(x - r, y, x + r, y, 3.5, col)
    cv.line(x, y - r, x, y + r, 3.5, col)
    cv.ellipse(x, y, 4, 4, col)


def droplet(cv, x, y, r):
    cv.ellipse(x, y, r + 3, r + 3, INK)
    cv.ellipse(x, y, r, r * 1.12, BROTH)
    cv.ellipse(x - r * 0.35, y - r * 0.4, r * 0.32, r * 0.32, (255, 230, 170))


def draw():
    cv = Canvas()

    # ---------- capsule interior wall ----------
    for yy in range(H):
        t = yy / H
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        cv.span(yy, 0, W - 1, col)
    # wall panels
    for (x, y, w, h) in [(36, 60, 210, 300), (36, 400, 150, 260),
                         (820, 60, 170, 220), (860, 720, 140, 240),
                         (40, 760, 240, 210)]:
        cv.rect(x, y, w, h, PANEL_D)
        cv.rect(x + 8, y + 8, w - 16, h - 16, PANEL)
        for (rx, ry) in [(x + 20, y + 20), (x + w - 20, y + 20),
                         (x + 20, y + h - 20), (x + w - 20, y + h - 20)]:
            cv.ellipse(rx, ry, 6, 6, METAL_D)
            cv.ellipse(rx - 2, ry - 2, 2.5, 2.5, METAL)
    # floor curve
    cv.ellipse(512, 1180, 760, 300, (26, 44, 70))
    cv.arc(512, 1180, 700, 195, 345, 6, TEAL, 120)
    # wall lights
    for (x, y) in [(120, 120), (905, 130), (120, 830)]:
        cv.ellipse(x, y, 34, 34, YELLOW, 60)
        outlined_ellipse(cv, x, y, 16, 16, (255, 240, 190), 4)
    # control panel bottom-left with blinking buttons
    cv.rect(64, 806, 190, 120, INK)
    cv.rect(72, 814, 174, 104, (30, 52, 78))
    for i, c in enumerate([RED, YELLOW, TEAL, LAND, PINK, YELLOW]):
        bx = 100 + (i % 3) * 52; by = 845 + (i // 3) * 46
        cv.ellipse(bx, by, 15, 15, c)
        cv.ellipse(bx - 5, by - 5, 5, 5, (255, 255, 255), 200)
    # mission patch sign top-left
    cv.rect(58, 196, 176, 62, INK)
    cv.rect(64, 202, 164, 50, (240, 246, 255))
    text(cv, 84, 214, "CORGI-1", 3.4, RED)

    # ---------- big round window with Earth ----------
    wx, wy, wr = 618, 424, 338
    cv.ellipse(wx + 14, wy + 18, wr + 34, wr + 34, (10, 18, 34), 140)  # shadow
    cv.ellipse(wx, wy, wr + 30, wr + 30, INK)
    cv.ellipse(wx, wy, wr + 24, wr + 24, METAL_D)
    cv.ellipse(wx, wy, wr + 10, wr + 10, METAL)
    cv.ellipse(wx, wy, wr, wr, SPACE)
    clip = (wx, wy, wr)
    # stars (deterministic pseudo-random)
    seed = 12345
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = wx - wr + (seed % (2 * wr))
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = wy - wr + (seed % (2 * wr))
        if math.hypot(sx - wx, sy - wy) < wr - 14:
            r = 1.6 + (seed % 3)
            cv.ellipse(sx, sy, r, r, (255, 255, 255), 220)
    sparkle(cv, 820, 190, 16)
    sparkle(cv, 430, 150, 12)
    sparkle(cv, 890, 420, 11)
    # Earth, huge, rising from bottom of window
    ex, ey, er = 648, 724, 322
    cv.ellipse(ex, ey, er + 16, er + 16, (120, 200, 255), 90, clip=clip)  # atmosphere
    cv.ellipse(ex, ey, er, er, EARTH, clip=clip)
    cv.ellipse(ex - 90, ey - 110, er * 0.72, er * 0.72, (84, 164, 240), 120, clip=clip)
    # continents
    for (cx, cy, rx, ry, d) in [(520, 560, 95, 55, -18), (700, 520, 80, 46, 14),
                                (620, 640, 110, 52, -8), (800, 630, 70, 60, 22),
                                (470, 680, 62, 42, 10)]:
        cv.rot_ellipse(cx, cy, rx, ry, d, LAND)
        cv.rot_ellipse(cx - rx * 0.25, cy - ry * 0.3, rx * 0.55, ry * 0.55, d, (120, 214, 140))
    # re-clip continent overflow: repaint space ring is complex; instead
    # continents were placed inside window bounds, Earth covers below.
    # clouds: swirly white bands
    for (cx, cy, rx, ry, d) in [(560, 600, 120, 20, -12), (730, 580, 105, 17, 8),
                                (640, 700, 140, 22, -5), (500, 500, 80, 15, -20),
                                (810, 700, 85, 16, 14)]:
        cv.rot_ellipse(cx, cy, rx, ry, d, CLOUD, 215)
    # Earth terminator shading + rim light
    cv.ellipse(ex + 150, ey + 60, er * 0.85, er * 0.85, EARTH_D, 90, clip=clip)
    cv.arc(ex, ey, er - 4, 180, 330, 9, (170, 224, 255), 230)
    # window frame bolts + inner rim highlight
    cv.ring(wx, wy, wr + 3, 5, (220, 232, 244))
    for k in range(12):
        a = math.radians(k * 30 + 15)
        bx, by = wx + (wr + 17) * math.cos(a), wy + (wr + 17) * math.sin(a)
        cv.ellipse(bx, by, 9, 9, METAL_D)
        cv.ellipse(bx - 3, by - 3, 3.5, 3.5, (230, 240, 250))
    # glass reflection streak on window
    cv.rot_ellipse(500, 250, 130, 26, -32, (255, 255, 255), 42)

    # soft shadow of corgi on wall/floor
    cv.rot_ellipse(470, 880, 260, 52, -6, (8, 14, 30), 110)

    # ---------- backpack (behind body, left) ----------
    outlined_rot(cv, 238, 600, 74, 118, 14, (214, 224, 238), 6)
    cv.rot_ellipse(238, 560, 52, 66, 14, TEAL)
    cv.ellipse(222, 512, 13, 13, RED)
    cv.ellipse(252, 512, 13, 13, YELLOW)
    cv.line(268, 520, 330, 470, 16, METAL_D)   # hose toward helmet

    # ---------- legs kicking (short suit legs + orange paws) ----------
    # left leg kicked back-down, right leg paddling forward
    cv.line(360, 740, 282, 836, 74, INK)
    cv.line(360, 740, 282, 836, 60, SUIT)
    cv.line(360, 740, 306, 806, 60, SUIT_SH)  # shading stripe under
    cv.line(360, 740, 282, 836, 44, SUIT)
    outlined_rot(cv, 262, 856, 46, 30, 38, ORANGE, 6)
    for dx in (-18, 0, 18):
        cv.ellipse(262 + dx * 0.8, 876 + abs(dx) * 0.25, 9, 11, CREAM)
    cv.line(520, 752, 586, 850, 74, INK)
    cv.line(520, 752, 586, 850, 60, SUIT)
    cv.line(520, 752, 586, 850, 44, SUIT)
    outlined_rot(cv, 606, 868, 46, 30, -32, ORANGE, 6)
    for dx in (-18, 0, 18):
        cv.ellipse(606 + dx * 0.8, 888 + abs(dx) * 0.25, 9, 11, CREAM)
    # red boot cuffs
    cv.line(306, 802, 282, 836, 66, RED)
    cv.line(562, 816, 586, 850, 66, RED)

    # ---------- body: tiny white spacesuit, tilted ----------
    outlined_rot(cv, 438, 634, 196, 158, -16, SUIT, 7)
    cv.rot_ellipse(486, 690, 150, 112, -16, SUIT_SH, 130)     # shade side
    cv.rot_ellipse(392, 580, 128, 92, -16, (255, 255, 255), 170)  # light side
    # belly patch
    cv.rot_ellipse(452, 668, 104, 84, -16, (255, 250, 238))
    cv.rot_ellipse(452, 668, 104, 84, -16, INK, 0) if False else None
    # belt
    cv.polyline(bez((300, 700), (420, 762), (540, 742), (592, 660)), 20, RED)
    cv.ellipse(452, 724, 24, 18, YELLOW)
    cv.ellipse(452, 724, 24, 18, INK, 0) if False else None
    cv.ring(452, 724, 20, 5, INK)
    # chest control pack
    cv.polygon([(330, 592), (452, 572), (464, 668), (342, 690)], INK)
    cv.polygon([(338, 600), (444, 582), (454, 660), (350, 680)], (226, 236, 248))
    for i, c in enumerate([RED, TEAL, YELLOW]):
        bx, by = 368 + i * 34, 618 - i * 3
        cv.ellipse(bx, by, 12, 12, c)
        cv.ellipse(bx - 4, by - 4, 4, 4, (255, 255, 255))
    cv.rect(362, 642, 62, 10, TEAL)
    cv.rect(362, 642, 40, 10, LAND)
    # mission patch on chest
    cv.ellipse(508, 612, 27, 27, INK)
    cv.ellipse(508, 612, 22, 22, (24, 60, 120))
    cv.ellipse(508, 620, 15, 11, EARTH)
    sparkle(cv, 508, 598, 8, YELLOW)

    # ---------- tail stub wagging out of suit ----------
    outlined_rot(cv, 244, 664, 26, 19, -34, ORANGE, 5)
    cv.rot_ellipse(236, 656, 12, 9, -34, CREAM)

    # ---------- left arm reaching to hold the cup ----------
    cv.line(548, 640, 636, 716, 66, INK)
    cv.line(548, 640, 636, 716, 52, SUIT)
    cv.line(548, 640, 636, 716, 36, (255, 255, 255))

    # ---------- ears (upright, inside helmet) ----------
    for (exx, tilt) in [(318, -16), (540, 16)]:
        cv.polygon([(exx - 52, 330), (exx + 6, 168), (exx + 62, 318)], INK)
        cv.polygon([(exx - 42, 326), (exx + 5, 186), (exx + 50, 314)], ORANGE)
        cv.polygon([(exx - 22, 318), (exx + 5, 222), (exx + 30, 308)], PINK)
        cv.polygon([(exx - 12, 314), (exx + 5, 246), (exx + 18, 304)], (252, 190, 190))

    # ---------- head ----------
    outlined_ellipse(cv, 430, 392, 176, 150, ORANGE, 7)
    cv.ellipse(430, 330, 150, 96, ORANGE_L, 130)          # forehead light
    # white blaze down centre + muzzle
    cv.polygon([(398, 268), (462, 268), (486, 430), (374, 430)], CREAM)
    outlined_ellipse(cv, 430, 466, 108, 74, CREAM, 5)
    cv.ellipse(336, 452, 52, 44, CREAM, 220)              # cheeks
    cv.ellipse(524, 452, 52, 44, CREAM, 220)
    # cheek fluff tufts
    for (x, y, d) in [(268, 440, 24), (592, 440, -24)]:
        outlined_rot(cv, x, y, 34, 20, d, ORANGE, 5)
    # blush
    cv.ellipse(322, 470, 30, 17, BLUSH, 170)
    cv.ellipse(540, 470, 30, 17, BLUSH, 170)
    # eyes: big, shiny, looking toward noodles (right-down)
    for exx in (356, 502):
        cv.ellipse(exx, 396, 27, 34, INK)
        cv.ellipse(exx + 7, 408, 19, 24, (70, 44, 30))
        cv.ellipse(exx + 10, 384, 10, 13, (255, 255, 255))
        cv.ellipse(exx - 6, 416, 5, 6, (255, 255, 255), 220)
    # raised happy eyebrows
    cv.arc(356, 356, 34, 200, 330, 9, ORANGE_D)
    cv.arc(502, 356, 34, 210, 340, 9, ORANGE_D)
    # nose
    outlined_ellipse(cv, 430, 448, 30, 21, (38, 30, 44), 4)
    cv.ellipse(419, 441, 10, 6, (255, 255, 255), 220)
    # open slurping mouth (O shape, tongue) — noodles land here
    cv.ellipse(478, 500, 34, 30, INK)
    cv.ellipse(478, 502, 27, 23, (122, 36, 48))
    cv.ellipse(478, 514, 18, 11, PINK)                   # tongue
    # smile crease left of mouth
    cv.arc(408, 486, 34, 20, 130, 7, INK)

    # ---------- helmet: glass bubble + rim ----------
    cv.ellipse(430, 382, 224, 224, (170, 220, 255), 26)
    cv.ring(430, 382, 224, 13, INK)
    cv.ring(430, 382, 224, 7, (214, 230, 244))
    cv.arc(430, 382, 196, 150, 235, 15, (255, 255, 255), 150)   # glass highlight
    cv.arc(430, 382, 178, 168, 215, 8, (255, 255, 255), 110)
    cv.arc(430, 382, 205, -38, 28, 9, (255, 255, 255), 70)
    # helmet base collar
    cv.polyline(bez((292, 540), (400, 596), (520, 588), (574, 512)), 30, INK)
    cv.polyline(bez((292, 540), (400, 596), (520, 588), (574, 512)), 20, METAL)
    cv.ellipse(430, 578, 17, 13, RED)
    cv.ellipse(430, 578, 17, 13, INK, 0) if False else None
    cv.ring(430, 578, 14, 4, INK)

    # ---------- ramen cup (floating, held from below-left) ----------
    cupx, cupy = 712, 742
    # cup body trapezoid with slight tilt
    cv.polygon([(cupx - 104, cupy - 66), (cupx + 104, cupy - 84),
                (cupx + 76, cupy + 108), (cupx - 70, cupy + 118)], INK)
    cv.polygon([(cupx - 96, cupy - 60), (cupx + 96, cupy - 78),
                (cupx + 68, cupy + 100), (cupx - 62, cupy + 110)], CUP)
    cv.polygon([(cupx + 30, cupy - 72), (cupx + 96, cupy - 78),
                (cupx + 68, cupy + 100), (cupx + 16, cupy + 104)], CUP_D)
    # cream label band + text
    cv.polygon([(cupx - 88, cupy - 6), (cupx + 88, cupy - 22),
                (cupx + 80, cupy + 44), (cupx - 78, cupy + 56)], CREAM)
    text(cv, cupx - 62, cupy - 2, "RAMEN", 4.2, RED)
    # little corgi-face logo on cup
    cv.ellipse(cupx + 2, cupy + 82, 24, 19, ORANGE)
    cv.polygon([(cupx - 20, cupy + 72), (cupx - 14, cupy + 50), (cupx - 2, cupy + 68)], ORANGE)
    cv.polygon([(cupx + 24, cupy + 72), (cupx + 18, cupy + 50), (cupx + 6, cupy + 68)], ORANGE)
    cv.ellipse(cupx - 8, cupy + 80, 3.5, 4.5, INK)
    cv.ellipse(cupx + 12, cupy + 80, 3.5, 4.5, INK)
    cv.ellipse(cupx + 2, cupy + 90, 6, 4.5, INK)
    # broth surface + noodle mound in cup
    cv.ellipse(cupx, cupy - 72, 104, 30, INK)
    cv.ellipse(cupx, cupy - 74, 97, 26, BROTH)
    cv.ellipse(cupx - 26, cupy - 80, 52, 17, NOODLE)
    cv.ellipse(cupx + 34, cupy - 76, 44, 14, NOODLE)
    for (nx, ny) in [(cupx - 60, cupy - 78), (cupx - 8, cupy - 86),
                     (cupx + 48, cupy - 82)]:
        cv.arc(nx, ny, 16, 180, 360, 6, NOODLE_D)
    # narutomaki + egg in cup
    cv.ellipse(cupx + 58, cupy - 84, 17, 12, (255, 255, 255))
    cv.arc(cupx + 58, cupy - 84, 8, 0, 320, 5, PINK)
    cv.ellipse(cupx - 66, cupy - 82, 16, 11, (255, 252, 240))
    cv.ellipse(cupx - 66, cupy - 82, 8, 6, YELLOW)
    # left paw gripping cup side (over cup edge)
    outlined_rot(cv, 624, 724, 40, 30, -24, ORANGE, 6)
    for dx in (-16, 2, 20):
        cv.line(624 + dx, 706, 624 + dx, 724, 5, ORANGE_D)

    # ---------- chopsticks + right arm/paw ----------
    # arm from shoulder to paw gripping sticks
    cv.line(566, 574, 648, 540, 62, INK)
    cv.line(566, 574, 648, 540, 48, SUIT)
    cv.line(566, 574, 648, 540, 32, (255, 255, 255))
    # chopsticks: tips in noodle bundle above cup, handles past paw
    tip1, tip2 = (676, 636), (700, 628)
    end1, end2 = (812, 452), (842, 486)
    cv.line(tip1[0], tip1[1], end1[0], end1[1], 13, INK)
    cv.line(tip2[0], tip2[1], end2[0], end2[1], 13, INK)
    cv.line(tip1[0], tip1[1], end1[0], end1[1], 8, BROWN)
    cv.line(tip2[0], tip2[1], end2[0], end2[1], 8, (150, 98, 54))

    # ---------- noodles: the great zero-G slurp ----------
    # bundle hanging from chopstick tips back into cup
    for off in (-26, -13, 0, 13, 26):
        pts = bez((688 + off * 0.5, 632), (664 + off, 690),
                  (726 + off, 700), (706 + off * 0.8, 676))
        cv.polyline(pts, 11, INK)
        cv.polyline(pts, 7, NOODLE)
    # main strands looping up in an S + a curl, into the mouth
    mouth = (486, 496)
    strand_specs = [
        ((676, 630), (560, 560), (640, 430), mouth),
        ((690, 626), (600, 520), (700, 400), (492, 490)),
        ((662, 638), (520, 600), (560, 460), (480, 502)),
        ((704, 622), (650, 500), (760, 430), (498, 484)),
    ]
    for (p0, p1, p2, p3) in strand_specs:
        pts = bez(p0, p1, p2, p3, 80)
        # add gentle wave
        wpts = []
        for i, (x, y) in enumerate(pts):
            w = math.sin(i * 0.55) * 7
            wpts.append((x + w, y + w * 0.4))
        cv.polyline(wpts, 12, INK)
        cv.polyline(wpts, 7.5, NOODLE)
        cv.polyline([(x - 2, y - 2) for x, y in wpts], 2.5, (255, 238, 180))
    # one escaped noodle curling in a loop-de-loop (the joke)
    loop_pts = []
    for i in range(90):
        t = i / 89
        a = t * math.pi * 3.4
        r = 58 * (1 - t * 0.45)
        loop_pts.append((806 + r * math.cos(a), 348 + r * math.sin(a) * 0.82 - t * 30))
    tail = bez(loop_pts[-1], (760, 300), (700, 330), (664, 300), 30)
    cv.polyline(loop_pts + tail, 11, INK)
    cv.polyline(loop_pts + tail, 7, NOODLE)
    # a second stray strand drifting toward Earth window top
    stray = bez((700, 640), (820, 600), (880, 700), (930, 640), 50)
    cv.polyline(stray, 10, INK)
    cv.polyline(stray, 6, NOODLE)

    # paw wrapped over the chopsticks (drawn last so the grip reads)
    outlined_rot(cv, 696, 522, 44, 33, -38, ORANGE, 6)
    cv.rot_ellipse(684, 508, 20, 13, -38, ORANGE_L)
    for dx in (-20, 0, 20):
        cv.line(696 + dx * 0.72, 500 + dx * 0.42, 688 + dx * 0.72, 526 + dx * 0.42, 5, ORANGE_D)

    # ---------- floating broth droplets, steam, garnish ----------
    for (x, y, r) in [(612, 380, 12), (770, 560, 15), (560, 700, 11),
                      (842, 610, 12), (660, 250, 10), (884, 300, 9),
                      (640, 820, 10), (150, 300, 9)]:
        droplet(cv, x, y, r)
    # steam curls from cup
    for (sx, ph) in [(648, 0), (712, 2), (772, 4)]:
        pts = [(sx + math.sin(i * 0.5 + ph) * 13, 648 - i * 9) for i in range(11)]
        cv.polyline(pts, 7, (255, 255, 255), 110)
    # floating narutomaki + green onion bits + carrot star
    cv.ellipse(146, 392, 30, 30, INK)
    cv.ellipse(146, 392, 25, 25, (255, 255, 255))
    cv.arc(146, 392, 13, 0, 330, 8, PINK)
    cv.arc(146, 392, 5, 0, 330, 5, PINK)
    for (x, y) in [(590, 250), (860, 760), (360, 150), (920, 520)]:
        cv.ring(x, y, 11, 7, LAND)
    star = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 26 if i % 2 == 0 else 12
        star.append((168 + r * math.cos(a), 560 + r * math.sin(a)))
    cv.polygon([(x, y) for x, y in star], INK)
    star2 = [(168 + (x - 168) * 0.82, 560 + (y - 560) * 0.82) for x, y in star]
    cv.polygon(star2, (250, 140, 60))
    # floating spoon
    cv.line(120, 680, 196, 612, 13, INK)
    cv.line(120, 680, 196, 612, 8, METAL)
    outlined_rot(cv, 214, 596, 30, 20, -42, METAL, 5)
    cv.rot_ellipse(214, 596, 19, 11, -42, (226, 236, 248))
    # seasoning packet drifting
    cv.polygon([(872, 836), (946, 812), (962, 884), (888, 908)], INK)
    cv.polygon([(880, 838), (940, 818), (954, 880), (894, 900)], YELLOW)
    cv.polygon([(880, 838), (940, 818), (946, 842), (886, 862)], RED)
    sparkle(cv, 916, 866, 10, (255, 255, 255))

    # vignette corners
    for (x, y) in [(0, 0), (1024, 0), (0, 1024), (1024, 1024)]:
        cv.ellipse(x, y, 300, 300, (6, 10, 24), 70)

    return cv


def downsample(cv):
    out = bytearray(1024 * 1024 * 3)
    px = cv.px
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 2 * x * 3
            i1 = r1 + 2 * x * 3
            j = o + x * 3
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rgb = downsample(draw())
    try:
        size = write_png("/output/entry.png", rgb)
        print(f"wrote /output/entry.png ({size} bytes)")
    except OSError:
        size = write_png(os.path.join("output", "entry.png"), rgb)
        print(f"wrote output/entry.png ({size} bytes)")


if __name__ == "__main__":
    main()
