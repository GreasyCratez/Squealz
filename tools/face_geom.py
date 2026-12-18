"""Squealz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 325 wide x 610 tall, origin top left, laid out from the reference photo (briefs/Squealz-ref, never shipped):
the upright five-knob 2-1-2 box with one footswitch, seen straight down. The same units the old 2D page used.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 325, 610
PED_W = 2.50                         # inches across
PED_L = PED_W * FH / FW              # 4.69 long
PED_H = 1.45                         # box height
UNIT = PED_W / FW                    # inches per face unit

KX = (0.235, 0.500, 0.765)
KNOBS = {"Vol": (KX[0] * FW, 0.103 * FH), "Gate": (KX[2] * FW, 0.103 * FH), "Comp": (KX[1] * FW, 0.216 * FH),
         "Drive": (KX[0] * FW, 0.339 * FH), "Stab": (KX[2] * FW, 0.339 * FH)}
KNOB_R = 33                          # face units (the cap's widest radius)
FS = {"On": (0.5 * FW, 0.700 * FH)}
LEDS = {"On": (0.5 * FW, 0.447 * FH)}
JACK_V = 0.53 * FH                   # the side jacks, face units from the top
LABEL_DY = 50                        # a knob's label sits this far under its centre (face units)
ARCH_TOP, ARCH_CAP, ARCH_SAG, ARCH_SPAN = 303, 70, 34, 270


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
