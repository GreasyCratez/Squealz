#!/usr/bin/env python3
"""Squealz: paints the FLAT print of the pedal's top (tools/chassis/face.png), for the Blender bake (render_pedal.py).

The satin teal enamel, the sunrise record-plant picture, the arched SQUEALZ name, the comic labels, the OUT / IN
letters and our Greasy.wtf mark, all at 3 pixels per face unit (face_geom.py). The art functions are the 2D page's
own, moved here. No maker name, logo or product name.

Usage:  python tools/face_paint.py
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402

FONT_COMIC = os.path.join(HERE, "fonts", "Bangers-Regular.ttf")                 # OFL (Bangers): the comic labels
FONT_LABEL = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")      # OFL (Barlow)
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")     # OFL (Barlow): the arched name


TEAL_TOP = (66, 170, 156)
TEAL_LOW = (46, 144, 132)
PANEL_TOP, PANEL_LOW = (38, 124, 115), (27, 102, 96)
YEL = (252, 224, 92)
RED = (214, 40, 38)
RED_EDGE = (198, 28, 46)
RED_DARK = (150, 24, 28)
VALUE = (255, 222, 110)
DESK_HI, DESK_LO = (40, 40, 45), (14, 14, 17)
INK = (74, 30, 28)
PRINT = (244, 244, 246)
PRINT_SOFT = (200, 226, 222)
W, HT = 1280, 628
SS = 4                          # hardware supersampling
PS = 3                          # print supersampling
ART = 3                         # artwork supersampling
CHROME_TINT = np.array([1.0, 0.92, 0.76], np.float32)

FX, FY, FW, FH = 24, 9, 325, 610

ARCH_TOP, ARCH_CAP, ARCH_SAG, ARCH_SPAN = 303, 70, 34, 270      # lettering, in box pixels
SUN = (FW / 2.0, 0.740 * FH, 72)

def fx(f):
    return int(round(FX + f * FW))


def fy(f):
    return int(round(FY + f * FH))


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    """float arrays (h, w, 3) [+ alpha 0..1] -> PIL image."""
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def soft_blob(size, cx, cy, rx, ry, alpha, blur, colour=(0, 0, 0)):
    """A blurred ellipse on a transparent square: contact shadows and glows."""
    im = Image.new("RGBA", (size, size), rgba(colour, 0))
    ImageDraw.Draw(im).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba(colour, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))


# ------------------------------------------------------------------------------------------------------------------
# Light: one studio set-up for every piece of hardware (key light top left)
# ------------------------------------------------------------------------------------------------------------------
def normals(hm):
    gy, gx = np.gradient(hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


_ENV_X = [-1.0, -0.72, -0.45, -0.2, 0.0, 0.16, 0.30, 0.42, 0.52, 0.66, 0.82, 1.0]
_ENV_Y = [44.0, 70.0, 52.0, 118.0, 176.0, 232.0, 250.0, 120.0, 58.0, 226.0, 255.0, 150.0]
ENV_FLAT = 176.0


def env(hm):
    """What a mirror with height map hm shows of the studio: a big soft light overhead, a dark gap, a strip light
    low at the top left, a dim floor at the bottom right. Returns luminance 0..255 (a flat mirror gives ENV_FLAT)."""
    nx, ny, nz = normals(hm)
    rx, ry = 2.0 * nz * nx, 2.0 * nz * ny          # the reflected view ray, sideways part
    d = -(0.47 * rx + 0.88 * ry)
    return np.interp(d, _ENV_X, _ENV_Y).astype(np.float32)


def diffuse(hm, amb=0.5):
    nx, ny, nz = normals(hm)
    lx, ly, lz = -0.42, -0.60, 0.68
    dif = np.clip(nx * lx + ny * ly + nz * lz, 0.0, None)
    return (amb + (1.0 - amb) * dif) / (amb + (1.0 - amb) * lz)


def sdf_round_box(xx, yy, x0, y0, x1, y1, r):
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = np.abs(xx - cx) - hx, np.abs(yy - cy) - hy
    return np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - r


def sdf_hex(dx, dy, apothem, rot_deg):
    d = None
    for k in range(3):
        a = math.radians(rot_deg + 60 * k)
        v = np.abs(dx * math.cos(a) + dy * math.sin(a)) - apothem
        d = v if d is None else np.maximum(d, v)
    return d


def blur_f(a, sigma):
    """Gaussian blur of a float array (Pillow's filters do not take float images)."""
    rad = max(1, int(math.ceil(sigma * 3)))
    ker = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2).astype(np.float32)
    ker /= ker.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (rad, rad)
        src = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(ker):
            acc += kv * (src[i:i + n, :] if axis == 0 else src[:, i:i + n])
        out = acc
    return out


