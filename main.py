#!/usr/bin/env python3
"""
Draw the Cutest Puppy — procedural puppy portrait, drawn entirely with code.

Stdlib only: no Pillow, no network, no randomness, no external files.
The grader runs this in a stock ``python:3.13-slim`` image as
``python3 -P -s /bot/main.py`` (PYTHONHASHSEED=0), so every import below
is from the Python standard library and the program must run with
``-P -s`` (the script's own directory is NOT on sys.path).

Usage:  python3 main.py [variant] [output_path]
  variant:  1 (golden, tongue + bow), 2 (cream with eye patch + flower),
            3 (chocolate, butterfly on nose)
            An unknown variant falls back to 1, without a traceback.
  output:   default /output/entry.png

Rendering: a pure-Python rasterizer draws at 2x (2048) into a bytearray
and box-averages down to 1024x1024, then a small PNG encoder (zlib +
struct, both stdlib) writes the file. Deterministic: no randomness,
no time, no dict-order dependence, no external files.
"""
import math
import os
import struct
import sys
import zlib

S = 2            # supersample factor
W = H = 1024 * S


# ---------------------------------------------------------------- rasterizer
class Canvas:
    """RGB canvas as a flat bytearray, drawn at 2x for smooth edges."""

    def __init__(self):
        self.buf = bytearray(b"\xff\xf6\xe8" * (W * H))

    def _span(self, y, x0, x1, rgb):
        """Fill one horizontal run [x0, x1] on row y with a solid color."""
        if y < 0 or y >= H:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= W:
            x1 = W - 1
        if x1 < x0:
            return
        n = x1 - x0 + 1
        i = (y * W + x0) * 3
        self.buf[i:i + n * 3] = bytes(rgb) * n

    def ellipse(self, cx, cy, rx, ry, rgb):
        """Filled ellipse, centre/radii in canvas (2x) coordinates."""
        y0 = max(0, int(math.ceil(cy - ry)))
        y1 = min(H - 1, int(math.floor(cy + ry)))
        for y in range(y0, y1 + 1):
            t = (y + 0.5 - cy) / ry
            if t <= -1.0 or t >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)),
                       rgb)

    def poly(self, pts, rgb):
        """Filled polygon (scanline, active-edge list)."""
        n = len(pts)
        if n < 3:
            return
        edges = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            edges.append([y0, y1, x0, (x1 - x0) / (y1 - y0)])
        if not edges:
            return
        edges.sort(key=lambda e: e[0])
        ymin = max(0, int(math.ceil(min(e[0] for e in edges))))
        ymax = min(H - 1, int(math.floor(max(e[1] for e in edges))))
        active = []
        ei = 0
        for y in range(ymin, ymax + 1):
            yc = y + 0.5
            while ei < len(edges) and edges[ei][0] <= yc:
                active.append(edges[ei])
                ei += 1
            active = [e for e in active if e[1] > yc]
            if not active:
                continue
            xs = sorted(e[2] + (yc - e[0]) * e[3] for e in active)
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(math.ceil(xs[i])),
                           int(math.floor(xs[i + 1])), rgb)

    def thick_line(self, pts, rgb, width):
        """Polyline drawn by stamping filled circles along its samples.

        Interpolates between consecutive points so a two-point segment
        is a solid bar, not just two circles at its ends.
        """
        r = width / 2.0
        step = max(1.0, r * 0.75)
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(dist / step))
            for k in range(n + 1):
                t = k / n
                self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                             r, r, rgb)
        if len(pts) == 1:
            self.ellipse(pts[0][0], pts[0][1], r, r, rgb)

    def radial(self, cx, cy, rx, ry, rgb, peak_alpha):
        """Soft radial glow: alpha falls off smoothly to zero at the edge.

        Loops only over the shape's bounding box; used for blush, sun
        glow and the ground shadow (all small except the glow).
        """
        buf = self.buf
        x0 = max(0, int(math.ceil(cx - rx)))
        x1 = min(W - 1, int(math.floor(cx + rx)))
        y0 = max(0, int(math.ceil(cy - ry)))
        y1 = min(H - 1, int(math.floor(cy + ry)))
        inv_rx2 = 1.0 / (rx * rx)
        inv_ry2 = 1.0 / (ry * ry)
        r0, g0, b0 = rgb
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy)
            ty = dy * dy * inv_ry2
            if ty >= 1.0:
                continue
            row = y * W * 3
            for x in range(x0, x1 + 1):
                dx = (x + 0.5 - cx)
                d2 = dx * dx * inv_rx2 + ty
                if d2 >= 1.0:
                    continue
                fall = 1.0 - d2
                a = peak_alpha * fall * fall
                if a < 1.0:
                    continue
                i = row + x * 3
                inv = 255.0 - a
                buf[i] = int((r0 * a + buf[i] * inv) / 255.0)
                buf[i + 1] = int((g0 * a + buf[i + 1] * inv) / 255.0)
                buf[i + 2] = int((b0 * a + buf[i + 2] * inv) / 255.0)

    def downscale(self):
        """Box-average 2048 -> 1024. Returns bytes of the 1024 RGB image."""
        out = bytearray(1024 * 1024 * 3)
        buf = self.buf
        for oy in range(1024):
            r0 = (oy * 2) * W * 3
            r1 = r0 + W * 3
            o = oy * 1024 * 3
            for ox in range(1024):
                i0 = r0 + ox * 6
                i1 = r1 + ox * 6
                out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) // 4
                out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) // 4
                out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) // 4
                o += 3
        return bytes(out)


