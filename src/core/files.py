"""What the task agent does with the user's files, without opening an app.

Only visible folders and files in the home folder. Nothing here overwrites or
deletes: a name that is taken is a reason to stop. Whoever calls this asks the
user before a file of theirs is moved, renamed or changed.
"""
import fnmatch
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from collections import Counter

TEXT = (".txt", ".md", ".csv", ".tsv", ".log", ".json", ".ini", ".srt", ".html", ".py", ".sh", ".tex")
GROUPS = {"pdf": ("pdf",), "picture": ("jpg", "jpeg", "png", "webp", "gif", "heic"), "photo": ("jpg", "jpeg", "png", "heic"), "image": ("jpg", "jpeg", "png", "webp", "gif"),
          "video": ("mp4", "mkv", "mov", "webm", "avi"), "song": ("mp3", "flac", "ogg", "m4a", "wav"), "music": ("mp3", "flac", "ogg", "m4a", "wav"),
          "text": ("txt", "md"), "csv": ("csv",), "zip": ("zip",), "document": ("pdf", "docx", "odt", "txt", "md"), "spreadsheet": ("xlsx", "ods", "csv")}


def home() -> pathlib.Path:
    return pathlib.Path.home().resolve()


def short(p: pathlib.Path) -> str:
    return "~/" + str(p.relative_to(home())) if p != home() else "~"


def place(path: str) -> tuple[pathlib.Path, str]:
    """A path a model wrote → the real one inside the home folder, or why not."""
    path = path.strip().strip("'\"“”")
    # models write the home folder of an example: /home/user/…, /home/yourname/…
    path = re.sub(r"^/home/[^/]+/", "", path) if not path.startswith(str(home()) + "/") else path
    p = pathlib.Path(os.path.expanduser(path))
    p = (p if p.is_absolute() else home() / p).resolve()
    if not p.is_relative_to(home()) or any(x.startswith(".") for x in p.relative_to(home()).parts):
        return p, "only visible folders and files in the home folder"
    if not p.exists() and p.parent.is_dir():                # documents/Todo.TXT → Documents/todo.txt
        same = [x for x in p.parent.iterdir() if x.name.lower() == p.name.lower()]
        p = same[0] if len(same) == 1 else p
    return p, ""


def known(path: str) -> str:
    """“trip.txt”, and it is in Documents: people leave the folder out. Only when there is one such file."""
    p, err = place(path)
    if err or p.exists() or "/" in path.strip(" /"):
        return path
    hit = [q for d in ("Documents", "Desktop", "Downloads", "Pictures", "Music", "Videos") if (q := place(f"{d}/{path.strip()}")[0]).exists()]
    return short(hit[0]) if len(hit) == 1 else path


def where(name: str) -> str:
    """The one file of this name, however deep it lies. Nothing when there is none, or more than one."""
    hit, seen = [], 0
    for base, dirs, names in os.walk(home()):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__"))
        seen += len(names)
        hit += [pathlib.Path(base) / n for n in names if n.lower() == name.lower()]
        if seen > 60_000 or len(hit) > 1:
            break
    return short(hit[0]) if len(hit) == 1 else ""


def visible(folder: pathlib.Path) -> list[pathlib.Path]:
    return sorted((x for x in folder.iterdir() if not x.name.startswith(".")), key=lambda x: x.name.lower())


def match(what: str) -> tuple[list[pathlib.Path], str]:
    """"Downloads/*.pdf", "Downloads/may.pdf" or a folder → the files meant."""
    folder, _, pattern = what.strip().strip("'\"").rpartition("/")
    if not re.search(r"[*?]", pattern):
        p, err = place(what)
        return ([p], "") if not err and p.exists() else ([], err or f"there is no {what}")
    d, err = place(folder or ".")
    if err or not d.is_dir():
        return [], err or f"there is no folder {folder}"
    m = re.fullmatch(r"(.*)\{([^{}]+)\}(.*)", pattern)       # *.{jpg,png}
    each = [f"{m[1]}{x.strip()}{m[3]}" for x in m[2].split(",")] if m else [pattern]
    hit = [x for x in visible(d) if x.is_file() and any(fnmatch.fnmatch(x.name.lower(), e.lower()) for e in each)]
    return hit, "" if hit else f"no file in {short(d)} fits {pattern}. There is: " + (", ".join(x.name for x in visible(d)[:20]) or "nothing")


