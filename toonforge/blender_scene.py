"""Builds and renders one animated scene. Runs INSIDE Blender:

    blender -b --factory-startup -P blender_scene.py -- job.json

The job JSON holds the timed scene (lines, emotions, actions, shots, lip-sync
envelopes), the series bible (characters, palette) and render settings.
Only the standard library + bpy/mathutils are used here. Tested on Blender 4.0+.
"""

import json
import math
import random
import sys

import bpy
from mathutils import Vector


def hex_rgba(h, a=1.0):
    h = h.lstrip("#")
    if len(h) != 6:
        h = "888888"
    srgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def mix(c1, c2, t):
    return tuple(a + (b - a) * t for a, b in zip(c1, c2))


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- materials

STYLE = "toon"
_mats = {}


def material(name, color, rough=0.5, emission=0.0, metallic=0.0):
    key = (name, tuple(round(c, 4) for c in color), emission)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if emission > 0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = color
        em.inputs["Strength"].default_value = emission
        nt.links.new(em.outputs[0], out.inputs[0])
    elif STYLE == "toon":
        # Cel shading: diffuse lighting -> quantised bands -> tinted by base colour.
        diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
        s2r = nt.nodes.new("ShaderNodeShaderToRGB")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.0, (0.42, 0.42, 0.5, 1)
        els[1].position, els[1].color = 0.12, (0.75, 0.75, 0.8, 1)
        e = els.new(0.45)
        e.color = (1.0, 1.0, 1.0, 1)
        e2 = els.new(0.9)
        e2.color = (1.25, 1.22, 1.15, 1)
        try:  # Blender 3.4+: generic Mix node in colour mode
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            in_a, in_b, mul_out = mul.inputs[6], mul.inputs[7], mul.outputs[2]
        except RuntimeError:
            mul = nt.nodes.new("ShaderNodeMixRGB")
            mul.blend_type = "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            in_a, in_b, mul_out = mul.inputs[1], mul.inputs[2], mul.outputs[0]
        in_b.default_value = color
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(diff.outputs[0], s2r.inputs[0])
        nt.links.new(s2r.outputs[0], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], in_a)
        nt.links.new(mul_out, em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs[0])
    else:
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = color
        p.inputs["Roughness"].default_value = rough
        p.inputs["Metallic"].default_value = metallic
        nt.links.new(p.outputs[0], out.inputs[0])
    _mats[key] = m
    return m


def outline_material():
    if "outline" in _mats:
        return _mats["outline"]
    m = bpy.data.materials.new("outline")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.02, 0.02, 0.03, 1)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    m.use_backface_culling = True
    _mats["outline"] = m
    return m


def shadow_material():
    if "blob" in _mats:
        return _mats["blob"]
    m = bpy.data.materials.new("blob_shadow")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.0, 0.0, 0.02, 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.35
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    for attr, val in (("blend_method", "BLEND"), ("surface_render_method", "BLENDED"), ("shadow_method", "NONE")):
        try:
            setattr(m, attr, val)
        except (AttributeError, TypeError):
            pass
    _mats["blob"] = m
    return m


# ---------------------------------------------------------------- primitives

def _finish(obj, mat, parent=None, smooth=True, outline=0.0):
    obj.data.materials.append(mat)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    if parent is not None:
        obj.parent = parent
    if outline > 0:
        obj.data.materials.append(outline_material())
        mod = obj.modifiers.new("outline", "SOLIDIFY")
        mod.thickness = outline
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.material_offset = 1
    return obj


def sphere(name, loc, scale, mat, parent=None, outline=0.0, segs=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=1, location=loc)
    o = bpy.context.active_object
    o.name, o.scale = name, scale
    return _finish(o, mat, parent, outline=outline)


