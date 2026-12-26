"""What MKOS Files Viewer (mkos-open) knows about files: archives, sheets, documents, slides, text.

No window code here and nothing to install: archives go through bsdtar, the office
formats are zip files with XML inside and are read directly. Nothing in this file
ever changes the file it was given, except save_text and save_csv.
"""
import csv
import datetime
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ARCHIVE = {"zip", "7z", "rar", "tar", "gz", "tgz", "bz2", "tbz2", "tbz", "xz", "txz", "zst", "tzst", "lz", "lz4", "lzma", "cab", "iso", "cpio", "deb", "rpm", "jar", "apk", "cbz", "cbr", "xar", "z"}
PICTURE = {"png", "jpg", "jpeg", "jpe", "jfif", "webp", "gif", "bmp", "svg", "svgz", "avif", "heic", "heif", "jxl", "tif", "tiff", "ico", "tga", "qoi", "pnm", "ppm", "pgm", "pbm", "exr", "hdr", "dds"}
SHEET = {"xlsx", "xlsm", "xltx", "xltm", "ods", "ots", "csv", "tsv", "tab"}
DOC = {"docx", "docm", "dotx", "odt", "ott"}
SLIDES = {"pptx", "pptm", "ppsx", "odp"}
MEDIA = {"mp4", "m4v", "mkv", "webm", "mov", "avi", "mpg", "mpeg", "ogv", "wmv", "flv", "3gp", "mp3", "m4a", "aac", "flac", "ogg", "oga", "opus", "wav", "wma", "aiff"}
TEXT = {"txt", "md", "markdown", "log", "json", "xml", "yaml", "yml", "toml", "ini", "conf", "cfg", "py", "js", "ts", "css", "html", "htm", "sh", "c", "h", "cpp", "java", "rs", "go", "lua", "qml", "sql", "tex", "srt", "vtt", "desktop", "env", "bat", "ps1", "diff", "patch", "rst", "org", "nfo", "ics", "vcf", "eml"}
OLD_OFFICE = {"doc", "xls", "ppt", "rtf", "pub", "wps", "xlsb", "pages", "numbers", "key"}
BIG = 400 * 2**20                # an office part larger than this is not read into memory
MAX_ROWS, MAX_COLS = 200_000, 2_000
TEXT_LIMIT = 8 * 2**20


class NeedPassword(Exception):
    """wrong=True when a password was given and it did not fit."""
    def __init__(self, wrong=False):
        super().__init__("wrong password" if wrong else "password needed")
        self.wrong = wrong


class Problem(Exception):
    """Something to tell the user, in plain words."""


def ext(path):
    return Path(path).suffix.lower().lstrip(".")


def kind(path):
    """archive, picture, pdf, sheet, doc, slides, media, text, old (old office) or other."""
    e = ext(path)
    for name, group in (("archive", ARCHIVE), ("picture", PICTURE), ("sheet", SHEET), ("doc", DOC), ("slides", SLIDES), ("media", MEDIA), ("text", TEXT), ("old", OLD_OFFICE)):
        if e in group:
            return name
    if e == "pdf":
        return "pdf"
    return sniff(path)


def sniff(path):
    """A file whose name says nothing: look at how it starts."""
    try:
        with open(path, "rb") as f:
            b = f.read(8192)
    except OSError:
        return "other"
    if b[:5] == b"%PDF-":
        return "pdf"
    if b[:4] in (b"PK\3\4", b"Rar!", b"\x28\xb5\x2f\xfd") or b[:6] in (b"7z\xbc\xaf\x27\x1c", b"\xfd7zXZ\0") or b[:2] == b"\x1f\x8b" or b[:3] == b"BZh" or b[257:262] == b"ustar":
        return "archive"
    if b[:8] == b"\x89PNG\r\n\x1a\n" or b[:3] == b"\xff\xd8\xff" or b[:4] == b"GIF8" or (b[:4] == b"RIFF" and b[8:12] == b"WEBP"):
        return "picture"
    return "other" if b"\0" in b else "text"


def human(n):
    for u in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return f"{n:.0f} {u}" if u == "bytes" or n >= 100 else f"{n:.1f} {u}"
        n /= 1000


def free_name(path):
    """The path itself, or "name (2)", "name (3)" … if it is taken."""
    p = Path(path)
    if not os.path.lexists(p):
        return p
    stem, tail = (p.name, "") if p.is_dir() else (p.stem, p.suffix)
    n = 2
    while os.path.lexists(p.with_name(f"{stem} ({n}){tail}")):
        n += 1
    return p.with_name(f"{stem} ({n}){tail}")


