"""The MKOS boot pictures, modelled and lit in Blender with the helpers of blender-wallpapers.py.

    blender -b -P tools/blender-boot.py -- OUTDIR [--size 1920x1080] [--samples 256]      → boot.png (16 bit)
    python3 tools/boot-pictures.py OUTDIR                                                  → the files MKOS ships

The MK stands on still black water. Its ring is a tube of light, the letters
are brushed metal lit only by that ring. The rest stays dark on purpose: the
boot menu writes its text over this picture.
"""
import importlib.util
import math
import pathlib

import bpy
import numpy as np

spec = importlib.util.spec_from_file_location("art", pathlib.Path(__file__).with_name("blender-wallpapers.py"))
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)

s = art.reset("#05070c", .25)
SCALE = 1.9
ring, m, k = art.mark_lines()


def tube(name, lines, width, material, y=0.0):
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", width, 12, True
    for pts in lines:
        p = c.splines.new("POLY")
        p.points.add(len(pts) - 1)
        for q, (px, pz) in zip(p.points, pts):
            q.co = (px * SCALE, y, pz * SCALE, 1)
    c.materials.append(material)
    o = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(o)
    # round ends and round corners, like the strokes of the mark
    for pts in lines:
        for px, pz in ((pts[0], pts[-1]) if len(pts) > 10 else pts):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=width, location=(px * SCALE, y, pz * SCALE))
            b = bpy.context.object
            bpy.ops.object.shade_smooth()
            b.data.materials.append(material)
            b.parent = o
    return o


def light(name, stops, power):
    """Light that changes colour across the picture (x), inside a clear skin."""
    g = bpy.data.materials.new(name)
    g.use_nodes = True
    n, l = g.node_tree.nodes, g.node_tree.links
    b = n["Principled BSDF"]
    geo, sep, mp, ramp = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeMapRange"), n.new("ShaderNodeValToRGB")
    mp.inputs["From Min"].default_value, mp.inputs["From Max"].default_value = -.45 * SCALE, .45 * SCALE
    e = ramp.color_ramp.elements
    while len(e) < len(stops):
        e.new(.5)
    for x, (at, col) in zip(e, stops):
        x.position, x.color = at, (*art.lin(col), 1)
    l.new(geo.outputs["Position"], sep.inputs[0])
    l.new(sep.outputs["X"], mp.inputs["Value"])
    l.new(mp.outputs["Result"], ramp.inputs[0])
    l.new(ramp.outputs[0], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = power
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b.inputs["Roughness"].default_value = .2
    return g


Z = .70
metal = art.mat("metal", "#dfe3ea", .36, Metallic=.75, Coat_Weight=.6, Coat_Roughness=.12)
def strokes(line):
    """Each straight piece on its own: a bent tube gets thin at its corners."""
    return [np.array(p) for p in zip(line[:-1], line[1:])]


parts = [tube("ring", [ring], .017, light("ringlight", [(0, "#2f6bff"), (.5, "#5b8dff"), (1, "#9a6bff")], 1.15), .10),
         tube("m", strokes(m), .032, metal), tube("k", strokes(k), .032, metal)]
for o in parts:
    o.location.z = Z

# still water, barely moving
nx = ny = 1000
x, y = np.meshgrid(np.linspace(-9, 9, nx), np.linspace(-7, 11, ny))
z = (art.noise(x * 2.2, y * 6, 61, 3) - .5) * .010 + .0025 * np.sin(np.hypot(x, y * 1.5) * 18) * np.exp(-np.hypot(x, y) * .6)
f = art.field("water", z, 18, 18, art.mat("water", "#04060a", .06, Specular_IOR_Level=.8))
f.location = (0, 2, 0)

# white light for the letters alone: the water must not mirror the lamps
only = bpy.data.collections.new("letters")
for o in parts[1:]:
    only.objects.link(o)
    for ball in o.children:
        only.objects.link(ball)
for at, size, power, col, tall in (((-2.4, -3.4, 3.2), 1.6, 150, "#e8eeff", None), ((2.8, 1.4, 2.6), .6, 130, "#ffffff", 2.0),
                                   ((-2.6, 1.4, 1.2), .5, 70, "#8fb0ff", 2.0), ((.4, -5, .2), 3, 22, "#9db8ff", .6)):
    art.area(at, (0, 0, Z), size, power, col, tall)
    bpy.context.collection.objects[-1].light_linking.receiver_collection = only
# the ring lights the letters from behind and the water below
art.camera((0, -7.6, .74), (0, 0, .27), 50)

s.render.image_settings.file_format, s.render.image_settings.color_depth = "PNG", "16"
s.view_settings.look = "AgX - High Contrast"
art.OUT.mkdir(parents=True, exist_ok=True)
s.render.filepath = str(art.OUT / "boot.png")
bpy.ops.render.render(write_still=True)
