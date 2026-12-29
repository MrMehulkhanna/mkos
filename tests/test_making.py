"""Pictures and videos: what a sentence asks for, and what the program is told."""
import importlib.util
import os
import pathlib

import pytest

LIB = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/lib/mkos/making.py"


@pytest.fixture
def mk(tmp_path, monkeypatch):
    monkeypatch.setenv("AIOS_HOME", str(tmp_path))
    spec = importlib.util.spec_from_file_location("making", LIB)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "SETTINGS", tmp_path / "settings.json")                # not the ones of whoever runs this
    return mod


@pytest.mark.parametrize("said,kind,prompt", [
    ("make a picture of a fox in the snow", "picture", "a fox in the snow"),
    ("Draw a cat wearing a hat.", "picture", "a cat wearing a hat"),
    ("Can you create a short video of waves at sunset?", "video", "waves at sunset"),
    ("please make me a wallpaper with mountains", "picture", "mountains"),
    ("make a logo for a tea shop", "picture", "logo of a tea shop"),
])
def test_understands_what_to_make(mk, said, kind, prompt):
    got = mk.wants(said)
    assert (got["kind"], got["prompt"]) == (kind, prompt)


@pytest.mark.parametrize("said", [
    "make a folder called pictures", "make a video call to Rahul", "make the picture bigger", "draw a conclusion from this", "create a picture folder in Documents",
    "play a video of cats", "make a note about the picture", "create a video player app", "what is a picture of dorian gray", "change my wallpaper", "open my pictures",
    "make the screen brighter", "find a picture of my dog", "make a list of videos",
])
def test_leaves_everything_else_alone(mk, said):
    assert mk.wants(said) is None


def test_length_and_shape_are_heard(mk):
    assert mk.wants("generate a 4 second video of a train")["seconds"] == 4
    assert mk.wants("make a tall picture of a lighthouse")["shape"] == "tall" and mk.wants("design a poster about clean water")["shape"] == "tall"


@pytest.mark.parametrize("listing,card", [
    ("Vulkan0\tIntel(R) Iris(R) Xe Graphics (RPL-P)\nVulkan1\tNVIDIA GeForce RTX 4050 Laptop GPU\nCPU\t13th Gen Intel(R)", "vulkan1"),
    ("Vulkan0\tAMD Radeon RX 7800 XT (RADV NAVI32)\nVulkan1\tAMD Radeon Graphics (RADV RAPHAEL)", "vulkan0"),
    ("Vulkan0\tIntel(R) UHD Graphics 620\nCPU\tx", "vulkan0"),
    ("Vulkan0\tIntel(R) UHD Graphics 770\nVulkan1\tIntel(R) Arc(TM) A750 Graphics", "vulkan1"),
    ("CPU\tx", "cpu"),
])
def test_takes_the_real_graphics_card(mk, listing, card):
    assert mk.pick_device(listing) == card


def test_what_the_program_is_told(mk):
    c = mk.command("video", "a; rm -rf ~", "/x/out.avi", "tall", "/x/me.jpg", 3, 7, "vulkan1")
    val = lambda k: c[c.index(k) + 1]
    assert val("-p") == "a; rm -rf ~"                       # one argument, never a shell line
    assert (int(val("--video-frames")) - 1) % 4 == 0 and val("-i") == "/x/me.jpg" and (val("-W"), val("-H")) == ("480", "832") and val("--backend") == "vulkan1"
    assert "-r" in mk.command("picture", "x", "/o.png", photo="/p.jpg") and "-r" not in mk.command("picture", "x", "/o.png")
    long = mk.command("video", "x", "/o.avi", seconds=99)
    assert int(long[long.index("--video-frames") + 1]) <= 5 * mk.FPS + 1


def test_models_are_copied_the_quick_way(mk):
    assert mk.env()["GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM"] == "1"      # without it: 477 s for a picture instead of 20