def contents(p: pathlib.Path, limit: int = 6000) -> str:
    """The words in a file: plain text, PDF, Word, sheets. Empty when it has none that can be read."""
    try:
        if p.suffix.lower() == ".pdf":
            return subprocess.run(["pdftotext", "-layout", "-l", "20", str(p), "-"], capture_output=True, text=True, timeout=20).stdout[:limit]
        if p.suffix.lower() in (".docx", ".odt", ".xlsx", ".ods", ".pptx"):
            import sys
            lib = next((x for x in (str(pathlib.Path(__file__).resolve().parents[2] / "iso/airootfs/usr/local/lib/mkos"), "/usr/local/lib/mkos") if os.path.isdir(x)), "")
            if lib not in sys.path:
                sys.path.append(lib)
            import filekit
            if p.suffix.lower() in (".xlsx", ".ods"):
                return "\n".join(f"{s.name}:\n" + "\n".join(", ".join(r) for r in s.rows[:200]) for s in filekit.read_sheets(p))[:limit]
            said = lambda b: " ".join(t if isinstance(t, str) else str(t[0]) for t in b) if isinstance(b, (list, tuple)) else str(b)
            return "\n".join(said(b[-1]) for b in filekit.read_doc(p) if b[0] in ("heading", "para", "item"))[:limit]
        raw = p.read_bytes()[:limit * 4]
        return "" if b"\0" in raw else raw.decode("utf-8", "replace")[:limit]
    except Exception:                                       # a damaged file has nothing to read
        return ""


def inside(p: pathlib.Path) -> str:
    """What a folder holds: counted here, because a small model counts a list wrong."""
    all_ = visible(p)
    names, folders = [x for x in all_ if not x.is_dir()], [x for x in all_ if x.is_dir()]
    many = lambda n, what: f"{n} {what}" + ("" if n == 1 else "s")
    ends = Counter(x.suffix.lower().lstrip(".") or "without an ending" for x in names)
    sorts = [f"{n} {e}" for e, n in ends.most_common(8)] if len(ends) > 1 else []
    for sort in ("picture", "video", "song"):               # jpg and png are pictures
        kinds = [e for e in ends if e in GROUPS[sort]]
        sorts += [many(sum(ends[e] for e in kinds), sort)] if len(kinds) > 1 else []
    return (f"{short(p)} holds {many(len(names), 'file')} and {many(len(folders), 'folder')}" + (f" ({', '.join(sorts)})" if sorts else "")
            + (": " + ", ".join(x.name + ("/" if x.is_dir() else "") for x in all_[:80]) if all_ else ""))


def read(path: str) -> tuple[bool, str]:
    p, err = place(path)
    if err or not p.exists():
        near = ", ".join(x.name for x in visible(p.parent)[:20]) if not err and p.parent.is_dir() else ""
        return False, err or f"there is no {path}" + (f". In that folder: {near}" if near else "")
    if p.is_dir():
        return True, inside(p)
    got = contents(p).strip()
    return bool(got), f"{short(p)} says:\n{got}" if got else f"{short(p)} has no text that can be read"


