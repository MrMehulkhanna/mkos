"""mkos-win: a window put on one side shares the screen with the others, instead
of floating over them (a Hyprland of dictionaries stands in for the real one)."""
import importlib.machinery
import importlib.util
import pathlib
import re

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-win"
MON = {"id": 0, "scale": 2, "width": 2880, "height": 1620, "transform": 0, "x": 0, "y": 0, "reserved": [0, 34, 0, 0]}


def window(address, at, size, floating=False, ws=1, **kw):
    return {"address": address, "at": at, "size": size, "floating": floating, "workspace": {"id": ws, "name": str(ws)} if ws else {"name": "special:minimized"}, "monitor": 0,
            "fullscreen": 0, "mapped": True, "hidden": False, **kw}


@pytest.fixture
def mw(monkeypatch):
    loader = importlib.machinery.SourceFileLoader("mkos_win", str(TOOL))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_win", loader)); loader.exec_module(mod)
    mod.windows, mod.sent = [], []
    monkeypatch.setattr(mod, "query", lambda what: {"clients": mod.windows, "monitors": [MON], "activewindow": mod.windows[0]}[what])
    monkeypatch.setattr(mod, "hypr", lambda *a: "str: dwindle\nset: true")

    def dispatch(what):
        mod.sent.append(what)
        moved = re.search(r'window\.move\(\{ workspace = (\d+),.*address:(\w+)', what)
        for w in mod.windows if moved else []:
            if w["address"] == moved[2]:
                w["workspace"] = {"id": int(moved[1]), "name": moved[1]}
    monkeypatch.setattr(mod, "dispatch", dispatch)
    return mod


def layouts(mw):
    return [re.search(r'layout\("(.*)"\)', x)[1] for x in mw.sent if ".layout(" in x]


def test_a_window_floating_over_a_full_width_one_goes_back_beside_it(mw):
    mw.windows = [window("0x1", [722, 39], [712, 767], floating=True), window("0x2", [7, 41], [1426, 762])]
    mw.snap("right", "0x1")
    assert any("float" in x and "disable" in x and "0x1" in x for x in mw.sent) and not any("enable" in x for x in mw.sent)
    assert layouts(mw)[0] == "movetoroot" and layouts(mw)[-1] == "splitratio 1.0000 exact"


def test_a_third_leaves_two_thirds_to_the_others(mw):
    mw.windows = [window("0x1", [7, 41], [710, 762]), window("0x2", [723, 41], [710, 762])]
    mw.snap("left3", "0x1")
    assert layouts(mw) == ["movetoroot", "splitratio 0.6667 exact"]
    mw.sent.clear(); mw.snap("right3", "0x1")
    assert layouts(mw) == ["movetoroot", "swapsplit", "splitratio 1.3333 exact"]


def test_a_window_alone_floats_on_its_side(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762]), window("0x9", [7, 41], [1426, 762], ws=2), window("0x8", [7, 41], [1426, 762], ws=0)]     # one elsewhere, one minimised
    mw.snap("left", "0x1")
    assert any("enable" in x for x in mw.sent) and not layouts(mw)


def test_a_dialog_someone_put_in_the_middle_is_left_alone(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762]), window("0x3", [400, 200], [500, 300], floating=True)]
    mw.snap("left", "0x1")
    assert not any("0x3" in x for x in mw.sent)


def test_two_big_windows_lying_over_each_other_share_too(mw):
    mw.windows = [window("0x1", [814, 41], [620, 777], floating=True), window("0x2", [5, 36], [801, 945], floating=True)]
    mw.snap("right", "0x1")
    assert sum("disable" in x for x in mw.sent) == 2 and "movetoroot" in layouts(mw)


def test_a_new_window_shares_with_a_snapped_one(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762]), window("0x2", list(mw.place("right", MON)[:2]), list(mw.place("right", MON)[2:]), floating=True)]
    mw.join("0x1")
    assert "movetoroot" in layouts(mw) and mw.sent[-1] == 'hl.dsp.focus({ window = "address:0x1" })'
    mw.sent.clear(); mw.windows[1]["at"] = [300, 300]
    mw.join("0x1")
    assert not mw.sent


def test_a_window_from_another_workspace_comes_beside_this_one(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762]), window("0x2", [7, 41], [1426, 762], ws=3)]
    real = mw.dispatch

    def dispatch(what):         # and both get smaller, as Hyprland makes them
        real(what)
        if ".move(" in what:
            mw.windows[0].update(size=[710, 762]); mw.windows[1].update(at=[723, 41], size=[710, 762])
    mw.dispatch = dispatch
    mw.beside("0x2", "0x1")
    move = next(x for x in mw.sent if ".move(" in x)
    assert "workspace = 1," in move and "0x2" in move and "follow = false" in move
    assert layouts(mw) == ["movetoroot", "splitratio 1.0000 exact"]                 # half each, the one in use keeps its side
    assert mw.sent[-1] == 'hl.dsp.focus({ window = "address:0x1" })'


def test_a_minimised_window_comes_back_beside_this_one(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762], fullscreen=1), window("0x2", [7, 41], [1426, 762], ws=0)]
    mw.beside("0x2")
    assert any(".move(" in x and "0x2" in x for x in mw.sent)
    assert any("fullscreen" in x and "0x1" in x for x in mw.sent)                   # a maximised window makes room


def test_a_window_is_never_put_beside_itself_or_a_closed_one(mw):
    mw.windows = [window("0x1", [7, 41], [1426, 762])]
    mw.beside("0x1"); mw.beside("0x1", "0x1"); mw.beside("0x99", "0x1")
    assert not mw.sent


def test_a_third_window_does_not_resize_the_other_two(mw):
    mw.windows = [window("0x1", [7, 41], [900, 762]), window("0x3", [913, 41], [520, 762]), window("0x2", [7, 41], [1426, 762], ws=2)]
    mw.beside("0x2", "0x1")
    assert any(".move(" in x for x in mw.sent) and not layouts(mw)


def test_on_an_empty_workspace_the_window_just_comes_here(mw, monkeypatch):
    mw.windows = [window("0x2", [7, 41], [1426, 762], ws=2)]
    here = {**MON, "focused": True, "activeWorkspace": {"id": 4, "name": "4"}}
    monkeypatch.setattr(mw, "query", lambda what: {"clients": mw.windows, "monitors": [here], "activewindow": {}}[what])
    mw.beside("0x2")
    assert mw.sent == ['hl.dsp.window.move({ workspace = 4, window = "address:0x2" })']


def test_side_by_side_and_stacked(mw):
    mw.turn("0x1")
    assert mw.sent == ['hl.dsp.focus({ window = "address:0x1" })', 'hl.dsp.layout("togglesplit")']
