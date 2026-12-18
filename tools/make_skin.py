#!/usr/bin/env python3
"""Squealz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the PEDAL page shows the pedal as a 3D object on an oak table. tools/chassis/pedal.png is a path-traced colour
plate of our own model (tools/render_pedal.py, Blender; the printed face is tools/face_paint.py): a satin-teal die-cast
box, five tall glossy black scalloped knobs in a 2-1-2 layout, a chrome footswitch on a hex nut over the record-plant
sunrise picture, the SQUEALZ name and our Greasy.wtf mark. The plate and its anchors.json are checked in, so this
script needs only Pillow and numpy. Live on the pedal: the five knob pointers (film strips drawn on each cap's plane
from the anchors), the red LED and the footswitch.

The CONTROL DECK to the right holds the same controls as four Q-Link columns on dark plates (the pedal's three
columns, then OURS: Input, Subs, Tone, Mix), each with its name and live value, and a printed card of five settings.
No maker name, logo, product name or copied artwork anywhere.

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

FONT_SCRIPT = os.path.join(HERE, "fonts", "SedgwickAve-Regular.ttf")            # OFL (Sedgwick Ave)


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
# Palette and layout
# ------------------------------------------------------------------------------------------------------------------
TEAL_TOP = (66, 170, 156)
TEAL_LOW = (46, 144, 132)
PANEL_TOP, PANEL_LOW = (40, 128, 118), (28, 104, 97)
YEL = (252, 224, 92)
RED = (214, 40, 38)
RED_EDGE = (198, 28, 46)
RED_DARK = (150, 24, 28)
VALUE = (255, 222, 110)
PRINT = (244, 244, 246)
PRINT_SOFT = (206, 230, 226)
W, HT = 1280, 628
SS = 4                          # hardware supersampling
PS = 3                          # print supersampling
CHROME_TINT = np.array([1.12, 1.06, 0.97], np.float32)

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
FACE_S = 80                               # a face knob's film strip cell (pointer only)
FACE_UP = 34                              # the cap's centre sits this far from the cell's top
LED = 30
PX, PY, PW, PH = 384, 10, 886, 608        # the deck
COL_X0, COL_PITCH = 415, 213              # Q-Link frames 196 wide, 17 apart
ROW_TOPS = (96, 214, 332, 450)
CELL_W, CELL_H = 184, 108
CAP_O = 64
VAL_X, VAL_Y, VAL_W, VAL_H = 82, 52, 92, 24
NAME_X, NAME_Y = 82, 30
QPAD = 6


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
# The pedal: live parts drawn onto the rendered plate (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
def face_origin(name):
    """Top left of a face knob's film strip cell on the screen."""
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_UP))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The white line on a rendered knob: along the cap's top, then down its side when that side faces the camera.
    The cap's plane comes from three projected points, so the line turns in the plate's own perspective."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    strip = Image.new("RGBA", (FACE_S, FACE_S * frames), (0, 0, 0, 0))
    white = (250, 250, 246, 255)

    def px(rho, ang, drop=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * drop
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = 3.3 * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (FACE_S * SS, FACE_S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [px(0.16, ang), px(0.74, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        facing = -math.cos(ang)                                   # > 0: that side of the knob looks at the camera
        if facing > 0.02:
            al = int(255 * min(1.0, facing / 0.30))
            side = [px(0.86, ang, 0.10), px(0.95, ang, 0.34), px(0.97, ang, 1.02)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(side, fill=(214, 214, 212, al), width=int(wd * 0.9), joint="curve")
            im.alpha_composite(lay)
        strip.paste(down(im, FACE_S, FACE_S), (0, fi * FACE_S))
    return strip


def fs_box(name):
    f = ANCH["footswitch"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


ACCENT = {"On": (255, 104, 86)}


def key_img(param, on):
    """The deck's footswitch key: the switch seen from above, and its state in a lit window."""
    im = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
    im.alpha_composite(stomp_dark(76, pressed=on), (3, (CELL_H - 76) // 2))
    im.alpha_composite(value_slot(VAL_W, VAL_H), (VAL_X, VAL_Y))
    d = ImageDraw.Draw(im)
    col = ACCENT[param] if on else (128, 118, 104)
    tracked(d, (VAL_X + VAL_W / 2.0, VAL_Y + VAL_H / 2.0), "engaged" if on else "bypassed", font(FONT_SEMI, 19), rgba(col), track=0.3)
    return im

# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
FACE_COLS = [["Vol", "Drive"], ["Comp", "On"], ["Gate", "Stab"]]
OURS_COL = ["Input", "Subs", "Tone", "Mix"]
DECK_COLS = FACE_COLS + [OURS_COL]
COL_TITLES = ("LEFT KNOBS", "CENTRE", "RIGHT KNOBS", "OURS")
NAMES = {"Vol": "VOL", "Drive": "DRIVE", "Comp": "COMP", "On": "ON", "Gate": "GATE", "Stab": "STAB",
         "Input": "INPUT", "Subs": "SUBS", "Tone": "TONE", "Mix": "MIX"}
DEMO = {"Vol": 30, "Gate": 50, "Comp": 50, "Drive": 50, "Stab": 100, "On": 1, "Input": 0, "Subs": 4, "Tone": 100, "Mix": 100}
DEMO_TEXT = {"Vol": "10:00", "Gate": "12:00", "Comp": "12:00", "Drive": "12:00", "Stab": "5:00", "Input": "+0.0 dB",
             "Subs": "5 Stock", "Tone": "Open", "Mix": "100 %"}
NORM = {"Vol": 0.30, "Gate": 0.50, "Comp": 0.50, "Drive": 0.50, "Stab": 1.0, "On": 1.0, "Input": 24.0 / 36.0, "Subs": 4 / 8.0,
        "Tone": 1.0, "Mix": 1.0}
KEYS = {"On": ("key_on_on.png", "key_on_off.png")}
FACE_KNOBS = ("Vol", "Gate", "Comp", "Drive", "Stab")


def col_x(c):
    return COL_X0 + c * COL_PITCH + QPAD


def face_widgets():
    wg = []
    for p in FACE_KNOBS:
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, cw=FACE_S, ch=FACE_S, strip="face_%s.png" % p.lower()))
    lc = ANCH["leds"]["On"]["c"]
    wg.append(dict(kind="button", param="On", x=int(round(lc[0])) - LED // 2, y=int(round(lc[1])) - LED // 2, cw=LED, ch=LED,
                   on="led_on.png", off="led_off.png", tag="led"))
    x, y, w, h = fs_box("On")
    wg.append(dict(kind="button", param="On", x=x, y=y, cw=w, ch=h, on="stomp_clear.png", off="stomp_clear.png", tag="footswitch"))
    return wg


def deck_widgets():
    wg = []
    for c, params in enumerate(DECK_COLS):
        for r, p in enumerate(params):
            x, y = col_x(c), ROW_TOPS[r]
            if p in KEYS:
                wg.append(dict(kind="button", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, on=KEYS[p][0], off=KEYS[p][1], tag="key", col=c, row=r))
            else:
                wg.append(dict(kind="knob", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, kx=8, ky=(CELL_H - CAP_O) // 2, size=CAP_O,
                               vx=VAL_X, vy=VAL_Y, vw=VAL_W, vh=VAL_H, vfont=19.0, strip="knob_ours.png", col=c, row=r))
    return wg


def all_widgets():
    return face_widgets() + deck_widgets()


def column_qrect(c):
    boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in deck_widgets() if wd["col"] == c]
    l = min(b[0] for b in boxes) - QPAD
    t = min(b[1] for b in boxes) - QPAD
    r = max(b[0] + b[2] for b in boxes) + QPAD
    btm = max(b[1] + b[3] for b in boxes) + QPAD
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_rects():
    return [column_qrect(c) for c in range(len(DECK_COLS))]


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
CARD = (col_x(0) - 3, 346, 2 * COL_PITCH + CELL_W + 6, 230)


def dial_glyph(p, cx, cy, hm, r=11.0):
    deg = clock_deg(*hm)
    p.d.ellipse([(cx - r) * PS, (cy - r) * PS, (cx + r) * PS, (cy + r) * PS], fill=rgba((250, 244, 224)))
    p.ring([cx - r, cy - r, cx + r, cy + r], width=1.5, fill=CARD_INK)
    for a in (-150, 150):
        p.line([polar(cx, cy, r + 1.0, a), polar(cx, cy, r + 3.5, a)], width=1.4, fill=CARD_INK)
    p.line([polar(cx, cy, 1.5, deg), polar(cx, cy, r - 2.5, deg)], width=2.4, fill=(200, 34, 40))
    p.d.ellipse([(cx - 2.2) * PS, (cy - 2.2) * PS, (cx + 2.2) * PS, (cy + 2.2) * PS], fill=rgba(CARD_INK))


def card_print(p):
    x0, y0, cw, ch = CARD
    p.comic((x0 + 18, y0 + 24), "FIVE SETTINGS TO START FROM", 24, track=0.9, anchor="lm")
    p.text((x0 + cw - 14, y0 + 24), "STAB DOWN: SQUEALS   GATE UP: CHOKES", 15, CARD_INK, track=0.6, anchor="rm", path=FONT_SEMI)
    dxs = [x0 + 226 + i * 96 for i in range(4)]
    p.line([(x0 + 14, y0 + 44), (x0 + cw - 14, y0 + 44)], width=1.2, fill=CARD_INK)
    for hx, t in zip(dxs, ("GATE", "COMP", "DRIVE", "STAB")):
        p.text((hx - 12, y0 + 56), t, 15, (176, 34, 38), track=1.0, path=FONT_SEMI, anchor="lm")
    p.text((x0 + 44, y0 + 56), "NAME", 15, (176, 34, 38), track=1.0, path=FONT_SEMI, anchor="lm")
    for i, (num, name, vals) in enumerate(CARD_ROWS):
        ry = y0 + 82 + i * 30
        if i:
            p.line([(x0 + 14, ry - 15), (x0 + cw - 14, ry - 15)], width=0.8, fill=mix(CARD_PAPER, CARD_INK, 0.30))
        p.d.ellipse([(x0 + 26 - 11) * PS, (ry - 11) * PS, (x0 + 26 + 11) * PS, (ry + 11) * PS], fill=rgba((206, 40, 40)))
        p.comic((x0 + 26, ry + 1), num, 17, track=0, sw=0.8, shadow=False)
        p.text((x0 + 44, ry), name.upper(), 19, CARD_INK, track=0.6, anchor="lm", path=FONT_SEMI)
        for hx, hm in zip(dxs, vals):
            dial_glyph(p, hx - 24, ry, hm)
            p.text((hx - 8, ry), "%d:%02d" % hm, 15, CARD_INK, track=0.1, anchor="lm", path=FONT_SEMI)


def dark_plate(w, h, seed=8):
    """A satin dark-teal plate let into the deck: fine brushing, a thin lit edge."""
    s = 2
    bw, bh = w * s, h * s
    rng = np.random.default_rng(seed)
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 8 * s)
    streak = blur_f(np.repeat(rng.random((bh, 1)).astype(np.float32) - 0.5, bw, 1) + (rng.random((bh, bw)).astype(np.float32) - 0.5) * 0.5, 0.7)
    streak = np.asarray(Image.fromarray(((streak + 0.5) * 255).clip(0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur((16 * s, 0))),
                        np.float32) / 255.0 - 0.5
    u, v = xx / bw, yy / bh
    lum = 0.86 + 0.10 * np.exp(-((u - 0.30) / 0.40) ** 2) - 0.14 * v + streak * 0.26
    col = lum[..., None] * np.array([26.0, 70.0, 66.0], np.float32)
    tt = np.clip(-d / (2.4 * s), 0.0, 1.0)
    e = env(2.0 * s * np.sqrt(1.0 - (1.0 - tt) ** 2)) - ENV_FLAT
    col += np.clip(e, -90, 70)[..., None] * 0.30 * (tt < 1.0)[..., None]
    return down(to_img(col, np.clip(0.5 - d, 0.0, 1.0)), w, h)


def vignette(im):
    """The pool of light on the table: darker toward the screen's edges (the deck covers most of the right)."""
    xx, yy = grid(W, HT)
    d = np.hypot(xx - 250.0, yy - 300.0) / 430.0
    f = 1.0 - 0.36 * smooth(0.40, 1.10, d)
    a = np.asarray(im, np.float32).copy()
    a[..., :3] *= f[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


def draw_page():
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = vignette(plate)
    # the deck: a teal die-cast panel standing on the table, a dark plate let in under each Q-Link column
    place_box(im, teal_box(PW, PH, 14, seed=9, top=PANEL_TOP, low=PANEL_LOW, bevel=4.0, flake=0.0015), PX, PY, shadow=(-5, 8, 10, 175))
    for c, params in enumerate(DECK_COLS):
        n = len(params)
        pw_, ph_ = CELL_W + 2 * (QPAD - 3), ROW_TOPS[n - 1] + CELL_H - ROW_TOPS[0] + 2 * (QPAD - 3)
        place_box(im, dark_plate(pw_, ph_, seed=8 + c), col_x(c) - (QPAD - 3), ROW_TOPS[0] - (QPAD - 3), shadow=(2, 3, 3, 150))
    # the settings card: paper on the panel
    x0, y0, cw, ch = CARD
    sh = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + cw + 3, y0 + ch + 6], radius=8, fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    rng = np.random.default_rng(31)
    pa = np.zeros((ch, cw, 3), np.float32) + np.array(CARD_PAPER, np.float32)
    pa += ((value_noise(cw, ch, 24, rng) - 0.5) * 9.0)[..., None] + ((rng.random((ch, cw)) - 0.5) * 3.0)[..., None]
    pa *= 1.0 - 0.05 * np.linspace(0, 1, ch, dtype=np.float32)[:, None, None]
    pm = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=8, fill=255)
    paper = to_img(pa).convert("RGBA")
    paper.putalpha(pm)
    im.alpha_composite(paper, (x0, y0))
    # deck hardware that never moves: knob bodies and value windows (the key carries its own)
    p = Ink(W, HT)
    body, side = knob_body(CAP_O)
    for wd in deck_widgets():
        if wd["kind"] == "knob":
            cx, cy = wd["x"] + wd["kx"] + CAP_O // 2, wd["y"] + wd["ky"] + CAP_O // 2
            im.alpha_composite(body, (cx - side // 2, cy - side // 2))
            im.alpha_composite(value_slot(VAL_W, VAL_H), (wd["x"] + VAL_X, wd["y"] + VAL_Y))
        p.comic((wd["x"] + NAME_X, wd["y"] + NAME_Y), NAMES[wd["param"]], 24, track=1.0, anchor="lm")
    # print: the deck's heading, the column titles, our mark
    crate_icon(p, COL_X0 + 2, 26, 2.0, YEL)
    p.comic((COL_X0 + 36, 38), "CONTROL DECK", 30, track=2.5, anchor="lm")
    p.text((COL_X0 + 3 * COL_PITCH + 196, 42), "Q-LINK COLUMNS", 16, PRINT_SOFT, track=2.0, anchor="rm", path=FONT_SEMI)
    p.line([(COL_X0, 64), (COL_X0 + 3 * COL_PITCH + 196, 64)], width=1.2, fill=PRINT_SOFT)
    for c, t in enumerate(COL_TITLES):
        p.text((COL_X0 + c * COL_PITCH + 98, 80), t, 16, PRINT, track=2.4, path=FONT_SEMI)
    greasy_print(p, (COL_X0 + 2, 597), 32, YEL, edge=RED_EDGE, sw=1.6, anchor="lm")
    p.text((COL_X0 + 3 * COL_PITCH + 196, 597), "GREASYCRATEZ", 15, PRINT_SOFT, track=2.6, anchor="rm", path=FONT_SEMI)
    card_print(p)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------


def knob_cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VALUE), wd["vfont"]), "%d %d %d %d" % (wd["vx"], wd["vy"] - 1, wd["vw"], wd["vh"]),
                      "No", "Show", "Always")]
    overlay = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(overlay), children, "00000000")


def face_def(wd):
    """A live part on the pedal itself: the film strip only (its value shows on the deck)."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def cell_name(wd):
    return ("face_%s" if wd["kind"] == "face" else "deck_%s") % wd["strip"].split(".")[0]


def build_tui():
    cell_defs = {}
    for wd in all_widgets():
        if wd["kind"] == "button":
            continue
        name = cell_name(wd)
        if name not in cell_defs:
            cell_defs[name] = knob_cell_def(wd) if wd["kind"] == "knob" else face_def(wd)
    defs = list(cell_defs.items())
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    for wd in all_widgets():
        p = wd["param"]
        remap = [("Data", H(p))]
        bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"])
        if wd["kind"] == "button":
            ch.append(entry("%s %s" % (p, wd["tag"]), "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=remap))
        else:
            ch.append(entry(p + (" pedal" if wd["kind"] == "face" else ""), cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                            bounds, "Yes", "Hide", "Always", remap=remap))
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
    for wd in all_widgets():
        p = wd["param"]
        if wd["kind"] == "face":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(NORM[p] * 126)), 127), (wd["x"], wd["y"]))
        elif wd["kind"] == "knob":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(NORM[p] * 126)), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            tracked(d, (wd["x"] + wd["vx"] + wd["vw"] / 2.0, wd["y"] + wd["vy"] + wd["vh"] / 2.0), DEMO_TEXT.get(p, ""),
                    font(FONT_SEMI, 19), rgba(VALUE), track=0.2)
        else:
            im.alpha_composite(assets[wd["on"] if NORM[p] >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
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

    bg_pedal = draw_page()
    for p in FACE_KNOBS:
        save("face_%s.png" % p.lower(), face_pointer_strip(p))
    save("knob_ours.png", pointer_strip(CAP_O))
    x, y, w, h = fs_box("On")
    save("stomp_clear.png", Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    save(KEYS["On"][0], key_img("On", True))
    save(KEYS["On"][1], key_img("On", False))
    save("led_on.png", led_img(LED, True))
    save("led_off.png", led_img(LED, False))
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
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
