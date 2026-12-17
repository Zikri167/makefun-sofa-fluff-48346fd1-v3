#!/usr/bin/env python3
"""Golden retriever denying the exploded sofa cushion.
Pure stdlib rasterizer (scanline polygon fills, 2x supersampling)
with a hand-written PNG encoder. Deterministic output.
"""
import math
import struct
import sys
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS

# ---- palette -------------------------------------------------------------
INK = (43, 26, 16)          # very dark brown outline
WALL = (246, 233, 210)
WALL_SH = (238, 220, 190)
FLOOR = (176, 122, 69)
FLOOR_D = (150, 100, 55)
RUG = (216, 154, 44)        # mustard
RUG_IN = (196, 128, 52)     # caramel
NAVY_D = (29, 36, 80)
NAVY = (38, 48, 104)
NAVY_L = (54, 68, 143)
NAVY_XL = (72, 88, 168)
CRATER = (16, 14, 38)
FLAP = (44, 54, 116)
FLUFF = (255, 248, 236)
FLUFF_SH = (244, 233, 211)
FLUFF_OL = (176, 140, 96)
GOLD = (242, 184, 75)
GOLD_D = (205, 138, 44)
EAR = (185, 111, 36)
CREAM = (255, 241, 214)
NOSE = (32, 24, 22)
EYE_BR = (92, 52, 24)
PAD = (146, 84, 62)
PAD_D = (112, 60, 44)
BLUSH = (246, 168, 140)
TONGUE = (240, 130, 140)
WHITE = (255, 255, 255)

fb = bytearray(CW * CH * 3)


def _span(y, x0, x1, col):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW, x1)
    if x1 <= x0:
        return
    i = (y * CW + x0) * 3
    fb[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)


def poly(pts, col):
    """Scanline even-odd fill. pts in 1024-space."""
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = p[i]
            x2, yy2 = p[(i + 1) % n]
            if yy1 == yy2:
                continue
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(round(xs[i])), int(round(xs[i + 1])), col)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, seg=56):
    cr, sr = math.cos(rot), math.sin(rot)
    out = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return out


def ell(cx, cy, rx, ry, col, rot=0.0, outline=None, ow=6):
    if outline is not None:
        poly(ellipse_pts(cx, cy, rx + ow, ry + ow, rot), outline)
    poly(ellipse_pts(cx, cy, rx, ry, rot), col)


def rrect_pts(x, y, w, h, r, seg=10):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def rrect(x, y, w, h, r, col, outline=None, ow=7):
    if outline is not None:
        poly(rrect_pts(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow), outline)
    poly(rrect_pts(x, y, w, h, r), col)


def circle(cx, cy, r, col, outline=None, ow=5):
    ell(cx, cy, r, r, col, outline=outline, ow=ow)


def thick_line(pts, width, col):
    """Stamp circles along a polyline (1024-space)."""
    r = width / 2.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        d = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(d / 4))
        for s in range(steps + 1):
            t = s / steps
            poly(ellipse_pts(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, seg=20), col)