# ── archives ─────────────────────────────────────────────────────────────────
def bsdtar(args, password=None, out=subprocess.DEVNULL, stop=None):
    """Run bsdtar. It asks for a password on stdin and would ask for ever, so it is answered once."""
    p = subprocess.Popen(["bsdtar", *args], stdin=subprocess.PIPE, stdout=out, stderr=subprocess.PIPE, start_new_session=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
    err, asked = b"", 0
    if stop is not None:
        stop.append(p)
    try:
        while chunk := os.read(p.stderr.fileno(), 65536):
            err = (err + chunk)[-200_000:]
            if err.count(b"Enter passphrase:") > asked:
                asked += 1
                if password is None or asked > 1:
                    p.kill()
                    raise NeedPassword(password is not None)
                p.stdin.write(password.encode() + b"\n")
                p.stdin.flush()
    finally:
        p.stdin.close()
        p.stderr.close()
        p.wait()
    return p.returncode, err.decode("utf-8", "replace")


def single(path):
    """For notes.txt.gz and the like, one packed file and no archive: a function that opens it. None for real archives."""
    import bz2
    import gzip
    import lzma
    e = ext(path)
    how = {"gz": gzip.open, "bz2": bz2.open, "xz": lzma.open, "lzma": lzma.open}.get(e)
    if e == "zst":
        try:
            from compression import zstd
            how = zstd.open
        except ImportError:
            return None
    if not how or re.search(r"\.(tar|cpio)\.\w+$", str(path).lower()):
        return None
    try:
        with how(path) as f:
            head = f.read(512)
    except (OSError, EOFError, ValueError, lzma.LZMAError):
        raise Problem("This file is damaged.")
    return None if head[257:262] == b"ustar" or head[:6] in (b"070701", b"070702", b"070707") else lambda: how(path)


def unpack(opener, dst):
    try:
        with opener() as f, open(dst, "wb") as out:
            shutil.copyfileobj(f, out, 2**20)
    except (EOFError, ValueError, OSError) as e:
        Path(dst).unlink(missing_ok=True)
        if getattr(e, "errno", None):
            raise
        raise Problem("This file is damaged.")
    except Exception:
        Path(dst).unlink(missing_ok=True)
        raise Problem("This file is damaged.")


ROW = re.compile(r"^(\S{10,11})\s+\d+\s+\d+\s+\d+\s+(\d+)\s+(\w{3}\s+\d+\s+[\d:]+)\s(.*)$")


def unescape(s):
    """bsdtar prints odd characters as \\n, \\\\ or \\ooo."""
    if "\\" not in s:
        return s
    table = {"n": 10, "t": 9, "r": 13, "a": 7, "b": 8, "f": 12, "v": 11, "\\": 92, "s": 32}
    out, i, raw = bytearray(), 0, s.encode()
    while i < len(raw):
        if raw[i] == 92 and i + 1 < len(raw):
            m = re.match(rb"[0-7]{3}", raw[i + 1:i + 4])
            if m:
                out.append(int(m[0], 8) & 255)
                i += 4
                continue
            c = chr(raw[i + 1])
            if c in table:
                out.append(table[c])
                i += 2
                continue
        out.append(raw[i])
        i += 1
    return out.decode("utf-8", "surrogateescape")


def list_archive(path):
    """[{name, size, dir, date, raw}]; folders that the archive only implies are added."""
    if os.path.getsize(path) == 0:
        raise Problem("This file is empty.")
    if single(path):
        name = Path(path).stem
        return [{"name": name, "size": -1, "dir": False, "date": "", "raw": name, "link": False}]
    with tempfile.TemporaryFile() as t:
        rc, err = bsdtar(["--numeric-owner", "-tvf", os.path.abspath(path)], out=t)
        t.seek(0)
        lines = t.read().decode("utf-8", "surrogateescape").split("\n")
    items, seen = [], set()
    for line in lines:
        m = ROW.match(line)
        if not m:
            continue
        mode, size, date, name = m.groups()
        if mode[0] in "lh":
            name = re.split(r" -> | link to ", name, maxsplit=1)[0]
        name = unescape(name)
        clean = "/".join(x for x in name.split("/") if x not in ("", "."))
        if not clean or clean in seen:
            continue
        seen.add(clean)
        items.append({"name": clean, "size": int(size), "dir": mode[0] == "d", "date": date, "raw": name, "link": mode[0] in "lh"})
    if not items and rc:
        raise Problem("This archive can't be read. It may be damaged or not fully downloaded.")
    for i in list(items):
        parts = i["name"].split("/")[:-1]
        for n in range(1, len(parts) + 1):
            d = "/".join(parts[:n])
            if d not in seen:
                seen.add(d)
                items.append({"name": d, "size": 0, "dir": True, "date": "", "raw": "", "link": False})
    return items


def pattern(name):
    return re.sub(r"([\[\]*?\\])", r"\\\1", name)


def extract_one(path, raw, into, password=None):
    """One file out of an archive, to look at. Returns where it is."""
    out = Path(into) / (Path(raw).name or "file")
    if one := single(path):
        unpack(one, out)
        out.chmod(0o600)
        return out
    with open(out, "wb") as f:
        rc, err = bsdtar(["-xOf", os.path.abspath(path), "--", pattern(raw)], password, out=f)
    if rc:
        out.unlink(missing_ok=True)
        raise Problem("This file is damaged inside the archive.")
    out.chmod(0o600)
    return out


def extract_all(path, dest=None, password=None, stop=None):
    """Everything into a new folder beside the archive. Returns (folder, number of unsafe entries left out)."""
    path = Path(path).resolve()
    name = re.sub(r"\.(tar\.\w+|\w+)$", "", path.name) or path.name
    parent = Path(dest) if dest else path.parent
    if not os.access(parent, os.W_OK):
        raise Problem("This folder can't be written to. Choose another one.")
    if one := single(path):
        final = free_name(parent / path.stem)
        unpack(one, final)
        return final, 0
    need = sum(i["size"] for i in list_archive(path))
    if need > shutil.disk_usage(parent).free:
        raise Problem(f"Not enough space: the files need {human(need)}.")
    tmp = Path(tempfile.mkdtemp(prefix=f".{name[:80]}.", dir=parent))
    try:
        rc, err = bsdtar(["-xf", str(path), "-C", str(tmp)], password, stop=stop)
        unsafe = [x for x in err.splitlines() if "Path contains '..'" in x or "through symlink" in x]
        rest = [x for x in err.splitlines() if x.strip() and x not in unsafe and "Removing leading" not in x and "Error exit delayed" not in x and "passphrase" not in x]
        if rc and (rest or not unsafe):
            raise Problem("The archive is damaged, so nothing was extracted.")
        tmp.chmod(0o755)
        top = list(tmp.iterdir())
        if len(top) == 1 and top[0].is_dir() and not top[0].is_symlink():        # already one folder: don't wrap it twice
            final = free_name(parent / top[0].name)
            top[0].rename(final)
        else:
            final = free_name(parent / name)
            tmp.rename(final)
        return final, len(unsafe)
    finally:
        if tmp.exists():
            subprocess.run(["chmod", "-R", "u+rwX", "--", str(tmp)], capture_output=True)
            shutil.rmtree(tmp, ignore_errors=True)


def make_zip(paths, out, progress=None):
    """A new zip from files and folders. Never overwrites."""
    out = free_name(out)
    part = out.with_name(f".{out.name}.part")
    files = []
    for p in map(Path, paths):
        files.append((p, p.name))
        if p.is_dir() and not p.is_symlink():
            for root, dirs, names in os.walk(p):
                for n in sorted(dirs + names):
                    q = Path(root) / n
                    files.append((q, str(Path(p.name) / q.relative_to(p))))
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for i, (p, name) in enumerate(files):
                if p.is_symlink() and not p.exists() or not (p.is_file() or p.is_dir()) or p in (part, out):
                    continue
                if p.is_symlink() and p.is_dir():
                    continue
                z.write(p, name)
                if progress:
                    progress((i + 1) / len(files))
        os.link(part, out) if not os.path.lexists(out) else None
    except PermissionError as e:
        raise Problem(f"Can't read {Path(e.filename or '').name or 'one of the files'}.")
    finally:
        part.unlink(missing_ok=True)
    return out


# ── the office formats ───────────────────────────────────────────────────────
class Office:
    """A zip with XML parts. Names are used without their namespaces."""

    def __init__(self, path):
        try:
            self.z = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError):
            with open(path, "rb") as f:
                locked = f.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
            raise Problem("This file is locked with a password. Open it in LibreOffice." if locked else "This file is damaged, or it isn't what its name says.")
        self.names = set(self.z.namelist())

    def raw(self, name):
        if name not in self.names:
            return None
        if self.z.getinfo(name).file_size > BIG:
            raise Problem("This file is too large to show here.")
        try:
            return self.z.read(name)
        except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError):
            raise Problem("This file is damaged.")

    def xml(self, name):
        b = self.raw(name)
        if b is None:
            return None
        try:
            root = ET.fromstring(b)
        except ET.ParseError:
            raise Problem("This file is damaged.")
        return root

    def rels(self, part):
        """{id: target path} of a part."""
        d, n = part.rsplit("/", 1) if "/" in part else ("", part)
        root = self.xml(f"{d}/_rels/{n}.rels" if d else f"_rels/{n}.rels")
        out = {}
        for r in root if root is not None else ():
            t = r.get("Target", "")
            out[r.get("Id")] = t if r.get("TargetMode") == "External" else os.path.normpath(t[1:] if t.startswith("/") else os.path.join(d, t))
        return out


def tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def attr(e, name, default=None):
    """An attribute by its plain name, whatever its namespace."""
    for k, v in e.attrib.items():
        if k.rsplit("}", 1)[-1] == name:
            return v
    return default


def find(e, *path):
    for name in path:
        e = next((c for c in e if tag(c) == name), None) if e is not None else None
    return e


# ── sheets ───────────────────────────────────────────────────────────────────
BUILTIN = {1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%", 11: "0.00E+00", 14: "yyyy-mm-dd", 15: "d-mmm-yy", 16: "d-mmm", 17: "mmm-yy", 18: "h:mm AM/PM", 19: "h:mm:ss AM/PM",
           20: "h:mm", 21: "h:mm:ss", 22: "yyyy-mm-dd h:mm", 37: "#,##0", 38: "#,##0", 39: "#,##0.00", 40: "#,##0.00", 45: "mm:ss", 46: "[h]:mm:ss", 47: "mm:ss", 49: "@"}


def column(name):
    n = 0
    for c in name:
        n = n * 26 + ord(c) - 64
    return n - 1


def letters(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def bare(fmt):
    """The number format without quoted text, escapes, colours and fillers."""
    return re.sub(r'"[^"]*"|\\.|_.|\*.|\[(?!h+\]|m+\]|s+\])[^\]]*\]', "", fmt)


def is_date(fmt):
    b = bare(fmt.split(";")[0]).lower().replace("general", "")
    return bool(re.search(r"[ydhs]|m", b)) and not re.search(r"[0#?]", b.replace(".0", "").replace(".00", ""))


def general(v):
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return f"{v:.10g}"


def show_date(v, fmt, base1904=False):
    b = bare(fmt.split(";")[0])
    if m := re.search(r"\[(h+|m+|s+)\]", b.lower()):
        unit = m[1][0]
        secs = round(v * 86400)
        if unit == "h":
            return f"{secs // 3600}:{secs // 60 % 60:02d}" + (f":{secs % 60:02d}" if "ss" in b.lower() else "")
        return f"{secs // 60}:{secs % 60:02d}" if unit == "m" else str(secs)
    if not base1904 and v < 60:
        v += 1                                       # Excel believes 1900 was a leap year
    try:
        t = datetime.datetime(1904, 1, 1) + datetime.timedelta(days=v) if base1904 else datetime.datetime(1899, 12, 30) + datetime.timedelta(days=v)
    except OverflowError:
        return general(v)
    t = (t + datetime.timedelta(microseconds=500_000)).replace(microsecond=0)
    half = re.search(r"am/pm|a/p", b, re.I)
    clean = re.sub(r'"([^"]*)"|\\(.)', lambda m: "\0" + (m[1] if m[1] is not None else m[2]) + "\0", re.sub(r"\[[^\]]*\]|_.|\*.", "", fmt.split(";")[0]))
    out, last = "", ""
    for i, piece in enumerate(clean.split("\0")):
        if i % 2:
            out += piece
            continue
        toks = re.findall(r"am/pm|a/p|y+|m+|d+|h+|s+(?:\.0+)?|.", piece, re.I)
        for j, k in enumerate(toks):
            c = k.lower()
            nxt = next((x.lower()[0] for x in toks[j + 1:] if x.lower()[0] in "ymdhs"), "")
            if c in ("am/pm", "a/p"):
                out += "AM" if t.hour < 12 else "PM"
            elif c[0] == "y":
                out += f"{t.year % 100:02d}" if len(c) <= 2 else str(t.year)
            elif c[0] == "m" and (last == "h" or nxt == "s"):
                out += f"{t.minute:02d}" if len(c) > 1 else str(t.minute)
            elif c[0] == "m":
                out += [str(t.month), f"{t.month:02d}", t.strftime("%b"), t.strftime("%B"), t.strftime("%b")[0]][min(len(c), 5) - 1]
            elif c[0] == "d":
                out += [str(t.day), f"{t.day:02d}", t.strftime("%a"), t.strftime("%A")][min(len(c), 4) - 1]
            elif c[0] == "h":
                h = (t.hour % 12 or 12) if half else t.hour
                out += f"{h:02d}" if len(c) > 1 else str(h)
            elif c[0] == "s":
                out += f"{t.second:02d}" if len(c) > 1 else str(t.second)
            else:
                out += k
            if c[0] in "ymdhs":
                last = c[0]
    return out.strip()


NUMBER = re.compile(r"[0#?][0#?,]*(?:\.[0#?]*)?(?:E\+0+)?,*|\.[0#?]+,*")


def show_number(v, fmt="General", base1904=False):
    """A number the way the sheet's own format writes it (the common formats; anything odd stays plain)."""
    if not fmt or fmt.lower() == "general" or fmt == "@":
        return general(v)
    if is_date(fmt):
        return show_date(v, fmt, base1904)
    parts = fmt.split(";")
    f, sign = parts[0], "-" if v < 0 else ""
    if v < 0 and len(parts) > 1 and parts[1]:
        f, sign = parts[1], ""
    elif v == 0 and len(parts) > 2:
        f = parts[2]
    b = bare(f)
    if "general" in b.lower() or "/" in b:
        return general(v)
    m = NUMBER.search(b)
    text = re.sub(r'"([^"]*)"|\\(.)|_.|\*.|\[\$([^\]-]*)[^\]]*\]|\[[^\]]*\]', lambda q: next((x for x in q.groups() if x), ""), f)
    if not m:
        return sign + text if text.strip() else ""
    num = m[0]
    n = abs(v) * 100 ** b.count("%")
    if k := len(num) - len(num.rstrip(",")) or len(num.split(".")[0]) - len(num.split(".")[0].rstrip(",")):
        n /= 1000 ** k                              # commas at the end: thousands, millions
        num = num.rstrip(",")
    dec = num.split("E")[0].split(".")[1] if "." in num else ""
    if "E" in num:
        body = f"{n:.{len(dec)}E}"
    else:
        body = f"{n:{',' if ',' in num.split('.')[0].rstrip(',') else ''}.{len(dec)}f}"
        optional = len(dec) - len(dec.rstrip("#?"))
        while optional and body.endswith("0"):
            body, optional = body[:-1], optional - 1
        body = body.rstrip(".") if dec else body
        whole = num.split(".")[0].count("0")
        if len(body.split(".")[0].replace(",", "")) < whole:
            body = body.zfill(whole + len(body) - len(body.split(".")[0]))
    pos = NUMBER.search(text)
    out = text[:pos.start()] + body + text[pos.end():] if pos else body
    return (sign + out).strip()


REF = re.compile(r"""("(?:[^"]|"")*"|'(?:[^']|'')*'!?)|(?<![A-Za-z0-9_.])(\$?)([A-Z]{1,3})(\$?)([1-9]\d{0,6})(?![A-Za-z0-9_(.])""")


def shift(formula, dr, dc):
    """The same formula, dr rows down and dc columns right. References with a $ stay."""
    def move(m):
        if m[1]:
            return m[1]
        col = m[3] if m[2] else letters(column(m[3]) + dc)
        return f"{m[2]}{col}{m[4]}{m[5] if m[4] else int(m[5]) + dr}"
    return REF.sub(move, formula)


class Sheet:
    """name, rows (lists of str), right (cells that are numbers), widths {col: characters}, cut (rows left out)"""

    def __init__(self, name, rows=None):
        self.name, self.rows, self.numbers, self.widths, self.cut, self.formulas = name, rows or [], set(), {}, False, {}

    @property
    def cols(self):
        return max(map(len, self.rows), default=0)

    def put(self, r, c, text):
        if r >= MAX_ROWS or c >= MAX_COLS:
            self.cut = True
            return
        while len(self.rows) <= r:
            self.rows.append([])
        row = self.rows[r]
        if len(row) <= c:
            row.extend([""] * (c + 1 - len(row)))
        row[c] = text


def rich(e):
    """The text of a shared or inline string, without its reading aids."""
    return "".join(x.text or "" for c in e for x in ([c] if tag(c) == "t" else c if tag(c) == "r" else ()) if tag(x) == "t")


def read_xlsx(path):
    o = Office(path)
    wb = o.xml("xl/workbook.xml")
    if wb is None:
        raise Problem("This isn't a spreadsheet.")
    rels = o.rels("xl/workbook.xml")
    pr = find(wb, "workbookPr")
    d1904 = pr is not None and pr.get("date1904") in ("1", "true")
    fmts, custom = [], {}
    st = o.xml("xl/styles.xml")
    if st is not None:
        for f in find(st, "numFmts") if find(st, "numFmts") is not None else ():
            custom[int(f.get("numFmtId", 0))] = f.get("formatCode", "")
        for x in find(st, "cellXfs") if find(st, "cellXfs") is not None else ():
            i = int(x.get("numFmtId", 0))
            fmts.append(custom.get(i) or BUILTIN.get(i, "General"))
    ss = o.xml("xl/sharedStrings.xml")
    shared = [rich(x) for x in ss if tag(x) == "si"] if ss is not None else []
    out = []
    for s in find(wb, "sheets") if find(wb, "sheets") is not None else ():
        part = rels.get(attr(s, "id"), "")
        sh = Sheet(s.get("name", "Sheet"))
        sh.part, sh.raw, sh.fmt, sh.hard, masters, sh.d1904 = part, {}, {}, set(), {}, d1904
        if s.get("state") in ("hidden", "veryHidden") or part not in o.names or "worksheets" not in part:
            continue
        if o.z.getinfo(part).file_size > BIG:
            raise Problem("This spreadsheet is too large to show here.")
        r = -1
        try:
            with o.z.open(part) as f:
                for _, e in ET.iterparse(f):
                    t = tag(e)
                    if t == "col" and e.get("hidden") != "1":
                        for c in range(int(e.get("min", 1)) - 1, min(int(e.get("max", 1)), 200)):
                            sh.widths[c] = float(e.get("width", 0) or 0)
                    elif t == "row":
                        r = int(e.get("r", r + 2)) - 1
                        c = -1
                        for x in e:
                            if tag(x) != "c":
                                continue
                            ref = re.match(r"[A-Z]+", x.get("r", ""))
                            c = column(ref[0]) if ref else c + 1
                            v, k = find(x, "v"), x.get("t", "n")
                            text = v.text or "" if v is not None else ""
                            if k == "s":
                                text = shared[int(text)] if text.isdigit() and int(text) < len(shared) else ""
                            elif k == "inlineStr":
                                text = rich(find(x, "is")) if find(x, "is") is not None else ""
                            elif k == "b":
                                text = "TRUE" if text == "1" else "FALSE"
                            elif k == "n" and text:
                                try:
                                    i = int(x.get("s", 0))
                                    sh.raw[(r, c)] = float(text)
                                    text = show_number(float(text), fmts[i] if i < len(fmts) else "General", d1904)
                                    sh.numbers.add((r, c))
                                except ValueError:
                                    pass
                            fx = find(x, "f")
                            if fx is not None and len(sh.formulas) < 200_000:
                                how, words_ = fx.get("t"), fx.text
                                if how == "shared" and not words_ and fx.get("si") in masters:      # filled down from another cell
                                    words_, r0, c0 = masters[fx.get("si")]
                                    words_ = shift(words_, r - r0, c - c0)
                                elif how == "shared" and words_:
                                    masters[fx.get("si")] = words_, r, c
                                if how in ("array", "dataTable") or how == "shared" and fx.text:
                                    sh.hard.add((r, c))
                                if words_:
                                    sh.formulas[(r, c)] = "=" + words_
                            i = int(x.get("s", 0) or 0)
                            if 0 < i < len(fmts) and fmts[i] != "General":
                                sh.fmt[(r, c)] = fmts[i]
                            if text:
                                sh.put(r, c, text)
                        e.clear()
                        if r > MAX_ROWS:
                            sh.cut = True
                            break
        except (ET.ParseError, zipfile.BadZipFile, EOFError, OSError):
            raise Problem("This spreadsheet is damaged.")
        out.append(sh)
    if not out:
        raise Problem("There are no sheets to show in this file.")
    return out


def odf_text(e):
    """Text of an OpenDocument paragraph with its tabs, breaks and repeated spaces."""
    s = e.text or ""
    for c in e:
        t = tag(c)
        if t == "s":
            s += " " * int(attr(c, "c", "1"))
        elif t == "tab":
            s += "\t"
        elif t == "line-break":
            s += "\n"
        elif t not in ("annotation", "note", "frame"):
            s += odf_text(c)
        s += c.tail or ""
    return s


def read_ods(path):
    body = find(Office(path).xml("content.xml"), "body", "spreadsheet")
    if body is None:
        raise Problem("This isn't a spreadsheet.")
    out = []

    def rows(e):
        for c in e:
            if tag(c) == "table-row":
                yield c
            elif tag(c) in ("table-header-rows", "table-row-group", "table-rows"):
                yield from rows(c)
    for t in body:
        if tag(t) != "table":
            continue
        sh, r = Sheet(attr(t, "name", "Sheet")), 0
        for row in rows(t):
            again, c, cells = int(attr(row, "number-rows-repeated", "1")), 0, []
            for x in row:
                if tag(x) not in ("table-cell", "covered-table-cell"):
                    continue
                n = int(attr(x, "number-columns-repeated", "1"))
                text = "\n".join(odf_text(p) for p in x if tag(p) == "p")
                if text:
                    cells += [(c + i, text, attr(x, "value-type") not in (None, "string"), attr(x, "formula")) for i in range(min(n, MAX_COLS))]
                c += n
            if cells:
                for i in range(min(again, MAX_ROWS)):
                    for col, text, number, fx in cells:
                        sh.put(r + i, col, text)
                        if number:
                            sh.numbers.add((r + i, col))
                        if fx:
                            sh.formulas[(r + i, col)] = "=" + fx.split("=", 1)[-1]
            r += again
        out.append(sh)
    return out


class Table:
    """A csv file that can be saved again the way it was written."""

    def __init__(self, path):
        raw = Path(path).read_bytes()
        if len(raw) > BIG:
            raise Problem("This file is too large to show here.")
        text, self.encoding = decode(raw)
        self.newline = "\r\n" if "\r\n" in text[:100_000] else "\n"
        first = text[:20_000]
        try:
            self.sep = csv.Sniffer().sniff("\n".join(first.splitlines()[:20]), ",;\t|").delimiter
        except csv.Error:
            self.sep = "\t" if ext(path) in ("tsv", "tab") else ","
        csv.field_size_limit(2**27)
        self.quote_all = bool(re.match(r'\s*"[^"]*"' + re.escape(self.sep) + '"', first))
        self.last = text.endswith("\n")
        self.sheet = Sheet(Path(path).stem, list(csv.reader(io.StringIO(text, newline=""), delimiter=self.sep)))
        if len(self.sheet.rows) > 5 * MAX_ROWS:
            raise Problem("This file has too many rows to show here.")
        number = re.compile(r"^\s*[-+]?[\d,]*\.?\d+%?\s*$")
        self.sheet.numbers = {(r, c) for r, row in enumerate(self.sheet.rows) for c, x in enumerate(row) if x and number.match(x)}

    def text(self):
        b = io.StringIO()
        csv.writer(b, delimiter=self.sep, lineterminator=self.newline, quoting=csv.QUOTE_ALL if self.quote_all else csv.QUOTE_MINIMAL).writerows(self.sheet.rows)
        s = b.getvalue()
        return s if self.last or not s else s[:-len(self.newline)]


def read_sheets(path):
    return read_ods(path) if ext(path) in ("ods", "ots") else read_xlsx(path)


# ── documents and slides, as a list of blocks ────────────────────────────────
#   ("heading", level, runs) ("para", runs) ("item", depth, mark, runs) ("table", rows of text) ("image", bytes) ("slide", number)
#   a run is (text, frozenset of "b" "i" "u" "s" "link")
def merge(runs):
    out = []
    for text, style in runs:
        if out and out[-1][1] == style:
            out[-1] = (out[-1][0] + text, style)
        elif text:
            out.append((text, style))
    return out


def on(e):
    return e is not None and attr(e, "val", "1") not in ("0", "false", "none")


class Docx:
    def __init__(self, path):
        self.o = Office(path)
        self.part = "word/document.xml"
        if self.part not in self.o.names:
            self.part = next((t for t in self.o.rels("").values() if t.endswith("document.xml") or t.endswith("document2.xml")), "")
        root = self.o.xml(self.part)
        if root is None:
            raise Problem("This isn't a document.")
        self.rels = self.o.rels(self.part)
        self.level, self.lists, self.count = {}, {}, {}
        st = self.o.xml("word/styles.xml")
        for s in st if st is not None else ():
            if tag(s) == "style":
                name = (attr(find(s, "name"), "val", "") if find(s, "name") is not None else "").lower()
                lv = find(s, "pPr", "outlineLvl")
                if m := re.match(r"heading (\d)", name):
                    self.level[attr(s, "styleId")] = int(m[1])
                elif name == "title":
                    self.level[attr(s, "styleId")] = 1
                elif lv is not None and int(attr(lv, "val", "9")) < 9:
                    self.level[attr(s, "styleId")] = int(attr(lv, "val")) + 1
        nu = self.o.xml("word/numbering.xml")
        if nu is not None:
            kinds = {attr(a, "abstractNumId"): {attr(l, "ilvl"): attr(find(l, "numFmt"), "val", "bullet") if find(l, "numFmt") is not None else "bullet" for l in a if tag(l) == "lvl"} for a in nu if tag(a) == "abstractNum"}
            self.lists = {attr(n, "numId"): kinds.get(attr(find(n, "abstractNumId"), "val"), {}) for n in nu if tag(n) == "num" and find(n, "abstractNumId") is not None}
        self.blocks = []
        self.walk(find(root, "body") if find(root, "body") is not None else ())

    def walk(self, body):
        for e in body:
            if tag(e) == "p":
                self.para(e)
            elif tag(e) == "tbl":
                self.blocks.append(("table", self.table(e)))
            elif tag(e) in ("sdt", "ins", "customXml"):
                self.walk(find(e, "sdtContent") if tag(e) == "sdt" and find(e, "sdtContent") is not None else e if tag(e) != "sdt" else ())

    def table(self, e):
        rows = []
        for r in e:
            if tag(r) == "tr":
                rows.append(["\n".join("".join(t for t, _ in self.runs(p, [])) for p in c.iter() if tag(p) == "p") for c in r if tag(c) == "tc"])
        return rows

    def runs(self, e, pics, link=False):
        out = []
        for c in e:
            t = tag(c)
            if t in ("hyperlink", "ins", "smartTag", "fldSimple", "sdt", "sdtContent"):
                out += self.runs(c, pics, link or t == "hyperlink")
            elif t == "r":
                p = find(c, "rPr")
                if p is not None and on(find(p, "vanish")):
                    continue
                style = frozenset([k for k, n in (("b", "b"), ("i", "i"), ("u", "u"), ("s", "strike")) if p is not None and on(find(p, n))] + (["link"] if link else []))
                text = ""
                for x in c:
                    k = tag(x)
                    text += (x.text or "") if k == "t" else "\t" if k == "tab" else "\n" if k in ("br", "cr") else "-" if k == "noBreakHyphen" else ""
                    if k in ("drawing", "pict", "AlternateContent"):
                        for b in x.iter():
                            if tag(b) in ("blip", "imagedata"):
                                target = self.rels.get(attr(b, "embed") or attr(b, "id"), "")
                                if target in self.o.names and target not in pics[-1:]:
                                    pics.append(target)
                out.append((text, style))
        return out

    def para(self, e):
        pics, pr = [], find(e, "pPr")
        runs = merge(self.runs(e, pics))
        style = attr(find(pr, "pStyle"), "val") if pr is not None and find(pr, "pStyle") is not None else None
        num = find(pr, "numPr") if pr is not None else None
        nid = attr(find(num, "numId"), "val") if num is not None and find(num, "numId") is not None else None
        if style in self.level and runs:
            self.blocks.append(("heading", self.level[style], runs))
        elif nid and nid != "0" and runs:
            lv = attr(find(num, "ilvl"), "val", "0") if find(num, "ilvl") is not None else "0"
            how = self.lists.get(nid, {}).get(lv, "bullet")
            self.count = {k: v for k, v in self.count.items() if k[0] != nid or int(k[1]) <= int(lv)}
            n = self.count[(nid, lv)] = self.count.get((nid, lv), 0) + 1
            self.blocks.append(("item", int(lv), "•" if how in ("bullet", "none") else mark(n, how), runs))
        else:
            self.blocks.append(("para", runs))
        for p in pics:
            self.blocks.append(("image", self.o.raw(p)))


def mark(n, how):
    if "etter" in how:
        s = letters(n - 1)
        return (s if "upper" in how else s.lower()) + "."
    if "oman" in how:
        s = "".join(r * k for r, k in _roman(n))
        return (s if "upper" in how else s.lower()) + "."
    return f"{n}."


def _roman(n):
    for r, v in (("M", 1000), ("CM", 900), ("D", 500), ("CD", 400), ("C", 100), ("XC", 90), ("L", 50), ("XL", 40), ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1)):
        yield r, n // v
        n %= v


