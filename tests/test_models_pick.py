"""One model per kind of work, sized for the PC: `mkos-models recommend`."""
import importlib.machinery
import importlib.util
import json
import pathlib

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-models"


@pytest.fixture
def mm(tmp_path, monkeypatch):
    monkeypatch.setenv("AIOS_HOME", str(tmp_path))
    (tmp_path / "models").mkdir(exist_ok=True)
    loader = importlib.machinery.SourceFileLoader("mkos_models", str(TOOL))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_models", loader))
    loader.exec_module(mod)
    monkeypatch.setattr(mod.making, "MODELS", tmp_path / "models"); monkeypatch.setattr(mod.making, "DIR", tmp_path / "models/making")
    monkeypatch.setattr(mod.making, "SETTINGS", tmp_path / "settings.json")
    return mod


def pc(vram=0.0, ram=16, disk=500.0):
    return {"vram_gb": vram, "ram_gb": ram, "disk_free_gb": disk, "gpu_name": "card" if vram else "", "cpu": ""}


@pytest.mark.parametrize("vram,ram,every,code", [            # one model chats, does tasks and looks at pictures and videos
    (0,    3,  "qwen3-1.7b",    "qwen3-1.7b"),             # old PC, 4 GB of memory: seeing takes a second small one
    (0,    15, "qwen3.5-4b",    "qwen3.5-4b"),             # no graphics card
    (0.5,  7,  "qwen3.5-4b",    "qwen3.5-4b"),             # graphics inside the processor
    (4.0,  7,  "qwen3.5-4b",    "qwen3.5-4b"),
    (5.7,  7,  "qwen3.5-9b",    "qwen3.5-9b"),             # too little memory for the big one
    (5.7,  15, "qwen3.5-9b",    "qwen3.6-35b-a3b"),        # shared between card and memory
    (10.0, 31, "qwen3.5-9b",    "qwen3.6-35b-a3b"),
    (11.9, 11, "qwen3.5-9b",    "qwen3.5-9b"),             # a good card in a PC with little memory
    (15.9, 31, "qwen3.8-27b",   "qwen3.8-27b"),
    (23.9, 62, "qwen3.8-27b",   "qwen3-coder-30b"),
])
def test_the_pick_fits_the_pc(mm, vram, ram, every, code):
    picks = {p["kind"]: p["id"] for p in mm.recommendation(pc(vram, ram))["picks"]}
    sees = "qwen3-vl-2b" if every == "qwen3-1.7b" else every
    assert picks == {"chat": every, "code": code, "pictures": sees, "videos": sees}


# GiB on a 6 GB card while it looks at a video of 24 pictures, 28 Dec 2026
MEASURED = {"qwen3.5-9b": 5.42, "qwen3.5-9b-abliterated": 5.42}


def room_for(m, card):
    """On the card alone, or, for a model that says how much memory it needs, on both with 5 GB left for everything else."""
    return MEASURED.get(m["id"], m["size_gb"] / 1.074 + 0.8) <= (card if not m.get("ram_gb") else card + m["ram_gb"] - 5)


def test_every_pick_leaves_room_next_to_the_model(mm):
    for _, _, tiers, small in mm.KINDS.values():
        assert mm.by_id(small)
        for need, mid in tiers:
            if need:
                assert room_for(mm.by_id(mid), need), mid


def test_models_that_never_refuse_are_not_recommended(mm):
    assert all(mm.by_id(mid)["censored"] for _, _, tiers, small in mm.KINDS.values() for mid in [small, *(m for _, m in tiers)])


def on_disk(mm, mid):
    """What a finished download of this model leaves behind (empty files of the right size)."""
    m = mm.by_id(mid); d = mm.MODELS / mid; d.mkdir()
    extra = m.get("extra", [])
    for f, size in [(m["file"], (m["size_gb"] - 0.8 * bool(extra)) * 1e9), *((mm.local_name(f), 0.8e9) for f in extra)]:
        with open(d / f, "wb") as x:
            x.truncate(int(size))
    role, quality = mm.role_of(m)
    (d / "mkos-model.json").write_text(json.dumps({"role": role, "quality": quality, "suits": mm.suits(m), "id": mid,
        "label": m.get("label", mid), "tags": m["tags"], "censored": m["censored"], "vision": "vision" in m["tags"], "desc": m["desc"]}))


