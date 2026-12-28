"""Living MKOS wallpapers, modelled and lit in Blender: the first ten here, more in blender-wallpapers-2.py. No image is drawn by hand or taken from anywhere.

    blender -b -P tools/blender-wallpapers.py -- OUTDIR [--size 2880x1620] [--samples 160] [scene …]
    … --live 300 [--only 0,75]     every frame of a loop, as OUTDIR/<scene>/0000.png … ; carries on where it stopped,
                                   waits while the laptop runs on battery (--battery: don't wait)
    … --model                      the bare model without its light and colours, as OUTDIR/model-<scene>.jpg, and how much is in it

Every scene is built from numbers here, so they can be rendered again at any size. A scene returns a function
of the time in the loop (0…1); the end always meets the beginning. tools/wallpaper-videos.sh makes the videos.
"""
import glob
import math
import pathlib
import sys
import time

import bpy
import mathutils
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]


def opt(name, default):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return default


W, H = map(int, opt("--size", "2880x1620").split("x"))
LIVE = int(opt("--live", "0"))
ONLY = [int(x) for x in opt("--only", "").split(",") if x]
BATTERY = "--battery" in argv and not argv.remove("--battery")
MODEL = "--model" in argv and not argv.remove("--model")
CPU = "--cpu" in argv and not argv.remove("--cpu")                   # leave the graphics card alone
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


TAU = 2 * math.pi


def flow(x, y, now, seed=0, octaves=2, r=.3):
    """Noise that changes with time and comes back to where it began: two sheets sliding in circles."""
    a, b = r * math.cos(TAU * now), r * math.sin(TAU * now)
    return .5 + .72 * (noise(x + a, y + b, seed, octaves) + noise(x - b + 23, y + a + 41, seed + 100, octaves) - 1)


def noise3(p, seed=0, octaves=4, gain=.5):
    """Smooth value noise in space: no streaks on a ball."""
    out, amp, tot = 0, 1, 0
    g = np.random.default_rng(seed).random((48, 48, 48))
    for _ in range(octaves):
        f = np.floor(p)
        u = p - f
        u = u * u * u * (u * (u * 6 - 15) + 10)
        i = f.astype(int)
        v = 0
        for c in range(8):
            o = np.array([c & 1, c >> 1 & 1, c >> 2])
            k = (i + o) % 48
            v = v + g[k[:, 0], k[:, 1], k[:, 2]] * np.prod(np.where(o, u, 1 - u), axis=1)
        out, tot = out + amp * v, tot + amp
        amp *= gain
        p = p * 2.03 + 7.3
    return out / tot


smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


