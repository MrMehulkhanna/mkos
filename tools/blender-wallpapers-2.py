"""More MKOS scenes: weather, water, paper and plants. blender-wallpapers.py reads this file; they share its helpers.

Like the first ten, every scene is built from numbers and returns a function of the time in its loop, so each can
be rendered as a still today and as a live wallpaper later. Each has its own random numbers: changing one scene
never changes another.
"""


# ── more helpers ─────────────────────────────────────────────────────────────
def sky(stops, strength=1.0):
    """The air, from the horizon (0) to straight up (1)."""
    w = bpy.context.scene.world.node_tree
    c, g, r = (w.nodes.new("ShaderNode" + k) for k in ("TexCoord", "SeparateXYZ", "ValToRGB"))
    w.links.new(c.outputs["Generated"], g.inputs[0]), w.links.new(g.outputs["Z"], r.inputs[0]), w.links.new(r.outputs[0], w.nodes["Background"].inputs[0])
    e = r.color_ramp.elements
    while len(e) < len(stops):
        e.new(.5)
    for q, (p, h) in zip(e, stops):
        q.position, q.color = p, (*lin(h), 1)
    w.nodes["Background"].inputs[1].default_value = strength


def haze(m, col, near, far, most=1.0, power=1.0, low=None):
    """Air between the eye and the thing: it fades into the colour of the air with distance.
    low (z0, z1): fog that lies in the valleys, full below z0 and gone above z1."""
    n, l = m.node_tree.nodes, m.node_tree.links
    out = n["Material Output"]
    was = out.inputs[0].links[0].from_socket
    cam, r, em, mix = (n.new("ShaderNode" + k) for k in ("CameraData", "MapRange", "Emission", "MixShader"))
    r.interpolation_type = "SMOOTHERSTEP"
    for k, v in (("From Min", near), ("From Max", far), ("To Max", most)):
        r.inputs[k].default_value = v
    l.new(cam.outputs["View Distance"], r.inputs["Value"])
    f = r.outputs[0]
    if low:
        g, x, r2, mul = (n.new("ShaderNode" + k) for k in ("NewGeometry", "SeparateXYZ", "MapRange", "Math"))
        r2.interpolation_type, mul.operation = "SMOOTHSTEP", "MULTIPLY"
        for k, v in (("From Min", low[0]), ("From Max", low[1]), ("To Min", 1), ("To Max", low[2] if len(low) > 2 else 0)):
            r2.inputs[k].default_value = v
        l.new(g.outputs["Position"], x.inputs[0]), l.new(x.outputs["Z"], r2.inputs["Value"])
        l.new(r2.outputs[0], mul.inputs[0]), l.new(f, mul.inputs[1])
        f = mul.outputs[0]
    em.inputs[0].default_value, em.inputs[1].default_value = (*lin(col), 1), power
    l.new(f, mix.inputs[0]), l.new(was, mix.inputs[1]), l.new(em.outputs[0], mix.inputs[2]), l.new(mix.outputs[0], out.inputs[0])
    return m


def painted(name, rough=.6, **kw):
    """A material whose colours come from the mesh: see tint()."""
    m = mat(name, "#888888", rough, **kw)
    n, l = m.node_tree.nodes, m.node_tree.links
    a = n.new("ShaderNodeAttribute")
    a.attribute_name = "c"
    l.new(a.outputs["Color"], n["Principled BSDF"].inputs["Base Color"])
    return m


def rough_from(m):
    """How rough it is comes from the mesh attribute "e"."""
    n, l = m.node_tree.nodes, m.node_tree.links
    a = n.new("ShaderNodeAttribute")
    a.attribute_name = "e"
    l.new(a.outputs["Fac"], n["Principled BSDF"].inputs["Roughness"])
    return m


def tint(o, rgb):
    me = o.data
    a = me.attributes.get("c") or me.attributes.new("c", "FLOAT_COLOR", "POINT")
    v = np.ones((len(me.vertices), 4), np.float32)
    v[:, :3] = rgb.reshape(-1, 3)
    a.data.foreach_set("color", v.ravel())


def ramp(t, stops):
    """Colours for numbers: ramp(t, [(0, "#…"), …])."""
    c = np.array([lin(s[1]) for s in stops])
    return np.stack([np.interp(t, [s[0] for s in stops], c[:, k]) for k in range(3)], -1)


def turn(z=0., x=0., y=0.):
    """Rotations (n,3,3): first about y, then x, then z."""
    z, x, y = np.broadcast_arrays(*(np.atleast_1d(np.asarray(q, float)) for q in (z, x, y)))
    o, i = np.zeros_like(z), np.ones_like(z)
    m = lambda *r: np.stack(r, -1).reshape(-1, 3, 3)
    cz, sz, cx, sx, cy, sy = np.cos(z), np.sin(z), np.cos(x), np.sin(x), np.cos(y), np.sin(y)
    return m(cz, -sz, o, sz, cz, o, o, o, i) @ m(i, o, o, o, cx, -sx, o, sx, cx) @ m(cy, o, sy, o, i, o, -sy, o, cy)


def strewn(v, m, at):
    return (np.einsum("nij,kj->nki", m, v) + at[:, None]).reshape(-1, 3)


def strew(name, v, f, m, at, material, t=None, smooth_=True):
    """The same shape many times, each turned and stretched its own way: m (n,3,3), at (n,3)."""
    n, k = len(at), len(v)
    return mesh(name, strewn(v, m, at), (f[None] + (np.arange(n) * k)[:, None, None]).reshape(-1, f.shape[1]), material, t, smooth_)


def sheet(nu, nv):
    """A little grid: u along it (0…1), v across (-1…1), and its quads."""
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(-1, 1, nv), indexing="ij")
    i = np.arange(nu * nv).reshape(nu, nv)
    return u.ravel(), v.ravel(), np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)


def turned(r, z, n=48):
    """A shape from the potter's wheel: radius r at height z."""
    a = np.linspace(0, TAU, n, endpoint=False)
    v = np.stack([np.outer(r, np.cos(a)), np.outer(r, np.sin(a)), np.repeat(np.asarray(z)[:, None], n, 1)], -1).reshape(-1, 3)
    i = np.arange(len(r) * n).reshape(len(r), n)
    j = np.roll(i, -1, 1)
    return v, np.stack([i[:-1], j[:-1], j[1:], i[1:]], -1).reshape(-1, 4)


def tubes(paths, radius, sides=8):
    """Round threads along paths (n, k, 3): vertices and quads. Frames are carried along, so nothing twists."""
    n, k, _ = paths.shape
    d = np.gradient(paths, axis=1)
    d /= np.linalg.norm(d, axis=2, keepdims=True) + 1e-9
    a = np.cross(d, np.where(np.abs(d[..., 2:]) > .9, [1., 0, 0], [0, 0, 1.]))
    a /= np.linalg.norm(a, axis=2, keepdims=True) + 1e-9
    b = np.cross(d, a)
    w = np.linspace(0, TAU, sides, endpoint=False)
    r = np.broadcast_to(np.asarray(radius, float), (n, k))[..., None, None]
    v = paths[:, :, None] + r * (a[:, :, None] * np.cos(w)[None, None, :, None] + b[:, :, None] * np.sin(w)[None, None, :, None])
    i = np.arange(k * sides).reshape(k, sides)
    j = np.roll(i, -1, 1)
    q = np.stack([i[:-1], j[:-1], j[1:], i[1:]], -1).reshape(-1, 4)
    return v.reshape(-1, 3), (q[None] + (np.arange(n) * k * sides)[:, None, None]).reshape(-1, 4)


def eroded(x, y, seed, octaves=11, soft=1.0):
    """Mountains: a finer layer counts less where it is steep already, which leaves ridges and gullies."""
    z, amp, dx, dy = 0, 1, 0, 0
    for o in range(octaves):
        n0, e = noise(x, y, seed + o, 1), .02
        dx, dy = dx + (noise(x + e, y, seed + o, 1) - n0) / e, dy + (noise(x, y + e, seed + o, 1) - n0) / e
        z = z + amp * n0 / (1 + soft * (dx * dx + dy * dy))
        amp *= .5
        x, y = 2 * (.8 * x - .6 * y) + 3.1, 2 * (.6 * x + .8 * y) + 7.7
    return z


def cells(x, y, size, seed):
    """Broken plates: for every point the distance to the edge of its plate, and that plate's own numbers (3)."""
    g = np.random.default_rng(seed)
    P, R = g.random((64, 64, 2)), g.random((64, 64, 3))
    x, y = x / size, y / size
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    best, bx, by, bi, bj = np.full(x.shape, 9.), 0 * x, 0 * x, i * 0, j * 0
    around = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    for a, b in around:
        p = P[(j + b) % 64, (i + a) % 64]
        px, py = i + a + .12 + .76 * p[..., 0] - x, j + b + .12 + .76 * p[..., 1] - y
        d = px * px + py * py
        c = d < best
        best, bx, by, bi, bj = np.where(c, d, best), np.where(c, px, bx), np.where(c, py, by), np.where(c, i + a, bi), np.where(c, j + b, bj)
    edge = np.full(x.shape, 9.)
    for a in range(-2, 3):
        for b in range(-2, 3):
            p = P[(bj + b) % 64, (bi + a) % 64]
            px, py = bi + a + .12 + .76 * p[..., 0] - x, bj + b + .12 + .76 * p[..., 1] - y
            ex, ey = px - bx, py - by
            q = np.hypot(ex, ey)
            edge = np.where(q > 1e-5, np.minimum(edge, ((px + bx) * ex + (py + by) * ey) / 2 / np.maximum(q, 1e-5)), edge)
    return edge * size, R[bj % 64, bi % 64]


def pine(seed, material, snow=False):
    """One conifer, a unit tall: rings of drooping branches. Gives a mesh that many trees can share."""
    g = np.random.default_rng(seed)
    V, T, rows = [], [], 34
    for k in range(rows):
        h = .08 + .905 * k / (rows - 1)
        reach, n = .25 * (1 - h) ** .85 * (.82 + .36 * g.random()) + .004, int(7 + 19 * (1 - h))
        a = g.random() * TAU + (np.arange(n) + g.normal(size=n) * .22) * TAU / n
        l = reach * (.62 + .6 * g.random(n))
        w, c, s = l * .20 + .006, np.cos(a), np.sin(a)
        at = lambda along, side, z: np.stack([c * along - s * side, s * along + c * side, z], 1)
        stem, tip = at(l * 0, l * 0, h + .012 + .03 * (1 - h) + l * 0), at(l, l * 0, h - l * (.62 - .25 * h))
        left, right = at(l * .58, w, h - l * .26), at(l * .58, -w, h - l * .26)
        V.append(np.stack([stem, left, tip, stem, tip, right], 1).reshape(-1, 3))
        tone = .30 + .5 * g.random(n)
        T.append(np.stack([tone * .35, tone, tone * 1.25, tone * .35, tone * 1.25, tone], 1).ravel())
    v, t = np.concatenate(V), np.concatenate(T)
    trunk, tf = turned(np.array([.016, .012, .001]), np.array([-.08, .3, 1.0]), 6)
    v, f = np.concatenate([v, trunk]), np.concatenate([np.arange(len(v)).reshape(-1, 3), np.concatenate([tf[:, :3], tf[:, [0, 2, 3]]]) + len(v)])
    o = mesh("pine", v, f, material, np.concatenate([np.clip(t * (1.25 if snow else 1), 0, 1), np.zeros(len(trunk))]), False)
    bpy.context.collection.objects.unlink(o)
    return o.data