@pytest.mark.parametrize("on,polite", [("vulkan1", False), ("cpu", True)])
def test_steps_aside_only_when_the_processor_does_the_work(on, polite, tmp_path, monkeypatch):
    import importlib.machinery
    monkeypatch.setenv("AIOS_HOME", str(tmp_path)); monkeypatch.syspath_prepend(str(LIB.parent))
    loader = importlib.machinery.SourceFileLoader("mkos_make", str(LIB.parents[2] / "bin/mkos-make"))
    tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_make", loader)); loader.exec_module(tool)
    rc, said = tool.run(["python3", "-c", "import os; print('level', os.nice(0))"], 4, on)
    assert rc == 0 and f"level {os.nice(0) + 10 if polite else os.nice(0)}" in said


def test_file_names_are_plain(mk):
    assert mk.name_for("A red Fox, in the snow / ../etc") == "red-fox-snow-etc" and mk.name_for("लोमड़ी") == "untitled"


@pytest.fixture
def mm(tmp_path, monkeypatch):
    import importlib.machinery
    monkeypatch.setenv("AIOS_HOME", str(tmp_path))
    loader = importlib.machinery.SourceFileLoader("mkos_models_making", str(LIB.parents[2] / "bin/mkos-models"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_models_making", loader)); loader.exec_module(mod)
    for name, to in (("MODELS", "models"), ("DIR", "models/making"), ("SETTINGS", "settings.json")):
        monkeypatch.setattr(mod.making, name, tmp_path / to)
    return mod


def test_a_paused_download_is_counted_once_and_only_the_rest_needs_room(mm, tmp_path, monkeypatch, capsys):
    def put(to, gb):                                        # a file of that size which takes no space
        f = tmp_path / "models" / to; f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "wb") as out: out.truncate(int(gb * 1e9))

    def pc(disk=500.0): return {"vram_gb": 6.0, "ram_gb": 16, "disk_free_gb": disk, "gpu_name": "card", "cpu": ""}

    def begun():
        mm.cmd_recommend(pc(), as_json=True)
        return [(r["begun_gb"], r["alt"]["begun_gb"]) for r in json.loads(capsys.readouterr().out)["makers"]]
    model, text = (mm.making.SETS["make-pictures"]["files"][k][2] for k in ("model", "text"))
    assert begun() == [(0, 0), (0, 0)]
    put(model + ".part", 1.6)
    assert begun() == [(1.6, 1.6), (0, 0)]                  # both editions go on from the same file
    put(text + ".part", 1.0); put("making/video/umt5-xxl-encoder-Q4_K_M.gguf.part", 3.0)
    assert begun() == [(2.6, 1.6), (3.0, 3.0)]              # what reads the sentence is another one in each edition
    put(model, 2.6)                                         # done, and the part of it was left behind
    row = mm.makers(pc())[0]
    assert (row["get_gb"], row["begun_gb"]) == (2.8, 1.0) and row["alt"]["begun_gb"] == 0

    # still to come: 1.8 GB, and 2 stay free. The same when the download starts
    asked = []
    monkeypatch.setattr(mm, "fetch", lambda url, part: asked.append(url))
    for disk, room in ((3.6, True), (3.4, False)):          # in GiB
        assert mm.makers(pc(disk))[0]["room"] is room and not mm.makers(pc(disk))[0]["alt"]["room"]
        with pytest.raises(SystemExit): mm.download_maker("make-pictures", pc(disk))
        assert len(asked) == 1 and ("needs 4 GB" in capsys.readouterr().err) is not room

    for to in (text, "making/picture/flux2-vae.safetensors", "making/engine/sd/sd-cli"): put(to, 2.5)
    row = mm.makers(pc(1))[0]
    assert (row["installed"], row["get_gb"], row["begun_gb"], row["room"]) == (True, 0, 0, True)


# ── through the assistant ─────────────────────────────────────────────────
import asyncio
import json

from core import activity, maker


def ask(message, images=(), tool=None, monkeypatch=None):
    import app as backend

    async def all_():
        r = await backend.ask(backend.ChatRequest(message=message, images=list(images)))
        return [x async for x in r.body_iterator]
    return "".join(asyncio.run(all_()))


def test_without_the_model_it_says_what_is_missing(monkeypatch):
    monkeypatch.setattr(maker.making, "missing", lambda which: ["model", "engine"])
    got = ask("make a picture of a fox in the snow")
    assert "Image generation" in got and "2.6 GB" in got and "event: file" not in got


def fake(tmp_path, monkeypatch, body):
    t = tmp_path / "bin/mkos-make"; t.parent.mkdir(); t.write_text("#!/usr/bin/env python3\nimport sys, time\n" + body); t.chmod(0o755)
    monkeypatch.setattr(maker, "ROOT", tmp_path); monkeypatch.setattr(maker.making, "missing", lambda which: [])


def test_the_picture_comes_back_as_a_file(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, "print('step 1 of 4', flush=True); print('saved /tmp/' + sys.argv[-1].replace(' ', '-') + '.png')")
    got = ask("make a picture of a fox; rm -rf ~")
    assert 'event: file\ndata: {"path": "/tmp/a-fox;-rm--rf-~.png"}' in got and "step 1 of 4" in got


def test_a_failure_is_told_and_nothing_is_shown(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, "print('That did not work. There was not enough free memory.', file=sys.stderr); sys.exit(1)")
    got = ask("make a picture of a fox")
    assert "not enough free memory" in got and "event: file" not in got


def test_stop_ends_the_program(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, f"open({str(tmp_path / 'started')!r}, 'w').close(); time.sleep(8); open({str(tmp_path / 'late')!r}, 'w').close()")

    async def main():
        jid = activity.new_job("make", "x")

        async def go():
            return [x async for x in maker.run({"kind": "picture", "prompt": "x", "shape": "wide", "seconds": 3, "photo": ""}, jid)]
        t = asyncio.create_task(go())
        while not (tmp_path / "started").exists(): await asyncio.sleep(0.05)
        activity.cancel_job(jid)
        with pytest.raises(activity.Cancelled): await asyncio.wait_for(t, 5)
        await asyncio.sleep(0.2)
    asyncio.run(main())
    assert not (tmp_path / "late").exists()


@pytest.mark.parametrize("said,photos,kind", [("make it night", 1, "picture"), ("remove the car", 1, "picture"), ("animate this", 1, "video"),
                                              ("what is in this photo?", 1, None), ("remove the car", 0, None), ("make it night", 2, None)])
def test_a_photo_can_be_changed(said, photos, kind):
    got = maker.wants(said, ["/x/a.jpg", "/x/b.jpg"][:photos])
    assert (got and got["kind"]) == kind


def test_a_crash_while_closing_loses_nothing_but_half_a_file_is_never_kept(tmp_path):
    """Seen on an RTX 4050: "1/1 images saved", then a crash inside the graphics driver, and the finished picture was thrown away."""
    import importlib.machinery, importlib.util, os, struct, zlib
    loader = importlib.machinery.SourceFileLoader("mkos_make_whole", str(LIB.parents[2] / "bin/mkos-make"))
    make = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_make_whole", loader)); loader.exec_module(make)
    def part(k, d): return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    png = (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 80, 60, 8, 0, 0, 0, 0))
           + part(b"IDAT", zlib.compress(b"".join(b"\0" + os.urandom(80) for _ in range(60)))) + part(b"IEND", b""))
    full, half, clip = tmp_path / "full.png", tmp_path / "half.png", tmp_path / "clip.avi"
    full.write_bytes(png); half.write_bytes(png[:-20]); clip.write_bytes(b"RIFF" + (4000).to_bytes(4, "little") + b"AVI " + bytes(3996))
    said = "[I] 1/1 images saved"
    assert make.whole(full, 0, "") and make.whole(full, -11, said) and make.whole(full, -6, said)
    assert not make.whole(full, -11, "step 4") and not make.whole(full, 1, said) and not make.whole(full, -11, "0/1 images saved")
    assert not make.whole(half, -11, said) and not make.whole(half, 0, said) and not make.whole(tmp_path / "none.png", 0, said)
    assert make.whole(clip, -6, "save result video to 'x'") and not make.whole(clip, -6, "Failed to save result video to 'x'")
    clip.write_bytes(clip.read_bytes()[:3000]); assert not make.whole(clip, 0, "save result video to 'x'")


