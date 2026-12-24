"""Ten MKOS wallpapers, modelled and lit in Blender. No image is drawn by hand or taken from anywhere.

    blender -b -P tools/blender-wallpapers.py -- OUTDIR [--size 3840x2160] [--samples 160] [scene …]

Every scene is built from numbers here, so they can be rendered again at any size.
"""
import math
import pathlib
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]


def opt(name, default):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return default


W, H = map(int, opt("--size", "3840x2160").split("x"))
SAMPLES = int(opt("--samples", "160"))
OUT = pathlib.Path(argv.pop(0))
rng = np.random.default_rng(277)


# ── the mark, as distances ───────────────────────────────────────────────────
def mark_lines():
    """The MK mark (assets/mkos.svg, a 64-unit box) as line segments, y up, centred, 1 unit = the box."""
    x1, y1, x2, y2, r = 46, 14, 50, 44, 20
    mx, my, dx, dy = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1
    q = math.hypot(dx, dy)
    h = math.sqrt(max(r * r - (q / 2) ** 2, 0))
    cx, cy = mx - h * dy / q, my + h * dx / q
    a0, a1 = math.atan2(y1 - cy, x1 - cx), math.atan2(y2 - cy, x2 - cx)
    if a1 > a0:
        a1 -= 2 * math.pi
    t = np.linspace(a0, a1, 90)
    arc = np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)
    strokes = [arc, np.array([[15, 42], [15, 22], [24, 32], [33, 22], [33, 42]], float), np.array([[45, 22], [33, 33], [45, 44]], float)]
    return [np.stack([(s[:, 0] - 32) / 64, (32 - s[:, 1]) / 64], 1) for s in strokes]


def mark_dist(x, y):
    d = np.full(np.broadcast(x, y).shape, 9.0)
    for s in mark_lines():
        for a, b in zip(s[:-1], s[1:]):
            ab = b - a
            t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / (ab @ ab), 0, 1)
            d = np.minimum(d, np.hypot(x - a[0] - t * ab[0], y - a[1] - t * ab[1]))
    return d


def noise(x, y, seed=0, octaves=4, gain=.5):
    """Smooth value noise, any shape."""
    out, amp, tot = 0, 1, 0
    r = np.random.default_rng(seed)
    for _ in range(octaves):
        g = r.random((64, 64))
        fx, fy = np.floor(x), np.floor(y)
        u, v = x - fx, y - fy
        u, v = u * u * u * (u * (u * 6 - 15) + 10), v * v * v * (v * (v * 6 - 15) + 10)
        i, j = fx.astype(int) % 64, fy.astype(int) % 64
        i1, j1 = (i + 1) % 64, (j + 1) % 64
        out = out + amp * ((g[j, i] * (1 - u) + g[j, i1] * u) * (1 - v) + (g[j1, i] * (1 - u) + g[j1, i1] * u) * v)
        tot += amp
        amp *= gain
        x, y = x * 2.03 + 11.7, y * 2.03 + 5.3
    return out / tot


smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


