"""Making pictures and short videos on this PC: what is needed, and how it is called.

The work is done by stable-diffusion.cpp (MIT, github.com/leejet/stable-diffusion.cpp),
one ready-made program that runs on NVIDIA, AMD and Intel graphics through
Vulkan. Models and program are downloaded only when somebody wants them.
"""
import difflib, json, os, pathlib, re, subprocess

HOME = pathlib.Path(os.environ.get("AIOS_HOME", pathlib.Path.home() / "aios"))
MODELS = HOME / "models"
DIR = MODELS / "making"
SETTINGS = pathlib.Path.home() / ".config/quickshell/settings.json"
ENGINE = {
    "name": "stable-diffusion.cpp", "size_gb": 0.04,
    "url": "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/"
           "sd-master-400a530-bin-Linux-Ubuntu-24.04-x86_64-vulkan.zip",
    "sha256": "62a5d3f3913ec80cda499c2d2bd52e6d2e49eff6aa021dfbb2a5aa2bb8193d61",
}
# file: (Hugging Face repo, path in it, where it goes under models/, GB)
SETS = {
    "make-pictures": {
        "title": "Image generation", "label": "FLUX.2 klein 4B", "license": "Apache-2.0",
        "what": "New pictures from a sentence, and changes to your own photos",
        "files": {
            "model": ("unsloth/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q4_K_M.gguf", "making/picture/flux-2-klein-4b-Q4_K_M.gguf", 2.6),
            # reads the sentence; also a chat model of its own, so it lives with those
            "text": ("Qwen/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "qwen3-4b/Qwen3-4B-Q4_K_M.gguf", 2.5),
            "vae": ("Comfy-Org/Flux-2-Klein-4B", "split_files/vae/flux2-vae.safetensors", "making/picture/flux2-vae.safetensors", 0.34),
        },
    },
    "make-videos": {
        "title": "Video generation", "label": "FastWan 2.2 5B", "license": "Apache-2.0",
        "what": "Clips of a few seconds from a sentence or from one of your photos",
        "files": {
            "model": ("Green-Sky/FastWan2.2-TI2V-5B-FullAttn-GGUF", "FastWan2.2-TI2V-5B-q6_k.gguf", "making/video/FastWan2.2-TI2V-5B-q6_k.gguf", 4.2),
            "text": ("city96/umt5-xxl-encoder-gguf", "umt5-xxl-encoder-Q4_K_M.gguf", "making/video/umt5-xxl-encoder-Q4_K_M.gguf", 3.7),
            "vae": ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/vae/wan2.2_vae.safetensors", "making/video/wan2.2_vae.safetensors", 1.4),
        },
    },
    # For strong PCs: 22 billion instead of 5, sharper, and with sound. Built after the program's own guide (docs/models/ltx2.md);
    # not tried on such a card yet. Its licence is free for everybody earning less than 10 million dollars a year with it.
    "make-videos-ltx": {
        "title": "Video generation", "label": "LTX-2.3 22B", "license": "LTX-2 Community License",
        "what": "Clips with sound from a sentence or from one of your photos",
        "files": {
            "model": ("unsloth/LTX-2.3-GGUF", "distilled-1.1/ltx-2.3-22b-distilled-1.1-Q4_K_M.gguf", "making/video-ltx/ltx-2.3-22b-distilled-1.1-Q4_K_M.gguf", 14.2),
            "text": ("unsloth/gemma-3-12b-it-GGUF", "gemma-3-12b-it-Q4_K_M.gguf", "making/video-ltx/gemma-3-12b-it-Q4_K_M.gguf", 7.3),
            "link": ("unsloth/LTX-2.3-GGUF", "text_encoders/ltx-2.3-22b-dev_embeddings_connectors.safetensors", "making/video-ltx/ltx-2.3-22b-dev_embeddings_connectors.safetensors", 2.3),
            "vae": ("unsloth/LTX-2.3-GGUF", "vae/ltx-2.3-22b-dev_video_vae.safetensors", "making/video-ltx/ltx-2.3-22b-dev_video_vae.safetensors", 1.4),
            "sound": ("unsloth/LTX-2.3-GGUF", "vae/ltx-2.3-22b-dev_audio_vae.safetensors", "making/video-ltx/ltx-2.3-22b-dev_audio_vae.safetensors", 0.36),
        },
    },
}
# The same with another reader for your sentence, one whose refusals were removed; also a chat model,
# so it is shared with that. FastWan comes in one edition only: what reads its sentences never learned to refuse.
# Models trained on adult films are also called "uncensored"; those are not what this is, and are not offered.
UNCENSORED = {
    "make-pictures": {"text": ("bartowski/mlabonne_Qwen3-4B-abliterated-GGUF", "mlabonne_Qwen3-4B-abliterated-Q4_K_M.gguf",
                               "qwen3-4b-abliterated/mlabonne_Qwen3-4B-abliterated-Q4_K_M.gguf", 2.5)},
}
# These never refuse in the first place, so they are the uncensored pick as they are. LTX-2.3 has no uncensored edition here:
# its licence (attachment A, 19) forbids getting around its safety features. Who wants one gets FastWan, on strong PCs too.
FREE = ("make-videos",)
# For each job the sets that do it, the strongest first: (GB on the graphics card, GB of memory, set). The last one is for everybody.
TIERS = {"picture": [(0, 0, "make-pictures")], "video": [(15.5, 30, "make-videos-ltx"), (0, 0, "make-videos")]}
FOUND = pathlib.Path(os.environ.get("XDG_CACHE_HOME", pathlib.Path.home() / ".cache")) / "mkos/models-for-this-pc.json"        # what mkos-models worked out last
SHAPES = {"picture": {"wide": (1280, 720), "tall": (720, 1280), "square": (1024, 1024)},
          "video": {"wide": (832, 480), "tall": (480, 832), "square": (608, 608)}}
FPS, SECONDS = 16, (1, 5)
LTX_SHAPES = {"wide": (960, 544), "tall": (544, 960), "square": (704, 704)}         # multiples of 32
STEPS = {"make-pictures": 4, "make-videos": 3, "make-videos-ltx": 8}


def suits(kind: str, vram: float, ram: float) -> str:
    """The set for this job on a PC with that much memory."""
    return next(which for v, r, which in TIERS[kind] if vram >= v and ram >= r)


def best(kind: str) -> str:
    """The set to use now: the strongest that is here, or, when none is, the one recommended for this PC."""
    sets = [which for _, _, which in TIERS[kind]]
    if uncensored():
        sets = [w for w in sets if w in UNCENSORED or w in FREE] + [w for w in sets if w not in UNCENSORED and w not in FREE]
    if here := next((w for w in sets if not missing(w)), ""):
        return here
    try:
        said = json.loads(FOUND.read_text())["makers"][kind]
    except (OSError, ValueError, KeyError, TypeError):
        said = ""
    return sets[0] if uncensored() else said if said in sets else TIERS[kind][-1][2]


def small_card() -> list[str]:
    """On a card with 4 GB the work is cut into pieces that fit. Tried on a 6 GB card held to 3.3 GB: 2 seconds of video in 53 seconds."""
    try:
        vram = float(json.loads(FOUND.read_text())["vram_gb"])
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return ["--max-vram", f"{vram - 0.7:.1f}"] if 3.5 <= vram < 5.5 else []


def engine() -> pathlib.Path:
    return DIR / "engine/sd/sd-cli"


def files(which: str, edition: str) -> dict:
    return {**SETS[which]["files"], **(UNCENSORED.get(which, {}) if edition == "uncensored" else {})}


def uncensored() -> bool:
    """Is that the edition chosen in Settings > AI?"""
    try:
        return json.loads(SETTINGS.read_text()).get("modelEdition") == "uncensored"
    except (OSError, ValueError, AttributeError):
        return False


def edition(which: str) -> str:
    """The edition to use: the one chosen in Settings > AI, or the other when only that one is here."""
    if which not in UNCENSORED:
        return "standard"
    first, other = ("uncensored", "standard") if uncensored() else ("standard", "uncensored")
    return other if missing(which, first) and not missing(which, other) else first


def missing(which: str, of: str = "") -> list[str]:
    """The files of a set that are not here yet, by name; "engine" for the program."""
    lack = [k for k, (_, _, to, gb) in files(which, of or edition(which)).items()
            if not (MODELS / to).is_file() or (MODELS / to).stat().st_size < gb * 0.9e9]
    return lack + ([] if engine().is_file() else ["engine"])


def size_gb(which: str, only: list[str] | None = None) -> float:
    """What a download would bring, in GB: everything, or only the parts named. Both editions of a reader weigh the same."""
    parts = SETS[which]["files"]
    return round(sum(parts[k][3] for k in (parts if only is None else only) if k in parts), 1)


def pick_device(listing: str) -> str:
    """The strongest graphics card the program sees. Graphics inside the processor only when there is nothing else."""
    cards = re.findall(r"^(Vulkan\d+)\s+(.+)$", listing, re.M)
    inside = re.compile(r"Iris|UHD|HD Graphics|Intel\(R\) Graphics|Arc\(TM\) Graphics|Radeon(\(TM\))? (\d+M )?Graphics|Vega|llvmpipe", re.I)
    best = sorted(cards, key=lambda c: (bool(inside.search(c[1])), "nvidia" not in c[1].lower()))
    return best[0][0].lower() if best else "cpu"


def device() -> str:
    try:
        r = subprocess.run([str(engine()), "--list-devices"], capture_output=True, text=True, timeout=30, env=env())
        return pick_device(r.stdout + r.stderr)
    except (OSError, subprocess.SubprocessError):
        return "cpu"


def env() -> dict:
    # Models are copied onto the card in blocks. Written straight into its memory, as the program
    # does by itself where it can, the same copy took 55 seconds instead of one on an RTX 4050.
    return {**os.environ, "LD_LIBRARY_PATH": str(engine().parent), "GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1"}


def command(kind: str, prompt: str, out: str, shape: str = "wide", photo: str = "", seconds: float = 3, seed: int = -1, on: str = "cpu", of: str = "", which: str = "") -> list[str]:
    """The program and everything it is told, for one picture or clip."""
    which = which or best(kind)
    f = {k: str(MODELS / to) for k, (_, _, to, _) in files(which, of or edition(which)).items()}
    w, h = SHAPES[kind][shape]
    if which == "make-videos-ltx":
        w, h = LTX_SHAPES[shape]
    cmd = [str(engine()), "--diffusion-model", f["model"], "--vae", f["vae"], "-p", prompt, "-W", str(w), "-H", str(h), "-s", str(seed), "-o", out,
           "--backend", on, "--cfg-scale", "1", "--attn-type", "flash", "--vae-tiling", "--mmap", *(small_card() if on != "cpu" else [])]
    if kind == "picture":
        return cmd + ["--llm", f["text"], "--steps", "4", "--sampling-method", "euler", *(["-r", photo] if photo else [])]
    seconds = max(SECONDS[0], min(SECONDS[1], seconds))
    if which == "make-videos-ltx":                          # counts in eights, and one
        return cmd + ["-M", "vid_gen", "--llm", f["text"], "--embeddings-connectors", f["link"], "--audio-vae", f["sound"], "--steps", str(STEPS[which]), "--sampling-method", "euler",
                      "--sigmas", "1.0,0.99375,0.9875,0.98125,0.975,0.909375,0.725,0.421875,0.0", "--video-frames", str(int(seconds * 24 // 8 * 8 + 1)), "--fps", "24", *(["-i", photo] if photo else [])]
    frames = seconds * FPS // 4 * 4 + 1                     # counts in fours, and one
    return cmd + ["-M", "vid_gen", "--t5xxl", f["text"], "--steps", "3", "--sampling-method", "lcm", "--sigmas", "1,0.757,0.522,0",
                  "--video-frames", str(int(frames)), "--fps", str(FPS), *(["-i", photo] if photo else [])]


def name_for(prompt: str) -> str:
    words = re.findall(r"[a-z0-9]+", prompt.lower())
    return "-".join([w for w in words if w not in ("a", "an", "the", "of", "with", "and", "in", "on")][:6]) or "untitled"


# ── said to the assistant ─────────────────────────────────────────────────
_ASK = re.compile(
    r"^\s*(?:(?:hey|hi|ok|okay|please|now|mkos|computer|assistant)[,\s]+)*(?:(?:can|could|would|will) you |i (?:want|need) (?:you to |to )?)?(?:please )?"
    r"(?P<verb>make|create|generate|draw|paint|render|design|imagine|animate|film)(?: me| us)?\s+(?:(?P<sec>\d)[- ]?sec(?:ond)?s?\s+)?(?:an? |some |the |one )?"
    r"(?P<adj>(?:(?:new|nice|beautiful|hd|short|small|quick|wide|tall|square|realistic|cute|cool|funny|\d[- ]?sec(?:ond)?s?)\s+)*)"
    r"(?P<thing>picture|image|photo|photograph|drawing|painting|illustration|sketch|wallpaper|poster|logo|video|clip|animation|movie)\b"
    r"(?:\s+(?:of|showing|with|where|that shows|about|for|from|in which)\b|\s*[:,])?\s*(?P<what>.+)$", re.I | re.S)
_DRAW = re.compile(r"^\s*(?:please )?(?:draw|paint|sketch)(?: me| us)?\s+(?P<what>.{3,})$", re.I | re.S)
_ENDS = re.compile(
    r"^\s*(?:(?:hey|hi|ok|okay|please|now)[,\s]+)*(?:(?:can|could|would|will) you |i (?:want|need) (?:you to |to )?)?(?:please )?(?:make|create|generate|draw|paint|render)(?: me| us)? "
    r"(?:an? |some |the |one )?(?P<what>\w.{2,}?) (?P<thing>picture|image|photo|drawing|painting|illustration|wallpaper|video|clip|animation)$", re.I | re.S)
_NOT = re.compile(r"\b(folder|file|files|called|named|list|note|playlist|player|viewer|smaller|bigger|full ?screen|brighter|darker|conclusions?|attention|my wallpaper)\b", re.I)


_VERBS = ("make", "create", "generate", "draw", "paint", "render", "design", "animate")
_THINGS = ("picture", "image", "photo", "drawing", "painting", "illustration", "wallpaper", "video", "animation")
_SLIPS = {"vedio": "video", "vidio": "video", "vidoe": "video", "vid": "video", "pic": "picture", "pics": "picture", "img": "image", "mkae": "make", "amke": "make", "mak": "make", "maek": "make"}
_JOIN = ("of", "with", "showing", "from", "in", "for", "about", "where")
# the wish later in the sentence: "ok so could u now make one more picture of a panda". Not when it is about how, or about somebody else
_INSIDE = re.compile(r"\b(?:make|create|generate|draw|paint|render) (?:\S+ ){0,4}?(?:picture|image|photo|drawing|painting|illustration|video|clip|animation)s? (?:of|showing) \S", re.I)
_ABOUT = re.compile(r"\b(how|why|what|when|where|who|which|did|does|do i|don'?t|not|never|told|said|says|if|before|after)\b", re.I)


def tidy(text: str) -> str:
    """Without quotation marks and other strays around it, and with the usual slips of the fingers put right, in the words that say what to do only."""
    text = re.sub(r"^[^\w(]+|[\s\"'`“”‘’„«».,!?…]+$", "", text.strip())
    words, verb, i = re.split(r"(\s+)", text), False, 0
    for i in range(0, min(len(words), 18), 2):
        w = words[i].lower().strip(",")
        after = words[i + 2].lower() if i + 2 < len(words) else ""
        if w in _THINGS:
            break
        pool, sure = (_THINGS, after in _JOIN) if verb else (_VERBS, i < 8)
        near = _SLIPS.get(w) if sure or w in ("vedio", "vidio", "vidoe") else None
        if not near and sure and len(w) > 4 and w not in _VERBS and (g := difflib.get_close_matches(w, pool, 1, 0.8)) and g[0][0] == w[0] and not w.startswith(g[0]):
            near = g[0]
        words[i] = near or words[i]
        verb = verb or words[i].lower() in _VERBS
        if near in _THINGS:
            break
    return "".join(words)


def wants(text: str) -> dict | None:
    """“Make a picture of a fox in the snow” → what to make, or None when it is about something else."""
    text = tidy(text)
    m = _ASK.match(text)
    if not m and len(text) < 400 and (i := _INSIDE.search(text)) and not _ABOUT.search(text[:i.start()]):
        m = _ASK.match(re.sub(r"^(\w+) .*?(picture|image|photo|drawing|painting|illustration|video|clip|animation)s? ", r"make a \2 ", text[i.start():], count=1, flags=re.I | re.S))
    if not m and (e := _ENDS.match(text)) and not _NOT.search(text) and not _OTHER.search(text):         # "make a cat in snow picture"
        m = _ASK.match(f"make a {e['thing']} of {e['what']}")
    if not m:
        d = _DRAW.match(text)
        return {"kind": "picture", "prompt": d["what"].strip(), "shape": "wide", "seconds": 3} if d and not _NOT.search(text) and "conclusion" not in text else None
    if _NOT.search(text.split(m["what"])[0]) or re.match(r"(folder|file|player|viewer|call|editor|smaller|bigger)\b", m["what"], re.I) or re.search(r"\b(called|named)\b", m["what"][:12]):
        return None
    thing, words = m["thing"].lower(), (m["adj"] or "").lower()
    kind = "video" if thing in ("video", "clip", "animation", "movie") else "picture"
    style = "" if thing in ("picture", "image", "video", "clip", "movie", "wallpaper") else thing + " of "
    sec = re.search(r"\d", m["sec"] or words)
    shape = next((s for s in ("tall", "square") if s in words), "tall" if thing == "poster" else "square" if thing == "logo" else "wide")
    return {"kind": kind, "prompt": (style + m["what"].strip())[:900], "shape": shape, "seconds": int(sec[0]) if sec else 3}


# ── right after a picture or a clip ───────────────────────────────────────
# "now make cat in snow", "a dog instead", "another one", "make it night", "animate it": these only make sense
# together with what was just made, so they are asked for only then. Things of the PC are never meant as a picture.
_LEAD = r"^\s*(?:(?:hey|hi|ok|okay|please|now|and|then|next|also|nice|great|cool|good|again)[,\s]+)*(?:(?:can|could|would|will) you |i (?:want|need) (?:you to |to )?)?(?:please |now )*"
_AGAIN = re.compile(_LEAD + r"(?:(?:do|make|try|create|generate|give me|show me) )?(?:it )?(?:again|(?:another|one more|a different|a new)(?: (?:one|picture|image|photo|video|clip|version|try))?|once more|retry)$", re.I)
_NEW = re.compile(_LEAD + r"(?:(?:make|create|generate|draw|paint|do|try|show me|give me|render|imagine)(?: me| us)? (?:one (?:of|with) |the same (?:but )?(?:with |of )?)?|(?:the )?same (?:but |thing )?(?:with|of|for) |(?:what|how) about |(?=\S.* instead$))(?P<what>\S.*)$", re.I | re.S)
_CHANGE = re.compile(_LEAD + r"(?:(?:make|turn|give|let|colou?r|paint) (?:it|him|her|them|this|that|the \w+)\b|(?:add|remove|replace|change|erase) (?:an?|some|the|its|his|her|more|it|\w+s)\b|(?:animate|edit)\b)", re.I)
_MOVING = re.compile(r"\b(animate|video|clip|move|moving|moves|walk|walking|run|running|fly|flying|dance|dancing)\b", re.I)
_OTHER = re.compile(r"\b(folders?|director(?:y|ies)|files?|documents?|lists?|notes?|reminders?|alarms?|timers?|calls?|e-?mails?|messages?|letters?|poems?|stor(?:y|ies)|essays?|codes?|scripts?|programs?|functions?|"
                    r"apps?|tables?|spreadsheets?|presentations?|slides|summar(?:y|ies)|passwords?|accounts?|calendars?|events?|appointments?|meetings?|backups?|space|volume|sound|brightness|screen|windows?|"
                    r"wallpapers?|background picture|desktop|wi-?fi|bluetooth|internet|battery|night light|dark mode|settings?|downloads?|documents|usb|disk|sure|sense|money|search|website|tab|browser|music|song|playlist|"
                    r"joke|recipe|question|sentence|text|word|translation|answer|shorter|longer|louder|quieter|on|off)\b", re.I)


def follow(text: str, last: dict | None) -> dict | None:
    """What to make when the message only makes sense after `last`, the picture or clip made just before (with its "path")."""
    text = tidy(text)
    if not last or len(text) > 400:
        return None
    base = {k: last[k] for k in ("kind", "prompt", "shape", "seconds")}
    if _AGAIN.match(text):
        return {**base, "photo": last.get("photo", "")}
    if _OTHER.search(text if not re.search(r"\b(?:on|off)\b", text) else re.sub(r"\b(?:on|off) (?=an?\b|the\b|its\b|his\b|her\b|top\b|\w+)", "", text)):
        return None
    if _CHANGE.match(text) and last.get("path"):
        moving = bool(_MOVING.search(text))
        photo = last["path"] if last["kind"] == "picture" else ""
        if photo:
            return {**base, "kind": "video" if moving else "picture", "prompt": text, "photo": photo}
        return {**base, "prompt": f"{last['prompt']}, {text}", "photo": last.get("photo", "")}       # a clip can't be edited: made anew, with the wish added
    if m := _NEW.match(text):
        what = re.sub(r"\s+instead$", "", m["what"].strip(), flags=re.I)
        return {**base, "prompt": what, "photo": ""} if len(what) > 2 and not re.match(r"(?:it|this|that|them|me|you|your|my)\b", what, re.I) else None
    return None