def box(name, loc, size, mat, parent=None, bevel=0.0, outline=0.0, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name, o.scale = name, size
    if bevel:
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        b = o.modifiers.new("bevel", "BEVEL")
        b.width, b.segments = bevel, 4
    return _finish(o, mat, parent, smooth=bool(bevel), outline=outline)


def cyl(name, loc, r, depth, mat, parent=None, rot=(0, 0, 0), verts=32, outline=0.0, r2=None):
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    return _finish(o, mat, parent, smooth=True, outline=outline)


def torus(name, loc, r1, r2, mat, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=r1, minor_radius=r2, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    return _finish(o, mat, parent)


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    if parent is not None:
        o.parent = parent
    return o


# ---------------------------------------------------------------- characters

class Rig:
    pass


def build_character(c, x):
    h = 1.2 * float(c.get("height", 1.0))
    body_col = hex_rgba(c["body_color"])
    acc_col = hex_rgba(c["accent_color"])
    body_mat = material("body_" + c["id"], body_col, 0.45)
    acc_mat = material("acc_" + c["id"], acc_col, 0.4)
    white = material("white", (0.95, 0.95, 0.95, 1), 0.2)
    black = material("black", (0.01, 0.01, 0.015, 1), 0.3)
    blush = material("blush", hex_rgba("#FF7FA0"), 0.6)
    dark = material("feet", mix(body_col, (0, 0, 0, 1), 0.55), 0.6)

    r = Rig()
    r.id, r.h = c["id"], h
    r.root = empty("char_" + c["id"], (x, 0, 0))
    r.body = empty("pivot_" + c["id"], (0, 0, 0), r.root)
    shape = c.get("shape", "bean")
    ol = 0.022
    if shape == "cube":
        w, d = 0.8, 0.7
        box("body", (0, 0, h / 2), (w, d, h), body_mat, r.body, bevel=0.18, outline=ol)
        front = lambda z: -d / 2  # noqa: E731
    elif shape == "tall":
        w = d = 0.66
        cyl("body", (0, 0, h / 2), 0.33, h, body_mat, r.body, outline=ol)
        cap = sphere("cap", (0, 0, h), (0.33, 0.33, 0.18), body_mat, r.body, outline=ol)
        cap.location.z = h - 0.02
        front = lambda z: -0.33  # noqa: E731
    else:
        sx, sy, sz = {"bean": (0.45, 0.4, h / 2), "round": (0.56, 0.5, h * 0.44), "blob": (0.62, 0.5, h * 0.36)}.get(
            shape, (0.45, 0.4, h / 2)
        )
        w, d = sx * 2, sy * 2
        sphere("body", (0, 0, sz), (sx, sy, sz), body_mat, r.body, outline=ol)
        h = sz * 2
        r.h = h
        front = lambda z: -sy * math.sqrt(max(0.05, 1 - ((z - sz) / sz) ** 2))  # noqa: E731

    zf = h * 0.7
    yf = front(zf)
    r.face_z = zf
    # Eyes (pivot scales on Z to blink)
    r.eyes = empty("eyes_" + c["id"], (0, yf, zf), r.body)
    r.pupils = []
    for side in (-1, 1):
        sphere("eye", (side * 0.14, -0.02, 0), (0.105, 0.06, 0.125), white, r.eyes, outline=0.012)
        p = sphere("pupil", (side * 0.14, -0.075, -0.01), (0.055, 0.03, 0.065), black, r.eyes)
        sphere("glint", (side * 0.14 + 0.02, -0.105, 0.025), (0.016, 0.01, 0.016), white, p.parent)
        r.pupils.append(p)
    r.pupil_base = [p.location.copy() for p in r.pupils]
    # Brows
    r.brows = []
    for side in (-1, 1):
        b = box("brow", (side * 0.14, yf - 0.05, zf + 0.2), (0.13, 0.03, 0.03), black, r.body, bevel=0.012)
        r.brows.append(b)
    r.brow_base_z = zf + 0.2
    # Mouth
    my = front(zf - 0.22)
    r.mouth = sphere("mouth", (0, my - 0.01, zf - 0.22), (0.1, 0.03, 0.02), black, r.body)
    for side in (-1, 1):
        sphere("cheek", (side * 0.25, front(zf - 0.13) + 0.02, zf - 0.13), (0.06, 0.02, 0.035), blush, r.body)
    # Arms
    r.arms = []
    for side in (-1, 1):
        sh = empty("shoulder", (side * (w / 2 - 0.02), 0, h * 0.45), r.body)
        sphere("arm", (side * 0.03, 0, -0.2), (0.07, 0.07, 0.22), body_mat, sh, outline=0.015)
        sphere("hand", (side * 0.03, 0, -0.42), (0.085, 0.085, 0.085), body_mat, sh, outline=0.015)
        r.arms.append(sh)
    # Feet
    for side in (-1, 1):
        sphere("foot", (side * 0.16, -0.06, 0.05), (0.13, 0.17, 0.07), dark, r.root, outline=0.012)
    add_accessory(c.get("accessory", "none"), r, h, w, yf, zf, acc_mat, black)
    r.shadow = sphere("shadow_" + c["id"], (x, 0, 0.012), (0.55, 0.4, 0.005), shadow_material(), segs=24)
    return r


def add_accessory(kind, r, h, w, yf, zf, acc, black):
    top = h
    if kind == "hat":
        cyl("brim", (0, 0, top - 0.02), 0.42, 0.04, acc, r.body, outline=0.012)
        cyl("crown", (0, 0, top + 0.16), 0.26, 0.34, acc, r.body, outline=0.012)
        cyl("band", (0, 0, top + 0.03), 0.265, 0.06, black, r.body)
    elif kind == "glasses":
        for side in (-1, 1):
            torus("lens", (side * 0.14, yf - 0.1, zf), 0.12, 0.018, black, r.body, rot=(math.pi / 2, 0, 0))
        box("bridge", (0, yf - 0.1, zf + 0.02), (0.06, 0.02, 0.02), black, r.body)
    elif kind == "bowtie":
        for side in (-1, 1):
            cyl("tie", (side * 0.08, yf - 0.02, h * 0.42), 0.07, 0.15, acc, r.body, rot=(0, side * math.pi / 2, 0),
                verts=3, r2=0.0, outline=0.01)
        sphere("knot", (0, yf - 0.04, h * 0.42), (0.035, 0.03, 0.035), acc, r.body)
    elif kind == "antenna":
        cyl("stalk", (0, 0, top + 0.2), 0.015, 0.4, black, r.body)
        sphere("bulb", (0, 0, top + 0.42), (0.07, 0.07, 0.07), material("glow", hex_rgba("#FFF27A"), emission=3.0), r.body)
    elif kind == "crown":
        gold = material("gold", hex_rgba("#FFC93C"), 0.25, metallic=0.8)
        cyl("crown", (0, 0, top + 0.04), 0.24, 0.14, gold, r.body, outline=0.01)
        for i in range(5):
            a = i / 5 * math.tau
            cyl("spike", (math.cos(a) * 0.2, math.sin(a) * 0.2, top + 0.17), 0.05, 0.14, gold, r.body, verts=4, r2=0.0)
    elif kind == "headphones":
        torus("band", (0, 0, top - 0.08), w / 2 + 0.05, 0.03, black, r.body, rot=(0, math.pi / 2, 0))
        for side in (-1, 1):
            cyl("cup", (side * (w / 2 + 0.04), 0, zf), 0.12, 0.08, acc, r.body, rot=(0, math.pi / 2, 0), outline=0.01)
    elif kind == "scarf":
        torus("scarf", (0, 0, h * 0.5), w / 2 + 0.02, 0.06, acc, r.body)
        box("tail", (0.15, yf - 0.03, h * 0.38), (0.1, 0.04, 0.25), acc, r.body, bevel=0.02)


# ---------------------------------------------------------------- environment

INTERIORS = {"room", "office", "kitchen", "classroom", "stage"}
DEFAULT_PROPS = {
    "park": ["tree", "tree", "bush", "bench", "lamp_post", "bush", "tree"],
    "city": ["building", "building", "building", "lamp_post", "car", "building", "sign"],
    "room": ["couch", "lamp", "tv", "bookshelf"],
    "space": ["planet", "rocket", "rock", "rock"],
    "forest": ["tree"] * 9 + ["rock", "bush", "bush"],
    "desert": ["cactus", "cactus", "rock", "cactus", "rock"],
    "beach": ["palm_tree", "palm_tree", "rock"],
    "office": ["desk", "computer", "bookshelf", "lamp"],
    "stage": ["spotlight", "spotlight"],
    "kitchen": ["fridge", "table", "pizza"],
    "classroom": ["chalkboard", "desk", "desk", "bookshelf"],
    "castle": ["tower", "tower", "flag", "tower", "rock"],
}


def build_world(scene, palette, rng):
    loc, tod = scene["location"], scene["time_of_day"]
    sky_top, sky_bot = hex_rgba(palette["sky_top"]), hex_rgba(palette["sky_bottom"])
    ground = hex_rgba(palette["ground"])
    if tod == "sunset":
        sky_top, sky_bot = mix(sky_top, hex_rgba("#5B3E96"), 0.5), mix(sky_bot, hex_rgba("#FF9A5A"), 0.7)
    elif tod == "night":
        sky_top, sky_bot = hex_rgba("#070B24"), hex_rgba("#1E2A5A")
    if loc == "space":
        sky_top, sky_bot = hex_rgba("#02020A"), hex_rgba("#100A2A")
        ground = hex_rgba("#8D8FA3")
    elif loc in ("desert", "beach"):
        ground = hex_rgba("#F2D49B")

    world = bpy.data.worlds.new("sky")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.45, sky_bot
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.85, sky_top
    maprange = nt.nodes.new("ShaderNodeMapRange")
    maprange.inputs["From Min"].default_value = -1
    bg = nt.nodes.new("ShaderNodeBackground")
    lp = nt.nodes.new("ShaderNodeLightPath")
    strength = nt.nodes.new("ShaderNodeMapRange")
    strength.inputs["To Min"].default_value = 0.35
    strength.inputs["To Max"].default_value = 1.0
    nt.links.new(lp.outputs["Is Camera Ray"], strength.inputs["Value"])
    nt.links.new(strength.outputs[0], bg.inputs["Strength"])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], maprange.inputs["Value"])
    nt.links.new(maprange.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs[0])

    gmat = material("ground", ground, 0.8)
    bpy.ops.mesh.primitive_plane_add(size=160, location=(0, 0, 0))
    g = bpy.context.active_object
    g.data.materials.append(gmat)

    if loc in INTERIORS:
        wall = material("wall", mix(hex_rgba(palette["sky_bottom"]), hex_rgba(palette["accent"]), 0.18), 0.9)
        trim = material("trim", hex_rgba(palette["accent"]), 0.6)
        box("backwall", (0, 6, 4), (40, 0.3, 8), wall)
        box("trim", (0, 5.84, 0.15), (40, 0.05, 0.3), trim)
        box("lwall", (-11, -2, 4), (0.3, 20, 8), wall)
        box("rwall", (11, -2, 4), (0.3, 20, 8), wall)
        if loc == "stage":
            red = material("curtain", hex_rgba("#A3122A"), 0.7)
            for i in range(16):
                cyl("fold", (-10 + i * 1.3, 5.6, 4), 0.38, 8, red, verts=12)
            box("stage", (0, -1, 0.0), (18, 12, 0.3), material("wood", hex_rgba("#8B5A2B"), 0.5))
        else:
            win = material("window", mix(sky_bot, (1, 1, 1, 1), 0.3), emission=1.2)
            for wx in (-5.5, 5.5):
                box("window", (wx, 5.82, 3.4), (2.6, 0.05, 2.0), win)
                box("frame", (wx, 5.8, 3.4), (2.8, 0.03, 2.2), trim)
    elif loc == "beach":
        water = material("water", hex_rgba("#2EC4D6"), 0.1)
        bpy.ops.mesh.primitive_plane_add(size=160, location=(0, 86, 0.02))
        bpy.context.active_object.data.materials.append(water)
    elif loc == "space":
        star = material("star", (1, 1, 1, 1), emission=6.0)
        for i in range(160):
            a, b = rng.uniform(0.15, math.pi - 0.15), rng.uniform(0.05, 1.3)
            d = 70
            sphere("star", (math.cos(a) * d, math.sin(a) * d, math.sin(b) * 40 + 2), (0.12,) * 3, star, segs=6)
    if tod == "night" and loc != "space" and loc not in INTERIORS:
        star = material("star", (1, 1, 1, 1), emission=4.0)
        for i in range(70):
            sphere("star", (rng.uniform(-60, 60), 70, rng.uniform(10, 45)), (0.12,) * 3, star, segs=6)
        sphere("moon", (18, 65, 32), (3, 3, 3), material("moon", hex_rgba("#FFF6D5"), emission=2.5))

    props = list(scene.get("props") or []) + DEFAULT_PROPS.get(loc, [])
    rng.shuffle(props)
    slots = []
    interior = loc in INTERIORS
    for i, kind in enumerate(props[:14]):
        for _ in range(30):
            if interior:
                px, py = rng.uniform(-9, 9), rng.uniform(3.8, 5.2)
            else:
                px, py = rng.uniform(-16, 16), rng.uniform(3.5, 22)
            if all(abs(px - sx) > 2.2 or abs(py - sy) > 2.2 for sx, sy in slots):
                break
        slots.append((px, py))
        build_prop(kind, (px, py), palette, rng)