# ── Blender helpers ──────────────────────────────────────────────────────────
def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def reset(bg="#101216", strength=1.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            p.compute_device_type = kind
            p.get_devices()
            for d in p.devices:
                d.use = d.type == kind
            s.cycles.device = "GPU"
            break
        except TypeError:
            continue
    s.cycles.samples, s.cycles.use_denoising, s.cycles.max_bounces = SAMPLES, True, 10
    s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.render.resolution_x, s.render.resolution_y = W, H
    s.view_settings.view_transform, s.view_settings.look = "AgX", "AgX - Medium High Contrast"
    s.render.image_settings.file_format, s.render.image_settings.quality = "JPEG", 93
    w = bpy.data.worlds.new("w")
    s.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*lin(bg), 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = strength
    return s


def camera(at, to, lens=50, ortho=None, fstop=None, focus=None):
    c = bpy.data.cameras.new("c")
    o = bpy.data.objects.new("c", c)
    bpy.context.collection.objects.link(o)
    o.location = at
    from mathutils import Vector
    o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    c.lens, c.clip_end = lens, 500
    if ortho:
        c.type, c.ortho_scale = "ORTHO", ortho
    if fstop:
        c.dof.use_dof, c.dof.aperture_fstop = True, fstop
        c.dof.focus_distance = focus or (Vector(to) - Vector(at)).length
    bpy.context.scene.camera = o


def area(at, to, size, power, col="#ffffff", size_y=None):
    from mathutils import Vector
    l = bpy.data.lights.new("a", "AREA")
    l.shape, l.size, l.size_y, l.energy, l.color = "RECTANGLE", size, size_y or size, power, lin(col)
    o = bpy.data.objects.new("a", l)
    o.location = at
    o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(o)


def sun(elev, azim, power, col="#ffffff", angle=2):
    l = bpy.data.lights.new("s", "SUN")
    l.energy, l.color, l.angle = power, lin(col), math.radians(angle)
    o = bpy.data.objects.new("s", l)
    o.rotation_euler = (math.radians(90 - elev), 0, math.radians(azim))
    bpy.context.collection.objects.link(o)


def mat(name, col="#888888", rough=.5, ramp=None, **kw):
    """ramp: [(pos, hex)…] read from the mesh attribute "t" (0…1)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*lin(col), 1), rough
    for k, v in kw.items():
        b.inputs[k.replace("_", " ")].default_value = v
    if ramp:
        a = n.new("ShaderNodeAttribute")
        a.attribute_name = "t"
        r = n.new("ShaderNodeValToRGB")
        e = r.color_ramp.elements
        while len(e) < len(ramp):
            e.new(.5)
        for x, (pos, c) in zip(e, ramp):
            x.position, x.color = pos, (*lin(c), 1)
        l.new(a.outputs["Fac"], r.inputs[0])
        l.new(r.outputs[0], b.inputs["Base Color"])
        m["ramp"] = r.name
    return m


def mesh(name, verts, faces, material, t=None, smooth_=True):
    me = bpy.data.meshes.new(name)
    faces = np.asarray(faces, np.int32)
    k = faces.shape[1]
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", np.asarray(verts, np.float32).ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, k, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(faces), smooth_))
    me.update(calc_edges=True)
    if t is not None:
        me.attributes.new("t", "FLOAT", "POINT").data.foreach_set("value", np.asarray(t, np.float32).ravel())
    me.materials.append(material)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def field(name, z, sx, sy, material, t=None, smooth_=True):
    """A height map as a sheet sx × sy, centred."""
    ny, nx = z.shape
    x, y = np.meshgrid(np.linspace(-sx / 2, sx / 2, nx), np.linspace(-sy / 2, sy / 2, ny))
    i = np.arange(nx * ny).reshape(ny, nx)
    f = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    return mesh(name, np.stack([x, y, z], -1).reshape(-1, 3), f, material, t, smooth_)


def many(name, base_v, base_f, at, scale, material, t, smooth_=False):
    """The same small shape many times in one mesh. at (n,3), scale (n,3), t (n,)."""
    n, k = len(at), len(base_v)
    v = (base_v[None] * scale[:, None] + at[:, None]).reshape(-1, 3)
    f = (base_f[None] + (np.arange(n) * k)[:, None, None]).reshape(-1, base_f.shape[1])
    return mesh(name, v, f, material, np.repeat(t, k), smooth_)


def shape(kind, **kw):
    """A primitive with softened edges as (vertices, quads or triangles)."""
    import bmesh
    b = bmesh.new()
    if kind == "box":
        bmesh.ops.create_cube(b, size=1)
        bmesh.ops.bevel(b, geom=b.edges[:], offset=kw.get("r", .06), segments=kw.get("seg", 3), affect="EDGES", profile=.5)
    elif kind == "rod":
        bmesh.ops.create_cone(b, cap_ends=True, segments=kw.get("n", 20), radius1=.5, radius2=.5, depth=1)
        top = [e for e in b.edges if all(v.co.z > .4 for v in e.verts)]
        bmesh.ops.bevel(b, geom=top, offset=.07, segments=2, affect="EDGES")
    else:
        bmesh.ops.create_icosphere(b, subdivisions=kw.get("sub", 3), radius=.5)
    bmesh.ops.triangulate(b, faces=b.faces[:])
    b.verts.ensure_lookup_table()
    v = np.array([x.co[:] for x in b.verts])
    f = np.array([[x.index for x in p.verts] for p in b.faces])
    b.free()
    return v, f


def mark_curve(depth=.1, width=.05, material=None, scale=1):
    """The mark as solid round strokes standing in the x-z plane."""
    c = bpy.data.curves.new("mark", "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", width, 10, True
    for s in mark_lines():
        p = c.splines.new("POLY")
        p.points.add(len(s) - 1)
        for q, (x, y) in zip(p.points, s):
            q.co = (x * scale, 0, y * scale, 1)
    o = bpy.data.objects.new("mark", c)
    if material:
        c.materials.append(material)
    bpy.context.collection.objects.link(o)
    return o


ASPECT = W / H


# ── the ten scenes ───────────────────────────────────────────────────────────
def terraces():
    """Cut paper, sheet over sheet, stepping down into the mark."""
    reset("#3a2440", .55)
    ny, nx = 1000, 1800
    x, y = np.meshgrid(np.linspace(-1.78, 1.78, nx), np.linspace(-1, 1, ny))
    d = mark_dist(x / 1.15, y / 1.15) * 1.15
    n = noise(x * 1.25 + 3, y * 1.25 + 7, 5, 3)
    h = np.clip(d * .95 + (n - .5) * 1.15 * smooth(.02, .7, d), -.05, 1.3)
    k = 15
    s = h * k
    f = np.floor(s)
    z = (f + smooth(.90, 1, s - f)) / k
    m = mat("paper", rough=.85, ramp=[(0, "#ff8a5e"), (.07, "#5a2a66"), (.26, "#7a2f63"), (.46, "#c04a5c"), (.68, "#f08258"), (1, "#ffd7ac")])
    field("sheet", z * .62, 3.56 * 1.12, 2 * 1.12, m, np.clip(z / 1.05, 0, 1))
    area((-3, 2.6, 2.3), (0, 0, 0), 1.0, 190, "#ffe2c4")
    area((3, -2, 3.2), (0, 0, 0), 3, 60, "#a48fff")
    area((0, 0, 5), (0, 0, 0), 2, 40, "#ffd9c0")
    camera((0, -.5, 6), (0, 0, .2), ortho=3.45)


def dunes():
    """Wind-combed sand just after the sun has gone."""
    s = reset("#2b3358", .8)
    ny, nx = 1700, 2000
    x, y = np.meshgrid(np.linspace(-26, 26, nx), np.linspace(-2, 58, ny))
    w = noise(x * .10 + 2, y * .07 + 1, 3, 2) * 5
    u = y * .20 + w * .75 + x * .06
    ph = u - np.floor(u)
    ridge = np.where(ph < .74, .5 - .5 * np.cos(np.pi * np.clip(ph / .74, 0, 1)), .5 + .5 * np.cos(np.pi * np.clip((ph - .74) / .26, 0, 1)))
    amp = .35 + 1.5 * noise(x * .09 + 9, y * .07, 8, 2)
    z = ridge * amp + .006 * np.sin((y * 1.0 + x * .45 + w * 2) * 34) * smooth(.05, .4, ph) * (1 - smooth(.6, .74, ph))
    m = mat("sand", rough=.95, ramp=[(0, "#5a2f4d"), (.5, "#c9694f"), (1, "#f5b483")])
    o = field("dunes", z, 52, 60, m, np.clip(ridge, 0, 1))
    o.location.y = 28
    w_ = s.world.node_tree
    g, r, c = w_.nodes.new("ShaderNodeSeparateXYZ"), w_.nodes.new("ShaderNodeValToRGB"), w_.nodes.new("ShaderNodeTexCoord")
    w_.links.new(c.outputs["Generated"], g.inputs[0])
    w_.links.new(g.outputs["Z"], r.inputs[0])
    w_.links.new(r.outputs[0], w_.nodes["Background"].inputs[0])
    e = r.color_ramp.elements
    e.new(.5), e.new(.7)
    for q, (p, h) in zip(e, [(.0, "#ff9a62"), (.10, "#d9667a"), (.26, "#5b4a8f"), (.6, "#161a3a")]):
        q.position, q.color = p, (*lin(h), 1)
    sun(9, 118, 4.2, "#ffad72", 3)
    camera((0, -2.5, 3.3), (0, 12, .9), 38)


def pins():
    """Fourteen thousand pins pushed up by the mark."""
    reset("#0d1626", .9)
    st = .0305
    gx = np.arange(-2.15, 2.15, st)
    gy = np.arange(-1.35, 1.35, st * .866)
    X, Y = np.meshgrid(gx, gy)
    X = X + (np.arange(len(gy))[:, None] % 2) * st / 2
    X, Y = X.ravel(), Y.ravel()
    d = mark_dist(X / 1.45, Y / 1.45) * 1.45
    wave = noise(X * 1.6, Y * 1.6, 12, 2)
    up = np.exp(-(d / .052) ** 2) * .30 + wave * .15
    v, f = shape("rod", n=16)
    at = np.stack([X, Y, up / 2], 1)
    sc = np.stack([np.full_like(X, st * .86), np.full_like(X, st * .86), up + .02], 1)
    m = mat("pins", rough=.32, ramp=[(0, "#0b1f4a"), (.3, "#1c4fb8"), (.6, "#5fa4ff"), (1, "#f2f7ff")], Coat_Weight=.4)
    many("pins", v, f, at, sc, m, np.clip(up / .42, 0, 1), True)
    area((-2.6, 1.6, 1.7), (0, 0, 0), .8, 95, "#eaf2ff")
    area((2.8, -1.8, 1.4), (0, 0, .1), 1.4, 42, "#4f6bff")
    camera((.55, -2.5, 3.0), (0, -.02, .05), 58, fstop=2.2, focus=3.85)


def ribbons():
    """Bands of light bending past each other."""
    reset("#07060f", .35)
    n, k = 11, 520
    cols = ["#2b2bff", "#4b3bff", "#6e46ff", "#9150ff", "#b95cf6", "#e0689f", "#ff7f78", "#ff9c66", "#ffc08a", "#5a7cff", "#36b4ff"]
    for i in range(n):
        s = np.linspace(-1, 1, k)
        a = i / (n - 1)
        x = s * 4.6
        y = 1.5 * np.sin(s * 2.3 + a * 2.3) * (1 - .25 * a) + (a - .5) * 1.7
        z = .9 * np.cos(s * 2.9 + a * 3.1) + a * 1.2 - .5
        tw = s * 2.2 + a * 2.6
        c = np.stack([x, y, z], 1)
        side = np.stack([.12 * np.sin(tw), np.cos(tw), np.sin(tw)], 1)
        q = np.linspace(-.44, .44, 16)
        v = (c[:, None] + side[:, None] * q[None, :, None]).reshape(-1, 3)
        j = np.arange(k * 16).reshape(k, 16)
        f = np.stack([j[:-1, :-1], j[:-1, 1:], j[1:, 1:], j[1:, :-1]], -1).reshape(-1, 4)
        o = mesh("r", v, f, mat("r", cols[i], .22, Coat_Weight=1.0, Coat_Roughness=.08, Transmission_Weight=.25, Emission_Color=(*lin(cols[i]), 1), Emission_Strength=.10))
        o.modifiers.new("s", "SOLIDIFY").thickness = .022
    area((-4, 3, 4), (0, 0, 0), 2.5, 520, "#ffffff")
    area((4, -3, 3), (0, 0, 0), 2, 260, "#ff9a7a")
    area((0, 0, -5), (0, 0, 0), 6, 160, "#4040ff")
    camera((0, -1.4, 7.4), (0, 0, .1), 62, fstop=1.6, focus=7.0)


def silk():
    """One heavy sheet of silk, folded by hand, more or less."""
    reset("#04140f", .5)
    ny, nx = 1300, 2300
    x, y = np.meshgrid(np.linspace(-2.2, 2.2, nx), np.linspace(-1.3, 1.3, ny))
    a, b = noise(x * .45 + 3, y * .45, 71, 2), noise(x * .35 + 9, y * .35 + 4, 72, 2)
    p = x * 1.15 + y * .62 + a * 1.9
    z = .17 * np.sin(p * 3.1 + b * 3) + .075 * np.sin(p * 6.8 + b * 6 + 1) + .022 * np.sin(p * 14 + a * 8)
    m = mat("silk", "#0f6b4f", .34, Sheen_Weight=.6, Sheen_Roughness=.35, Anisotropic=.6, Specular_IOR_Level=.75, ramp=[(0, "#043528"), (.55, "#0f7a58"), (1, "#4fd0a0")])
    field("silk", z, 4.4, 2.6, m, np.clip((z + .3) / .6, 0, 1))
    area((-2.6, 1.8, 1.5), (0, 0, 0), 1.2, 85, "#f4fff4")
    area((2.6, -1.2, 1.1), (0, 0, 0), .7, 32, "#9affd8")
    camera((0, -.9, 4), (0, 0, 0), ortho=3.3)


def glass():
    """Fluted glass in front of a warm evening."""
    reset("#120c1e", .4)
    ny, nx = 90, 160
    X, Y = np.meshgrid(np.linspace(-1, 1, nx), np.linspace(-1, 1, ny))
    m = bpy.data.materials.new("glow")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    at, ra, em, ou = n.new("ShaderNodeAttribute"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    at.attribute_name = "t"
    e = ra.color_ramp.elements
    [e.new(.5) for _ in range(3)]
    for q, (p, h) in zip(e, [(0, "#120a2a"), (.32, "#4a1f86"), (.58, "#e0476b"), (.78, "#ff9152"), (1, "#ffe1b0")]):
        q.position, q.color = p, (*lin(h), 1)
    em.inputs[1].default_value = 1.5
    l.new(at.outputs["Fac"], ra.inputs[0]), l.new(ra.outputs[0], em.inputs[0]), l.new(em.outputs[0], ou.inputs[0])
    t = np.exp(-(((X + .25) / .55) ** 2 + ((Y + .25) / .75) ** 2)) * 1.05 + np.exp(-(((X - .62) / .3) ** 2 + ((Y - .45) / .4) ** 2)) * .5
    back = field("glow", np.zeros((ny, nx)), 12, 7, m, np.clip(t, 0, 1))
    back.rotation_euler, back.location = (math.radians(90), 0, 0), (0, 3.4, 0)
    g = mat("glass", "#ffffff", .10, Transmission_Weight=1.0, IOR=1.46)
    v, f = shape("rod", n=64)
    xs = np.arange(-4.2, 4.2, .42)
    many("flutes", v, f, np.stack([xs, xs * 0, xs * 0], 1), np.tile([.415, .30, 7], (len(xs), 1)), g, xs * 0, True)
    area((-3, -4, 4), (0, 0, 0), 2, 120, "#ffffff")
    camera((0, -7, .1), (0, 0, 0), 50)


def city():
    """A small city of blocks, some still awake."""
    reset("#1a1c3c", .55)
    n = 46
    g = np.arange(n) - n / 2
    X, Y = [q.ravel() * .25 for q in np.meshgrid(g, g)]
    keep = rng.random(len(X)) > .05
    X, Y = X[keep], Y[keep]
    hh = .12 + 1.5 * noise(X * .45 + 5, Y * .45 + 5, 31, 2) ** 2.4 * (0.5 + rng.random(len(X))) * 1.7
    v, f = shape("box", r=.05, seg=2)
    lit = rng.random(len(X)) > .90
    body = mat("block", rough=.55, ramp=[(0, "#232650"), (.5, "#4a4a92"), (1, "#a58fd8")])
    glow = mat("lit", "#ffb36b", .5, Emission_Color=(*lin("#ff9d4d"), 1), Emission_Strength=1.7)
    for q, m in ((~lit, body), (lit, glow)):
        k = q.sum()
        many("b", v, f, np.stack([X[q], Y[q], hh[q] / 2], 1), np.stack([np.full(k, .222), np.full(k, .222), hh[q]], 1), m, np.clip(hh[q] / 1.3, 0, 1), False)
    fl = mat("floor", "#14152e", .4)
    field("floor", np.zeros((2, 2)), 40, 40, fl)
    area((-6, -3, 7), (0, 0, 0), 3, 620, "#b9b4ff")
    area((7, 5, 2.4), (0, 0, .4), 2, 300, "#ff8f6a")
    camera((7, -7, 7.2), (0, 0, .3), ortho=6.6)


def beads():
    """A tide made of beads."""
    reset("#041c26", .8)
    st = .07
    gx, gy = np.arange(-4.4, 4.4, st), np.arange(-2.4, 7.5, st * .866)
    X, Y = np.meshgrid(gx, gy)
    X = (X + (np.arange(len(gy))[:, None] % 2) * st / 2).ravel()
    Y = Y.ravel()
    w = noise(X * .5, Y * .5, 41, 2) * 6
    z = .26 * np.sin(Y * 1.7 + X * .7 + w) + .10 * np.sin(Y * 3.1 - X * 1.4 + w * 1.3)
    v, f = shape("ball", sub=2)
    t = np.clip((z + .36) / .72, 0, 1)
    r = st * (.62 + .36 * t)
    m = mat("bead", rough=.16, ramp=[(0, "#04324a"), (.45, "#0b8a96"), (.75, "#64dcc4"), (1, "#f6fff2")], Coat_Weight=.6)
    many("beads", v, f, np.stack([X, Y, z], 1), np.stack([r, r, r], 1), m, t, True)
    area((-4, 5, 4), (0, 1, 0), 3, 420, "#fff4df")
    area((4, -2, 2.4), (0, 1, 0), 2, 130, "#3ad6ff")
    camera((0, -3.6, 2.35), (0, 1.0, -.12), 46, fstop=1.1, focus=3.9)


def moon():
    """A quiet moon, lit from one side."""
    s = reset("#05070d", .25)
    import bmesh
    b = bmesh.new()
    bmesh.ops.create_icosphere(b, subdivisions=9 if W > 1500 else 8, radius=1)
    me = bpy.data.meshes.new("moon")
    b.to_mesh(me)
    b.free()
    n = len(me.vertices)
    p = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", p)
    p = p.reshape(-1, 3).astype(float)
    r = np.zeros(n)
    g = np.random.default_rng(9)
    for i in range(520):
        c = g.normal(size=3)
        c /= np.linalg.norm(c)
        rad = .018 + .20 * g.random() ** 7 + .03 * g.random()
        d = np.arccos(np.clip(p @ c, -1, 1)) / rad
        r += rad * .16 * np.where(d < 1, d ** 2.6 - 1, np.exp(-((d - 1) / .35) ** 2) * .42 - 0) * (d < 2.4)
    r += (noise(p[:, 0] * 3 + 9, p[:, 1] * 3 + p[:, 2] * 2 + 9, 51, 5) - .5) * .045
    tone = noise(p[:, 0] * 1.4 + 20, p[:, 2] * 1.4 + p[:, 1] + 20, 52, 4)
    me.vertices.foreach_set("co", (p * (1 + r[:, None])).astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(me.polygons), True))
    me.attributes.new("t", "FLOAT", "POINT").data.foreach_set("value", tone.astype(np.float32))
    me.materials.append(mat("moon", rough=.95, ramp=[(.25, "#6f7688"), (.55, "#b6bac4"), (.8, "#e9e6df")]))
    o = bpy.data.objects.new("moon", me)
    bpy.context.collection.objects.link(o)
    o.location = (1.05, 0, -.18)
    st = g.normal(size=(900, 3))
    st = st / np.linalg.norm(st, axis=1)[:, None] * 60
    st[:, 1] = np.abs(st[:, 1])
    v, f = shape("ball", sub=1)
    z = .03 + .09 * g.random(900) ** 5
    many("stars", v, f, st, np.stack([z] * 3, 1), mat("star", "#ffffff", Emission_Color=(1, 1, 1, 1), Emission_Strength=5), z * 0)
    sun(14, -112, 5.5, "#fff1df", .6)
    area((5.5, -1.5, -1.5), (1, 0, 0), 3, 150, "#5a78ff")
    camera((0, -6.2, .1), (0, 0, 0), 60)


def monolith():
    """The mark, waist-deep in still water at first light."""
    s = reset("#0a0f1c", .5)
    k = mark_curve(width=.030, material=mat("stone", "#dfe3ea", .38, Coat_Weight=.5), scale=1.9)
    k.location = (0, 0, .62)
    w = mat("water", "#0a1220", .05, Specular_IOR_Level=.9)
    ny = nx = 900
    x, y = np.meshgrid(np.linspace(-9, 9, nx), np.linspace(-6, 12, ny))
    r = np.hypot(x, y - 3)
    z = .006 * np.sin(np.hypot(x, y * 1.6) * 16) * np.exp(-np.hypot(x, y) * .5) + (noise(x * 2.5, y * 5, 61, 3) - .5) * .018
    f = field("water", z, 18, 18, w)
    f.location = (0, 3, 0)
    m = bpy.data.materials.new("disc")
    m.use_nodes = True
    n = m.node_tree.nodes
    n.clear()
    e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    e.inputs[0].default_value, e.inputs[1].default_value = (*lin("#ff6a3d"), 1), 3.2
    m.node_tree.links.new(e.outputs[0], o.inputs[0])
    bpy.ops.mesh.primitive_circle_add(vertices=160, radius=1.75, fill_type="NGON", location=(0, 9.5, 1.15), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(m)
    area((-3.5, -4, 4.6), (0, 0, .6), 1.6, 330, "#c9d8ff")
    area((0, -6, 5), (0, 0, .8), 2, 120, "#ffffff")
    camera((0, -4.6, .72), (0, 0, .56), 46)


SCENES = {f.__name__: f for f in (terraces, dunes, pins, ribbons, silk, glass, city, beads, moon, monolith)}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in argv or SCENES:
        SCENES[name]()
        bpy.context.scene.render.filepath = str(OUT / f"mk-{name}.jpg")
        bpy.ops.render.render(write_still=True)
        print("DONE", name, flush=True)