FOX = {"kind": "picture", "prompt": "a red fox in the snow", "shape": "wide", "seconds": 3, "path": "/x/fox.png"}


@pytest.mark.parametrize("said,prompt,photo,kind", [
    ("now make cat in snow", "cat in snow", "", "picture"), ("Now make a cat in the snow.", "a cat in the snow", "", "picture"), ("make a dog", "a dog", "", "picture"),
    ("draw one with two foxes", "two foxes", "", "picture"), ("the same but with a wolf", "a wolf", "", "picture"), ("what about a bear?", "a bear", "", "picture"),
    ("a white owl instead", "a white owl", "", "picture"), ("now make a cat on a roof", "a cat on a roof", "", "picture"), ("again", FOX["prompt"], "", "picture"),
    ("another one", FOX["prompt"], "", "picture"), ("make it night", "make it night", FOX["path"], "picture"), ("add a red hat", "add a red hat", FOX["path"], "picture"),
    ("now make the fox blue", "now make the fox blue", FOX["path"], "picture"), ("remove the tree", "remove the tree", FOX["path"], "picture"),
    ("animate it", "animate it", FOX["path"], "video"), ("make it walk", "make it walk", FOX["path"], "video"),
])
def test_what_is_said_right_after_a_picture(mk, said, prompt, photo, kind):
    got = mk.follow(said, FOX)
    assert got and (got["prompt"], got["photo"], got["kind"]) == (prompt, photo, kind)
    assert mk.follow(said, None) is None                                             # and only then


