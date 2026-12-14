#!/usr/bin/env python3
"""Squealz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL page is drawn after the real pedal's face (reference photo in briefs/Squealz-ref, never shipped): a portrait
satin-teal die-cast box, five glossy black scalloped knobs in a 2-1-2 layout with a white line pointer, yellow-on-red
comic labels, a red LED, an arched red-and-yellow inline name, a sunrise picture over a chrome footswitch on a hex nut.
No maker name, logo, product name or copied artwork: the name is our own drawn SQUEALZ, the mark between the top knobs
is our Greasy.wtf logo, and the picture is a record-pressing plant at sunrise (the sun is a record, the building is
stacked milk crates, the chimneys are crate stacks puffing pink clouds, the signature is the Greasy.wtf logo, small).

Everything solid is rendered (height maps, one top-left light, supersampled, contact shadows). The knob bodies are
baked into the page background; the film strips hold only the white pointer.

OURS, to the right of the pedal: the four extra controls (Input, Subs, Tone, Mix; Q-Link bank D) on a calmer panel of
the same teal, and a printed settings card.

Two tabs: PEDAL (fnKeyIndex 0) and BENT (fnKeyIndex 1, tools/bent_board.py + tools/bent_spec.py, untouched).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font ...]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_NAME = "Titillium Web"
FONT_COMIC = os.path.join(HERE, "fonts", "Bangers-Regular.ttf")                 # OFL (Bangers): the comic labels
FONT_LABEL = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")      # OFL (Barlow)
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")     # OFL (Barlow): the arched name

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/squealz_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Vol", "Gate", "Comp", "Drive", "Stab", "On", "Input", "Subs", "Tone", "Mix", "Battery", "Hot Ge", "Big Cap",
          "X-Talk", "Finger", "Scratch", "Pair", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Subs": ["1 Fat", "2", "3", "4", "5 Stock", "6", "7", "8", "9 Thin"], "Pair": ["Ge", "Si", "Ge+Si"]}
BOOLS = ["On", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo)
# ------------------------------------------------------------------------------------------------------------------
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

# Geometry: the pedal keeps the real box's proportions (0.533 : 1) and its knob positions.
FX, FY, FW, FH = 24, 9, 325, 610
KX = (0.235, 0.500, 0.765)
CAP = 68
CELL_W, CELL_H = 70, 117
VAL_W, VAL_H = 62, 22
KNOB_POS = {"Vol": (0, 0.103), "Gate": (2, 0.103), "Comp": (1, 0.216), "Drive": (0, 0.339), "Stab": (2, 0.339)}
LED_Y = 0.447
FS_Y = 0.700
FS = 110
LED = 40
PX, PY, PW, PH = 376, 9, 892, 610          # the outboard panel
OX0 = 412                                   # outboard cell left edge
O_TOPS = (96, 226, 356, 486)
O_W, O_H = 196, 84
CAP_O = 58
OVAL_W, OVAL_H = 100, 24
CARD = (644, 40, 604, 548)
QPAD = 4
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



def place_box(im, box, x, y, shadow=(5, 9, 9, 170)):
    dx, dy, blur, a = shadow
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, a), (x + dx, y + dy), box.getchannel("A"))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    tight = Image.new("RGBA", im.size, (0, 0, 0, 0))
    tight.paste((0, 0, 0, 150), (x + 1, y + 2), box.getchannel("A"))
    im.alpha_composite(tight.filter(ImageFilter.GaussianBlur(2)))
    im.alpha_composite(box, (x, y))


def chrome_rgb(lum):
    """Chrome: cool in the lights, a little warm and blue-black in the darks."""
    t = np.clip(lum / 255.0, 0, 1)[..., None]
    lo = np.array([16.0, 17.0, 24.0], np.float32)
    hi = np.array([255.0, 255.0, 255.0], np.float32)
    return lo + (hi - lo) * t ** 0.9


def stomp(size, pressed=False):
    """Footswitch from above: a chrome hex nut with chamfered corners, the round chrome collar standing out of it,
    a dark gap and the domed satin button. The nut's faces are very slightly crowned, so the mirror shows the studio
    (light, dark gap, light) instead of one flat grey."""
    big = size * SS
    c = big / 2.0
    k = big / 100.0                                   # the drawing is laid out on a 100-unit square
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c + 1.5 * k
    r = np.hypot(dx, dy)
    apo = 38.5 * k
    dh = sdf_hex(dx, dy, apo, 21.0)
    # nut: a hex prism whose corners are cut by a cone, as on every machined nut
    nut_h = 16.0 * k
    side = np.clip(-dh * 3.4, 0.0, nut_h)
    cone = nut_h - np.clip(r - apo * 0.93, 0.0, None) * 0.55
    crown = -0.115 * (r * r) / apo
    hm = np.minimum(side, cone) + crown
    hm = np.where(dh < 0, hm, 0.0)
    # collar: a turned ring with a rounded lip
    r_col, lip = 32.0 * k, 4.6 * k
    col_h = nut_h + 13.0 * k
    tcol = np.clip((r_col - r) / lip, 0.0, 1.0)
    collar = nut_h + (col_h - nut_h) * np.sqrt(1.0 - (1.0 - tcol) ** 2) - 0.05 * (r * r) / r_col
    hm = np.where(r < r_col, np.maximum(hm, collar), hm)
    # the well round the button, then the button with a rounded edge and a low dome
    r_btn = (25.6 if not pressed else 25.1) * k
    gap_w = 1.3 * k
    well = col_h - 0.05 * r_col - np.clip((r_btn + gap_w + 2.6 * k - r), 0.0, None) * 1.5
    hm = np.where(r < r_btn + gap_w + 2.6 * k, np.minimum(hm, well), hm)
    in_gap = (r < r_btn + gap_w) & (r >= r_btn - 0.3 * k)
    btn_edge = 3.6 * k
    tb = np.clip((r_btn - r) / btn_edge, 0.0, 1.0)
    btn_top = col_h + (5.0 if not pressed else 2.5) * k
    btn = btn_top - btn_edge * (1.0 - np.sqrt(1.0 - (1.0 - tb) ** 2)) + 2.4 * k * (1.0 - (r / r_btn) ** 2)
    hm = np.where(r < r_btn, btn, hm)
    hm = blur_f(hm, SS * 0.4)
    lum = env(hm)
    col = chrome_rgb(lum)
    # the button is satin: its own light grey, softly shaded, with fine scratches and a breath of the chrome's reflection
    rng = np.random.default_rng(11)
    scr = blur_f(rng.random((big, big)).astype(np.float32) - 0.5, 1.1) * 3.0
    scr += np.repeat(blur_f(rng.random((big, 1)).astype(np.float32) - 0.5, 1.5), big, 1) * 0.5
    sh = diffuse(hm * 1.2, 0.60) * (1.0 if not pressed else 0.90)
    satin = np.array([232.0, 231.0, 226.0], np.float32)[None, None, :] * sh[..., None] * (1.0 + 0.09 * scr[..., None])
    satin = satin + 0.10 * (col - ENV_FLAT)
    wb = np.clip((r_btn - r) / (1.0 * k), 0.0, 1.0)[..., None]
    col = col * (1.0 - wb) + satin * wb
    col = np.where(in_gap[..., None], col * 0.10, col)
    # occlusion: where the collar stands on the nut, and the nut's own outline
    col *= (1.0 - 0.60 * smooth(r_col + 3.0 * k, r_col, r) * (r >= r_col))[..., None]
    col *= (1.0 - 0.45 * smooth(-1.6 * k, 0.0, dh) * (r >= r_col))[..., None]
    alpha = np.clip(0.5 - np.where(r < r_col, -1.0, dh), 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh_im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    rv = apo / math.cos(math.radians(30))
    hexpts = [(c + rv * math.cos(math.radians(21 + 30 + 60 * j)) + 2.2 * k,
               c - 1.5 * k + rv * math.sin(math.radians(21 + 30 + 60 * j)) + 4.0 * k) for j in range(6)]
    ImageDraw.Draw(sh_im).polygon(hexpts, fill=(0, 0, 0, 225))
    im.alpha_composite(sh_im.filter(ImageFilter.GaussianBlur(2.4 * k)))
    im.alpha_composite(to_img(col, alpha))
    return down(im, size, size)


def value_slot(w, h):
    """The window a live value sits in: a small recessed display let into the paint."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 5 * s)
    inside = np.clip(0.5 - d, 0, 1)
    depth = np.clip(-d / (3.0 * s), 0, 1)
    col = np.zeros((bh, bw, 3), np.float32)
    col += np.array([3.0, 11.0, 10.0], np.float32)
    v = yy / bh
    col += (10.0 * smooth(0.55, 1.0, v) * depth)[..., None] * np.array([1.0, 0.8, 0.55], np.float32)   # a faint amber floor glow
    # the cut edge: dark on the top and left (in shadow), a thin light line on the bottom and right
    hm = -3.0 * s * np.sqrt(1.0 - (1.0 - np.clip(-d / (1.6 * s), 0, 1)) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, 0, None)[..., None] * 0.36 * (depth < 0.6)[..., None]
    return down(to_img(col, inside), w, h)