@pytest.mark.parametrize("vram,ram", [(0, 3), (0, 15), (4, 7), (5.7, 15), (8, 15), (11.9, 31), (23.9, 62)])
def test_every_suggestion_also_comes_uncensored_and_fits_too(mm, vram, ram):
    for p in mm.recommendation(pc(vram, ram))["picks"]:
        std, alt = mm.by_id(p["id"]), mm.by_id(p["alt"]["id"])
        assert std["censored"] and not alt["censored"] and alt["id"].startswith(std["id"])
        assert bool(std.get("extra")) == bool(alt.get("extra"))
        need = next((n for n, mid in mm.KINDS[p["kind"]][2] if mid == std["id"]), 0)
        assert not need or room_for(alt, need), alt["id"]


# ── making pictures and videos ────────────────────────────────────────────
def test_making_is_offered_with_its_whole_size_and_says_when_it_is_there(mm):
    a, b = mm.recommendation(pc(5.7))["makers"]
    assert (a["id"], b["id"]) == ("make-pictures", "make-videos") and not a["installed"] and a["good"] and a["room"]
    assert a["size_gb"] == round(sum(x[3] for x in mm.making.SETS["make-pictures"]["files"].values()), 1)
    assert not mm.recommendation(pc(0))["makers"][1]["good"] and not mm.recommendation(pc(5.7, disk=9))["makers"][1]["room"]


def test_making_counts_a_reader_that_is_there_already(mm, tmp_path, monkeypatch):
    whole = mm.recommendation(pc(5.7))["makers"][0]["size_gb"]
    f = tmp_path / "models/qwen3-4b/Qwen3-4B-Q4_K_M.gguf"; f.parent.mkdir(parents=True)
    with open(f, "wb") as x: x.truncate(2_500_000_000)
    assert mm.making.missing("make-pictures") == ["model", "vae", "engine"]
    assert mm.recommendation(pc(5.7))["makers"][0]["size_gb"] == round(whole - 2.5, 1)
    assert mm.is_installed(mm.by_id("qwen3-4b"))           # and it is the chat model of that name


def test_making_pictures_comes_in_both_editions_and_uses_the_one_that_is_here(mm, tmp_path):
    mk, settings = mm.making, tmp_path / "settings.json"
    text = lambda of: mk.files("make-pictures", of)["text"]
    a, b = mm.recommendation(pc(5.7))["makers"]
    assert a["alt"]["id"] == "make-pictures-abliterated" and a["alt"]["label"].endswith("Uncensored") and b["alt"]["same"]
    assert text("uncensored")[:2] == tuple(mm.by_id("qwen3-4b-abliterated")[k] for k in ("repo", "file")) and text("standard")[:2] == tuple(mm.by_id("qwen3-4b")[k] for k in ("repo", "file"))
    for of in ("standard", "uncensored"):
        for _, _, to, gb in mk.files("make-pictures", of).values():
            f = mk.MODELS / to; f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "wb") as x: x.truncate(int(gb * 1e9))
        mk.engine().parent.mkdir(parents=True, exist_ok=True); mk.engine().touch()
        settings.write_text('{"modelEdition": "uncensored"}')
        assert mk.edition("make-pictures") == of and not mk.missing("make-pictures")        # only the standard one is here: that one works
    settings.write_text('{"modelEdition": "standard"}')
    assert mk.edition("make-pictures") == "standard" and "abliterated" not in " ".join(mk.command("picture", "x", "/o.png"))
    settings.write_text("not json")
    assert mk.edition("make-pictures") == "standard" and mk.edition("make-videos") == "standard"
    assert "abliterated" in " ".join(mk.command("picture", "x", "/o.png", of="uncensored"))