def write_png(path, rgb, w=1024, h=1024):
    """Minimal PNG encoder (zlib + struct, stdlib only), filter 0 rows."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def bezier(p0, p1, p2, p3, n=48):
    """Cubic bezier sample points."""
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def qbezier(p0, p1, p2, n=32):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        pts.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                    mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
    return pts


# ---------------------------------------------------------------- background
def sky(c, top, bottom):
    for y in range(H):
        c._span(y, 0, W - 1, lerp(top, bottom, y / H))


def sun(c, cx, cy, r, core, glow_col):
    # small warm glow (half the old radius), warm yellow, never grey-beige
    c.radial(cx, cy, r * 1.05, r * 1.05, glow_col, 85)
    c.ellipse(cx, cy, r, r, core)
    c.ellipse(cx, cy, r * 0.72, r * 0.72, (255, 244, 190))


def cloud(c, cx, cy, scale):
    for dx, dy, rx, ry in [(-70, 10, 62, 34), (0, -12, 72, 44),
                           (72, 12, 58, 30), (0, 18, 90, 34)]:
        c.ellipse(cx + dx * scale, cy + dy * scale, rx * scale, ry * scale,
                  (255, 255, 255))


def hill(c, y0, col):
    # big soft hill: ellipse whose top edge sits at y0
    c.ellipse(W // 2, y0 + 620 * S, 900 * S, 640 * S, col)


def flower(c, cx, cy, r, petal, centre):
    for k in range(5):
        a = math.pi * 2 * k / 5 - math.pi / 2
        c.ellipse(cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.62,
                  r * 0.55, r * 0.55, petal)
    c.ellipse(cx, cy, r * 0.42, r * 0.42, centre)


def grass_tuft(c, cx, cy, col, h=26):
    for dx, bend in [(-14, -8), (-5, -2), (5, 2), (14, 8)]:
        pts = qbezier((cx + dx * S, cy), (cx + (dx + bend) * S, cy - h * S * 0.7),
                      (cx + (dx + bend * 2) * S, cy - h * S))
        c.thick_line(pts, col, 4 * S)


def butterfly(c, cx, cy, s, col):
    # two wing pairs, simple and cute
    for sgn in (-1, 1):
        wing = [(cx, cy),
                (cx + sgn * 26 * s, cy - 22 * s),
                (cx + sgn * 34 * s, cy + 2 * s),
                (cx + sgn * 20 * s, cy + 16 * s)]
        c.poly(wing, col)
        wing2 = [(cx, cy),
                 (cx + sgn * 22 * s, cy + 20 * s),
                 (cx + sgn * 30 * s, cy + 34 * s),
                 (cx + sgn * 8 * s, cy + 26 * s)]
        c.poly(wing2, col)
    c.thick_line([(cx, cy - 12 * s), (cx, cy + 18 * s)], (90, 60, 50), 3 * S)
    c.thick_line([(cx, cy - 12 * s), (cx - 8 * s, cy - 22 * s)], (90, 60, 50), 2 * S)
    c.thick_line([(cx, cy - 12 * s), (cx + 8 * s, cy - 22 * s)], (90, 60, 50), 2 * S)


# ---------------------------------------------------------------- the puppy
def floppy_ear(c, side, fur, dark, head_cx, head_cy, head_rx, head_ry):
    """A long floppy ear hanging clearly below the jawline."""
    sgn = 1 if side == "R" else -1
    top_x = head_cx + sgn * head_rx * 0.82
    top_y = head_cy - head_ry * 0.55
    out_x = head_cx + sgn * (head_rx + 62 * S)
    bot_x = head_cx + sgn * (head_rx * 0.72)
    bot_y = head_cy + head_ry * 0.85
    inner_top = (head_cx + sgn * head_rx * 0.55, head_cy - head_ry * 0.35)
    pts = (bezier((top_x, top_y),
                  (head_cx + sgn * (head_rx + 110 * S), top_y + 40 * S),
                  (out_x, head_cy + head_ry * 0.30),
                  (bot_x + sgn * 18 * S, bot_y))
           + bezier((bot_x + sgn * 18 * S, bot_y),
                    (bot_x - sgn * 30 * S, bot_y + 26 * S),
                    (head_cx + sgn * head_rx * 0.42, head_cy + head_ry * 0.42),
                    inner_top))
    c.poly(pts, dark)
    # inner ear: lighter, with a clear dark outline so it reads as an ear
    pts2 = (bezier((head_cx + sgn * head_rx * 0.72, head_cy - head_ry * 0.30),
                   (head_cx + sgn * (head_rx + 40 * S), head_cy + head_ry * 0.10),
                   (head_cx + sgn * (head_rx + 8 * S), head_cy + head_ry * 0.42),
                   (head_cx + sgn * head_rx * 0.55, head_cy + head_ry * 0.30))
            + bezier((head_cx + sgn * head_rx * 0.55, head_cy + head_ry * 0.30),
                     (head_cx + sgn * head_rx * 0.60, head_cy - head_ry * 0.05),
                     (head_cx + sgn * head_rx * 0.62, head_cy - head_ry * 0.18),
                     (head_cx + sgn * head_rx * 0.72, head_cy - head_ry * 0.30)))
    c.poly(pts2, (216, 160, 100))
    c.thick_line(pts2, dark, 3 * S)


def eye(c, cx, cy, r, patch=False):
    # glossy big round eye
    c.ellipse(cx, cy, r, r, (58, 38, 28))
    c.ellipse(cx, cy, r * 0.78, r * 0.78, (28, 16, 12))
    # big sparkle (upper left) + small sparkle (lower right)
    c.ellipse(cx - r * 0.42, cy - r * 0.45, r * 0.34, r * 0.34,
              (255, 255, 255))
    c.ellipse(cx + r * 0.30, cy + r * 0.34, r * 0.16, r * 0.16,
              (255, 255, 255))
    # tiny lashes
    for a in (200, 225, 250):
        rad = math.radians(a)
        x0 = cx + math.cos(rad) * r * 0.95
        y0 = cy + math.sin(rad) * r * 0.95
        x1 = cx + math.cos(rad) * r * 1.22
        y1 = cy + math.sin(rad) * r * 1.22
        c.thick_line([(x0, y0), (x1, y1)], (58, 38, 28), 5 * S)


def nose(c, cx, cy, w, h):
    pts = (bezier((cx - w, cy - h * 0.3), (cx - w * 0.7, cy - h),
                  (cx + w * 0.7, cy - h), (cx + w, cy - h * 0.3))
           + bezier((cx + w, cy - h * 0.3), (cx + w * 0.55, cy + h * 0.9),
                    (cx - w * 0.55, cy + h * 0.9), (cx - w, cy - h * 0.3)))
    c.poly(pts, (52, 32, 30))
    c.ellipse(cx - w * 0.42, cy - h * 0.42, w * 0.22, h * 0.18,
              (255, 255, 255))


def mouth(c, cx, cy, w, tongue_out, tongue_col):
    # dark mouth cavity behind the tongue (tongue's top edge hides in it)
    if tongue_out:
        c.ellipse(cx, cy + 34 * S, 40 * S, 21 * S, (72, 42, 40))
    # centre line down from nose, then a soft "w" smile
    c.thick_line([(cx, cy), (cx, cy + 26 * S)], (120, 70, 60), 5 * S)
    left = qbezier((cx, cy + 26 * S), (cx - w * 0.45, cy + 52 * S),
                   (cx - w, cy + 22 * S))
    right = qbezier((cx, cy + 26 * S), (cx + w * 0.45, cy + 52 * S),
                    (cx + w, cy + 22 * S))
    c.thick_line(left, (120, 70, 60), 5 * S)
    c.thick_line(right, (120, 70, 60), 5 * S)
    if tongue_out:
        tx, ty = cx, cy + 34 * S
        # shorter (~15%), narrower at the base, wider rounded tip
        pts = (bezier((tx - 30 * S, ty), (tx - 34 * S, ty + 50 * S),
                      (tx - 36 * S, ty + 84 * S), (tx, ty + 90 * S))
               + bezier((tx, ty + 90 * S), (tx + 36 * S, ty + 84 * S),
                        (tx + 34 * S, ty + 50 * S), (tx + 30 * S, ty)))
        c.poly(pts, tongue_col)
        # one-side shading + thin highlight, centre groove
        shade = (bezier((tx + 16 * S, ty + 12 * S), (tx + 26 * S, ty + 46 * S),
                        (tx + 28 * S, ty + 76 * S), (tx + 14 * S, ty + 86 * S))
                 + bezier((tx + 14 * S, ty + 86 * S), (tx + 20 * S, ty + 60 * S),
                          (tx + 18 * S, ty + 34 * S), (tx + 16 * S, ty + 12 * S)))
        c.poly(shade, (228, 120, 135))
        c.thick_line([(tx - 14 * S, ty + 16 * S), (tx - 12 * S, ty + 72 * S)],
                     (255, 196, 204), 3 * S)
        c.thick_line([(tx, ty + 28 * S), (tx, ty + 80 * S)],
                     (214, 110, 130), 4 * S)


def paw(c, cx, cy, rx, ry, fur, dark):
    c.ellipse(cx, cy, rx, ry, fur)
    c.ellipse(cx, cy - ry * 0.28, rx * 0.72, ry * 0.62, (255, 250, 240))
    # three toe bumps on the front edge + pink toe-beans, separators join them
    for dx in (-rx * 0.34, 0, rx * 0.34):
        c.ellipse(cx + dx, cy + ry * 0.30, rx * 0.20, ry * 0.26,
                  (245, 150, 160))
    for dx in (-rx * 0.17, rx * 0.17):
        c.thick_line([(cx + dx, cy + ry * 0.02), (cx + dx, cy + ry * 0.42)],
                     dark, 3 * S)


def bow(c, cx, cy, s, col):
    for sgn in (-1, 1):
        tri = [(cx, cy),
               (cx + sgn * 34 * s, cy - 20 * s),
               (cx + sgn * 34 * s, cy + 20 * s)]
        c.poly(tri, col)
    c.ellipse(cx, cy, 11 * s, 11 * s, (255, 255, 255))


def bone(c, cx, cy, angle_deg, s):
    """Small bone held between the front paws (the one signature twist)."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    half = 46 * s
    x0, y0 = cx - dx * half, cy - dy * half
    x1, y1 = cx + dx * half, cy + dy * half
    # outline pass (slightly larger, darker), then the bone itself
    for (col, r, w) in (((190, 155, 120), 15 * s, 24 * s),
                        ((255, 248, 236), 13 * s, 20 * s)):
        c.thick_line([(x0, y0), (x1, y1)], col, w)
        for (ex, ey) in ((x0, y0), (x1, y1)):
            c.ellipse(ex + px * 9 * s, ey + py * 9 * s, r, r, col)
            c.ellipse(ex - px * 9 * s, ey - py * 9 * s, r, r, col)