class Odt:
    def __init__(self, path, slides=False):
        self.o = Office(path)
        root = self.o.xml("content.xml")
        body = find(root, "body", "presentation" if slides else "text") if root is not None else None
        if body is None:
            raise Problem("This isn't a document.")
        self.styles, self.numbered, self.heads = {}, set(), {}
        for s in find(root, "automatic-styles") if find(root, "automatic-styles") is not None else ():
            p = find(s, "text-properties")
            if m := re.match(r"Heading_20_(\d)|(Title)$", attr(s, "parent-style-name", "")):
                self.heads[attr(s, "name")] = int(m[1] or 1)
            if tag(s) == "style" and p is not None:
                k = set()
                if attr(p, "font-weight") == "bold":
                    k.add("b")
                if attr(p, "font-style") == "italic":
                    k.add("i")
                if attr(p, "text-underline-style", "none") != "none":
                    k.add("u")
                self.styles[attr(s, "name")] = frozenset(k)
            elif tag(s) == "list-style" and len(s) and tag(s[0]) == "list-level-style-number":
                self.numbered.add(attr(s, "name"))
        self.blocks = []
        if slides:
            n = 0
            for p in body:
                if tag(p) == "page":
                    n += 1
                    self.blocks.append(("slide", n))
                    self.walk(p, 0)
        else:
            self.walk(body, 0)

    def runs(self, e, style, pics):
        out = [(e.text or "", style)]
        for c in e:
            t = tag(c)
            if t in ("s", "tab", "line-break"):
                out.append(({"s": " " * int(attr(c, "c", "1")), "tab": "\t", "line-break": "\n"}[t], style))
            elif t == "frame":
                pics += [attr(i, "href") for i in c.iter() if tag(i) == "image"]
            elif t not in ("annotation", "note"):
                out += self.runs(c, style | self.styles.get(attr(c, "style-name"), frozenset()) | ({"link"} if t == "a" else set()), pics)
            out.append((c.tail or "", style))
        return out

    def walk(self, body, depth, number=None):
        n = 0
        for e in body:
            t = tag(e)
            if t in ("p", "h"):
                pics = []
                runs = merge(self.runs(e, self.styles.get(attr(e, "style-name"), frozenset()), pics))
                style = attr(e, "style-name", "")
                named = re.match(r"Heading_20_(\d)|(Title)$", style)
                if t == "h" or runs and (named or style in self.heads):
                    self.blocks.append(("heading", int(attr(e, "outline-level", "1")) if t == "h" else int(named[1] or 1) if named else self.heads[style], runs))
                elif depth and runs:
                    self.blocks.append(("item", depth - 1, number or "•", runs))
                    number = " "
                else:
                    self.blocks.append(("para", runs))
                for p in pics:
                    if (b := self.o.raw(p or "")) is not None:
                        self.blocks.append(("image", b))
            elif t == "list":
                how = attr(e, "style-name") in self.numbered
                for x in e:
                    if tag(x) == "list-item":
                        n += 1
                        self.walk(x, depth + 1, f"{n}." if how else None)
                n = 0
            elif t == "table":
                self.blocks.append(("table", [["\n".join(odf_text(p) for p in c.iter() if tag(p) in ("p", "h")) for c in r if tag(c) == "table-cell"] for r in e.iter() if tag(r) == "table-row"]))
            elif t in ("section", "frame", "text-box", "index-body", "table-of-content", "g", "custom-shape"):
                self.walk(e, depth)
            elif t == "image" and (b := self.o.raw(attr(e, "href") or "")) is not None:
                self.blocks.append(("image", b))


