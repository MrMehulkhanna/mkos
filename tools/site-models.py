#!/usr/bin/env python3
"""The website's “What can your PC run?”, worked out by mkos-models itself, so the page never promises something else.

    python3 tools/site-models.py        writes website/js/models.json
"""
import importlib.machinery
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
src = ROOT / "iso/airootfs/usr/local/bin/mkos-models"
loader = importlib.machinery.SourceFileLoader("mkos_models", str(src))
spec = importlib.util.spec_from_loader("mkos_models", loader)
mm = importlib.util.module_from_spec(spec)
loader.exec_module(mm)
mm.engine_version = lambda: ()                      # nothing on this PC may change the table
mm.is_installed = mm.is_covered = lambda *a: False
mm.making.missing = lambda which, of="": [*mm.making.SETS[which]["files"], "engine"]

VRAM, RAM = [0, 4, 6, 8, 12, 16, 24], [8, 16, 32, 64]
models, pcs = {}, {}


def note(mid: str) -> str:
    """A model's name and size, and those of its uncensored edition."""
    m = mm.by_id(mid)
    alt = mm.uncensored(m)
    models.setdefault(mid, [m["label"], m["size_gb"], alt["label"], alt["size_gb"]] if alt else [m["label"], m["size_gb"]])
    return mid


for v in VRAM:
    for r in RAM:
        hw = {"vram_gb": v, "ram_gb": r - 1, "cpu": "", "gpu_name": "", "disk_free_gb": 0}       # a “16 GB” PC reports 15
        rec = mm.recommendation(hw)
        jobs = [[note(p["id"]), mm.runs(mm.by_id(p["id"]), hw)[0] if v >= 3.5 else "cpu"] for p in rec["picks"]]
        # the biggest one from “More of the best open models” that still runs here
        can = [m for m in rec["more"] if m["level"] != "heavy" and "Just fits" not in m["runs"] and "a few words" not in m["runs"]]
        big = max(can, key=lambda m: m["size_gb"], default=None)
        pcs[f"{v}-{r}"] = {"jobs": jobs, "make": [[m["id"], m["alt"]["id"].removesuffix("-abliterated"), "heavy" if not m["good"] else "fast" if m["tried"] else "new"] for m in rec["makers"]], "big": [note(big["id"]), big["level"]] if big else None}
out = {"models": models, "jobs": [[p["title"], p["what"]] for p in rec["picks"]] + [[m["title"], m["what"]] for m in rec["makers"]],
       # the sizes from the list itself: what is on this disk must not make a download look smaller
       "makers": {k: [s["label"], mm.making.size_gb(k), k in mm.making.UNCENSORED] for k, s in mm.making.SETS.items()}, "pcs": pcs}
(ROOT / "website/js/models.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print(len(models), "models,", len(pcs), "PCs")