def draw_puppy(v):
    """v: dict of palette / feature choices. All coords in 1024 space."""
    c = Canvas()
    sky(c, v["sky_top"], v["sky_bot"])
    sun(c, 150 * S, 140 * S, 62 * S, (255, 220, 120), (255, 205, 90))
    cloud(c, 830 * S, 150 * S, 0.9 * S)
    cloud(c, 210 * S, 300 * S, 0.62 * S)
    cloud(c, 880 * S, 330 * S, 0.5 * S)
    hill(c, 830 * S, v["hill"])
    # soft ground shadow under puppy
    c.radial(512 * S, 940 * S, 250 * S, 42 * S, (90, 110, 70), 90)

    fur, dark, cream = v["fur"], v["dark"], v["cream"]
    cx, cy = 512 * S, 470 * S
    hrx, hry = 295 * S, 265 * S

    # tail (behind body, right side): ONE closed bezier shape, clearly
    # outside the body silhouette, with a blunt end capped in cream
    tail = (bezier((cx + 138 * S, 845 * S), (cx + 288 * S, 835 * S),
                   (cx + 356 * S, 740 * S), (cx + 312 * S, 602 * S))
            + bezier((cx + 284 * S, 608 * S), (cx + 256 * S, 668 * S),
                     (cx + 236 * S, 742 * S), (cx + 143 * S, 795 * S)))
    c.poly(tail, dark)
    # cream tip: rounded cap overlapping the tail's blunt end by half
    c.ellipse(cx + 298 * S, 600 * S, 30 * S, 30 * S, cream)

    # body — bigger, overlapping deeper under the head (no waist pinch)
    c.ellipse(cx, 812 * S, 245 * S, 178 * S, fur)
    c.ellipse(cx, 848 * S, 155 * S, 122 * S, cream)  # chest patch

    # ears behind head
    floppy_ear(c, "L", fur, dark, cx, cy, hrx, hry)
    floppy_ear(c, "R", fur, dark, cx, cy, hrx, hry)

    # head: clean circle, with a subtle darker rim for separation from sky
    c.ellipse(cx, cy, hrx + 5 * S, hry + 5 * S, (210, 158, 96))
    c.ellipse(cx, cy, hrx, hry, fur)

    # eye patch (variant 2 only)
    if v.get("patch"):
        c.ellipse(cx - 112 * S, cy - 18 * S, 96 * S, 88 * S, dark)

    # eyes — big, round, glossy
    eye(c, cx - 112 * S, cy - 18 * S, 60 * S)
    eye(c, cx + 112 * S, cy - 18 * S, 60 * S)

    # blush — smaller, higher (just under the eyes), softer, no dark halo
    c.radial(cx - 205 * S, cy + 70 * S, 34 * S, 20 * S, (255, 150, 155), 100)
    c.radial(cx + 205 * S, cy + 70 * S, 34 * S, 20 * S, (255, 150, 155), 100)

    # muzzle
    c.ellipse(cx, cy + 118 * S, 128 * S, 82 * S, cream)
    nose(c, cx, cy + 82 * S, 46 * S, 30 * S)
    mouth(c, cx, cy + 108 * S, 78 * S, v["tongue"], v["tongue_col"])

    # front paws
    paw(c, cx - 118 * S, 908 * S, 78 * S, 52 * S, fur, dark)
    paw(c, cx + 118 * S, 908 * S, 78 * S, 52 * S, fur, dark)

    # the bone, held between the paws
    bone(c, cx, 930 * S, -12, S)

    # accessories
    if v.get("bow"):
        bow(c, cx - 212 * S, cy - 132 * S, S, v["bow_col"])
    if v.get("flower_ear"):
        flower(c, cx + 252 * S, cy - 196 * S, 26 * S,
               (255, 255, 255), (255, 205, 90))
    if v.get("butterfly"):
        butterfly(c, cx + 150 * S, cy - 130 * S, S, (255, 170, 200))

    # foreground flowers + grass
    flower(c, 120 * S, 950 * S, 16 * S, (255, 255, 255), (255, 205, 90))
    flower(c, 900 * S, 962 * S, 15 * S, (255, 190, 210), (255, 205, 90))
    flower(c, 830 * S, 905 * S, 12 * S, (200, 220, 255), (255, 205, 90))
    flower(c, 180 * S, 895 * S, 12 * S, (255, 190, 210), (255, 205, 90))
    grass_tuft(c, 70 * S, 985 * S, (110, 170, 100))
    grass_tuft(c, 960 * S, 990 * S, (110, 170, 100))
    grass_tuft(c, 700 * S, 995 * S, (110, 170, 100))
    grass_tuft(c, 320 * S, 998 * S, (110, 170, 100))

    return c.downscale()


