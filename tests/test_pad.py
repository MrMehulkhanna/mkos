"""The touchpad as a control: what counts as a slide along the edge, and what is left to the pointer."""
import importlib.machinery
import importlib.util
import os
import pathlib
import select
import struct
import subprocess
import sys
import time

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-pad"
W, H = 125.0, 72.0


@pytest.fixture
def mod():
    loader = importlib.machinery.SourceFileLoader("mkos_pad", str(TOOL))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_pad", loader)); loader.exec_module(m)
    return m


@pytest.fixture
def pad(mod):
    return mod.Pad(W, H)


def drag(pad, a, b, t=0.0, took=0.3, n=0, lift=True, steps=30):
    """One finger from a to b (millimetres) → everything that was said."""
    said = []
    for i in range(steps + 1):
        k = i / steps
        said += pad.take(t + took * k, {n: {"x": a[0] + (b[0] - a[0]) * k, "y": a[1] + (b[1] - a[1]) * k}})
    return said + (pad.take(t + took + 0.01, {n: None}) if lift else [])


def total(said, side):
    return sum(float(x.split()[2]) for x in said if x.startswith(f"slide {side} ") and x.split()[2][-1].isdigit())


@pytest.mark.parametrize("side,a,b,sign", [("left", (3, 60), (3, 20), 1), ("left", (2, 10), (4, 50), -1), ("right", (123, 60), (122, 30), 1), ("top", (30, 1), (80, 3), 1), ("top", (90, 2), (40, 2), -1)])
def test_a_slide_along_an_edge_is_heard(pad, side, a, b, sign):
    said = drag(pad, a, b)
    assert said[0] == f"slide {side} begin" and said[-1] == f"slide {side} end"
    assert 0.2 < sign * total(said, side) < 1.2
    assert drag(pad, a, b, t=5)[0] == f"slide {side} begin"             # and again


def test_slowly_is_finer(pad):
    fast, slow = (total(drag(pad, (3, 60), (3, 25), t=t, took=took), "left") for t, took in ((0, 0.15), (9, 0.85)))
    assert fast > slow * 1.2 > 0


@pytest.mark.parametrize("a,b,took", [
    ((60, 60), (60, 10), .3),       # in the middle: the pointer
    ((3, 40), (50, 30), .3),        # starts at the edge, goes inwards
    ((3, 40), (3, 37), .3),         # a thumb that rests and trembles
    ((3, 40), (3, 20), 4.0),        # … or creeps
    ((40, 70), (90, 70), .3),       # along the bottom
    ((12, 60), (3, 20), .3),        # starts inside
])
def test_everything_else_belongs_to_the_pointer(pad, a, b, took):
    assert drag(pad, a, b, took=took) == []


def test_a_second_finger_ends_it_until_all_are_up(pad):
    said = drag(pad, (3, 60), (3, 40), lift=False)
    assert pad.take(.4, {1: {"x": 60, "y": 40}}) == ["slide left end"]
    assert pad.take(.5, {1: None}) == [] and drag(pad, (3, 40), (3, 20), t=.6, lift=False) == []
    assert pad.take(2, {0: None}) == [] and drag(pad, (3, 60), (3, 40), t=3)[0] == "slide left begin" and said


def test_a_palm_does_nothing(pad):
    pad.take(0, {0: {"x": 3, "y": 60, "palm": True}})
    assert drag(pad, (3, 60), (3, 20)) == []


def test_switched_off_it_is_silent(pad):
    pad.edges = pad.corner = False
    assert drag(pad, (3, 60), (3, 20)) == [] and not pad.waits(0)
    pad.take(1, {0: {"x": 122, "y": 3}})
    assert pad.tick(3) == [] and not pad.waits(3)


def hold(pad, t, x=121, y=4):
    said = pad.take(t, {0: {"x": x, "y": y}})
    for i in range(1, 40):
        said += pad.tick(t + i * .03)
    return said + pad.take(t + 1.3, {0: None})