def value_noise(w, h, cell, rng):
    """Smooth noise 0..1 (bilinear blow-up of a small random grid, then blurred)."""
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0



class Print:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=PRINT, track=1.0, anchor="mm", path=FONT_LABEL):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=PRINT):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def poly(self, pts, fill=PRINT):
        self.d.polygon([(x * PS, y * PS) for x, y in pts], fill=rgba(fill))

    def rect(self, box, fill=PRINT, radius=0.0):
        b = [v * PS for v in box]
        if radius:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))
        else:
            self.d.rectangle(b, fill=rgba(fill))

    def ring(self, box, width=2.0, fill=PRINT):
        self.d.ellipse([v * PS for v in box], outline=rgba(fill), width=max(1, int(round(width * PS))))

    def arc(self, box, a0, a1, width=2.0, fill=PRINT):
        self.d.arc([v * PS for v in box], a0, a1, fill=rgba(fill), width=max(1, int(round(width * PS))))

    def paste_mask(self, mask, xy, fill=PRINT):
        """mask: an 'L' image already at print scale."""
        self.im.paste(rgba(fill), (int(round(xy[0] * PS)), int(round(xy[1] * PS))), mask)

    def flat(self):
        return down(self.im, self.w, self.h)


def teal_box(w, h, radius, seed, top=TEAL_TOP, low=TEAL_LOW, bevel=5.0, flake=0.004):
    """Satin metallic enamel over a die-cast box: lighter toward the top, soft clouding, a fine metal flake, a
    rounded edge that catches the key light at the top left. Returns RGBA with the box's own alpha."""
    s = 2
    bw, bh = w * s, h * s
    rng = np.random.default_rng(seed)
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, radius * s)
    v = yy / bh
    cloud = value_noise(bw, bh, 70 * s, rng)
    fine = value_noise(bw, bh, 5 * s, rng)
    t = smooth(0.0, 0.85, v)
    col = np.empty((bh, bw, 3), np.float32)
    for i in range(3):
        col[..., i] = top[i] + (low[i] - top[i]) * t
    col += ((cloud - 0.5) * 11.0)[..., None] * np.array([0.7, 1.0, 0.9], np.float32)
    col += ((fine - 0.5) * 6.0)[..., None]
    n = int(bw * bh * flake)
    px_, py_ = rng.integers(0, bw, n), rng.integers(0, bh, n)
    col[py_, px_] += rng.uniform(10, 44, n)[:, None] * np.array([0.85, 1.0, 1.0], np.float32)
    col = np.asarray(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(0.5)),
                     np.float32)
    tt = np.clip(-d / (bevel * s), 0.0, 1.0)
    hm = bevel * s * 0.85 * np.sqrt(1.0 - (1.0 - tt) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, -70, None)[..., None] * np.array([0.40, 0.46, 0.44], np.float32) * (tt < 1.0)[..., None]
    alpha = np.clip(0.5 - d, 0.0, 1.0)
    return down(to_img(col, alpha), w, h)

def polar(cx, cy, r, a):
    """a: degrees clockwise from 12 o'clock."""
    t = math.radians(a)
    return cx + math.sin(t) * r, cy - math.cos(t) * r

