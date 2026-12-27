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
BLOCK = {"heading", "paragraph", "list item", "table cell", "caption", "static", "section", "article", "definition", "block quote",
         "description value"}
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


def flat(x, depth=0):
    """A block's whole text, with the links and bold words inside it in place."""
    t = x.get_text_iface()
    if not t:
        return x.get_name() or ""
    try:
        s = Atspi.Text.get_text(t, 0, min(Atspi.Text.get_character_count(t), 1500))
        if "\ufffc" not in s or depth > 4:
            return s
        out, k, kids = [], 0, x.get_child_count()
        for part in re.split("(\ufffc)", s):
            if part == "\ufffc":
                c = x.get_child_at_index(k) if k < min(kids, 60) else None
                k += 1
                part = " " + flat(c, depth + 1) + " " if c else " "
            out.append(part)
        return "".join(out)
    except GLib.Error:
        return ""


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
    stack = [(w, False, False)]                              # node, inside a web page, its text was read with a parent's
    while stack and n < 6000 and time.time() - t0 < 4:       # depth first: the order it reads in
        x, page, told = stack.pop()
        n += 1
        try:
            role, st = x.get_role_name(), x.get_state_set()
            shown = has(st, S.SHOWING)
            if role == "document web":
                if not shown:                                # a tab in the background
                    continue
                page = page_open = True
                busy = busy or has(st, S.BUSY)
            if x is not w and not has(st, S.VISIBLE) and not page:
                continue
            name = clean(x.get_name(), 70)
            write = role in WRITE and has(st, S.EDITABLE) or role == "password text"
            # a page can be used below the fold too: pressing does not need scrolling there
            if (shown or page) and write:
                found.append((x, role, name or clean(x.get_description(), 50) or "text box", "secret" if role == "password text" else "write", page, st))
            elif (shown or page) and role in PRESS and (name or role == "link" and content(x)):
                found.append((x, role, name or content(x, 70), "press", page, st))
            if page and role in BLOCK and not told and not write:
                own = x.get_text_iface()
                own = clean(Atspi.Text.get_text(own, 0, 200), 200) if own else ""
                line = clean(flat(x), 320) if own or role not in ("section", "list item", "table cell") else ""
                if len(line) > 1:
                    reads.append(line)
                    told = True
            elif not page and shown and role in READ:
                line = name or content(x, 140)
                if line and LOADING.match(line):
                    busy = True
                elif line:
                    reads.append(line)
            kids = x.get_child_count()
            if kids and not (role == "link" and name):
                stack += reversed([(c, page, told) for c in (x.get_child_at_index(k) for k in range(min(kids, 250))) if c])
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
    act = x.get_action_iface()
    names = [(Atspi.Action.get_action_name(act, k) or "").lower() for k in range(Atspi.Action.get_n_actions(act))] if act else []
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
    focus(x)
    time.sleep(0.1)
    e = x.get_editable_text_iface()
    if e:
        try:
            Atspi.EditableText.set_text_contents(e, text)
        except GLib.Error:
            pass
        time.sleep(0.15)
    if content(x, 400) != clean(text, 400):                  # it did not take, or stands beside what was there: type over it like a person
        focus(x)
        if not key("ctrl+a"):
            return {"ok": False, "error": "another window is in front"}
        subprocess.run(["wtype", "--", text], timeout=20)
        time.sleep(0.25)
    got = content(x, 400)
    # some boxes add a unit or a dash of their own, but “3” inside “31” is another number
    ok = got == clean(text, 400) or len(text.strip()) > 3 and clean(text, 60) in got
    if ok and enter:
        focus(x)
        key("Return")
    return {"ok": ok, "value": got[:80]} if ok else {"ok": False, "error": "the text did not arrive", "value": got[:80]}


def choose(num, text):
    """Pick an entry of a drop-down list with the keyboard, like a person: only then does the page notice."""
    x, role, name, kind = items[num]
    every = [o for o, _ in options(x)]
    low = text.strip().lower()
    want = next((k for k, o in enumerate(every) if o.lower() == low), None)
    if want is None:
        want = next((k for k, o in enumerate(every) if low in o.lower()), None)
    if want is None:
        return {"ok": False, "error": "it offers: " + ", ".join(every)}
    chosen = lambda: next((k for k, (_, c) in enumerate(options(x)) if has(c.get_state_set(), S.SELECTED)), 0)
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
