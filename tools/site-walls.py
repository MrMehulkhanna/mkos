#!/usr/bin/env python3
"""Fill the wallpaper gallery of the website (website/wallpapers/) from the finished pictures.

    python3 tools/site-walls.py [--models DIR]

For every scene in LIST: a web picture and a small one from desktop/wallpapers, a short clip of the ones that move, the
bare model from DIR (blender -b -P tools/blender-wallpapers.py -- DIR --size 1920x1080 --samples 32 --model), and the tile
in index.html. The tiles stand in the order of their colours, so the wall reads as one gradient.
"""
import html
import json
import math
import pathlib
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
WALLS, OUT, PAGE = ROOT / "desktop/wallpapers", ROOT / "website/assets/walls", ROOT / "website/wallpapers/index.html"
# scene: accent, background for the page, and what is in the picture (for people who can't see it)
LIST = {
    "terraces": ("#ff9166", "#1c0f26", "The MKOS mark carved into layers of coral and violet terraces"),
    "pins": ("#6ea8ff", "#071430", "The MKOS mark standing up from a field of small blue pins"),
    "ribbons": ("#a78bff", "#0f0a2a", "Ribbons of violet and blue folding over each other"),
    "silk": ("#5fd6a8", "#04170f", "Green silk in deep folds"),
    "dunes": ("#f59a5b", "#210d0a", "Orange sand dunes in low sun"),
    "city": ("#ffb68a", "#10102c", "A small city of blocks with warm windows at dusk"),
    "glass": ("#f0688a", "#1a0c22", "The MKOS mark in thick pink and violet glass"),
    "beads": ("#5fd9cf", "#03171d", "Turquoise beads rolling in waves"),
    "moon": ("#a9b8e8", "#07090f", "A cratered moon, half in shadow"),
    "monolith": ("#ff8d74", "#0a0a14", "A dark slab with a glowing MKOS mark, standing in still water"),
    "peaks": ("#ff9d80", "#12101f", "Snowy mountains in the first light of the day"),
    "clouds": ("#f2a3bd", "#1b1430", "A sea of soft clouds under a pink sky"),
    "rain": ("#7fb6e6", "#070f1c", "Rain on a window with city lights behind it"),
    "palms": ("#f2a58a", "#21120f", "A palm leaf and its shadow on a peach wall"),
    "floes": ("#79cbe0", "#04161f", "Ice floes drifting on a dark sea, seen from above"),
    "lanterns": ("#ff9468", "#0c0926", "Paper lanterns rising over a lake at night"),
    "forest": ("#8fc7c0", "#061413", "A pine forest disappearing into fog"),
    "folds": ("#ff7f8c", "#1c0a24", "Folded paper from peach through magenta to blue"),
    "rings": ("#a3b6f2", "#08080d", "A pale banded planet with wide rings"),
    "weave": ("#58c1a6", "#0a1715", "Thick wool, woven in green, coral and white"),
    "bubbles": ("#93a6ff", "#070d2a", "Soap bubbles with rainbow skins, floating in the dark"),
    "dahlia": ("#ff7a70", "#1d0a12", "A dahlia with hundreds of petals, seen from above"),
    "arches": ("#ffa27a", "#1d1016", "A red walkway with arches open to the sea"),
    "atoll": ("#5cc8e8", "#041c2a", "A ring of islands in clear shallow water"),
    "cabin": ("#ffb070", "#0a0f20", "A cabin with lit windows in the snow"),
    "swell": ("#f58aa8", "#0d0924", "The sun going down over a heavy sea"),
    "keys": ("#ff9a88", "#1f1420", "A keyboard in soft white plastic with one coral key"),
    "paint": ("#57c5c9", "#0a0f28", "Thick wet paint in blue, coral and white"),
    "meadow": ("#8bd06c", "#08180d", "A meadow full of flowers under small round clouds"),
    "balloons": ("#ff9079", "#101a24", "Hot-air balloons over green hills in the morning"),
}


def newer(a, b):
    return not b.exists() or a.stat().st_mtime > b.stat().st_mtime