def build_prop(kind, at, palette, rng):
    x, y = at
    accent = hex_rgba(palette["accent"])
    wood = material("wood", hex_rgba("#8B5A2B"), 0.6)
    leaf = material("leaf", hex_rgba(rng.choice(["#4CAF50", "#3E9B4F", "#66BB6A"])), 0.7)
    grey = material("grey", hex_rgba("#9AA0A6"), 0.6)
    darkm = material("darkm", hex_rgba("#2E3440"), 0.4)
    o = 0.018
    s = rng.uniform(0.85, 1.25)
    if kind == "tree":
        cyl("trunk", (x, y, 0.9 * s), 0.18 * s, 1.8 * s, wood, outline=o)
        for dz, rr in ((2.2, 1.0), (2.9, 0.75), (1.9, 0.8)):
            sphere("leaves", (x + rng.uniform(-0.3, 0.3), y, dz * s), (rr * s,) * 3, leaf, outline=o, segs=16)
    elif kind == "bush":
        for _ in range(3):
            sphere("bush", (x + rng.uniform(-0.5, 0.5), y + rng.uniform(-0.2, 0.2), 0.35), (0.55 * s,) * 3, leaf, segs=16,
                   outline=o)
    elif kind == "rock":
        sphere("rock", (x, y, 0.2), (0.7 * s, 0.55 * s, 0.45 * s), grey, segs=8, outline=o)
    elif kind == "bench":
        box("seat", (x, y, 0.5), (1.8, 0.5, 0.08), wood, outline=o)
        box("back", (x, y + 0.25, 0.85), (1.8, 0.06, 0.4), wood, outline=o)
        for dx in (-0.8, 0.8):
            box("leg", (x + dx, y, 0.25), (0.08, 0.45, 0.5), darkm)
    elif kind == "lamp_post":
        cyl("post", (x, y, 1.6), 0.06, 3.2, darkm, outline=o)
        sphere("bulb", (x, y, 3.3), (0.22,) * 3, material("lampglow", hex_rgba("#FFE8A3"), emission=4.0))
    elif kind == "building":
        hgt = rng.uniform(5, 14)
        col = material("bld", hex_rgba(rng.choice(["#E57373", "#64B5F6", "#FFD54F", "#A1887F", "#90A4AE", "#BA68C8"])), 0.7)
        box("building", (x, y + 3, hgt / 2), (rng.uniform(3, 5), 3, hgt), col, outline=0.03)
        win = material("win", hex_rgba("#FFF3B0"), emission=1.5)
        for wz in range(1, int(hgt) - 1, 2):
            for wx in (-1, 0, 1):
                box("win", (x + wx * 1.0, y + 1.45, wz + 0.8), (0.5, 0.05, 0.7), win)
    elif kind == "car":
        col = material("car", hex_rgba(rng.choice(["#E53935", "#1E88E5", "#FDD835", "#43A047"])), 0.3)
        box("car", (x, y, 0.55), (2.4, 1.1, 0.6), col, bevel=0.15, outline=o)
        box("cab", (x - 0.1, y, 1.05), (1.3, 1.0, 0.5), col, bevel=0.15, outline=o)
        for dx in (-0.8, 0.8):
            for dy in (-0.55, 0.55):
                cyl("wheel", (x + dx, y + dy, 0.3), 0.3, 0.2, darkm, rot=(math.pi / 2, 0, 0))
    elif kind == "couch":
        col = material("couch", accent, 0.8)
        box("couch", (x, y, 0.4), (2.6, 1.0, 0.5), col, bevel=0.12, outline=o)
        box("back", (x, y + 0.4, 0.9), (2.6, 0.3, 0.8), col, bevel=0.12, outline=o)
        for dx in (-1.25, 1.25):
            box("arm", (x + dx, y, 0.7), (0.3, 1.0, 0.6), col, bevel=0.1, outline=o)
    elif kind in ("table", "desk"):
        box("top", (x, y, 0.9), (2.0 if kind == "desk" else 1.4, 0.9, 0.08), wood, outline=o)
        for dx in (-0.6, 0.6):
            box("leg", (x + dx, y, 0.45), (0.08, 0.7, 0.9), wood)
    elif kind == "computer":
        box("monitor", (x, y, 1.45), (0.9, 0.06, 0.6), darkm, bevel=0.02, outline=o)
        box("screen", (x, y - 0.04, 1.45), (0.8, 0.02, 0.5), material("screen", hex_rgba("#4FC3F7"), emission=2.0))
        box("deskc", (x, y, 0.9), (1.4, 0.8, 0.08), wood, outline=o)
        box("stand", (x, y, 1.1), (0.1, 0.1, 0.35), darkm)
    elif kind == "lamp":
        cyl("lampbase", (x, y, 0.8), 0.04, 1.6, darkm)
        cyl("shade", (x, y, 1.7), 0.35, 0.45, material("shade", hex_rgba("#FFE0B2"), emission=1.5), r2=0.2)
    elif kind == "cactus":
        cmat = material("cactus", hex_rgba("#43A047"), 0.7)
        cyl("cactus", (x, y, 1.2 * s), 0.25, 2.4 * s, cmat, outline=o)
        sphere("ctop", (x, y, 2.4 * s), (0.25, 0.25, 0.2), cmat)
        cyl("carm", (x + 0.45, y, 1.4 * s), 0.14, 0.8, cmat, outline=o)
    elif kind == "palm_tree":
        for i in range(6):
            sphere("trunkseg", (x + i * 0.08, y, 0.4 + i * 0.6), (0.2, 0.2, 0.32), wood, segs=12)
        for i in range(6):
            a = i / 6 * math.tau
            sphere("frond", (x + 0.5 + math.cos(a) * 0.8, y + math.sin(a) * 0.8, 3.7), (1.0, 0.3, 0.08), leaf, segs=12,
                   outline=o).rotation_euler = (0, 0, a)
    elif kind == "planet":
        sphere("planet", (x + 6, y + 18, 9), (4, 4, 4), material("planet", accent, 0.5), outline=0.05)
        torus("ring", (x + 6, y + 18, 9), 6, 0.25, material("ringm", hex_rgba("#FFD180"), 0.4), rot=(1.2, 0.2, 0))
    elif kind == "rocket":
        red = material("rocketred", hex_rgba("#E53935"), 0.4)
        cyl("rocket", (x, y, 2), 0.6, 3.2, material("rocketw", hex_rgba("#ECEFF1"), 0.3), outline=0.025)
        cyl("nose", (x, y, 4.1), 0.6, 1.0, red, r2=0.0, outline=0.025)
        for i in range(3):
            a = i / 3 * math.tau
            box("fin", (x + math.cos(a) * 0.65, y + math.sin(a) * 0.65, 0.6), (0.1, 0.6, 0.9), red, rot=(0, 0, a))
    elif kind == "spotlight":
        light = bpy.data.lights.new("spot", "SPOT")
        light.energy, light.spot_size, light.color = 2500, 0.6, (1, 0.95, 0.8)
        lo = bpy.data.objects.new("spot", light)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (x * 0.4, -2, 9)
        lo.rotation_euler = (0.25, 0, 0)
    elif kind == "box":
        box("crate", (x, y, 0.45), (0.9, 0.9, 0.9), material("crate", hex_rgba("#C49A6C"), 0.8), bevel=0.04, outline=o)
    elif kind == "pizza":
        cyl("pizza", (x, y, 0.95), 0.4, 0.04, material("pizza", hex_rgba("#FFB74D"), 0.6))
        box("pt", (x, y, 0.9), (1.2, 0.9, 0.08), wood)
    elif kind == "trophy":
        gold = material("gold", hex_rgba("#FFC93C"), 0.25, metallic=0.8)
        cyl("cup", (x, y, 1.6), 0.35, 0.6, gold, r2=0.15, outline=o)
        box("base", (x, y, 0.65), (0.5, 0.5, 1.3), darkm)
    elif kind == "sign":
        cyl("signpost", (x, y, 1.0), 0.05, 2.0, darkm)
        box("board", (x, y, 2.1), (1.6, 0.08, 0.8), material("signm", accent, 0.5), outline=o)
    elif kind == "tv":
        box("tv", (x, y, 1.3), (1.8, 0.12, 1.0), darkm, bevel=0.03, outline=o)
        box("tvscreen", (x, y - 0.07, 1.3), (1.65, 0.02, 0.85), material("tvs", hex_rgba("#81D4FA"), emission=1.8))
        box("stand", (x, y, 0.4), (1.4, 0.5, 0.8), wood)
    elif kind == "bookshelf":
        box("shelf", (x, y, 1.2), (1.6, 0.4, 2.4), wood, outline=o)
        for row in range(4):
            for i in range(6):
                col = material("book", hex_rgba(rng.choice(["#E57373", "#64B5F6", "#FFD54F", "#81C784", "#BA68C8"])), 0.7)
                box("book", (x - 0.6 + i * 0.24, y - 0.1, 0.4 + row * 0.55), (0.16, 0.3, 0.4), col)
    elif kind == "fridge":
        box("fridge", (x, y, 1.1), (1.0, 0.8, 2.2), material("fridgem", hex_rgba("#ECEFF1"), 0.3), bevel=0.06, outline=o)
    elif kind == "chalkboard":
        box("chalk", (x, y + 0.5, 2.0), (4, 0.08, 1.8), material("chalkm", hex_rgba("#2E5E3E"), 0.9), outline=0.025)
    elif kind == "tower":
        stone = material("stone", hex_rgba("#B0A89A"), 0.9)
        cyl("tower", (x, y + 4, 3.5), 1.4, 7, stone, outline=0.03)
        cyl("roof", (x, y + 4, 7.8), 1.7, 1.8, material("roofm", accent, 0.6), r2=0.0, outline=0.03)
    elif kind == "flag":
        cyl("pole", (x, y, 2), 0.04, 4, darkm)
        box("flag", (x + 0.5, y, 3.6), (1.0, 0.03, 0.6), material("flagm", accent, 0.6))