def test_holding_the_corner_opens_and_closes_the_control_pad(pad):
    said = hold(pad, 0)
    assert said[-2:] == ["hold 1", "on"] and [float(x.split()[1]) for x in said[:-1]] == sorted(float(x.split()[1]) for x in said[:-1])
    pad.ours = True
    assert pad.take(2, {0: {"x": 62.5, "y": 18}}) == ["down 0 0.5 0.25"]
    assert pad.take(2.1, {0: {"x": 75}}) == ["move 0 0.6 0.25"] and pad.take(2.2, {0: None}) == ["up 0"]
    said = hold(pad, 3)
    assert "off" in said and not any(x.startswith("slide") for x in said)


def test_a_tap_or_a_move_in_the_corner_is_not_a_hold(pad):
    pad.take(0, {0: {"x": 121, "y": 4}})
    assert pad.tick(.1) == [] and pad.take(.12, {0: None}) == []
    pad.take(1, {0: {"x": 121, "y": 4}}); pad.tick(1.5)
    assert pad.take(1.55, {0: {"x": 117, "y": 6}}) == [] and pad.tick(1.6) == ["hold 0"] and pad.tick(3) == [] and pad.take(3, {0: None}) == []
    assert drag(pad, (122, 5), (122, 40), t=5)[0] == "slide right begin"        # down from the corner is the right edge


def test_the_pointer_comes_back_by_itself(pad, mod):
    pad.turn(True, 0)
    assert pad.tick(mod.IDLE - 1) == [] and pad.tick(mod.IDLE + 1) == ["off"] and not pad.on


def test_fingers_before_the_change_of_hands_are_not_ours(pad):
    pad.take(0, {0: {"x": 60, "y": 30}})
    assert pad.turn(True, 0) == ["on"] and pad.take(.1, {0: {"x": 70}}) == [] and pad.take(.2, {0: None}) == []


# ── the whole program, fed through a pipe ─────────────────────────────────
def ev(t, kind, code, value):
    return struct.pack("qqHHi", int(t), int(t % 1 * 1e6), kind, code, value)


def frame(t, *rest):
    return b"".join(ev(t, 3, c, v) for c, v in rest) + ev(t, 0, 0, 0)


def heard(p):
    line = b""
    while not line.endswith(b"\n"):
        assert select.select([p.stdout], [], [], 5)[0], f"it said nothing after {line}"
        line += os.read(p.stdout.fileno(), 1)
    return line.decode().strip()


def test_the_program_speaks_and_listens(tmp_path):
    fifo = tmp_path / "pad"; os.mkfifo(fifo)
    p = subprocess.Popen([sys.executable, str(TOOL), f"--from={fifo}", "--size=125x72"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    f = os.open(fifo, os.O_WRONLY)
    try:
        assert heard(p) == "pad 125 72"
        t = time.time()
        os.write(f, frame(t, (0x2F, 0), (0x39, 7), (0x35, 90), (0x36, 60 * 32)))
        for i in range(1, 21):
            os.write(f, frame(t + i * .01, (0x36, (60 - 2 * i) * 32)))
        os.write(f, frame(t + .3, (0x39, -1)))
        said = []
        while not said or said[-1] != "slide left end":
            said.append(heard(p))
        assert said[0] == "slide left begin" and 0.4 < total(said, "left") < 1.2
        p.stdin.write(b"on\n"); p.stdin.flush()
        assert heard(p) == "on"
        os.write(f, frame(time.time(), (0x39, 8), (0x35, 2000), (0x36, 1152)))
        assert heard(p) == "down 0 0.5 0.5"
        os.write(f, frame(time.time(), (0x39, 9), (0x35, 1000)))        # another finger in its place, at the same height: that isn't said again
        assert (heard(p), heard(p)) == ("up 0", "down 0 0.25 0.5")
        os.write(f, frame(time.time(), (0x39, -1), (0x39, 10)))
        assert (heard(p), heard(p)) == ("up 0", "down 0 0.25 0.5")
        p.stdin.close()                                                 # the desktop ends: so does this
        assert p.wait(3) == 0
    finally:
        os.close(f); p.kill(); p.wait()
