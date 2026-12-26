"""MKOS Opener, the window of mkos-open: one small app for the files people meet every day.

Zip and other archives (look inside, open one file, extract, make a zip), pictures,
PDF, Excel and csv, Word and OpenDocument text, slides, plain text, sound and video.
Everything it needs is already part of MKOS. Text and csv files can be edited; office
files are shown, never rewritten, so opening one can't harm it.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import filekit as kit

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, GObject, Graphene, Gtk, Pango

APP = "org.mkos.Open"
ICONS = {"archive": "package-x-generic", "picture": "image-x-generic", "pdf": "x-office-document", "sheet": "x-office-spreadsheet", "doc": "x-office-document",
         "slides": "x-office-presentation", "media": "video-x-generic", "text": "text-x-generic", "old": "x-office-document", "other": "text-x-preview", "folder": "folder"}
CSS = """
:root { --accent-bg-color: %(accent)s; --accent-color: %(accent)s; --accent-fg-color: #0b0d12;
        --window-bg-color: #0d0f14; --view-bg-color: #0d0f14; --headerbar-bg-color: #0d0f14; --headerbar-backdrop-color: #0d0f14;
        --card-bg-color: rgba(255,255,255,.05); --dialog-bg-color: #171a21; --popover-bg-color: #171a21; }
.paper { background: #171a21; border-radius: 14px; padding: 34px 40px; }
.paper text, .paper textview { background: transparent; }
.cellname { font-weight: 700; min-width: 56px; }
.drop { border: 2px dashed alpha(currentColor, .22); border-radius: 22px; padding: 26px; }
.drop:drop(active) { border-color: var(--accent-color); box-shadow: none; }
.tablecell { padding: 7px 12px; border: 1px solid alpha(currentColor, .14); }
.pdfpage { background: white; border-radius: 4px; }
.grid { font-size: 13px; }
.code { font-family: monospace; font-size: 13.5px; }
listview > row { border-radius: 10px; }
"""


def accent():
    """The colour the MKOS desktop is using now."""
    try:
        d = json.loads((Path.home() / ".config/quickshell/settings.json").read_text())
        c = d.get("wallpaperAccent") if d.get("accent") == "wallpaper" else d.get("accent")
        return c if re.fullmatch(r"#[0-9a-fA-F]{6}", c or "") else "#7aa2f7"
    except (OSError, ValueError):
        return "#7aa2f7"


def work(fn, done, fail=None):
    """Run fn away from the window, then done(result) or fail(error) back in it."""
    def go():
        try:
            r = fn()
        except Exception as e:                      # shown to the user, never swallowed
            GLib.idle_add(lambda e=e: (fail or print)(e) and False)
        else:
            GLib.idle_add(lambda: done(r) and False)
    threading.Thread(target=go, daemon=True).start()


def words(e):
    if isinstance(e, kit.Problem):
        return str(e)
    if isinstance(e, FileNotFoundError):
        return "This file is no longer there."
    if isinstance(e, PermissionError):
        return "You don't have permission to do that."
    if isinstance(e, OSError) and e.errno == 28:
        return "The disk is full."
    print(f"mkos-open: {type(e).__name__}: {e}", file=sys.stderr)
    return "This file can't be read. It may be damaged."


def button(icon=None, tip="", do=None, label=None, css=()):
    b = Gtk.Button()
    if icon and label:
        b.set_child(Adw.ButtonContent(icon_name=icon, label=label))
    elif icon:
        b.set_icon_name(icon)
    else:
        b.set_label(label)
    if tip:
        b.set_tooltip_text(tip)
    if do:
        b.connect("clicked", lambda *_: do())
    for c in css:
        b.add_css_class(c)
    return b


def scroller(child, **kw):
    return Gtk.ScrolledWindow(child=child, hexpand=True, vexpand=True, **kw)


class View:
    """One way of showing a file. widget fills the window, tools go into its title bar."""
    note = ""

    def __init__(self, win, path):
        self.win, self.path, self.tools, self.dirty = win, path, [], False
        self.widget = None

    def key(self, name, ctrl):
        return False

    def find(self, text, back=False):
        return None                                 # None: this view has no search

    def close(self):
        pass


# ── archives ─────────────────────────────────────────────────────────────────
class Entry(GObject.Object):
    def __init__(self, d, label):
        super().__init__()
        self.d, self.label = d, label


class Archive(View):
    def __init__(self, win, path, items):
        super().__init__(win, path)
        self.items, self.here, self.password, self.running = items, "", None, []
        self.kids = {}
        for i in items:
            self.kids.setdefault(i["name"].rpartition("/")[0], []).append(i)
        files = [i for i in items if not i["dir"]]
        total = sum(i["size"] for i in files)
        self.note = f"{len(files)} {'file' if len(files) == 1 else 'files'}" + (f", {kit.human(total)} when extracted" if total >= 0 else "")
        self.store = Gio.ListStore(item_type=Entry)
        f = Gtk.SignalListItemFactory()
        f.connect("setup", self.setup)
        f.connect("bind", self.bind)
        self.list = Gtk.ListView(model=Gtk.SingleSelection(model=self.store), factory=f, single_click_activate=False)
        self.list.connect("activate", lambda _, n: self.enter(self.store.get_item(n).d))
        self.up = button("go-up-symbolic", "Up one folder", lambda: self.show(self.here.rpartition("/")[0]), css=["flat"])
        self.where = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.START, hexpand=True, css_classes=["dim-label"])
        bar = Gtk.Box(spacing=8, margin_start=14, margin_end=14, margin_top=4, margin_bottom=4)
        bar.append(self.up), bar.append(self.where)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(bar)
        box.append(scroller(Adw.Clamp(maximum_size=980, child=self.list, margin_start=10, margin_end=10, margin_bottom=16)))
        self.widget = box
        self.go = button("folder-download-symbolic", "Take everything out into a new folder", self.extract, "Extract all", ["suggested-action"])
        self.tools = [self.go]
        only = self.kids.get("", [])
        self.show(only[0]["name"] if len(only) == 1 and only[0]["dir"] else "")

    def setup(self, _, li):
        row = Gtk.Box(spacing=12, margin_top=7, margin_bottom=7, margin_start=8, margin_end=8)
        row.icon, row.name = Gtk.Image(pixel_size=24), Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE)
        row.size = Gtk.Label(css_classes=["dim-label", "numeric"])
        row.save = button("document-save-symbolic", "Save this file…", css=["flat"])
        row.save.connect("clicked", lambda *_: self.save(li.get_item().d))
        for w in (row.icon, row.name, row.size, row.save):
            row.append(w)
        li.set_child(row)

    def bind(self, _, li):
        row, e = li.get_child(), li.get_item()
        row.icon.set_from_icon_name(ICONS["folder" if e.d["dir"] else kind_by_name(e.d["name"])])
        row.name.set_label(e.label)
        n = len(self.kids.get(e.d["name"], []))
        row.size.set_label((f"{n} item" + "s" * (n != 1)) if e.d["dir"] else "link" if e.d["link"] else kit.human(e.d["size"]) if e.d["size"] >= 0 else "")
        row.save.set_visible(not e.d["dir"] and not e.d["link"])

    def show(self, folder):
        self.here = folder
        self.up.set_sensitive(bool(folder))
        self.where.set_label(shown(folder.replace("/", "  ›  ")) if folder else shown(self.path.name))
        kids = sorted(self.kids.get(folder, []), key=lambda i: (not i["dir"], i["name"].lower()))
        self.store.splice(0, self.store.get_n_items(), [Entry(i, shown(i["name"].rpartition("/")[2])) for i in kids])

    def enter(self, d):
        if d["dir"]:
            self.show(d["name"])
        elif d["link"]:
            self.win.say("This is a link to another file.")
        else:
            into = tempfile.mkdtemp(dir=self.win.app.temp())
            self.locked(lambda pw: kit.extract_one(self.path, d["raw"], into, pw), lambda p: (p.chmod(0o400), self.win.app.show(p, inside=self.path.name)))

    def save(self, d):
        def chosen(dst):
            def do(pw):
                with tempfile.TemporaryDirectory(dir=self.win.app.temp()) as t:
                    p = kit.extract_one(self.path, d["raw"], t, pw)
                    kit.save_bytes(dst, p.read_bytes()) if d["size"] < 2**26 else shutil.copyfile(p, dst)
                return dst
            self.locked(do, lambda p: self.win.done(f"Saved {shown(p.name)}", p))
        self.win.ask_save(d["name"].rpartition("/")[2], chosen)

    def extract(self):
        self.go.set_sensitive(False)

        def done(r):
            self.go.set_sensitive(True)
            folder, unsafe = r
            self.win.done(f"Extracted to {shown(folder.name)}" + (f". {unsafe} unsafe {'entry was' if unsafe == 1 else 'entries were'} left out" if unsafe else ""), folder)
        dest = None if os.access(self.path.parent, os.W_OK) and not self.win.inside else GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or str(Path.home())
        self.running = []
        self.locked(lambda pw: kit.extract_all(self.path, dest, pw, self.running), done, lambda: self.go.set_sensitive(True))

    def locked(self, fn, done, stopped=lambda: None):
        """Run fn(password); ask for one when the archive wants it."""
        self.win.busy(True)

        def fail(e):
            self.win.busy(False)
            if isinstance(e, kit.NeedPassword):
                self.win.ask_password("That password didn't fit" if e.wrong else "This archive has a password", lambda pw: (setattr(self, "password", pw), self.locked(fn, done, stopped)), stopped)
            else:
                stopped()
                self.win.say(words(e))
        work(lambda: fn(self.password), lambda r: (self.win.busy(False), done(r)), fail)

    def close(self):
        for p in self.running:
            p.kill()

    def key(self, name, ctrl):
        if name == "BackSpace" and self.here:
            self.show(self.here.rpartition("/")[0])
            return True


def kind_by_name(name):
    e = kit.ext(name)
    return next((k for k, g in (("archive", kit.ARCHIVE), ("picture", kit.PICTURE), ("sheet", kit.SHEET), ("doc", kit.DOC), ("slides", kit.SLIDES), ("media", kit.MEDIA), ("text", kit.TEXT), ("old", kit.OLD_OFFICE)) if e in g), "pdf" if e == "pdf" else "other")


def shown(name):
    """A file name the screen can draw, whatever bytes it holds."""
    return str(name).encode("utf-8", "surrogateescape").decode("utf-8", "replace").replace("\n", " ")


# ── pictures ─────────────────────────────────────────────────────────────────
class Picture(View):
    def __init__(self, win, path, pic):
        super().__init__(win, path)
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.scroll = scroller(self.pic)
        over = Gtk.Overlay(child=self.scroll)
        self.widget = over
        self.siblings = []
        for icon, step, side, tip in (("go-previous-symbolic", -1, Gtk.Align.START, "Previous picture"), ("go-next-symbolic", 1, Gtk.Align.END, "Next picture")):
            b = button(icon, tip, lambda s=step: self.step(s), css=["osd", "circular"])
            b.set_halign(side), b.set_valign(Gtk.Align.CENTER), b.set_margin_start(14), b.set_margin_end(14)
            over.add_overlay(b)
            b.set_visible(False)
            setattr(self, "prev" if step < 0 else "next", b)
        self.tools = [button("zoom-out-symbolic", "Smaller", lambda: self.zoom_by(1 / 1.25)), button("zoom-fit-best-symbolic", "Fit in the window", lambda: self.zoom_to(0)), button("zoom-in-symbolic", "Larger", lambda: self.zoom_by(1.25)),
                      button("object-rotate-right-symbolic", "Turn", self.turn), button("document-save-as-symbolic", "Save a copy as PNG, JPG or WebP…", self.save)]
        s = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        s.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        s.connect("scroll", self.wheel)
        self.scroll.add_controller(s)
        c = Gtk.GestureClick()
        c.connect("pressed", lambda _g, n, *_: n == 2 and self.zoom_to(0 if self.zoom else 1))
        self.scroll.add_controller(c)
        self.zoom, self.timer = 0, 0
        self.put(pic)
        work(self.look, self.found)

    @staticmethod
    def load(path):
        a = GdkPixbuf.PixbufAnimation.new_from_file(str(path)) if kit.ext(path) in ("gif", "webp") else None
        if a and not a.is_static_image():
            return a
        if kit.ext(path) in ("svg", "svgz"):        # a drawing has no size of its own: make it sharp
            return GdkPixbuf.Pixbuf.new_from_file_at_size(str(path), 2400, 2400)
        p = a.get_static_image() if a else GdkPixbuf.Pixbuf.new_from_file(str(path))
        return p.apply_embedded_orientation() or p

    def put(self, pic):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.moving = isinstance(pic, GdkPixbuf.PixbufAnimation)
        if self.moving:
            self.iter = pic.get_iter(None)
            self.buf = self.iter.get_pixbuf()
            self.frame()
        else:
            self.buf = pic
        self.pic.set_paintable(Gdk.Texture.new_for_pixbuf(self.buf))
        self.note = f"{self.buf.get_width()} × {self.buf.get_height()}"
        self.zoom_to(0)

    def frame(self):
        self.iter.advance(None)
        self.pic.set_paintable(Gdk.Texture.new_for_pixbuf(self.iter.get_pixbuf()))
        self.timer = GLib.timeout_add(max(20, self.iter.get_delay_time()), self.frame)
        return False

    def look(self):
        if self.win.inside:
            return []
        return sorted((p for p in self.path.parent.iterdir() if kit.ext(p) in kit.PICTURE and not p.name.startswith(".") and p.is_file()), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())])

    def found(self, files):
        self.siblings = files
        for b in (self.prev, self.next):
            b.set_visible(len(files) > 1)

    def step(self, n):
        if len(self.siblings) < 2:
            return
        i = self.siblings.index(self.path) if self.path in self.siblings else 0
        p = self.siblings[(i + n) % len(self.siblings)]
        self.path = p
        work(lambda: self.load(p), lambda b: self.path == p and (self.put(b), self.win.named(p, self.note)), lambda e: self.path == p and self.win.say(f"{shown(p.name)}: {words(e)}"))

    def zoom_to(self, z):
        """0 fits the window, 1 is one picture dot per screen dot."""
        self.zoom = z
        f = max(1, self.win.get_scale_factor())
        self.pic.set_size_request(*((-1, -1) if not z else (int(self.buf.get_width() * z / f), int(self.buf.get_height() * z / f))))
        self.pic.set_halign(Gtk.Align.CENTER if z else Gtk.Align.FILL), self.pic.set_valign(Gtk.Align.CENTER if z else Gtk.Align.FILL)

    def zoom_by(self, k):
        z = self.zoom or min(self.scroll.get_width() * self.win.get_scale_factor() / self.buf.get_width(), self.scroll.get_height() * self.win.get_scale_factor() / self.buf.get_height())
        self.zoom_to(max(.02, min(z * k, 16, 16000 / max(self.buf.get_width(), self.buf.get_height()))))

    def wheel(self, c, _dx, dy):
        if c.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK or not self.zoom:
            self.zoom_by(1.12 if dy < 0 else 1 / 1.12)
            return True
        return False

    def turn(self):
        if not self.moving:
            self.put(self.buf.rotate_simple(GdkPixbuf.PixbufRotation.CLOCKWISE))
            self.win.named(self.path, self.note)

    def save(self):
        def to(dst):
            kind = {"jpg": "jpeg", "jpeg": "jpeg", "webp": "webp", "tif": "tiff", "tiff": "tiff", "bmp": "bmp"}.get(kit.ext(dst), "png")
            dst = dst if kit.ext(dst) else dst.with_suffix(".png")
            buf = self.buf

            def do():
                b = buf
                if kind in ("jpeg", "bmp") and b.get_has_alpha():        # these have no see-through: put it on white
                    b = b.composite_color_simple(b.get_width(), b.get_height(), GdkPixbuf.InterpType.NEAREST, 255, 64, 0xffffff, 0xffffff)
                ok, data = b.save_to_bufferv(kind, ["quality"] if kind == "jpeg" else [], ["93"] if kind == "jpeg" else [])
                kit.save_bytes(dst, data)
                return dst
            work(do, lambda p: self.win.done(f"Saved {shown(p.name)}", p), lambda e: self.win.say(words(e) if isinstance(e, OSError) else f"Can't save as {kind.upper()}. Try .png or .jpg."))
        self.win.ask_save(self.path.stem + (".png" if kit.ext(self.path) != "png" else ".jpg"), to)

    def key(self, name, ctrl):
        do = {"Left": lambda: self.step(-1), "Right": lambda: self.step(1), "plus": lambda: self.zoom_by(1.25), "equal": lambda: self.zoom_by(1.25), "minus": lambda: self.zoom_by(.8), "0": lambda: self.zoom_to(0), "1": lambda: self.zoom_to(1), "r": self.turn}.get(name)
        if do and not (name in ("Left", "Right") and self.zoom):
            do()
            return True

    def close(self):
        if self.timer:
            GLib.source_remove(self.timer)


# ── PDF ──────────────────────────────────────────────────────────────────────
class Page(GObject.Object):
    def __init__(self, n, w, h):
        super().__init__()
        self.n, self.w, self.h = n, w, h


class Pdf(View):
    def __init__(self, win, path, info):
        super().__init__(win, path)
        self.password, sizes = info
        self.pages = [Page(i + 1, w, h) for i, (w, h) in enumerate(sizes)]
        self.note = f"{len(sizes)} page" + "s" * (len(sizes) != 1)
        self.zoom, self.cache, self.waiting, self.active, self.bound, self.closed = 1.0, {}, [], 0, {}, False
        store = Gio.ListStore(item_type=Page)
        store.splice(0, 0, self.pages)
        f = Gtk.SignalListItemFactory()
        f.connect("setup", lambda _, li: li.set_child(Gtk.Picture(css_classes=["pdfpage"], halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=8)))
        f.connect("bind", self.bind)
        f.connect("unbind", lambda _, li: self.bound.pop(li.get_item().n, None))
        self.list = Gtk.ListView(model=Gtk.NoSelection(model=store), factory=f)
        self.scroll = scroller(self.list)
        self.widget = self.scroll
        self.tools = [button("zoom-out-symbolic", "Smaller", lambda: self.set_zoom(self.zoom / 1.2)), button("zoom-in-symbolic", "Larger", lambda: self.set_zoom(self.zoom * 1.2)), button("edit-copy-symbolic", "Copy all the text", self.copy)]
        s = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        s.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        s.connect("scroll", lambda c, _x, dy: bool(c.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK) and (self.set_zoom(self.zoom * (1.1 if dy < 0 else 1 / 1.1)) or True))
        self.scroll.add_controller(s)

    @staticmethod
    def load(path, password=None):
        pw = ["-upw", password] if password else []
        r = subprocess.run(["pdfinfo", "-f", "1", "-l", "100000", *pw, str(path)], capture_output=True, text=True, errors="replace")
        if "Incorrect password" in r.stderr:
            raise kit.NeedPassword(bool(password))
        sizes = [(float(a), float(b)) for a, b in re.findall(r"^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+)", r.stdout, re.M)]
        turns = [int(x) for x in re.findall(r"^Page\s+\d+ rot:\s+(\d+)", r.stdout, re.M)]
        if not sizes:
            raise kit.Problem("This PDF is damaged.")
        return password, [(h, w) if t % 180 else (w, h) for (w, h), t in zip(sizes, turns + [0] * len(sizes))]

    def size(self, p):
        k = 1.25 * self.zoom
        return max(1, int(p.w * k)), max(1, int(p.h * k))

    def bind(self, _, li):
        p, pic = li.get_item(), li.get_child()
        pic.set_size_request(*self.size(p))
        self.bound[p.n] = pic
        got = self.cache.get(p.n)
        pic.set_paintable(got[1] if got else None)
        if not got or got[0] != self.zoom:
            self.want(p)

    def want(self, p):
        self.waiting = [x for x in self.waiting if x.n != p.n] + [p]
        self.next()

    def next(self):
        while self.active < 2 and self.waiting and not self.closed:
            p = self.waiting.pop()                  # the page asked for last is the one on screen
            if p.n not in self.bound:
                continue
            self.active += 1
            zoom, dots = self.zoom, self.size(p)[0] * max(1, self.win.get_scale_factor())

            def draw(p=p, dots=min(dots, 6000)):
                cmd = ["pdftocairo", "-png", "-singlefile", "-f", str(p.n), "-l", str(p.n), "-scale-to-x", str(dots), "-scale-to-y", "-1", *(["-upw", self.password] if self.password else []), str(self.path), "-"]
                r = subprocess.run(cmd, capture_output=True, timeout=60)
                return Gdk.Texture.new_from_bytes(GLib.Bytes.new(r.stdout))

            def done(t, p=p, zoom=zoom):
                self.active -= 1
                self.cache.pop(p.n, None)
                self.cache[p.n] = (zoom, t)
                while len(self.cache) > 14:
                    self.cache.pop(next(iter(self.cache)))
                if p.n in self.bound:
                    self.bound[p.n].set_paintable(t)
                    if zoom != self.zoom:
                        self.want(p)
                self.next()

            def fail(e):
                self.active -= 1
                self.next()
            work(draw, done, fail)

    def set_zoom(self, z):
        z = max(.3, min(z, 4))
        a = self.scroll.get_vadjustment()
        at = a.get_value() / max(1, a.get_upper())
        self.zoom = z
        for n, pic in self.bound.items():
            pic.set_size_request(*self.size(self.pages[n - 1]))
            self.want(self.pages[n - 1])
        GLib.timeout_add(60, lambda: a.set_value(at * a.get_upper()) or False)

    def find(self, text, back=False):
        """Goes to the next page that has the words."""
        if not text:
            return True

        def look(pages):
            self.words = pages
            text_ = " ".join(text.lower().split())
            n, now = len(self.pages), getattr(self, "at", self.current())
            for i in range(0 if self.looked != text else 1, n + 1):
                p = (now - i if back else now + i) % n
                if p < len(pages) and text_ in pages[p]:
                    self.at, self.looked = p, text
                    self.list.scroll_to(p, Gtk.ListScrollFlags.NONE, None)
                    return self.win.say(f"Page {p + 1}")
            self.win.say("Nothing found")
        work(self.read, look)

    looked = words = None

    def read(self):
        if self.words is None:
            r = subprocess.run(["pdftotext", *(["-upw", self.password] if self.password else []), str(self.path), "-"], capture_output=True, timeout=120)
            return [" ".join(p.lower().split()) for p in r.stdout.decode("utf-8", "replace").split("\f")]
        return self.words

    def current(self):
        a = self.scroll.get_vadjustment()
        return int(a.get_value() / max(1, a.get_upper()) * len(self.pages))

    def copy(self):
        work(lambda: subprocess.run(["pdftotext", *(["-upw", self.password] if self.password else []), str(self.path), "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace"),
             lambda t: (self.win.get_clipboard().set(t), self.win.say("Text copied")) if t.strip() else self.win.say("This PDF holds pictures of text, so there is nothing to copy."))

    def key(self, name, ctrl):
        if name in ("plus", "equal", "minus", "0"):
            self.set_zoom({"minus": self.zoom / 1.2, "0": 1}.get(name, self.zoom * 1.2))
            return True

    def close(self):
        self.closed = True


# ── sheets ───────────────────────────────────────────────────────────────────
class Grid(Gtk.Widget):
    """Draws only the cells on screen, so a sheet of any size scrolls smoothly."""
    HEAD, SIDE, ROW = 28, 56, 27

    def __init__(self, view):
        super().__init__(focusable=True, hexpand=True, vexpand=True, overflow=Gtk.Overflow.HIDDEN, css_classes=["grid"])
        self.view, self.at, self.end = view, (0, 0), (0, 0)
        self.h, self.v = Gtk.Adjustment(), Gtk.Adjustment()
        for a in (self.h, self.v):
            a.connect("value-changed", lambda *_: self.queue_draw())
        g = Gtk.GestureClick()
        g.connect("pressed", self.press)
        self.add_controller(g)
        d = Gtk.GestureDrag()
        d.connect("drag-update", lambda d, x, y: self.drag(d.get_start_point()[1] + x, d.get_start_point()[2] + y))
        self.add_controller(d)
        s = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        s.connect("scroll", self.wheel)
        self.add_controller(s)
        k = Gtk.EventControllerKey()
        k.connect("key-pressed", self.pressed)
        self.add_controller(k)

    def load(self, sheet, spare):
        self.sheet = sheet
        self.nr, self.nc = max(len(sheet.rows) + spare, 1), max(sheet.cols + min(spare, 3), 1)
        font = self.create_pango_layout("0")
        em = font.get_pixel_size()[0] or 8
        self.x = [0]
        for c in range(self.nc):
            w = sheet.widths.get(c) or 0
            if not w:                               # no width in the file: fit what the first rows hold
                w = max([len(row[c].split("\n")[0]) for row in sheet.rows[:200] if c < len(row)] + [5]) + 1
            self.x.append(self.x[-1] + int(max(44, min(w * em + 16, 420))))
        self.at = self.end = (0, 0)
        self.h.set_value(0), self.v.set_value(0)
        self.fit(self.get_width(), self.get_height())
        self.queue_draw()

    def fit(self, w, h):
        w, h = max(1, w - self.SIDE), max(1, h - self.HEAD)
        self.h.configure(self.h.get_value(), 0, self.x[-1] + 40, 40, w * .9, min(w, self.x[-1] + 40))
        self.v.configure(self.v.get_value(), 0, self.nr * self.ROW + 30, self.ROW, h * .9, min(h, self.nr * self.ROW + 30))

    def do_size_allocate(self, w, h, _b):
        self.fit(w, h)

    def do_measure(self, orientation, _for):
        return 120, 400, -1, -1

    def col_at(self, x):
        lo, hi = 0, self.nc
        while lo < hi:
            m = (lo + hi) // 2
            lo, hi = (m + 1, hi) if self.x[m + 1] <= x else (lo, m)
        return min(lo, self.nc - 1)

    def cell(self, x, y):
        return (max(0, min(int((y - self.HEAD + self.v.get_value()) // self.ROW), self.nr - 1)), self.col_at(max(0, x - self.SIDE + self.h.get_value())))

    def press(self, g, _n, x, y):
        self.grab_focus()
        shift = bool(g.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK)
        self.select(self.cell(x, y), shift)

    def drag(self, x, y):
        self.select(self.cell(x, y), True)

    def select(self, rc, extend=False):
        self.view.commit()
        self.end = rc
        if not extend:
            self.at = rc
        r, c = rc
        a, w = self.h, self.get_width() - self.SIDE
        if self.x[c] < a.get_value():
            a.set_value(self.x[c])
        elif self.x[c + 1] > a.get_value() + w:
            a.set_value(self.x[c + 1] - w)
        a, h = self.v, self.get_height() - self.HEAD
        if r * self.ROW < a.get_value():
            a.set_value(r * self.ROW)
        elif (r + 1) * self.ROW > a.get_value() + h:
            a.set_value((r + 1) * self.ROW - h)
        self.view.moved()
        self.queue_draw()

    def wheel(self, c, dx, dy):
        k = 1 if c.get_unit() == Gdk.ScrollUnit.SURFACE else 60
        if c.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK:
            dx, dy = dy, dx
        self.h.set_value(self.h.get_value() + dx * k), self.v.set_value(self.v.get_value() + dy * k)
        return True

    def pressed(self, _c, val, _code, state):
        name, (r, c) = Gdk.keyval_name(val), self.end
        ctrl, page = bool(state & Gdk.ModifierType.CONTROL_MASK), max(1, int(self.v.get_page_size() // self.ROW) - 1)
        to = {"Left": (r, 0 if ctrl else c - 1), "Right": (r, self.nc - 1 if ctrl else c + 1), "Up": (0 if ctrl else r - 1, c), "Down": (self.nr - 1 if ctrl else r + 1, c), "Page_Up": (r - page, c), "Page_Down": (r + page, c),
              "Home": (0 if ctrl else r, 0), "End": (self.nr - 1 if ctrl else r, self.nc - 1), "Tab": (r, c + 1), "ISO_Left_Tab": (r, c - 1), "Return": (r + 1, c), "KP_Enter": (r + 1, c)}.get(name)
        if to:
            self.select((max(0, min(to[0], self.nr - 1)), max(0, min(to[1], self.nc - 1))), bool(state & Gdk.ModifierType.SHIFT_MASK) and name not in ("Tab", "ISO_Left_Tab", "Return"))
            return True
        if self.view.table and not ctrl and not state & Gdk.ModifierType.ALT_MASK:
            ch = chr(Gdk.keyval_to_unicode(val) or 0)
            if name in ("Delete", "BackSpace"):
                self.view.clear()
                return True
            if name == "F2" or ch.isprintable() and ch != "\0":
                self.view.type("" if name == "F2" else ch)
                return True
        return False

    def box(self):
        (a, b), (c, d) = self.at, self.end
        return min(a, c), min(b, d), max(a, c), max(b, d)

    def do_snapshot(self, snap):
        W, H = self.get_width(), self.get_height()
        fg = self.get_color()
        tint = lambda a, base=fg: Gdk.RGBA(red=base.red, green=base.green, blue=base.blue, alpha=a)
        acc = Gdk.RGBA()
        acc.parse(self.view.win.app.accent)
        rect = lambda x, y, w, h: Graphene.Rect().init(x, y, w, h)
        ox, oy = int(self.h.get_value()), int(self.v.get_value())
        r0, c0 = oy // self.ROW, self.col_at(ox)
        layout = self.create_pango_layout("")
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_single_paragraph_mode(True)
        r1, c1, r2, c2 = self.box()

        def text(s, x, y, w, colour, right=False, mid=False):
            layout.set_text(s[:400], -1)
            layout.set_width(max(1, int(w)) * Pango.SCALE)
            layout.set_alignment(Pango.Alignment.RIGHT if right else Pango.Alignment.CENTER if mid else Pango.Alignment.LEFT)
            snap.save()
            snap.translate(Graphene.Point().init(x, y + (self.ROW - layout.get_pixel_size()[1]) / 2))
            snap.append_layout(layout, colour)
            snap.restore()
        snap.push_clip(rect(self.SIDE, self.HEAD, max(0, W - self.SIDE), max(0, H - self.HEAD)))
        r, y = r0, self.HEAD + r0 * self.ROW - oy
        rows, line = self.sheet.rows, tint(.09)
        right = self.SIDE + self.x[-1] - ox
        while y < H and r < self.nr:
            row = rows[r] if r < len(rows) else ()
            c, x = c0, self.SIDE + self.x[c0] - ox
            while x < W and c < self.nc:
                w = self.x[c + 1] - self.x[c]
                if r1 <= r <= r2 and c1 <= c <= c2:
                    snap.append_color(tint(.20, acc), rect(x, y, w, self.ROW))
                s = row[c] if c < len(row) else ""
                if s:
                    text(s, x + 8, y, w - 16, fg, (r, c) in self.sheet.numbers)
                x += w
                c += 1
            snap.append_color(line, rect(self.SIDE, y + self.ROW - 1, min(W, right) - self.SIDE, 1))
            r, y = r + 1, y + self.ROW
        c = c0
        while c < self.nc and self.SIDE + self.x[c + 1] - ox < W + 1:
            snap.append_color(line, rect(self.SIDE + self.x[c + 1] - ox - 1, self.HEAD, 1, max(0, min(H, y) - self.HEAD)))
            c += 1
        r, c = self.end
        x, yy, w = self.SIDE + self.x[c] - ox, self.HEAD + r * self.ROW - oy, self.x[c + 1] - self.x[c]
        for q in ((x - 1, yy - 1, w + 1, 2), (x - 1, yy + self.ROW - 2, w + 1, 2), (x - 1, yy - 1, 2, self.ROW + 1), (x + w - 2, yy - 1, 2, self.ROW + 1)):
            snap.append_color(acc, rect(*q))
        snap.pop()
        # the letters above and the numbers at the side stay in place
        dim = tint(.6)
        snap.push_clip(rect(self.SIDE, 0, max(0, W - self.SIDE), self.HEAD))
        c, x = c0, self.SIDE + self.x[c0] - ox
        while x < W and c < self.nc:
            w = self.x[c + 1] - self.x[c]
            if c1 <= c <= c2:
                snap.append_color(tint(.16, acc), rect(x, 0, w, self.HEAD))
            text(kit.letters(c), x, 0, w, fg if c1 <= c <= c2 else dim, mid=True)
            x, c = x + w, c + 1
        snap.pop()
        snap.push_clip(rect(0, self.HEAD, self.SIDE, max(0, H - self.HEAD)))
        r, y = r0, self.HEAD + r0 * self.ROW - oy
        while y < H and r < self.nr:
            if r1 <= r <= r2:
                snap.append_color(tint(.16, acc), rect(0, y, self.SIDE, self.ROW))
            text(str(r + 1), 4, y, self.SIDE - 8, fg if r1 <= r <= r2 else dim, mid=True)
            r, y = r + 1, y + self.ROW
        snap.pop()
        snap.append_color(tint(.14), rect(0, self.HEAD - 1, W, 1))
        snap.append_color(tint(.14), rect(self.SIDE - 1, 0, 1, H))


class SheetView(View):
    def __init__(self, win, path, data):
        super().__init__(win, path)
        self.book = data if hasattr(data, "edits") else None
        self.table = data if (self.book and not data.why or isinstance(data, kit.Table)) and os.access(path, os.W_OK) and not win.inside else None
        self.sheets = [data.sheet] if isinstance(data, kit.Table) else data.sheets if self.book else data
        self.undo, self.loading = [], False
        self.stamp = os.stat(path).st_mtime_ns
        self.grid = Grid(self)
        self.name = Gtk.Label(css_classes=["cellname"], xalign=.5)
        self.entry = Gtk.Entry(hexpand=True, editable=bool(self.table), css_classes=["flat"], placeholder_text="Click a cell, type, press Enter" if self.table else "")
        self.entry.connect("activate", lambda *_: self.commit() is not False and (self.grid.grab_focus(), self.grid.select((min(self.grid.end[0] + 1, self.grid.nr - 1), self.grid.end[1]))))
        k = Gtk.EventControllerKey()
        k.connect("key-pressed", lambda _c, v, *_: v == Gdk.KEY_Escape and (self.moved(), self.grid.grab_focus(), True)[-1])
        self.entry.add_controller(k)
        bar = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=4, margin_bottom=6)
        bar.append(self.name), bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)), bar.append(self.entry)
        g = Gtk.Grid()
        g.attach(self.grid, 0, 0, 1, 1)
        g.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.grid.v), 1, 0, 1, 1)
        g.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.grid.h), 0, 1, 1, 1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(bar), box.append(g)
        if len(self.sheets) > 1:
            tabs = Gtk.Box(spacing=4, margin_start=10, margin_end=10, margin_top=6, margin_bottom=8)
            first = None
            for i, s in enumerate(self.sheets):
                b = Gtk.ToggleButton(label=s.name, css_classes=["flat"], group=first)
                first = first or b
                b.connect("toggled", lambda b, i=i: b.get_active() and self.show(i))
                tabs.append(b)
            first.set_active(True)
            box.append(Gtk.ScrolledWindow(child=tabs, vscrollbar_policy=Gtk.PolicyType.NEVER))
        self.widget = box
        if self.table:
            self.save_button = button("document-save-symbolic", "Save (Ctrl+S)", self.save, "Save", ["suggested-action"])
            self.save_button.set_sensitive(False)
            self.tools = [self.save_button]
        self.show(0)

    def show(self, i):
        self.sheet = self.sheets[i]
        self.grid.load(self.sheet, 30 if self.table else 0)
        self.note = f"{len(self.sheet.rows):,} rows, {self.sheet.cols} columns" + (", the rest isn't shown" if self.sheet.cut else "")
        self.win.named(self.path, self.note)
        self.moved()

    def typed(self, r, c):
        """What the line above the cells shows for changing: the formula or the plain number, not the formatted one."""
        return self.book.input(self.sheet, (r, c)) if self.book and self.table else self.value(r, c)

    def value(self, r, c):
        rows = self.sheet.rows
        return rows[r][c] if r < len(rows) and c < len(rows[r]) else ""

    def moved(self):
        r, c = self.grid.end
        self.name.set_label(f"{kit.letters(c)}{r + 1}")
        fx = self.sheet.formulas.get((r, c))
        self.loading = True
        self.entry.set_text(f"{self.value(r, c)}      {fx}" if fx and not self.table else self.typed(r, c).replace("\n", "⏎"))
        self.loading = False

    def type(self, ch):
        self.entry.grab_focus()
        if ch:
            self.entry.set_text(ch)
        self.entry.set_position(-1)

    def clear(self):
        r1, c1, r2, c2 = self.grid.box()
        self.change([(r, c, "") for r in range(r1, min(r2 + 1, len(self.sheet.rows))) for c in range(c1, c2 + 1) if self.value(r, c) or self.typed(r, c)])
        self.moved()

    def commit(self):
        if not self.table or self.loading:
            return
        r, c = self.grid.end
        new = self.entry.get_text().replace("⏎", "\n")
        if new != self.typed(r, c):
            return self.change([(r, c, new)])

    def change(self, cells, keep=True):
        if not cells:
            return
        if self.book:
            if why := next(filter(None, (self.book.refuses(self.sheet, (r, c), v) for r, c, v in cells)), ""):
                self.win.say(why)                                   # what was typed stays there to be corrected
                return False
            self.undo.append(self.book.change(self.sheet, [((r, c), v) for r, c, v in cells]))
        else:
            if keep:
                self.undo.append([(r, c, self.value(r, c)) for r, c, _ in cells])
            for r, c, v in cells:
                if v or r < len(self.sheet.rows) and c < len(self.sheet.rows[r]):
                    self.sheet.put(r, c, v)
                (self.sheet.numbers.add if re.fullmatch(r"\s*[-+]?[\d,]*\.?\d+%?\s*", v) else self.sheet.numbers.discard)((r, c))
        self.dirty = True
        self.save_button.set_sensitive(True)
        self.grid.queue_draw()

    def save(self, then=None):
        self.commit()

        def go():
            try:
                enc = self.book.save() if self.book else kit.save_text(self.path, self.table.text(), self.table.encoding)
            except (OSError, kit.Problem) as e:
                self.win.say(words(e))
                return
            self.table.encoding, self.dirty, self.stamp = enc, False, os.stat(self.path).st_mtime_ns
            self.save_button.set_sensitive(False)
            self.win.say("Saved. Some results update when the file is opened in Excel or LibreOffice." if self.book and self.book.old else "Saved")
            if then:
                then()
        self.win.unless_changed(self, go)

    def key(self, name, ctrl):
        if not ctrl:
            return False
        if name == "c" and not self.entry.get_focus_child():
            r1, c1, r2, c2 = self.grid.box()
            self.win.get_clipboard().set("\n".join("\t".join(self.value(r, c).replace("\n", " ") for c in range(c1, c2 + 1)) for r in range(r1, r2 + 1)))
            return True
        if self.table and name == "z" and self.undo and not self.entry.get_focus_child():
            if self.book:
                self.book.undo(self.undo.pop())
                self.dirty = True
                self.save_button.set_sensitive(True)
                self.grid.queue_draw()
            else:
                self.change(self.undo.pop(), False)
            self.moved()
            return True
        if self.table and name == "s":
            self.save()
            return True

    def find(self, text, back=False):
        text, (r, c), rows = text.lower(), self.grid.end, self.sheet.rows
        n = len(rows)
        for i in range(n + 1):
            q = (r - i if back else r + i) % n if n else 0
            row = rows[q] if n else []
            order = range(len(row) - 1, -1, -1) if back else range(len(row))
            for k in order:
                if text in row[k].lower() and not (i == 0 and (k >= c if back else k <= c)) and not (i == n and (k < c if back else k > c)):
                    self.grid.select((q, k))
                    return True
        return False


# ── documents, slides and text ───────────────────────────────────────────────
class TextFind:
    def find(self, text, back=False):
        b = self.text.get_buffer()
        ok, a, z = b.get_selection_bounds() if b.get_has_selection() else (False, None, None)
        at = (a if back else z) if ok else b.get_iter_at_mark(b.get_insert())
        flags = Gtk.TextSearchFlags.CASE_INSENSITIVE | Gtk.TextSearchFlags.TEXT_ONLY
        go = lambda i: i.backward_search(text, flags, None) if back else i.forward_search(text, flags, None)
        hit = go(at) or go(b.get_end_iter() if back else b.get_start_iter())
        if not hit:
            return False
        m = hit[-2:]
        b.select_range(m[0], m[1])
        self.text.scroll_to_iter(m[0], .1, True, .5, .4)
        return True


class Doc(TextFind, View):
    def __init__(self, win, path, blocks):
        super().__init__(win, path)
        self.text = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR, pixels_below_lines=9, pixels_inside_wrap=4)
        b = self.text.get_buffer()
        T = lambda name, **kw: b.create_tag(name, **kw)
        for i, k in enumerate((1.9, 1.5, 1.25, 1.12, 1.05, 1.0), 1):
            T(f"h{i}", weight=800 if i < 3 else 700, scale=k, pixels_above_lines=18 if i > 1 else 6)
        T("b", weight=700), T("i", style=Pango.Style.ITALIC), T("u", underline=Pango.Underline.SINGLE), T("s", strikethrough=True)
        T("link", foreground=win.app.accent, underline=Pango.Underline.SINGLE), T("slide", foreground=win.app.accent, weight=700, pixels_above_lines=26)
        for d in range(9):
            T(f"item{d}", left_margin=26 + 26 * d, indent=-20)
        add = lambda s, *tags: b.insert_with_tags_by_name(b.get_end_iter(), s, *[t for t in tags if t])
        slides = sum(x[0] == "slide" for x in blocks)
        for i, x in enumerate(blocks[1:], 1):       # the first words on a slide are nearly always its title
            if blocks[i - 1][0] == "slide" and x[0] == "para" and x[1]:
                blocks[i] = ("heading", 3, x[1])
        for x in blocks:
            if x[0] == "slide":
                add(f"SLIDE {x[1]}\n", "slide")
            elif x[0] in ("heading", "para", "item"):
                base = f"h{max(1, min(x[1], 6))}" if x[0] == "heading" else f"item{min(x[1], 8)}" if x[0] == "item" else None
                if x[0] == "item":
                    add(x[2] + "  ", base)
                for s, style in x[-1]:
                    add(s, base, *sorted(style))
                add("\n")
            else:
                child = self.table(x[1]) if x[0] == "table" else self.picture(x[1])
                if child:
                    self.text.add_child_at_anchor(child, b.create_child_anchor(b.get_end_iter()))
                    add("\n")
        b.place_cursor(b.get_start_iter())
        paper = Gtk.Box(css_classes=["paper"], margin_top=10, margin_bottom=26, margin_start=12, margin_end=12)
        self.text.set_hexpand(True)
        paper.append(self.text)
        self.widget = scroller(Adw.Clamp(maximum_size=880, child=paper), hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.note = f"{slides} slides, text and pictures only" if slides else "Reading view"
        self.tools = []

    def table(self, rows):
        g = Gtk.Grid(margin_top=6, margin_bottom=10)
        cols = max(map(len, rows), default=1)
        longest = [max([len(x) for row in rows[:300] if c < len(row) for x in row[c].split("\n")] + [3]) for c in range(min(cols, 40))]
        room = 88 - 3 * len(longest)                # share the page between the columns by what they hold
        k = min(1, room / max(1, sum(longest)))
        for r, row in enumerate(rows[:300]):
            for c, s in enumerate(row[:40]):
                n = max(4, int(longest[c] * k)) + 1
                g.attach(Gtk.Label(label=s, xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, width_chars=n, max_width_chars=n, selectable=True, css_classes=["tablecell"]), c, r, 1, 1)
        if len(rows) > 300:
            g.attach(Gtk.Label(label=f"… and {len(rows) - 300} more rows", xalign=0, css_classes=["dim-label", "tablecell"]), 0, 300, max(map(len, rows[:300])), 1)
        return g

    def picture(self, data):
        try:
            t = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data or b""))
        except GLib.Error:                          # a drawing format from Windows
            return Gtk.Label(label="[a picture that can't be shown here]", css_classes=["dim-label"])
        k = min(1, 720 / t.get_width(), 620 / t.get_height())
        p = Gtk.Picture(paintable=t, can_shrink=True)
        p.set_size_request(int(t.get_width() * k), int(t.get_height() * k))
        return p


class Editor(TextFind, View):
    def __init__(self, win, path, data):
        super().__init__(win, path)
        self.data, self.stamp = data, os.stat(path).st_mtime_ns
        locked = data.locked or ("Opened from inside an archive. Extract it to make changes." if win.inside else "")
        self.text = Gtk.TextView(editable=not locked, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=14, bottom_margin=40, left_margin=20, right_margin=20, css_classes=["code"])
        b = self.text.get_buffer()
        b.set_enable_undo(False)
        b.set_text(data.text)
        b.set_enable_undo(True)
        b.place_cursor(b.get_start_iter())
        b.set_modified(False)
        b.connect("modified-changed", self.changed)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if locked:
            box.append(Adw.Banner(title=locked, revealed=True))
        box.append(scroller(self.text))
        self.widget = box
        n = b.get_line_count()
        self.note = f"{n:,} line" + "s" * (n != 1)
        self.save_button = button("document-save-symbolic", "Save (Ctrl+S)", self.save, "Save", ["suggested-action"])
        self.save_button.set_sensitive(False)
        self.tools = [] if locked else [self.save_button]
        self.locked = bool(locked)

    def changed(self, b):
        self.dirty = b.get_modified()
        self.save_button.set_sensitive(self.dirty)

    def save(self, then=None):
        if self.locked:
            return

        def go():
            b = self.text.get_buffer()
            try:
                self.data.encoding = kit.save_text(self.path, b.get_text(b.get_start_iter(), b.get_end_iter(), True), self.data.encoding, self.data.newline)
            except OSError as e:
                self.win.say(words(e))
                return
            self.stamp = os.stat(self.path).st_mtime_ns
            b.set_modified(False)
            self.win.say("Saved")
            if then:
                then()
        self.win.unless_changed(self, go)

    def key(self, name, ctrl):
        if ctrl and name == "s":
            self.save()
            return True


class Media(View):
    def __init__(self, win, path, _):
        super().__init__(win, path)
        self.video = Gtk.Video(autoplay=True, hexpand=True, vexpand=True)
        self.video.set_file(Gio.File.new_for_path(str(path)))
        s = self.video.get_media_stream()
        if s:
            s.connect("notify::error", lambda s, *_: s.get_error() and win.message("video-x-generic-symbolic", "This can't be played here", "Try another player.", path))
        self.widget = self.video

    def key(self, name, ctrl):
        s = self.video.get_media_stream()
        if name == "space" and s:
            s.set_playing(not s.get_playing())
            return True

    def close(self):
        self.video.set_file(None)


# ── the window ───────────────────────────────────────────────────────────────
def load(path, kind, password):
    if kind == "archive":
        return kit.list_archive(path)
    if kind == "picture":
        return Picture.load(path)
    if kind == "pdf":
        return Pdf.load(path, password)
    if kind == "sheet":
        if kit.ext(path) in ("xlsx", "xlsm"):
            import sheetbook                                        # only when a workbook is opened: other files start faster
            return sheetbook.Book(path)
        return kit.Table(path) if kit.ext(path) in ("csv", "tsv", "tab") else kit.read_sheets(path)
    if kind in ("doc", "slides"):
        return kit.read_doc(path)
    return kit.Text(path) if kind == "text" else None


VIEWS = {"archive": Archive, "picture": Picture, "pdf": Pdf, "sheet": SheetView, "doc": Doc, "slides": Doc, "text": Editor, "media": Media}


class Window(Adw.ApplicationWindow):
    def __init__(self, app, path=None, inside=""):
        super().__init__(application=app, default_width=1080, default_height=720, title="MKOS Opener", icon_name="mkos-open")
        self.app, self.path, self.inside, self.view, self.sure = app, None, inside, None, False
        self.title = Adw.WindowTitle(title="MKOS Opener")
        self.bar = Adw.HeaderBar(title_widget=self.title)
        self.bar.pack_start(button("document-open-symbolic", "Open a file (Ctrl+O)", self.ask_open))
        self.more = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More", visible=False)
        self.bar.pack_end(self.more)
        self.spin = Adw.Spinner(visible=False)
        self.bar.pack_end(self.spin)
        self.tools = Gtk.Box(spacing=6)
        self.bar.pack_end(self.tools)
        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text="Find")
        self.searchbar = Gtk.SearchBar(child=Adw.Clamp(maximum_size=460, child=self.search), show_close_button=True)
        self.searchbar.connect_entry(self.search)
        self.search.connect("activate", lambda *_: self.look())
        self.search.connect("next-match", lambda *_: self.look())
        self.search.connect("previous-match", lambda *_: self.look(True))
        self.body = Adw.Bin()
        self.toasts = Adw.ToastOverlay(child=self.body)
        tv = Adw.ToolbarView(content=self.toasts)
        tv.add_top_bar(self.bar), tv.add_top_bar(self.searchbar)
        self.set_content(tv)
        k = Gtk.EventControllerKey()
        k.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        k.connect("key-pressed", self.key)
        self.add_controller(k)
        d = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        d.connect("drop", self.dropped)
        self.add_controller(d)
        self.connect("close-request", self.closing)
        for name, do in (("with", self.open_with), ("folder", self.show_folder), ("zip", lambda: self.zip([self.path])), ("office", self.office)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, do=do: do())
            self.add_action(a)
        self.open(path) if path else self.home()

    # what is shown
    def named(self, path, note=""):
        self.path = Path(path)
        self.title.set_title(shown(self.path.name))
        self.title.set_subtitle(f"{note}  ·  inside {shown(self.inside)}" if self.inside else note)
        self.set_title(shown(self.path.name))

    def put(self, view):
        if self.view:
            self.view.close()
        self.view = view
        while w := self.tools.get_first_child():
            self.tools.remove(w)
        for t in view.tools if view else ():
            self.tools.append(t)
        self.searchbar.set_search_mode(False)

    def open(self, path, password=None):
        path = Path(os.path.abspath(path))
        self.named(path)
        self.busy(True)
        if path.is_dir():
            Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(None, None, None)
            self.busy(False)
            return self.home()
        if not path.exists():
            self.busy(False)
            return self.message("dialog-question-symbolic", "This file is no longer there", shown(path))
        kind = kit.kind(path)
        m = Gio.Menu()
        if kind in ("doc", "slides", "sheet", "old") and shutil.which("soffice"):
            m.append("Edit in LibreOffice", "win.office")
        m.append("Open with another app…", "win.with")
        if not self.inside:
            m.append("Show in its folder", "win.folder")
            if kind != "archive":
                m.append("Make a zip of it…", "win.zip")
        self.more.set_menu_model(m)
        self.more.set_visible(True)
        if kind in ("old", "other"):
            self.busy(False)
            office = kind == "old"
            return self.message("x-office-document-symbolic" if office else "dialog-question-symbolic", "An older Office file" if office else "Not a file this app knows", "Newer .docx, .xlsx and .pptx files open here. This older kind needs LibreOffice." if office else "Another app may be able to open it.", path)

        def fail(e):
            self.busy(False)
            if isinstance(e, kit.NeedPassword):
                self.ask_password("That password didn't fit" if e.wrong else "This file has a password", lambda pw: self.open(path, pw), self.home)
            else:
                self.message("dialog-warning-symbolic", "Can't show this file", words(e), path)

        def done(data):
            self.busy(False)
            if self.path != path:
                return
            try:
                v = VIEWS[kind](self, path, data)
            except Exception as e:                  # one odd file must not leave an empty window
                return fail(e)
            self.put(v)
            self.body.set_child(v.widget)
            self.named(v.path, v.note)
            (getattr(v, "grid", None) or getattr(v, "text", None) or v.widget).grab_focus()
            if not self.inside:
                Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(str(path)).get_uri())
        self.put(None)
        self.body.set_child(None)
        GLib.timeout_add(350, lambda: self.path == path and not self.body.get_child() and self.spin.get_visible() and self.body.set_child(Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, width_request=56, height_request=56)) or False)
        work(lambda: load(path, kind, password), done, fail)

    def message(self, icon, title, text, path=None):
        self.put(None)
        p = Adw.StatusPage(icon_name=icon, title=title, description=GLib.markup_escape_text(text))
        if path:
            row = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
            if kit.kind(path) in ("old", "doc", "sheet", "slides") and shutil.which("soffice"):
                row.append(button(label="Open in LibreOffice", do=self.office, css=["pill", "suggested-action"]))
            row.append(button(label="Open with another app…", do=self.open_with, css=["pill"]))
            p.set_child(row)
        self.body.set_child(p)

    def home(self):
        self.put(None)
        self.path = None
        self.more.set_visible(False)
        self.title.set_title("MKOS Opener"), self.title.set_subtitle("")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22, valign=Gtk.Align.CENTER, margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
        drop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["drop"])
        drop.append(Gtk.Image(icon_name="mkos-open", pixel_size=72))
        drop.append(Gtk.Label(label="Open anything", css_classes=["title-1"]))
        drop.append(Gtk.Label(label="Zip, pictures, PDF, Excel, Word, slides, text, music and video.\nDrop a file here, or choose one.", justify=Gtk.Justification.CENTER, css_classes=["dim-label"]))
        row = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, margin_top=8)
        row.append(button(label="Open a file", do=self.ask_open, css=["pill", "suggested-action"]))
        row.append(button(label="Make a zip", do=self.ask_zip, css=["pill"]))
        drop.append(row)
        box.append(drop)
        recent = [i for i in Gtk.RecentManager.get_default().get_items() if i.is_local() and i.exists() and kind_by_name(i.get_uri_display() or "") not in ("other", "old") and i.has_application("mkos-open")]
        recent = sorted(recent, key=lambda i: -i.get_modified().to_unix())[:5]
        if recent:
            group = Adw.PreferencesGroup(title="Recent")
            for i in recent:
                p = Path(Gio.File.new_for_uri(i.get_uri()).get_path())
                r = Adw.ActionRow(title=GLib.markup_escape_text(shown(p.name)), subtitle=GLib.markup_escape_text(shown(str(p.parent).replace(str(Path.home()), "~", 1))), activatable=True)
                r.add_prefix(Gtk.Image(icon_name=ICONS[kind_by_name(p.name)], pixel_size=24))
                r.connect("activated", lambda _r, p=p: self.open(p))
                group.add(r)
            box.append(group)
        self.body.set_child(scroller(Adw.Clamp(maximum_size=620, child=box)))

    # small talk
    def busy(self, on):
        self.spin.set_visible(on)

    def say(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def done(self, text, path):
        t = Adw.Toast(title=GLib.markup_escape_text(text), button_label="Show", timeout=8)
        t.connect("button-clicked", lambda *_: self.show_folder(path))
        self.toasts.add_toast(t)

    def ask(self, title, text, answers, then):
        d = Adw.AlertDialog(heading=title, body=text)
        for key, label, look in answers:
            d.add_response(key, label)
            d.set_response_appearance(key, look)
        d.set_close_response("no")
        d.connect("response", lambda _d, r: then(r))
        d.present(self)
        return d

    def ask_password(self, title, then, stopped=lambda: None):
        e = Gtk.PasswordEntry(show_peek_icon=True, activates_default=True)
        S = Adw.ResponseAppearance
        d = self.ask(title, "Type the password to open it.", [("no", "Cancel", S.DEFAULT), ("ok", "Open", S.SUGGESTED)], lambda r: then(e.get_text()) if r == "ok" and e.get_text() else stopped())
        d.set_extra_child(e)
        d.set_default_response("ok")
        e.grab_focus()

    def unless_changed(self, view, go):
        """Save, but ask first when another program has changed the file meanwhile."""
        try:
            same = os.stat(view.path).st_mtime_ns == view.stamp
        except FileNotFoundError:
            same = True
        if same:
            return go()
        S = Adw.ResponseAppearance
        self.ask("The file was changed by another app", "Saving now replaces those changes with yours.", [("no", "Cancel", S.DEFAULT), ("yes", "Replace", S.DESTRUCTIVE)], lambda r: r == "yes" and go())

    # files in and out
    def picked(self, fn, then):
        def cb(d, res):
            try:
                f = getattr(d, fn + "_finish")(res)
            except GLib.Error:
                return                              # cancelled
            then([Path(x.get_path()) for x in f] if fn == "open_multiple" else Path(f.get_path()))
        return cb

    def start(self):
        d = self.path.parent if self.path and not self.inside else None
        return Gio.File.new_for_path(str(d)) if d else None

    def ask_open(self):
        Gtk.FileDialog(title="Open a file", initial_folder=self.start()).open(self, None, self.picked("open", lambda p: self.open(p) if not self.view else self.app.show(p)))

    def ask_save(self, name, then):
        Gtk.FileDialog(title="Save", initial_name=shown(name), initial_folder=self.start()).save(self, None, self.picked("save", then))

    def ask_zip(self):
        Gtk.FileDialog(title="Choose the files for the zip").open_multiple(self, None, self.picked("open_multiple", self.zip))

    def zip(self, paths):
        paths = [Path(p) for p in paths]
        out = paths[0].parent / ((paths[0].stem if len(paths) == 1 else paths[0].parent.name or "Files") + ".zip")
        if not os.access(out.parent, os.W_OK):
            out = Path.home() / out.name

        def go(dst):
            self.busy(True)
            work(lambda: kit.make_zip(paths, dst if dst.suffix.lower() == ".zip" else dst.with_name(dst.name + ".zip")), lambda p: (self.busy(False), self.done(f"Made {shown(p.name)}", p)), lambda e: (self.busy(False), self.say(words(e))))
        go(out)

    def dropped(self, _t, files, _x, _y):
        paths = [Path(f.get_path()) for f in files.get_files() if f.get_path()]
        if len(paths) == 1 and paths[0].is_file():
            self.open(paths[0]) if not self.view else self.app.show(paths[0])
        elif paths:
            S = Adw.ResponseAppearance
            self.ask("Make a zip?", f"Put {'this folder' if len(paths) == 1 else f'these {len(paths)} items'} into one zip file.", [("no", "Cancel", S.DEFAULT), ("yes", "Make a zip", S.SUGGESTED)], lambda r: r == "yes" and self.zip(paths))
        return True

    def show_folder(self, path=None):
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(path or self.path))).open_containing_folder(self, None, None)

    def open_with(self):
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(self.path)), always_ask=True).launch(self, None, None)

    def office(self):
        subprocess.Popen(["soffice", str(self.path)], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # keys
    def look(self, back=False):
        t = self.search.get_text()
        if t and self.view and self.view.find(t, back) is False:
            self.say("Nothing found")

    def key(self, _c, val, _code, state):
        name, ctrl = Gdk.keyval_name(val), bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and name == "o":
            self.ask_open()
        elif ctrl and name in ("w", "q"):
            self.close()
        elif ctrl and name == "f" and self.view and type(self.view).find is not View.find:
            self.searchbar.set_search_mode(True)
            self.search.grab_focus()
        elif self.view and not self.searchbar.get_search_mode() or self.view and ctrl:
            typing = isinstance(self.get_focus(), Gtk.Text) or isinstance(self.view, Editor)
            return bool(self.view.key(name, ctrl)) if ctrl or not typing else False
        else:
            return False
        return True

    def closing(self, *_):
        if self.view and hasattr(self.view, "commit"):
            self.view.commit()
        if not self.sure and self.view and self.view.dirty:
            S = Adw.ResponseAppearance

            def then(r):
                if r == "drop":
                    self.sure = True
                    self.close()
                elif r == "save":
                    self.view.save(self.close)
            self.ask("Save your changes?", shown(self.path.name), [("no", "Cancel", S.DEFAULT), ("drop", "Don't save", S.DESTRUCTIVE), ("save", "Save", S.SUGGESTED)], then).set_default_response("save")
            return True
        if self.view:
            self.view.close()
        return False


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.accent, self.folder, self.css, self.rest = accent(), None, Gtk.CssProvider(), 0
        self.pid = Path(GLib.get_user_runtime_dir()) / "mkos-open.pid"

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name("MKOS Opener")
        GLib.set_prgname("mkos-open")
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self.css.load_from_string(CSS % {"accent": self.accent})
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.pid.write_text(str(os.getpid()))
        self.connect("window-added", self.busy_again)
        self.connect("window-removed", self.at_rest)
        # apps started from here choose their own graphics card
        GLib.timeout_add(2500, lambda: [os.environ.pop(k, None) for k in ("GSK_RENDERER", "__EGL_VENDOR_LIBRARY_FILENAMES")] and False)

    def at_rest(self, *_):
        """No window left: tidy up, and stay ready for five minutes so the next file opens at once."""
        if self.get_windows() or self.rest:
            return
        self.tidy()
        self.hold()

        def leave():
            self.rest = 0
            self.release()
            return False
        self.rest = GLib.timeout_add_seconds(300, leave)

    def busy_again(self, *_):
        if self.rest:
            GLib.source_remove(self.rest)
            self.rest = 0
            self.release()
        if self.accent != (now := accent()):
            self.accent = now
            self.css.load_from_string(CSS % {"accent": now})

    def temp(self):
        """Files looked at inside archives live here until the app closes."""
        self.folder = self.folder or tempfile.mkdtemp(prefix="mkos-open.")
        return self.folder

    def show(self, path, inside=""):
        w = self.get_active_window()
        if path and not inside and w and not w.view and not w.path:
            w.open(path)
        else:
            w = Window(self, path, inside)
        w.present()

    def do_activate(self):
        Window(self).present()

    def do_open(self, files, _n, _hint):
        for f in files:
            if f.get_path():
                self.show(f.get_path())
            else:
                Gtk.FileLauncher(file=f, always_ask=True).launch(None, None, None)

    def tidy(self):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None

    def do_shutdown(self):
        self.tidy()
        if self.get_is_registered() and not self.get_is_remote():
            self.pid.unlink(missing_ok=True)
        Adw.Application.do_shutdown(self)


def main(argv):
    return App().run(argv)
