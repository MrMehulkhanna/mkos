#!/usr/bin/python3
"""Reads and works the window in front, for the assistant (core/pilot.py).

Apps already describe their buttons, text boxes and links to screen readers
(AT-SPI). That description is text, so the assistant needs no vision model and
no GPU to know what is on the screen, and pressing goes through the app itself
instead of guessing at pixels.

Its own process, run with the system's Python (the bindings live there, not in
the backend's virtualenv): one JSON request per line in, one JSON answer out.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import warnings

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib                        # noqa: E402

warnings.filterwarnings("ignore")
S = Atspi.StateType
PRESS = {"button", "push button", "toggle button", "link", "menu item", "check box", "check menu item", "radio button",
         "radio menu item", "page tab", "combo box", "list item", "push button menu", "switch", "tree item", "icon", "menu", "table cell"}
WRITE = {"entry", "text", "password text", "spin button", "search box", "terminal"}
# of a web page: what is part of a line of text, what is a line by itself, and what is a box around things that belong together
INLINE = {"link", "static", "label", "mark", "emphasis", "strong", "code", "time", "superscript", "subscript", "suggestion", "insertion", "deletion", "content insertion",
          "content deletion", "image", "icon", "button", "push button", "toggle button", "check box", "radio button", "switch", "combo box", "entry", "spin button",
          "search box", "password text", "text", "math", "footnote", "list item marker"}
TEXTUAL = {"heading", "paragraph", "caption", "static", "block quote", "definition", "description value", "description term"}
CARD = {"section", "article", "list item", "grouping", "panel", "figure"}
CELLS = {"table cell", "column header", "row header", "table column header", "table row header"}
MUTE = {"check box", "radio button", "switch", "check menu item", "combo box", "password text"}      # their label says it, or they are listed with what can be used
LONG, SHORT = 320, 160                                       # the most of a line, and of a box read as one line
LOADING = re.compile(r"(Waiting for|Connected to|Connecting to|Transferring data|Looking up|Performing a TLS|Read) ")
# the browser's own bar, as far as a task needs it: the rest only distracts
BAR = re.compile(r"^(back|forward)\b", re.I)
WINDOW = re.compile(r"(close( tab| window)?|minimi[sz]e|maximi[sz]e|restore)$", re.I)
READ = {"heading", "label", "static", "paragraph", "status bar", "alert", "notification", "caption", "dialog"}
# best first: some toolkits offer several
VERBS = ("press", "click", "jump", "activate", "open", "check", "uncheck", "select", "switch", "dodefault", "toggle", "show menu", "expand",
         "collapse", "expand or contract")
TICKS = {"check box", "switch", "radio button", "toggle button", "check menu item"}
items: dict = {}
target = {"pid": None}                                       # the window being worked in: keys go nowhere else


def clean(s, n):
    s = re.sub(r"[\u200e\u200f\u2066-\u2069\ufffc]", "", s or "")
    return re.sub(r"\s+", " ", s).strip()[:n]


def has(st, *names):
    return all(st.contains(n) for n in names)


def content(x, n=80):
    t = x.get_text_iface()
    if not t:
        return ""
    try:
        return clean(Atspi.Text.get_text(t, 0, min(Atspi.Text.get_character_count(t), 400)), n)
    except GLib.Error:
        return ""


def windows():
    d = Atspi.get_desktop(0)
    for i in range(d.get_child_count()):
        try:
            a = d.get_child_at_index(i)
            for k in range(a.get_child_count() if a else 0):
                w = a.get_child_at_index(k)
                if w and w.get_role_name() in ("frame", "window", "dialog", "file chooser", "alert"):
                    yield a, w
        except GLib.Error:
            continue


def find(pid=None, title="", app=""):
    """The window asked for: by process, then title, then name, then whichever is active."""
    best, score = None, 0
    for a, w in windows():
        try:
            st, name = w.get_state_set(), w.get_name() or ""
            s = 1 + 2 * has(st, S.ACTIVE) + has(st, S.SHOWING)
            if pid and a.get_process_id() == pid:
                s += 20
            if title and clean(title, 200) == clean(name, 200):
                s += 10
            if app and app.lower() in (a.get_name() or "").lower():
                s += 8
            if s > score:
                best, score = (a, w), s
        except GLib.Error:
            continue
    wanted = 20 if pid else 8 if app else 3
    return best if score >= wanted else None


class Part:
    """One thing of a web page and all in it, fetched once: every question to the browser costs time."""
    __slots__ = ("x", "role", "st", "name", "own", "kids")


def fetch(x, end, depth=0):
    end["n"] -= 1
    if end["n"] < 0 or depth > 80 or time.time() > end["t"]:
        return None
    try:
        p = Part()
        p.x, p.role, p.st, p.name = x, x.get_role_name(), x.get_state_set(), clean(x.get_name(), 200)
        t = x.get_text_iface()
        p.own = Atspi.Text.get_text(t, 0, min(Atspi.Text.get_character_count(t), 8000)) if t else None
        kids = [] if p.role == "combo box" else [x.get_child_at_index(k) for k in range(min(x.get_child_count(), 250))]
        p.kids = [c and fetch(c, end, depth + 1) for c in kids]
        # where the children stand in the text: some browsers count their plain text as children too
        if p.own and p.own.count("\ufffc") != len(p.kids):
            p.kids = [c for c in p.kids if not c or c.role != "static"]
        return p
    except GLib.Error:
        return None


def walk(p):
    """The text of a part and the things inside it, in the order they are read."""
    kids = iter(p.kids)
    for bit in re.split("(\ufffc)", p.own) if p.own and p.own.strip() else ["\ufffc"] * len(p.kids):
        yield next(kids, None) if bit == "\ufffc" else bit


def flat(p, most=2000):
    """All the words in a part, in one line."""
    if p.role in MUTE:
        return ""
    if not p.kids:
        return p.own if p.own and p.own.strip("\ufffc \n") else p.name if p.own is None else ""
    out, size = [], 0
    for bit in walk(p):
        if bit is None or size > most:
            continue
        bit = bit if isinstance(bit, str) else (" {} " if bit.role in INLINE else " · {} · ").format(flat(bit, most - size))
        size += len(bit)
        out.append(bit)
    return re.sub(r"\s*(·\s*)+", " · ", "".join(out)).strip(" ·")


_WORD = re.compile(r"\w")
_END = re.compile(r"[.!?…][”\")\]]*\s+(?=[A-Z“\"(\[])| · ")
_ABBR = re.compile(r"(?:\b(?:Dr|Mr|Mrs|Ms|St|Prof|No|Rs|vs|etc|Jr|Sr|approx|e\.g|i\.e)|\b[A-Z])\.\s+$")


def pieces(s):
    """A long text in lines of its own sentences."""
    out, s = [], clean(s, 8000).strip(" ·")
    while len(s) > LONG:
        ends = [m.end() for m in _END.finditer(s[:LONG]) if not _ABBR.search(s[:m.end()])]
        cut = ends[-1] if ends and ends[-1] > 60 else s.rfind(" ", 60, LONG) + 1 or LONG
        out.append(s[:cut].strip(" ·"))
        s = s[cut:].strip(" ·")
    return [*out, s] if len(s) > 1 else out


def say(p, reads, heads=()):
    """The lines of a page: a table row with the names of its columns, a card with all that belongs to it, a paragraph in sentences."""
    role = p.role
    if role in MUTE or role in WRITE and has(p.st, S.EDITABLE):
        return
    if role in PRESS and role not in ("list item", "table cell", "tree item"):      # its name is among the things to press
        if len(t := clean(flat(p), 700)) > 70:
            reads += pieces(t)
        return
    if role == "table":
        heads = []
    if role in ("table row", "row"):
        cells = [c for c in p.kids if c and c.role in CELLS]
        texts = [clean(flat(c, 300), 200) for c in cells]
        if len(cells) > 1 and max(map(len, texts)) <= 120:
            if all("header" in c.role for c in cells) and isinstance(heads, list):
                heads[:] = texts
            names = heads if len(heads) == len(texts) and heads != texts else [""] * len(texts)
            reads.append(" · ".join(f"{h}: {t}" if h and h.lower() != t.lower() else t for h, t in zip(names, texts) if t))
            return
    words = _WORD.search(p.own or "")                        # a dot before a line says nothing
    kids = [c for c in p.kids if c]
    if role != "document web" and (words or role in TEXTUAL or role in CARD and len(kids) > 1 and speaks(p)):
        most = LONG if all(c.role in INLINE for c in kids) else SHORT
        whole = clean(flat(p, most + 100), most + 1).lstrip("•◦▪‣ ")
        if len(whole) <= most:
            if len(whole) > 1:
                reads.append(whole)
            return
    line = ""
    for bit in walk(p):
        if isinstance(bit, str):
            line += bit
        elif bit and bit.role in INLINE and (line.strip() or words or role in TEXTUAL):
            line += f" {flat(bit)} "
        elif bit:
            reads += pieces(line)
            line = ""
            say(bit, reads, heads)
    reads += pieces(line)


def speaks(p, depth=0):
    """Does it say anything besides the names of what can be pressed in it?"""
    return any(c and c.role not in MUTE | WRITE and (c.role not in PRESS or c.role in ("list item", "table cell")) and
               (bool(_WORD.search(c.own or "")) or depth < 6 and speaks(c, depth + 1)) for c in p.kids)


def verbs(x):
    act = x.get_action_iface()
    return [(Atspi.Action.get_action_name(act, k) or "").lower() for k in range(Atspi.Action.get_n_actions(act))] if act else []


def usable(p, found):
    """What can be pressed or written in. Lines and cells only if the page made them do something."""
    role, name = p.role, clean(p.name, 70)
    if role in WRITE and has(p.st, S.EDITABLE) or role == "password text":
        found.append((p.x, role, name or clean(p.x.get_description(), 50) or "text box", "secret" if role == "password text" else "write", True, p.st))
        return
    if role in PRESS and role not in ("list item", "table cell", "icon", "tree item", "menu"):
        if name := name or role == "link" and clean(flat(p), 70):
            found.append((p.x, role, name, "press", True, p.st))
            if role in ("link", "combo box"):
                return
    elif role in ("section", "list item", "table cell", "tree item", "icon", "menu", "image", "static", "paragraph", "heading", "label") and set(verbs(p.x)) & set(VERBS):
        inner = []
        for c in p.kids:
            if c:
                usable(c, inner)
        name = name or clean(flat(p, 200), 121)
        # a box that reacts to a click, but holds buttons of its own or half the page, is no button
        if not inner and 0 < len(name) <= 120:
            found.append((p.x, role, name[:70], "press", True, p.st))
        found += inner
        return
    for c in p.kids:
        if c:
            usable(c, found)


def options(x):
    """The choices of a drop-down list: its own children, or those of the list inside it."""
    out, todo = [], [x]
    while todo and len(out) < 40:
        n = todo.pop(0)
        for k in range(min(n.get_child_count(), 60)):
            c = n.get_child_at_index(k)
            if c and c.get_role_name() in ("menu item", "list item", "option"):
                out.append((clean(c.get_name(), 60), c))
            elif c and c.get_role_name() in ("menu", "list", "list box", "window"):
                todo.append(c)
    return out


def look(pid=None, title="", app="", words=(), limit=45, room=3000):
    items.clear()
    hit = find(pid, title, app)
    if not hit:
        return {"ok": False, "error": "no readable window"}
    a, w = hit
    target["pid"] = a.get_process_id()
    t0, n, found, reads = time.time(), 0, [], []
    page_open = busy = False
    stack = [w]
    while stack and n < 6000 and time.time() - t0 < 4:       # depth first: the order it reads in
        x = stack.pop()
        n += 1
        try:
            role, st = x.get_role_name(), x.get_state_set()
            shown = has(st, S.SHOWING)
            if role == "document web":
                if shown and (page := fetch(x, end := {"n": 6000, "t": t0 + 4})):       # not a tab in the background
                    page_open, busy = True, busy or has(st, S.BUSY)
                    n += 6000 - end["n"]
                    say(page, reads)
                    usable(page, found)
                continue
            if x is not w and not has(st, S.VISIBLE):
                continue
            name = clean(x.get_name(), 70)
            write = role in WRITE and has(st, S.EDITABLE) or role == "password text"
            if shown and write:
                found.append((x, role, name or clean(x.get_description(), 50) or "text box", "secret" if role == "password text" else "write", False, st))
            elif shown and role in PRESS and (name or role == "link" and content(x)):
                found.append((x, role, name or content(x, 70), "press", False, st))
            if shown and role in READ:
                line = name or content(x, 140)
                if line and LOADING.match(line):
                    busy = True
                elif line:
                    reads.append(line)
            kids = x.get_child_count()
            if kids and not (role == "link" and name):
                stack += reversed([c for c in (x.get_child_at_index(k) for k in range(min(kids, 250))) if c])
        except GLib.Error:
            continue
    words = [q.lower() for q in words if len(q) > 2]
    closing = any(q.startswith("clos") for q in words)
    found = [e for e in found if (e[4] or not page_open or BAR.search(e[2]) or e[1] == "page tab") and (closing or not WINDOW.match(e[2]))]

    def rank(e):
        x, role, name, kind, page, st = e
        return (any(q in name.lower() for q in words) * 4 + has(st, S.SHOWING) * 3 + (kind != "press") * 3 + page * 2
                + has(st, S.FOCUSED) * 2 - (not has(st, S.SENSITIVE)) * 3)
    keep = sorted(range(len(found)), key=lambda i: (-rank(found[i]), i))[:limit]
    out = []
    for num, i in enumerate(sorted(keep), 1):
        x, role, name, kind, page, st = found[i]
        items[num] = (x, role, name, kind)
        e = {"id": num, "role": role, "name": name, "kind": kind}
        if kind == "write":
            e["value"] = content(x)
        if page_open and not page:
            e["bar"] = True                                  # of the browser itself: its tabs, its address box
        if role == "combo box" and kind == "press" and (every := options(x)):
            e.update(kind="choose", options=[o for o, _ in every], value=next((o for o, c in every if has(c.get_state_set(), S.SELECTED)), ""))
        if role in ("check box", "toggle button", "switch", "radio button", "check menu item"):
            e["on"] = has(st, S.CHECKED) or has(st, S.PRESSED)
        if has(st, S.EXPANDABLE):
            e["opens"] = True                                # shows or hides a part of the page, nothing else
        if has(st, S.FOCUSED):
            e["focused"] = True
        if not has(st, S.SENSITIVE):
            e["disabled"] = True
        out.append(e)
    # of a long page, the parts about the task, in the order they were read
    reads = list(dict.fromkeys(reads))
    best = sorted(range(len(reads)), key=lambda i: (-sum(q in reads[i].lower() for q in words) - bool(re.search(r"\d", reads[i])) * .5, i))
    size, take = 0, []
    for i in best:
        if size + len(reads[i]) <= room:
            size += len(reads[i])
            take.append(i)
    return {"ok": True, "app": a.get_name() or "", "pid": a.get_process_id(), "title": clean(w.get_name(), 120), "items": out,
            "text": [reads[i] for i in sorted(take)], "hidden": len(reads) - len(take), "busy": busy,
            "more": max(0, len(found) - len(out)), "ms": int((time.time() - t0) * 1000)}


def in_front():
    """Is the window being worked in the one that gets the keys? Brings it forward if not."""
    if not shutil.which("hyprctl") or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return True

    def hypr(*a):
        return subprocess.run(["hyprctl", *a], capture_output=True, text=True, timeout=3).stdout
    for attempt in range(2):
        try:
            if json.loads(hypr("activewindow", "-j")).get("pid") == target["pid"]:
                return True
            if attempt == 0:
                w = min((c for c in json.loads(hypr("clients", "-j")) if c["pid"] == target["pid"]), key=lambda c: c["focusHistoryID"])
                hypr("dispatch", f'hl.dsp.focus({{ window = "address:{w["address"]}" }})')
                time.sleep(0.2)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return False
    return False


def key(*names):
    if not in_front():
        return False
    args = ["wtype"]
    for combo in names:
        *mods, k = combo.split("+")
        for m in mods:
            args += ["-M", m]
        args += ["-k", k]
        for m in reversed(mods):
            args += ["-m", m]
    return subprocess.run(args, capture_output=True, timeout=5).returncode == 0


def focus(x):
    c = x.get_component_iface()
    return bool(c and Atspi.Component.grab_focus(c))


def address(x, role):
    """Where a link leads: some sites swallow the press, then the address does it."""
    try:
        url = Atspi.Hyperlink.get_uri(x.get_hyperlink(), 0) if role == "link" else ""
    except (GLib.Error, TypeError):
        url = ""
    return url if re.match(r"https?://", url or "") else ""


def press(num):
    x, role, name, kind = items[num]
    act, names = x.get_action_iface(), verbs(x)
    # a file or list row is opened with Enter: its own action only selects it
    if role in ("list item", "table cell", "icon", "tree item") and not set(names) & {"press", "click", "jump", "activate", "open"}:
        focus(x)
        return {"ok": key("Return"), "how": "enter"}
    for v in VERBS:
        if v in names:
            return {"ok": bool(Atspi.Action.do_action(act, names.index(v))), "how": v, "url": address(x, role)}
    if focus(x):
        return {"ok": key("space" if role in TICKS else "Return"), "how": "key", "url": address(x, role)}
    return {"ok": False, "error": "it cannot be pressed"}


def write(num, text, enter=False):
    x, role, name, kind = items[num]
    if kind == "secret" or x.get_role_name() == "password text":
        return {"ok": False, "error": "password field"}
    want = clean(text, 400)
    # some boxes add a unit or a dash of their own, but “3” inside “31” is another number
    fits = lambda got: got == want or len(want) > 3 and want[:60] in got

    def arrived(wait):
        end = time.time() + wait
        while not fits(content(x, 400)) and time.time() < end:
            time.sleep(0.05)
        return fits(content(x, 400))
    focus(x)
    time.sleep(0.1)
    e, t = x.get_editable_text_iface(), x.get_text_iface()
    if e:
        try:
            if t and (n := Atspi.Text.get_character_count(t)):   # some put the new text beside the old one
                Atspi.EditableText.delete_text(e, 0, n)
            Atspi.EditableText.set_text_contents(e, text)
        except GLib.Error:
            pass
    # Firefox says yes to that and changes nothing: then it is typed over the old text, like a
    # person does. The first key on a new page can get lost, so what is there now is looked at.
    if not (e and arrived(0.2)):
        for again in range(3):
            focus(x)
            time.sleep(0.1)
            if not key("ctrl+a"):
                return {"ok": False, "error": "another window is in front"}
            if again == 2 and len(there := content(x, 400)) < 80:
                subprocess.run(["wtype", "-k", "End", *["-k", "BackSpace"] * len(there)], timeout=20)
            time.sleep(0.1)
            subprocess.run(["wtype", "--", text], timeout=20)
            if arrived(1.5 if again else 0.8):
                break
    got = content(x, 400)
    ok = fits(got)
    if ok and enter:
        focus(x)
        key("Return")
    return {"ok": ok, "value": got[:80]} if ok else {"ok": False, "error": "the text did not arrive", "value": got[:80]}


def choose(num, text):
    """Pick an entry of a drop-down list with the keyboard, like a person: only then does the page notice. The list is
    opened first: then the page hears of one choice, not of every entry on the way, and some load anew at each."""
    x, role, name, kind = items[num]
    entries = options(x)
    every = [o for o, _ in entries]
    low = text.strip().lower()
    want = next((k for k, o in enumerate(every) if o.lower() == low), None)
    if want is None:
        want = next((k for k, o in enumerate(every) if low in o.lower()), None)
    if want is None:
        return {"ok": False, "error": "it offers: " + ", ".join(every)}
    chosen = lambda: next((k for k, (_, c) in enumerate(options(x)) if has(c.get_state_set(), S.SELECTED)), 0)

    def comes(what, wait=1.2):
        end = time.time() + wait
        while not (ok := what()) and time.time() < end:
            time.sleep(0.05)
        return ok
    has_keys = lambda: has(x.get_state_set(), S.FOCUSED)
    # while its list is open the box itself has no focus; Firefox does not call that “expanded”
    is_open = lambda: has(x.get_state_set(), S.EXPANDED) or not has_keys()
    focus(x)
    if (at := chosen()) != want and comes(has_keys):
        steps = sum(has(c.get_state_set(), S.SENSITIVE) for _, c in (entries[at + 1:want + 1] if want > at else entries[want:at]))
        if not key("alt+Down"):
            return {"ok": False, "error": "another window is in front"}
        if comes(is_open):
            time.sleep(0.15)
            key(*["Down" if want > at else "Up"] * steps, "Return")
            try:
                if comes(lambda: chosen() == want):
                    return {"ok": True, "value": every[want]}
                if is_open():
                    key("Escape")
            except GLib.Error:                              # the page loaded itself anew with what was chosen
                return {"ok": True, "value": every[want]}
    focus(x)
    time.sleep(0.15)
    for _ in range(3):                                      # entries that can't be picked are stepped over: look again and go on from there
        at = chosen()
        if at == want:
            break
        for _ in range(abs(want - at)):
            if not key("Down" if want > at else "Up"):
                return {"ok": False, "error": "another window is in front"}
            time.sleep(0.05)
        time.sleep(0.3)
    now = every[chosen()]
    return {"ok": now == every[want], "value": now, "error": f"it still says {now}"}


OPS = {"look": look, "press": press, "write": write, "choose": choose,
       "key": lambda name: {"ok": key(name)},
       "windows": lambda: {"ok": True, "windows": [[a.get_name() or "", a.get_process_id(), clean(w.get_name(), 100)] for a, w in windows()]}}

if __name__ == "__main__":
    # apps only describe themselves once something says it will read
    for prop in ("IsEnabled", "ScreenReaderEnabled"):
        subprocess.run(["busctl", "--user", "set-property", "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Status", prop, "b", "true"],
                       capture_output=True)
    for line in sys.stdin:
        try:
            q = json.loads(line)
            r = OPS[q.pop("op")](**q)
        except Exception as e:                               # an app can vanish at any moment
            r = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:120]}"}
        print(json.dumps(r), flush=True)