def grove(kinds, at, size, spin, wide=1.0):
    out = []
    for k, (p, s, a) in enumerate(zip(at, size, spin)):
        o = bpy.data.objects.new("tree", kinds[k % len(kinds)])
        o.location, o.scale, o.rotation_euler = p, (s * wide, s * wide, s), (0, 0, a)
        bpy.context.collection.objects.link(o)
        out.append(o)
    return out


def stars(count, seed, power=5, size=1.0, up=False):
    """Stars all round, at 60 units; returns a function that makes them flicker."""
    g = np.random.default_rng(seed)
    p = g.normal(size=(count, 3))
    p = p / np.linalg.norm(p, axis=1)[:, None] * 60
    p[:, 1] = np.abs(p[:, 1])
    if up:
        p[:, 2] = np.abs(p[:, 2])
    v, f = shape("ball", sub=2)
    z = (.028 + .075 * g.random(count) ** 6) * size
    a, b = g.random(count), 1 + (g.random(count) * 3).astype(int)
    o = many("stars", v, f, p, np.stack([z] * 3, 1), glow_from(mat("star", "#000000", Emission_Color=(.86, .92, 1, 1)), power), z * 0)
    co = (v[None] * z[:, None, None] + p[:, None]).reshape(-1, 3)
    return lambda now: reshape(o, co, None, np.repeat(.62 + .38 * np.sin(TAU * (b * now + a)), len(v)))


def lamp(at, power, col, size=.1):
    l = bpy.data.lights.new("p", "POINT")
    l.energy, l.color, l.shadow_soft_size = power, lin(col), size
    o = bpy.data.objects.new("p", l)
    o.location = at
    bpy.context.collection.objects.link(o)
    return l


# ── the scenes ───────────────────────────────────────────────────────────────
def peaks():
    """High snow, the first sun on one side and blue shade on the other."""
    reset()
    sky([(0, "#ffd2bd"), (.07, "#f4b9c4"), (.22, "#a9b8e8"), (.6, "#4a6fc4")], .85)
    ny, nx = 1700, 2400
    y = (4 + 50 * np.linspace(0, 1, ny) ** 1.55)[:, None] * np.ones(nx)
    x = np.linspace(-1, 1, nx)[None] * (y * .62 + 2.5)
    h = eroded(x * .105 + 4.3, y * .105 + 1.7, 11, 12, .9)
    far = smooth(6, 30, y)
    z = (h - .55) * (5.5 + 5.5 * far) - 1.2 + far * 1.5
    gy, gx = np.gradient(z, axis=0) / np.maximum(np.gradient(y, axis=0), 1e-6), np.gradient(z, axis=1) / np.maximum(np.gradient(x, axis=1), 1e-6)
    steep = np.hypot(gx, gy) + (noise(x * 2.3, y * 2.3, 5, 4) - .5) * .7
    snow = 1 - smooth(1.55, 2.35, steep)
    m = painted("rock", .75, Subsurface_Weight=.0)
    o = field("peaks", z, 1, 1, haze(m, "#dcb9d0", 10, 74, .92, .95))
    reshape(o, np.stack([x, y, z], -1))
    tint(o, ramp(snow, [(0, "#2c3140"), (.4, "#5b6072"), (.6, "#dfe7f6"), (1, "#fbfcff")]))
    sun(15, -80, 7.2, "#ff9c70", 1.2)
    camera((0, -1.5, 4.6), (.6, 20, 5.0), 40)
    cam = sway(.22, .1, .05)
    return cam


def clouds():
    """Above the weather in the evening: a sea of round clouds."""
    reset()
    sky([(0, "#ffc9ae"), (.06, "#ffa9a4"), (.2, "#b08ae0"), (.55, "#4a68d0")], .85)
    g = np.random.default_rng(4)
    big = []
    for _ in range(270):
        y = 3.5 + 46 * g.random() ** 1.4
        x = (g.random() * 2 - 1) * (y * .62 + 3)
        s = (.7 + 1.5 * g.random() ** 2) * (1 + y * .018) * (1 if y > 9 else .42 + .064 * y)
        big.append((x, y, -1.55 + .55 * s * g.random() + (2.6 * s * .4 if g.random() > .86 else 0), s))
    big = np.array(big)
    P, R = [big[:, :3]], [big[:, 3]]
    for level, (n, lo, hi) in enumerate(((19, .30, .56), (9, .26, .50))):
        p, r = P[-1], R[-1]
        if level:                                           # the small ones only where the eye can see them
            p, r = p[p[:, 1] < 17], r[p[:, 1] < 17]
        d = g.normal(size=(len(p), n, 3))
        d[..., 2] = np.abs(d[..., 2]) * .9 + .1
        d /= np.linalg.norm(d, axis=2, keepdims=True)
        P.append((p[:, None] + d * r[:, None, None] * .84 * [1, 1, .72]).reshape(-1, 3))
        R.append((r[:, None] * (lo + (hi - lo) * g.random((len(p), n)))).ravel())
    p, r = np.concatenate(P), np.concatenate(R)
    keep = p[:, 1] - r > 1.2
    p, r = p[keep], r[keep]
    m = haze(mat("cloud", "#fff4f0", .95, Subsurface_Weight=.35, Subsurface_Radius=(1, .55, .5), Subsurface_Scale=.35), "#ffc7b6", 16, 60, .95, .98)
    looks = r / p[:, 1]                                     # how large it looks decides how round it has to be
    balls = [mesh("cloud", *shape("ball", sub=k), m, None, True) for k in (3, 4, 6)]
    for o in balls:
        bpy.context.collection.objects.unlink(o)
    parts = []
    for q, a, k in zip(p, r, looks):
        o = bpy.data.objects.new("ball", balls[0 if k < .05 else 1 if k < .14 else 2].data)
        o.location, o.scale = q, (a * 2, a * 2, a * 1.62)
        bpy.context.collection.objects.link(o)
        parts.append(o)
    who = g.random(len(p)) * TAU
    sun(13, -98, 7.5, "#ff9f73", 2)
    camera((0, -1.8, 1.7), (.5, 14, -.15), 34)

    def at(now):
        q = p + np.stack([.05 * np.sin(TAU * now + p[:, 0] * .5), 0 * r, .045 * r * np.sin(TAU * now + p[:, 0] * .7 + p[:, 1] * .4)], 1)
        s = r * (1 + .02 * np.sin(TAU * now + who))
        for o, a, b in zip(parts, q, s):
            o.location, o.scale = a, (b * 2, b * 2, b * 1.62)
    return at


def rain():
    """Rain on the window, the city behind it out of focus. Every drop holds the whole city upside down."""
    reset("#070b16", .5)
    sky([(0, "#1c2140"), (.25, "#0b1024"), (1, "#05070f")], .8)
    g = np.random.default_rng(21)
    # the city: lamps along streets that run away, windows above them
    n = 620
    y = 9 + 34 * g.random(n)
    side = g.choice([-1, 1], n)
    street = g.random(n) < .45
    x = np.where(street, side * (.9 + 1.5 * g.random(n)) * y / 12 + 1.2, (g.random(n) * 2 - 1) * y * .55)
    z = np.where(street, -1.6 - .7 * g.random(n), -.9 + 5.4 * g.random(n) ** 1.6)
    col = np.array([lin(h) for h in ("#ff7a45", "#ff4b57", "#ffb27d", "#5aa8ff", "#36d6c9", "#c78bff")])
    pick = g.choice(6, n, p=[.28, .20, .14, .18, .12, .08])
    m = painted("lights", .5)
    k = m.node_tree
    a = next(q for q in k.nodes if q.type == "ATTRIBUTE")
    k.links.new(a.outputs["Color"], k.nodes["Principled BSDF"].inputs["Emission Color"])
    glow_from(m, 26)
    v, f = shape("ball", sub=2)
    size = .05 + .07 * g.random(n)
    lights = many("city", v, f, np.stack([x, y, z], 1), np.stack([size] * 3, 1), m, size * 0, True)
    tint(lights, np.repeat(col[pick], len(v), 0))
    co = (v[None] * size[:, None, None] + np.stack([x, y, z], 1)[:, None]).reshape(-1, 3)
    when = g.random(n)
    # the drops, on a pane that isn't drawn
    u, w, q = sheet(20, 41)
    ang = np.pi * w
    dome = np.stack([np.sin(u * np.pi / 2) * np.cos(ang), -np.cos(u * np.pi / 2), np.sin(u * np.pi / 2) * np.sin(ang)], 1)
    glass_ = mat("drop", "#ffffff", 0, Transmission_Weight=1.0, IOR=1.34)
    N = 3400
    px, pz = (g.random(N) * 2 - 1) * 2.05, (g.random(N) * 2 - 1) * 1.2
    r = .0042 + .012 * g.random(N) ** 2.4 + .062 * g.random(N) ** 22
    big = np.argsort(-r)
    keep = []
    for i in big:                                           # a big drop has drunk the small ones around it
        if all((px[i] - px[j]) ** 2 + (pz[i] - pz[j]) ** 2 > (r[i] + r[j] * 1.12) ** 2 for j in keep[:420]):
            keep.append(i)
    px, pz, r = px[keep], pz[keep], r[keep]
    for kind in range(9):                                   # nine shapes, none quite round
        b = np.arange(len(r)) % 9 == kind
        c, s = g.normal(size=3) * (.075, .045, .012), g.random(3) * TAU
        wob = 1 + sum(c[i] * np.cos((i + 2) * ang + s[i]) for i in range(3)) * np.sin(u * np.pi / 2)
        shape_ = dome * np.stack([wob, .52 + 0 * wob, wob * (1.10 + .10 * (dome[:, 2] < 0))], 1)
        many("drops", shape_, q, np.stack([px[b], px[b] * 0, pz[b]], 1), np.stack([r[b]] * 3, 1), glass_, r[b] * 0, True)
    area((0, -3, 3), (0, 0, 0), 2, 9, "#9db7ff")
    camera((0, -4.2, 0), (0, 0, 0), 46, fstop=.45, focus=4.2)

    def at(now):
        reshape(lights, co, None, np.repeat(.62 + .38 * np.sin(TAU * (now + when)), len(v)))
    return at