# ------------------------------------------------------------------------------------------------------------------
# Print: everything silk-screened on the paint, drawn at 3x and reduced
# ------------------------------------------------------------------------------------------------------------------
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



# ------------------------------------------------------------------------------------------------------------------
# The teal die-cast box
# ------------------------------------------------------------------------------------------------------------------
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


# ------------------------------------------------------------------------------------------------------------------
# The knob: glossy black, about twelve soft scallops, a domed top, a white line pointer
# ------------------------------------------------------------------------------------------------------------------
SCAL = 12


def knob_body(cap_d, seed=3):
    """The knob without its pointer, with its shadow on the paint. Returns (RGBA, side); the centre is the image centre."""
    side = int(cap_d * 1.5) // 2 * 2
    big = side * SS
    c = big / 2.0
    rc = cap_d * SS / 2.0
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx) + 0.12
    redge = rc * (0.945 + 0.055 * np.cos(SCAL * th) * (1.0 - 0.25 * np.cos(SCAL * th)))
    t = np.clip((redge - r) / (0.17 * rc), 0.0, 1.0)
    dome = np.sqrt(np.clip(1.0 - (r / redge) ** 2, 0.0, 1.0))
    hm = 0.17 * rc * np.sqrt(1.0 - (1.0 - t) ** 2) + 0.16 * rc * dome
    hm = blur_f(hm, SS * 0.55)
    e = env(hm)
    gloss = np.clip(e - 140.0, 0, None) * 0.62 * (t < 1.0)
    dif = diffuse(hm * 2.2, 0.35)
    body = np.empty((big, big, 3), np.float32)
    for i, k in enumerate((1.0, 1.03, 1.12)):
        body[..., i] = (7.0 + 13.0 * dif) * k + gloss * k
    # soft gloss highlight on the dome, top left, and a hint of rim light bottom right
    hx, hy = c - 0.30 * rc, c - 0.36 * rc
    spot = np.exp(-(((xx - hx) / (0.42 * rc)) ** 2 + ((yy - hy) / (0.26 * rc)) ** 2) * 1.6) * (t >= 0.5)
    body += (spot * 62.0)[..., None]
    rim = smooth(0.80, 0.97, r / redge) * np.clip((dx + dy) / rc, 0, 1) * (r < redge)
    body += (rim * 26.0)[..., None] * np.array([0.8, 1.0, 1.0], np.float32)
    a_body = np.clip((redge - r) + 0.5, 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + 0.12 * rc, c + 0.24 * rc, rc * 1.0, rc * 1.0, 170, 0.14 * rc))
    im.alpha_composite(soft_blob(big, c + 0.03 * rc, c + 0.07 * rc, rc * 1.02, rc * 1.02, 160, 0.045 * rc))
    im.alpha_composite(to_img(body, a_body))
    return down(im, side, side), side