def build_lights(tod, loc):
    sun_data = bpy.data.lights.new("sun", "SUN")
    sun_data.angle = 0.2
    sun = bpy.data.objects.new("sun", sun_data)
    bpy.context.scene.collection.objects.link(sun)
    settings = {
        "morning": ((1.0, 0.92, 0.82), 3.5, (0.9, 0, -0.7)),
        "day": ((1.0, 0.98, 0.95), 4.0, (0.7, 0, -0.5)),
        "sunset": ((1.0, 0.62, 0.38), 3.0, (1.3, 0, -1.1)),
        "night": ((0.55, 0.65, 1.0), 1.4, (0.8, 0, 0.6)),
    }[tod]
    sun_data.color, sun_data.energy = settings[0], settings[1]
    sun.rotation_euler = settings[2]
    if loc in INTERIORS:
        sun_data.energy *= 0.6
    fill_data = bpy.data.lights.new("fill", "AREA")
    fill_data.energy, fill_data.size = 400 if tod != "night" else 220, 8
    fill = bpy.data.objects.new("fill", fill_data)
    bpy.context.scene.collection.objects.link(fill)
    fill.location = (-3, -8, 5)
    fill.rotation_euler = (math.radians(60), 0, math.radians(-20))
    rim_data = bpy.data.lights.new("rim", "AREA")
    rim_data.energy, rim_data.size, rim_data.color = 500, 6, (1.0, 0.95, 1.0)
    rim = bpy.data.objects.new("rim", rim_data)
    bpy.context.scene.collection.objects.link(rim)
    rim.location = (4, 6, 5)
    rim.rotation_euler = (math.radians(-60), 0, math.radians(150))