def palms():
    """Late sun through palm leaves, on a plain wall."""
    reset("#cfe4f2", .75)
    ny, nx = 700, 1200
    X, Y = np.meshgrid(np.linspace(-4, 4, nx), np.linspace(-2.4, 2.4, ny))
    wall = field("wall", (noise(X * 7, Y * 7, 3, 5) - .5) * .010 + (noise(X * .8, Y * .8, 4, 2) - .5) * .05, 8, 4.8, mat("wall", "#f2a98f", .92))
    wall.rotation_euler = (math.radians(90), 0, 0)
    u, v, f = sheet(9, 3)
    leaf = lambda bend: np.stack([u, v * .017 * np.sin(np.pi * np.clip(u * .93 + .07, 0, 1)) ** .75, np.abs(v) * .010 - bend * u * u], 1)
    green = mat("leaf", rough=.42, ramp=[(0, "#0d3b2e"), (.6, "#1f6e4a"), (1, "#6fb06a")], Coat_Weight=.25)
    g = np.random.default_rng(8)
    fronds = []
    for root, aim, size, roll in (((3.6, -1.3, 2.6), 207, 3.0, .2), ((4.0, -1.1, 1.2), 178, 2.6, -.3), ((2.9, -1.7, 2.9), 238, 2.4, .5), ((4.2, -1.6, -.5), 158, 2.0, .1)):
        n = 40
        s = np.linspace(.10, 1, n)
        tone = np.repeat(np.concatenate([g.random(n), g.random(n)]) * .5 + .2, len(u)) + np.tile(u * .3, 2 * n)
        fronds.append((np.array(root), math.radians(aim), size, roll, s, g.normal(size=(2, n)) * .09, g.random() * TAU, strew("frond", leaf(.2), f, np.tile(np.eye(3), (2 * n, 1, 1)), np.zeros((2 * n, 3)), green, tone)))
    stem = mat("stem", "#6b8f4e", .5)
    stems = [mesh("stem", *tubes(np.zeros((1, 40, 3)) + np.linspace(0, 1, 40)[None, :, None], .012), stem) for _ in fronds]
    sun(28, 50, 5.8, "#ffd9b0", .55)
    camera((0, -8.4, 0), (0, 0, 0), 62)

    def at(now):
        for (root, aim, size, roll, s, jit, ph, o), st in zip(fronds, stems):
            T = TAU * now + ph
            a0 = aim + .035 * math.sin(T)
            droop = .62 + .05 * math.sin(T + 1)
            line = lambda q: np.stack([size * q * math.cos(a0) * (1 - .12 * q), -.10 * np.sin(q * 3) + 0 * q, size * (q * math.sin(a0) - droop * .5 * q * q)], -1) + root
            p, d = line(s), line(s + .01) - line(s)
            ang = np.arctan2(d[:, 2], d[:, 0])
            M, A = [], []
            for k, sgn in enumerate((1, -1)):
                spread = np.radians(62 - 34 * s) + jit[k] + .05 * np.sin(T * 1 + s * 7)
                l = size * .36 * np.sin(np.pi * (.12 + .80 * s)) ** .8
                th = ang + sgn * spread
                m = np.zeros((len(s), 3, 3))
                m[:, :, 0] = np.stack([np.cos(th), 0 * th - .10 * roll, np.sin(th)], 1) * l[:, None]
                m[:, :, 1] = np.stack([-np.sin(th) * .8, 0 * th + .6, np.cos(th) * .8], 1) * (size * .55)
                m[:, :, 2] = np.stack([0 * th + .25, 0 * th, 0 * th + 1.0], 1) * l[:, None]
                M.append(m), A.append(p)
            reshape(o, strewn(leaf(.24), np.concatenate(M), np.concatenate(A)))
            reshape(st, tubes(line(np.linspace(0, 1, 40))[None], np.linspace(.022, .006, 40) * size / 2.6)[0])
    return at


def floes():
    """Ice breaking up on a dark sea, seen from high above."""
    reset("#9fc4e8", .55)
    ny, nx = 1560, 2700
    X, Y = np.meshgrid(np.linspace(-3.6, 3.6, nx), np.linspace(-2.1, 2.1, ny))
    x, y = X + (noise(X * 2.2, Y * 2.2, 3, 4) - .5) * .30, Y + (noise(X * 2.2 + 30, Y * 2.2, 4, 4) - .5) * .30
    e1, h1 = cells(x, y, 1.15, 5)
    e2, h2 = cells(x + 9, y + 3, .40, 6)
    e3, h3 = cells(x + 2, y + 8, .13, 7)
    split, crumb = h1[..., 0] < .55, (h2[..., 0] < .30) & (h1[..., 0] < .55)
    e = np.where(split, np.minimum(e2 - .010 - .045 * h2[..., 1] ** 2, e1 - .02), e1 - .016 - .05 * h1[..., 1] ** 2)
    e = np.where(crumb, np.minimum(e3 - .007 - .022 * h3[..., 0], e), e)
    own = np.where(crumb[..., None], h3, np.where(split[..., None], h2, h1))
    there = np.where(crumb, h3[..., 2] > .35, np.where(split, h2[..., 2] > .12, True))
    lead = smooth(.0, .12, np.abs(Y * .9 + X * .33 + .3 + .35 * np.sin(X * 1.3) + (noise(X * 1.5, Y * 1.5, 9, 3) - .5) * .8) - .10)      # open water across the picture
    e = np.where(there, e, -1) - (1 - lead) * .3
    up = smooth(0, .018, e)
    snow = noise(X * 9, Y * 9, 12, 5) - .5 + (noise(X * 1.6 + 5, Y * 1.6, 13, 3) - .5) * 1.4
    z = up * (.040 + .055 * own[..., 1] + .022 * snow) - .05 * (1 - up)
    ice = painted("ice", .55, Subsurface_Weight=.25, Subsurface_Radius=(.25, .6, 1), Subsurface_Scale=.06)
    o = field("ice", z, 7.2, 4.2, ice)
    tone = np.clip(.62 + snow * .5 + (own[..., 0] - .5) * .25, 0, 1)
    tint(o, ramp(np.where(up > .9, tone, up * .3), [(0, "#0b6f92"), (.28, "#5fc0dc"), (.5, "#cfe6f4"), (1, "#ffffff")]))
    sea = field("sea", X[::2, ::2] * 0, 7.4, 4.4, mat("sea", "#032a3c", .12, Specular_IOR_Level=.7))
    sx, sy = X[::2, ::2] * 7.4 / 7.2, Y[::2, ::2] * 4.4 / 4.2
    sun(20, -58, 6.2, "#ffd9c0", .8)
    camera((.0, -2.6, 6.0), (0, 0, 0), ortho=5.4)

    def at(now):
        heights(sea, .012 + (flow(sx * 5, sy * 5, now, 31, 3, .4) - .5) * .016)
    return at


def lanterns():
    """Paper lanterns over still water, after dark."""
    reset()
    sky([(0, "#c04b78"), (.05, "#7a3a86"), (.18, "#2c2563"), (.6, "#0c0f33")], .55)
    g = np.random.default_rng(14)
    h = np.linspace(0, 1, 26)
    r = .36 * (1 - .10 * (1 - h) - .30 * smooth(.80, 1, h) ** 2) * (1 - .985 * smooth(.955, 1, h))
    v, f = turned(r, h, 40)
    a = np.arctan2(v[:, 1], v[:, 0])
    v[:, :2] *= (1 + .035 * np.abs(np.cos(a * 4)))[:, None]
    n = 210
    y = 3.2 + 48 * g.random(n) ** 1.25
    x = (g.random(n) * 2 - 1) * (y * .56 + .6)
    z = .35 + (g.random(n) ** 1.35) * (1.0 + y * .34)
    near = np.array([[-2.15, 2.6, 1.72], [2.0, 2.1, .62], [1.15, 4.6, 2.5]])
    P = np.concatenate([np.stack([x, y, z], 1), near])
    n = len(P)
    size = .36 + .16 * g.random(n)
    spin, ph = g.random(n) * TAU, g.random(n) * TAU
    lit = np.tile((.30 + 1.05 * (1 - v[:, 2]) ** 1.8) * (1 - .35 * (np.abs(np.cos(a * 4)) < .10)), n) * np.repeat(.75 + .5 * g.random(n), len(v))
    m = glow_from(mat("paper", "#e8604a", .8, Emission_Color=(*lin("#ff6a3a"), 1)), 2.6)
    o = strew("lanterns", v, f, turn(spin) * size[:, None, None], P, m, None)
    ny, nx = 1300, 1300
    X, Y = np.meshgrid(np.linspace(-1, 1, nx), np.linspace(0, 1, ny) ** 2.2 * 80 - 1)
    X = X * (3 + np.clip(Y, 0, None) * .8)
    water = field("water", X * 0, 1, 1, mat("water", "#0a0f26", .03, Specular_IOR_Level=.9))
    hill_x = np.linspace(-70, 70, 900)
    for k, (d, hh, c) in enumerate(((74, 9, "#4b2a66"), (62, 5.5, "#2c1d50"))):
        top = hh * (.25 + noise(hill_x * .045 + 9 * k, hill_x * 0 + k, 40 + k, 6, .5))
        v2 = np.concatenate([np.stack([hill_x, hill_x * 0 + d, hill_x * 0 - 1], 1), np.stack([hill_x, hill_x * 0 + d, top], 1)])
        i = np.arange(899)
        hm = mat("hill", c, 1, Emission_Color=(*lin(c), 1), Emission_Strength=.35, Specular_IOR_Level=0)
        mesh("hill", v2, np.stack([i, i + 1, i + 901, i + 900], 1), hm)
    camera((0, -2.4, 1.05), (0, 12, 2.6), 34, fstop=1.1, focus=8.5)

    def at(now):
        T = TAU * now
        q = P + np.stack([.10 * np.sin(T + ph), 0 * ph, .16 * np.sin(T + ph * 1.7)], 1)
        reshape(o, strewn(v, turn(spin + .25 * np.sin(T + ph), .06 * np.sin(T + ph)) * size[:, None, None], q), None, lit * np.repeat(1 + .10 * np.sin(2 * T + ph * 3), len(v)))
        reshape(water, np.stack([X, Y, (flow(X * 1.5, Y * 1.1, now, 61, 3, .5) - .5) * .016 * np.clip(1.2 - Y / 40, .15, 1)], -1))
    return at


