"""bent_spec.py - Squealz's BENT page: the fuzz board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Squealz's board).

The board: two germanium cans per channel (Q1 / Q2 left, Q3 / Q4 right), the five face pots along the top edge, the
feedback-network cap C3, the 9 V battery, body contacts on Q1's base and a jumper block for the transistor pair.
The bends:
  BATTERY  a trimmer in the battery lead (a dying cell)       -> lower supply that sags on every note and recovers slowly
  HOT GE   a hot air gun taped to Q1                          -> leakage up; the bias and the squeal pitch drift
  BIG CAP  a big electrolytic tacked across C3                -> the squeal drops up to three octaves (a growl)
  X-TALK   a red croc lead from the left feedback node to the right
                                                              -> the two channels' squeals pull on each other
  FINGER   two brass body contacts on Q1's base               -> hum, and the body pulls the squeal pitch down
  SCRATCH  a gritty pot spliced into the volume wiper         -> crackles and drop-outs
  PAIR     three jumpers: which transistors are in            -> Ge (stock) / Si / Ge+Si
  BEND     the toggle that switches all of it in (down = the stock fuzz, bit for bit)
Mauve solder mask, a squealing piglet in the copper, REV GC-49.

Q-Links in COLUMNS (the house direction): left column (bank 1) Battery, Hot Ge, Big Cap, X-Talk; right column (bank 2)
Finger, Scratch, Pair, BEND. The two-column layout is registered here at import (the Lost Hertz / Bitbratz way), so
bent_board.py stays identical to MoodRing's master. The mauve mask and the piglet are registered here too.
"""

import math

import bent_board as bb

# ---- Squealz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("mauve", dict(sub=(46, 28, 40), pour=(138, 98, 124), hi=(156, 114, 142), hi2=(186, 144, 170),
                                   hatch=(180, 138, 164), panel=(28, 16, 24), line=(248, 232, 242),
                                   dim=(234, 210, 224), edge=(30, 16, 26), bevel=(170, 126, 154)))

_mascot_mask = bb.mascot_mask


def _piglet_mask(kind, x, y, s=1.0):
    """A piglet in profile, snout up, squealing: round body, big head, a snout disc with two nostrils, a floppy ear,
    four stubby legs, a corkscrew tail and three squeal lines from the open mouth."""
    if kind != "piglet":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    ell(96, 120, 78, 56)                                     # body
    ell(186, 88, 46, 44)                                     # head, a little raised
    ell(232, 62, 18, 24)                                     # snout disc, tipped up
    ell(228, 56, 4.5, 6, 0)                                  # nostrils
    ell(238, 66, 4.5, 6, 0)
    poly([(204, 98), (226, 104), (212, 112)], fill=0)        # the open mouth
    poly([(166, 54), (150, 16), (190, 44)])                  # ear
    ell(196, 76, 6, 6, 0)                                    # eye
    for lx in (52, 84, 124, 152):                            # legs
        poly([(lx - 10, 160), (lx + 10, 160), (lx + 8, 196), (lx - 8, 196)])
    extras.append((bb.bezier(T(18, 108), T(-14, 92), T(-12, 132), T(8, 124), 30), 3))     # corkscrew tail
    extras.append((bb.bezier(T(8, 124), T(22, 116), T(4, 100), T(-6, 112), 20), 3))
    for k, (a, l) in enumerate(((-20, 26), (8, 30), (36, 24))):                           # the squeal
        r0, ang = 36, math.radians(a)
        p0 = T(222 + r0 * math.cos(ang), 104 + r0 * math.sin(ang))
        p1 = T(222 + (r0 + l) * math.cos(ang), 104 + (r0 + l) * math.sin(ang))
        extras.append(([p0, p1], 3))
    return m, extras, dots


