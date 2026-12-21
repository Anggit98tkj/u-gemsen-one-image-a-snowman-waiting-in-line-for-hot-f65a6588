#!/usr/bin/env python3
"""One square picture: a snowman patiently queuing for hot coffee.

Rendered from scratch with the Python standard library only. The scene is
drawn at twice the final size and box downsampled for smooth edges, then
written as a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


# palette
WALL_TOP = C("17475c")
WALL_BOT = C("256578")
FLOOR = C("8a5a38")
FLOOR_D = C("74492c")
CREAM = C("fff3dd")
SNOW = C("ffffff")
SNOW_SH = C("d7e9f4")
SNOW_SH2 = C("b9d6ea")
INK = C("20303c")
CARROT = C("f2762e")
CARROT_D = C("d95a1c")
RED = C("d94343")
RED_D = C("b23030")
TEAL = C("2a9d8f")
WOOD = C("a06a3c")
WOOD_D = C("7d5028")
BROWN = C("5a3a22")
GOLD = C("f4b942")
PINK = C("f7a8a0")
COFFEE = C("4a2c17")


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def span(self, x0, x1, y, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def blend_span(self, x0, x1, y, col, a):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        for x in range(x0, x1 + 1):
            i = (y * self.w + x) * 3
            for k in range(3):
                self.px[i + k] = int(self.px[i + k] * (1 - a) + col[k] * a)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(x * SS, (x + w) * SS - 1, yy, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            if alpha >= 1:
                self.span(cx - dx, cx + dx, yy, col)
            else:
                self.blend_span(cx - dx, cx + dx, yy, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, r, width, col):
        steps = max(24, int(r * 2))
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a), width / 2, col)

    def polygon(self, pts, col):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(nodes[i], nodes[i + 1], yy, col)

    def line(self, x1, y1, x2, y2, width, col):
        # capsule: scan the bounding box, keep points near the segment
        r = width / 2
        minx, maxx = min(x1, x2) - r, max(x1, x2) + r
        miny, maxy = min(y1, y2) - r, max(y1, y2) + r
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1
        for yy in range(int(miny * SS), int(maxy * SS) + 1):
            py = yy / SS
            # x range on this row from the segment distance test, sampled coarsely
            lo = hi = None
            xx = minx
            while xx <= maxx:
                t = max(0.0, min(1.0, ((xx - x1) * dx + (py - y1) * dy) / length2))
                ddx = xx - (x1 + t * dx); ddy = py - (y1 + t * dy)
                if ddx * ddx + ddy * ddy <= r * r:
                    if lo is None:
                        lo = xx
                    hi = xx
                xx += 0.5
            if lo is not None:
                self.span(lo * SS, hi * SS, yy, col)

    def polyline(self, pts, width, col):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, col)

    def curve(self, p0, p1, p2, width, col):
        pts = []
        for i in range(41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        self.polyline(pts, width, col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)


FONT = {
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
}


def draw_text(cv, text, cx, y, scale, col):
    w = len(text) * 6 * scale - scale
    x = cx - w / 2
    for ch in text:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col_i, bit in enumerate(line):
                if bit == "1":
                    cv.rect(x + col_i * scale, y + row * scale,
                            scale * 1.02, scale * 1.02, col)
        x += 6 * scale


def steam(cv, x, y, h, col, width=11):
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((x + 20 * math.sin(t * math.pi * 2.2), y - t * h))
    cv.polyline(pts, width, col)


def draw():
    cv = Canvas(W * SS, H * SS)

    # wall, in soft horizontal bands
    for i in range(28):
        t = i / 27
        col = tuple(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t) for k in range(3))
        cv.rect(0, i * 26, W, 26, col)
    # floor
    cv.rect(0, 728, W, H - 728, FLOOR)
    for i, y in enumerate(range(770, 1024, 52)):
        cv.rect(0, y, W, 5, FLOOR_D)
    for x in range(-200, 1200, 170):
        cv.line(x, 1024, x + 130, 728, 5, FLOOR_D)
    cv.rect(0, 720, W, 10, C("12333f"))

    # string lights across the top
    for sag, y0 in ((46, 26),):
        pts = [(x, y0 + sag * math.sin(math.pi * x / W)) for x in range(0, W + 1, 16)]
        cv.polyline(pts, 4, C("0f2c38"))
        for x in range(46, W, 92):
            y = y0 + sag * math.sin(math.pi * x / W)
            cv.circle(x, y + 16, 17, GOLD, alpha=0.28)
            cv.circle(x, y + 16, 9, C("ffd98a"))
            cv.rect(x - 4, y, 8, 9, INK)

    # window with falling snow, upper left
    cv.rrect(56, 118, 218, 258, 14, C("0f2c38"))
    cv.rrect(68, 130, 194, 234, 10, C("bfe3f2"))
    cv.ellipse(165, 352, 90, 24, SNOW)
    for x, y, r in ((100, 170, 6), (150, 150, 5), (205, 185, 7), (120, 225, 5),
                    (185, 250, 6), (235, 150, 5), (90, 280, 6), (225, 300, 5),
                    (160, 310, 5), (130, 190, 4)):
        cv.circle(x, y, r, SNOW)
    cv.rect(159, 130, 9, 234, C("0f2c38"))
    cv.rect(68, 240, 194, 9, C("0f2c38"))

    # wall clock: he has been waiting a while
    cv.circle(430, 196, 58, C("0f2c38"))
    cv.circle(430, 196, 49, CREAM)
    for a in range(0, 360, 30):
        rad = math.radians(a)
        cv.circle(430 + 39 * math.sin(rad), 196 - 39 * math.cos(rad), 3.5, INK)
    cv.line(430, 196, 430, 164, 7, INK)
    cv.line(430, 196, 456, 208, 7, INK)
    cv.circle(430, 196, 6, RED)

    # COFFEE sign over the counter
    cv.line(688, 84, 688, 128, 5, INK)
    cv.line(948, 84, 948, 128, 5, INK)
    cv.rrect(610, 126, 386, 118, 18, BROWN)
    cv.rrect(622, 138, 362, 94, 12, C("6f4525"))
    draw_text(cv, "COFFEE", 803, 158, 7.6, C("ffd98a"))

    # hanging lamp over the counter
    cv.line(872, 0, 872, 292, 5, INK)
    cv.polygon([(812, 348), (932, 348), (898, 290), (846, 290)], RED_D)
    cv.ellipse(872, 350, 62, 13, C("ffd98a"))
    
    # counter, right side
    cv.rect(756, 596, 268, 428, WOOD)
    for x in range(792, 1024, 58):
        cv.rect(x, 640, 6, 384, WOOD_D)
    cv.rect(756, 640, 268, 8, WOOD_D)
    cv.rrect(736, 572, 300, 38, 10, C("c98d54"))
    cv.rrect(736, 572, 300, 13, 6, C("e0aa6e"))

    # the big steaming cup waiting on the counter
    steam(cv, 918, 452, 92, CREAM, 12)
    steam(cv, 956, 452, 104, CREAM, 12)
    cv.ring(1012, 512, 34, 15, CREAM)
    cv.polygon([(884, 462), (990, 462), (976, 574), (898, 574)], CREAM)
    cv.ellipse(937, 462, 53, 13, COFFEE)
    cv.ellipse(922, 459, 18, 5, C("8a5a34"))
    cv.polygon([(890, 498), (984, 498), (979, 540), (895, 540)], RED)
    draw_text(cv, "HOT", 937, 506, 3.4, CREAM)

    # queue footprints on the floor, leading to the counter
    for x in (250, 330, 420, 505, 590, 665):
        cv.ellipse(x, 918, 26, 9, C("6e4526"), alpha=0.55)
        cv.ellipse(x + 34, 946, 26, 9, C("6e4526"), alpha=0.4)

    # ---- person ahead of the queue, bundled up, facing the counter ----
    px = 688
    cv.ellipse(px, 902, 62, 13, C("5d3a20"), alpha=0.5)
    cv.line(px - 14, 812, px - 20, 892, 24, C("33475c"))   # legs
    cv.line(px + 18, 812, px + 26, 892, 24, C("33475c"))
    cv.ellipse(px - 12, 898, 24, 10, INK)                   # boots
    cv.ellipse(px + 36, 898, 24, 10, INK)
    cv.polygon([(px - 46, 812), (px + 50, 812), (px + 38, 612), (px - 34, 612)], C("7a4a8c"))
    cv.rect(px - 44, 730, 92, 14, C("643a73"))
    cv.line(px + 34, 648, px + 58, 732, 22, C("643a73"))    # arm reaching forward
    cv.circle(px + 64, 742, 13, C("f2c09a"))
    cv.circle(px + 6, 556, 42, C("f2c09a"))                 # head in profile
    cv.ellipse(px - 16, 540, 34, 40, C("4a2c17"))           # hair
    cv.circle(px + 26, 552, 5, INK)                         # eye
    cv.ellipse(px + 30, 572, 9, 6, PINK)
    cv.rrect(px - 40, 500, 92, 30, 14, GOLD)                 # hat
    cv.circle(px + 2, 496, 15, GOLD)
    cv.rrect(px - 34, 590, 84, 26, 12, TEAL)                 # scarf

    # ---- penguin in the middle of the line ----
    gx = 544
    cv.ellipse(gx, 902, 56, 12, C("5d3a20"), alpha=0.5)
    cv.ellipse(gx - 18, 896, 24, 10, CARROT)                # feet
    cv.ellipse(gx + 26, 896, 24, 10, CARROT)
    cv.ellipse(gx, 776, 58, 114, C("2c3e50"))               # body
    cv.ellipse(gx + 15, 798, 37, 86, SNOW)                  # belly
    cv.curve((gx - 48, 732), (gx - 84, 792), (gx - 56, 844), 22, C("2c3e50"))  # flipper
    cv.circle(gx + 14, 692, 7, SNOW)                        # eye white
    cv.circle(gx + 17, 692, 4, INK)
    cv.polygon([(gx + 42, 702), (gx + 78, 714), (gx + 42, 726)], CARROT)  # beak
    cv.ellipse(gx + 32, 726, 10, 6, PINK)
    cv.rrect(gx - 38, 640, 80, 23, 11, RED)                  # little hat band
    cv.ellipse(gx, 640, 40, 19, RED)
    cv.circle(gx, 617, 12, CREAM)

    # ---- the snowman, last in line, patient and hopeful ----
    sx = 272
    # melt puddle he is slowly making while he waits
    cv.ellipse(sx + 6, 902, 168, 30, C("9fd3ec"))
    cv.ellipse(sx + 6, 896, 138, 22, C("c4e7f7"))
    cv.ellipse(sx + 150, 916, 42, 10, C("9fd3ec"))
    cv.ellipse(sx - 148, 914, 34, 9, C("9fd3ec"))

    # twig arm behind, holding his place with polite patience
    cv.polyline([(sx - 96, 612), (sx - 168, 556), (sx - 196, 492)], 13, BROWN)
    cv.polyline([(sx - 196, 492), (sx - 226, 462)], 9, BROWN)
    cv.polyline([(sx - 196, 492), (sx - 188, 448)], 9, BROWN)
    cv.polyline([(sx - 168, 556), (sx - 204, 528)], 8, BROWN)

    # three snowballs, shaded on the lower right
    for cx, cy, r in ((sx, 772, 138), (sx, 596, 108), (sx + 4, 442, 86)):
        cv.circle(cx, cy, r, SNOW_SH2)
        cv.circle(cx - 7, cy - 8, r - 4, SNOW)
        cv.ellipse(cx - r * 0.38, cy - r * 0.42, r * 0.34, r * 0.2, SNOW)
    # coal buttons
    for cy in (556, 606, 656):
        cv.circle(sx + 26, cy, 10, INK)
    # twig arm in front, holding out his empty mug
    cv.polyline([(sx + 92, 618), (sx + 152, 664), (sx + 188, 642)], 13, BROWN)
    cv.polyline([(sx + 188, 642), (sx + 212, 616)], 8, BROWN)
    cv.polyline([(sx + 188, 642), (sx + 218, 650)], 8, BROWN)
    # empty mug, tipped hopefully toward the counter
    cv.ring(sx + 232, 620, 19, 10, TEAL)
    cv.polygon([(sx + 184, 586), (sx + 236, 594), (sx + 231, 652), (sx + 190, 646)], TEAL)
    cv.ellipse(sx + 210, 590, 26, 8, C("1d7a6e"))
    cv.circle(sx + 210, 621, 11, CREAM)

    # scarf, trailing behind him
    cv.polygon([(sx - 78, 512), (sx - 168, 556), (sx - 150, 614), (sx - 66, 556)], RED_D)
    for i in range(4):
        cv.line(sx - 158 + i * 4, 600 + i * 3, sx - 164 + i * 4, 632 + i * 3, 6, RED_D)
    cv.ellipse(sx + 2, 522, 88, 30, RED)
    cv.ellipse(sx + 2, 514, 88, 26, C("e85555"))
    for x in range(sx - 70, sx + 80, 28):
        cv.rect(x, 496, 10, 40, RED_D)

    # face: eyes fixed on the coffee, hopeful smile
    cv.circle(sx + 30, 442, 17, SNOW)
    cv.circle(sx + 72, 438, 15, SNOW)
    cv.circle(sx + 38, 438, 9, INK)
    cv.circle(sx + 79, 434, 8, INK)
    cv.circle(sx + 41, 434, 3, SNOW)
    cv.circle(sx + 82, 431, 2.5, SNOW)
    cv.curve((sx + 16, 420), (sx + 34, 410), (sx + 50, 418), 7, INK)   # brows, raised
    cv.curve((sx + 60, 416), (sx + 76, 408), (sx + 90, 414), 7, INK)
    # carrot nose pointing straight at the counter
    cv.polygon([(sx + 52, 454), (sx + 158, 476), (sx + 50, 486)], CARROT)
    cv.line(sx + 84, 462, sx + 88, 478, 5, CARROT_D)
    cv.line(sx + 112, 468, sx + 115, 480, 5, CARROT_D)
    # smile and rosy cheeks
    cv.curve((sx + 14, 492), (sx + 48, 512), (sx + 84, 490), 8, INK)
    cv.ellipse(sx - 34, 474, 20, 13, PINK, alpha=0.8)
        # one melt drip sliding down his cheek
    cv.ellipse(sx - 52, 452, 7, 13, C("9fd3ec"))
    cv.circle(sx - 52, 468, 8, C("9fd3ec"))

    # knit hat with a pompom
    cv.ellipse(sx + 2, 372, 84, 52, TEAL)
    cv.ellipse(sx + 2, 360, 70, 42, C("35b3a3"))
    cv.rrect(sx - 88, 382, 180, 34, 16, C("1d7a6e"))
    for x in range(sx - 72, sx + 84, 24):
        cv.rect(x, 386, 9, 26, TEAL)
    cv.circle(sx + 2, 314, 24, CREAM)
    cv.circle(sx - 8, 306, 9, SNOW)

    # a small heart in the steam, drifting his way
    hx, hy = 838, 392
    cv.circle(hx - 15, hy, 17, PINK)
    cv.circle(hx + 15, hy, 17, PINK)
    cv.polygon([(hx - 30, hy + 6), (hx + 30, hy + 6), (hx, hy + 44)], PINK)

    return cv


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
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = os.environ.get("OUTPUT", "/output/entry.png")
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    size = write_png(out, downsample(draw()))
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