@pytest.mark.parametrize("said", [
    "make a folder called Trips", "make a note about milk", "add milk to the list", "turn it off", "turn off wifi", "make it louder", "change my wallpaper", "set it as wallpaper", "nice", "thank you",
    "make a list of films", "make me a poem about snow", "make the screen brighter", "remove the file", "open firefox", "what is the weather", "where is it saved?", "give me a summary", "make sure it is saved",
    "turn on bluetooth", "why is my PC slow right now?", "create a python script that sorts numbers", "add an event tomorrow", "change the volume to 40", "try to open the browser", "show me my files",
])
def test_the_pc_is_never_mistaken_for_a_picture(mk, said):
    assert mk.follow(said, FOX) is None


def test_the_other_word_order(mk):
    assert mk.wants("make a cat in snow picture")["prompt"] == "cat in snow" and mk.wants("now make me a sunset video")["kind"] == "video"
    assert mk.wants("make a folder for every picture") is None and mk.wants("create a list of every photo") is None


def test_a_conversation_remembers_its_own_picture_only(tmp_path):
    f = tmp_path / "fox.png"; f.write_bytes(b"x")
    maker.remember("a", {k: v for k, v in FOX.items() if k != "path"}, str(f))
    assert maker.wants("now make cat in snow", [], "a")["prompt"] == "cat in snow" and maker.wants("now make cat in snow", [], "b") is None
    f.unlink()
    assert maker.wants("make it night", [], "a") is None


@pytest.mark.parametrize("said,kind,prompt", [
    ('"make a picture of a panda in the snow', "picture", "a panda in the snow"), ("“Make a picture of a panda.”", "picture", "a panda"), ("mkae a pictre of a panda", "picture", "a panda"),
    ("ok so could u now make one more picture of a panda", "picture", "a panda"), ("genrate a vedio of waves", "video", "waves"), ("make pic of a dog", "picture", "a dog"),
])
def test_strays_and_slips_of_the_fingers(mk, said, kind, prompt):
    got = mk.wants(said)
    assert (got["kind"], got["prompt"]) == (kind, prompt)