def read_pptx(path):
    o = Office(path)
    root = o.xml("ppt/presentation.xml")
    if root is None:
        raise Problem("This isn't a presentation.")
    rels, blocks, n = o.rels("ppt/presentation.xml"), [], 0
    for s in find(root, "sldIdLst") if find(root, "sldIdLst") is not None else ():
        part = rels.get(next((v for k, v in s.attrib.items() if k.endswith("}id")), ""), "")
        page = o.xml(part)
        if page is None:
            continue
        n += 1
        blocks.append(("slide", n))
        links = o.rels(part)
        for e in page.iter():
            if tag(e) == "sp":
                ph = next((x for x in e.iter() if tag(x) == "ph"), None)
                title = ph is not None and attr(ph, "type") in ("title", "ctrTitle")
                if ph is not None and attr(ph, "type") in ("sldNum", "dt", "ftr"):
                    continue
                for p in e.iter():
                    if tag(p) != "p":
                        continue
                    runs = merge([(x.text or "" if tag(x) == "t" else "", frozenset()) if tag(r) != "br" else ("\n", frozenset()) for r in p for x in ([r] if tag(r) == "br" else r)])
                    if runs:
                        lv = int(attr(find(p, "pPr"), "lvl", "0")) if find(p, "pPr") is not None else 0
                        body = ph is not None and not title and attr(ph, "type") != "subTitle"
                        blocks.append(("heading", 2, runs) if title else ("item", lv, "•", runs) if body else ("para", runs))
            elif tag(e) == "tbl":
                blocks.append(("table", [["\n".join("".join(t.text or "" for t in p.iter() if tag(t) == "t") for p in c.iter() if tag(p) == "p") for c in r if tag(c) == "tc"] for r in e if tag(r) == "tr"]))
            elif tag(e) == "pic":
                b = next((x for x in e.iter() if tag(x) == "blip"), None)
                target = links.get(attr(b, "embed"), "") if b is not None else ""
                if target in o.names:
                    blocks.append(("image", o.raw(target)))
    return blocks