@pytest.mark.parametrize("mid,free,of", [("make-pictures", False, "standard"), ("make-pictures", True, "uncensored"), ("make-pictures-abliterated", False, "uncensored"), ("make-videos", True, "standard")])
def test_the_edition_asked_for_is_the_one_that_is_fetched(mm, monkeypatch, mid, free, of):
    got = []
    monkeypatch.setattr(mm, "download_maker", lambda which, hw, of: got.append((which, of)))
    mm.cmd_download(mid, pc(6), False, free)
    assert got == [(mid.removesuffix("-abliterated"), of)]


# ── a pasted link ─────────────────────────────────────────────────────────
GB = 10**9
PAGES = {
    "/me/Tiny-Video-GGUF": {"pipeline_tag": "text-to-video", "siblings": [("a-Q4_K_M.gguf", 3)]},
    "/me/Unlabelled-GGUF": {"siblings": [("x-Q4.gguf", 4)]},                                   # its page says nothing: the file is asked
    "/me/Repacked": {"library_name": "diffusion-single-file", "cardData": {"base_model": ["maker/Clip"]}, "siblings": []},
    "/maker/Clip": {"pipeline_tag": "image-to-video"},
    "/me/Painter-GGUF": {"gguf": {"architecture": "lumina2"}, "siblings": [("p-Q4_K_M.gguf", 3)]},
    "/me/Ears": {"pipeline_tag": "automatic-speech-recognition", "siblings": []},
    "/maker/Talker-8B": {"pipeline_tag": "text-generation", "siblings": []},
    "?packed": [{"id": "stranger/Talker-8B-GGUF"}, {"id": "bartowski/Talker-8B-GGUF"}],
    "/bartowski/Talker-8B-GGUF": {"pipeline_tag": "text-generation", "gguf": {"architecture": "llama", "context_length": 8192},
                                  "siblings": [("T-Q2_K.gguf", 3), ("T-Q4_K_M.gguf", 5), ("T-Q8_0.gguf", 9), ("T.imatrix.gguf", .1)]},
    "/me/Seer-Uncensored-GGUF": {"pipeline_tag": "image-text-to-text", "siblings": [("S-Q4_K_M.gguf", 3), ("mmproj-BF16.gguf", .9), ("mmproj-F16.gguf", .8)]},
    "/me/Huge-120B-A9B-GGUF": {"pipeline_tag": "text-generation", "siblings": [(f"Q4_K_M/H-Q4_K_M-0000{i}-of-00002.gguf", 35) for i in (1, 2)] + [("H-UD-IQ2_XXS.gguf", 14), ("H-IQ1_S.gguf", 9)]},
}


@pytest.fixture
def web(mm, monkeypatch):
    def hub(path):
        page = PAGES["?packed"] if path.startswith("?") else PAGES.get(path.split("?")[0], {})
        return page if isinstance(page, list) else {**page, "id": path.split("?")[0][1:], "siblings": [{"rfilename": f, "size": int(n * GB)} for f, n in page.get("siblings", [])]}
    monkeypatch.setattr(mm, "hub", hub); monkeypatch.setattr(mm, "engine_version", lambda: ()); monkeypatch.setattr(mm, "engine_knows", lambda arch: True)
    monkeypatch.setattr(mm, "first_bytes", lambda repo, file: b"GGUF\x03\0\0\0" + (99).to_bytes(8, "little") + bytes(8) + b"blocks.0.cross_attn.norm_k.weight" + bytes(40))
    monkeypatch.setattr(mm, "fetch", lambda url, part: False)
    return mm


@pytest.mark.parametrize("link,makes", [("me/Tiny-Video-GGUF", "video"), ("https://huggingface.co/me/Unlabelled-GGUF", "video"), ("https://huggingface.co/me/Repacked/tree/main", "video"),
                                        ("https://huggingface.co/me/Painter-GGUF/blob/main/p-Q4_K_M.gguf", "picture")])
def test_a_link_to_a_model_that_makes_things_is_not_filed_as_a_chat_model(web, capsys, link, makes):
    web.cmd_download(link, pc(5.7, 15), False)
    said = capsys.readouterr().out
    assert f"makes {makes}s, it can't chat" in said and f"mkos-models download make-{makes}s" in said and not list(web.MODELS.glob("*"))