def pointer_strip(cap_d, frames=127, sweep=300.0):
    """The film strip: only the white line pointer (the knob itself is in the page)."""
    size = cap_d
    big = size * SS
    c = big / 2.0
    rc = big / 2.0
    strip = Image.new("RGBA", (size, size * frames), (255, 255, 255, 0))
    wd = max(2.6, cap_d * 0.048) * SS
    for fi in range(frames):
        a = math.radians(-90 - sweep / 2 + sweep * fi / (frames - 1))
        ux, uy = math.cos(a), math.sin(a)
        p0 = (c + ux * rc * 0.14, c + uy * rc * 0.14)
        p1 = (c + ux * rc * 0.80, c + uy * rc * 0.80)
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).line([(p0[0] + SS * 0.5, p0[1] + SS * 0.9), (p1[0] + SS * 0.5, p1[1] + SS * 0.9)], fill=(0, 0, 0, 120),
                                width=int(wd + SS))
        im = sh.filter(ImageFilter.GaussianBlur(SS * 0.7))
        d = ImageDraw.Draw(im)
        d.line([p0, p1], fill=(248, 248, 244, 255), width=int(wd))
        for p_ in (p0, p1):
            d.ellipse([p_[0] - wd / 2, p_[1] - wd / 2, p_[0] + wd / 2, p_[1] + wd / 2], fill=(248, 248, 244, 255))
        strip.paste(down(im, size, size), (0, fi * size))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Footswitch (chrome over a hex nut, a dark recessed button), LED, jack nuts