# ---------------------------------------------------------------- animation

def bake(id_data, path, index, values, start_frame=1):
    """Write one value per frame into an F-curve (fast, works on Blender 4.x and 5.x).

    index=None means a scalar property."""
    if index is None:
        id_data.keyframe_insert(path, frame=start_frame)
        index = 0
    else:
        id_data.keyframe_insert(path, index=index, frame=start_frame)
    ad = id_data.animation_data
    act = ad.action
    fc = None
    if hasattr(act, "fcurves") and len(getattr(act, "fcurves", [])):
        fc = act.fcurves.find(path, index=index)
    if fc is None:
        from bpy_extras import anim_utils

        cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        fc = cb.fcurves.find(path, index=index)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(values))
    co = []
    for i, v in enumerate(values):
        co += [start_frame + i, v]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * len(values))  # LINEAR
    fc.update()


def smooth(vals, alpha):
    out, prev = [], vals[0] if vals else 0
    for v in vals:
        prev = prev + (v - prev) * alpha
        out.append(prev)
    return out


EMO_BROWS = {  # (inner tilt, raise)
    "neutral": (0.0, 0.0), "happy": (-0.1, 0.03), "excited": (-0.15, 0.06), "sad": (-0.45, 0.02),
    "angry": (0.5, -0.04), "surprised": (0.0, 0.1), "scared": (-0.35, 0.08), "confused": (0.3, 0.02),
    "smug": (0.2, -0.03),
}
EMO_MOUTH_W = {"happy": 1.35, "excited": 1.45, "sad": 0.75, "angry": 1.1, "surprised": 0.7, "scared": 0.8, "smug": 1.2}

