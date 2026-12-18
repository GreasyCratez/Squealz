"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] (Blender 5.x), after python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the colour plate, 1280 x 628)
and anchors.json (where every live control sits on the screen). All geometry, materials and lighting are original.
Positions are in inches (face_geom.py).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.20, 0.18, 0.17, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


TEAL = srgb((56, 156, 143))
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.30)
warm = material("Warm chrome", (0.92, 0.86, 0.74), 1.0, 0.10)     # the footswitch hardware is warm, as on the photo
black = material("Gloss black phenolic", (0.010, 0.010, 0.011), 0.0, 0.20, 0.5)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)

# the enamel: the painted face on the top, plain red everywhere else, one clear coat over both
enamel = material("Teal enamel", TEAL, 0.0, 0.36, 0.55)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*TEAL, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def knob(name, x, y, z0, R, h, lobes=12, seg=200):
    """The tall scalloped knob: a smooth skirt, fluted sides, a softly domed top."""
    rings = [(0.00, 0.900, 0.0), (0.03, 0.935, 0.0), (0.20, 0.935, 0.0), (0.25, 0.900, 0.0), (0.29, 0.975, 0.6), (0.36, 1.000, 1.0),
             (0.80, 0.985, 1.0), (0.92, 0.960, 1.0), (0.97, 0.915, 0.9), (0.995, 0.840, 0.6), (1.012, 0.700, 0.25), (1.024, 0.450, 0.0),
             (1.030, 0.200, 0.0)]
    bm = bmesh.new()
    loops = []
    for zf, rf, fl in rings:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            flute = 1.0 - 0.125 * fl * (0.5 - 0.5 * math.cos(lobes * a)) ** 0.8
            r = R * rf * flute
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf * h)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    top = bm.verts.new((0, 0, 1.032 * h))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(black)
    return o