# ── Blender helpers ──────────────────────────────────────────────────────────
def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def reset(bg="#101216", strength=1.0, engine="CYCLES"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind in () if CPU else ("OPTIX", "CUDA"):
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
    s.cycles.denoiser, s.cycles.denoising_use_gpu = "OPENIMAGEDENOISE", not CPU
    s.cycles.adaptive_threshold, s.cycles.seed, s.cycles.use_animated_seed = .015, 7, False      # grain that stands still doesn't flicker
    s.render.use_persistent_data = True
    s.render.engine = engine
    if engine != "CYCLES":
        s.eevee.taa_render_samples = SAMPLES
        s.eevee.use_raytracing = True
        s.eevee.use_shadows = True
    s.render.resolution_x, s.render.resolution_y = W, H
    s.view_settings.view_transform, s.view_settings.look = "AgX", "AgX - Medium High Contrast"
    i = s.render.image_settings
    if LIVE:
        i.file_format, i.compression = "PNG", 15
    else:
        i.file_format, i.quality = "JPEG", 95
    s.render.dither_intensity = 1.0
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


def area(at, to, size, power, col="#ffffff", size_y=None, glossy=True):
    from mathutils import Vector
    l = bpy.data.lights.new("a", "AREA")
    l.shape, l.size, l.size_y, l.energy, l.color = "RECTANGLE", size, size_y or size, power, lin(col)
    o = bpy.data.objects.new("a", l)
    o.visible_glossy = glossy                       # no picture of the lamp in water or glass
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


def reshape(o, co, t=None, e=None):
    """New places (n,3) and tones for a mesh that is there already."""
    me = o.data
    me.vertices.foreach_set("co", np.asarray(co, np.float32).ravel())
    for k, v in (("t", t), ("e", e)):
        if v is not None:
            a = me.attributes.get(k) or me.attributes.new(k, "FLOAT", "POINT")
            a.data.foreach_set("value", np.asarray(v, np.float32).ravel())
    me.update()


def heights(o, z, t=None):
    """New heights for a field()."""
    me = o.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co[2::3] = z.ravel()
    reshape(o, co, t)


def pillars(v, x, y, width, h):
    """Boxes or rods of different heights whose rounded edges stay round: only the top half is lifted."""
    out = np.empty((len(x), len(v), 3))
    out[..., 0] = v[None, :, 0] * width + x[:, None]
    out[..., 1] = v[None, :, 1] * width + y[:, None]
    out[..., 2] = np.where(v[None, :, 2] > 0, h[:, None] + (v[None, :, 2] - .5) * width, -.02)
    return out


def sway(x=0, y=0, z=0):
    """The camera breathes: a small ellipse, back at the start after one loop."""
    o = bpy.context.scene.camera
    at = tuple(o.location)
    def move(now):
        a = TAU * now
        o.location = (at[0] + x * math.sin(a), at[1] + y * math.cos(a), at[2] + z * math.sin(a + 1))
    return move


def glow_from(m, k=1.0):
    """The material shines as strongly as the mesh attribute "e" says."""
    n, l = m.node_tree.nodes, m.node_tree.links
    a, x = n.new("ShaderNodeAttribute"), n.new("ShaderNodeMath")
    a.attribute_name, x.operation = "e", "MULTIPLY"
    x.inputs[1].default_value = k
    l.new(a.outputs["Fac"], x.inputs[0])
    l.new(x.outputs[0], n["Principled BSDF"].inputs["Emission Strength"])
    return m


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


def mark_solid(width, material, scale=1):
    """The mark as solid round strokes standing in the x-z plane. Every straight piece is its own rod and every
    corner a ball, so no corner gets thinner."""
    root = bpy.data.objects.new("mark", None)
    bpy.context.collection.objects.link(root)
    c = bpy.data.curves.new("mark", "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", width, 24, True
    c.materials.append(material)
    balls = []
    for s in mark_lines():
        s = s * scale
        pieces = [s] if len(s) > 20 else [s[k:k + 2] for k in range(len(s) - 1)]
        for q in pieces:
            p = c.splines.new("POLY")
            p.points.add(len(q) - 1)
            for a, (x, y) in zip(p.points, q):
                a.co = (x, 0, y, 1)
            p.use_smooth = True
        balls += [s[0], s[-1]] if len(s) > 20 else list(s)
    o = bpy.data.objects.new("strokes", c)
    v, f = shape("ball", sub=5)
    b = np.array([(x, 0, y) for x, y in balls])
    for part in (o, many("ends", v, f, b, np.full((len(b), 3), width * 2), material, np.zeros(len(b)), True)):
        part.parent = root
    bpy.context.collection.objects.link(o)
    return root


ASPECT = W / H


# ── the ten scenes ───────────────────────────────────────────────────────────
def terraces():
    """Cut paper, sheet over sheet. The sheets wander out from the mark, one step a loop; the mark stays."""
    reset("#3a2440", .55)
    ny, nx = 1500, 2600
    x, y = np.meshgrid(np.linspace(-1.78, 1.78, nx), np.linspace(-1, 1, ny))
    d = mark_dist(x / 1.15, y / 1.15) * 1.15
    n = noise(x * 1.25 + 3, y * 1.25 + 7, 5, 3)
    k = 15
    s = np.clip(d * .95 + (n - .5) * 1.15 * smooth(.02, .7, d), -.05, 1.3) * k
    out = smooth(.047, .054, d)
    m = mat("paper", rough=.85, ramp=[(0, "#ff8a5e"), (.05, "#5a2a66"), (.26, "#7a2f63"), (.46, "#c04a5c"), (.68, "#f08258"), (1, "#ffd7ac")])
    o = field("sheet", s * 0, 3.56 * 1.12, 2 * 1.12, m, s * 0)
    area((-3, 2.6, 2.3), (0, 0, 0), 1.0, 190, "#ffe2c4")
    area((3, -2, 3.2), (0, 0, 0), 3, 60, "#a48fff")
    area((0, 0, 5), (0, 0, 0), 2, 40, "#ffd9c0")
    camera((0, -.5, 6), (0, 0, .2), ortho=3.45)

    def at(now):
        q = s - now
        f = np.floor(q)
        z = (f + smooth(.86, 1, q - f) + now) / k
        heights(o, ((1 - out) * -1.3 / k + out * z) * .62, out * np.clip(z / 1.05 + .06, .06, 1))
    return at


def dunes():
    """Wind-combed sand just after the sun has gone; the ripples keep walking."""
    s = reset("#2b3358", 1.05)
    ny, nx = 2000, 2200
    e = np.linspace(0, 1, ny) ** 1.7 * 60 - 2                      # finer near the eye
    x, y = np.meshgrid(np.linspace(-26, 26, nx), e)
    x = x * (.16 + .84 * np.clip((y + 2) / 30, 0, 1))
    w = noise(x * .10 + 2, y * .07 + 1, 3, 2) * 5
    amp = .35 + 1.5 * noise(x * .09 + 9, y * .07, 8, 2)
    m = mat("sand", rough=.95, ramp=[(0, "#5a2f4d"), (.5, "#c9694f"), (1, "#f5b483")])
    o = field("dunes", x * 0, 52, 60, m, x * 0)
    w_ = s.world.node_tree
    g, r, c = w_.nodes.new("ShaderNodeSeparateXYZ"), w_.nodes.new("ShaderNodeValToRGB"), w_.nodes.new("ShaderNodeTexCoord")
    w_.links.new(c.outputs["Generated"], g.inputs[0])
    w_.links.new(g.outputs["Z"], r.inputs[0])
    w_.links.new(r.outputs[0], w_.nodes["Background"].inputs[0])
    e = r.color_ramp.elements
    e.new(.5), e.new(.7)
    for q, (p, h) in zip(e, [(0, "#ffb27a"), (.05, "#f0767a"), (.13, "#7d55a0"), (.34, "#1b1f49")]):
        q.position, q.color = p, (*lin(h), 1)
    sun(9, 118, 4.2, "#ffad72", 3)
    camera((0, -2.5, 3.3), (0, 12, .9), 38)
    cam = sway(.28, .12, .05)

    def at(now):
        u = y * .20 + w * .75 + x * .06 + .035 * np.sin(TAU * now + x * .12 + y * .2)
        ph = u - np.floor(u)
        ridge = np.where(ph < .74, .5 - .5 * np.cos(np.pi * np.clip(ph / .74, 0, 1)), .5 + .5 * np.cos(np.pi * np.clip((ph - .74) / .26, 0, 1)))
        comb = np.sin((y + x * .45 + w * 2) * 30 - TAU * 2 * now) * smooth(.05, .4, ph) * (1 - smooth(.6, .74, ph)) * np.exp(-(np.clip(y, 0, None) / 13) ** 2)
        z = ridge * amp + .007 * comb
        reshape(o, np.stack([x, y, z], -1), np.clip(ridge, 0, 1))
        cam(now)
    return at


def pins():
    """Fourteen thousand pins; the mark is pushed up, a swell passes underneath."""
    reset("#0d1626", .9)
    st = .0305
    gx = np.arange(-2.15, 2.15, st)
    gy = np.arange(-1.35, 1.5, st * .866)
    X, Y = np.meshgrid(gx, gy)
    X = X + (np.arange(len(gy))[:, None] % 2) * st / 2
    X, Y = X.ravel(), Y.ravel()
    d = mark_dist(X / 1.45, Y / 1.45) * 1.45
    v, f = shape("rod", n=28)
    m = mat("pins", rough=.32, ramp=[(0, "#0b1f4a"), (.3, "#1c4fb8"), (.6, "#5fa4ff"), (1, "#f2f7ff")], Coat_Weight=.4)
    o = many("pins", v, f, np.stack([X, Y, X * 0], 1), np.ones((len(X), 3)), m, X * 0, True)
    area((-2.6, 1.6, 1.7), (0, 0, 0), .8, 95, "#eaf2ff")
    area((2.8, -1.8, 1.4), (0, 0, .1), 1.4, 42, "#4f6bff")
    camera((.55, -2.5, 3.0), (0, -.02, .05), 58, fstop=2.8, focus=3.85)
    cam = sway(.07, .03, .02)

    def at(now):
        swell = flow(X * 1.5, Y * 1.5, now, 12, 2, .42) + .16 * np.sin(X * 2.4 + Y * 1.5 - TAU * now)
        up = np.exp(-(d / .052) ** 2) * .30 + np.clip(swell, 0, 1.2) * .15 + .02
        reshape(o, pillars(v, X, Y, st * .86, up), np.repeat(np.clip((up - .02) / .42, 0, 1), len(v)))
        cam(now)
    return at


def ribbons():
    """Sheets of light, one over the other like petals, breathing."""
    reset("#07060f", .35)
    n, k, c_ = 9, 900, 24
    cols = ["#2b2bff", "#4b3bff", "#6e46ff", "#9150ff", "#b95cf6", "#e0689f", "#ff7f78", "#ff9c66", "#ffc08a"]
    s = np.linspace(-1.9, 1.9, k)
    q = np.linspace(-.44, .44, c_)
    j = np.arange(k * c_).reshape(k, c_)
    f = np.stack([j[:-1, :-1], j[:-1, 1:], j[1:, 1:], j[1:, :-1]], -1).reshape(-1, 4)
    band = []
    for i in range(n):
        o = mesh("r", np.zeros((k * c_, 3)), f, mat("r", cols[i], .22, Coat_Weight=1.0, Coat_Roughness=.08, Emission_Color=(*lin(cols[i]), 1), Emission_Strength=.10))
        o.modifiers.new("s", "SOLIDIFY").thickness = .022
        band.append(o)
    area((-4, 3, 4), (0, 0, 0), 2.5, 520, "#ffffff")
    area((4, -3, 3), (0, 0, 0), 2, 260, "#ff9a7a")
    area((0, 0, -5), (0, 0, 0), 6, 160, "#4040ff")
    camera((0, -1.4, 7.4), (0, 0, .1), 62, fstop=4, focus=7.2)
    bpy.context.scene.camera.rotation_euler.rotate_axis("Z", math.radians(-24))

    def at(now):
        for i, o in enumerate(band):
            a = i / (n - 1)
            y = (a - .5) * 5.0 - .2 + .34 * np.sin(s * 1.9 + a * 1.7 + .5 * math.sin(TAU * now + a * 2.5))
            z = .42 * np.cos(s * 1.5 + a * 2.4 + .6 * math.cos(TAU * now + a * 1.5))
            tw = .62 + .30 * np.sin(s * 1.7 + a * 2.2 + .7 * math.sin(TAU * now + a * 3))
            c = np.stack([s * 4.6, y, z], 1)
            side = np.stack([0 * tw, np.cos(tw), np.sin(tw)], 1) * 1.35
            reshape(o, (c[:, None] + side[:, None] * q[None, :, None]).reshape(-1, 3))
    return at


def silk():
    """One heavy sheet of silk with air moving under it."""
    reset("#04140f", .5)
    ny, nx = 1300, 2300
    x, y = np.meshgrid(np.linspace(-2.2, 2.2, nx), np.linspace(-1.3, 1.3, ny))
    a, b = noise(x * .45 + 3, y * .45, 71, 2), noise(x * .35 + 9, y * .35 + 4, 72, 2)
    p = x * 1.15 + y * .62 + a * 1.9
    m = mat("silk", "#0f6b4f", .27, Sheen_Weight=.6, Sheen_Roughness=.35, Anisotropic=.6, Specular_IOR_Level=.75, ramp=[(0, "#043528"), (.55, "#0f7a58"), (1, "#4fd0a0")])
    o = field("silk", x * 0, 4.4, 2.6, m, x * 0)
    area((-2.6, 1.8, 1.5), (0, 0, 0), 1.2, 85, "#f4fff4")
    area((2.6, -1.2, 1.1), (0, 0, 0), .7, 32, "#9affd8")
    camera((0, -.9, 4), (0, 0, 0), ortho=3.3)

    def at(now):
        T = TAU * now
        z = .17 * np.sin(p * 3.1 + b * 3 - T) + .075 * np.sin(p * 6.8 + b * 6 + 1 - T) + .022 * np.sin(p * 14 + a * 8 - 2 * T) + .0055 * np.sin(p * 31 + b * 17 - 3 * T) * (.5 + .5 * np.sin(p * 3.1 + b * 3 - T))
        z = z + .050 * np.exp(-np.abs(np.sin((p * 3.1 + b * 3 - T) / 2 + .9)) / .13) + .022 * np.exp(-np.abs(np.sin((p * 6.8 + b * 6 - T) / 2)) / .16)
        heights(o, z, np.clip((z + .3) / .6, 0, 1))
    return at


def glass():
    """Fluted glass; behind it a warm evening drifts by."""
    reset("#120c1e", .4)
    ny, nx = 270, 480
    X, Y = np.meshgrid(np.linspace(-1, 1, nx), np.linspace(-1, 1, ny))
    m = bpy.data.materials.new("glow")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    at_, ra, em, ou = n.new("ShaderNodeAttribute"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    at_.attribute_name = "t"
    e = ra.color_ramp.elements
    [e.new(.5) for _ in range(3)]
    for q, (p, h) in zip(e, [(0, "#120a2a"), (.32, "#4a1f86"), (.58, "#e0476b"), (.78, "#ff9152"), (1, "#ffe1b0")]):
        q.position, q.color = p, (*lin(h), 1)
    em.inputs[1].default_value = 1.5
    l.new(at_.outputs["Fac"], ra.inputs[0]), l.new(ra.outputs[0], em.inputs[0]), l.new(em.outputs[0], ou.inputs[0])
    back = field("glow", np.zeros((ny, nx)), 12, 7, m, X * 0)
    back.rotation_euler, back.location = (math.radians(90), 0, 0), (0, 3.4, 0)
    g = mat("glass", "#ffffff", .10, Transmission_Weight=1.0, IOR=1.46)
    v, f = shape("rod", n=128)
    xs = np.arange(-4.2, 4.2, .42)
    many("flutes", v, f, np.stack([xs, xs * 0, xs * 0], 1), np.tile([.415, .30, 7], (len(xs), 1)), g, xs * 0, True)
    area((-3, -4, 4), (0, 0, 0), 2, 120, "#ffffff")
    camera((0, -7, .1), (0, 0, 0), 50)
    bpy.context.scene.cycles.samples = min(SAMPLES, 40)             # smooth light behind glass: clean early
    bpy.context.scene.cycles.max_bounces = 7

    def at(now):
        c, s = math.cos(TAU * now), math.sin(TAU * now)
        t = np.exp(-(((X + .25 - .20 * s) / .55) ** 2 + ((Y + .25 - .12 * c) / .75) ** 2)) * (1.05 + .05 * c)
        t = t + np.exp(-(((X - .62 + .16 * c) / .3) ** 2 + ((Y - .45 + .18 * s) / .4) ** 2)) * .5
        heights(back, X * 0, np.clip(t, 0, 1))
    return at


def city():
    """A small city of blocks. Windows go dark, others wake up."""
    reset("#1a1c3c", .55)
    n = 46
    g = np.arange(n) - n / 2
    X, Y = [q.ravel() * .25 for q in np.meshgrid(g, g)]
    keep = rng.random(len(X)) > .05
    X, Y = X[keep], Y[keep]
    hh = .12 + 1.5 * noise(X * .45 + 5, Y * .45 + 5, 31, 2) ** 2.4 * (0.5 + rng.random(len(X))) * 1.7
    v, f = shape("box", r=.07, seg=4)
    lit = rng.random(len(X)) > .88
    when, body = rng.random(len(X)), mat("block", rough=.55, ramp=[(0, "#232650"), (.5, "#4a4a92"), (1, "#a58fd8")])
    glow = glow_from(mat("lit", "#ffb36b", .5, Emission_Color=(*lin("#ff9d4d"), 1)), 1.9)
    parts = [(q, many("b", v, f, np.stack([X[q], Y[q], hh[q]], 1), np.ones((q.sum(), 3)), m, hh[q], False)) for q, m in ((~lit, body), (lit, glow))]
    field("floor", np.zeros((2, 2)), 40, 40, mat("floor", "#14152e", .4))
    area((-6, -3, 7), (0, 0, 0), 3, 620, "#b9b4ff")
    area((7, 5, 2.4), (0, 0, .4), 2, 300, "#ff8f6a")
    camera((7, -7, 7.2), (0, 0, .3), ortho=6.6)

    def at(now):
        h = hh * (1 + .16 * np.sin(TAU * now - X * .9 + Y * .7)) + .02
        on = .12 + .88 * smooth(-.55, .35, np.cos(TAU * (now + when)))
        for q, o in parts:
            reshape(o, pillars(v, X[q], Y[q], .222, h[q]), np.repeat(np.clip(h[q] / 1.3, 0, 1), len(v)), np.repeat(on[q], len(v)))
    return at


def beads():
    """A tide made of beads."""
    reset("#041c26", .8)
    st = .07
    gx, gy = np.arange(-4.6, 4.6, st), np.arange(-2.4, 7.5, st * .866)
    X, Y = np.meshgrid(gx, gy)
    X = (X + (np.arange(len(gy))[:, None] % 2) * st / 2).ravel()
    Y = Y.ravel()
    w = noise(X * .5, Y * .5, 41, 2) * 6
    v, f = shape("ball", sub=3)
    m = mat("bead", rough=.16, ramp=[(0, "#04324a"), (.45, "#0b8a96"), (.75, "#64dcc4"), (1, "#f6fff2")], Coat_Weight=.6)
    o = many("beads", v, f, np.stack([X, Y, X * 0], 1), np.ones((len(X), 3)), m, X * 0, True)
    area((-4, 5, 4), (0, 1, 0), 3, 420, "#fff4df")
    area((4, -2, 2.4), (0, 1, 0), 2, 130, "#3ad6ff")
    camera((0, -3.6, 2.35), (0, 1.0, -.12), 46, fstop=1.4, focus=3.9)

    def at(now):
        T = TAU * now
        z = .26 * np.sin(Y * 1.7 + X * .7 + w + T) + .10 * np.sin(Y * 3.1 - X * 1.4 + w * 1.3 + T)
        t = np.clip((z + .36) / .72, 0, 1)
        r = st * (.62 + .36 * t)
        reshape(o, v[None] * r[:, None, None] + np.stack([X, Y, z], 1)[:, None], np.repeat(t, len(v)))
    return at


def moon():
    """A quiet moon, lit from one side. It turns a little; the stars flicker; once a loop one falls."""
    s = reset("#05070d", .25)
    import bmesh
    b = bmesh.new()
    bmesh.ops.create_icosphere(b, subdivisions=9, radius=1)
    me = bpy.data.meshes.new("moon")
    b.to_mesh(me)
    b.free()
    n = len(me.vertices)
    p = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", p)
    p = p.reshape(-1, 3).astype(float)
    r, rays = np.zeros(n), np.zeros(n)
    g = np.random.default_rng(9)
    for i in range(4200):
        c = g.normal(size=3)
        c /= np.linalg.norm(c)
        rad = .010 + .19 * g.random() ** 8 + .028 * g.random() if i < 900 else .0055 + .014 * g.random() ** 3
        near = np.flatnonzero(p @ c > math.cos(min(rad * 2.6, 3)))
        d = np.arccos(np.clip(p[near] @ c, -1, 1)) / rad
        # a bowl, a rim and a skirt that meet each other: no step anywhere
        r[near] += rad * .085 * min(1, .05 / rad) ** .6 * np.where(d < 1, 1.42 * d ** 2.6 - 1, .42 * np.exp(-((d - 1) / .42) ** 2))
        if rad > .05:
            rays[near] += .25 * np.exp(-((d - 1.1) / .5) ** 2)
    sea = smooth(.46, .62, noise3(p * 1.5 + 20, 52, 4))
    r = r * (1 - .55 * sea) + (noise3(p * 4 + 9, 51, 6, .55) - .5) * .013 * (1 - .6 * sea) + (noise3(p * 60 + 3, 53, 3) - .5) * .0042
    tone = .62 - .42 * sea + (noise3(p * 9, 54, 4) - .5) * .35 + rays * .5
    me.vertices.foreach_set("co", (p * (1 + r[:, None])).astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(me.polygons), True))
    me.attributes.new("t", "FLOAT", "POINT").data.foreach_set("value", np.clip(tone, 0, 1).astype(np.float32))
    me.materials.append(mat("moon", rough=.95, ramp=[(.1, "#5d6476"), (.5, "#a9aebb"), (.95, "#efece6")]))
    o = bpy.data.objects.new("moon", me)
    bpy.context.collection.objects.link(o)
    o.location = (1.05, 0, -.18)
    k = 1100
    st = g.normal(size=(k, 3))
    st = st / np.linalg.norm(st, axis=1)[:, None] * 60
    st[:, 1] = np.abs(st[:, 1])
    v, f = shape("ball", sub=2)
    z = .032 + .08 * g.random(k) ** 6
    a, b_ = g.random(k), 1 + (g.random(k) * 3).astype(int)
    stars = many("stars", v, f, st, np.stack([z] * 3, 1), glow_from(mat("star", "#000000", Emission_Color=(.86, .92, 1, 1)), 6), z * 0)
    co = (v[None] * z[:, None, None] + st[:, None]).reshape(-1, 3)
    fall = many("fall", v, f, np.zeros((1, 3)), np.array([[4.2, .045, .045]]), mat("fall", "#000000", Emission_Color=(.8, .9, 1, 1), Emission_Strength=9), np.zeros(1))
    fall.rotation_euler = (0, math.radians(24), 0)
    sun(14, -112, 5.5, "#fff1df", .6)
    area((5.5, -1.5, -1.5), (1, 0, 0), 3, 34, "#7f98ff")
    camera((0, -6.2, .1), (0, 0, 0), 60)

    def at(now):
        o.rotation_euler = (math.radians(1.2) * math.cos(TAU * now), 0, math.radians(4) * math.sin(TAU * now))
        reshape(stars, co, None, np.repeat(.62 + .38 * np.sin(TAU * (b_ * now + a)), len(v)))
        q = (now - .55) / .09
        fall.hide_render = not 0 <= q <= 1
        fall.location = (-15 + 11 * q, 50, 11.5 - 4.9 * q)
        fall.scale = (max(.01, math.sin(math.pi * min(max(q, 0), 1))),) * 3
    return at


def monolith():
    """The mark over still water at first light; rings keep leaving it."""
    reset("#18233f", .9)
    k = mark_solid(.057, mat("stone", "#e6e9f0", .30, Metallic=.55, Coat_Weight=.6), 1.9)
    k.location = (0, 0, .62)
    w = mat("water", "#0a1220", .05, Specular_IOR_Level=.9)
    ny, nx = 1500, 1500
    x, y = np.meshgrid(np.linspace(-9, 9, nx), np.linspace(0, 1, ny) ** 1.6 * 18 - 6)
    x = x * (.3 + .7 * np.clip((y + 6) / 9, 0, 1))
    f = field("water", x * 0, 18, 18, w)
    m = bpy.data.materials.new("disc")
    m.use_nodes = True
    n = m.node_tree.nodes
    n.clear()
    e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    c, u, r_ = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeValToRGB")
    lk = m.node_tree.links
    lk.new(c.outputs["Generated"], u.inputs[0]), lk.new(u.outputs["Y"], r_.inputs[0]), lk.new(r_.outputs[0], e.inputs[0])
    q = r_.color_ramp.elements
    q[0].position, q[0].color = .12, (*lin("#e8324f"), 1)
    q[1].position, q[1].color = .95, (*lin("#ffb35c"), 1)
    m.node_tree.links.new(e.outputs[0], o.inputs[0])
    bpy.ops.mesh.primitive_circle_add(vertices=512, radius=1.75, fill_type="NGON", location=(0, 9.5, 1.15), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(m)
    area((-3.5, -4, 4.6), (0, 0, .6), 1.2, 560, "#dfe8ff")
    area((3.2, 3.5, 1.6), (0, 0, .6), 1.4, 260, "#ff7a50", glossy=False)
    area((0, -6, 5), (0, 0, .8), 2, 120, "#ffffff")
    camera((0, -4.6, .72), (0, 0, .56), 46)

    def at(now):
        r = np.hypot(x, y * 1.6)
        z = .006 * np.sin(r * 16 - TAU * 4 * now) * np.exp(-np.hypot(x, y) * .5) + (flow(x * 2.2, y * 4.4, now, 61, 2, .5) - .5) * .015
        reshape(f, np.stack([x, y, z], -1))
        e.inputs[1].default_value = 1.25 + .10 * math.sin(TAU * now)
        k.location.z = .62 + .012 * math.sin(TAU * now)
    return at


SCENES = {f.__name__: f for f in (terraces, dunes, pins, ribbons, silk, glass, city, beads, moon, monolith)}
more = pathlib.Path(__file__).with_name("blender-wallpapers-2.py")
exec(compile(more.read_text(), str(more), "exec"))



def bare():
    """Take the light and the colours away: what is left is the model in grey, with the edges of its faces drawn on it."""
    s = bpy.context.scene
    for o in s.objects:
        nodes = [n for m in o.material_slots if m.material and m.material.node_tree for n in m.material.node_tree.nodes if n.type == "OUTPUT_MATERIAL"]
        if o.type == "LIGHT" or nodes and all(n.inputs["Volume"].is_linked and not n.inputs["Surface"].is_linked for n in nodes):
            o.hide_render = True                            # a box of fog would stand in front of everything
    m = bpy.data.materials.new("bare")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    out, clay, mix, wire = (n.new("ShaderNode" + k) for k in ("OutputMaterial", "BsdfDiffuse", "Mix", "Wireframe"))
    wire.use_pixel_size, wire.inputs[0].default_value = True, 1.1 * H / 1238
    mix.data_type = "RGBA"
    mix.inputs[6].default_value, mix.inputs[7].default_value = (.20, .20, .20, 1), (.72, .72, .72, 1)
    l.new(wire.outputs[0], mix.inputs[0]), l.new(mix.outputs[2], clay.inputs[0]), l.new(clay.outputs[0], out.inputs["Surface"])
    s.view_layers[0].material_override = m
    # one soft sun over the camera's left shoulder, and a little light from everywhere that the camera itself doesn't see
    lamp = bpy.data.objects.new("over the shoulder", bpy.data.lights.new("over the shoulder", "SUN"))
    lamp.data.energy, lamp.data.angle = 3.4, .12
    lamp.matrix_world = s.camera.matrix_world @ mathutils.Matrix.Rotation(-.72, 4, "X") @ mathutils.Matrix.Rotation(-.62, 4, "Y")
    s.collection.objects.link(lamp)
    w = s.world = bpy.data.worlds.new("bare")
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    n.clear()
    out, bg, col, lp = (n.new("ShaderNode" + k) for k in ("OutputWorld", "Background", "Mix", "LightPath"))
    col.data_type = "RGBA"
    col.inputs[6].default_value, col.inputs[7].default_value = (.42, .42, .42, 1), (.008, .008, .009, 1)
    l.new(lp.outputs["Is Camera Ray"], col.inputs[0]), l.new(col.outputs[2], bg.inputs[0]), l.new(bg.outputs[0], out.inputs[0])
    s.view_settings.view_transform, s.view_settings.look = "Standard", "None"
    s.camera.data.dof.use_dof, s.cycles.max_bounces = False, 1


def expose(tmp):
    """A small dim picture first: it says how bright the model is, so none ends up white or black."""
    s = bpy.context.scene
    r, v, c = s.render, s.view_settings, s.cycles
    r.resolution_percentage, v.exposure, r.filepath, c.samples = 15, -3, str(tmp), 8
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(tmp))
    px = np.array(im.pixels[:]).reshape(-1, 4)[:, 0]
    tmp.unlink()
    px = np.where(px <= .04045, px / 12.92, ((px + .055) / 1.055) ** 2.4) * 8
    model = px[px > .02]                                    # the rest is the dark behind it
    r.resolution_percentage, c.samples = 100, SAMPLES
    v.exposure = min(1.2, max(-2, math.log2(.30 / float(np.median(model))))) if len(model) else 0


def contents():
    """How many faces and how many things the picture is made of, copies counted."""
    faces = things = 0
    for i in bpy.context.evaluated_depsgraph_get().object_instances:
        if i.object.type == "MESH" and not i.object.hide_render:
            faces, things = faces + len(i.object.data.polygons), things + 1
        elif i.object.type in ("CURVE", "CURVES", "FONT", "SURFACE", "META"):
            things += 1
    return faces, things


def plugged_in():
    a = glob.glob("/sys/class/power_supply/A*/online")
    return BATTERY or not a or any(pathlib.Path(p).read_text().strip() == "1" for p in a)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in argv or SCENES:
        todo = [(k, OUT / name / f"{k:04d}.png") for k in ONLY or range(LIVE)] if LIVE else [(0, OUT / f"{'model' if MODEL else 'mk'}-{name}.jpg")]
        todo = [(k, p) for k, p in todo if not LIVE or not p.exists()]
        if not todo:
            continue
        todo[0][1].parent.mkdir(exist_ok=True)
        at, scene = SCENES[name](), bpy.context.scene
        for k, p in todo:
            while not plugged_in():
                time.sleep(20)
            t = time.time()
            at(k / LIVE if LIVE else 0)
            if MODEL:
                print("HOLDS", name, *contents(), flush=True)
                bare()
                expose(p.with_name("dim-" + p.name))
            half = p.with_name("half-" + p.name)            # a file with its real name is always a whole one
            scene.render.filepath = str(half)
            bpy.ops.render.render(write_still=True)
            half.rename(p)
            print("DONE", name, k, f"{time.time() - t:.1f}s", flush=True)