def oklab(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    lms = np.cbrt(c @ np.array([[.4122214708, .2119034982, .0883024619], [.5363325363, .6806995451, .2817188376], [.0514459929, .1073969566, .6299787005]]))
    return lms @ np.array([[.2104542553, 1.9779984951, .0259040371], [.7936177850, -2.4285922050, .7827717662], [-.0040720468, .4505937099, -.8086757660]])


def look(small):
    """Where the picture stands on the wall: by the hue that is most in it; the grey ones last, dark to light."""
    lab = oklab(np.asarray(small.convert("RGB").resize((64, 36), Image.LANCZOS)).reshape(-1, 3))
    c = np.hypot(lab[:, 1], lab[:, 2])
    a, b = (lab[:, 1] * c).sum(), (lab[:, 2] * c).sum()
    return float(lab[:, 0].mean()), float(math.hypot(a, b) / (c.sum() + 1e-6)), (math.degrees(math.atan2(b, a)) + 360) % 360


models = pathlib.Path(sys.argv[sys.argv.index("--models") + 1]) if "--models" in sys.argv else None


def pictures(k):
    """The web files of one wallpaper, made again only when its picture is newer."""
    src, big, small, clip, model = WALLS / f"mk-{k}.jpg", OUT / f"{k}.webp", OUT / f"{k}-s.webp", OUT / f"{k}-s.mp4", OUT / f"{k}-m.webp"
    if newer(src, big):
        im = Image.open(src).convert("RGB")
        im.resize((2200, 1238), Image.LANCZOS).save(big, quality=80, method=6)
        im.resize((560, 315), Image.LANCZOS).save(small, quality=78, method=6)
    live = WALLS / f"live/live-mk-{k}.mp4"
    if live.exists() and newer(live, clip):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-threads", "3", "-i", str(live), "-an", "-vf", "scale=640:360:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip)], check=True)
    if models and (models / f"model-{k}.jpg").exists() and newer(models / f"model-{k}.jpg", model):
        Image.open(models / f"model-{k}.jpg").convert("L").resize((1600, 900), Image.LANCZOS).save(model, quality=62, method=6)


here = {k: v for k, v in LIST.items() if (WALLS / f"mk-{k}.jpg").exists()}
with ThreadPoolExecutor(4) as pool:
    list(pool.map(pictures, here))
known = ROOT / "website/wallpapers/models.json"
facts = json.loads(known.read_text()) if known.exists() else {}
if models and (models / "holds.txt").exists():
    facts.update({m[1]: int(m[2]) for m in re.finditer(r"^HOLDS (\w+) (\d+) \d+$", (models / "holds.txt").read_text(), re.M)})
tiles = []
for k, (acc, wash, alt) in here.items():
    small, src, live = OUT / f"{k}-s.webp", WALLS / f"mk-{k}.jpg", WALLS / f"live/live-mk-{k}.mp4"
    light, _, hue = look(Image.open(small))
    lab = oklab(np.asarray(Image.open(small).convert("RGB").resize((64, 36))).reshape(-1, 3))
    grey = float(np.hypot(lab[:, 1], lab[:, 2]).mean()) < .028
    tiles.append((grey, light if grey else (hue - 340) % 360, k, acc, wash, alt, light > .62, live.exists(), src.stat().st_size, live.stat().st_size if live.exists() else 0))
tiles.sort()
row = '<li data-id="{k}" data-acc="{acc}" data-wash="{wash}" data-tone="{tone}"{move} data-mb="{mb}" data-faces="{faces}"><a href="full/mk-{k}.jpg"><img src="../assets/walls/{k}-s.webp" alt="{alt}" width="560" height="315" loading="lazy"><span>{name}</span></a></li>'
text = "\n".join(row.format(k=k, acc=acc, wash=wash, tone="light" if li else "dark", move=f' data-live="{lb / 1e6:.0f}"' if mv else "", mb=f"{b / 1e6:.1f}", faces=facts.get(k, 0) if (OUT / f"{k}-m.webp").exists() else 0, alt=html.escape(alt, True), name=k.capitalize()) for _, _, k, acc, wash, alt, li, mv, b, lb in tiles)
s = PAGE.read_text()
s = re.sub(r"(<!-- tiles -->\n).*?(\n<!-- /tiles -->)", lambda m: m[1] + text + m[2], s, flags=re.S)
PAGE.write_text(s)
(ROOT / "website/js/walls.js").write_text("// from tools/site-walls.py: the wallpapers that came after the first ten\nObject.assign(MKOS.WALLS, " + json.dumps({k: [k.capitalize(), v[0], v[1]] for k, v in list(here.items())[10:]}, separators=(",", ":")) + ");\nMKOS.ORDER = " + json.dumps([t[2] for t in tiles], separators=(",", ":")) + ";\n")
known.write_text(json.dumps(facts, separators=(",", ":")))
print(len(tiles), "wallpapers:", " ".join(t[2] for t in tiles))
print("light:", " ".join(t[2] for t in tiles if t[6]), "· moving:", sum(t[7] for t in tiles))