@pytest.mark.parametrize("link,why", [("me/Ears", "automatic speech recognition"), ("https://huggingface.co/datasets/a/b", "a data set"), ("https://civitai.com/models/1", "not on huggingface.co"), ("fox", "no model called")])
def test_a_link_that_leads_nowhere_says_why(web, capsys, link, why):
    with pytest.raises(SystemExit):
        web.cmd_download(link, pc(5.7, 15), False)
    assert why in capsys.readouterr().err


@pytest.mark.parametrize("link,vram,file,extra", [
    ("https://huggingface.co/maker/Talker-8B", 5.7, "T-Q4_K_M.gguf", []),                       # the original: its packed edition is found
    ("hf.co/bartowski/Talker-8B-GGUF:Q8_0", 5.7, "T-Q8_0.gguf", []),
    ("me/Seer-Uncensored-GGUF", 5.7, "S-Q4_K_M.gguf", ["mmproj-F16.gguf"]),
    ("me/Huge-120B-A9B-GGUF", 5.7, "H-UD-IQ2_XXS.gguf", []),                                    # packed smaller for a small PC, but never to one bit
    ("me/Huge-120B-A9B-GGUF", 80, "Q4_K_M/H-Q4_K_M-00001-of-00002.gguf", []),
])
def test_a_link_brings_the_packing_this_pc_can_run(web, link, vram, file, extra):
    _, repo, name = web.parse_hf_target(link)
    m = web.from_link(repo, name, pc(vram, 15), False)
    assert (m["file"], m["extra"]) == (file, extra) and m["censored"] == ("Uncensored" not in link)
    assert ("vision" in m["tags"]) == bool(extra) and len(m["parts"]) == ("00001" in file)
    assert web.role_of(m)[0] and web.runs(m, pc(vram, 15))[0] != "heavy"


def test_a_link_to_a_model_from_our_list_is_that_model(web, monkeypatch):
    got = []
    monkeypatch.setattr(web, "fetch", lambda url, part: got.append(url) or False)
    with pytest.raises(SystemExit):
        web.cmd_download("https://huggingface.co/unsloth/Qwen3.5-9B-GGUF", pc(5.7, 15), False)
    assert (web.MODELS / "qwen3.5-9b").is_dir() and got[0].endswith(web.by_id("qwen3.5-9b")["file"])


@pytest.mark.parametrize("arch,job", [("wan", "video"), ("flux", "picture"), ("qwen3", "chat")])
def test_the_start_of_a_file_tells_what_it_is(mm, arch, job):
    head = b"GGUF\x03\0\0\0" + bytes(8) + (20).to_bytes(8, "little") + (20).to_bytes(8, "little") + b"general.architecture" + (8).to_bytes(4, "little") + len(arch).to_bytes(8, "little") + arch.encode() + b"\x0f\0\0\0more"
    assert mm.task_inside(head) == job and mm.task_inside(b"<html>") == "" and mm.task_inside(b"") == ""


def test_a_safetensors_file_counts_as_whole_and_an_error_page_does_not(mm, tmp_path):
    good, bad = tmp_path / "a", tmp_path / "b"
    good.write_bytes((16).to_bytes(8, "little") + b'{"__metadata__":1}'); bad.write_bytes(b"<html>not found</html>")
    assert mm.arrived_whole(good, "") and not mm.arrived_whole(bad, "") and not mm.arrived_whole(good, "0" * 64)


def test_each_edition_says_for_itself_whether_it_is_here(mm):
    on_disk(mm, "qwen3.5-9b-abliterated")
    p = mm.recommendation(pc(6))["picks"][0]
    assert p["alt"]["installed"] and p["covered"] and not p["installed"]
    on_disk(mm, "qwen3-vl-2b")                                      # its picture reader is a big part of it
    assert mm.is_installed(mm.by_id("qwen3-vl-2b"))


def test_downloading_by_kind_takes_the_edition_asked_for(mm, monkeypatch):
    got = []
    monkeypatch.setattr(mm.subprocess, "run", lambda cmd, **kw: got.append(" ".join(cmd)) or mm.subprocess.CompletedProcess(cmd, 1))
    for free in (False, True):
        with pytest.raises(SystemExit):
            mm.cmd_download("pictures", pc(6), False, free)
    assert "unsloth/Qwen3.5-9B-GGUF" in got[0] and "Qwen3.5-9B-abliterated" in got[1]


