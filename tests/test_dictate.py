"""Voice typing: spoken layout commands become characters, and only an
explicit "press enter" at the very end sends the text."""
import importlib.machinery
import importlib.util
import os
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-dictate"


@pytest.fixture(scope="module")
def pd():
    loader = importlib.machinery.SourceFileLoader("mkos_dictate", str(SCRIPT))
    spec = importlib.util.spec_from_loader("mkos_dictate", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("heard, text, enter", [
    ("Please list files. New line. Then press Enter.", "Please list files.\nThen", True),
    ("Hello world. New paragraph. Second part", "Hello world.\n\nSecond part", False),
    ("git status, press enter.", "git status", True),
    ("Enter the room", "Enter the room", False),          # "enter" mid-sentence is just a word
    ("Type newline here", "Type\nhere", False),
    ("Hit enter", "", True),
    ("I will press enter later", "I will press enter later", False),
])
def test_shape(pd, heard, text, enter):
    assert pd.shape(heard) == (text, enter)


def test_silence_phrases_are_ignored(pd):
    assert "thank you." in pd.NOISE and "" in pd.NOISE


@pytest.fixture
def quiet(pd, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(SCRIPT.parents[5] / "voice"))
    for n in ("STATE", "PIDF", "WAV", "TASK"):
        monkeypatch.setattr(pd, n, str(tmp_path / n))
    monkeypatch.setattr(pd, "RUN", str(tmp_path))
    monkeypatch.setattr(pd, "note", lambda *a, **k: None)
    monkeypatch.setattr(pd, "is_ours", lambda pid: pid in (111, os.getpid()))
    did = []
    monkeypatch.setattr(pd, "stop_tasks", lambda: did.append("stop"))
    monkeypatch.setattr(pd, "tell", lambda t: did.append(("tell", t)) or True)
    monkeypatch.setattr(pd, "ask_ai", lambda t: did.append(("ask", t)) or ("Plan: x\n\n✓ x\n\nDone.", None))
    monkeypatch.setenv("MKOS_VOICE_QUIET", "1")
    return did


def test_speaking_during_a_task_changes_or_stops_it(pd, quiet):
    pd.show_task(pid=111, steps=["a"], at=0)
    pd.set_state("working", "control")
    pd.control("Use Wikipedia instead")
    assert quiet == [("tell", "Use Wikipedia instead")] and pd.read_state()["owner"] == "111" and pd.task_owner() == 111
    pd.control("Stop it.")
    assert quiet[-1] == "stop"


def test_a_new_request_when_no_task_is_at_work(pd, quiet):
    pd.set_state("working", "control")
    pd.control("Find the height of Everest and save it")
    assert quiet == [("ask", "Find the height of Everest and save it")] and pd.task_owner() == 0


def test_only_the_owner_ends_the_state(pd, quiet):
    pd.set_state("listening", "control", owner=222)
    assert not pd.mine()
    pd.set_state("working", "control")
    assert pd.mine()


@pytest.mark.parametrize("words, enough", [("stop", True), ("Stop it now", True), ("never mind", True), ("cancel the task", True),
                                           ("stop at the second result", False), ("cancel my order", False)])
def test_what_counts_as_enough(pd, words, enough):
    assert bool(pd.ENOUGH.fullmatch(words)) is enough