POS_X = {"far_left": -3.2, "left": -1.6, "center": 0.0, "right": 1.6, "far_right": 3.2}


def animate(timed, rigs, placements, fps, nframes, rng):
    beats = timed["beats"]
    ids = list(rigs)

    def beat_at(t):
        for b in beats:
            if b["start"] <= t < b["start"] + b["duration"]:
                return b
        return beats[-1] if t >= beats[-1]["start"] else None

    # Entrances/exits
    entrance, exits = {}, {}
    for cid in ids:
        involved = [b for b in beats if b["beat"]["speaker"] == cid or b["beat"].get("reactor") == cid]
        for b in involved:
            act = b["beat"]["action"] if b["beat"]["speaker"] == cid else b["beat"].get("reaction", "idle")
            if act == "walk_in" and cid not in entrance and b is involved[0]:
                entrance[cid] = b["start"]
            if act == "walk_out":
                exits[cid] = b["start"]

    blink = {cid: sorted(rng.uniform(0, nframes / fps) for _ in range(int(nframes / fps / 3) + 1)) for cid in ids}
    tracks = {}
    for cid, r in rigs.items():
        x0 = placements[cid]
        side = -1 if x0 < 0 else 1
        ch = {k: [] for k in ("x", "z", "rz", "rx", "ry", "sx", "sz", "eye", "px", "bt", "bz", "mw", "mo",
                              "la", "ra", "lax", "rax")}
        mood = "neutral"
        for f in range(nframes):
            t = f / fps
            b = beat_at(t)
            x, z, rz, rx, ry, sx, sz = x0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0
            la = ra = lax = rax = 0.0
            mouth = 0.0
            act, local, bdur = "idle", 0.0, 1.0
            speaker = None
            if b:
                bb = b["beat"]
                speaker = bb["speaker"]
                local, bdur = t - b["start"], b["duration"]
                if speaker == cid:
                    act, mood = bb["action"], bb["emotion"]
                    fi = int(local * fps)
                    env = b["mouth"]
                    mouth = env[fi] if 0 <= fi < len(env) else 0.0
                elif bb.get("reactor") == cid:
                    act = bb.get("reaction", "idle")
                    if bb["emotion"] in ("surprised", "scared", "happy", "angry", "confused"):
                        mood = bb["emotion"]
            # idle life
            breathe = math.sin(t * 2.2 + x0) * 0.015
            sz += breathe
            sx -= breathe * 0.5
            ry += math.sin(t * 0.9 + x0 * 2) * 0.03
            if mouth > 0:
                sz += mouth * 0.035
                rx += -0.05
            # facing toward the speaker
            if speaker and speaker != cid and speaker in placements:
                dx = placements[speaker] - x0
                rz = clamp(dx * 0.25, -0.45, 0.45)
            # actions
            u = local
            if act == "jump":
                if u < 0.15:
                    k = u / 0.15
                    sz, sx = 1 - 0.18 * k, 1 + 0.12 * k
                elif u < 0.6:
                    k = (u - 0.15) / 0.45
                    z = math.sin(math.pi * k) * 0.9
                    sz, sx = 1.12, 0.92
                elif u < 0.8:
                    k = (u - 0.6) / 0.2
                    sz, sx = 0.82 + 0.18 * k, 1.12 - 0.12 * k
                ra = la = -2.2 * (math.sin(math.pi * clamp((u - 0.1) / 0.6)))
            elif act == "wave":
                ra = -2.6 * ease(u / 0.25) + math.sin(t * 14) * 0.35 * ease(u / 0.25)
            elif act == "spin":
                rz += math.tau * ease(u / 0.8)
                z = math.sin(math.pi * clamp(u / 0.8)) * 0.25
            elif act == "shake":
                x += math.sin(t * 45) * 0.05 * (1 - clamp(u / bdur))
                sx += 0.03
            elif act == "fall":
                k = ease(u / 0.3) * (1 - ease((u - (bdur - 0.4)) / 0.35))
                rx += 1.35 * k
                z = -0.05 * k
                ra = la = -1.2 * k
            elif act == "dance":
                ry += math.sin(t * 9) * 0.25
                z = abs(math.sin(t * 9)) * 0.12
                ra = -2.4 + math.sin(t * 9) * 0.5
                la = -2.4 - math.sin(t * 9) * 0.5
            elif act == "point":
                k = ease(u / 0.25)
                if side > 0:
                    la, lax = -1.5 * k, -0.6 * k
                else:
                    ra, rax = -1.5 * k, -0.6 * k
            elif act == "nod":
                rx += math.sin(clamp(u / 0.9) * math.pi * 3) * 0.18
            elif act == "facepalm":
                k = ease(u / 0.3)
                ra, rax = -2.0 * k, -1.2 * k
                rx += 0.25 * k
            elif act in ("talk", "idle") and mouth > 0.3:
                ra = -0.4 * mouth * (1 if mood in ("excited", "angry", "happy") else 0.5)
            # entrances / exits
            if cid in entrance:
                te = entrance[cid]
                k = ease((t - te) / 1.0)
                off = x0 + side * 9
                x = off + (x - off) * k if t < te + 1.0 else x
                if te <= t < te + 1.0:
                    z += abs(math.sin(t * 14)) * 0.12
                    rz = -side * 1.2 * (1 - k)
            if cid in exits and t >= exits[cid]:
                k = ease((t - exits[cid]) / 1.0)
                x = x + side * 9 * k
                if k < 1:
                    z += abs(math.sin(t * 14)) * 0.12
                    rz = side * 1.2 * min(1.0, k * 4)
            # emotion
            tilt, raise_ = EMO_BROWS.get(mood, (0, 0))
            eye = 1.0
            if mood in ("surprised", "scared"):
                eye = 1.2
            elif mood == "smug":
                eye = 0.6
            elif mood == "angry":
                eye = 0.85
            for bt in blink[cid]:
                if 0 <= t - bt < 0.12:
                    eye = 0.1
            mw = EMO_MOUTH_W.get(mood, 1.0)
            mo = max(mouth, 0.45 if mood == "surprised" and speaker == cid else 0.0)
            look = 0.0
            if speaker and speaker != cid and speaker in placements:
                look = clamp((placements[speaker] - x0) * 0.02, -0.03, 0.03)
            for k_, v in (("x", x), ("z", z), ("rz", rz), ("rx", rx), ("ry", ry), ("sx", sx), ("sz", sz), ("eye", eye),
                          ("px", look), ("bt", tilt), ("bz", raise_), ("mw", mw), ("mo", mo), ("la", la), ("ra", ra),
                          ("lax", lax), ("rax", rax)):
                ch[k_].append(v)
        for key, a in (("rz", 0.25), ("eye", 0.8), ("px", 0.2), ("bt", 0.25), ("bz", 0.25), ("mw", 0.3),
                       ("la", 0.45), ("ra", 0.45), ("lax", 0.45), ("rax", 0.45)):
            ch[key] = smooth(ch[key], a)
        tracks[cid] = ch
        bake(r.shadow, "location", 0, ch["x"])
        sh_scale = [max(0.35, 1 - zz * 0.6) for zz in ch["z"]]
        bake(r.shadow, "scale", 0, [0.55 * v for v in sh_scale])
        bake(r.shadow, "scale", 1, [0.4 * v for v in sh_scale])
        bake(r.root, "location", 0, ch["x"])
        bake(r.root, "location", 2, ch["z"])
        bake(r.root, "rotation_euler", 2, ch["rz"])
        bake(r.body, "rotation_euler", 0, ch["rx"])
        bake(r.body, "rotation_euler", 1, ch["ry"])
        bake(r.body, "scale", 0, ch["sx"])
        bake(r.body, "scale", 1, ch["sx"])
        bake(r.body, "scale", 2, ch["sz"])
        bake(r.eyes, "scale", 2, ch["eye"])
        for i, p in enumerate(r.pupils):
            bake(p, "location", 0, [r.pupil_base[i].x + v for v in ch["px"]])
        for i, br in enumerate(r.brows):
            sgn = 1 if i == 0 else -1
            bake(br, "rotation_euler", 1, [sgn * v for v in ch["bt"]])
            bake(br, "location", 2, [r.brow_base_z + v for v in ch["bz"]])
        bake(r.mouth, "scale", 0, [0.1 * w * (1 - 0.3 * o) for w, o in zip(ch["mw"], ch["mo"])])
        bake(r.mouth, "scale", 2, [0.018 + 0.085 * o for o in ch["mo"]])
        bake(r.arms[0], "rotation_euler", 1, [-v for v in ch["la"]])
        bake(r.arms[1], "rotation_euler", 1, ch["ra"])
        bake(r.arms[0], "rotation_euler", 0, ch["lax"])
        bake(r.arms[1], "rotation_euler", 0, ch["rax"])
    return tracks