bb.mascot_mask = _piglet_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads 14 px right of each panel
RPAD = -14                        # right column: gold pads 14 px left of each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
Q1, Q2 = (470, 250), (560, 250)          # left channel cans
Q3, Q4 = (720, 250), (810, 250)          # right channel cans
POTS_Y = 70
POTS_X = (440, 520, 600, 680, 760)       # Vol, Gate, Comp, Drive, Stab, along the board's top edge
C3 = (470, 352)                          # the feedback-network cap
BIGCAP = (468, 430)                      # the bender's big electrolytic
BATT = (770, 470)                        # 9 V battery
TRIM = (452, 488)                        # trimmer in the battery lead
CONTACTS = ((380, 300), (380, 340))      # body contacts on Q1's base
JMP = (880, 360)                         # the pair jumpers
GRIT = (880, 150)                        # the gritty pot (scratch)


def can(d, x, y, label):
    """A TO-18 germanium can seen from above: metal disc, a darker top, the tab, three legs to the board."""
    P = bb.P
    for k, dx in enumerate((-9, 0, 9)):
        d.line([P(x + dx), P(y + 18), P(x + dx * 1.4), P(y + 34)], fill=(196, 196, 190), width=bb.PW(2))
        bb.solder_joint(d, x + dx * 1.4, y + 36, 4.5)
    d.ellipse([P(x - 19), P(y - 19), P(x + 19), P(y + 19)], fill=(150, 152, 158), outline=(70, 72, 78), width=bb.PW(1.5))
    d.ellipse([P(x - 14), P(y - 14), P(x + 14), P(y + 14)], fill=(176, 178, 184))
    d.arc([P(x - 15), P(y - 15), P(x + 15), P(y + 15)], 200, 290, fill=(236, 238, 242), width=bb.PW(2))
    d.polygon(bb.pts([(x + 13, y + 12), (x + 21, y + 20), (x + 17, y + 23), (x + 10, y + 15)]), fill=(150, 152, 158))
    bb.silk_text(d, (x - 16, y - 40), label, 13)


def parts(d, lyr):
    _ = lyr
    for (x, lab) in zip(POTS_X, ("VOL", "GATE", "COMP", "DRIVE", "STAB")):
        bb.pot(d, x, POTS_Y, 22, "")
        bb.silk_text(d, (x + 26, POTS_Y - 30), lab, 12)
    can(d, Q1[0], Q1[1], "Q1 Ge")
    can(d, Q2[0], Q2[1], "Q2 Ge")
    can(d, Q3[0], Q3[1], "Q3 Ge")
    can(d, Q4[0], Q4[1], "Q4 Ge")
    bb.silk_text(d, (515, 300), "L", 14, bold=True)
    bb.silk_text(d, (765, 300), "R", 14, bold=True)
    bb.film_box(d, C3[0], C3[1], 40, 20, "47n")
    bb.silk_text(d, (C3[0] - 14, C3[1] + 16), "C3", 12)
    bb.electrolytic(d, BIGCAP[0], BIGCAP[1], 20, "470u")
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 70)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV6", 13)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1], 10)
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 30 - 11, JMP[1] - 10, JMP[0] - 30 + k * 30 + 11, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 44, JMP[1] + 16), "JP1 Ge Si G+S", 11)
    bb.pot(d, GRIT[0], GRIT[1], 20, "")
    bb.silk_text(d, (GRIT[0] - 14, GRIT[1] + 26), "RV7", 12)
    bb.resistor(d, 600, 680, 180)
    bb.silk_text(d, (626, 156), "R4", 12)


