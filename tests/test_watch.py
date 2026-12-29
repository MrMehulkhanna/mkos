"""Videos for a model that only knows pictures: what it gets to see and hear, and when a question is about them."""
import asyncio
import json
import shutil
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

import app as backend
from adapters.local.llama import TooLong
from core import auth, watch

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="no ffmpeg here")


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    d = tmp_path_factory.mktemp("clips")
    def make(name, *sources):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *sources, "-t", "6", str(d / name)], check=True)
        return str(d / name)
    if not shutil.which("ffmpeg"):
        return {}
    see, hear = ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=10"], ["-f", "lavfi", "-i", "sine=frequency=300"]
    return {"silent": make("silent.mp4", *see), "sound": make("sound.mp4", *see, *hear), "dir": d}


def looked(path, hear=None, share=1):
    async def go():
        return [x async for x in watch.watch(path, hear, share)]
    return asyncio.run(go())


@needs_ffmpeg
def test_a_clip_becomes_pictures_with_their_times(clips):
    steps = looked(clips["silent"])
    assert steps[0] == ("note", "Looking through 0:06 of video") and steps[-1][0] == "parts"
    parts = steps[-1][1]
    pics = [i for i, p in enumerate(parts) if p["type"] == "image_url"]
    assert 8 <= len(pics) <= 24 and all(parts[i - 1]["text"].startswith("<") for i in pics)
    assert parts[-1]["text"] == "It has no sound."


@needs_ffmpeg
def test_what_is_said_comes_with_its_time_and_nothing_is_made_up(clips):
    async def someone(wav): return [(2.0, 4.0, "The train leaves at five")]
    async def nobody(wav): return []
    async def broken(wav): raise RuntimeError("no speech model")
    last = lambda hear: looked(clips["sound"], hear)[-1][1][-1]["text"]
    assert "[0:02] The train leaves at five" in last(someone)
    assert last(nobody) == "Nobody speaks in it." and "is not known" in last(broken)


def test_a_file_that_is_no_video_says_so(tmp_path):
    (tmp_path / "x.mp4").write_text("hello")
    for f in (tmp_path / "x.mp4", tmp_path / "missing.mp4"):
        assert looked(str(f))[-1][0] == "error"


def test_long_speech_is_cut_by_what_it_costs_not_by_letters():
    english, hindi = "the train leaves at five " * 600, "ट्रेन पाँच बजे निकलती है " * 600
    a, b = watch._fit(english, 1800), watch._fit(hindi, 1800)
    assert len(a) > 2.5 * len(b) and a.endswith("no room for more.)") and watch._fit("short", 1800) == "short"


def test_half_the_pictures_keep_their_own_times():
    parts = [{"type": "text", "text": "A video"}]
    for n in range(8):
        parts += [{"type": "text", "text": f"<{n}.0 seconds>"}, {"type": "image_url", "n": n}]
    out = watch.thinner(parts)
    assert [p["n"] for p in out if p["type"] == "image_url"] == [0, 2, 4, 6]
    assert [p["text"] for p in out if p["type"] == "text"] == ["A video", "<0.0 seconds>", "<2.0 seconds>", "<4.0 seconds>", "<6.0 seconds>"]


@pytest.mark.parametrize("q,yes", [("and what is he wearing?", 1), ("what color is the ball?", 1), ("what is said at the end?", 1), ("what happens after 7 seconds?", 1),
                                   ("who is the prime minister of India?", 0), ("make it shorter", 0), ("how do I install that?", 0), ("when does the shop open?", 0), ("write a python script", 0)])
def test_only_a_question_about_the_picture_brings_it_back(q, yes):
    assert bool(watch.AGAIN.search(q)) == bool(yes)


def test_a_file_named_in_the_sentence_is_looked_at(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "Videos").mkdir(); f = tmp_path / "Videos/party.mp4"; f.touch()
    (tmp_path / "Pictures").mkdir(); g = tmp_path / "Pictures/old cat.jpg"; g.touch()
    assert watch.named("what happens in party.mp4?") == str(f) and watch.named('describe "old cat.jpg"') == str(g)
    assert watch.named("open party.mp4") == watch.named("move party.mp4 to Downloads") == watch.named("what is mp4?") == ""


# ── through the real endpoint ─────────────────────────────────────────────
class Eyes:
    """A model that remembers what it was shown; `room`: more pictures than this don't fit."""
    _loaded = None

    def __init__(self, room=99):
        self.room, self.seen = room, []

    async def run(self, req):
        n = sum(1 for p in req.images if not isinstance(p, dict) or p.get("type") == "image_url")
        if n > self.room:
            raise TooLong("too many")
        self.seen.append(n)
        yield f"I see {n}."


@pytest.fixture
def ask(monkeypatch):
    def start(room=99):
        eyes, talk = Eyes(room), f"w{time.time()}"
        monkeypatch.setattr(backend, "LOCAL", eyes)
        monkeypatch.setattr(backend, "_pick", lambda *a, **k: ({"model": "m", "mode": "LOCAL", "reason": "test", "task": "t", "provider": "local"}, eyes))
        monkeypatch.setattr(backend, "registry", lambda *a: [])
        monkeypatch.setattr(backend, "_shown", {})
        c = TestClient(backend.app, base_url="http://127.0.0.1:8778")
        def go(text, *files):
            return c.post("/api/ask", json={"message": text, "conversation_id": talk, "images": list(files)}, headers={"Authorization": "Bearer " + auth.token()}).text
        return go, eyes
    return start


@needs_ffmpeg
def test_a_video_is_watched_and_the_next_question_still_knows_it(ask, clips):
    go, eyes = ask()
    out = go("What happens here?", clips["silent"])
    assert "event: note" in out and "Looking through 0:06" in out and eyes.seen[0] >= 8
    go("and what color is it at the end?"); go("tell me a joke")
    assert eyes.seen[1] == eyes.seen[0] and eyes.seen[2] == 0
    first = backend._shown["at"]; go("who is in the video?")
    assert backend._shown["at"] == first                    # looking again doesn't make the quarter of an hour longer


@needs_ffmpeg
def test_a_model_with_little_room_gets_fewer_pictures_also_the_next_time(ask, clips):
    go, eyes = ask(room=6)
    assert "I see" in go("What happens here?", clips["silent"]) and eyes.seen[0] <= 6
    go("what is in the background?")
    assert eyes.seen[1] == eyes.seen[0]


def test_a_missing_file_is_said_before_a_model_can_make_something_up(ask):
    go, eyes = ask()
    assert "I can't find" in go("What is this?", "/nowhere/cat.jpg") and not eyes.seen


@needs_ffmpeg
def test_a_video_never_goes_to_the_picture_maker(ask, clips, monkeypatch):
    got = []
    monkeypatch.setattr(backend.maker, "wants", lambda text, images, conversation="": got.append((images, conversation)))
    ask()[0]("make it slower", clips["silent"])
    assert got == [([], "")]              # nor is it taken for a wish about the picture made before
