"""Changing cells in an Excel file (.xlsx, .xlsm) and leaving everything else in it exactly as it was.

Only the bytes of the changed cells are replaced; formats, charts, pictures and macros are copied untouched.
Common formulas are worked out again. A formula is only trusted when it gives Excel's own result for the
untouched file; all others keep their old result until Excel or LibreOffice opens the file and counts again.
"""
import datetime
import io
import math
import re
import xml.parsers.expat
import zipfile
from xml.sax.saxutils import escape

import filekit as kit

TOK = re.compile(r"""\s*(?:(?P<num>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)|(?P<str>"(?:[^"]|"")*")
    |(?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?\$?[A-Za-z]{1,3}\$?[1-9]\d*(?::\$?[A-Za-z]{1,3}\$?[1-9]\d*)?(?![\w(.!]))
    |(?P<fn>[A-Za-z][A-Za-z.]*)(?=\()|(?P<word>TRUE|FALSE)\b|(?P<op><=|>=|<>|[-+*/^&=<>%(),]))""", re.X)


class Unknown(Exception):
    """This formula uses something that isn't worked out here."""


class Bad(Exception):
    """The formula has an error as its result, such as #DIV/0!"""


def num(v):
    if isinstance(v, bool):
        return float(v)
    if v is None:
        return 0.0
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            raise Bad("#VALUE!")
    return v


def text(v):
    return "" if v is None else "TRUE" if v is True else "FALSE" if v is False else kit.general(v) if isinstance(v, float) else v


def flat(args):
    for a in args:
        if isinstance(a, list):
            yield from ((v, True) for v in a)
        else:
            yield a, False


def numbers(args):
    return [num(v) for v, cell in flat(args) if not cell or isinstance(v, float)]


def rounded(x, n, how):
    k = 10.0 ** int(n)
    y = abs(x) * k
    y = {"near": math.floor(float(f"{y:.12g}") + .5), "up": math.ceil(float(f"{y:.12g}")), "down": math.floor(float(f"{y:.12g}"))}[how]
    return math.copysign(y / k, x) if y else 0.0


def matches(v, want):
    m = re.match(r"(<=|>=|<>|=|<|>)?(.*)", want, re.S) if isinstance(want, str) else None
    op, w = (m[1] or "=", m[2]) if m else ("=", want)
    if isinstance(w, str):
        try:
            w = float(w)
        except ValueError:
            if "*" in w or "?" in w or op not in ("=", "<>"):
                raise Unknown
            return (isinstance(v, str) and v.lower() == w.lower()) == (op == "=")
    if not isinstance(v, float):
        return op == "<>"
    return {"=": v == w, "<>": v != w, "<": v < w, ">": v > w, "<=": v <= w, ">=": v >= w}[op]


def picked(args):
    if len(args) not in (2, 3) or not isinstance(args[0], list):
        raise Unknown
    take = args[2] if len(args) == 3 else args[0]
    if not isinstance(take, list) or len(take) != len(args[0]):
        raise Unknown
    got = [t for v, t in zip(args[0], take) if matches(v, args[1])]
    if bad := next((t for t in got if isinstance(t, Bad)), None):
        raise bad
    return [t for t in got if isinstance(t, float)]


def mean(v):
    if not v:
        raise Bad("#DIV/0!")
    return math.fsum(v) / len(v)