# ------------------------------------------------------------------------------------------------------------------
def stomp_dark(size, pressed=False):
    """The photo's footswitch: warm chrome collar over a hex nut and a dark recessed button."""
    im = stomp(size, pressed)
    a = np.asarray(im, np.float32).copy()
    a[..., :3] = a[..., :3] * CHROME_TINT
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
    # the button: darken its face (it was satin grey) to the photo's near-black brown, keep the rim and the sheen
    big = size * SS
    k = size / 100.0
    c = size / 2.0
    xx, yy = np.mgrid[0:size, 0:size].astype(np.float32)
    r = np.hypot(xx + 0.5 - c, yy + 0.5 - c + 1.5 * k)
    rb = (25.6 if not pressed else 25.1) * k
    inner = np.clip((rb - 2.6 * k - r) / (1.4 * k), 0, 1)
    arr = np.asarray(out, np.float32).copy()
    dark = np.array([34.0, 28.0, 24.0], np.float32)
    lum = arr[..., :3].mean(-1, keepdims=True) / 232.0
    tgt = dark * (0.55 + 0.9 * lum)
    arr[..., :3] = arr[..., :3] * (1 - inner[..., None]) + tgt * inner[..., None]
    # a soft sheen top left on the dark button
    sx, sy = c - 7.5 * k, c - 8.5 * k
    sheen = np.exp(-(((xx + 0.5 - sx) / (9 * k)) ** 2 + ((yy + 0.5 - sy) / (5 * k)) ** 2)) * inner
    arr[..., :3] += (sheen * 52.0)[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def led_img(size, on):
    """The red LED: a dome in a dark bezel. Lit: bright, a red halo on the paint. Dark: deep red."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big, big)
    r = np.hypot(xx - c, yy - c)
    rl = 7.2 * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        halo = np.clip(1.0 - (r - rl) / (big / 2.0 - rl - SS), 0.0, 1.0) ** 2.4 * (r > rl * 0.7)
        hc = np.zeros((big, big, 3), np.float32) + np.array([255.0, 52.0, 40.0], np.float32)
        im.alpha_composite(to_img(hc, halo * 0.55))
    rim = np.clip((rl + 2.6 * SS - r) + 0.5, 0, 1)
    rc_ = np.zeros((big, big, 3), np.float32) + np.array([28.0, 14.0, 14.0], np.float32)
    im.alpha_composite(to_img(rc_, rim))
    t = np.clip(r / rl, 0.0, 1.0)
    if on:
        core = np.array([255.0, 214.0, 196.0], np.float32)
        mid = np.array([255.0, 70.0, 56.0], np.float32)
        edge = np.array([196.0, 18.0, 22.0], np.float32)
        w1 = smooth(0.0, 0.7, t)[..., None]
        w2 = smooth(0.7, 1.0, t)[..., None]
        col = (core * (1 - w1) + mid * w1) * (1 - w2) + edge * w2
    else:
        domeh = np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0)) * rl * 0.55
        sh = diffuse(domeh, 0.45)[..., None]
        col = np.array([118.0, 16.0, 18.0], np.float32) * sh * (1.0 - 0.35 * t[..., None] ** 2)
        spot = np.clip(1.0 - np.hypot(xx - (c - rl * 0.32), yy - (c - rl * 0.38)) / (rl * 0.30), 0.0, 1.0)[..., None] ** 1.5
        col = col + spot * np.array([150.0, 80.0, 80.0], np.float32)
    im.alpha_composite(to_img(col, np.clip((rl - r) + 0.5, 0, 1)))
    return down(im, size, size)


def jack_nut(side):
    """A jack's hex nut and bushing sticking out of the box's side (seen from above)."""
    w, h = 18, 40
    big_w, big_h = w * SS, h * SS
    prof_y = np.array([0.0, 0.10, 0.22, 0.42, 0.55, 0.72, 0.9, 1.0])
    prof_l = np.array([40.0, 190.0, 255.0, 120.0, 70.0, 210.0, 250.0, 60.0])
    im = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    arr = np.zeros((big_h, big_w, 4), np.float32)
    ys = np.arange(big_h) / big_h
    # hex nut: x from 0 to 13, bushing: x from 13 to 18 (y 0.25..0.75)
    for xi in range(big_w):
        x = xi / SS
        if x < 12.5:
            lum = np.interp((ys - 0.0) / 1.0, prof_y, prof_l) * (0.7 + 0.3 * (1 - abs(x - 6) / 8.0))
            amask = np.where((ys > 0.0) & (ys < 1.0), 1.0, 0.0)
            if x < 3.0:
                lum = lum * (0.6 + 0.13 * x)
        else:
            lum = np.interp((ys - 0.25) / 0.5, prof_y, prof_l) * 0.85
            amask = np.where((ys > 0.28) & (ys < 0.72), 1.0, 0.0)
        col = chrome_rgb(lum) * CHROME_TINT
        arr[:, xi, :3] = col
        arr[:, xi, 3] = amask * 255.0
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    sh = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 150), (3 * SS, 3 * SS), img.getchannel("A"))
    out = sh.filter(ImageFilter.GaussianBlur(2.0 * SS))
    out.alpha_composite(img)
    out = down(out, w, h)
    return out.transpose(Image.FLIP_LEFT_RIGHT) if side == "L" else out


# ------------------------------------------------------------------------------------------------------------------
# Print helpers
# ------------------------------------------------------------------------------------------------------------------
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


# ------------------------------------------------------------------------------------------------------------------
# The sunrise picture: a record-pressing plant (sun = record, building = stacked milk crates, chimneys = crate stacks)
# ------------------------------------------------------------------------------------------------------------------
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
    box.alpha_composite(down(lay, FW, FH))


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
    box.alpha_composite(down(sh, FW, FH), (0, 2))
    box.alpha_composite(down(lay, FW, FH))
def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a



# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
FACE_COLS = [["Vol", "Drive"], ["Comp", "On"], ["Gate", "Stab"]]
OURS_COL = ["Input", "Subs", "Tone", "Mix"]
DEMO = {"Vol": 30, "Gate": 50, "Comp": 50, "Drive": 50, "Stab": 100, "On": 1, "Input": 0, "Subs": 4, "Tone": 100, "Mix": 100}
DEMO_TEXT = {"Vol": "10:00", "Gate": "12:00", "Comp": "12:00", "Drive": "12:00", "Stab": "5:00", "Input": "+0.0 dB",
             "Subs": "5 Stock", "Tone": "Open", "Mix": "100 %"}
NORM = {"Vol": 0.30, "Gate": 0.50, "Comp": 0.50, "Drive": 0.50, "Stab": 1.0, "On": 1.0, "Input": 24.0 / 36.0, "Subs": 4 / 8.0,
        "Tone": 1.0, "Mix": 1.0}


def face_cx(p):
    return fx(KX[KNOB_POS[p][0]])


def face_cy(p):
    return fy(KNOB_POS[p][1])


def all_widgets():
    wg = []
    for p in ("Vol", "Gate", "Comp", "Drive", "Stab"):
        cx, cy = face_cx(p), face_cy(p)
        wg.append(dict(kind="knob", param=p, x=cx - CELL_W // 2, y=cy - CAP // 2, cw=CELL_W, ch=CELL_H, kx=(CELL_W - CAP) // 2, ky=0,
                       size=CAP, vx=(CELL_W - VAL_W) // 2, vy=CAP + 27, vw=VAL_W, vh=VAL_H, vfont=19.0, strip="knob_face.png", cx=cx, cy=cy))
    wg.append(dict(kind="button", param="On", x=fx(0.5) - LED // 2, y=fy(LED_Y) - LED // 2, cw=LED, ch=LED, on="led_on.png", off="led_off.png"))
    wg.append(dict(kind="button", param="On", x=fx(0.5) - FS // 2, y=fy(FS_Y) - FS // 2, cw=FS, ch=FS, on="stomp_on.png", off="stomp_off.png",
                   frame=False))
    for p, top in zip(OURS_COL, O_TOPS):
        wg.append(dict(kind="knob", param=p, x=OX0, y=top, cw=O_W, ch=O_H, kx=4, ky=13, size=CAP_O, vx=78, vy=40, vw=OVAL_W, vh=OVAL_H,
                       vfont=20.0, strip="knob_ours.png", cx=OX0 + 4 + CAP_O // 2, cy=top + 13 + CAP_O // 2))
    return wg


def column_qrect(params):
    boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in all_widgets() if wd["param"] in params and wd.get("frame", True)]
    l = min(b[0] for b in boxes) - QPAD
    t = min(b[1] for b in boxes) - QPAD
    r = max(b[0] + b[2] for b in boxes) + QPAD
    btm = max(b[1] + b[3] for b in boxes) + QPAD
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_rects():
    return [column_qrect(c) for c in FACE_COLS] + [column_qrect(OURS_COL)]


# ------------------------------------------------------------------------------------------------------------------
# The page
# ------------------------------------------------------------------------------------------------------------------
def clock_deg(h, m=0):
    v = (h % 12) + m / 60.0
    return (v * 30.0 + 180.0) % 360.0 - 180.0


CARD_ROWS = [("1", "Hi Squeeze", ((3, 0), (9, 0), (5, 0), (5, 0))),
             ("2", "Velcro", ((7, 0), (5, 0), (5, 0), (2, 0))),
             ("3", "Octave Ghost", ((2, 30), (7, 0), (7, 0), (5, 0))),
             ("4", "Smooth", ((7, 0), (3, 0), (5, 0), (5, 0))),
             ("5", "Radio", ((7, 0), (10, 0), (12, 0), (3, 0)))]
CARD_INK = (74, 44, 38)
CARD_PAPER = (240, 231, 202)


def dial_glyph(p, cx, cy, hm, r=16.0):
    deg = clock_deg(*hm)
    p.d.ellipse([(cx - r) * PS, (cy - r) * PS, (cx + r) * PS, (cy + r) * PS], fill=rgba((250, 244, 224)))
    p.ring([cx - r, cy - r, cx + r, cy + r], width=1.7, fill=CARD_INK)
    for a in (-150, 150):
        p.line([polar(cx, cy, r + 1.0, a), polar(cx, cy, r + 4.5, a)], width=1.6, fill=CARD_INK)
    p.line([polar(cx, cy, 2.0, deg), polar(cx, cy, r - 3.0, deg)], width=2.8, fill=(200, 34, 40))
    p.d.ellipse([(cx - 2.6) * PS, (cy - 2.6) * PS, (cx + 2.6) * PS, (cy + 2.6) * PS], fill=rgba(CARD_INK))


def card_print(p):
    x0, y0, cw, ch = CARD
    p.comic((x0 + 28, y0 + 34), "FIVE SETTINGS TO START FROM", 28, track=1.0, anchor="lm")
    p.text((x0 + 28, y0 + 70), "Pick the program by name on the MPC, then trim to taste.", 17, CARD_INK, track=0.2, anchor="lm")
    p.line([(x0 + 24, y0 + 88), (x0 + cw - 24, y0 + 88)], width=1.4, fill=CARD_INK)
    heads = ("GATE", "COMP", "DRIVE", "STAB")
    dxs = [x0 + 294 + i * 84 for i in range(4)]
    for hx, t in zip(dxs, heads):
        p.text((hx - 20, y0 + 106), t, 17, (176, 34, 38), track=1.2, path=FONT_SEMI)
    p.text((x0 + 36, y0 + 106), "PGM", 17, (176, 34, 38), track=1.2, path=FONT_SEMI)
    p.text((x0 + 100, y0 + 106), "NAME", 17, (176, 34, 38), track=1.2, path=FONT_SEMI, anchor="lm")
    for i, (num, name, vals) in enumerate(CARD_ROWS):
        ry = y0 + 148 + i * 66
        if i:
            p.line([(x0 + 24, ry - 33), (x0 + cw - 24, ry - 33)], width=0.9, fill=mix(CARD_PAPER, CARD_INK, 0.35))
        p.d.ellipse([(x0 + 36 - 17) * PS, (ry - 17) * PS, (x0 + 36 + 17) * PS, (ry + 17) * PS], fill=rgba((206, 40, 40)))
        p.comic((x0 + 36, ry + 1), num, 24, track=0, sw=1.0, shadow=False)
        p.text((x0 + 70, ry), name.upper(), 24, CARD_INK, track=0.8, anchor="lm", path=FONT_SEMI)
        for hx, hm in zip(dxs, vals):
            dial_glyph(p, hx - 22, ry - 8, hm)
            p.text((hx - 2, ry - 8), "%d:%02d" % hm, 17, CARD_INK, track=0.2, anchor="lm")
    ly = y0 + 148 + 5 * 66 - 22
    p.line([(x0 + 24, ly - 12), (x0 + cw - 24, ly - 12)], width=1.4, fill=CARD_INK)
    p.text((x0 + 28, ly + 14), "STAB DOWN: IT SQUEALS ON ITS OWN", 20, CARD_INK, track=1.0, anchor="lm", path=FONT_SEMI)
    p.text((x0 + 28, ly + 46), "GATE UP: IT CHOKES", 20, CARD_INK, track=1.0, anchor="lm", path=FONT_SEMI)


def draw_page():
    xx, yy = grid(W, HT)
    v = np.clip(np.hypot((xx - W * 0.4) / W, (yy - HT * 0.4) / HT) * 1.3, 0, 1)[..., None]
    im = to_img(np.array(DESK_HI, np.float32) * (1 - v) + np.array(DESK_LO, np.float32) * v).convert("RGBA")
    panel = teal_box(PW, PH, 14, seed=9, top=PANEL_TOP, low=PANEL_LOW, bevel=4.0, flake=0.0015)
    place_box(im, panel, PX, PY, shadow=(4, 7, 7, 160))
    # the settings card: paper on the panel
    x0, y0, cw, ch = CARD
    sh = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + cw + 3, y0 + ch + 6], radius=10, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    paper = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rng = np.random.default_rng(31)
    pa = np.zeros((ch, cw, 3), np.float32) + np.array(CARD_PAPER, np.float32)
    pa += ((value_noise(cw, ch, 24, rng) - 0.5) * 9.0)[..., None] + ((rng.random((ch, cw)) - 0.5) * 3.0)[..., None]
    pm = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=9, fill=255)
    paper = to_img(pa).convert("RGBA")
    paper.putalpha(pm)
    im.alpha_composite(paper, (x0, y0))
    # the pedal
    box = teal_box(FW, FH, 16, seed=3)
    draw_art(box)
    arch_name(box)
    place_box(im, box, FX, FY)
    jy = fy(0.53) - 20
    im.alpha_composite(jack_nut("L"), (FX - 13, jy))
    im.alpha_composite(jack_nut("R"), (FX + FW - 5, jy))
    # print
    p = Ink(W, HT)
    for wd in all_widgets():
        if wd["kind"] == "knob" and wd["param"] in KNOB_POS:
            p.comic((wd["cx"], wd["cy"] + CAP // 2 + 13), wd["param"].upper(), 22, track=0.7)
        elif wd["kind"] == "knob":
            p.comic((wd["x"] + 78, wd["y"] + 22), wd["param"].upper(), 25, track=1.0, anchor="lm")
    # OUT / IN beside the jacks
    for i, ch_ in enumerate("OUT"):
        p.comic((FX + 21, fy(0.452) + i * 15), ch_, 16, track=0, sw=1.3, shadow=False)
    for i, ch_ in enumerate("IN"):
        p.comic((FX + FW - 21, fy(0.452) + i * 15), ch_, 16, track=0, sw=1.3, shadow=False)
    # our mark between the top knobs: the Greasy.wtf logo in red, outlined like the comic letters
    mx, my = fx(0.5), fy(0.075)
    greasy_print(p, (mx, my + 2), 29, RED, edge=RED_DARK, sw=0.9, shadow=True)
    # the outboard panel
    crate_icon(p, 412, 28, 2.0, YEL)
    p.comic((446, 40), "OURS", 30, track=3.0, anchor="lm")
    p.text((532, 41), "OUTBOARD", 17, PRINT_SOFT, track=2.0, anchor="lm")
    greasy_print(p, (412, 600), 34, YEL, edge=RED_EDGE, sw=1.6, anchor="lm")
    card_print(p)
    im.alpha_composite(p.flat())
    # knob bodies and value windows (they never move)
    bodies = {}
    for wd in all_widgets():
        if wd["kind"] != "knob":
            continue
        s = wd["size"]
        if s not in bodies:
            bodies[s] = knob_body(s)
        kim, side = bodies[s]
        im.alpha_composite(kim, (wd["x"] + wd["kx"] + s // 2 - side // 2, wd["y"] + wd["ky"] + s // 2 - side // 2))
        im.alpha_composite(value_slot(wd["vw"], wd["vh"]), (wd["x"] + wd["vx"], wd["y"] + wd["vy"]))
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
cell_defs_size = {}


def knob_cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VALUE), wd["vfont"]), "%d %d %d %d" % (wd["vx"], wd["vy"] - 1, wd["vw"], wd["vh"]),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["cw"], wd["ch"], wd["vx"], wd["vy"], wd["vw"])


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    for wd in all_widgets():
        p = wd["param"]
        remap = [("Data", H(p))]
        if wd["kind"] == "knob":
            ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "Yes", "Hide", "Always", remap=remap))
        else:
            ch.append(entry(p + (" led" if wd["cw"] == LED else " footswitch"), "Button", button_data(wd["on"], wd["off"], 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "No", "Hide", "Always", remap=remap))
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff0c0c10", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_rects()))]
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c0c10", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(FACE_COLS + [OURS_COL]))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Gate", "Comp", "Drive", "Stab"], ["Vol", "Subs", "Tone", "Mix"], ["Input", "On"], []])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 18)
    for wd in all_widgets():
        p = wd["param"]
        if wd["kind"] == "knob":
            s = wd["size"]
            fi = int(round(NORM[p] * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            tracked(d, (wd["x"] + wd["vx"] + wd["vw"] / 2.0, wd["y"] + wd["vy"] + wd["vh"] / 2.0), DEMO_TEXT.get(p, ""), vf, rgba(VALUE), track=0.4)
        else:
            on = NORM[p] >= 0.5
            im.alpha_composite(assets[wd["on"] if on else wd["off"]], (wd["x"], wd["y"]))
    if qrect:
        for q in qrect:
            x, y, w, h = map(int, q.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", pointer_strip(CAP))
    save("knob_ours.png", pointer_strip(CAP_O))
    save("stomp_off.png", stomp_dark(FS))
    save("stomp_on.png", stomp_dark(FS, pressed=True))
    save("led_on.png", led_img(LED, True))
    save("led_off.png", led_img(LED, False))
    bg_pedal = draw_page()
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    cell_defs = {}
    for wd in all_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd)
                cell_defs_size[name] = (wd["cw"], wd["ch"])
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(cell_defs)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, assets, pedal_rects()).convert("RGB").save(os.path.join(a.preview, "Squealz - PEDAL.png"))
        render_preview(bg_pedal, assets, None).convert("RGB").save(os.path.join(a.preview, "Squealz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Squealz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