@pytest.mark.parametrize("chat,code,vl", [
    ("qwen3-1.7b", "qwen3-1.7b", "qwen3-vl-2b"), ("qwen3.5-4b", "qwen3.5-4b", "qwen3.5-4b"), ("qwen3.5-9b", "qwen3.5-9b", "qwen3.5-9b"),
    ("qwen3.5-9b", "qwen3.6-35b-a3b", "qwen3.5-9b"), ("qwen3.8-27b", "qwen3.8-27b", "qwen3.8-27b"), ("qwen3.8-27b", "qwen3-coder-30b", "qwen3.8-27b"),
    ("qwen3-8b", "qwen3-8b", "qwen3-vl-8b")])                                     # what earlier versions recommended still works
def test_the_uncensored_ones_do_every_job_and_the_standard_ones_go_first(mm, tmp_path, monkeypatch, chat, code, vl):
    from adapters.local import llama
    from core import router
    monkeypatch.setattr(llama, "HOME", tmp_path)
    def picked():
        monkeypatch.setattr(llama, "PROFILES", {k: v for k, v in llama.PROFILES.items() if v["dir"].startswith("qwen3-8b") or v["dir"] in ("qwen3-4b", "qwen3-vl-8b")})
        models = llama.list_models()
        go = lambda task, **kw: router.choose(task, models, None, "ZERO_COST", False, **kw)["model"]
        return go("general"), go("code"), go("general", needs_vision=True)
    for mid in {chat, code, vl}:
        on_disk(mm, mid + "-abliterated")
    assert picked() == tuple(f"local-{m}-abliterated" for m in (chat, code, vl))
    for mid in {chat, code, vl}:
        on_disk(mm, mid)
    assert picked() == tuple(f"local-{m}" for m in (chat, code, vl))


def test_tasks_accept_the_uncensored_editions(mm):
    import app
    for _, mid in mm.KINDS["chat"][2]:
        a, b = app.TASK_MODELS.index(f"local-{mid}"), app.TASK_MODELS.index(f"local-{mid}-abliterated")
        assert b == a + 1


def test_a_nearly_full_disk_gets_a_smaller_one_or_an_explanation(mm):
    p = mm.recommendation(pc(24, 64, disk=6))["picks"][0]
    assert p["id"] == "qwen3.5-4b" and "disk" in p["why"]
    p = mm.recommendation(pc(24, 64, disk=1))["picks"][0]
    assert p["id"] == "" and "disk space" in p["why"]


def test_what_is_installed_is_not_offered_again(mm):
    m = mm.by_id("qwen3.5-9b")
    d = mm.MODELS / m["id"]; d.mkdir()
    (d / (m["file"] + ".part")).touch()
    assert not mm.is_installed(m)                                   # an unfinished download
    with open(d / m["file"], "wb") as f:
        f.truncate(int(m["size_gb"] * 1e9))
    assert mm.recommendation(pc(6))["picks"][0]["installed"]
    v = mm.by_id("qwen3-vl-4b"); d = mm.MODELS / v["id"]; d.mkdir()
    with open(d / v["file"], "wb") as f:
        f.truncate(2_500_000_000)
    assert not mm.is_installed(v)                                   # its picture reader is missing


def test_one_model_for_two_kinds_is_offered_once(mm):
    picks = mm.recommendation(pc(0))["picks"]
    assert picks[0]["same_as"] == "" and all(p["same_as"] == picks[0]["title"] for p in picks[1:])


def test_an_intel_arc_card_counts_and_built_in_graphics_do_not(mm):
    card = "  Vulkan0: Intel(R) Arc(tm) A770 Graphics (DG2) (16288 MiB, 15000 MiB free)\n"
    inside = "  Vulkan1: Intel(R) Iris(R) Xe Graphics (RPL-P) (11776 MiB, 9000 MiB free)\n  Vulkan2: Intel(R) Arc(tm) Graphics (MTL) (23000 MiB, 22000 MiB free)\n"
    assert mm.intel_arc(card + inside)[1] == 15.9
    assert mm.intel_arc(inside) == ("", 0)