FN = {
    "SUM": lambda *a: math.fsum(numbers(a)), "AVERAGE": lambda *a: mean(numbers(a)), "PRODUCT": lambda *a: math.prod(numbers(a)),
    "MIN": lambda *a: min(numbers(a), default=0.0), "MAX": lambda *a: max(numbers(a), default=0.0),
    "COUNT": lambda *a: float(sum(isinstance(v, float) for v, _ in flat(a))), "COUNTA": lambda *a: float(sum(v is not None for v, _ in flat(a))),
    "ROUND": lambda x, n: rounded(num(x), num(n), "near"), "ROUNDUP": lambda x, n: rounded(num(x), num(n), "up"), "ROUNDDOWN": lambda x, n: rounded(num(x), num(n), "down"),
    "ABS": lambda x: abs(num(x)), "INT": lambda x: float(math.floor(num(x))), "SQRT": lambda x: math.sqrt(num(x)), "POWER": lambda x, y: num(x) ** num(y),
    "MOD": lambda x, y: num(x) - num(y) * math.floor(num(x) / num(y)), "NOT": lambda x: not num(x),
    "AND": lambda *a: all(numbers(a)), "OR": lambda *a: any(numbers(a)),
    "SUMIF": lambda *a: math.fsum(picked(a)), "AVERAGEIF": lambda *a: mean(picked(a)), "COUNTIF": lambda a, w: float(sum(matches(v, w) for v in a)) if isinstance(a, list) else 0.0,
    "CONCATENATE": lambda *a: "".join(text(v) for v, _ in flat(a)), "CONCAT": lambda *a: "".join(text(v) for v, _ in flat(a)),
    "LEN": lambda x: float(len(text(x))), "UPPER": lambda x: text(x).upper(), "LOWER": lambda x: text(x).lower(), "TRIM": lambda x: " ".join(text(x).split()),
    "LEFT": lambda x, n=1.0: text(x)[:int(num(n))], "RIGHT": lambda x, n=1.0: text(x)[-int(num(n)):] if num(n) >= 1 else "", "MID": lambda x, a, n: text(x)[int(num(a)) - 1:int(num(a)) - 1 + int(num(n))],
}
SKIPS = {"SUMIF", "COUNTIF", "AVERAGEIF", "COUNT", "COUNTA"}           # an error in one cell doesn't spoil these


def parse(f):
    """A formula as a tree of tuples."""
    toks, i = [], 0
    f = f.rstrip()
    while i < len(f):
        m = TOK.match(f, i)
        if not m:
            raise Unknown
        toks.append((m.lastgroup, m[m.lastgroup]))
        i = m.end()
    toks.append(("end", ""))
    p = 0

    def peek(*ops):
        return toks[p][0] == "op" and toks[p][1] in ops

    def take():
        nonlocal p
        p += 1
        return toks[p - 1]

    def left(below, *ops):
        def go():
            a = below()
            while peek(*ops):
                a = (take()[1], a, below())
            return a
        return go

    def atom():
        k, v = take()
        if k == "num":
            a = ("val", float(v))
        elif k == "str":
            a = ("val", v[1:-1].replace('""', '"'))
        elif k == "word":
            a = ("val", v.upper() == "TRUE")
        elif k == "ref":
            sheet, _, cells = v.rpartition("!")
            q = [re.fullmatch(r"([A-Za-z]+)(\d+)", x) for x in cells.replace("$", "").split(":")]
            at = [(int(m[2]) - 1, kit.column(m[1].upper())) for m in q]
            a = ("ref", sheet.strip("'").replace("''", "'"), at[0], at[1] if len(at) > 1 else None)
        elif k == "fn":
            take()
            args = []
            while not peek(")"):
                args.append(("val", None) if peek(",") else compare())
                if peek(","):
                    take()
                elif not peek(")"):
                    raise Unknown
            take()
            a = ("fn", v.upper(), args)
        elif (k, v) == ("op", "("):
            a = compare()
            if take()[1] != ")":
                raise Unknown
        elif k == "op" and v in "+-":
            a = ("neg" if v == "-" else "pos", sign())
        else:
            raise Unknown
        while peek("%"):
            take()
            a = ("/", a, ("val", 100.0))
        return a

    def sign():
        return atom()
    compare = left(left(left(left(left(atom, "^"), "*", "/"), "+", "-"), "&"), "=", "<>", "<", ">", "<=", ">=")
    a = compare()
    if toks[p][0] != "end":
        raise Unknown
    return a


PIECE = re.compile(r"""\s*(?:(?P<a>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+|"(?:[^"]|"")*"|\{[^{}]*\}|\#(?:N/A|[A-Z0-9/]+[!?])
    |(?:(?:'(?:[^']|'')+'|(?:\[\d+\])?[\w.]+)!)?(?:(?=[$\w])\$?[A-Za-z]{0,3}\$?\d*:\$?[A-Za-z]{0,3}\$?\d+|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?[A-Za-z]{1,3}\$?\d+|[A-Za-z_\\][\w.]*(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?)(?!\w))
    |(?P<open>\()|(?P<close>\))|(?P<comma>,)|(?P<pc>%)|(?P<op><=|>=|<>|[-+*/^&=<>:]))""", re.X)