def read_doc(path):
    e = ext(path)
    if e in ("odt", "ott"):
        return Odt(path).blocks
    if e == "odp":
        return Odt(path, True).blocks
    return read_pptx(path) if e in SLIDES else Docx(path).blocks


# ── text ─────────────────────────────────────────────────────────────────────
def decode(raw):
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", "replace"), "utf-8-sig"
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


class Text:
    """text, and how to write it back the same way. locked says why it can't be edited here."""

    def __init__(self, path):
        with open(path, "rb") as f:
            raw = f.read(TEXT_LIMIT + 1)
        self.locked = ""
        if len(raw) > TEXT_LIMIT:
            raw, self.locked = raw[:TEXT_LIMIT], f"Large file: only the first {human(TEXT_LIMIT)} are shown."
        text, self.encoding = decode(raw)
        self.newline = "\r\n" if "\r\n" in text else "\n"
        if self.newline == "\r\n" and re.search(r"(?<!\r)\n", text) or re.search(r"\r(?!\n)", text) or "\0" in text:
            self.locked = self.locked or "This file mixes line endings or holds binary data, so it's shown without editing."
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "␀")
        if max(map(len, text.split("\n")), default=0) > 20_000:            # one endless line would freeze the text view
            self.locked = self.locked or "The lines are very long, so they're wrapped and can't be edited here."
            text = "\n".join(x[i:i + 2000] for x in text.split("\n") for i in range(0, max(len(x), 1), 2000))
        self.text = text
        if not os.access(path, os.W_OK):
            self.locked = self.locked or "You can read this file but not change it."


def save_bytes(path, data):
    """All or nothing: the old file stays whole until the new one is on disk. Links and rights are kept."""
    real = Path(os.path.realpath(path))
    fd, tmp = tempfile.mkstemp(prefix=f".{real.name[:80]}.", dir=real.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if real.exists():
            shutil.copymode(real, tmp)
        else:
            os.chmod(tmp, 0o644)
        os.replace(tmp, real)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def save_text(path, text, encoding="utf-8", newline="\n"):
    """Returns the encoding used: a letter the old one doesn't have turns the file into UTF-8."""
    data = text.replace("\n", newline) if newline != "\n" else text
    try:
        b = data.encode(encoding)
    except UnicodeEncodeError:
        encoding = "utf-8"
        b = data.encode()
    save_bytes(path, b)
    return encoding