def test_the_assistant_uses_what_was_downloaded(mm, tmp_path, monkeypatch):
    from adapters.local import llama
    from core import router
    monkeypatch.setattr(llama, "HOME", tmp_path)
    monkeypatch.setattr(llama, "PROFILES", dict(llama.PROFILES))
    for mid in ("qwen3-14b", "qwen2.5-coder-14b", "qwen3-vl-8b"):
        m = mm.by_id(mid); d = mm.MODELS / mid; d.mkdir()
        for f in [m["file"], *m.get("extra", [])]:
            (d / f).write_bytes(b"x")
        role, quality = mm.role_of(m)
        (d / "mkos-model.json").write_text(json.dumps({"role": role, "quality": quality, "tags": m["tags"], "censored": True}))
    models = llama.list_models()
    pick = lambda task, **kw: router.choose(task, models, None, "ZERO_COST", False, **kw)["model"]
    assert pick("general") == pick("sysadmin") == "local-qwen3-14b"
    assert pick("code") == "local-qwen2.5-coder-14b"
    assert pick("general", needs_vision=True) == "local-qwen3-vl-8b"


def test_a_model_file_from_an_older_version_still_gets_its_job():
    from adapters.local import llama
    assert llama._role({"tags": ["coding"]}, False) == "Code"
    assert llama._role({"tags": ["chat", "coding"]}, False) == "Custom"
    assert llama._role({"tags": ["chat"], "censored": False}, False) == "Unfiltered"
    assert llama._role({"tags": []}, True) == "Vision"


def test_the_big_open_models_are_offered_on_every_pc(mm):
    for hw in (pc(0, 3), pc(5.7, 15), pc(23.9, 62)):
        rows = mm.recommendation(hw)["more"]
        assert [r["id"] for r in rows] == mm.MORE and all(r["room"] and r["runs"] and r["params"] for r in rows)
        assert all(not mm.by_id(r["alt"]["id"])["censored"] for r in rows)
    level = lambda hw: {r["id"]: r["level"] for r in mm.recommendation(hw)["more"]}
    laptop, big = level(pc(5.7, 15)), level(pc(23.9, 62))
    assert (laptop["qwen3.5-9b"], laptop["gpt-oss-20b"], laptop["qwen4-35b-a3b"], big["qwen3.8-27b"]) == ("fast", "shared", "heavy", "fast")


def test_a_model_newer_than_the_engine_says_so(mm, monkeypatch):
    for have, notes in (((0, 4, 1), {"muse-glimmer-1.5-30b", "qwen4-35b-a3b"}), ((1, 1, 0), {"qwen4-35b-a3b"}), ((1, 2, 0), set()), ((), set())):
        monkeypatch.setattr(mm, "engine_version", lambda: have)
        assert {r["id"] for r in mm.more(pc(6)) if r["note"]} == notes


