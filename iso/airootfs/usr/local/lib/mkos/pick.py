"""The copying half of MKOS Opener: where the words are on a page or in a picture,
which of them a drag has picked, and text that keeps its look when it is pasted.
Nothing here needs a window.
"""
import base64
import bisect
import csv
import html
import io
import os
import re
import shutil
import subprocess
from collections import namedtuple

Word = namedtuple("Word", "text x0 y0 x1 y1 line block")


# ── words and their places ───────────────────────────────────────────────────
def from_bbox(out):
    """pdftotext -bbox-layout → a list of Words for every page. Read by pattern: odd letters in a PDF make it bad XML."""
    pages, line, block = [], 0, 0
    for m in re.finditer(r'<page |<(block|line) |<word xMin="(\S+?)" yMin="(\S+?)" xMax="(\S+?)" yMax="(\S+?)">(.*?)</word>', out, re.S):
        if m[1] == "block":
            block += 1
        elif m[1] == "line":
            line += 1
        elif m[6] is None:
            pages.append([])
        elif pages and m[6].strip():
            pages[-1].append(Word(html.unescape(m[6]), *map(float, m.group(2, 3, 4, 5)), line, block))
    return pages


def from_tsv(out, scale=1.0, sure=35):
    """tesseract's tsv → Words, places multiplied by scale. Marks it was unsure of are left out: in photos they are noise."""
    words, lines = [], {}
    for row in out.split("\n")[1:]:
        f = row.split("\t")
        if len(f) < 12 or f[0] != "5" or not f[11].strip() or float(f[10]) < sure:
            continue
        x, y, w, h = (float(v) * scale for v in f[6:10])
        words.append(Word(f[11].strip(), x, y, x + w, y + h, lines.setdefault(tuple(f[1:5]), len(lines)), int(f[2]) * 1000 + int(f[3])))
    return words


def gap(lo, hi, v):
    return max(lo - v, v - hi, 0)


def nearest(words, x, y):
    """The number of the word a hand pointing at x, y means: first the nearest paragraph, then the line, then the word."""
    if not words:
        return None
    boxes = {}
    for w in words:
        b = boxes.setdefault(w.block, [w.x0, w.y0, w.x1, w.y1])
        b[:] = min(b[0], w.x0), min(b[1], w.y0), max(b[2], w.x1), max(b[3], w.y1)
    def far(b):                                     # in the gap between two paragraphs stay in the column; beside a short heading mean the heading
        up = gap(b[1], b[3], y)
        return gap(b[0], b[2], x) + up * (2 if up < 8 else 20)
    block = min(boxes, key=lambda k: far(boxes[k]))
    mine = [i for i, w in enumerate(words) if w.block == block]
    line = words[min(mine, key=lambda i: (gap(words[i].y0, words[i].y1, y), abs((words[i].y0 + words[i].y1) / 2 - y)))].line
    return min((i for i in mine if words[i].line == line), key=lambda i: gap(words[i].x0, words[i].x1, x))


def on_word(words, x, y, near=0):
    return next((i for i, w in enumerate(words) if w.x0 - near <= x <= w.x1 + near and w.y0 - near <= y <= w.y1 + near), None)


def between(a, b, count):
    """a and b are (page, word), in any order. Gives (page, first, last) for every page; count(page) is how many words it has."""
    a, b = sorted((a, b))
    for p in range(a[0], b[0] + 1):
        first, last = a[1] if p == a[0] else 0, b[1] if p == b[0] else count(p) - 1
        if last >= first:
            yield p, first, last


def said(words):
    """Words as text: a new line where the page has one, an empty line between paragraphs."""
    out = ""
    for i, w in enumerate(words):
        if i:
            v = words[i - 1]
            out += " " if v.line == w.line else "\n" if v.block == w.block else "\n\n"
        out += w.text
    return out


def bars(words):
    """One box per line instead of one per word, so a selection looks like a marker pen."""
    out, last = [], None
    for w in words:
        if out and last == w.line and w.x0 >= out[-1][0]:
            b = out[-1]
            b[:] = b[0], min(b[1], w.y0), max(b[2], w.x1), max(b[3], w.y1)
        else:
            out.append([w.x0, w.y0, w.x1, w.y1])
        last = w.line
    return out


def hits(words, text, case=False):
    """Where text stands in the words: a list of (first, last)."""
    same = str if case else str.lower
    want = " ".join(same(text).split())
    if not want:
        return []
    at, starts = 0, []
    for w in words:
        starts.append(at)
        at += len(same(w.text)) + 1
    line, out, i = " ".join(same(w.text) for w in words), [], 0
    while (i := line.find(want, i)) >= 0:
        out.append((bisect.bisect_right(starts, i) - 1, bisect.bisect_left(starts, i + len(want)) - 1))
        i += len(want)
    return out


def places(text, want, case=False, most=2000):
    """(from, to) of every place in a text, counted in letters of the text itself."""
    if not want:
        return []
    found = re.finditer(re.escape(want), text, 0 if case else re.IGNORECASE)
    return [m.span() for m, _ in zip(found, range(most))]


def around(text, a, z, before=26, after=70):
    """The words before and after a place, from its own line only."""
    start, end = max(text.rfind("\n", 0, a) + 1, a - before), text.find("\n", z)
    left, right = text[start:a], text[z:min(end if end >= 0 else len(text), z + after)]
    cut_ = start > 0 and text[start - 1] != "\n"
    return ("…" + left.partition(" ")[2] if cut_ and " " in left else left).lstrip(), text[a:z], right.rstrip()