def forest():
    """Pines on the hills, the cold morning fog still between them."""
    reset()
    sky([(0, "#d6ecf4"), (.07, "#c3e0ee"), (.20, "#93c3de"), (.5, "#4a8fc0"), (1, "#28639a")], .95)
    g = np.random.default_rng(17)
    land = lambda x, y: (noise(x * .11 + 4, y * .13 + 2, 23, 3) - .5) * 6.0 + (y - 6) * .055 + 1.0 * np.sin(y * .27 + x * .06)
    m = haze(mat("needles", rough=.85, ramp=[(0, "#04211f"), (.5, "#0d4a40"), (1, "#2f8066")]), "#bfdfec", 6, 54, .97, .95)
    kinds = [pine(s, m) for s in range(7)]
    n = 7600
    y = 4.5 + 60 * g.random(n) ** 1.15
    x = (g.random(n) * 2 - 1) * (y * .60 + 2)
    keep = noise(x * .35, y * .35, 29, 2) + .30 * g.random(n) > .47
    keep &= ~((y < 11) & (np.abs(x - .6) < 2.7))
    x, y = x[keep], y[keep]
    size = (1.25 + 1.5 * g.random(len(x)) ** 1.4)
    trees = grove(kinds, np.stack([x, y, land(x, y) - .05], 1), size, g.random(len(x)) * TAU, .92)
    y2 = 5.2 + 6.5 * g.random(1500)                         # young ones in the clearing
    x2 = .6 + (g.random(1500) * 2 - 1) * 4.2
    trees += grove(kinds, np.stack([x2, y2, land(x2, y2) - .04], 1), .22 + .42 * g.random(1500) ** 2, g.random(1500) * TAU, 1.05)
    ny, nx = 500, 700
    Y = (1 + 80 * np.linspace(0, 1, ny) ** 1.6)[:, None] * np.ones(nx)
    X = np.linspace(-1, 1, nx)[None] * (Y * .8 + 4)
    o = field("land", X * 0, 1, 1, haze(mat("ground", "#0c302b", .95), "#bfdfec", 6, 54, .97, .95))
    reshape(o, np.stack([X, Y, land(X, Y)], -1))
    sun(16, -112, 5.0, "#ffe0c0", 3)
    camera((0, -1.5, 3.9), (0, 16, 2.9), 40)
    lean = g.random(len(trees)) * TAU

    def at(now):
        for t, a in zip(trees, lean):
            t.rotation_euler[0] = .012 * math.sin(TAU * now + a + t.location.x * .3)
    return at