def camera_track(timed, rigs, placements, tracks, fps, nframes, aspect):
    beats = timed["beats"]
    vertical = aspect < 1
    xs = list(placements.values()) or [0.0]
    cx, spread = (min(xs) + max(xs)) / 2, max(xs) - min(xs)
    avg_h = sum(r.h for r in rigs.values()) / max(len(rigs), 1) if rigs else 1.2
    locs, rots, focus, lens = [], [], [], []
    prev_euler = None
    prev_target = Vector((cx, 0, avg_h * 0.6))

    def target_of(cid):
        if cid in rigs:
            return Vector((placements[cid], 0, rigs[cid].face_z - 0.05))
        return Vector((cx, 0, avg_h * 0.6))

    for f in range(nframes):
        t = f / fps
        b = None
        for bb in beats:
            if bb["start"] <= t < bb["start"] + bb["duration"]:
                b = bb
        if b is None:
            b = beats[0] if t < beats[0]["start"] else beats[-1]
        beat = b["beat"]
        u = clamp((t - b["start"]) / max(b["duration"], 0.01))
        shot = beat["shot"]
        speaker = beat["speaker"]
        if speaker not in rigs and shot not in ("wide", "high_angle"):
            shot = "wide" if shot != "dolly_in" else "dolly_in"
        tgt = target_of(speaker)
        if speaker in tracks:
            tgt.x = tracks[speaker]["x"][f]
        fl = 40
        if shot == "wide" or speaker not in rigs and shot != "dolly_in":
            dist = max(5.0, spread * 1.2 + 3.8) * (1.3 if vertical else 1.0)
            tgt = Vector((cx, 0, avg_h * 0.6))
            cam = tgt + Vector((0, -dist, 0.7))
            fl = 35
        elif shot == "medium":
            cam = tgt + Vector((0.4, -3.6 * (1.25 if vertical else 1), 0.35))
        elif shot == "closeup":
            cam = tgt + Vector((0.15, -2.0, 0.12))
            fl = 50
        elif shot == "two_shot":
            other = beat.get("reactor") or next((c for c in rigs if c != speaker), speaker)
            ot = target_of(other)
            mid = (tgt + ot) / 2
            d = max(4.0, abs(tgt.x - ot.x) * 1.4 + 2.5) * (1.6 if vertical else 1)
            tgt = mid
            cam = mid + Vector((0, -d, 0.5))
            fl = 38
        elif shot == "dolly_in":
            k = ease(u)
            d = 5.0 + (2.0 - 5.0) * k
            cam = tgt + Vector((0, -d, 0.3 + 0.3 * (1 - k)))
        elif shot == "orbit":
            a = math.radians(-28 + 56 * u)
            cam = tgt + Vector((math.sin(a) * 3.8, -math.cos(a) * 3.8, 0.4))
        elif shot == "low_angle":
            cam = tgt + Vector((0.3, -2.8, -tgt.z + 0.25))
            fl = 30
        elif shot == "high_angle":
            cam = tgt + Vector((0, -4.0, 3.2))
            fl = 32
        elif shot == "whip_pan":
            k = ease(clamp(u * b["duration"] / 0.3))
            tgt = prev_target.lerp(tgt, k)
            cam = tgt + Vector((0.3, -3.4, 0.35))
        else:
            cam = tgt + Vector((0, -3.6, 0.4))
        if shot != "whip_pan":
            prev_target = tgt.copy()
        # gentle handheld drift
        cam = cam + Vector((math.sin(t * 0.7) * 0.03, 0, math.sin(t * 1.1) * 0.02))
        direction = tgt - cam
        e = direction.to_track_quat("-Z", "Y").to_euler()
        if prev_euler is not None:
            e.make_compatible(prev_euler)
        prev_euler = e
        locs.append(cam)
        rots.append(e)
        focus.append(direction.length)
        lens.append(fl)
    return locs, rots, focus, lens