def wood_material():
    """A warm oak table top: planks 3.4 in wide running left to right, each with its own grain phase and tone, dark
    seams between them, fine pores, a satin finish with a light clear coat."""
    m = bpy.data.materials.new("Oak table")
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes["Principled BSDF"]
    tc = nodes.new("ShaderNodeTexCoord")
    brick = nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.offset_frequency = 2
    brick.squash = 1.0
    brick.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1)
    brick.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1)
    brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1)
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.010
    brick.inputs["Mortar Smooth"].default_value = 0.35
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = 17.0
    brick.inputs["Row Height"].default_value = 3.4
    sepc = nodes.new("ShaderNodeSeparateColor")
    # grain coordinates: stretched along x, shifted per plank
    mp = nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.05, 1.0, 1.0)
    vm = nodes.new("ShaderNodeVectorMath")
    vm.operation = "ADD"
    mul = nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = (53.0, 29.0, 7.0)
    wave = nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.wave_profile = "SAW"
    wave.inputs["Scale"].default_value = 2.2
    wave.inputs["Distortion"].default_value = 7.0
    wave.inputs["Detail"].default_value = 5.0
    wave.inputs["Detail Scale"].default_value = 1.4
    wave.inputs["Detail Roughness"].default_value = 0.6
    pores = nodes.new("ShaderNodeTexNoise")
    pores.inputs["Scale"].default_value = 90.0
    pores.inputs["Detail"].default_value = 6.0
    pores.inputs["Roughness"].default_value = 0.7
    mp2 = nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (0.12, 1.0, 1.0)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.05
    ramp.color_ramp.elements[0].color = (0.15, 0.066, 0.026, 1)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = (0.40, 0.205, 0.088, 1)
    mid = ramp.color_ramp.elements.new(0.55)
    mid.color = (0.27, 0.130, 0.052, 1)
    # a per-plank tone shift
    tone = nodes.new("ShaderNodeMix")
    tone.data_type = "RGBA"
    tone.blend_type = "MULTIPLY"
    tone_ramp = nodes.new("ShaderNodeMapRange")
    tone_ramp.inputs["To Min"].default_value = 0.78
    tone_ramp.inputs["To Max"].default_value = 1.18
    tone_c = nodes.new("ShaderNodeCombineColor")
    pore_mix = nodes.new("ShaderNodeMix")
    pore_mix.data_type = "RGBA"
    pore_mix.blend_type = "MULTIPLY"
    pore_mix.inputs["Factor"].default_value = 0.30
    pore_rng = nodes.new("ShaderNodeMapRange")
    pore_rng.inputs["From Min"].default_value = 0.35
    pore_rng.inputs["From Max"].default_value = 0.70
    pore_rng.inputs["To Min"].default_value = 0.55
    pore_rng.inputs["To Max"].default_value = 1.0
    pore_col = nodes.new("ShaderNodeCombineColor")
    seam = nodes.new("ShaderNodeMix")
    seam.data_type = "RGBA"
    seam.inputs["B"].default_value = (0.004, 0.002, 0.001, 1)
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.02
    links.new(tc.outputs["Object"], brick.inputs["Vector"])
    links.new(brick.outputs["Color"], sepc.inputs["Color"])
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    comb = nodes.new("ShaderNodeCombineXYZ")
    links.new(sepc.outputs["Red"], comb.inputs["X"])
    links.new(sepc.outputs["Red"], comb.inputs["Y"])
    links.new(sepc.outputs["Red"], comb.inputs["Z"])
    links.new(comb.outputs["Vector"], mul.inputs[0])
    links.new(mp.outputs["Vector"], vm.inputs[0])
    links.new(mul.outputs["Vector"], vm.inputs[1])
    links.new(vm.outputs["Vector"], wave.inputs["Vector"])
    gnoise = nodes.new("ShaderNodeTexNoise")
    gnoise.inputs["Scale"].default_value = 5.5
    gnoise.inputs["Detail"].default_value = 9.0
    gnoise.inputs["Roughness"].default_value = 0.62
    gnoise.inputs["Distortion"].default_value = 0.5
    links.new(vm.outputs["Vector"], gnoise.inputs["Vector"])
    gmap = nodes.new("ShaderNodeMapRange")
    gmap.inputs["From Min"].default_value = 0.30
    gmap.inputs["From Max"].default_value = 0.72
    gmix = nodes.new("ShaderNodeMath")
    gmix.operation = "ADD"
    wmul = nodes.new("ShaderNodeMath")
    wmul.operation = "MULTIPLY"
    wmul.inputs[1].default_value = 0.35
    nmul = nodes.new("ShaderNodeMath")
    nmul.operation = "MULTIPLY"
    nmul.inputs[1].default_value = 0.70
    links.new(gnoise.outputs["Fac"], gmap.inputs["Value"])
    links.new(gmap.outputs["Result"], nmul.inputs[0])
    links.new(wave.outputs["Fac"], wmul.inputs[0])
    links.new(nmul.outputs["Value"], gmix.inputs[0])
    links.new(wmul.outputs["Value"], gmix.inputs[1])
    links.new(gmix.outputs["Value"], ramp.inputs["Fac"])
    links.new(sepc.outputs["Red"], tone_ramp.inputs["Value"])
    links.new(tone_ramp.outputs["Result"], tone_c.inputs["Red"])
    links.new(tone_ramp.outputs["Result"], tone_c.inputs["Green"])
    links.new(tone_ramp.outputs["Result"], tone_c.inputs["Blue"])
    tone.inputs["Factor"].default_value = 1.0
    links.new(ramp.outputs["Color"], tone.inputs["A"])
    links.new(tone_c.outputs["Color"], tone.inputs["B"])
    links.new(tc.outputs["Object"], mp2.inputs["Vector"])
    links.new(mp2.outputs["Vector"], pores.inputs["Vector"])
    links.new(vm.outputs["Vector"], pores.inputs["Vector"])
    links.new(pores.outputs["Fac"], pore_rng.inputs["Value"])
    links.new(pore_rng.outputs["Result"], pore_col.inputs["Red"])
    links.new(pore_rng.outputs["Result"], pore_col.inputs["Green"])
    links.new(pore_rng.outputs["Result"], pore_col.inputs["Blue"])
    links.new(tone.outputs["Result"], pore_mix.inputs["A"])
    links.new(pore_col.outputs["Color"], pore_mix.inputs["B"])
    links.new(brick.outputs["Fac"], seam.inputs["Factor"])
    links.new(pore_mix.outputs["Result"], seam.inputs["A"])
    links.new(seam.outputs["Result"], bsdf.inputs["Base Color"])
    links.new(gmap.outputs["Result"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.46
    bsdf.inputs["Coat Weight"].default_value = 0.22
    bsdf.inputs["Coat Roughness"].default_value = 0.30
    return m


floor = wood_material()


H = G.PED_H
box("Oak table", (0, 0, -0.05), (60, 60, 0.1), floor, 0)
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0.115, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

anchors = {}
KR = G.KNOB_R * G.UNIT
KH = 0.44
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, H + 0.012), KR * 0.80, 0.024, nickel, bevel=0.004, n=6)
    knob("Knob " + name, x, y, H + 0.03, KR, KH)
    top = H + 0.03 + 1.032 * KH
    anchors[name] = dict(c=(x, y, top), ex=(x + KR, y, top), ey=(x, y + KR, top), ez=(x, y, top - KR))