def test_a_download_is_checked_but_never_run(mm, monkeypatch):
    good, ran = b"GGUF" + b"x" * 100, []
    sha = mm.hashlib.sha256(good).hexdigest()

    def run(cmd, **kw):
        ran.append(cmd[0])
        if cmd[0] == "quickshell":                                       # tells Settings what is here now
            return mm.subprocess.CompletedProcess(cmd, 0)
        if "-sIL" in cmd:
            return mm.subprocess.CompletedProcess(cmd, 0, stdout=f'HTTP/2 302\r\nx-linked-etag: "{sha}"\r\n')
        with open(cmd[cmd.index("-o") + 1], "wb") as f:
            f.write(body)
        return mm.subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(mm, "engine_version", lambda: ())
    monkeypatch.setattr(mm.subprocess, "run", run)
    monkeypatch.setattr(mm.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    body = good[:-1] + b"y"
    with pytest.raises(SystemExit):
        mm.cmd_download("qwen4-35b-a3b", pc(5.7, 15), False)
    assert not list((mm.MODELS / "qwen4-35b-a3b").iterdir())            # a damaged file doesn't stay
    body = good
    mm.cmd_download("qwen4-35b-a3b", pc(5.7, 15), False)
    assert len(list((mm.MODELS / "qwen4-35b-a3b").glob("*-of-00002.gguf"))) == 2 and set(ran) == {"curl", "quickshell"}
    assert json.loads((mm.MODELS / "qwen4-35b-a3b/mkos-model.json").read_text())["by_hand"]


def test_a_model_in_two_files_opens_from_the_first(mm, tmp_path, monkeypatch):
    from adapters.local import llama
    monkeypatch.setattr(llama, "HOME", tmp_path)
    monkeypatch.setattr(llama, "PROFILES", dict(llama.PROFILES))
    m = mm.by_id("qwen4-35b-a3b"); d = mm.MODELS / m["id"]; d.mkdir()
    one, two = (d / pathlib.PurePath(f).name for f in (m["file"], *m["parts"]))
    with open(two, "wb") as f:
        f.truncate(20 * 10**9)
    (d / "mkos-model.json").write_text(json.dumps({"by_hand": True, "role": "Quality", "label": "Qwen4 35B", "tags": ["chat"], "censored": True}))
    mine = lambda: next(x for x in llama.list_models() if x["id"] == "local-qwen4-35b-a3b")
    assert not mine()["available"] and not mm.is_installed(m)           # half of it isn't enough
    with open(one, "wb") as f:
        f.truncate(12 * 10**9)
    assert mine()["available"] and mine()["role"] == "Custom" and mm.is_installed(m)
    assert llama._find_gguf("qwen4-35b-a3b") == str(one)


# ── downloads that run in the background, for Settings ────────────────────
@pytest.fixture
def told(mm, tmp_path, monkeypatch):
    monkeypatch.setattr(mm.Told, "file", tmp_path / "downloads.json")
    monkeypatch.setattr(mm.Told, "id", ""); monkeypatch.setattr(mm.Told, "size", 0); monkeypatch.setattr(mm.Told, "seen", [])
    return lambda mid: json.loads((tmp_path / "downloads.json").read_text())[mid]


def test_a_background_download_is_started_paused_and_goes_on(mm, told, monkeypatch):
    ran = []
    monkeypatch.setattr(mm.subprocess, "run", lambda cmd, **kw: ran.append(cmd) or mm.subprocess.CompletedProcess(cmd, 0, stderr=""))
    mm.cmd_get("qwen3.5-9b")
    assert told("qwen3.5-9b")["state"] == "loading" and ran[0][0] == "systemd-run" and ran[0][-4:] == ["download", "qwen3.5-9b", "--force", "--told"]
    mm.Told.start("qwen3.5-9b", "Qwen3.5 9B", 6.1); mm.Told.say("loading", have=2_000_000_000)
    mm.cmd_stop("qwen3.5-9b")
    d = told("qwen3.5-9b")
    assert (d["state"], d["have"], d["size"], d["label"]) == ("paused", 2_000_000_000, 6_100_000_000, "Qwen3.5 9B") and ran[1][:3] == ["systemctl", "--user", "stop"]
    mm.cmd_get("make-pictures")                                     # two at once don't wipe each other
    assert told("qwen3.5-9b")["have"] == 2_000_000_000 and told("make-pictures")["state"] == "loading"


def test_a_download_that_cannot_start_says_why(mm, told, monkeypatch):
    monkeypatch.setattr(mm.subprocess, "run", lambda cmd, **kw: mm.subprocess.CompletedProcess(cmd, 1, stderr="no bus"))
    mm.cmd_get("qwen3.5-4b")
    assert told("qwen3.5-4b")["state"] == "failed" and told("qwen3.5-4b")["why"] == "no bus"


def test_the_other_edition_needs_its_picture_reader_only_once(mm):
    on_disk(mm, "qwen3.5-9b")
    alt = mm.by_id("qwen3.5-9b-abliterated"); d = mm.MODELS / alt["id"]; d.mkdir()
    with open(d / alt["file"], "wb") as f:
        f.truncate(int((alt["size_gb"] - alt["reader_gb"]) * 1e9))
    assert mm.is_installed(alt) and not mm.is_installed(alt, see=True) and mm.to_get(alt) == 0


def test_what_settings_recommends_is_what_the_assistant_then_uses(mm, tmp_path, monkeypatch):
    """Whatever the PC: with its picks on the disk, and older models beside them, each job goes to the model that was offered for it."""
    from adapters.local import llama
    from core import router
    monkeypatch.setattr(llama, "HOME", tmp_path)
    seen = set()
    for hw in (pc(4, 7), pc(5.7, 7), pc(5.7, 15), pc(15.9, 31), pc(23.9, 62)):
        picks = {p["kind"]: p["id"] for p in mm.recommendation(hw)["picks"]}
        for mid in set(picks.values()) - seen:
            on_disk(mm, mid); seen.add(mid)
        here = set(picks.values()) | {"qwen3-4b"}
        models = [m for m in llama.list_models() if m["id"].removeprefix("local-") in here]
        go = lambda task, **kw: router.choose(task, models, None, "ZERO_COST", False, **kw)["model"].removeprefix("local-")
        assert (go("general"), go("code"), go("general", needs_vision=True)) == (picks["chat"], picks["code"], picks["videos"]), hw


def test_readable_names_and_the_picker_finds_the_recommended_one():
    from src.adapters.local import llama
    assert llama._name("qwen3.5-9b-abliterated") == "Qwen3.5 9B Uncensored" and llama._name("gemma-4-e4b") == "Gemma 4 E4B" and llama._name("mymodel") == "mymodel"
    qml = (pathlib.Path(__file__).parent.parent / "desktop/quickshell/windows/AiPanel.qml").read_text()
    assert '"local-" + best.id' in qml and "local-qwen3-4b" in llama.PROFILES      # both sides must agree on the name


@pytest.mark.parametrize("vram", [0, 4, 6, 8, 12, 15.6, 24])
@pytest.mark.parametrize("ram", [7, 15, 31, 63])
def test_every_pc_is_told_a_standard_and_an_uncensored_model_for_every_job(mm, vram, ram):
    rec = mm.recommendation({**pc(vram), "ram_gb": ram, "disk_free_gb": 500})
    jobs = rec["picks"] + rec["makers"]
    assert [p["title"] for p in jobs] == ["Chat and tasks", "Code", "Image analysis", "Video analysis", "Image generation", "Video generation"]
    for p in jobs:
        assert p["label"] and p["alt"] and p["alt"]["label"] and (p["alt"].get("same") or p["alt"]["label"].endswith(("Uncensored", "Abliterated"))), p["title"]
    video = rec["makers"][1]
    strong = vram > 15 and ram > 30
    assert (video["id"], video["good"], video["tried"], video["alt"]["id"]) == ("make-videos-ltx" if strong else "make-videos", vram >= 3.5, not strong, "make-videos")


def test_a_full_disk_gets_the_smaller_video_model(mm):
    assert mm.recommendation({**pc(24), "ram_gb": 63, "disk_free_gb": 15})["makers"][1]["id"] == "make-videos"


def test_the_first_analysis_is_told_once_per_pc(mm, monkeypatch, tmp_path):
    said = []
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state")); monkeypatch.setattr(mm.making, "FOUND", tmp_path / "found.json")
    monkeypatch.setattr(mm, "detect_hardware", lambda: {**pc(5.7), "disk_free_gb": 500})
    monkeypatch.setattr(mm.subprocess, "run", lambda cmd, **k: (said.append(cmd), mm.subprocess.CompletedProcess(cmd, 0, "", ""))[1])
    for card, vram in (("RTX 4050", 5.7), ("RTX 4050", 5.7), ("", 0), ("RTX 4050", 5.7), ("RTX 5080", 15.9), ("RTX 4050", 5.7)):      # 0: switched off to save power
        mm.cmd_welcome({**pc(vram), "gpu_name": card})
    told = [c for c in said if c[0] == "notify-send"]
    assert len(told) == 2 and "Video generation: FastWan 2.2 5B (never refuses)" in told[0][-1] and mm.making.FOUND.is_file()