def setup_render(job, nframes):
    sc = bpy.context.scene
    sc.render.fps = job["fps"]
    sc.frame_start, sc.frame_end = 1, nframes
    sc.render.resolution_x, sc.render.resolution_y = job["width"], job["height"]
    sc.render.resolution_percentage = 100
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = engine
            break
        except TypeError:
            continue
    ee = sc.eevee
    for attr, val in (("taa_render_samples", job["samples"]), ("use_gtao", True), ("gtao_distance", 1.0),
                      ("use_bloom", True), ("bloom_intensity", 0.03), ("use_soft_shadows", True),
                      ("shadow_cube_size", "1024"), ("shadow_cascade_size", "2048"), ("use_shadows", True)):
        try:
            setattr(ee, attr, val)
        except (AttributeError, TypeError):
            pass
    try:
        sc.view_settings.view_transform = "Standard" if STYLE == "toon" else "AgX"
    except TypeError:
        sc.view_settings.view_transform = "Filmic"
    sc.view_settings.look = "None"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.filepath = job["out_dir"].rstrip("/") + "/frame_"


def main():
    global STYLE
    job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
    STYLE = job.get("style", "toon")
    rng = random.Random(job.get("seed", 1))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fps = job["fps"]
    scene = job["scene"]
    nframes = max(2, int(math.ceil((scene["duration"] + job["tail"]) * fps)))
    aspect = job["width"] / job["height"]
    spread = 0.62 if aspect < 1 else 1.0

    build_world(scene["scene"], job["palette"], rng)
    build_lights(scene["scene"]["time_of_day"], scene["scene"]["location"])
    chars = {c["id"]: c for c in job["characters"]}
    rigs, placements = {}, {}
    for p in scene["scene"]["characters"]:
        c = chars.get(p["character_id"])
        if not c or c["id"] in rigs:
            continue
        x = POS_X[p["position"]] * spread
        rigs[c["id"]] = build_character(c, x)
        placements[c["id"]] = x
    # beat timing uses keys "beat", "start", "duration", "mouth"
    tracks = animate(scene, rigs, placements, fps, nframes, rng) if rigs else {}

    cam_data = bpy.data.cameras.new("cam")
    cam_data.sensor_width = 36
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 3.2
    cam = bpy.data.objects.new("cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    locs, rots, focus, lens = camera_track(scene, rigs, placements, tracks, fps, nframes, aspect)
    for i in range(3):
        bake(cam, "location", i, [v[i] for v in locs])
        bake(cam, "rotation_euler", i, [v[i] for v in rots])
    bake(cam_data, "dof.focus_distance", None, focus)
    bake(cam_data, "lens", None, lens)

    setup_render(job, nframes)
    if job.get("still_frame") is not None:
        sc = bpy.context.scene
        sc.frame_set(min(nframes, max(1, int(job["still_frame"]))))
        sc.render.filepath = job["still_path"]
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)
    if job.get("save_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=job["save_blend"])


if __name__ == "__main__":
    main()
