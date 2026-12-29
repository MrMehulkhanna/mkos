"""“Make a picture of …”: hands the sentence to mkos-make and tells how far it is.

What it can make, and with which model, is in iso/…/lib/mkos/making.py, shared
with the command and the model list in Settings.
"""
import asyncio
import os
import pathlib
import re
import shutil
import signal
import sys
import time

from core import activity

ROOT = pathlib.Path(__file__).resolve().parents[2] / "iso/airootfs/usr/local"
for lib in (ROOT / "lib/mkos", pathlib.Path("/usr/local/lib/mkos")):
    if (lib / "making.py").is_file():
        if str(lib) not in sys.path:
            sys.path.append(str(lib))
        break
try:
    import making
except ImportError:                                         # an older installation: the assistant answers as before
    making = None

_EDIT = re.compile(r"^\s*(?:please )?(make (?:it|this|the|him|her|them|me)\b|turn (?:it|this|the)\b|change\b|edit\b|remove\b|add\b|replace\b|put\b|give (?:it|him|her|me)\b|colou?r\b|"
                   r"animate\b|let (?:it|him|her|them)\b)", re.I)
_MOVE = re.compile(r"\b(animate|video|clip|move|moving|moves)\b", re.I)


_last: dict[str, tuple[float, dict]] = {}                    # conversation → when, and what was made


def remember(conversation: str, job: dict, path: str) -> None:
    _last[conversation] = (time.time(), {**job, "path": path})
    while len(_last) > 50:
        _last.pop(next(iter(_last)))


def before(conversation: str) -> dict | None:
    """The picture or clip made in this conversation in the last 20 minutes, while its file is still there."""
    at, job = _last.get(conversation, (0, None))
    return job if job and time.time() - at < 1200 and os.path.isfile(job["path"]) else None


def wants(text: str, images: list[str], conversation: str = "") -> dict | None:
    """What to make, or None. With a photo attached: what to change in it. Right after a picture: "now make a cat"."""
    if not making:
        return None
    if job := making.wants(text):
        return {**job, "photo": images[0] if images else ""}
    if len(images) == 1 and _EDIT.match(text):
        return {"kind": "video" if _MOVE.search(text) else "picture", "prompt": text.strip(), "shape": "wide", "seconds": 3, "photo": images[0]}
    if not images and conversation and hasattr(making, "follow"):
        return making.follow(text, before(conversation))
    return None


def chosen(text: str, images: list[str], conversation: str, make: str) -> dict:
    """The picture or video model was picked in the list, so every message is a wish for it. What the words say themselves still counts."""
    job = wants(text, images[:1], conversation)
    if job and (job.get("photo") or making.wants(text)):
        return job
    return {"prompt": text.strip()[:900], "shape": "wide", "seconds": 3, "photo": images[0] if images else "", **(job or {}), "kind": make}


# A chat model can't make anything, yet a small one sometimes says that it did.
_BOAST = re.compile(r"\b(?:picture|image|photo|drawing|video|clip|animation)\b[^.!?\n]{0,80}\b(?:has been|have been|was|is now) (?:successfully )?(?:made|created|generated|drawn)\b|"
                    r"\b(?:i have|i've|i) (?:just |now |successfully )?(?:made|created|generated|drawn|drew)\b[^.!?\n]{0,40}\b(?:picture|image|photo|drawing|video|clip|animation)\b", re.I)
_WISH = re.compile(r"\b(?:make|create|generate|draw|paint|render|animate)\b", re.I)


def boast(asked: str, answer: str) -> str:
    """What to add when the answer claims a picture that nobody made; else nothing."""
    if len(answer) > 400 or not _WISH.search(asked) or not _BOAST.search(answer):
        return ""
    return "\n\nCorrection: nothing was made, this was only text. Write it like “make a picture of a cat in the snow”, or pick the picture model in the list at the top."


def uncensored() -> bool:
    """The edition chosen in Settings > AI, for the choice of a chat model too."""
    return bool(making) and making.uncensored()


def ready(job: dict) -> str:
    """Nothing, or why it can't start."""
    which = making.best(job["kind"])
    lack = making.missing(which)
    return "" if not lack else (f"I need a model for that first: “{making.SETS[which]['title']}” in Settings › AI, {making.size_gb(which, lack)} GB. "
                                "After that it works without internet.")


async def run(job: dict, jid: str):
    """→ ("note", how far it is) …, then ("file", path) or ("error", why)."""
    tool = ROOT / "bin/mkos-make"
    argv = [str(tool) if tool.is_file() else shutil.which("mkos-make") or "mkos-make", job["kind"], "--no-open", "--shape", job["shape"], "--seconds", str(job["seconds"])]
    argv += ["--from", job["photo"]] if job.get("photo") else []
    p = await asyncio.create_subprocess_exec(*argv, "--", job["prompt"], stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
    errors, made = asyncio.create_task(p.stderr.read()), ""
    try:
        line = asyncio.create_task(p.stdout.readline())
        while True:
            await asyncio.wait({line}, timeout=1)
            if activity.stopped(jid):
                raise activity.Cancelled()
            if not line.done():
                continue
            said = line.result().decode("utf-8", "replace").strip()
            if not line.result():
                break
            if said.startswith("saved "):
                made = said[6:]
            elif said:
                yield "note", said
            line = asyncio.create_task(p.stdout.readline())
        await p.wait()
        if made and p.returncode == 0:
            yield "file", made
        else:
            why = (await errors).decode("utf-8", "replace").strip().splitlines()
            yield "error", why[-1] if why else "It stopped without saying why."
    finally:
        if p.returncode is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)            # the program it started as well
            except ProcessLookupError:
                pass
