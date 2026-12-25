"""Turns the Blender render into the pictures MKOS ships: glow, sizes, no bands in the dark.

    python3 tools/boot-pictures.py RENDERDIR [--preview]
"""
import pathlib
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARE = ROOT / "iso/airootfs/usr/share/mkos"
src = pathlib.Path(sys.argv[1])


def load(path):
    """16-bit PNG → float RGB (Pillow would cut it to 8 bits)."""
    w, h = Image.open(path).size
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<u2").reshape(h, w, 3).astype(np.float32) / 65535


def blur(a, r):
    """Gaussian blur through the frequency domain, with a dark margin so nothing wraps round."""
    m = int(r * 3) + 1
    b = np.pad(a, ((m, m), (m, m), (0, 0)))
    fy, fx = np.fft.fftfreq(b.shape[0])[:, None], np.fft.rfftfreq(b.shape[1])[None]
    g = np.exp(-2 * (np.pi * r) ** 2 * (fy ** 2 + fx ** 2))[..., None]
    out = np.fft.irfft2(np.fft.rfft2(b, axes=(0, 1)) * g, s=b.shape[:2], axes=(0, 1))
    return out[m:-m, m:-m].astype(np.float32)


def picture(img, base=(5, 7, 12)):
    h, w, _ = img.shape
    bright = np.clip(img - .25, 0, 1)
    out = img + blur(bright, h * .008) * .35 + blur(bright, h * .035) * .7 + blur(bright, h * .14) * 1.1
    base = np.array(base, np.float32) / 255
    out = base + out * (1 - base)
    # the water fades out where the boot menu begins
    fade = np.clip((.78 - np.linspace(0, 1, h)) / .2, 0, 1)[:, None, None]
    out = base + (out - base) * fade * fade * (3 - 2 * fade)
    return np.clip(out, 0, 1)


def save(img, path, **kw):
    black = img.max(-1, keepdims=True) > 0
    noise = black * np.random.default_rng(277).triangular(-1, 0, 1, img.shape)      # dither: no bands in the dark
    Image.fromarray(np.clip(img * 255 + noise * .5 + .5, 0, 255).astype(np.uint8)).save(path, **kw)


def fit(img, w, h):
    """Scaled to the height, middle cut out."""
    s = max(h / img.shape[0], w / img.shape[1])
    size = (round(img.shape[1] * s), round(img.shape[0] * s))
    a = np.stack([np.asarray(Image.fromarray(img[..., i]).resize(size, Image.LANCZOS)) for i in range(3)], -1)
    x, y = (a.shape[1] - w) // 2, (a.shape[0] - h) // 2
    return a[y:y + h, x:x + w]


full = picture(load(src / "boot.png"))
if "--preview" in sys.argv:
    save(full, src / "preview.png")
    sys.exit()
save(fit(full, 1920, 1080), SHARE / "boot-1080.png", optimize=True)
save(fit(full, 1920, 1080), SHARE / "grub-theme/background.png", optimize=True)
save(fit(full, 640, 480), SHARE / "boot-640.png", optimize=True)
save(full, ROOT / "docs/screenshots/boot.webp", quality=88, method=6)

# shown by the kernel image itself, in the middle of a black screen: the mark
# alone on pure black, so its edges cannot be seen
h, w, _ = full.shape
part = picture(load(src / "boot.png"), (0, 0, 0))[int(h * .09):int(h * .585), int(w * .36):int(w * .645)]
ph, pw, _ = part.shape
y, x = np.mgrid[-1:1:ph * 1j, -1:1:pw * 1j]
edge = np.clip((1 - np.maximum(abs(x), abs(y))) / .12, 0, 1)[..., None]
small = fit(part * edge, 340, round(340 * ph / pw))
save(small, SHARE / "splash-mk.bmp")

# the soft box behind the chosen line of the boot menu, cut into the nine
# parts GRUB wants; the other lines get the same nine, empty, so that no line
# jumps when it is chosen
r, up = 8, 8
n = 2 * r + 4
box = Image.new("RGBA", (n * up, n * up))
ImageDraw.Draw(box).rounded_rectangle((0, 0, n * up - 1, n * up - 1), r * up, fill=(122, 162, 247, 46), outline=(122, 162, 247, 190), width=int(1.4 * up))
box = box.resize((n, n), Image.LANCZOS)
cuts = [(0, r), (r, n - r), (n - r, n)]
for v, (y0, y1) in zip("ncs", cuts):
    for u, (x0, x1) in zip("wce", cuts):
        part = v + u if "c" not in v + u else (v + u).replace("c", "") or "c"
        cut = box.crop((x0, y0, x1, y1))
        cut.save(SHARE / f"grub-theme/select_{part}.png")
        Image.new("RGBA", cut.size).save(SHARE / f"grub-theme/item_{part}.png")