def folds():
    """One sheet of paper with a thousand folds, opening and closing."""
    reset("#7f8cff", .42)
    nx, ny = 150, 110
    a, b, gam = .27, .25, math.radians(62)
    i, j = np.meshgrid(np.arange(nx), np.arange(ny))
    q = np.arange(nx * ny).reshape(ny, nx)
    f = np.stack([q[:-1, :-1], q[:-1, 1:], q[1:, 1:], q[1:, :-1]], -1).reshape(-1, 4)
    f = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]])
    m = painted("paper", .82, Subsurface_Weight=.15, Subsurface_Radius=(1, .6, .5), Subsurface_Scale=.05)
    o = mesh("folds", np.zeros((nx * ny, 3)), f, m, None, False)
    sun(27, -66, 4.4, "#ffe9d8", .7)
    camera((-.6, -4.4, 4.1), (.1, .25, 0), 44)

    def at(now):
        th = np.radians(52 + 14 * np.sin(i * .06 + j * .035 - TAU * now) + 7 * np.sin(j * .09 + 1))
        c = np.cos(th) * math.tan(gam)
        S, V = b * c / np.sqrt(1 + c * c), b / np.sqrt(1 + c * c)
        L, Hh = a * np.sqrt(1 - (np.sin(th) * math.sin(gam)) ** 2), a * np.sin(th) * math.sin(gam)
        x = np.cumsum(S, 1) - S[:, :1]
        y = np.cumsum(L, 0) - L[:1] + (i % 2) * V
        x, y = x - x[:, nx // 2:nx // 2 + 1], y - y.mean()
        reshape(o, np.stack([x, y, (j % 2) * Hh], -1))
        return x, y
    x, y = at(0)
    t = np.clip(.46 + .150 * x + .105 * (y - .4) + (noise(x * .7 + 9, y * .7 + 9, 3, 2) - .5) * .5, 0, 1)
    tint(o, ramp(t, [(0, "#ffb38a"), (.24, "#ff6b52"), (.46, "#e8306f"), (.68, "#7a35c8"), (.86, "#2f46d8"), (1, "#1f86d8")]))
    return at


def rings():
    """A pale planet and its rings, each in the other's shadow."""
    reset("#04050c", .22)
    twinkle = stars(900, 12, 5)
    v, f = shape("ball", sub=7)
    p = v * 2
    lat = p[:, 2] / 1.0
    warp = (noise3(p * 1.6 + 5, 3, 4) - .5) * .30 + (noise3(p * [5, 5, 9] + 9, 4, 4) - .5) * .10
    s = lat * 1.25 + warp * (1 - .5 * np.abs(lat))
    t = np.clip(noise(s * 5.5 + 7, s * 0 + 2.5, 8, 4, .62) * 1.7 - .35, 0, 1)
    planet = mesh("planet", p * [1, 1, .94] * 2.05, f, painted("bands", .9, Specular_IOR_Level=.15))
    tint(planet, ramp(t, [(0, "#4a5fa8"), (.25, "#8fa6e0"), (.45, "#e9dcef"), (.62, "#f3b9bd"), (.8, "#d98aa8"), (1, "#6fc4cc")]))
    nr, na = 900, 900
    R, A = np.meshgrid(np.linspace(2.62, 5.1, nr), np.linspace(0, TAU, na))
    d = noise(R * 7 + 3, R * 0 + 1, 15, 6, .72)
    d = np.clip((d - .30) * 2.1, .02, 1) * smooth(2.62, 2.75, R) * (1 - smooth(4.95, 5.1, R)) * (1 - .93 * smooth(4.02, 4.06, R) * (1 - smooth(4.20, 4.24, R)))
    i = np.arange(nr * na).reshape(na, nr)
    q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    m = mat("ring", rough=1, ramp=[(0, "#8d86b8"), (.5, "#d9cfe6"), (1, "#fff3f0")], Specular_IOR_Level=0)
    n, l = m.node_tree.nodes, m.node_tree.links
    att = next(k for k in n if k.type == "ATTRIBUTE")
    l.new(att.outputs["Fac"], n["Principled BSDF"].inputs["Alpha"])
    ring = mesh("rings", np.stack([R * np.cos(A), R * np.sin(A), R * 0], -1).reshape(-1, 3), q, m, d)
    for o in (planet, ring):
        o.location = (1.5, 3.2, -.35)
        o.rotation_euler = (math.radians(17), math.radians(-20), 0)
    sun(21, -66, 6.2, "#fff0e2", .4)
    area((7, -2, -4), (1.5, 3, 0), 4, 60, "#7f98ff")
    camera((0, -7.4, 1.0), (.35, 0, .1), 42)

    def at(now):
        twinkle(now)
        tilt = math.radians(17 + .8 * math.sin(TAU * now))
        for o in (planet, ring):
            o.rotation_euler = (tilt, math.radians(-20 + .6 * math.cos(TAU * now)), 0)
    return at


def weave():
    """Wool, over and under, seen from very near."""
    reset("#201a2c", .55)
    pitch, A = .135, .043
    nw, nf = 52, 40
    s = np.linspace(-3.6, 3.6, 620)
    t2 = np.linspace(-2.6, 2.9, 520)
    bump = lambda x, y, now: .30 * np.sin(x * .9 + y * .55 + .25 * math.sin(TAU * now)) + .16 * np.sin(y * 1.5 - x * .4 + .9 + .25 * math.cos(TAU * now))
    cols = ["#f3ece4", "#ff8a70", "#0f7f86", "#23305e", "#f2b8b0"]
    m = painted("wool", .95, Sheen_Weight=.5, Sheen_Roughness=.4)
    g = np.random.default_rng(5)
    stripe = np.array([0, 0, 0, 1, 1, 2, 2, 2, 2, 3, 0, 3, 2, 2, 4, 4])
    def threads(now):
        P = []
        for k in range(nf):
            y0 = (k - nf / 2) * pitch * 1.03
            P.append(np.stack([s, s * 0 + y0, A * np.cos(np.pi * s / pitch + np.pi * k)], 1))
        W_ = []
        for k in range(nw):
            x0 = (k - nw / 2) * pitch
            W_.append(np.stack([t2 * 0 + x0, t2, -A * np.cos(np.pi * x0 / pitch + np.pi * t2 / (pitch * 1.03) + np.pi * nf / 2 * 0)], 1))
        return P, W_
    P, W_ = threads(0)
    sides, plies, r = 7, 3, .050
    def build(L, now, twist=26):
        out = []
        for path in L:
            d = np.gradient(path, axis=0)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            a = np.cross(d, [0, 0, 1.])
            a /= np.linalg.norm(a, axis=1, keepdims=True)
            b = np.cross(a, d)
            along = np.arange(len(path)) / len(path) * TAU * twist
            for k in range(plies):
                w = along + k * TAU / plies
                q = path + (a * np.cos(w)[:, None] + b * np.sin(w)[:, None]) * r * .52
                q[:, 2] += bump(q[:, 0], q[:, 1], now)
                out.append(q)
        return np.array(out)
    objs = []
    for L, order in ((P, stripe[np.arange(nf) % len(stripe)]), (W_, stripe[(np.arange(nw) * 1 + 5) % len(stripe)])):
        v, f = tubes(build(L, 0), r * .56, sides)
        o = mesh("wool", v, f, m)
        c = np.array([lin(cols[k]) for k in order])
        per = len(v) // len(order)
        tone = .80 + .40 * noise(np.arange(len(v)) * .013, np.arange(len(v)) * 0 + .5, 6, 3)
        tint(o, np.repeat(c, per, 0) * tone[:, None])
        objs.append((o, L))
    fz = g.random((2600, 3))                               # loose hairs that catch the light
    hp = np.stack([(fz[:, 0] * 2 - 1) * 3, fz[:, 1] * 4.6 - 2.1, fz[:, 0] * 0], 1)
    d = g.normal(size=(2600, 3)) * [.05, .05, .02]
    u = np.linspace(-1, 1, 7)
    hairs = hp[:, None] + d[:, None] * u[None, :, None]
    hairs[..., 2] = bump(hairs[..., 0], hairs[..., 1], 0) + .075 + .02 * (1 - u ** 2)
    hv, hf = tubes(hairs, .0013, 4)
    mesh("hairs", hv, hf, mat("hair", "#ffe9e0", .8))
    area((-3.4, 2.4, 2.6), (0, .2, 0), 1.0, 260, "#ffe6d0")
    area((3.5, -1, 1.6), (0, .2, 0), 1.4, 90, "#8fb0ff")
    camera((.2, -2.7, 1.9), (.1, .15, 0), 52, fstop=1.6, focus=3.25)

    def at(now):
        if now:
            for o, L in objs:
                reshape(o, tubes(build(L, now), r * .56, sides)[0])
    return at


def backdrop(seen, around, strength=1.0, span=.25):
    """What the camera sees behind everything, from the bottom of the picture to its top, and another sky for the reflections."""
    w = bpy.context.scene.world.node_tree
    c, g, k, a, b, lp, mix, st, em = (w.nodes.new("ShaderNode" + q) for q in ("TexCoord", "SeparateXYZ", "MapRange", "ValToRGB", "ValToRGB", "LightPath", "Mix", "MapRange", "Background"))
    mix.data_type = "RGBA"
    for r, stops in ((a, seen), (b, around)):
        e = r.color_ramp.elements
        while len(e) < len(stops):
            e.new(.5)
        for q, (p, h) in zip(e, stops):
            q.position, q.color = p, (*lin(h), 1)
    k.inputs["From Min"].default_value, k.inputs["From Max"].default_value = -span, span
    up = w.nodes.new("ShaderNodeMapRange")                  # the other sky goes all the way round: 0 straight down, 1 straight up
    up.inputs["From Min"].default_value = -1
    st.inputs["To Min"].default_value, st.inputs["To Max"].default_value = strength, 1
    l = w.links
    l.new(c.outputs["Generated"], g.inputs[0]), l.new(g.outputs["Z"], k.inputs["Value"]), l.new(k.outputs[0], a.inputs[0]), l.new(g.outputs["Z"], up.inputs["Value"]), l.new(up.outputs[0], b.inputs[0])
    l.new(lp.outputs["Is Camera Ray"], mix.inputs[0]), l.new(b.outputs[0], mix.inputs[6]), l.new(a.outputs[0], mix.inputs[7])
    l.new(lp.outputs["Is Camera Ray"], st.inputs["Value"]), l.new(mix.outputs[2], em.inputs[0]), l.new(st.outputs[0], em.inputs[1])
    l.new(em.outputs[0], next(n for n in w.nodes if n.type == "OUTPUT_WORLD").inputs[0])


def soap(lo, hi, seed):
    """A film of soapy water in the air, lo to hi nanometres thick from top to bottom, with slow swirls. The colours are
    worked out for red, green and blue light from the thickness and the angle."""
    m = bpy.data.materials.new("soap")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.remove(n["Principled BSDF"])
    new = lambda kind: n.new("ShaderNode" + kind)

    def calc(op, *args):
        q = new("Math")
        q.operation = op
        for i, a in enumerate(args):
            if isinstance(a, (int, float)):
                q.inputs[i].default_value = a
            else:
                l.new(a, q.inputs[i])
        return q.outputs[0]
    co, xyz, no, geo, dot = new("TexCoord"), new("SeparateXYZ"), new("TexNoise"), new("NewGeometry"), new("VectorMath")
    dot.operation = "DOT_PRODUCT"
    l.new(geo.outputs["Normal"], dot.inputs[0]), l.new(geo.outputs["Incoming"], dot.inputs[1])
    cos = calc("MINIMUM", calc("ABSOLUTE", dot.outputs["Value"]), 1.0)
    mv = new("Mapping")
    mv.inputs["Location"].default_value = (seed, seed * 1.7, seed * .6)
    mv.inputs["Scale"].default_value = (.8, .8, 1.5)
    l.new(co.outputs["Object"], mv.inputs[0]), l.new(mv.outputs[0], no.inputs["Vector"]), l.new(co.outputs["Object"], xyz.inputs[0])
    no.inputs["Scale"].default_value, no.inputs["Distortion"].default_value, no.inputs["Detail"].default_value = 1.2, 1.9, 3
    down = calc("ADD", calc("MULTIPLY", calc("SUBTRACT", 1.0, xyz.outputs["Z"]), .5), calc("MULTIPLY", calc("SUBTRACT", no.outputs[0], .5), .85))
    thick = calc("ADD", lo, calc("MULTIPLY", calc("MAXIMUM", down, 0.0), hi - lo))
    inside = calc("SQRT", calc("SUBTRACT", 1.0, calc("DIVIDE", calc("SUBTRACT", 1.0, calc("MULTIPLY", cos, cos)), 1.33 ** 2)))
    f = calc("ADD", .02, calc("MULTIPLY", .98, calc("POWER", calc("SUBTRACT", 1.0, cos), 5.0)))
    most = calc("MINIMUM", calc("MULTIPLY", f, 4.0), .94)
    rgb, rest = new("CombineColor"), new("CombineColor")
    for i, wave in enumerate((640, 535, 450)):
        s = calc("SINE", calc("MULTIPLY", calc("MULTIPLY", thick, inside), 2 * math.pi * 1.33 / wave))
        c = calc("MULTIPLY", most, calc("MULTIPLY", s, s))
        l.new(c, rgb.inputs[i]), l.new(calc("SUBTRACT", 1.0, c), rest.inputs[i])
    gl, tr, add = new("BsdfGlossy"), new("BsdfTransparent"), new("AddShader")
    gl.inputs["Roughness"].default_value = 0
    l.new(rgb.outputs[0], gl.inputs["Color"]), l.new(rest.outputs[0], tr.inputs["Color"])
    l.new(gl.outputs[0], add.inputs[0]), l.new(tr.outputs[0], add.inputs[1]), l.new(add.outputs[0], n["Material Output"].inputs[0])
    return m


def bubbles():
    """Soap bubbles in the evening, every colour in them made by the film itself."""
    reset()
    backdrop([(0, "#3a1746"), (.35, "#221a55"), (.7, "#10214e"), (1, "#0a1737")],
             [(0, "#4a2460"), (.34, "#ff8f70"), (.5, "#ffd8c4"), (.62, "#b9c4ff"), (.82, "#e4ecff"), (1, "#ffffff")], 5.5)
    g = np.random.default_rng(31)
    P, R = [np.array([1.35, .3, .1])], [1.02]
    while len(P) < 74:
        p = np.array([(g.random() * 2 - 1) * 4.2, g.random() * 7 - 1.4, (g.random() * 2 - 1) * 2.3])
        r = .06 + .55 * g.random() ** 3.2
        if p[0] < .2 and r > .42:
            continue
        if all(np.linalg.norm(p - q) > (r + s) * 1.06 for q, s in zip(P, R)):
            P.append(p), R.append(r)
    P, R = np.array(P), np.array(R)
    v, f = shape("ball", sub=6)
    v = v * 2
    ph, out = g.random(len(P)) * TAU, []
    for p, r in zip(P, R):
        lo = 60 + 120 * g.random()
        o = mesh("bubble", v, f, soap(lo, lo + 420 + 260 * g.random(), 10 * g.random()))
        o.location, o.scale, o.rotation_euler = p, (r,) * 3, (g.random() * .5, g.random() * .5, g.random() * TAU)
        out.append(o)
    area((-4, -3, 4.5), (0, 0, 0), 2.2, 900, "#ffffff")
    area((5, -4, 1), (0, 0, 0), 1.2, 300, "#fff0f6")
    camera((0, -7.6, 0), (0, 0, 0), 48, fstop=2.0, focus=7.0)

    def at(now):
        for o, p, r, a in zip(out, P, R, ph):
            T = TAU * now + a
            o.location = (p[0] + .05 * math.sin(T), p[1], p[2] + .07 * math.sin(T + 1.3))
            o.scale = (r * (1 + .012 * math.sin(2 * T)), r * (1 - .008 * math.sin(2 * T)), r * (1 - .010 * math.sin(2 * T + .6)))
    return at


def dahlia():
    """One flower, as many petals as there is room for."""
    reset("#2a0d24", .55)
    u, v, f = sheet(22, 11)
    n = 430
    k = np.arange(n) + 1.5
    q = (k / n) ** .5
    a = k * math.pi * (3 - math.sqrt(5))
    g = np.random.default_rng(3)
    wide = np.sin(np.pi * np.clip(u, 0, 1) ** .78) ** .72 * (1 - .15 * u)
    m = mat("petal", rough=.55, ramp=[(0, "#4a0f3c"), (.25, "#a81d5e"), (.5, "#ee4f6c"), (.75, "#ff9a86"), (1, "#ffe3d6")], Subsurface_Weight=.22, Subsurface_Radius=(1, .35, .3), Subsurface_Scale=.08, Sheen_Weight=.25)
    tone = (np.clip(.02 + .52 * q[:, None] + .34 * u[None] ** 1.6 + (g.random(n)[:, None] - .5) * .06 - .10 * np.exp(-(v[None] / .16) ** 2), 0, 1)).ravel()
    size = .16 + 1.02 * q ** 1.25
    size *= .95 + .1 * g.random(n)
    jit = g.normal(size=n) * .035

    def petals(now):
        lift = np.radians(84 - 74 * q ** .72) + .045 * math.sin(TAU * now) * (1 - .4 * q) + jit
        curl = .55 - .95 * q                                     # inside they close over the middle, outside they bend back
        s = u[None] * size[:, None]
        bend = lift[:, None] + curl[:, None] * (u[None] ** 1.5) * -1.0
        along, up = s * np.cos(bend) + .72 * q[:, None] ** 1.05, s * np.sin(bend) - .42 * q[:, None] ** 2
        cup = .16 * size[:, None] * wide[None] * v[None] ** 2
        w = .30 * size[:, None] * wide[None] * v[None]
        nx_, nz_ = -np.sin(bend), np.cos(bend)
        along, up = along + nx_ * cup, up + nz_ * cup
        c, d = np.cos(a)[:, None], np.sin(a)[:, None]
        return np.stack([along * c - w * d, along * d + w * c, up], -1).reshape(-1, 3)
    o = mesh("dahlia", petals(0), (f[None] + (np.arange(n) * len(u))[:, None, None]).reshape(-1, 4), m, tone)
    o.location = (.55, .12, 0)
    area((-2.6, 2.2, 3.0), (.4, 0, 0), 1.2, 190, "#fff0e6")
    area((3.0, -2.2, 1.4), (.4, 0, 0), 1.6, 60, "#b08cff")
    camera((.0, -1.5, 3.9), (.12, .03, .12), 60, fstop=4.0, focus=4.05)

    def at(now):
        if now:
            reshape(o, petals(now))
    return at


def arches():
    """A gallery by the sea in the afternoon."""
    reset()
    sky([(0, "#d9f1f2"), (.12, "#9fd8e6"), (.5, "#4fa8d8"), (1, "#2d77c0")], 1.0)
    bay, wide, tall, up, thick = 2.1, .66, 1.75, 3.3, .46

    def arcade(n, y0, material, x0=0):
        """n bays: a wall with round-headed openings, front, back and the inside of each opening."""
        t = np.linspace(0, np.pi, 41)
        hole = np.concatenate([[[-wide, 0]], np.stack([-wide * np.cos(t), tall + wide * np.sin(t)], 1), [[wide, 0]]])
        rim = np.concatenate([[[-bay / 2, 0]], np.stack([np.interp(t, [0, np.pi * .25, np.pi * .75, np.pi], [-bay / 2, -bay / 2, bay / 2, bay / 2]), np.interp(t, [0, np.pi * .25, np.pi * .75, np.pi], [tall, up, up, tall])], 1), [[bay / 2, 0]]])
        k = len(hole)
        V, F = [], []
        for b in range(n):
            c = x0 + b * bay
            base = len(V) * 1
            for y in (y0, y0 + thick):
                for q in (hole, rim):
                    V.extend([(c + p[0], y, p[1]) for p in q])
            for i in range(k - 1):
                h0, r0, h1, r1 = (base + j * k + i for j in range(4))
                F += [(h0, r0, r0 + 1, h0 + 1), (h1, h1 + 1, r1 + 1, r1), (h0, h0 + 1, h1 + 1, h1)]
        o = mesh("arcade", np.array(V), np.array(F), material, None, False)
        for y in (y0, y0 + thick):
            pass
        return o
    wall = mat("wall", "#f3b49c", .9)
    arcade(14, 0, wall, -10)
    n2 = mat("inner", "#f6cdb8", .92)
    x = np.array([-13., 24])
    slab = lambda y, z0, z1, m: mesh("slab", np.array([(x[0], y, z0), (x[1], y, z0), (x[1], y, z1), (x[0], y, z1)]), [[0, 1, 2, 3]], m)
    slab(-3.4, 0, up, n2)
    flat = lambda y0, y1, z, m: mesh("flat", np.array([(x[0], y0, z), (x[1], y0, z), (x[1], y1, z), (x[0], y1, z)]), [[0, 1, 2, 3]], m)
    flat(-3.4, .46, up, n2)
    ny, nx = 60, 700
    tiles = field("floor", np.zeros((ny, nx)), 37, 5.2, painted("floor", .28, Coat_Weight=.3))
    tiles.location = (5.5, -.9, 0)
    fx, fy = np.meshgrid(np.linspace(-18.5, 18.5, nx), np.linspace(-2.6, 2.6, ny))
    tint(tiles, ramp(((np.floor(fx / .62) + np.floor(fy / .62)) % 2), [(0, "#d9705f"), (1, "#eb9a84")]))
    # the balustrade ledge, the sea and a far headland
    v, f = shape("box", r=.02, seg=2)
    many("ledge", v, f, np.array([[5.5, .23, .24]]), np.array([[37, .5, .48]]), wall, np.zeros(1))
    Y, X = np.meshgrid(np.linspace(0, 1, 700) ** 2 * 160 + 2, np.linspace(-1, 1, 900), indexing="ij")
    X = X * (Y * 1.4 + 14) + 6
    sea = field("sea", X * 0, 1, 1, haze(mat("sea", "#0e7f97", .10, Specular_IOR_Level=.6), "#cfeef0", 30, 190, .85))
    hx = np.linspace(20, 170, 500)
    top = 9 * noise(hx * .035, hx * 0 + 3, 9, 5) * smooth(20, 60, hx) * (1 - smooth(140, 170, hx)) + .02
    i = np.arange(499)
    mesh("cape", np.concatenate([np.stack([hx, hx * 0 + 150, hx * 0 - 3], 1), np.stack([hx, hx * 0 + 150, top - 2.6], 1)]), np.stack([i, i + 1, i + 501, i + 500], 1), mat("cape", "#6fa9bf", 1, Emission_Color=(*lin("#8cc3d2"), 1), Emission_Strength=.5))
    sun(34, 148, 6.4, "#ffe2bd", .6)
    camera((-4.6, -2.55, 1.55), (3.2, .35, 1.42), 25)

    def at(now):
        reshape(sea, np.stack([X, Y, -2.6 + (flow(X * .5, Y * .5, now, 61, 3, .5) - .5) * .30], -1))
    return at


def atoll():
    """Islands in warm shallow water, from a small plane."""
    reset("#bfe3ff", .7)
    ny, nx = 1350, 2400
    X, Y = np.meshgrid(np.linspace(-3.7, 3.7, nx), np.linspace(-2.1, 2.1, ny))
    w1, w2 = noise(X * 1.1 + 3, Y * 1.1, 21, 4) - .5, noise(X * 1.1 + 40, Y * 1.1 + 9, 22, 4) - .5
    x, y = X + w1 * .9, Y + w2 * .9
    ring = lambda cx, cy, r, w, open_: np.exp(-((np.hypot(x - cx, (y - cy) * 1.15) - r) / w) ** 2) * (1 - .9 * smooth(.55, .95, np.cos(np.arctan2(y - cy, x - cx) - open_)))
    h = np.maximum.reduce([ring(-1.35, .15, .98, .20, .6), .95 * ring(1.75, -.75, .50, .17, 2.6), .82 * np.exp(-(((x - 1.6) / .42) ** 2 + ((y - 1.05) / .28) ** 2)), .7 * np.exp(-(((x - 3.0) / .2) ** 2 + ((y - .35) / .2) ** 2)), .62 * np.exp(-(((x - .35) / .16) ** 2 + ((y + 1.5) / .13) ** 2))])
    fine = noise(X * 5, Y * 5, 23, 5) - .5
    h = h - .62 + fine * .20
    lagoon = np.exp(-((np.hypot(x + 1.35, y - .15) / .85) ** 4)) * .42
    d = h + lagoon * (h < -.05)
    deep = noise(X * .8 + 7, Y * .8, 25, 4)
    stops = [(-1, "#04386f"), (-.62, "#06609a"), (-.42, "#0a8fb4"), (-.24, "#2fc0c6"), (-.09, "#94e8d8"), (-.015, "#f4efdc"), (.05, "#f6e2c4"), (.085, "#9fbf78"), (.16, "#4d8f52"), (.4, "#2e6d45")]
    base = ramp(np.clip(d - .10 * (deep - .5) * (d < -.2) + fine * .10 * (d < -.05), -1, .4), stops)
    land = smooth(-.012, .012, h)
    m = rough_from(painted("sea", .1, Specular_IOR_Level=.55))
    o = field("atoll", X * 0, 7.4, 4.2, m)
    g = np.random.default_rng(6)
    k = 26000
    i, j = g.integers(0, ny, k), g.integers(0, nx, k)
    ok = h[i, j] > .075 + .05 * g.random(k)
    i, j = i[ok], j[ok]
    v, f = shape("ball", sub=2)
    v = v * (1 + .22 * (noise3(v * 5 + 3, 4, 2) - .5))[:, None]
    r = .020 + .026 * g.random(len(i)) ** 2
    many("palms", v, f, np.stack([X[i, j], Y[i, j], h[i, j] * .30 + r * .6], 1), np.stack([r * 1.5, r * 1.5, r * 1.5], 1), mat("palms", rough=.8, ramp=[(0, "#17573c"), (.6, "#3f8f4e"), (1, "#8fbf62")]), g.random(len(i)), True)
    sun(48, -50, 4.6, "#fff0d6", .8)
    camera((0, -1.5, 6.0), (0, 0, 0), ortho=6.0)

    def at(now):
        waves = (flow(X * 7, Y * 7, now, 41, 4, .4) - .5) * .030
        surf = np.zeros_like(h)
        for c in (0, .5):
            p = (now + c) % 1
            surf += np.exp(-((h + .15 - .15 * p) / .010) ** 2) * math.sin(math.pi * p) * smooth(.40, .62, noise(X * 6 + 3, Y * 6 + 40 * c, 44, 3))
        surf = np.clip(surf + .8 * np.exp(-((h + .006) / .008) ** 2), 0, 1) * (1 - land)
        reshape(o, np.stack([X, Y, np.where(h > 0, h * .30 + fine * .02, waves * (1 - land))], -1), None, np.where(h > 0, .9, .10 + .5 * surf))
        tint(o, base * (1 - surf[..., None]) + surf[..., None] * .95)
    return at


def cabin():
    """The blue hour, new snow, and somebody is home."""
    reset()
    sky([(0, "#f2a7a4"), (.05, "#b58ac6"), (.16, "#5a6fc0"), (.5, "#1c2f78"), (1, "#0b1645")], .62)
    twinkle = stars(420, 5, 4, .8, True)
    g = np.random.default_rng(27)
    hut = np.array([2.3, 8.2])
    def land(x, y):
        z = (noise(x * .13 + 2, y * .13 + 8, 33, 3) - .5) * 4.2 + y * .045 + .10 * (noise(x * .8, y * .8, 34, 3) - .5)
        flat = np.exp(-(((x - hut[0]) / 2.2) ** 2 + ((y - hut[1]) / 1.8) ** 2))
        return z * (1 - flat) + flat * .55
    ny, nx = 900, 1300
    Y = (.4 + 70 * np.linspace(0, 1, ny) ** 1.9)[:, None] * np.ones(nx)
    X = np.linspace(-1, 1, nx)[None] * (Y * .75 + 3)
    snow = haze(mat("snow", "#f2f6ff", .6, Subsurface_Weight=.2, Subsurface_Radius=(.4, .7, 1), Subsurface_Scale=.08), "#8f86c4", 14, 85, .9, .6)
    o = field("snow", X * 0, 1, 1, snow)
    reshape(o, np.stack([X, Y, land(X, Y)], -1))
    m = haze(mat("fir", rough=.8, ramp=[(0, "#0b1f2c"), (.42, "#17404a"), (.62, "#cfdcf2"), (1, "#ffffff")]), "#8f86c4", 14, 85, .9, .6)
    kinds = [pine(40 + s, m, True) for s in range(6)]
    n = 1500
    y = 4.0 + 52 * g.random(n) ** 1.2
    x = (g.random(n) * 2 - 1) * (y * .62 + 1.5)
    keep = (noise(x * .3, y * .3, 39, 2) + .3 * g.random(n) > .56) & (np.hypot((x - hut[0]) / 1.5, (y - hut[1] + .6) / 2.3) > 1) & ~((y < 13) & (x > -1.9) & (x < 3.9))
    x, y = x[keep], y[keep]
    grove(kinds, np.stack([x, y, land(x, y) - .04], 1), 1.1 + 1.5 * g.random(len(x)), g.random(len(x)) * TAU, 1.0)
    # the hut
    z0, (hx, hy) = float(land(hut[0], hut[1])), hut
    v, f = shape("box", r=.012, seg=2)
    wood = mat("wood", "#4a2f2c", .8)
    logs = [((hx, hy, z0 + .04 + k * .085), (1.5, 1.1, .092)) for k in range(8)]
    many("logs", v, f, np.array([p for p, _ in logs]), np.array([s for _, s in logs]), wood, np.zeros(len(logs)))
    z1 = z0 + .70
    for side in (-1, 1):                                     # gable ends
        mesh("gable", np.array([(hx + side * .74, hy - .54, z1), (hx + side * .74, hy + .54, z1), (hx + side * .74, hy, z1 + .52)]), [[0, 1, 2]], wood)
        q = many("roof", v, f, np.zeros((1, 3)), np.array([[1.86, .86, .15]]), mat("roofsnow", "#ffffff", .6, Subsurface_Weight=.2, Subsurface_Scale=.05), np.zeros(1), True)
        q.location, q.rotation_euler = (hx, hy + side * .34, z1 + .27), (math.radians(-43 * side), 0, 0)
    many("chimney", v, f, np.array([[hx + .42, hy + .12, z1 + .55]]), np.array([[.17, .17, .42]]), mat("stone", "#55505e", .9), np.zeros(1))
    glow = mat("window", "#000000", 1, Emission_Color=(*lin("#ff9a55"), 1), Emission_Strength=9)
    many("windows", v, f, np.array([[hx - .42, hy - .552, z0 + .40], [hx + .42, hy - .552, z0 + .40]]), np.array([[.30, .02, .28], [.30, .02, .28]]), glow, np.zeros(2))
    bars = [((hx + c, hy - .566, z0 + .40), s) for c in (-.42, .42) for s in ((.018, .02, .30), (.32, .02, .018))]
    many("bars", v, f, np.array([p for p, _ in bars]), np.array([s for _, s in bars]), wood, np.zeros(len(bars)))
    many("door", v, f, np.array([[hx, hy - .553, z0 + .27]]), np.array([[.25, .02, .50]]), mat("door", "#7a3f34", .7), np.zeros(1))
    fire = [lamp((hx + c, hy - .95, z0 + .42), 16, "#ff8a45", .12) for c in (-.42, .42)]
    sun(24, -150, .55, "#a9b8ff", 8)
    # snow in the air
    k = 1500
    fy = 1.0 + 16 * g.random(k)
    fx, fz, sp = (g.random(k) * 2 - 1) * (fy * .7 + 1), g.random(k), 1 + (g.random(k) * 2).astype(int)
    bv, bf = shape("ball", sub=2)
    fs = .010 + .014 * g.random(k)
    air = many("flakes", bv, bf, np.zeros((k, 3)), np.stack([fs] * 3, 1), mat("flake", "#ffffff", .6, Emission_Color=(.8, .87, 1, 1), Emission_Strength=.35), fs * 0, True)
    camera((0, -1.6, 1.75), (.55, 9, 1.75), 38, fstop=2.2, focus=9.6)

    def at(now):
        twinkle(now)
        h = 7.5 * ((fz - sp * now) % 1) - .8
        reshape(air, (bv[None] * fs[:, None, None] + np.stack([fx + .12 * np.sin(TAU * (now + fz)), fy, h], 1)[:, None]).reshape(-1, 3))
        for q, l in enumerate(fire):
            l.energy = 16 * (1 + .06 * math.sin(TAU * 3 * now + q) + .04 * math.sin(TAU * 7 * now))
    return at


def swell():
    """Open sea in the last light. A real wave spectrum, so no two waves are alike."""
    reset()
    sky([(0, "#ffb08a"), (.04, "#ff8f86"), (.12, "#c46a9e"), (.32, "#4a4a9c"), (1, "#121a4a")], .85)
    N, L, secs = 1024, 46.0, 9.0
    g = np.random.default_rng(12)
    k1 = np.fft.fftfreq(N, L / N) * TAU
    kx, ky = np.meshgrid(k1, k1)
    k = np.hypot(kx, ky)
    k[0, 0] = 1
    wind, big = np.array([-.35, -.94]), 6.2 ** 2 / 9.81
    ph = np.exp(-1 / (k * big) ** 2) / k ** 4 * ((kx * wind[0] + ky * wind[1]) / k) ** 2 * np.exp(-(k * .035) ** 2)
    ph[kx * wind[0] + ky * wind[1] < 0] *= .12
    ph[0, 0] = 0
    h0 = (g.normal(size=(N, N)) + 1j * g.normal(size=(N, N))) * np.sqrt(ph / 2)
    om = np.round(np.sqrt(9.81 * k) * secs / TAU) * TAU / secs       # whole turns in one loop: the end meets the beginning
    mirror = np.conj(np.roll(h0[::-1, ::-1], (1, 1), (0, 1)))
    ny, nx = 1500, 1900
    Y = (.5 * (420 / .5) ** np.linspace(0, 1, ny))[:, None] * np.ones(nx)
    X = np.linspace(-1, 1, nx)[None] * (Y * .78 + 2.4)
    m = haze(mat("sea", rough=.05, ramp=[(0, "#04182c"), (.55, "#0a3a4c"), (1, "#2f8f93")], Specular_IOR_Level=.55), "#ffab8c", 90, 430, .8, .8)
    o = field("sea", X * 0, 1, 1, m, X * 0)
    calm = 1 / (1 + (Y / 75) ** 2)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=16, location=(-62, 420, 17.5))
    disc = mat("sun", "#000000", 1, Emission_Color=(*lin("#ffb48a"), 1), Emission_Strength=7)
    bpy.context.object.data.materials.append(disc)
    sun(3.0, 180 + 8.4, 2.6, "#ff9a70", 1.6)
    camera((0, -1.4, 1.55), (-1.6, 14, .92), 32)

    def take(a, x, y):
        x, y = (x / L % 1) * N, (y / L % 1) * N
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        u, v = x - i, y - j
        i, j, i1, j1 = i % N, j % N, (i + 1) % N, (j + 1) % N
        return (a[j, i] * (1 - u) + a[j, i1] * u) * (1 - v) + (a[j1, i] * (1 - u) + a[j1, i1] * u) * v

    def at(now):
        e = np.exp(1j * om * now * secs)
        h = h0 * e + mirror * np.conj(e)
        z, dx, dy = (np.fft.ifft2(q).real * N * N for q in (h, -1j * kx / k * h, -1j * ky / k * h))
        s = .235 / z.std()
        x, y = X + 3, Y + 5
        Z = take(z, x, y) * s
        reshape(o, np.stack([X + take(dx, x, y) * s * 1.05 * calm, Y + take(dy, x, y) * s * 1.05 * calm, Z * calm], -1), np.clip(.35 + Z * .75, 0, 1))
    return at