# the two footswitches: washer, hex nut, threaded bushing, a chrome collar round a black button
fsx = {}
for name, (u, v) in G.FS.items():
    fx, fy = G.model_xy(u, v)
    fsx[name] = (fx, fy)
    cyl("Switch washer", (fx, fy, H + 0.010), 0.36, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.060), 0.345, 0.080, warm, bevel=0.014, n=6)
    o.rotation_euler = (0, 0, math.radians(0 if name == "Boost On" else 4))
    cyl("Switch bushing", (fx, fy, H + 0.15), 0.280, 0.12, warm, bevel=0.012)
    cyl("Switch collar", (fx, fy, H + 0.28), 0.250, 0.20, warm, bevel=0.040)
    cyl("Switch button", (fx, fy, H + 0.385), 0.192, 0.022, black, bevel=0.010)


# jacks on both sides
jx, jy = G.model_xy(0, G.JACK_V)
for side in (-1, 1):
    px = side * G.PED_W / 2
    rot = (0, math.pi / 2, 0)
    cyl("Jack washer", (px + side * 0.008, jy, 0.66), 0.255, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (px + side * 0.045, jy, 0.66), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (px + side * 0.105, jy, 0.66), 0.160, 0.075, nickel, rot, bevel=0.012)
    cyl("Jack bore", (px + side * 0.144, jy, 0.66), 0.105, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-6.5, 2.5, 10), 1500, (1.0, 0.95, 0.88), 7, 5)
area("Front fill", (1.5, -9, 6), 420, (1.0, 0.96, 0.92), 8, 3)
area("Right edge", (8, 1, 5), 520, (0.80, 0.88, 1.0), 4, 6)
area("Back strip", (0, 9, 6), 500, (1.0, 0.86, 0.70), 9, 1.2)

# a warm pool of light on the table, falling away to the edges (a natural vignette)
bpy.ops.object.light_add(type="SPOT", location=(-1.0, -3.0, 16))
sp = bpy.context.object
sp.name = "Lamp pool"
sp.rotation_euler = (Vector((0.5, 0.5, 0.0)) - sp.location).to_track_quat("-Z", "Y").to_euler()
sp.data.energy = 4200
sp.data.color = (1.0, 0.86, 0.66)
sp.data.spot_size = math.radians(52)
sp.data.spot_blend = 1.0
sp.data.shadow_soft_size = 3.0

# camera: in front of and above the pedal, a normal lens, the pedal framed on the left of the screen
TILT = math.radians(21)
DIST = 22.0
target = Vector((0, -0.02, H * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.338
cam.data.shift_y = 0.0
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["leds"] = {}
for name, (u, v) in G.LEDS.items():
    lx, ly = G.model_xy(u, v)
    layout["leds"][name] = dict(c=pixel((lx, ly, H)), ex=pixel((lx + 0.1, ly, H)), ey=pixel((lx, ly + 0.1, H)))
layout["footswitch"] = {}
for name, (fx, fy) in fsx.items():
    layout["footswitch"][name] = dict(c=pixel((fx, fy, H + 0.25)), top=pixel((fx, fy + 0.34, H + 0.43)), bottom=pixel((fx, fy - 0.37, H)),
                                      left=pixel((fx - 0.40, fy, H + 0.1)), right=pixel((fx + 0.40, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)