class Ink(Print):
    def comic(self, xy, text, size, fill=YEL, edge=RED_EDGE, track=0.8, sw=2.0, anchor="mm", shadow=True):
        """Yellow comic lettering with a red outline (a stroke built round the fill)."""
        fnt = font(FONT_COMIC, size * PS)
        widths = [self.d.textlength(ch, font=fnt) for ch in text]
        tr = track * PS
        total = sum(widths) + tr * (len(text) - 1)
        x0 = xy[0] * PS - total / 2 if anchor[0] == "m" else (xy[0] * PS - total if anchor[0] == "r" else xy[0] * PS)
        asc, desc = fnt.getmetrics()
        y = xy[1] * PS - (asc + desc) / 2 + desc * 0.30
        swp = int(round(sw * PS))
        if shadow:
            x = x0
            for ch, w_ in zip(text, widths):
                self.d.text((x + 1.2 * PS, y + 1.6 * PS), ch, font=fnt, fill=(20, 40, 40, 110), stroke_width=swp, stroke_fill=(20, 40, 40, 110))
                x += w_ + tr
        x = x0
        for ch, w_ in zip(text, widths):
            self.d.text((x, y), ch, font=fnt, fill=rgba(edge), stroke_width=swp, stroke_fill=rgba(edge))
            x += w_ + tr
        x = x0
        for ch, w_ in zip(text, widths):
            self.d.text((x, y), ch, font=fnt, fill=rgba(fill))
            x += w_ + tr
        return total / PS

_GREASY = None


def greasy_alpha(w=None, h=None):
    """The Greasy.wtf logo (dripping Greasy script and the .wtf crate) as an L mask, w pixels wide or h tall. It comes
    from greasy_wtf.png beside this file, so the panel shows through the crate's lattice."""
    global _GREASY
    if _GREASY is None:
        _GREASY = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greasy_wtf.png")).convert("L")
    if h is None:
        h = w * _GREASY.height / _GREASY.width
    h = max(1, int(round(h)))
    w = max(1, int(round(_GREASY.width * h / _GREASY.height)))
    return _GREASY.resize((w, h), Image.LANCZOS)