@pytest.mark.parametrize("said", ["how do i make a picture of a cat", "he told me to make a picture of a cat", "make a photon of light", "create a marker of love", "make a list of images of cats", "don't make a picture of it"])
def test_but_not_everything_with_a_picture_in_it(mk, said):
    assert mk.wants(said) is None


def test_a_picture_nobody_made_is_put_right():
    """Seen with a small model: “A picture of a panda in the snow has been made.”"""
    assert "nothing was made" in maker.boast("so make the panda", "A picture of a panda in the snow has been made.") and maker.boast("draw it", "I've created an image of a panda for you!")
    assert not maker.boast("who painted it?", "The picture was made in 1503 by Leonardo.") and not maker.boast("make a poem", "Snow falls on the panda.")


def test_the_model_picked_in_the_list_makes_what_is_written(tmp_path):
    f = tmp_path / "fox.png"; f.write_bytes(b"x")
    maker.remember("p", {k: v for k, v in FOX.items() if k != "path"}, str(f))
    def ask(text, images=(), talk="none", make="picture"):
        j = maker.chosen(text, list(images), talk, make); return j["kind"], j["prompt"], j["photo"]
    assert ask("panda in snow") == ("picture", "panda in snow", "") and ask("waves", make="video") == ("video", "waves", "")
    assert ask("make it night", talk="p") == ("picture", "make it night", str(f)) and ask("now make a cat", talk="p", make="video") == ("video", "a cat", "")
    assert ask("make a video of waves") == ("video", "waves", "") and ask("add snow", ["/x/me.jpg"]) == ("picture", "add snow", "/x/me.jpg")


def test_a_strong_pc_gets_the_bigger_video_model_and_uses_what_is_here(mk, monkeypatch, tmp_path):
    monkeypatch.setattr(mk, "FOUND", tmp_path / "found.json")
    assert mk.suits("video", 15.6, 31) == "make-videos-ltx" and mk.suits("video", 15.6, 15) == mk.suits("video", 6, 31) == mk.suits("video", 0, 7) == "make-videos"
    assert mk.best("video") == "make-videos"
    mk.FOUND.write_text('{"makers": {"video": "make-videos-ltx"}}')
    assert mk.best("video") == "make-videos-ltx"                                    # nothing here yet: the one recommended
    monkeypatch.setattr(mk, "missing", lambda which, of="": [] if which == "make-videos" else ["model"])
    assert mk.best("video") == "make-videos"                                        # the smaller one is here: it is used, not refused
    cmd = mk.command("video", "x", "/o.avi", "wide", "", 3, 1, "vulkan0", "standard", "make-videos-ltx")
    at = lambda k: cmd[cmd.index(k) + 1]
    assert int(at("--video-frames")) % 8 == 1 and int(at("-W")) % 32 == int(at("-H")) % 32 == 0 and "--audio-vae" in cmd
    assert len(at("--sigmas").split(",")) == int(at("--steps")) + 1


def test_who_chose_uncensored_gets_the_video_model_that_refuses_nothing(mk, monkeypatch):
    monkeypatch.setattr(mk, "missing", lambda which, of="": [])                     # both are here
    assert mk.best("video") == "make-videos-ltx"
    monkeypatch.setattr(mk, "uncensored", lambda: True)
    assert mk.best("video") == "make-videos" and "make-videos-ltx" not in mk.UNCENSORED        # its licence forbids that


def test_a_small_card_works_in_pieces(mk, monkeypatch, tmp_path):
    monkeypatch.setattr(mk, "FOUND", tmp_path / "found.json")
    for vram, limit in ((4.0, "3.3"), (6.0, None), (0, None)):
        mk.FOUND.write_text(f'{{"vram_gb": {vram}}}')
        cmd = mk.command("video", "x", "/o.avi", on="vulkan0")
        assert (cmd[cmd.index("--max-vram") + 1] if "--max-vram" in cmd else None) == limit