def keys():
    """A keyboard in soft plastic; one key is ours."""
    reset("#e9ecff", .75)
    v, f = shape("box", r=.17, seg=7)
    top = np.clip(v[:, 2] + .5, 0, 1)
    v = v.copy()
    v[:, 0] *= 1 - .20 * top
    v[:, 1] = v[:, 1] * (1 - .20 * top) + .035 * top
    v[:, 2] -= .055 * top ** 6 * np.exp(-((v[:, 0] / .30) ** 2 + (v[:, 1] / .34) ** 2))      # a hollow for the finger
    P, S, T = [], [], []
    g = np.random.default_rng(19)
    rows = [(0, [1] * 13 + [2]), (0, [1.5] + [1] * 12 + [1.5]), (0, [1.75] + [1] * 11 + [2.25]), (0, [2.25] + [1] * 10 + [2.75]), (0, [1.25, 1.25, 1.25, 6.25, 1.25, 1.25, 1.25, 1.25])]
    for r, (x, ws) in enumerate(rows):
        for c, w in enumerate(ws):
            P.append((x + w / 2 - 7.5, (2 - r) * 1.0, 0)), S.append((w - .05, .95, .62))
            edge = c in (0, len(ws) - 1) or r == 4 and w != 6.25
            T.append(.95 if (r, c) == (2, 7) else .62 if edge else .35 if g.random() < .13 else .05)
            x += w
    P, S, T = map(np.array, (P, S, T))
    m = mat("cap", rough=.42, ramp=[(0, "#fbf6f4"), (.2, "#fbf6f4"), (.21, "#ffc4bb"), (.5, "#ffc4bb"), (.51, "#8fa8f2"), (.8, "#8fa8f2"), (.81, "#ff7d66"), (1, "#ff7d66")], Subsurface_Weight=.12, Subsurface_Scale=.05)
    for r in m.node_tree.nodes:
        if r.type == "VALTORGB":
            r.color_ramp.interpolation = "CONSTANT"
    o = many("keys", v, f, P, S, m, T, True)
    bv, bf = shape("box", r=.03, seg=4)
    many("case", bv, bf, np.array([[0, 0, -.47]]), np.array([[15.9, 5.9, .5]]), mat("case", "#c9d3fb", .35), np.zeros(1), True)
    mine = P[[i for i in range(len(T)) if T[i] == .95][0]]
    k = mark_solid(.030, mat("print", "#fff6f1", .5), .52)
    k.rotation_euler = (math.radians(-90), 0, 0)
    field("desk", np.zeros((2, 2)), 60, 60, mat("desk", "#dfe4ff", .6)).location = (0, 0, -.73)
    area((-6, 5, 6), (0, 0, 0), 2.5, 1050, "#fff2e6")
    area((7, -4, 4), (0, 0, 0), 4, 380, "#aebcff")
    camera((.55, -5.3, 4.3), (.35, -.10, .1), 50, fstop=1.1, focus=6.6)

    def at(now):
        d = np.hypot(P[:, 0] - mine[0], P[:, 1] - mine[1])
        dip = .20 * np.exp(-((d - 13 * ((now * 1.0 + .82) % 1) + 1.2) / .75) ** 2)
        reshape(o, (v[None] * S[:, None] + (P - np.stack([dip * 0, dip * 0, dip], 1))[:, None]).reshape(-1, 3))
        k.location = (mine[0], mine[1] + .035, mine[2] + .255 - dip[[i for i in range(len(T)) if T[i] == .95][0]])
    return at