def find(words: str, folder: str = "") -> tuple[bool, str]:
    """Files whose name or text has these words, with the line that shows it."""
    d, err = place(folder or ".")
    if err or not d.is_dir():
        return False, err or f"there is no folder {folder}"
    want = [w for w in re.findall(r"\w+", words.lower()) if len(w) > 2] or [words.lower()]
    stem = [re.sub(r"(ies|es|s)$", "", w) if len(w) > 4 else w for w in want]
    out, seen = [], 0
    for base, dirs, names in os.walk(d):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for n in sorted(names):
            p, seen = pathlib.Path(base) / n, seen + 1
            if n.startswith(".") or seen > 3000 or len(out) >= 12:
                continue
            body = contents(p, 40_000) if p.suffix.lower() in TEXT + (".pdf", ".docx", ".odt", ".xlsx") and p.stat().st_size < 20_000_000 else ""
            line = next((x.strip() for x in body.splitlines() if all(w in x.lower() for w in stem)), "")
            if line or all(w in n.lower() for w in stem) or body and all(w in body.lower() for w in stem):
                out.append(f"{short(p)}" + (f" (line: “{line[:120]}”)" if line else ""))
    return bool(out), f"files about “{words}”: " + "; ".join(out) if out else f"no file in {short(d)} has “{words}” in its name or text"


def plan_move(what: str, to: str) -> tuple[list[tuple[pathlib.Path, pathlib.Path]], str]:
    """What goes where. Refuses before anything is touched when one name is taken."""
    files, err = match(what)
    if err:
        return [], err
    to = to.strip().strip("'\"")
    if "/" not in to.rstrip("/") and not (home() / to.strip("/")).is_dir():
        to = f"{files[0].parent.relative_to(home())}/{to}"  # "to notes.txt": a new name, in the same folder
    d, err = place(to)
    if err:
        return [], err
    folder = len(files) > 1 or d.is_dir() or to.endswith("/") or not d.suffix or files[0].is_dir()
    if files[0].is_dir() and not d.exists():
        folder = False
    pairs = [(f, d / f.name if folder else d) for f in files]
    taken = [b for a, b in pairs if b.exists()]
    return (pairs, "") if not taken else ([], f"{short(taken[0])} is there already")


def carry(pairs: list[tuple[pathlib.Path, pathlib.Path]], copy: bool = False) -> tuple[bool, str]:
    done = []
    for a, b in pairs:
        if b.exists() or not a.exists():
            return False, f"{short(b)} is there already" if b.exists() else f"{short(a)} is gone"
        b.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if a.is_dir() else shutil.copy2)(a, b) if copy else shutil.move(a, b)
        done.append(b)
    ok = all(b.exists() for b in done) and (copy or not any(a.exists() for a, _ in pairs))
    return ok, ("copied " if copy else "moved ") + "; ".join(f"{a.name} → {short(b)}" for a, b in pairs[:12]) + (f" and {len(pairs) - 12} more" if len(pairs) > 12 else "")


def change(path: str, new: str, old: str = "") -> tuple[bool, str]:
    """Put a line at the end of a text file, or new words in place of old ones that are there once."""
    p, err = place(path)
    if err or not p.is_file():
        return False, err or f"there is no {path}"
    if p.suffix.lower() not in (".txt", ".md", ".csv"):
        return False, "only .txt, .md or .csv files are changed this way"
    try:
        was = p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:                              # better no change than a broken file
        return False, f"{short(p)} is not plain text"
    if old:
        if was.count(old) != 1:
            return False, f"“{old[:60]}” is in {short(p)} {was.count(old)} times, not once"
        # a whole line that goes takes its line break with it
        now = re.sub(rf"(?m)^{re.escape(old)}(?:\n|\Z)", "", was) if not new and old in was.splitlines() else was.replace(old, new)
    else:
        now = was + ("" if not was or was.endswith("\n") else "\n") + new.strip("\n") + "\n"
    if now == was or not old and not new.strip():
        return False, f"that would change nothing in {short(p)}: give the old words and the new ones"
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(now.encode())
        shutil.copymode(p, tmp)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return p.read_bytes().decode() == now, f"changed {short(p)}: " + (f"“{old[:60]}” is gone" if old and not new else f"“{old[:60]}” is now “{new[:60]}”" if old else f"added “{new.strip()[:100]}” at the end")