VARIANTS = {
    1: dict(sky_top=(242, 192, 158), sky_bot=(255, 240, 222),
            hill=(178, 224, 158),
            fur=(232, 178, 110), dark=(176, 118, 66), cream=(255, 238, 210),
            tongue=True, tongue_col=(245, 150, 160),
            bow=True, bow_col=(235, 90, 110)),
    2: dict(sky_top=(178, 216, 250), sky_bot=(232, 244, 255),
            hill=(168, 214, 160),
            fur=(250, 240, 222), dark=(150, 105, 70), cream=(255, 252, 244),
            tongue=False, tongue_col=(245, 150, 160),
            patch=True, flower_ear=True),
    3: dict(sky_top=(216, 196, 240), sky_bot=(255, 238, 228),
            hill=(172, 206, 168),
            fur=(146, 98, 66), dark=(104, 66, 44), cream=(226, 188, 148),
            tongue=True, tongue_col=(245, 150, 160),
            butterfly=True),
}


def main():
    try:
        variant = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    except ValueError:
        variant = 1
    if variant not in VARIANTS:
        variant = 1
    out = sys.argv[2] if len(sys.argv) > 2 else "/output/entry.png"
    rgb = draw_puppy(VARIANTS[variant])
    try:
        parent = os.path.dirname(out)
        if parent:
            os.makedirs(parent, exist_ok=True)
        write_png(out, rgb)
    except OSError as exc:
        print(f"error: cannot write {out}: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"variant {variant} -> {out} ({os.path.getsize(out)} bytes)")


if __name__ == "__main__":
    main()