SPEC = dict(
    mask="mauve",
    title="SQUEALZ",
    rev="REV GC-49",
    mascot=("piglet", 572, 304, 0.72),
    seed=49,
    top=[
        dict(kind="knob", param="Battery", name="Battery", pad_dx=LPAD, to=(TRIM[0] - 6, TRIM[1] - 8),
             path=bb.route_hv(lpad(0), (TRIM[0] - 6, TRIM[1] - 8))),
        dict(kind="knob", param="Hot Ge", name="Hot Ge", pad_dx=LPAD, to=(Q1[0] - 20, Q1[1] - 4),
             path=bb.route_hv(lpad(1), (Q1[0] - 20, Q1[1] - 4))),
        dict(kind="knob", param="Big Cap", name="Big Cap", pad_dx=LPAD, to=(BIGCAP[0] - 26, BIGCAP[1]),
             path=bb.route_hv(lpad(2), (BIGCAP[0] - 26, BIGCAP[1]))),
        dict(kind="knob", param="X-Talk", name="X-Talk", pad_dx=LPAD, to=(Q2[0], Q2[1] + 40),
             path=bb.route_hv(lpad(3), (Q2[0], Q2[1] + 40))),
    ],
    bottom=[
        dict(kind="knob", param="Finger", name="Finger", pad_dx=RPAD, to=(CONTACTS[0][0] + 10, CONTACTS[0][1] - 40),
             path=bb.route_hv(rpad(0), (CONTACTS[0][0] + 10, CONTACTS[0][1] - 40))),
        dict(kind="knob", param="Scratch", name="Scratch", pad_dx=RPAD, to=(GRIT[0] + 24, GRIT[1]),
             path=bb.route_hv(rpad(1), (GRIT[0] + 24, GRIT[1]))),
        dict(kind="seg", param="Pair", name="Pair", options=["Ge", "Si", "Ge+Si"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(POTS_X[0], POTS_Y + 26), (POTS_X[0], 200), (Q1[0], 200), (Q1[0], Q1[1] - 20)],      # pots -> Q1 / Q2
        [(POTS_X[3], POTS_Y + 26), (POTS_X[3], 214), (Q2[0], 214), (Q2[0], Q2[1] - 20)],
        [(Q2[0] + 20, Q2[1]), (Q3[0] - 20, Q3[1])],                                            # left -> right supply rail
        [(Q2[0], Q2[1] + 40), (Q2[0], C3[1]), (C3[0] + 22, C3[1])],                           # feedback node -> C3
        [(BATT[0] - 76, BATT[1]), (TRIM[0] + 16, TRIM[1])],                                    # battery -> trimmer
        [(POTS_X[4], POTS_Y + 26), (POTS_X[4], 150), (Q4[0], 150), (Q4[0], Q4[1] - 20)],
    ],
    parts=parts,
    tape=[(Q1[0] + 4, Q1[1] - 2, 64, 18, -12, 49)],                                            # the heat gun's kapton on Q1
    wires=[
        ((BIGCAP[0] + 20, BIGCAP[1] - 6), (BIGCAP[0] + 60, BIGCAP[1] - 30), (C3[0] + 50, C3[1] + 20), (C3[0] + 18, C3[1] + 6), (240, 200, 40)),
        ((GRIT[0] - 18, GRIT[1] + 8), (GRIT[0] - 60, GRIT[1] + 60), (POTS_X[0] + 30, 120), (POTS_X[0] + 14, POTS_Y + 16), (60, 160, 236)),
    ],
    leads=[((Q2[0] + 6, Q2[1] + 44), (Q4[0] - 6, Q4[1] + 44), -20, 200, (220, 40, 40), 50)],   # X-TALK: left node -> right node
    glue=[(BIGCAP[0], BIGCAP[1] + 26, 22, 12)],
    kapton=[(JMP[0] - 4, JMP[1] - 30, 70, 14, 6, 21)],
    sticker=(720, 540),
    notes=[
        (500, 492, "kill the battery", 19, -4),
        (336, 176, "cook it", 19, -3),
        (500, 410, "fat cap", 19, 4),
        (600, 196, "make em argue", 19, 3),
        (330, 250, "lick here", 19, -4),
        (840, 100, "gritty", 19, 3),
        (850, 400, "swap em", 19, -4),
        (842, 584, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(900, 230, 10)],
    stars=[(720, 452), (944, 500)],
    tag=(870, 290),
    legend=(360, 560),
)

PRODUCT = "Squealz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Battery": (0.35, "35 %"), "Hot Ge": (0.6, "60 %"), "Big Cap": (0.0, "Off"), "X-Talk": (0.4, "40 %"),
        "Finger": (0.2, "20 %"), "Scratch": (0.0, "Off"), "Pair": (0, ""), "Bend": (1, "")}