def paint():
    """Poured paint, still wet."""
    reset("#dfe6ff", .5)
    ny, nx = 1500, 2600
    X, Y = np.meshgrid(np.linspace(-2.1, 2.1, nx), np.linspace(-1.25, 1.25, ny))
    m = painted("paint", .16, Coat_Weight=.8, Coat_Roughness=.05)
    o = field("paint", X * 0, 4.2, 2.5, m)
    area((-2.6, 2.0, 2.2), (0, 0, 0), 1.4, 95, "#ffffff")
    area((2.8, -1.6, 1.6), (0, 0, 0), 1.2, 42, "#b9c6ff")
    camera((0, -.8, 4), (0, 0, 0), ortho=3.4)
    cols = [(0, "#101a4d"), (.16, "#17348c"), (.27, "#0f8f95"), (.36, "#8fe0cf"), (.44, "#fff1e4"), (.52, "#ffb7a2"), (.62, "#ff6f61"), (.75, "#a72c6b"), (.88, "#3d1657"), (1, "#101a4d")]

    def at(now):
        x, y = X * .62, Y * .62
        a, b = flow(x + 1.7, y + 9.2, now, 3, 3, .10), flow(x + 8.3, y + 2.8, now, 5, 3, .10)
        c, d = flow(x + 2.1 * a + 1.2, y + 2.1 * b + 4, now, 7, 3, .08), flow(x + 2.1 * a + 6, y + 2.1 * b + 1.1, now, 9, 3, .08)
        t = noise(x + 2.6 * c, y + 2.6 * d, 11, 4, .45)
        t = np.clip((t - .5) * 2.3 + .5, 0, 1)
        s = (t * 2.2 + .15 * a) % 1
        heights(o, .10 * np.sin(t * TAU * 1.6) + .035 * np.sin(s * TAU * 3) + .02 * a)
        tint(o, ramp(s, cols))
    return at