def greasy_print(p, xy, h, fill, edge=None, sw=1.0, shadow=False, anchor="mm"):
    """Our Greasy.wtf logo printed on an Ink, h px tall, with the comic lettering's outline (edge, sw px) and shadow."""
    m = greasy_alpha(h=h * PS)
    x0 = xy[0] - {"l": 0, "m": m.width / PS / 2, "r": m.width / PS}[anchor[0]]
    y0 = xy[1] - {"t": 0, "m": m.height / PS / 2, "b": m.height / PS}[anchor[1]]
    if edge is not None:
        r = max(1, int(round(sw * PS)))
        big = Image.new("L", (m.width + 2 * r, m.height + 2 * r), 0)
        big.paste(m, (r, r))
        big = big.filter(ImageFilter.MaxFilter(2 * r + 1))
        if shadow:
            p.paste_mask(big.point(lambda v: v * 110 // 255), (x0 - r / PS + 1.2, y0 - r / PS + 1.6), (20, 40, 40))
        p.paste_mask(big, (x0 - r / PS, y0 - r / PS), edge)
    p.paste_mask(m, (x0, y0), fill)


def crate_icon(p, x, y, px=2.0, fill=PRINT):
    for j, row in enumerate(PIX_CRATE):
        for i, ch in enumerate(row):
            if ch == "#":
                p.rect([x + i * px, y + j * px, x + (i + 1) * px, y + (j + 1) * px], fill=fill)


PIX_CRATE = ["..#.#.#.#..",
             "..#.#.#.#..",
             ".#########.",
             ".#.......#.",
             ".#..###..#.",
             ".#.......#.",
             ".#########.",
             ".#.......#.",
             ".#########.",
             ".#.......#.",
             ".#########."]

def _grad_img(w, h, y0, y1, c0, c1):
    v = np.clip((np.arange(h, dtype=np.float32) - y0) / max(1.0, (y1 - y0)), 0, 1)[:, None]
    a = np.array(c0, np.float32)[None, None, :] * (1 - v[..., None]) + np.array(c1, np.float32)[None, None, :] * v[..., None]
    return to_img(np.repeat(a, w, 1))


def cloud_group(layer, circles, c_top, c_bot, outline, ow=2.4, arcs=True, arc_col=None):
    """Poster-paint clouds: the union of circles, one thin outline round the union, a vertical gradient fill and a few
    thin curl lines inside. circles in box pixels."""
    w, h = layer.size
    k = ART
    m_out = Image.new("L", (w, h), 0)
    m_in = Image.new("L", (w, h), 0)
    do, di = ImageDraw.Draw(m_out), ImageDraw.Draw(m_in)
    ys = []
    for (x, y, r) in circles:
        do.ellipse([(x - r - ow) * k, (y - r - ow) * k, (x + r + ow) * k, (y + r + ow) * k], fill=255)
        di.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=255)
        ys += [y - r, y + r]
    layer.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", (w, h), outline).split(), m_out)))
    g = _grad_img(w, h, min(ys) * k, max(ys) * k, c_top, c_bot).convert("RGBA")
    g.putalpha(m_in)
    layer.alpha_composite(g)
    if arcs:
        ac = arc_col or mix(outline, c_bot, 0.25)
        t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dt = ImageDraw.Draw(t)
        for (x, y, r) in circles:
            if r > 11:
                dt.arc([(x - r * 0.66) * k, (y - r * 0.66) * k, (x + r * 0.66) * k, (y + r * 0.66) * k], 18, 112,
                       fill=rgba(ac, 210), width=max(1, int(round(1.25 * k))))
        tm = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        tm.paste(t, (0, 0), m_in)
        layer.alpha_composite(tm)


def cloud_row(rng, x0, x1, ybase, rmin, rmax, puff=0.55):
    """Circles along a baseline (a callable x -> y), with a second, smaller row of puffs above."""
    out = []
    x = x0
    while x < x1:
        r = float(rng.uniform(rmin, rmax))
        out.append((x, ybase(x) + float(rng.uniform(-5, 5)), r))
        if rng.random() < puff:
            r2 = r * float(rng.uniform(0.55, 0.8))
            out.append((x + float(rng.uniform(-r * 0.4, r * 0.4)), out[-1][1] - r * 0.78, r2))
        x += r * float(rng.uniform(0.9, 1.35))
    return out


def milk_crate(d, x, y, w, h, base=(146, 149, 162)):
    """One stacked milk crate at ART scale (x, y, w, h in box pixels): rim, side slots, a handle slot."""
    k = ART
    dk = (46, 48, 60)
    d.rectangle([x * k, y * k, (x + w) * k, (y + h) * k], fill=rgba(dk))
    d.rectangle([(x + 0.8) * k, (y + 0.8) * k, (x + w - 0.8) * k, (y + h - 0.8) * k], fill=rgba(base))
    d.rectangle([(x + 0.8) * k, (y + 0.8) * k, (x + w - 0.8) * k, (y + 2.2) * k], fill=rgba(mix(base, (232, 234, 242), 0.55)))
    n = max(2, int((w - 4) // 4.2))
    sw_ = (w - 3.0) / n
    for i in range(n):
        sx = x + 1.5 + i * sw_ + 0.55
        d.rectangle([sx * k, (y + h * 0.46) * k, (sx + sw_ - 1.1) * k, (y + h - 1.9) * k], fill=rgba(dk))


def crate_pile(d, x0, x1, y0, y1, cw, ch, seed, shades=None):
    """A running-bond pile of crates filling the box (x0, y0) - (x1, y1)."""
    rng = np.random.default_rng(seed)
    shades = shades or ((146, 149, 162), (132, 135, 150), (158, 160, 172))
    rows = int(round((y1 - y0) / ch))
    for j in range(rows):
        y = y1 - (j + 1) * ch
        off = (cw / 2.0) if j % 2 else 0.0
        x = x0 - off
        while x < x1:
            xa, xb = max(x, x0), min(x + cw, x1)
            if xb - xa > 5:
                milk_crate(d, xa, y, xb - xa, ch, shades[int(rng.integers(0, len(shades)))])
            x += cw


def draw_art(box):
    """The picture, drawn onto the (FW x FH) RGBA box in place."""
    k = ART
    w, h = FW * k, FH * k
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rng = np.random.default_rng(2026)
    scx, scy, sr = SUN

    def ybot(x):
        u = min(1.2, abs(x - FW / 2.0) / (ARCH_SPAN / 2.0))
        return ARCH_TOP + ARCH_CAP + ARCH_SAG * u * u + 7

    # --- rays: orange wedges fanning out of the record, up to the underside of the lettering ----------------------------
    ray_fill, ray_edge = (238, 132, 52), (190, 70, 40)
    n_rays = 17
    for i in range(n_rays):
        a = math.radians(-90 + (i + 0.5) * 180.0 / n_rays)
        half = math.radians(3.4)
        tip = 330.0
        for r in np.arange(sr, 330, 2.0):
            px_, py_ = scx + math.sin(a) * r, scy - math.cos(a) * r
            if py_ <= ybot(px_) or px_ < 0 or px_ > FW:
                tip = r
                break
        tip = min(tip, 340.0) - (2.0 if i % 2 else 0.0)
        r0 = sr * 0.88
        pts = []
        for (rr, hh) in ((r0, half * 0.9), (tip, half * 1.22), (tip, -half * 1.22), (r0, -half * 0.9)):
            pts.append(((scx + math.sin(a + hh) * rr) * k, (scy - math.cos(a + hh) * rr) * k))
        d.polygon(pts, fill=rgba(ray_fill), outline=rgba(ray_edge), width=int(1.3 * k))
        # a lighter streak down the middle
        mid = [((scx + math.sin(a) * r0 * 1.1) * k, (scy - math.cos(a) * r0 * 1.1) * k),
               ((scx + math.sin(a) * tip * 0.94) * k, (scy - math.cos(a) * tip * 0.94) * k)]
        d.line(mid, fill=rgba((252, 164, 70), 150), width=int(2.2 * k))

    # --- the sun: a record. Black grooves, a yellow label, a glint -------------------------------------------------------
    d.ellipse([(scx - sr - 2) * k, (scy - sr - 2) * k, (scx + sr + 2) * k, (scy + sr + 2) * k], fill=rgba((190, 70, 40)))
    d.ellipse([(scx - sr) * k, (scy - sr) * k, (scx + sr) * k, (scy + sr) * k], fill=rgba((20, 20, 24)))
    rr = sr - 2.0
    j = 0
    while rr > 65:
        d.ellipse([(scx - rr) * k, (scy - rr) * k, (scx + rr) * k, (scy + rr) * k], outline=rgba((62, 62, 72) if j % 2 == 0 else (34, 34, 40)),
                  width=int(0.9 * k))
        rr -= 1.9
        j += 1
    lab = 65
    lay_l = _grad_img(w, h, (scy - lab) * k, (scy + lab) * k, (236, 248, 92), (252, 220, 70)).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).ellipse([(scx - lab) * k, (scy - lab) * k, (scx + lab) * k, (scy + lab) * k], fill=255)
    lay_l.putalpha(m)
    lay.alpha_composite(lay_l)
    
    d.arc([(scx - 68) * k, (scy - 68) * k, (scx + 68) * k, (scy + 68) * k], 200, 250, fill=rgba((150, 150, 160), 200), width=int(1.6 * k))

    # --- clouds, back to front -------------------------------------------------------------------------------------------
    g1 = cloud_row(rng, -14, 100, lambda x: 0.742 * FH, 15, 25) + cloud_row(rng, 232, 340, lambda x: 0.742 * FH, 15, 25)
    cloud_group(lay, g1, (196, 164, 230), (232, 150, 196), (142, 88, 168))
    g2 = cloud_row(rng, -14, 120, lambda x: 0.780 * FH, 17, 28) + cloud_row(rng, 205, 340, lambda x: 0.780 * FH, 17, 28)
    cloud_group(lay, g2, (250, 172, 168), (244, 128, 118), (222, 78, 48))
    g3 = cloud_row(rng, -14, 340, lambda x: 0.838 * FH - 8 * math.cos((x - FW / 2) / FW * math.pi) ** 2, 18, 28)
    cloud_group(lay, g3, (255, 244, 112), (252, 184, 72), (232, 96, 24))
    g4 = cloud_row(rng, -14, 340, lambda x: 0.885 * FH, 14, 22)
    cloud_group(lay, g4, (255, 214, 120), (246, 150, 96), (222, 96, 40))
    g5 = cloud_row(rng, -14, 52, lambda x: 0.84 * FH, 14, 22, 0.8) + cloud_row(rng, 275, 340, lambda x: 0.84 * FH, 14, 22, 0.8)
    cloud_group(lay, g5, (214, 172, 238), (244, 150, 196), (160, 96, 176))

    # --- the pressing plant ------------------------------------------------------------------------------------------------
    bot = FH - 6
    # main block
    crate_pile(d, 0.165 * FW, 0.835 * FW, 0.893 * FH, bot, 24, 13, 4, ((70, 72, 86), (60, 62, 76), (80, 82, 96)))
    d.rectangle([0.165 * FW * k, 0.893 * FH * k, 0.835 * FW * k, (0.893 * FH + 2.2) * k], fill=rgba((196, 198, 208)))
    for i in range(5):                               # loading bays in the bottom row
        bx = 0.205 * FW + i * 0.122 * FW
        d.rectangle([bx * k, (bot - 20) * k, (bx + 22) * k, bot * k], fill=rgba((36, 38, 48)))
        d.line([(bx + 11) * k, (bot - 20) * k, (bx + 11) * k, bot * k], fill=rgba((84, 86, 98)), width=int(1.2 * k))
    # the towers and chimneys (crate stacks)
    for cxn, small in ((0.185, False), (0.815, False), (0.292, True), (0.738, True)):
        cx = cxn * FW
        if not small:
            crate_pile(d, cx - 25, cx + 25, 0.862 * FH, bot, 25, 13, int(cxn * 100), ((64, 66, 80), (54, 56, 70), (74, 76, 90)))
            d.rectangle([(cx - 25) * k, (0.862 * FH) * k, (cx + 25) * k, (0.862 * FH + 3) * k], fill=rgba((206, 208, 218)))
            for pxx in (-17, -6, 5, 16):
                d.line([(cx + pxx) * k, (0.862 * FH + 6) * k, (cx + pxx) * k, (bot - 4) * k], fill=rgba((40, 42, 52), 170), width=int(1.1 * k))
            top, wd = 0.725 * FH, 25
        else:
            top, wd = 0.815 * FH, 15
        base_y = 0.866 * FH if not small else 0.893 * FH
        crate_pile(d, cx - wd / 2.0, cx + wd / 2.0, top, base_y, wd, 12, int(cxn * 1000), ((196, 200, 214), (180, 184, 200)))
        d.rectangle([(cx - wd / 2.0 - 2.5) * k, (top - 4.0) * k, (cx + wd / 2.0 + 2.5) * k, (top + 1.5) * k], fill=rgba((214, 216, 226)),
                    outline=rgba((46, 48, 60)), width=int(1.0 * k))
        # the crate chimney's puff of pink cloud
        pr = np.random.default_rng(int(cxn * 997))
        puffs = [(cx - 3 + float(pr.uniform(-4, 4)), top - 9.0, 9.0), (cx + 6, top - 14.0, 8.0), (cx - 8, top - 17.0, 7.0), (cx + 1, top - 22.0, 6.5)]
        if not small:
            cloud_group(lay, puffs, (255, 196, 206), (240, 142, 176), (200, 84, 104), ow=1.6, arcs=False)
    # the signature: our Greasy.wtf logo, small, in the picture's ink
    sig = greasy_alpha(h=15 * k)
    lay.paste(rgba(INK), (int(0.560 * FW * k), int(0.846 * FH * k)), sig)

    # clip: the picture is a sticker with rounded lower corners, a margin of teal round it
    clip = Image.new("L", (w, h), 0)
    ImageDraw.Draw(clip).rounded_rectangle([5 * k, -60 * k, (FW - 5) * k, (FH - 6) * k], radius=13 * k, fill=255)
    lay.putalpha(Image.fromarray(np.minimum(np.asarray(lay.getchannel("A")), np.asarray(clip))))
    box.alpha_composite(lay)


# ------------------------------------------------------------------------------------------------------------------
# The name, arched: tall condensed letters, red with a yellow inline, each tilted to follow the arch
# ------------------------------------------------------------------------------------------------------------------
def arch_name(box, text="SQUEALZ"):
    k = ART
    w, h = FW * k, FH * k
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cap = ARCH_CAP * k
    fnt = font(FONT_SEMI, cap / 0.70)
    asc, desc = fnt.getmetrics()
    squeeze = 0.60
    sw = int(3.4 * k)
    letters = []
    for ch in text:
        cv = Image.new("L", (int(cap * 1.2), int(cap * 1.6)), 0)
        ImageDraw.Draw(cv).text((cap * 0.1, cap * 1.15), ch, font=fnt, fill=255, anchor="ls", stroke_width=sw, stroke_fill=255)
        bb = cv.getbbox()
        top = cap * 1.15 - cap - sw
        cv = cv.crop((bb[0], int(top), bb[2], int(cap * 1.15 + (cap * 0.12 if ch == "Q" else 0) + sw + 1)))
        cv = cv.resize((max(4, int(cv.width * squeeze)), cv.height), Image.LANCZOS)
        letters.append(cv)
    gap = 4.5 * k
    total = sum(c.width for c in letters) + gap * (len(letters) - 1)
    scale = ARCH_SPAN * k / total
    x = FW * k / 2.0 - ARCH_SPAN * k / 2.0
    ink_r, ink_y, ink_o = rgba(RED), rgba((252, 226, 72)), rgba(RED_DARK)
    for ch, m in zip(text, letters):
        m = m.resize((max(4, int(m.width * scale)), m.height), Image.LANCZOS)
        cx_ = x + m.width / 2.0
        u = (cx_ / k - FW / 2.0) / (ARCH_SPAN / 2.0)
        x += m.width + gap * scale
        er = 2 * int(4.7 * k) + 1
        inline = m.filter(ImageFilter.MinFilter(er)).filter(ImageFilter.GaussianBlur(0.5))
        outl = m.filter(ImageFilter.MaxFilter(2 * int(0.9 * k) + 1))
        tile = Image.new("RGBA", (m.width + 12, m.height + 12), (0, 0, 0, 0))
        pad = Image.new("L", tile.size, 0)
        for mask, col in ((outl, ink_o), (m, ink_r), (inline, ink_y)):
            pad = Image.new("L", tile.size, 0)
            pad.paste(mask, (6, 6))
            tile.paste(Image.new("RGBA", tile.size, col), (0, 0), pad)
        tile = tile.rotate(-u * 21.0, Image.BICUBIC, expand=True)
        yc = (ARCH_TOP + ARCH_SAG * u * u + ARCH_CAP / 2.0) * k
        lay.alpha_composite(tile, (int(cx_ - tile.width / 2.0), int(yc - tile.height / 2.0)))
    # a soft dark halo so the lettering stands off the paint
    halo = lay.getchannel("A").filter(ImageFilter.GaussianBlur(2.2 * k))
    sh = Image.new("RGBA", (w, h), (10, 50, 46, 0))
    sh.putalpha(halo.point(lambda v: int(v * 0.35)))
    box.alpha_composite(sh, (0, 2 * k))
    box.alpha_composite(lay)


def main():
    k = PS
    w, h = FW * k, FH * k
    # the paint: the same satin teal as the box's plain walls, lighter toward the top
    base = teal_box(w, h, 0, seed=3, bevel=0.01).convert("RGBA")
    base.putalpha(255)
    draw_art(base)
    arch_name(base)
    p = Ink(FW, FH)
    for name, (u, v) in G.KNOBS.items():
        p.comic((u, v + G.LABEL_DY), name.upper(), 22, track=0.7)
    jv = G.JACK_V
    for i, ch_ in enumerate("OUT"):
        p.comic((21, jv - 52 + i * 15), ch_, 16, track=0, sw=1.3, shadow=False)
    for i, ch_ in enumerate("IN"):
        p.comic((FW - 21, jv - 52 + i * 15), ch_, 16, track=0, sw=1.3, shadow=False)
    mx, my = FW * 0.5, FH * 0.075
    greasy_print(p, (mx, my + 2), 29, RED, edge=RED_DARK, sw=0.9, shadow=True)
    base.alpha_composite(p.im)
    out = os.path.join(HERE, "chassis")
    os.makedirs(out, exist_ok=True)
    base.convert("RGB").save(os.path.join(out, "face.png"), optimize=True)
    print("face_paint: face.png %dx%d" % base.size)


if __name__ == "__main__":
    main()
