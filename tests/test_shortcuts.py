"""No key may do two things: Hyprland runs every bind that matches, so a new
shortcut on a taken key fires both (voice control once also closed the window)."""
import collections
import pathlib
import re

LUA = pathlib.Path(__file__).resolve().parents[1] / "desktop/hypr/hyprland.lua"


def test_every_shortcut_is_bound_once():
    keys = collections.Counter()
    for line in LUA.read_text().splitlines():
        m = re.search(r"\bhl\.bind\(\s*(mainMod\s*\.\.\s*)?\"([^\"]+)\"\s*,", line.split("--")[0])
        if m:
            combo = ("SUPER" if m[1] else "") + m[2]
            keys["+".join(sorted(combo.upper().replace(" ", "").split("+")))] += 1
    assert len(keys) > 50
    assert [k for k, n in keys.items() if n > 1] == []