def well_formed(f):
    """Could Excel read this formula? A broken one would make it call the whole file damaged."""
    i, depth, value, f = 0, [], False, f.rstrip()
    while i < len(f):
        m = PIECE.match(f, i)
        if not m:
            return False
        k, i = m.lastgroup, m.end()
        call = k == "a" and f[i:i + 1] == "(" and re.fullmatch(r"\s*[A-Za-z_][\w.]*", m[0])
        if k == "a":
            if value:
                return False
            if call:
                depth.append(True)
                i += 1
                if q := re.compile(r"\s*\)").match(f, i):          # no arguments: NOW()
                    depth.pop()
                    i, value = q.end(), True
            else:
                value = True
        elif k == "open":
            if value:
                return False
            depth.append(False)
        elif k == "close":
            if not depth or not value and not depth[-1]:
                return False
            depth.pop()
            value = True
        elif k == "comma":
            if not depth or not depth[-1]:
                return False
            value = False
        elif k == "pc":
            if not value:
                return False
        elif not value and m["op"] not in "+-":
            return False
        else:
            value = False
    return value and not depth


class Book:
    """The sheets of an Excel file, ready to be changed. `why` says why it can't be, or is ""."""

    def __init__(self, path):
        self.path, self.sheets, self.edits, self.why, self.old = path, kit.read_xlsx(path), {}, "", 0
        o = kit.Office(path)
        self.locked = {}
        if any(n.startswith("_xmlsignatures/") for n in o.names):
            self.why = "This file is signed, so it can only be read here."
        for s in self.sheets:
            if s.cut:
                self.why = "This file is too long to change here."
            for part in o.rels(s.part).values():                    # headings of tables are named elsewhere too
                t = o.xml(part) if "/tables/" in part else None
                if t is not None and t.get("headerRowCount") != "0" and (m := re.match(r"([A-Z]+)(\d+):([A-Z]+)", t.get("ref", ""))):
                    self.locked.setdefault(s.name, set()).update((int(m[2]) - 1, c) for c in range(kit.column(m[1]), kit.column(m[3]) + 1))
        self.byname = {s.name.lower(): s for s in self.sheets}
        self.trees, self.trusted = {}, None

    # ── what a cell holds ──
    def held(self, s, rc):
        if rc in s.raw:
            return s.raw[rc]
        r, c = rc
        v = s.rows[r][c] if r < len(s.rows) and c < len(s.rows[r]) else ""
        return None if v == "" else True if v == "TRUE" else False if v == "FALSE" else v

    def input(self, s, rc):
        """What the user sees when changing the cell."""
        if rc in s.formulas:
            return s.formulas[rc]
        if rc in s.raw and not kit.is_date(s.fmt.get(rc, "")):
            pc = s.fmt.get(rc, "").rstrip().endswith("%")
            return kit.general(float(f"{s.raw[rc] * 100:.12g}")) + "%" if pc else kit.general(s.raw[rc])
        r, c = rc
        return s.rows[r][c] if r < len(s.rows) and c < len(s.rows[r]) else ""

    def refuses(self, s, rc, typed=""):
        if typed.startswith("=") and len(typed) > 1 and not well_formed(typed[1:]):
            return "This formula isn't complete. Check the brackets and commas."
        if rc in s.hard:
            return "Other cells use this cell's formula. Change it in LibreOffice."
        if rc in self.locked.get(s.name, ()):
            return "This is the heading of a table. Change it in LibreOffice."
        return self.why

    # ── formulas ──
    def tree(self, s, rc):
        k = (s.name, rc)
        if k not in self.trees:
            try:
                self.trees[k] = parse(s.formulas[rc][1:])
            except (Unknown, RecursionError, IndexError, TypeError):
                self.trees[k] = None
        return self.trees[k]

    def cell(self, s, rc, memo):
        if rc not in s.formulas:
            v = self.held(s, rc)
            if isinstance(v, str) and re.fullmatch(r"#(N/A|[A-Z0-9/]+[!?])", v):
                raise Bad(v)
            return v
        k = (s.name, rc)
        if k in memo:
            v = memo[k]
            if v is Unknown or isinstance(v, Bad):
                raise v
            return v
        memo[k] = Unknown                                           # in the middle of itself: a circle
        t = self.tree(s, rc)
        try:
            if t is None or self.trusted is not None and k not in self.trusted:
                raise Unknown
            v = self.work(t, s, memo)
            if isinstance(v, list):
                raise Unknown
            memo[k] = 0.0 if v is None else float(v) if type(v) is int else v
        except Bad as e:
            memo[k] = e
            raise
        except (Unknown, RecursionError, TypeError, OverflowError, KeyError):
            raise Unknown
        except (ValueError, ZeroDivisionError) as e:
            memo[k] = Bad("#DIV/0!" if isinstance(e, ZeroDivisionError) else "#NUM!")
            raise memo[k]
        return memo[k]

    def work(self, t, s, memo, skips=False):
        k = t[0]
        if k == "val":
            return t[1]
        if k == "ref":
            where = self.byname[t[1].lower()] if t[1] else s
            if not t[3]:
                return self.cell(where, t[2], memo)
            (r1, c1), (r2, c2) = t[2], t[3]
            r1, r2, c1, c2 = min(r1, r2), max(r1, r2), min(c1, c2), max(c1, c2)
            if (r2 - r1 + 1) * (c2 - c1 + 1) > 300_000:
                raise Unknown
            out = []
            for rc in ((r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)):
                try:
                    out.append(self.cell(where, rc, memo))
                except Bad as e:
                    if not skips:
                        raise
                    out.append(e)
            return out
        if k in ("neg", "pos"):
            v = self.one(t[1], s, memo)
            return -num(v) if k == "neg" else v
        if k == "fn":
            if t[1] == "IF" and len(t[2]) in (2, 3):
                yes = num(self.one(t[2][0], s, memo))
                return self.one(t[2][1], s, memo) if yes else self.one(t[2][2], s, memo) if len(t[2]) == 3 else False
            if t[1] == "IFERROR" and len(t[2]) == 2:
                try:
                    return self.one(t[2][0], s, memo)
                except (Bad, ZeroDivisionError, ValueError):
                    return self.one(t[2][1], s, memo)
            if t[1] not in FN:
                raise Unknown
            return FN[t[1]](*(self.work(a, s, memo, t[1] in SKIPS) for a in t[2]))
        a, b = self.one(t[1], s, memo), self.one(t[2], s, memo)
        if k == "&":
            return text(a) + text(b)
        if k in "+-*/^":
            a, b = num(a), num(b)
            v = a + b if k == "+" else a - b if k == "-" else a * b if k == "*" else a / b if k == "/" else a ** b
            if isinstance(v, complex):
                raise Bad("#NUM!")
            return 0.0 if k in "+-" and abs(v) < 1e-15 * max(abs(a), abs(b)) else v
        blank = lambda v, o: ("" if isinstance(o, str) else False if isinstance(o, bool) else 0.0) if v is None else v
        a, b = blank(a, b), blank(b, a)
        rank = lambda v: (2, v) if isinstance(v, bool) else (1, v.lower()) if isinstance(v, str) else (0, v or 0.0)
        a, b = rank(a), rank(b)
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[k]

    def one(self, t, s, memo):
        v = self.work(t, s, memo)
        if isinstance(v, list):
            raise Unknown
        return v

    def all(self):
        """{(sheet, cell): result} of every formula that can be worked out."""
        memo, out = {}, {}
        for s in self.sheets:
            for rc in s.formulas:
                try:
                    out[(s.name, rc)] = self.cell(s, rc, memo)
                except Bad as e:
                    out[(s.name, rc)] = str(e)
                except Unknown:
                    pass
        return out

    def trust(self):
        """Before the first change: which formulas give the result that is in the file?"""
        if self.trusted is not None:
            return
        if sum(len(s.formulas) for s in self.sheets) > 20_000:
            self.trusted = set()
            return
        good = set()
        for (name, rc), v in self.all().items():
            old = self.held(self.byname[name.lower()], rc)
            if isinstance(v, float) and isinstance(old, float) and math.isclose(v, old, rel_tol=1e-9, abs_tol=1e-12) or type(v) is type(old) and v == old or v == "" and old is None:
                good.add((name, rc))
        self.trusted = good

    # ── changing ──
    def put(self, s, rc, v):
        """A value into the sheet, looking the way the cell's format wants."""
        s.raw.pop(rc, None), s.numbers.discard(rc)
        if isinstance(v, float):
            s.raw[rc] = v
            s.numbers.add(rc)
            v = kit.show_number(v, s.fmt.get(rc, "General"), s.d1904)
        v = text(v)
        if v or rc[0] < len(s.rows) and rc[1] < len(s.rows[rc[0]]):
            s.put(*rc, v)

    def understood(self, s, rc, typed):
        t = typed.strip()
        if re.fullmatch(r"[-+]?(\d{1,3}(,\d{2,3})+|\d+)?(\.\d+)?([eE][-+]?\d+)?%?", t) and re.search(r"\d", t) and not re.match(r"[-+]?0\d", t) and len(re.sub(r"\D", "", t)) <= 15:
            v = float(t.rstrip("%").replace(",", ""))
            return v / 100 if t.endswith("%") else v
        if kit.is_date(s.fmt.get(rc, "")):
            for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %b %Y", "%d-%b-%Y", "%d %B %Y", "%d-%b-%y", "%d/%m/%y"):
                try:
                    d = (datetime.datetime.strptime(t, f) - datetime.datetime(1904, 1, 1) if s.d1904 else datetime.datetime.strptime(t, f) - datetime.datetime(1899, 12, 30)).days
                    return float(d) if d > 60 or s.d1904 else typed
                except ValueError:
                    pass
        return True if t.upper() == "TRUE" else False if t.upper() == "FALSE" else typed or None

    def state(self, s, rc):
        r, c = rc
        return s.formulas.get(rc), s.raw.get(rc), rc in s.numbers, s.rows[r][c] if r < len(s.rows) and c < len(s.rows[r]) else "", (s.name, rc) in self.trusted, self.edits.get((s.name, rc))

    def change(self, s, cells):
        """cells: [(rc, typed text)]. Returns what undo() needs."""
        self.trust()
        before = [(s, rc, self.state(s, rc)) for rc, _ in cells]
        for rc, typed in cells:
            k = (s.name, rc)
            s.formulas.pop(rc, None), self.trees.pop(k, None), self.trusted.discard(k)
            if typed.startswith("=") and len(typed) > 1:
                s.formulas[rc] = typed
                self.trusted.add(k)                                 # a new one has no earlier result to compare with
                self.put(s, rc, None)
            else:
                self.put(s, rc, self.understood(s, rc, typed))
            self.edits[k] = "cell"
        self.count()
        return before

    def undo(self, before):
        for s, rc, (fx, raw, isnum, shown, good, edit) in before:
            k = (s.name, rc)
            for d, v in ((s.formulas, fx), (s.raw, raw)):
                d.pop(rc, None) if v is None else d.__setitem__(rc, v)
            (s.numbers.add if isnum else s.numbers.discard)(rc)
            if shown or rc[0] < len(s.rows) and rc[1] < len(s.rows[rc[0]]):
                s.put(*rc, shown)
            self.trees.pop(k, None)
            (self.trusted.add if good else self.trusted.discard)(k)
            self.edits[k] = edit or "cell"
        self.count()

    def count(self):
        got = self.all()
        for (name, rc), v in got.items():
            s = self.byname[name.lower()]
            if self.held(s, rc) != v and not (v == "" and self.held(s, rc) is None):
                self.put(s, rc, v)
                self.edits.setdefault((name, rc), "result")
        self.old = sum(len(s.formulas) for s in self.sheets) - len(got)

    # ── saving ──
    def xml_of(self, s, rc, p, style, f):
        """The cell as XML. p: prefix of the names; f: the formula element that was there, kept when only its result changed."""
        v = self.held(s, rc)
        if f is None and rc in s.formulas:
            f = f"<{p}f>{escape(s.formulas[rc][1:])}</{p}f>".encode()
        head, r = f'<{p}c r="{kit.letters(rc[1])}{rc[0] + 1}"' + (f' s="{style}"' if style else ""), (f or b"").decode()
        if v is None:
            return (f"{head}>{r}</{p}c>" if r else f"{head}/>").encode()
        if isinstance(v, bool):
            return f'{head} t="b">{r}<{p}v>{int(v)}</{p}v></{p}c>'.encode()
        if isinstance(v, float):
            return f"{head}>{r}<{p}v>{int(v) if v == int(v) and abs(v) < 1e15 else repr(v)}</{p}v></{p}c>".encode()
        v = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v))
        if r:
            return f'{head} t="{"e" if v.startswith("#") else "str"}">{r}<{p}v>{v}</{p}v></{p}c>'.encode()
        return f'{head} t="inlineStr"><{p}is><{p}t xml:space="preserve">{v}</{p}t></{p}is></{p}c>'.encode()

    def patched(self, s, data, todo):
        """The sheet's XML with the cells in todo {rc: "cell" | "result"} replaced. Nothing else moves."""
        cells, rows, box, stack, p = {}, {}, {}, [], ""
        px = xml.parsers.expat.ParserCreate()

        def tag_end(i):
            q = None
            while True:
                ch = data[i:i + 1]
                if q:
                    q = None if ch == q else q
                elif ch in (b'"', b"'"):
                    q = ch
                elif ch == b">":
                    return i + 1
                elif not ch:
                    raise kit.Problem("This spreadsheet is damaged.")
                i += 1

        def start(name, a):
            nonlocal p
            i, short = px.CurrentByteIndex, name.rpartition(":")[2]
            o = tag_end(i)
            e = {"n": short, "i": i, "o": o, "empty": data[o - 2:o] == b"/>"}
            if short == "sheetData":
                p, box["at"] = name[:-9], (i, o)
            elif short == "row" and stack and stack[-1]["n"] == "sheetData":
                e["r"] = int(a["r"]) - 1 if "r" in a else max(rows, default=-1) + 1
                rows[e["r"]] = {"start": i, "cells": []}
            elif short == "c" and stack and stack[-1]["n"] == "row":
                m = re.fullmatch(r"([A-Z]+)(\d+)", a.get("r", ""))
                if not m:
                    raise kit.Problem("Cells in this file have no address, so it can't be changed here.")
                e["rc"] = (int(m[2]) - 1, kit.column(m[1]))
                cells[e["rc"]] = {"i": i, "s": a.get("s"), "f": None}
            stack.append(e)

        def end(_):
            i, e = px.CurrentByteIndex, stack.pop()
            j = e["o"] if e["empty"] else tag_end(i)              # <c/> is reported at its end, not at its start
            if e["n"] == "f" and stack and "rc" in stack[-1]:
                cells[stack[-1]["rc"]]["f"] = data[e["i"]:j]
            elif "rc" in e:
                cells[e["rc"]]["j"] = j
                rows[e["rc"][0]]["cells"].append(e["rc"][1])
            elif "r" in e:
                rows[e["r"]].update(j=j, close=i, empty=e["empty"])
            elif e["n"] == "sheetData":
                box.update(close=i, j=j, empty=e["empty"])
        px.StartElementHandler, px.EndElementHandler = start, end
        try:
            px.Parse(data, True)
        except xml.parsers.expat.ExpatError:
            raise kit.Problem("This spreadsheet is damaged.")
        if "j" not in box or re.match(rb"""<\?xml[^>]*encoding=["'](?!utf-8)""", data, re.I) or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            raise kit.Problem("This spreadsheet can't be changed here.")
        cuts, fresh = [], {}
        for rc, how in sorted(todo.items()):
            old = cells.get(rc)
            if old:
                cuts.append((old["i"], old["j"], self.xml_of(s, rc, p, old["s"], old["f"] if how == "result" else None)))
            elif self.held(s, rc) is not None or rc in s.formulas:
                fresh.setdefault(rc[0], []).append((rc[1], self.xml_of(s, rc, p, None, None)))
        tail = b""
        for r, new in sorted(fresh.items()):
            row = rows.get(r)
            if row and not row["empty"]:
                for c, x in new:
                    after = [k for k in row["cells"] if k > c]
                    at = cells[(r, min(after))]["i"] if after else row["close"]
                    cuts.append((at, at, x))
            elif row:
                cuts.append((row["start"], row["j"], data[row["start"]:row["j"]].rstrip(b"/> \n") + b">" + b"".join(x for _, x in new) + f"</{p}row>".encode()))
            else:
                x = f'<{p}row r="{r + 1}">'.encode() + b"".join(x for _, x in new) + f"</{p}row>".encode()
                later = [k for k in rows if k > r]
                if later:
                    at = rows[min(later)]["start"]
                    cuts.append((at, at, x))
                else:
                    tail += x
        if tail:
            cuts.append((box["at"][0], box["j"], f"<{p}sheetData>".encode() + tail + f"</{p}sheetData>".encode()) if box["empty"] else (box["close"], box["close"], tail))
        out, at = [], 0
        for i, j, x in sorted(cuts, key=lambda q: q[:2]):           # sorted() keeps new neighbours in their order
            out += [data[at:i], x]
            at = j
        return b"".join(out) + data[at:]

    def bytes(self):
        """The whole file as it should be saved."""
        out = io.BytesIO()
        with zipfile.ZipFile(self.path) as z, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
            for i in z.infolist():
                b, n = z.read(i), i.filename
                s = next((s for s in self.sheets if s.part == n), None)
                todo = {rc: how for (name, rc), how in self.edits.items() if s and name == s.name}
                if todo:
                    b = self.patched(s, b, todo)
                elif n == "xl/calcChain.xml":
                    continue                                        # Excel makes a new one
                elif n == "[Content_Types].xml":
                    b = re.sub(rb"<(\w+:)?Override\b[^>]*calcChain[^>]*?(/>|>\s*</(\w+:)?Override>)", b"", b)
                elif n == "xl/_rels/workbook.xml.rels":
                    b = re.sub(rb"<(\w+:)?Relationship\b[^>]*calcChain[^>]*?(/>|>\s*</(\w+:)?Relationship>)", b"", b)
                elif n == "xl/workbook.xml":
                    b = self.count_again(b)
                new.writestr(i, b, compress_type=i.compress_type)
        return out.getvalue()

    @staticmethod
    def count_again(b):
        """Excel and LibreOffice work out every formula when they open the file."""
        m = re.search(rb"<(\w+:)?calcPr\b[^>]*?(/?)>", b)
        if m:
            t = re.sub(rb'\s+fullCalcOnLoad="[^"]*"', b"", m[0])
            k = len(t) - (2 if t.endswith(b"/>") else 1)
            return b[:m.start()] + t[:k].rstrip() + b' fullCalcOnLoad="1"' + t[k:] + b[m.end():]
        for name in (b"definedNames", b"externalReferences", b"functionGroups", b"sheets"):
            if m := re.search(rb"</(\w+:)?" + name + rb"\s*>", b):
                return b[:m.end()] + b"<" + (m[1] or b"") + b'calcPr fullCalcOnLoad="1"/>' + b[m.end():]
        return b

    def save(self):
        data = self.bytes()
        try:                                                        # read it back before the old file goes
            back = {s.name: s for s in kit.read_xlsx(io.BytesIO(data))}
        except kit.Problem:
            back = {}
        for s in self.sheets:
            for (name, rc) in self.edits:
                if name == s.name and (name not in back or self.held(back[name], rc) != self.held(s, rc) or (rc in s.formulas) != (rc in back[name].formulas)):
                    raise kit.Problem("The change could not be written safely, so the file was left as it was.")
        kit.save_bytes(self.path, data)
        self.edits = {}