# ── reading the words in a picture ───────────────────────────────────────────
def can_read():
    return bool(shutil.which("tesseract"))


def languages():
    if not hasattr(languages, "got"):
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True)
        names = [x.strip() for x in r.stdout.split("\n")[1:] if x.strip() and x.strip() != "osd"]
        languages.got = os.environ.get("TESS_LANG") or "+".join(sorted(names, key=lambda n: n != "eng")[:3]) or "eng"
    return languages.got


def read_picture(png, scale=1.0):
    """The Words in a picture (its bytes). A page or a screen first; if that finds nothing, single words anywhere."""
    for mode in ("3", "11"):
        r = subprocess.run(["tesseract", "stdin", "stdout", "-l", languages(), "--psm", mode, "tsv"], input=png, capture_output=True, timeout=120, env={**os.environ, "OMP_THREAD_LIMIT": "4"})
        if words := from_tsv(r.stdout.decode("utf-8", "replace"), scale):
            return words
    return []


# ── text that keeps its look ─────────────────────────────────────────────────
TAGS = {"b": "b", "i": "i", "u": "u", "s": "s", "link": "u"}


def esc(s):
    return html.escape(s, False).replace("\n", "<br>")


def run_html(runs):
    out = ""
    for s, style in runs:
        names = list(dict.fromkeys(TAGS[k] for k in sorted(style) if k in TAGS))
        out += "".join(f"<{t}>" for t in names) + esc(s) + "".join(f"</{t}>" for t in reversed(names))
    return out


def table_html(rows, numbers=()):
    """numbers: (row, column) of the cells that stand at the right."""
    return '<table border="1" cellspacing="0" cellpadding="4">' + "".join("<tr>" + "".join(f'<td{" align=\"right\"" if (r, c) in numbers else ""}>{esc(x)}</td>' for c, x in enumerate(row)) + "</tr>" for r, row in enumerate(rows)) + "</table>"


def tsv(rows):
    return "\n".join("\t".join(re.sub(r"[\t\n]+", " ", x) for x in row) for row in rows)


def cells(text):
    """Pasted text as rows of cells: what Excel, LibreOffice, a web table or this app copies."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
    if text.count('"') % 2 or '"' not in text:
        return [x.split("\t") for x in text.split("\n")]
    return [row or [""] for row in csv.reader(io.StringIO(text), delimiter="\t")]


def picture_kind(data):
    for start, kind in ((b"\x89PNG", "png"), (b"\xff\xd8", "jpeg"), (b"GIF8", "gif"), (b"BM", "bmp")):
        if data[:len(start)] == start:
            return kind
    return "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else ""


def cut(block, a, z):
    """The part of a heading, paragraph or list item from letter a to letter z, as a block again."""
    out = []
    for s, style in block[-1]:
        if s[max(a, 0):max(z, 0)]:
            out.append((s[max(a, 0):max(z, 0)], style))
        a, z = a - len(s), z - len(s)
    return (*block[:-1], out)


def to_text(blocks):
    out = []
    for b in blocks:
        if b[0] == "slide":
            out.append(f"\nSlide {b[1]}")
        elif b[0] == "table":
            out.append(tsv(b[1]))
        elif b[0] != "image":
            out.append(("    " * b[1] + b[2] + " " if b[0] == "item" else "") + "".join(s for s, _ in b[-1]))
    return "\n".join(out).strip("\n")


def to_html(blocks, pictures=24 * 2**20):
    """Headings, lists, tables, bold and the pictures (as long as they are not too heavy together)."""
    out, open_ = [], []

    def lists(depth, kind=None, start=1):
        while len(open_) > depth or open_ and len(open_) == depth and kind and open_[-1] != kind:
            out.append(f"</li></{open_.pop()}>")
        if kind and len(open_) == depth and depth:
            out.append("</li><li>")
        while len(open_) < depth:
            open_.append(kind)
            out.append(f"<{kind}{f' start=\"{start}\"' if kind == 'ol' and start != 1 and len(open_) == depth else ''}><li>")
    for b in blocks:
        if b[0] == "item":
            n = re.fullmatch(r"(\d+)\.", b[2])
            if b[2].strip():
                lists(b[1] + 1, "ul" if b[2] == "•" else "ol", int(n[1]) if n else 1)
            out.append(run_html(b[3]))
            continue
        lists(0)
        if b[0] == "slide":
            out.append(f"<hr><p><b>Slide {b[1]}</b></p>")
        elif b[0] == "table":
            out.append(table_html(b[1]))
        elif b[0] == "image":
            kind = picture_kind(b[1] or b"")
            if kind and len(b[1]) <= pictures:
                pictures -= len(b[1])
                out.append(f'<p><img src="data:image/{kind};base64,{base64.b64encode(b[1]).decode()}"></p>')
        elif b[0] == "heading":
            n = max(1, min(b[1], 6))
            out.append(f"<h{n}>{run_html(b[-1])}</h{n}>")
        else:
            out.append(f"<p>{run_html(b[-1]) or '<br>'}</p>")
    lists(0)
    return "".join(out)


def page_html(title, body):
    return f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>{html.escape(title)}</title>\n<style>body{{max-width:46em;margin:2em auto;padding:0 1em;font:16px/1.55 sans-serif}}img{{max-width:100%}}table{{border-collapse:collapse}}</style></head>\n<body>{body}</body></html>\n'
