#!/usr/bin/env python3
"""The Fridge at 3 A.M. - pickle prison break.

Stdlib-only procedural illustration. Renders at 2x supersample and
box-downsamples to a 1024x1024 PNG written to /output/entry.png.
Deterministic: no randomness, no clock, no external assets.
"""
import math
import os
import struct
import zlib

SS = 2            # supersample factor
W = H = 1024      # final size
CW, CH = W * SS, H * SS


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def hline(self, x0, x1, y, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def blend_hline(self, x0, x1, y, col, alpha):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        px = self.px
        base = (y * self.w + x0) * 3
        ia = 1.0 - alpha
        r, g, b = col
        for k in range(x1 - x0 + 1):
            i = base + k * 3
            px[i] = int(px[i] * ia + r * alpha)
            px[i + 1] = int(px[i + 1] * ia + g * alpha)
            px[i + 2] = int(px[i + 2] * ia + b * alpha)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS)):
            if alpha >= 1.0:
                self.hline(x0 * SS, x1 * SS, y, col)
            else:
                self.blend_hline(x0 * SS, x1 * SS, y, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            if alpha >= 1.0:
                self.hline(cx - dx, cx + dx, y, col)
            else:
                self.blend_hline(cx - dx, cx + dx, y, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for y in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if yy1 == yy2:
                    continue
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    nodes.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                if alpha >= 1.0:
                    self.hline(nodes[i], nodes[i + 1], y, col)
                else:
                    self.blend_hline(nodes[i], nodes[i + 1], y, col, alpha)

    def capsule(self, x0, y0, x1, y1, r, col, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(2.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, col, alpha)

    def path(self, pts, r, col, alpha=1.0):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         r, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=1.0):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, col, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, col, alpha)

    def arc(self, cx, cy, r, a0, a1, width, col, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        self.path(pts, width, col, alpha)


def gradient(cv, top, bottom, y0=0, y1=H):
    for y in range(int(y0 * SS), int(y1 * SS)):
        t = (y / SS - y0) / max(1.0, (y1 - y0))
        cv.hline(0, CW - 1, y, mix(top, bottom, t))


# ---------- palette ----------
INK = C('#0b1c2c')
WALL = C('#16324a')
WALL_D = C('#0e2438')
SHELF = C('#a8dcea')
SHELF_F = C('#5d94a9')
GLASS = C('#d7f2e7')
BRINE = C('#79a854')
PICKLE = C('#4caf50')
PICKLE_D = C('#2e7d46')
PICKLE_L = C('#93e08a')
CHEESE = C('#ffc93c')
CHEESE_D = C('#e09a1f')
GOLD = C('#e8b64c')
GOLD_D = C('#a9781f')
PASTA = C('#f7dc8a')
PASTA_D = C('#c99b3f')
CREAM = C('#fff6dd')
WHITE = C('#ffffff')
BLACK = C('#101418')
RED = C('#e2483d')


def eyes(cv, x, y, dx, r, look_x=0, look_y=0):
    for s in (-1, 1):
        cv.circle(x + s * dx, y, r, WHITE)
        cv.circle(x + s * dx + look_x, y + look_y, r * 0.48, BLACK)
        cv.circle(x + s * dx + look_x + r * 0.16, y + look_y - r * 0.16,
                  r * 0.16, WHITE)


def pickle_body(cv, cx, cy, rx, ry, deg, base=PICKLE):
    cv.rot_ellipse(cx, cy, rx + 5, ry + 5, deg, PICKLE_D)
    cv.rot_ellipse(cx, cy, rx, ry, deg, base)
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    for fx, fy in ((-0.45, -0.55), (0.4, -0.3), (-0.3, 0.05), (0.45, 0.35),
                   (-0.4, 0.6), (0.15, 0.75)):
        lx, ly = fx * rx, fy * ry
        cv.circle(cx + lx * ca - ly * sa, cy + lx * sa + ly * ca,
                  max(4.0, rx * 0.13), PICKLE_L)


def draw_scene(cv):
    # fridge interior
    gradient(cv, C('#0d2136'), C('#04090f'))
    cv.poly([(0, 0), (96, 70), (96, 954), (0, 1024)], WALL_D)
    cv.poly([(1024, 0), (928, 70), (928, 954), (1024, 1024)], WALL_D)
    cv.rect(96, 70, 928, 954, WALL)
    cv.rect(96, 70, 928, 96, C('#1d405c'))

    # bulb glow (stepped, posterised) + bulb
    for r, a in ((340, 0.03), (290, 0.035), (240, 0.04), (195, 0.05),
                 (152, 0.06), (114, 0.08), (80, 0.10)):
        cv.circle(512, 118, r, C('#ffe9a8'), a)
    cv.poly([(512, 130), (196, 724), (828, 724)], C('#ffedb5'), 0.07)
    cv.rect(506, 70, 518, 96, INK)
    cv.circle(512, 122, 30, C('#fff3c4'))
    cv.circle(512, 122, 19, C('#ffe27a'))
    cv.arc(512, 122, 11, 20, 340, 3, C('#d9a441'))

    # wall clock, hands at 3:00 (no words needed)
    cv.circle(846, 138, 47, GOLD_D)
    cv.circle(846, 138, 40, CREAM)
    for ang in range(0, 360, 90):
        t = math.radians(ang)
        cv.circle(846 + 31 * math.cos(t), 138 + 31 * math.sin(t), 3.5, INK)
    cv.capsule(846, 138, 846, 112, 4.5, INK)
    cv.capsule(846, 138, 874, 138, 4.5, INK)
    cv.circle(846, 138, 5, RED)

    # top shelf with dim neighbours
    cv.rect(120, 232, 904, 246, SHELF_F)
    cv.rect(120, 224, 904, 234, SHELF)
    # milk carton (dim)
    cv.poly([(150, 224), (150, 140), (182, 112), (214, 140), (214, 224)],
            C('#7fa6b8'))
    cv.poly([(150, 140), (182, 112), (214, 140), (182, 156)], C('#a9c8d4'))
    cv.rect(150, 176, 214, 196, C('#5d8aa0'))
    # ketchup bottle asleep (dim red, cap drooping)
    cv.rrect(248, 150, 298, 224, 14, C('#8e3a34'))
    cv.rect(264, 126, 284, 152, C('#6e2b27'))
    cv.circle(274, 190, 15, C('#c9b8a3'))

    # main shelf
    cv.rect(64, 716, 960, 742, SHELF)
    cv.rect(64, 742, 960, 772, SHELF_F)
    cv.rect(64, 716, 960, 724, C('#d9f4fb'))

    # brine puddle + drips on the shelf
    cv.ellipse(560, 730, 250, 15, C('#9fd08a'), 0.55)
    cv.ellipse(788, 732, 90, 10, C('#9fd08a'), 0.45)

    # ---- the jar ----
    cv.rrect(238, 318, 598, 716, 48, GLASS)
    cv.rrect(262, 400, 574, 694, 38, BRINE)
    # pickles still inside, pressed to the glass
    pickle_body(cv, 338, 540, 40, 118, 6, C('#3f9e57'))
    pickle_body(cv, 500, 548, 42, 124, -7, C('#3f9e57'))
    pickle_body(cv, 420, 578, 44, 104, 2, C('#46a85e'))
    eyes(cv, 420, 540, 17, 12, 4, -3)
    cv.arc(420, 566, 13, 200, 340, 4, PICKLE_D)   # worried wobble mouth
    cv.circle(382, 574, 10, C('#f2a65a'), 0.65)
    cv.circle(458, 574, 10, C('#f2a65a'), 0.65)
    # glass sheen + rim + open mouth
    cv.rrect(282, 356, 322, 672, 20, WHITE, 0.30)
    cv.rrect(540, 380, 562, 640, 11, WHITE, 0.20)
    cv.ellipse(418, 320, 182, 36, C('#bfe6d8'))
    cv.ellipse(418, 320, 158, 28, C('#274b3a'))
    cv.ellipse(418, 324, 140, 22, C('#5d8f43'))

    # escapee popping out of the mouth, gripping the rim
    pickle_body(cv, 322, 282, 42, 74, -10)
    eyes(cv, 322, 252, 16, 13, 6, 0)
    cv.ellipse(322, 282, 10, 13, PICKLE_D)        # "o" mouth
    cv.capsule(288, 316, 262, 338, 11, PICKLE)
    cv.capsule(356, 316, 384, 340, 11, PICKLE)
    cv.circle(262, 340, 13, PICKLE_L)
    cv.circle(386, 342, 13, PICKLE_L)

    # ---- lid flung open, olive lookout on top ----
    cv.capsule(572, 308, 612, 292, 9, GOLD_D)    # hinge
    cv.rot_ellipse(664, 278, 96, 44, -20, GOLD_D)
    cv.rot_ellipse(664, 270, 96, 44, -20, GOLD)
    cv.rot_ellipse(664, 268, 72, 31, -20, C('#f4cd72'))
    cv.rot_ellipse(664, 268, 44, 18, -20, GOLD)
    for t in range(14):  # screw-thread ridges around the lid rim
        ang = 2 * math.pi * t / 14
        lx, ly = 88 * math.cos(ang), 38 * math.sin(ang)
        ca, sa = math.cos(math.radians(-20)), math.sin(math.radians(-20))
        cv.circle(664 + lx * ca - ly * sa, 272 + lx * sa + ly * ca,
                  4.5, GOLD_D)
    # olive lookout perched on the lid, binoculars up
    cv.circle(724, 206, 33, PICKLE_D)
    cv.circle(724, 202, 30, C('#6ab04c'))
    cv.circle(713, 184, 8, PICKLE_L)
    cv.circle(724, 170, 7, RED)                   # pimento stem dot
    cv.circle(709, 206, 13, BLACK)                # binoculars
    cv.circle(739, 206, 13, BLACK)
    cv.circle(705, 201, 4.5, C('#7fd4e8'))
    cv.circle(735, 201, 4.5, C('#7fd4e8'))
    cv.capsule(696, 222, 682, 244, 8, C('#6ab04c'))
    cv.capsule(752, 222, 766, 244, 8, C('#6ab04c'))

    # ---- spaghetti rope over the rim ----
    rope = [(516, 310), (584, 318), (640, 362), (668, 430), (664, 510),
            (688, 592), (736, 664), (800, 714)]
    for off, col, wd in ((8, PASTA_D, 7), (0, PASTA, 6), (-8, PASTA, 5)):
        cv.path([(x + off, y) for x, y in rope], wd, col)
    for kx, ky in ((612, 338), (656, 398), (666, 472), (676, 552),
                   (712, 632)):
        cv.capsule(kx - 13, ky - 8, kx + 13, ky + 8, 4, PASTA_D)
    cv.circle(806, 720, 15, PASTA)
    cv.circle(832, 726, 11, PASTA)

    # ---- hero pickle climbing down with the cheese loot ----
    cv.capsule(692, 456, 664, 404, 13, PICKLE)    # arm up to rope
    cv.circle(662, 400, 14, PICKLE_L)
    cv.capsule(736, 560, 700, 616, 14, PICKLE)    # kicking leg
    cv.capsule(700, 616, 664, 606, 12, PICKLE_L)
    pickle_body(cv, 716, 486, 54, 120, 16)
    # burglar mask
    cv.rot_ellipse(730, 420, 56, 30, 16, BLACK)
    eyes(cv, 734, 418, 20, 14, 7, 2)
    cv.arc(742, 470, 17, 15, 165, 5, PICKLE_D)    # grin
    # cheese wedge loot held high in the other arm
    cv.capsule(760, 506, 802, 500, 13, PICKLE)
    cv.poly([(788, 458), (900, 502), (792, 558)], CHEESE_D)
    cv.poly([(788, 446), (900, 490), (792, 546)], CHEESE)
    for hx, hy, hr in ((832, 488, 13), (864, 498, 9), (818, 514, 8)):
        cv.circle(hx, hy, hr, CHEESE_D)
    cv.circle(802, 500, 14, PICKLE_L)

    # ---- runner pickle already on the shelf ----
    cv.capsule(844, 694, 808, 714, 11, PICKLE)    # legs mid-stride
    cv.capsule(876, 696, 912, 712, 11, PICKLE)
    cv.capsule(822, 650, 782, 628, 10, PICKLE)    # pumping arms
    cv.capsule(890, 652, 926, 674, 10, PICKLE)
    pickle_body(cv, 856, 648, 38, 74, -28)
    eyes(cv, 870, 606, 14, 11, 6, 0)
    cv.arc(878, 632, 11, 15, 165, 4.5, PICKLE_D)
    for sx, sy in ((812, 588), (794, 614), (826, 566)):
        cv.ellipse(sx, sy, 6, 10, C('#8fd8f2'))   # sweat drops

    # popped padlock left on the shelf
    cv.arc(636, 676, 20, 180, 395, 7, C('#c8d6de'))
    cv.rrect(612, 674, 660, 716, 9, GOLD)
    cv.circle(636, 692, 7, GOLD_D)
    cv.rect(633, 692, 639, 706, GOLD_D)

    # cheese crumbs trail
    for cx, cy, r in ((640, 728, 8), (688, 734, 6), (906, 730, 7),
                      (928, 722, 5)):
        cv.circle(cx, cy, r, CHEESE)

    # ---- dim lower shelf: eggs + carrot tops ----
    cv.rect(96, 884, 928, 900, SHELF_F)
    for i in range(6):
        ex = 196 + i * 74
        cv.ellipse(ex, 848, 30, 38, C('#93a5ad'))
        cv.ellipse(ex - 9, 834, 10, 14, C('#bcc9ce'))
    cv.poly([(700, 884), (724, 796), (748, 884)], C('#c96a2e'))
    cv.capsule(724, 800, 700, 752, 8, C('#3f7d46'))
    cv.capsule(724, 800, 724, 746, 8, C('#4c9455'))
    cv.capsule(724, 800, 750, 754, 8, C('#3f7d46'))
    cv.rrect(812, 796, 884, 884, 14, C('#4a5d75'))
    cv.rect(812, 796, 884, 820, C('#66798f'))

    # vignette corners
    cv.poly([(0, 0), (300, 0), (0, 300)], BLACK, 0.28)
    cv.poly([(1024, 0), (724, 0), (1024, 300)], BLACK, 0.28)
    cv.poly([(0, 1024), (320, 1024), (0, 704)], BLACK, 0.34)
    cv.poly([(1024, 1024), (704, 1024), (1024, 704)], BLACK, 0.34)


def downsample(cv):
    out = bytearray(W * H * 3)
    src, sw = cv.px, cv.w
    for y in range(H):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                          + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                          + src[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
            + chunk(b'IEND', b''))


def main():
    cv = Canvas(CW, CH)
    draw_scene(cv)
    data = png_bytes(downsample(cv))
    try:
        os.makedirs('/output', exist_ok=True)
        with open('/output/entry.png', 'wb') as f:
            f.write(data)
    except OSError:
        pass
    try:
        with open('preview.png', 'wb') as f:
            f.write(data)
    except OSError:
        pass


if __name__ == '__main__':
    main()