def meadow():
    """A green hill under a mild sky. Every blade is there, and the wind goes over them."""
    reset()
    sky([(0, "#e6f3f7"), (.10, "#b9e0f4"), (.4, "#5fb0ea"), (1, "#2b7fd4")], 1.0)
    g = np.random.default_rng(44)
    land = lambda x, y: 1.35 * np.sin(x * .085 + 1.0) * np.cos(y * .07 + .4) + 2.1 * (noise(x * .05 + 3, y * .05 + 1, 51, 2) - .5) + y * .052
    n = 430000
    y = 1.0 * (62 / 1.0) ** (g.random(n) ** .86)
    x = (g.random(n) * 2 - 1) * (y * .66 + .7)
    z = land(x, y)
    far = np.clip(y / 9, 1, 7)
    tall = (.115 + .11 * g.random(n)) * (.85 + .5 * noise(x * .5, y * .5, 53, 2)) * far ** .35
    wide = .0052 * (.7 + .6 * g.random(n)) * far ** .95
    a = g.random(n) * TAU
    lean = .10 + .32 * g.random(n)
    lv = np.array([0, .45, .8, 1.])
    m = haze(mat("grass", rough=.6, ramp=[(0, "#1c5a2c"), (.45, "#4a9a3c"), (.8, "#9ccf56"), (1, "#e6f0a0")], Subsurface_Weight=.0), "#cfe9ee", 26, 95, .85)
    f = np.array([[0, 1, 3], [0, 3, 2], [2, 3, 5], [2, 5, 4], [4, 5, 6]])
    patch = noise(x * .35 + 6, y * .35, 55, 3)
    tone = np.clip(.18 + .55 * patch + .18 * g.random(n), 0, 1)
    t = np.stack([tone * .35, tone * .35, tone * .75, tone * .75, tone, tone, np.minimum(tone * 1.25, 1)], 1)

    def blades(now):
        gust = .5 + .5 * np.sin(x * .55 + y * .35 - TAU * 2 * now + 3 * patch)
        l = lean + .55 * gust ** 2
        ca, sa = np.cos(a), np.sin(a)
        bx, by = ca * lean + .75 * (l - lean), sa * lean - .2 * (l - lean)
        side = np.stack([-sa, ca, 0 * a], 1)
        V = []
        for k, h in enumerate(lv):
            c = np.stack([x + bx * h * h * tall * 1.6, y + by * h * h * tall * 1.6, z + tall * h * (1 - .22 * l * h)], 1)
            w = wide * (1 - h ** 1.6)
            V += [c - side * w[:, None], c + side * w[:, None]] if k < 3 else [c]
        return np.stack(V, 1).reshape(-1, 3)
    grass = mesh("grass", blades(0), (f[None] + (np.arange(n) * 7)[:, None, None]).reshape(-1, 3), m, t)
    ny, nx = 500, 700
    Y = (.4 + 100 * np.linspace(0, 1, ny) ** 2)[:, None] * np.ones(nx)
    X = np.linspace(-1, 1, nx)[None] * (Y * .85 + 2)
    o = field("land", X * 0, 1, 1, haze(mat("soil", "#3f8a38", .95), "#cfe9ee", 26, 95, .85))
    reshape(o, np.stack([X, Y, land(X, Y) - .01], -1))
    # flowers: eight petals and a middle
    u, w, pf = sheet(4, 3)
    petal = np.stack([.15 + .85 * u, w * .22 * np.sin(np.pi * (u * .8 + .15)), .10 * u * u], 1)
    fv = strewn(petal, turn(np.arange(8) * TAU / 8), np.zeros((8, 3)))
    ff = (pf[None] + (np.arange(8) * len(u))[:, None, None]).reshape(-1, 4)
    cn = 2300
    fy = 1.3 * (30 / 1.3) ** (g.random(cn) ** .9)
    fx = (g.random(cn) * 2 - 1) * (fy * .66 + .6)
    ok = noise(fx * .6 + 2, fy * .6, 57, 2) > .47
    fx, fy = fx[ok], fy[ok]
    cn = len(fx)
    size = (.026 + .016 * g.random(cn)) * np.clip(fy / 8, 1, 3) ** .6
    at_ = np.stack([fx, fy, land(fx, fy) + .20 + .05 * g.random(cn)], 1)
    M = turn(g.random(cn) * TAU, .5 + .5 * g.random(cn)) * size[:, None, None]
    strew("petals", fv, ff, M, at_, mat("petals", rough=.6, ramp=[(0, "#ffffff"), (.7, "#ffffff"), (.72, "#ffb3c6"), (1, "#ff8fab")]), np.repeat(g.random(cn), len(fv)))
    bv, bf = shape("ball", sub=2)
    many("middles", bv, bf, at_ + [0, 0, .002], np.stack([size * .42, size * .42, size * .3], 1), mat("middle", "#ffc23d", .7), size * 0, True)
    # two or three clouds, made like the sea of clouds
    P, R = [], []
    for cx, cy, cz, s in ((-19, 62, 21, 4.6), (13, 74, 28, 3.6), (33, 66, 17, 3.0)):
        p = np.array([cx, cy, cz]) + g.normal(size=(16, 3)) * [1.25, .5, .16] * s
        r = s * (.42 + .42 * g.random(16)) * np.exp(-((p[:, 0] - cx) / (2.2 * s)) ** 2)
        d = g.normal(size=(16, 22, 3))
        d[..., 2] = np.abs(d[..., 2])
        d /= np.linalg.norm(d, axis=2, keepdims=True)
        P += [p, (p[:, None] + d * r[:, None, None] * .85).reshape(-1, 3)]
        R += [r, (r[:, None] * (.28 + .30 * g.random((16, 22)))).ravel()]
    P, R = np.concatenate(P), np.concatenate(R)
    bv, bf = shape("ball", sub=3)
    sail = many("clouds", bv, bf, P, np.stack([R * 2, R * 2, R * 1.6], 1), haze(mat("cloud", "#ffffff", 1, Subsurface_Weight=.3, Subsurface_Scale=1.0), "#dff1fa", 20, 160, .75), R * 0, True)
    sun(38, -58, 4.6, "#fff1d2", 1.0)
    camera((0, -.55, 1.55), (.3, 14, 2.75), 30)

    def at(now):
        reshape(grass, blades(now))
        sail.location = (1.2 * math.sin(TAU * now), 0, 0)
    return at


def balloons():
    """Hot-air balloons over hills, before the day gets warm."""
    reset()
    sky([(0, "#ffe3cf"), (.09, "#ffd0c4"), (.25, "#bcd3f0"), (.7, "#6ba4e2")], .95)
    g = np.random.default_rng(52)
    s = np.linspace(0, 1, 90)
    ang = s * np.pi * .80
    r = np.sin(ang) * (1 - .10 * smooth(.55, 1, s))
    z = np.cos(ang) * np.where(ang > np.pi / 2, 1.42, 1.0)
    gores, per = 20, 12
    v, f = turned(np.maximum(r, .004), z, gores * per)
    a = np.arctan2(v[:, 1], v[:, 0]) % TAU
    in_gore = (a / TAU * gores) % 1
    v[:, :2] *= (1 + .045 * np.sin(np.pi * in_gore) ** .7 * np.sin(np.pi * np.clip(np.repeat(s, gores * per), 0, 1)))[:, None]
    gore, row = np.floor(a / TAU * gores).astype(int), np.repeat(s, gores * per)
    sets = [["#ff6b5e", "#fff1e6", "#ff9f8a"], ["#2f6fd6", "#fff4ea", "#8ec5f2"], ["#7a4fd0", "#ffd2dd", "#b79af0"], ["#0f9a94", "#fff1e0", "#ff8a70"], ["#f04f7c", "#ffe2d8", "#ffb0a8"], ["#24408f", "#ff8f78", "#fff0e4"]]
    looks = [lambda: gore % 2, lambda: (np.floor(row * 9) % 3).astype(int), lambda: ((gore + np.floor(row * 10)) % 3).astype(int), lambda: np.where(np.abs(row - .42 - .07 * np.where(in_gore < .5, in_gore * 2, 2 - in_gore * 2)) < .08, 1, gore % 2 * 2), lambda: (gore % 4 // 2 * 2) - (gore % 4 == 3)]
    spots = [(-2.15, 6.6, 3.0, .92), (2.6, 9.5, 4.5, .95), (.35, 15, 3.4, .9), (5.6, 17, 3.1, .92), (-6.2, 19, 5.8, .95), (-1.9, 24, 5.9, .9), (3.4, 27, 7.4, .9), (9.6, 30, 6.2, .95), (-10.8, 33, 4.6, .95), (-4.3, 38, 4.0, .9), (1.4, 44, 4.6, .9), (13.5, 46, 8.8, 1), (7.0, 52, 4.4, .9), (-15.5, 50, 9.0, 1)]
    m = haze(painted("silk", .55, Sheen_Weight=.3), "#ffdccc", 16, 95, .85, .95)
    bas = haze(mat("basket", "#6b4636", .85), "#ffdccc", 16, 95, .85, .95)
    bv, bf = shape("box", r=.10, seg=3)
    out = []
    for i, (x, y, h, k) in enumerate(spots):
        o = mesh("balloon", v * k, f, m)
        c = np.array([lin(q) for q in sets[i % len(sets)]])
        tint(o, c[np.clip(looks[i % len(looks)](), 0, 2)])
        o.location, o.rotation_euler = (x, y, h), (0, 0, g.random() * TAU)
        b = many("basket", bv, bf, np.array([[0, 0, -1.93 * k]]), np.array([[.27, .27, .22]]) * k, bas, np.zeros(1), True)
        w = np.linspace(0, 1, 5)
        lines = np.array([[(sx * (.12 + .20 * q) * k, sy * (.12 + .20 * q) * k, (-1.83 + .72 * q) * k) for q in w] for sx in (-1, 1) for sy in (-1, 1)])
        ro = mesh("ropes", *tubes(lines, .006 * k, 5), bas)
        for q in (b, ro):
            q.parent = o
        out.append((o, (x, y, h), g.random() * TAU))
    ny, nx = 900, 1300
    Y = (2 + 118 * np.linspace(0, 1, ny) ** 1.4)[:, None] * np.ones(nx)
    X = np.linspace(-1, 1, nx)[None] * (Y * .8 + 6)
    z = (eroded(X * .055 + 2, Y * .055 + 5, 61, 8, .5) - .5) * 7.5 - 6.2 + 1.8 * np.sin(Y * .13 + X * .05) + np.maximum(Y - 24, 0) * .062
    land = haze(painted("hills", .95), "#ffd9c8", 14, 88, .95, .96)
    o = field("hills", X * 0, 1, 1, land)
    reshape(o, np.stack([X, Y, z], -1))
    tint(o, ramp(np.clip((z + 9.5) / 9 + (noise(X, Y, 63, 4) - .5) * .5, 0, 1), [(0, "#1f6a56"), (.42, "#3f9a68"), (.75, "#9cc678"), (1, "#f0d8a0")]))
    sun(17, -76, 4.2, "#ffd3a8", 1.5)
    camera((0, -2.2, 3.0), (.35, 14, 3.6), 36)

    def at(now):
        for o, p, ph in out:
            T = TAU * now + ph
            o.location = (p[0] + .12 * math.sin(T), p[1], p[2] + .16 * math.sin(T + 1))
            o.rotation_euler[1] = .02 * math.sin(T + 2)
    return at


SCENES.update({f.__name__: f for f in (peaks, clouds, rain, palms, floes, lanterns, forest, folds, rings, weave, bubbles, dahlia, arches, atoll, cabin, swell, keys, paint, meadow, balloons)})