def arc_pts(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def puff(cx, cy, r, seed=0):
    """A cluster of overlapping fluff circles with soft outline."""
    blobs = [(0, 0, 1.0), (-0.62, 0.18, 0.68), (0.62, 0.15, 0.72),
             (-0.3, -0.42, 0.62), (0.34, -0.4, 0.66), (0.05, 0.42, 0.7)]
    for dx, dy, s in blobs:
        circle(cx + dx * r, cy + dy * r, r * s, FLUFF_OL)
    for dx, dy, s in blobs:
        circle(cx + dx * r, cy + dy * r, max(2.0, r * s - 4), FLUFF)
    # a shaded crescent blob for volume
    ell(cx + 0.24 * r, cy + 0.4 * r, r * 0.4, r * 0.26, FLUFF_SH)
    circle(cx - 0.2 * r, cy - 0.32 * r, r * 0.24, WHITE)


def starburst(cx, cy, rx, ry, spikes, inner, col, phase=0.0):
    pts = []
    for i in range(spikes * 2):
        a = phase + math.pi * i / spikes
        f = 1.0 if i % 2 == 0 else inner
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    poly(pts, col)


def scallop_burst(cx, cy, rx, ry, lobes, amp, col, phase=0.0):
    """Puffy cloud-burst silhouette: radius modulated by a sine."""
    pts = []
    for i in range(160):
        a = 2 * math.pi * i / 160
        f = 1.0 - amp + amp * (0.5 + 0.5 * math.sin(lobes * a + phase)) ** 0.7
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    poly(pts, col)


def jagged_ellipse(cx, cy, rx, ry, col, spikes=14, jag=0.22, phase=0.3):
    pts = []
    for i in range(spikes * 2):
        a = phase + math.pi * i / spikes
        f = 1.0 if i % 2 == 0 else 1.0 - jag
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    poly(pts, col)


# ---- scene ---------------------------------------------------------------

def draw_room():
    poly([(0, 0), (W, 0), (W, 768), (0, 768)], WALL)
    poly([(0, 768), (W, 768), (W, H), (0, H)], FLOOR)
    for i, y in enumerate(range(800, H, 52)):          # floor planks
        thick_line([(0, y), (W, y)], 5, FLOOR_D)
        x = 180 + (i * 263) % 640
        thick_line([(x, y), (x, y + 52)], 5, FLOOR_D)
    poly([(0, 748), (W, 748), (W, 772), (0, 772)], WALL_SH)   # baseboard
    thick_line([(0, 748), (W, 748)], 6, INK)
    # rug
    ell(512, 892, 452, 118, RUG, outline=INK, ow=7)
    ell(512, 892, 392, 92, RUG_IN)
    ell(512, 892, 318, 66, RUG)
    # tilted picture frame, upper left (no text)
    cx, cy, rot = 168, 168, math.radians(-9)
    def rotp(dx, dy):
        return (cx + dx * math.cos(rot) - dy * math.sin(rot),
                cy + dx * math.sin(rot) + dy * math.cos(rot))
    poly([rotp(-104, -84), rotp(104, -84), rotp(104, 84), rotp(-104, 84)], INK)
    poly([rotp(-92, -72), rotp(92, -72), rotp(92, 72), rotp(-92, 72)], (120, 84, 48))
    poly([rotp(-78, -58), rotp(78, -58), rotp(78, 58), rotp(-78, 58)], (196, 226, 238))
    sx, sy = rotp(38, -26)
    circle(sx, sy, 24, (250, 198, 64))
    poly([rotp(-78, 58), rotp(-30, 2), rotp(18, 34), rotp(48, 8), rotp(78, 40),
          rotp(78, 58)], (110, 168, 92))
    # small round wall clock right, hands askew (storytelling, no numbers)
    circle(872, 150, 58, WHITE, outline=INK, ow=8)
    thick_line([(872, 150), (872, 112)], 9, INK)
    thick_line([(872, 150), (902, 164)], 9, INK)
    circle(872, 150, 8, INK)


def draw_sofa():
    # legs
    for x in (120, 860):
        rrect(x, 786, 44, 58, 10, (92, 58, 34), outline=INK, ow=6)
    # backrest shell: wide three-seater, nearly edge to edge
    rrect(76, 296, 872, 372, 64, NAVY_D, outline=INK, ow=9)
    # three back cushions; vertical seams land beside the head/ears
    for i, x in enumerate((104, 381, 658)):
        rrect(x, 322, 262, 282, 44, NAVY if i != 1 else NAVY_L, outline=INK, ow=6)
        # piping line so each cushion reads as its own padded section
        thick_line([(x + 26, 356), (x + 26, 570)], 6, NAVY_D)
        thick_line([(x + 236, 356), (x + 236, 570)], 6, NAVY_D)
    circle(235, 430, 11, NAVY_D, outline=INK, ow=4)   # left button
    circle(789, 430, 11, NAVY_D, outline=INK, ow=4)   # right button
    # base
    rrect(76, 612, 872, 196, 40, NAVY_D, outline=INK, ow=9)
    # intact seat cushions: bright navy, clearly whole beside the crater.
    # left one tilted, nearly sliding off; right one neat.
    poly([(172, 628), (414, 604), (434, 724), (186, 750)], INK)
    poly([(182, 636), (406, 614), (422, 714), (196, 740)], NAVY_XL)
    thick_line([(204, 660), (396, 640)], 8, (96, 116, 196))
    thick_line([(212, 702), (398, 686)], 7, NAVY)
    circle(300, 672, 10, NAVY, outline=INK, ow=4)     # seat button, intact
    rrect(612, 610, 242, 120, 28, NAVY_XL, outline=INK, ow=7)
    thick_line([(638, 640), (830, 640)], 8, (96, 116, 196))
    thick_line([(638, 694), (830, 694)], 7, NAVY)
    circle(726, 668, 10, NAVY, outline=INK, ow=4)     # seat button, intact
    # exploded centre crater: big jagged dark hole between the cushions
    jagged_ellipse(512, 678, 172, 92, INK, spikes=15, jag=0.32, phase=0.2)
    jagged_ellipse(512, 678, 158, 80, CRATER, spikes=15, jag=0.32, phase=0.2)
    for pts in ([(414, 636), (482, 664), (434, 714), (400, 676)],      # left flap
                [(610, 634), (546, 668), (594, 718), (626, 674)],      # right flap
                [(458, 734), (512, 692), (568, 736), (512, 762)]):     # front flap
        poly(pts, INK)
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        poly([(cx + (x - cx) * 0.82, cy + (y - cy) * 0.82) for x, y in pts], FLAP)
    # armrests on top of everything sofa, pushed to the frame edges
    for x in (30, 838):
        rrect(x, 462, 156, 330, 58, NAVY, outline=INK, ow=9)
        ell(x + 78, 486, 62, 40, NAVY_L, outline=INK, ow=6)
        thick_line([(x + 30, 560), (x + 30, 720)], 7, NAVY_D)


def draw_halo_and_fluff_back():
    # scalloped burst of stuffing behind the dog; narrow enough that the
    # three back cushions and their seams stay visible beside the head
    scallop_burst(512, 458, 306, 214, 13, 0.16, FLUFF_OL, phase=0.4)
    scallop_burst(512, 458, 294, 202, 13, 0.16, FLUFF, phase=0.4)
    scallop_burst(512, 458, 236, 168, 11, 0.14, FLUFF_SH, phase=1.1)
    # puffs studding the burst rim so it reads as stuffing, not a pillow
    for cx, cy, r in ((200, 420, 36), (824, 420, 36)):
        puff(cx, cy, r)
    # puffs bursting from the crater rim, tucked against the hips so the
    # intact seat cushions beside them stay uncovered
    for cx, cy, r in ((396, 652, 40), (628, 644, 42),
                      (420, 724, 38), (604, 726, 38)):
        puff(cx, cy, r)


def draw_crater_front():
    """The exploded middle seat, drawn in front of the dog's hips: jagged
    dark tear ring, torn fabric flaps hanging over the sofa front,
    stuffing bursting out, and the sprung spring. Hind feet are redrawn
    on top so they still peek out of the wreckage."""
    # jagged tear ring around the hips / front edge of the middle seat
    jagged_ellipse(512, 784, 214, 74, INK, spikes=17, jag=0.34, phase=0.15)
    jagged_ellipse(512, 784, 198, 62, CRATER, spikes=17, jag=0.34, phase=0.15)
    # stuffing bursting from the tear, beside and between the hips
    for cx, cy, r in ((348, 752, 42), (676, 752, 42), (512, 816, 40)):
        puff(cx, cy, r)
    # torn navy flaps peeling down over the front of the sofa base:
    # wide draped strips with jagged ripped bottom edges
    for pts in ([(396, 798), (492, 820), (480, 886), (452, 860),
                 (428, 892), (402, 856)],
                [(628, 798), (532, 820), (544, 886), (572, 860),
                 (596, 892), (622, 856)],
                [(470, 826), (554, 826), (546, 900), (520, 876),
                 (498, 904), (478, 874)]):
        poly(pts, INK)
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        poly([(cx + (x - cx) * 0.88, cy + (y - cy) * 0.88) for x, y in pts],
             NAVY_L)
        thick_line([pts[0], pts[1]], 6, NAVY_XL)     # torn edge highlight
    # sprung spring popping out of the crater, left of the dog, in front
    # of the arm so it never hides behind it
    coil = []
    for i in range(29):
        t = i / 28
        coil.append((344 - 26 * t + 25 * math.sin(t * math.pi * 5.5),
                     748 - 186 * t))
    thick_line(coil, 15, INK)
    thick_line(coil, 8, (176, 182, 198))
    circle(318, 548, 17, NAVY_L, outline=INK, ow=5)   # cushion button on top
    puff(352, 742, 30)                                # stuffing at spring base
    # hind feet redrawn over the tear, toes gripping the crater edge
    for cx in (402, 622):
        ell(cx, 792, 62, 34, GOLD, outline=INK, ow=7)
        for dx in (-26, 0, 26):
            thick_line([(cx + dx, 772), (cx + dx, 790)], 6, INK)
    # stuffing spilling between the hind feet and off the flap tips
    puff(468, 798, 27)
    puff(560, 798, 27)
    puff(512, 884, 30)


def draw_paw(cx, cy, scale=1.0, rot=0.0):
    """Front paw facing viewer: golden back, cream palm, pads."""
    ell(cx, cy, 60 * scale, 70 * scale, GOLD, rot=rot, outline=INK, ow=8)
    ell(cx, cy + 8 * scale, 46 * scale, 54 * scale, CREAM, rot=rot)
    # toe beans
    for dx, dy, r in ((-34, -34, 13), (-12, -46, 14), (12, -46, 14), (34, -34, 13)):
        ell(cx + dx * scale, cy + dy * scale, r * scale, r * 1.25 * scale,
            PAD, outline=PAD_D, ow=3)
    # main pad
    ell(cx, cy + 22 * scale, 27 * scale, 21 * scale, PAD, outline=PAD_D, ow=3)


def draw_arm(x1, y1, x2, y2, paw_scale=1.0):
    # elbow bowed outward; shoulder is buried under the torso (drawn first),
    # paw itself is redrawn later on top of the ears via draw_paws()
    out = -58 if x2 < 512 else 58
    pts = [(x1, y1), ((x1 + x2) / 2 + out, (y1 + y2) / 2 + 18), (x2, y2 + 36)]
    thick_line(pts, 88, INK)
    thick_line(pts, 70, GOLD)


def draw_dog(variant):
    big = 1.18 if variant == 'C' else 1.07
    hx, hy = 512, 362 if variant != 'C' else 342   # head centre
    hrx, hry = 158 * big, 142 * big
    # tail lying along the right seat cushion, tip curling up by the armrest
    tail = [(614, 736), (688, 756), (752, 742), (788, 700), (792, 652)]
    thick_line(tail, 56, INK)
    thick_line(tail, 40, GOLD_D)
    thick_line(tail[2:], 18, GOLD)
    ell(792, 644, 23, 33, CREAM, rot=0.2, outline=INK, ow=6)    # pale tail tip
    # front legs first, so the shoulders tuck behind the torso
    if variant == 'B':
        draw_arm(438, 586, 268, 458, 1.0)           # left paw up: "not me"
        thick_line([(586, 586), (668, 668), (640, 724)], 86, INK)
        thick_line([(586, 586), (668, 668), (640, 724)], 68, GOLD)
        ell(636, 738, 46, 54, GOLD, rot=0.5, outline=INK, ow=8)
        ell(636, 744, 32, 38, CREAM, rot=0.5)
        for dx, dy in ((-20, -30), (2, -40), (22, -28)):
            ell(636 + dx, 738 + dy, 11, 14, PAD, outline=PAD_D, ow=3)
    else:
        draw_arm(438, 586, 262, 452, 1.05)          # both paws up, full shrug
        draw_arm(586, 586, 762, 452, 1.05)
    # haunches + seated body (narrower, so seat cushions show at the sides)
    ell(392, 698, 84, 98, GOLD_D, rot=0.35, outline=INK, ow=8)
    ell(632, 698, 84, 98, GOLD_D, rot=-0.35, outline=INK, ow=8)
    ell(512, 622, 152, 184, GOLD, outline=INK, ow=9)
    # rounded cream chest
    ell(512, 656, 90, 134, CREAM)
    # hind feet peeking at the crater front
    for cx in (402, 622):
        ell(cx, 792, 62, 34, GOLD, outline=INK, ow=7)
        for dx in (-26, 0, 26):
            thick_line([(cx + dx, 772), (cx + dx, 790)], 6, INK)
    # ears (floppy, pushed out past the head silhouette, asymmetric tilt)
    ell(hx - hrx - 4, hy + 84, 56 * big, 112 * big, EAR, rot=0.34, outline=INK, ow=8)
    ell(hx + hrx + 8, hy + 70, 54 * big, 104 * big, EAR, rot=-0.46, outline=INK, ow=8)
    ell(hx - hrx + 6, hy + 96, 29 * big, 76 * big, GOLD_D, rot=0.34)
    ell(hx + hrx, hy + 82, 27 * big, 68 * big, GOLD_D, rot=-0.46)
    # head
    ell(hx, hy, hrx, hry, GOLD, outline=INK, ow=9)
    ell(hx, hy - hry * 0.52, hrx * 0.62, hry * 0.42, (248, 199, 102))  # forehead light
    # cheeks / blush
    ell(hx - 104 * big, hy + 66 * big, 34 * big, 22 * big, BLUSH)
    ell(hx + 104 * big, hy + 66 * big, 34 * big, 22 * big, BLUSH)
    # muzzle
    ell(hx, hy + 72 * big, 92 * big, 64 * big, CREAM, outline=INK, ow=6)
    # guilty grin: wavy thin smile + tiny tongue tip
    grin = [(hx - 52 * big, hy + 96 * big), (hx - 26 * big, hy + 108 * big),
            (hx, hy + 100 * big), (hx + 26 * big, hy + 110 * big),
            (hx + 54 * big, hy + 94 * big)]
    thick_line(grin, 9, INK)
    ell(hx + 44 * big, hy + 112 * big, 17 * big, 22 * big, TONGUE, rot=-0.3,
        outline=INK, ow=4)
    # nose: big, shiny, with fluff stuck on it
    ell(hx, hy + 44 * big, 46 * big, 34 * big, NOSE, outline=INK, ow=5)
    ell(hx - 16 * big, hy + 32 * big, 15 * big, 9 * big, WHITE, rot=-0.4)
    puff(hx + 40 * big, hy + 30 * big, 20 * big)
    # wide innocent eyes, pupils glancing up-away in denial
    look = (-7, -9) if variant != 'B' else (10, -6)
    for sgn in (-1, 1):
        ex = hx + sgn * 68 * big
        ey = hy - 16 * big
        ell(ex, ey, 37 * big, 44 * big, WHITE, outline=INK, ow=7)
        circle(ex + look[0] * big, ey + look[1] * big, 21 * big, EYE_BR)
        circle(ex + look[0] * big, ey + look[1] * big, 11.5 * big, (20, 12, 8))
        circle(ex + (look[0] - 7) * big, ey + (look[1] - 8) * big, 6.5 * big, WHITE)
        circle(ex + (look[0] + 8) * big, ey + (look[1] + 7) * big, 3.5 * big, WHITE)
        # raised brow, high and arched
        brow = arc_pts(ex, ey - 54 * big, 42 * big, 30 * big, 195, 345)
        thick_line(brow, 16, (122, 72, 30))
    # fluff crown, tilted like a guilty wig + tuft on right ear
    puff(hx - 74 * big, hy - hry - 2, 50 * big)
    puff(hx - 8 * big, hy - hry - 34 * big, 58 * big)
    puff(hx + 62 * big, hy - hry - 6 * big, 44 * big)
    puff(hx + hrx + 2, hy + 2, 30 * big)
    puff(512, 600, 32)                              # fluff on chest
    # paws last, on top of ears/halo, so the denial gesture always reads
    if variant == 'B':
        draw_paw(268, 458, 1.0)
    else:
        draw_paw(262, 452, 1.05)
        draw_paw(762, 452, 1.05)


def draw_fluff_front():
    # flying puffs
    for cx, cy, r in ((238, 300, 34), (792, 286, 38), (150, 520, 30),
                      (880, 512, 32), (330, 168, 26), (700, 150, 28),
                      (512, 96, 24), (96, 700, 30), (930, 700, 30)):
        puff(cx, cy, r)
    # foreground drifts left/right, uneven heights
    for cx, cy, r in ((104, 938, 80), (238, 978, 58), (24, 1000, 56),
                      (920, 934, 84), (786, 980, 56), (1002, 1002, 54),
                      (404, 1002, 46), (628, 996, 50), (516, 1014, 40)):
        puff(cx, cy, r)
    # pawprint trail across the rug toward the sofa
    for cx, cy, s in ((348, 940, 1.0), (416, 900, 0.9),
                      (682, 938, 1.0), (616, 898, 0.9)):
        ell(cx, cy, 17 * s, 13 * s, (222, 204, 172))
        for dx, dy in ((-18, -14), (-6, -20), (7, -20), (18, -14)):
            ell(cx + dx * s, cy + dy * s, 6 * s, 8 * s, (222, 204, 172))


def render(variant='A'):
    global fb
    fb = bytearray(CW * CH * 3)
    draw_room()
    draw_sofa()
    draw_halo_and_fluff_back()
    draw_dog(variant)
    draw_crater_front()
    draw_fluff_front()
    # downsample 2x2 box -> 1024x1024
    out = bytearray(W * H * 3)
    stride = CW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (fb[i0] + fb[i0 + 3] + fb[i1] + fb[i1 + 3]) >> 2
            out[j + 1] = (fb[i0 + 1] + fb[i0 + 4] + fb[i1 + 1] + fb[i1 + 4]) >> 2
            out[j + 2] = (fb[i0 + 2] + fb[i0 + 5] + fb[i1 + 2] + fb[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    row = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def main(argv):
    out = '/output/entry.png'
    variant = 'A'
    args = argv[1:]
    i = 0
    while i < len(args):
        if args[i] == '--variant' and i + 1 < len(args):
            variant = args[i + 1].upper()
            i += 2
        else:
            out = args[i]
            i += 1
    write_png(out, render(variant))


if __name__ == '__main__':
    main(sys.argv)
