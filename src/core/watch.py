"""Watching a video for somebody: pictures from it, each with its time, and the words that are
spoken in it. With both, any model that can see tells what happens, and when. ffmpeg takes the
pictures and Whisper, the one from voice typing, hears the words. All of it on this PC.
"""
import asyncio
import base64
import json
import math
import os
import pathlib
import re
import shutil
import tempfile

VIDEOS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".mpg", ".mpeg", ".ogv", ".3gp", ".ts", ".flv", ".wmv"}
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MOST = 24                   # pictures from one video
ROOM = 3000                 # what they may take up together, in the model's own count (tokens)
LISTEN_S = 600              # so much of the sound is listened to
SPEECH = 1800           # tokens: the most that is kept of what is said
SOUND_S = .4                # shorter bits of speech are a cough, a click or the music


def is_video(p) -> bool:
    return isinstance(p, str) and pathlib.PurePath(p).suffix.lower() in VIDEOS


def clock(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


async def _run(*argv) -> bytes:
    p = await asyncio.create_subprocess_exec(*map(str, argv), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        return (await p.communicate())[0]
    finally:
        if p.returncode is None:                                # somebody pressed stop
            p.kill()


async def about(path: str) -> dict:
    """{"length": seconds, "sound": bool, "wide": width / height}; {} when it isn't a video that can be read."""
    out = await _run("ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,duration:stream_side_data=rotation", "-of", "json", path)
    try:
        d = json.loads(out or b"{}")
        v = next(s for s in d["streams"] if s["codec_type"] == "video")
        length = float(d["format"].get("duration") or v.get("duration") or 0)
        turned = any(abs(int(x.get("rotation", 0))) % 180 == 90 for x in v.get("side_data_list", []))
        w, h = (v["height"], v["width"]) if turned else (v["width"], v["height"])
        return {"length": length, "sound": any(s["codec_type"] == "audio" for s in d["streams"]), "wide": w / h} if length > 0 else {}
    except (ValueError, KeyError, StopIteration, ZeroDivisionError):
        return {}


def moments(length: float, share: int = 1) -> list[float]:
    """When to take the pictures: two a second, at least 8, never more than MOST in all, spread evenly."""
    n = min(MOST // share, max(8, math.ceil(length * 2)))
    return [(i + .5) * length / n for i in range(n)]


def picture_size(n: int, wide: float, share: int = 1) -> tuple[int, int]:
    """The fewer pictures, the bigger each may be. A model sees squares of 32 pixels, one token each."""
    w = min(28., math.sqrt(ROOM / share / n * wide))
    return max(4, round(w)) * 32, max(4, round(w / wide)) * 32


async def pictures(path: str, info: dict, share: int = 1) -> list[tuple[float, bytes]]:
    times = moments(info["length"], share)
    w, h = picture_size(len(times), info["wide"], share)
    few = asyncio.Semaphore(6)

    async def one(t):
        async with few:                                         # jumping to a moment is quick however long the film is
            return t, await _run("ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", f"scale={w}:{h}", "-q:v", "3", "-f", "image2pipe", "-c:v", "mjpeg", "-")
    return [(t, jpg) for t, jpg in await asyncio.gather(*map(one, times)) if jpg]


async def words(path: str, hear) -> list[tuple[float, str]]:
    """What is said in it, with the times. `hear` turns a sound file into [(start, end, text)]."""
    with tempfile.TemporaryDirectory(prefix="mkos-watch-") as d:
        wav = os.path.join(d, "sound.wav")
        await _run("ffmpeg", "-v", "error", "-t", LISTEN_S, "-i", path, "-vn", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000", wav)     # sound that begins later keeps its time
        if not os.path.exists(wav) or os.path.getsize(wav) < 16000:
            return []
        return [(a, t.strip()) for a, b, t in await hear(wav) if t.strip() and b - a >= SOUND_S]


async def watch(path: str, hear=None, share: int = 1):
    """→ ("note", what it is doing) …, then ("parts", [text and pictures for the model]) or ("error", why).
    `share`: how many videos are looked at for one question; together they get the room of one."""
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        yield "error", "I need ffmpeg to open videos. Update MKOS to get it."
        return
    info = await about(path) if os.path.isfile(path) else {}
    if not info:
        yield "error", f"I can't open {os.path.basename(path)}. It isn't there, or it isn't a video."
        return
    yield "note", f"Looking through {clock(info['length'])} of video"
    shots = await pictures(path, info, share)
    if not shots:
        yield "error", f"I couldn't take any picture from {os.path.basename(path)}. The file may be damaged."
        return
    said, heard = [], False
    if info["sound"] and hear:
        yield "note", "Listening to what is said"
        try:
            said, heard = await words(path, hear), True
        except Exception:                                       # no speech model on this PC: the pictures still tell most of it
            pass
    parts = [{"type": "text", "text": f"The video “{os.path.basename(path)}”, {clock(info['length'])} long. {len(shots)} pictures from it, each with its time:"}]
    for t, jpg in shots:
        parts += [{"type": "text", "text": f"<{t:.1f} seconds>" if info["length"] < 90 else f"<{clock(t)}>"},
                  {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}}]
    if said:
        script = "\n".join(f"[{clock(t)}] {w}" for t, w in said)
        more = "" if info["length"] <= LISTEN_S else f" (the first {LISTEN_S // 60} minutes)"
        parts.append({"type": "text", "text": f"What is said in it{more}:\n{_fit(script, SPEECH // share)}"})
    else:                                                       # so that nothing is made up when somebody asks for the words
        parts.append({"type": "text", "text": "It has no sound." if not info["sound"] else "Nobody speaks in it." if heard else "Its sound could not be listened to, so what is said in it is not known."})
    yield "parts", parts


def _fit(text: str, room: int) -> str:
    """The beginning of it that takes about this many tokens. Hindi, for example, needs far more of them for a letter than English."""
    used = 0.0
    for i, c in enumerate(text):
        used += 0.3 if c < "\u0250" else 1.0
        if used > room:
            return text[:max(text.rfind("\n", 0, i), text.rfind(" ", 0, i), 1)] + "\n(It goes on, but there is no room for more.)"
    return text


def thinner(parts: list) -> list:
    """Every second picture only, with its time: for a model that needs more room for each."""
    out, n = [], 0
    for p in parts:
        if isinstance(p, dict) and p.get("type") == "image_url":
            n += 1
            if n % 2 == 0:
                if out and out[-1].get("type") == "text" and out[-1]["text"].startswith("<"):
                    out.pop()
                continue
        out.append(p)
    return out


# ── named in the sentence instead of attached ─────────────────────────────
_LOOK = re.compile(r"\b(describe|explain|summari[sz]e|analy[sz]e|transcribe|watch|look at|what(?:'s| is| are| does| do| happens?| happened)|who|which|how many|when|where|tell me|is there|are there|read)\b", re.I)
_NAMED = re.compile(r"(?:\"([^\"]+)\"|“([^”]+)”|((?:~|/)?[\w\-./()]+))", re.U)
_NEWEST = re.compile(r"\b(?:describe|explain|summari[sz]e|analy[sz]e|transcribe|watch|look at|read|what(?:'s| is| happens| happened| does| do you see)(?: \w+){0,2} in|what(?:'s| is) on)\s+"
                     r"(?:my |the )?(?:last|latest|newest|most recent)\s+(?:screen )?(video|recording|clip|picture|photo|screenshot|image)\b", re.I)
_FILES = re.compile(r"\b(move|copy|rename|delete|remove|open|play|send|convert|cut|trim|compress|put|save)\b", re.I)       # something is to be done with it
# asked about what was shown just before: "and what is he wearing?"
# Only when it clearly means the picture: "it" and "when" alone are in every second question.
AGAIN = re.compile(r"\b(videos?|clips?|film|movie|recording|pictures?|photos?|images?|screenshots?|scenes?|frames?|background|foreground"
                   r"|he|she|him|her|his|hers|wear(?:s|ing)?|colou?rs?|in it|on it|say it|it say|read it|look(?:s|ing)? (?:again|closer)|see|seen|visible"
                   r"|(?:is|was|gets?) (?:said|shown|written)|at the (?:start|beginning|end)|(?:at|after|before) (?:second )?\d+(?::\d\d| ?s(?:ec(?:onds?)?)?)?)\b", re.I)


def _newest(kind: str) -> str:
    home = pathlib.Path.home()
    ends, dirs = (VIDEOS, ("Videos", "Pictures", "Downloads")) if kind in ("video", "recording", "clip") else (PICTURES, ("Pictures", "Downloads"))
    here = [f for d in dirs for f in (home / d).glob("*") if f.suffix.lower() in ends and f.is_file()
            and (kind not in ("recording", "screenshot") or kind[:6] in f.name.lower())]
    return str(max(here, key=lambda f: f.stat().st_mtime)) if here else ""


def _search(name: str) -> str:
    """A file of this name in the home folder, the newest when there are several. First where pictures and videos usually are."""
    home = pathlib.Path.home()
    for top in (*(home / d for d in ("Videos", "Pictures", "Downloads", "Desktop", "Documents")), home):
        hits, seen = [], 0
        for base, dirs, names in os.walk(top):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "venv", "__pycache__")]
            hits += [os.path.join(base, n) for n in names if n.lower() == name.lower()]
            seen += len(names)
            if seen > 60_000:
                break
        if hits:
            return max(hits, key=os.path.getmtime)
    return ""


def named(text: str) -> str:
    """The picture or video a question is about: “what happens in party.mp4?”, “describe my last recording”. "" for none."""
    if not _LOOK.search(text) or _FILES.search(text):
        return ""
    for m in _NAMED.finditer(text):
        name = next(g for g in m.groups() if g).rstrip(".,;:!?")
        if pathlib.PurePath(name).suffix.lower() not in VIDEOS | PICTURES:
            continue
        p = pathlib.Path(name).expanduser()
        if p.is_absolute():                                     # a whole path is meant, also when nothing is there
            return str(p)
        if where := _search(p.name):
            return where
    m = _NEWEST.search(text)
    return _newest(m[1].lower()) if m else ""
