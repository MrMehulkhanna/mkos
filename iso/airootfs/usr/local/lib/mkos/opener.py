"""MKOS Opener, the window of mkos-open: one small app for the files people meet every day.

Zip and other archives (look inside, open one file, extract, make a zip), pictures,
PDF, Excel and csv, Word and OpenDocument text, slides, plain text, sound and video.
Whatever is on screen can be copied: a picture or a part of it, the words in a picture or
a scan, words in a PDF, text with its look, cells, a frame of a video.
Everything it needs is already part of MKOS. Text, csv and Excel files can be edited; Word
files and slides are shown, never rewritten, so opening one can't harm it.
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
import pick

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
.finder { background: #191d26; border-radius: 18px; border: 1px solid rgba(255,255,255,.09); padding: 7px 8px; box-shadow: 0 8px 22px rgba(0,0,0,.5), inset 0 1px rgba(255,255,255,.05); }
.finder entry { background: none; box-shadow: none; outline: none; border: none; font-size: 15px; min-height: 34px; padding: 0 4px; }
.finder .line2 { background: rgba(255,255,255,.05); border-radius: 11px; padding: 0 8px; }
.finder button { min-width: 32px; min-height: 32px; padding: 0; border-radius: 10px; }
.finder button.wide { padding: 0 12px; }
.finder button.case { font-weight: 700; font-size: 13px; }
.finder button:checked { background: alpha(var(--accent-color), .22); color: var(--accent-color); }
.finder .count { font-size: 13px; padding: 0 8px; }
.finder .count.none { color: #ff8f8f; }
.finder .glass { opacity: .55; margin: 0 4px 0 8px; }
.finder .results { background: none; margin-top: 6px; }
.finder .results > row { border-radius: 11px; padding: 8px 12px; }
.finder .results > row:selected { background: alpha(var(--accent-color), .16); }
.finder .place { font-size: 12px; opacity: .55; }
.areabar { background: #171a21; border-radius: 14px; padding: 6px; box-shadow: 0 6px 24px rgba(0,0,0,.45); }
"""
SIZES = (70, 80, 90, 100, 115, 130, 150, 175, 200, 250)            # text sizes, percent
CSS += "".join(f".z{z} {{ font-size: {z}%%; }} .z{z} .code {{ font-size: {13.5 * z / 100:.1f}px; }}\n" for z in SIZES)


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


def rect(x, y, w, h):
    return Graphene.Rect().init(x, y, w, h)


def colour(text, alpha=1.0):
    c = Gdk.RGBA()
    c.parse(text)
    c.alpha = alpha
    return c


def by_touch(g):
    """A finger on the screen scrolls; only a mouse, pen or touchpad picks things."""
    d = g.get_device()
    return bool(d) and d.get_source() == Gdk.InputSource.TOUCHSCREEN


def png_of(buf):
    return buf.save_to_bufferv("png", ["compression"], ["1"])[1]


def words_in(buf):
    """The words in a picture. Small letters are made larger and light text on dark is turned around first: both read better."""
    w, h = buf.get_width(), buf.get_height()
    k = max(.1, min(3.0, 1800 / w, 4000 / h) if w < 1800 else min(1.0, 4000 / max(w, h)))
    b = buf.composite_color_simple(w, h, GdkPixbuf.InterpType.NEAREST, 255, 64, 0xffffff, 0xffffff) if buf.get_has_alpha() else buf
    b = b.scale_simple(max(1, int(w * k)), max(1, int(h * k)), GdkPixbuf.InterpType.HYPER) if abs(k - 1) > .05 else b
    tiny = b.scale_simple(24, 24, GdkPixbuf.InterpType.BILINEAR).get_pixels()
    if sum(tiny) / max(1, len(tiny)) < 110:
        b = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(b.get_pixels().translate(bytes(range(255, -1, -1)))), GdkPixbuf.Colorspace.RGB, b.get_has_alpha(), 8, b.get_width(), b.get_height(), b.get_rowstride())
    return pick.read_picture(png_of(b), 1 / k)


def chosen(w):
    """(from, to) of the letters marked in a label or a line of text, or None."""
    b = w.get_selection_bounds()
    return tuple(b[-2:]) if b and b[-1] > b[-2] else None


def texture_of(buf):
    return Gdk.Texture.new_for_pixbuf(buf)


class View:
    """One way of showing a file. widget fills the window, tools go into its title bar.
    copies are the ways to copy (the first one is the Copy button and Ctrl+C), extras go into the menu."""
    note = ""

    def __init__(self, win, path):
        self.win, self.path, self.tools, self.dirty = win, path, [], False
        self.widget = None
        self.copies, self.extras, self.side = [], [], []        # side: small buttons that a narrow window leaves out

    def copy(self):
        if self.copies:
            self.copies[0][1]()

    def file_copy(self):
        return [] if self.win.inside else [("Copy the file itself", lambda: self.win.copy_file(self.path))]

    def pointed(self, x, y):
        """The right button was pressed there, before the menu opens."""

    def key(self, name, ctrl):
        return False

    # search: a view that has one gives its hits as (where, words before, the words, words after)
    search = None

    def first(self):
        """The hit to start with: the next one from here."""
        return 0

    def goto(self, k):
        pass

    def unsearch(self):
        pass

    def close(self):
        pass


class Sized:
    """Text that grows and shrinks with Ctrl and + or -."""
    at_size = 3

    def resize(self, step):
        self.widget.remove_css_class(f"z{SIZES[self.at_size]}")
        self.at_size = 3 if not step else max(0, min(len(SIZES) - 1, self.at_size + step))
        self.widget.add_css_class(f"z{SIZES[self.at_size]}")

    def sizing(self, name, ctrl):
        step = {"plus": 1, "equal": 1, "kp_add": 1, "minus": -1, "kp_subtract": -1, "0": 0}.get(name) if ctrl else None
        if step is None:
            return False
        self.resize(step)
        return True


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
        self.copies = [("Copy the chosen file", self.copy_one), ("Copy the list of names", lambda: self.win.copy_text("\n".join(shown(i["name"]) for i in items if not i["dir"]), "Names copied")), *self.file_copy()]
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
        g = Gtk.GestureClick(button=3, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.connect("pressed", lambda *_: self.list.get_model().set_selected(li.get_position()))
        row.add_controller(g)
        li.set_child(row)

    def search(self, text, case, done):
        self.hits = [(i, i["name"].rpartition("/")) for i in self.items if pick.places(i["name"].rpartition("/")[2], text, case)][:2000]
        out = []
        for i, (folder, _, name) in self.hits:
            a, z = pick.places(name, text, case)[0]
            out.append((shown(folder.replace("/", " › ")) or "Folder" * i["dir"], shown(name[:a]), shown(name[a:z]), shown(name[z:])))
        done(out)

    def goto(self, k):
        i, (folder, _, name) = self.hits[k]
        self.show(folder)
        n = next((n for n in range(self.store.get_n_items()) if self.store.get_item(n).d is i), 0)
        self.list.scroll_to(n, Gtk.ListScrollFlags.SELECT, None)

    def copy_one(self):
        """The chosen file, taken out so that it can be pasted into a folder or a chat."""
        e = self.list.get_model().get_selected_item()
        if not e or e.d["dir"] or e.d["link"]:
            return self.win.say("Choose a file in the list first.")
        into = tempfile.mkdtemp(dir=self.win.app.temp())
        self.locked(lambda pw: kit.extract_one(self.path, e.d["raw"], into, pw), lambda p: self.win.copy_file(p, f"{e.label} copied"))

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
        if name == "backspace" and self.here:
            self.show(self.here.rpartition("/")[0])
            return True
        if ctrl and name == "c":
            self.copy()
            return True


def kind_by_name(name):
    e = kit.ext(name)
    return next((k for k, g in (("archive", kit.ARCHIVE), ("picture", kit.PICTURE), ("sheet", kit.SHEET), ("doc", kit.DOC), ("slides", kit.SLIDES), ("media", kit.MEDIA), ("text", kit.TEXT), ("old", kit.OLD_OFFICE)) if e in g), "pdf" if e == "pdf" else "other")


def shown(name):
    """A file name the screen can draw, whatever bytes it holds."""
    return str(name).encode("utf-8", "surrogateescape").decode("utf-8", "replace").replace("\n", " ")


# ── pictures ─────────────────────────────────────────────────────────────────
class Marked(Gtk.Widget):
    """Lies over the picture: darkens what is outside the marked area."""
    def __init__(self, view):
        super().__init__(can_target=False, hexpand=True, vexpand=True)
        self.view = view

    def do_snapshot(self, snap):
        if not self.view.area:
            return
        W, H, (ox, oy, k) = self.get_width(), self.get_height(), self.view.placed()
        x, y, w, h = self.view.area
        x, y, w, h = round(ox + x * k), round(oy + y * k), round(w * k), round(h * k)
        for q in ((0, 0, W, y), (0, y + h, W, max(0, H - y - h)), (0, y, x, h), (x + w, y, max(0, W - x - w), h)):
            snap.append_color(colour("#000000", .5), rect(*q))
        acc = colour(self.view.win.app.accent)
        for q in ((x - 2, y - 2, w + 4, 2), (x - 2, y + h, w + 4, 2), (x - 2, y, 2, h), (x + w, y, 2, h)):
            snap.append_color(acc, rect(*q))


class Picture(View):
    def __init__(self, win, path, pic):
        super().__init__(win, path)
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.area, self.before = None, []           # area: x, y, width, height in dots of the picture
        self.marked = Marked(self)
        self.holder = Gtk.Overlay(child=self.pic)
        self.holder.add_overlay(self.marked)
        self.holder.set_cursor_from_name("crosshair")
        self.scroll = scroller(self.holder)
        over = Gtk.Overlay(child=self.scroll)
        self.widget = over
        d = Gtk.GestureDrag()
        d.connect("drag-begin", self.mark_from)
        d.connect("drag-update", self.mark_to)
        d.connect("drag-end", self.mark_done)
        self.holder.add_controller(d)
        self.areabar = Gtk.Box(spacing=4, css_classes=["areabar"], halign=Gtk.Align.CENTER, valign=Gtk.Align.START, margin_top=14, visible=False)
        for label, tip, do in (("Copy", "Copy this part", self.copy), ("Copy text", "Copy the words in this part", self.copy_words), ("Crop", "Keep only this part", self.crop), ("Save…", "Save this part as a new picture", self.save)):
            if do != self.copy_words or pick.can_read():
                self.areabar.append(button(label=label, tip=tip, do=do, css=["flat"]))
        self.areabar.append(button("window-close-symbolic", "Unmark (Esc)", self.unmark, css=["flat"]))
        over.add_overlay(self.areabar)
        self.siblings = []
        for icon, step, side, tip in (("go-previous-symbolic", -1, Gtk.Align.START, "Previous picture"), ("go-next-symbolic", 1, Gtk.Align.END, "Next picture")):
            b = button(icon, tip, lambda s=step: self.step(s), css=["osd", "circular"])
            b.set_halign(side), b.set_valign(Gtk.Align.CENTER), b.set_margin_start(14), b.set_margin_end(14)
            over.add_overlay(b)
            b.set_visible(False)
            setattr(self, "prev" if step < 0 else "next", b)
        self.side = [button("zoom-out-symbolic", "Smaller", lambda: self.zoom_by(1 / 1.25)), button("zoom-fit-best-symbolic", "Fit in the window", lambda: self.zoom_to(0)), button("zoom-in-symbolic", "Larger", lambda: self.zoom_by(1.25)),
                      button("object-rotate-right-symbolic", "Turn (R)", self.turn), button("document-save-as-symbolic", "Save a copy as PNG, JPG or WebP…", self.save)]
        reads = [("Copy the text in the picture", self.copy_words)] if pick.can_read() else []
        self.copies = [("Copy the picture", self.copy), *reads, ("Copy the file itself", lambda: self.win.copy_file(self.path))]
        if win.inside:
            self.copies.pop()
        self.extras = [("Save a copy…", self.save), ("Turn", self.turn), ("Mark everything", self.mark_all), ("Flip left and right", lambda: self.edit(self.now().flip(True))), ("Flip up and down", lambda: self.edit(self.now().flip(False))), ("Half the size", self.halve), ("Undo", self.undo)]
        s = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        s.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        s.connect("scroll", self.wheel)
        self.scroll.add_controller(s)
        c = Gtk.GestureClick()
        c.connect("pressed", lambda _g, n, *_: n == 2 and self.zoom_to(0 if self.zoom else 1))
        self.scroll.add_controller(c)
        self.zoom, self.timer = 0, 0
        self.put(pic)
        self.tip = True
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
        self.source, self.moving = pic, isinstance(pic, GdkPixbuf.PixbufAnimation)
        self.unmark()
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

    # marking a part
    def placed(self):
        """Where the picture stands in its widget: left, top, and screen dots per picture dot."""
        W, H, w, h = self.holder.get_width(), self.holder.get_height(), self.buf.get_width(), self.buf.get_height()
        k = min(W / w, H / h) or 1
        return (W - w * k) / 2, (H - h * k) / 2, k

    def spot(self, x, y):
        ox, oy, k = self.placed()
        return max(0, min((x - ox) / k, self.buf.get_width())), max(0, min((y - oy) / k, self.buf.get_height()))

    def mark_from(self, g, x, y):
        if by_touch(g):
            g.set_state(Gtk.EventSequenceState.DENIED)
            return
        self.corner = self.spot(x, y)

    def mark_to(self, g, dx, dy):
        _, x, y = g.get_start_point()
        if abs(dx) + abs(dy) > 6 or self.area:
            (a, b), (c, d) = self.corner, self.spot(x + dx, y + dy)
            x0, y0, x1, y1 = int(min(a, c)), int(min(b, d)), int(max(a, c) + .5), int(max(b, d) + .5)
            self.area = (x0, y0, max(1, x1 - x0), max(1, y1 - y0))
            self.marked.queue_draw()

    def mark_done(self, g, dx, dy):
        if abs(dx) + abs(dy) <= 6:
            self.unmark()
        self.areabar.set_visible(bool(self.area))

    def mark_all(self):
        self.area = (0, 0, self.buf.get_width(), self.buf.get_height())
        self.marked.queue_draw()
        self.areabar.set_visible(True)

    def unmark(self):
        self.area = None
        self.areabar.set_visible(False)
        self.marked.queue_draw()

    # what is on screen, and what can be done with it
    def now(self):
        return self.iter.get_pixbuf().copy() if self.moving else self.buf

    def part(self):
        b = self.now()
        return b.new_subpixbuf(*self.area).copy() if self.area else b

    def copy(self):
        self.win.copy_picture(texture_of(self.part()), "This part is copied" if self.area else "Picture copied")

    def copy_words(self):
        b, part = self.part(), bool(self.area)

        def done(w):
            if w:
                self.win.copy_text(pick.said(w), f"{len(w)} {'word' if len(w) == 1 else 'words'} copied")
            else:
                self.win.say("No words found in this part." if part else "No words found in this picture.")
        self.win.go(lambda: words_in(b), done)

    def edit(self, buf):
        self.before.append(self.source)
        self.put(buf)
        self.win.named(self.path, self.note)

    def crop(self):
        if self.area:
            self.edit(self.part())
            self.win.say("Cropped. The file itself is unchanged: save a copy to keep this, Ctrl+Z to go back.")

    def halve(self):
        b = self.now()
        self.edit(b.scale_simple(max(1, b.get_width() // 2), max(1, b.get_height() // 2), GdkPixbuf.InterpType.HYPER))

    def undo(self):
        if self.before:
            self.put(self.before.pop())
            self.win.named(self.path, self.note)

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
        self.path, self.before = p, []
        work(lambda: self.load(p), lambda b: self.path == p and (self.put(b), self.win.named(p, self.note)), lambda e: self.path == p and self.win.say(f"{shown(p.name)}: {words(e)}"))

    def zoom_to(self, z):
        """0 fits the window, 1 is one picture dot per screen dot."""
        self.zoom = z
        f = max(1, self.win.get_scale_factor())
        self.pic.set_size_request(*((-1, -1) if not z else (int(self.buf.get_width() * z / f), int(self.buf.get_height() * z / f))))
        self.holder.set_halign(Gtk.Align.CENTER if z else Gtk.Align.FILL), self.holder.set_valign(Gtk.Align.CENTER if z else Gtk.Align.FILL)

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
            self.edit(self.buf.rotate_simple(GdkPixbuf.PixbufRotation.CLOCKWISE))

    def save(self):
        buf = self.part()

        def to(dst):
            kind = {"jpg": "jpeg", "jpeg": "jpeg", "webp": "webp", "tif": "tiff", "tiff": "tiff", "bmp": "bmp"}.get(kit.ext(dst), "png")
            dst = dst if kit.ext(dst) else dst.with_suffix(".png")

            def do():
                b = buf
                if kind in ("jpeg", "bmp") and b.get_has_alpha():        # these have no see-through: put it on white
                    b = b.composite_color_simple(b.get_width(), b.get_height(), GdkPixbuf.InterpType.NEAREST, 255, 64, 0xffffff, 0xffffff)
                ok, data = b.save_to_bufferv(kind, ["quality"] if kind == "jpeg" else [], ["93"] if kind == "jpeg" else [])
                kit.save_bytes(dst, data)
                return dst
            work(do, lambda p: self.win.done(f"Saved {shown(p.name)}", p), lambda e: self.win.say(words(e) if isinstance(e, OSError) else f"Can't save as {kind.upper()}. Try .png or .jpg."))
        self.win.ask_save(self.path.stem + (" part" if self.area else "") + (".png" if self.area or kit.ext(self.path) != "png" else ".jpg"), to)

    def key(self, name, ctrl):
        if ctrl and name in "cazs" or name == "escape":
            if name == "escape" and not self.area:
                return False
            {"c": self.copy, "a": self.mark_all, "z": self.undo, "s": self.save, "escape": self.unmark}[name]()
            return True
        do = {"left": lambda: self.step(-1), "right": lambda: self.step(1), "plus": lambda: self.zoom_by(1.25), "equal": lambda: self.zoom_by(1.25), "minus": lambda: self.zoom_by(.8), "0": lambda: self.zoom_to(0), "1": lambda: self.zoom_to(1), "r": self.turn}.get(name)
        if do and not (name in ("left", "right") and self.zoom):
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


class Paper(Gtk.Widget):
    """One page, with a marker over the picked words."""
    def __init__(self, view):
        super().__init__(css_classes=["pdfpage"], halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=8, overflow=Gtk.Overflow.HIDDEN)
        self.view, self.drawn, self.page = view, None, None

    def put(self, texture):
        self.drawn = texture
        self.queue_draw()

    def do_snapshot(self, snap):
        W, H = self.get_width(), self.get_height()
        if self.drawn:
            snap.append_texture(self.drawn, rect(0, 0, W, H))
        if self.page:
            kx, ky = W / self.page.w, H / self.page.h
            for alpha, bars in ((.2, self.view.lit(self.page.n)), (.45, self.view.bars(self.page.n))):
                for x0, y0, x1, y1 in bars:
                    snap.append_color(colour(self.view.win.app.accent, alpha), rect(x0 * kx - 1, y0 * ky - 1, (x1 - x0) * kx + 2, (y1 - y0) * ky + 2))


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
        f.connect("setup", lambda _, li: (li.set_activatable(False), li.set_child(Paper(self))))
        f.connect("bind", self.bind)
        f.connect("unbind", lambda _, li: self.bound.pop(li.get_item().n, None))
        self.list = Gtk.ListView(model=Gtk.NoSelection(model=store), factory=f)
        self.scroll = scroller(self.list)
        self.widget = self.scroll
        self.side = [button("zoom-out-symbolic", "Smaller", lambda: self.set_zoom(self.zoom / 1.2)), button("zoom-in-symbolic", "Larger", lambda: self.set_zoom(self.zoom * 1.2)), ]
        self.copies = [("Copy the marked words", self.copy), ("Copy all the text", self.copy_all), ("Copy this page as a picture", lambda: self.page_picture(self.win.copy_picture)), *self.file_copy()]
        self.extras = [("Save this page as a picture…", self.save_page), ("Save all the text…", self.save_text)]
        if pick.can_read():
            self.extras.append(("Read the words in this page's pictures", lambda: self.scan(self.current() + 1, True)))
        # words and what is picked: got[page] is its words, sel is ((page, word), (page, word))
        self.scanning = set()
        self.got, self.asked, self.sel, self.everything, self.hold, self.to, self.turning = {}, set(), None, False, None, None, 0
        self.pw = ["-upw", self.password] if self.password else []
        self.list.set_cursor_from_name("text")
        d = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        d.connect("drag-begin", self.pick_from)
        d.connect("drag-update", self.pick_to)
        d.connect("drag-end", self.pick_done)
        self.list.add_controller(d)
        c = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        c.connect("pressed", self.pick_word)
        self.list.add_controller(c)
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
        pic.page = p
        pic.set_size_request(*self.size(p))
        self.bound[p.n] = pic
        got = self.cache.get(p.n)
        pic.put(got[1] if got else None)
        self.fetch(p.n)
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
                cmd = ["pdftocairo", "-cropbox", "-png", "-singlefile", "-f", str(p.n), "-l", str(p.n), "-scale-to-x", str(dots), "-scale-to-y", "-1", *(["-upw", self.password] if self.password else []), str(self.path), "-"]
                r = subprocess.run(cmd, capture_output=True, timeout=60)
                return Gdk.Texture.new_from_bytes(GLib.Bytes.new(r.stdout))

            def done(t, p=p, zoom=zoom):
                self.active -= 1
                self.cache.pop(p.n, None)
                self.cache[p.n] = (zoom, t)
                while len(self.cache) > 14:
                    self.cache.pop(next(iter(self.cache)))
                if p.n in self.bound:
                    self.bound[p.n].put(t)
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

    # the words on the pages
    def tool(self, *cmd):
        return subprocess.run([cmd[0], *self.pw, *cmd[1:]], capture_output=True, timeout=300).stdout

    def words_of(self, n):
        """Read away from the window. One page, or every page when n is 0."""
        only = ["-f", str(n), "-l", str(n)] if n else []
        return pick.from_bbox(self.tool("pdftotext", "-cropbox", "-bbox-layout", *only, str(self.path), "-").decode("utf-8", "replace"))

    def fetch(self, n):
        if n in self.got or n in self.asked or self.closed:
            return
        self.asked.add(n)

        def done(pages):
            self.got.setdefault(n, pages[0] if pages else [])
            self.show_picked()
        work(lambda: self.words_of(n), done, lambda e: None)

    def draw_page(self, n, dpi=200):
        return self.tool("pdftocairo", "-cropbox", "-png", "-singlefile", "-f", str(n), "-l", str(n), "-r", str(dpi), str(self.path), "-")

    def scan(self, n, told=False):
        """A page that is only a picture: read its words, so that they can be picked like any others."""
        if not pick.can_read() or n in self.scanning:
            return
        self.scanning.add(n)
        self.win.say("Reading the words on this page…")

        def done(w):
            if w:
                self.got[n] = w
                self.show_picked()
            if told or not w:
                self.win.say(f"{len(w)} words found. Drag over them to copy." if w else "No words found on this page.")
        self.win.go(lambda: pick.read_picture(self.draw_page(n), 72 / 200), done)

    # picking words with the mouse
    def under(self, x, y):
        """(page, x, y on it) for a spot in the list; the nearest page when it is between two."""
        best = None
        for n, paper in self.bound.items():
            if paper.get_mapped() and paper.page and paper.page.n == n:
                ok, r = paper.compute_bounds(self.list)
                if ok and r.get_height():
                    d = pick.gap(r.get_y(), r.get_y() + r.get_height(), y)
                    if best is None or d < best[0]:
                        best = d, n, (x - r.get_x()) / r.get_width() * paper.page.w, (y - r.get_y()) / r.get_height() * paper.page.h
        return best and best[1:]

    def pick_from(self, g, x, y):
        if by_touch(g):
            g.set_state(Gtk.EventSequenceState.DENIED)
            return
        at = self.under(x, y)
        if g.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK and self.hold and at:
            self.to = at
            return self.show_picked()
        self.hold, self.to, self.everything, self.fixed = at, None, False, False

    def pick_to(self, g, dx, dy):
        _, x, y = g.get_start_point()
        if self.fixed or not self.hold or not self.to and abs(dx) + abs(dy) < 5:
            return
        self.hand = (x + dx, y + dy)
        self.to = self.under(*self.hand)
        if not self.got.get(self.hold[0], True):
            self.scan(self.hold[0])
        self.show_picked()
        if not self.turning:
            self.turning = GLib.timeout_add(30, self.pull)

    def pull(self):
        """The hand is at the edge of the window: move the pages along."""
        y, h, a = self.hand[1], self.list.get_height(), self.scroll.get_vadjustment()
        step = min(0, y - 24) + max(0, y - h + 24)
        if step:
            a.set_value(a.get_value() + max(-60, min(60, step)))
            self.to = self.under(*self.hand) or self.to
            self.show_picked()
        return True

    def pick_done(self, g, dx, dy):
        if self.turning:
            GLib.source_remove(self.turning)
            self.turning = 0
        if not self.to and not self.fixed and self.sel:
            self.sel = None
            self.redraw()

    def pick_word(self, g, n, x, y):
        at = self.under(x, y) if n in (2, 3) else None
        w = self.got.get(at[0]) if at else None
        i = pick.on_word(w, at[1], at[2], 3) if w else None
        if i is None:
            return
        same = [k for k, v in enumerate(w) if v.line == w[i].line] if n == 3 else [i]
        self.hold, self.fixed = at, True
        self.sel = ((at[0], same[0]), (at[0], same[-1]))
        self.redraw()

    fixed, hand = False, (0, 0)

    def show_picked(self):
        """From where the hand was put down to where it is now, in words."""
        if self.hold and self.to:
            a, b = (pick.nearest(self.got.get(q[0]), q[1], q[2]) for q in (self.hold, self.to))
            if a is not None and b is not None:
                self.sel = ((self.hold[0], a), (self.to[0], b))
        self.redraw()

    def redraw(self):
        for paper in self.bound.values():
            paper.queue_draw()

    def bars(self, n):
        w = self.got.get(n) or []
        if self.everything:
            return pick.bars(w)
        for p, i, j in pick.between(*self.sel, lambda p: len(self.got.get(p) or [])) if self.sel else ():
            if p == n:
                return pick.bars(w[i:j + 1])
        return []

    # copying and saving
    def copy(self):
        if self.everything:
            return self.copy_all()
        if not self.sel:
            return self.win.say("Drag over the words you want first. Or choose “Copy all the text” next to Copy.")
        sel, got = self.sel, dict(self.got)

        def do():
            for p in range(min(sel[0][0], sel[1][0]), max(sel[0][0], sel[1][0]) + 1):
                if p not in got:
                    got[p] = (self.words_of(p) or [[]])[0]
            return "\n\n".join(pick.said(got[p][i:j + 1]) for p, i, j in pick.between(*sel, lambda p: len(got[p])))
        self.win.go(do, lambda t: self.win.copy_text(t, f"{len(t.split())} {'word' if len(t.split()) == 1 else 'words'} copied"))

    def all_text(self):
        t = self.tool("pdftotext", str(self.path), "-").decode("utf-8", "replace")
        if not t.strip() and pick.can_read():       # a scan: read the pages
            if len(self.pages) > 60:
                raise kit.Problem("This long PDF holds only pictures of text. Mark the words on the pages you need.")
            t = "\f".join(pick.said(pick.read_picture(self.draw_page(p.n), 72 / 200)) for p in self.pages if not self.closed)
        if not t.strip():
            raise kit.Problem("This PDF holds only pictures, so there is no text to copy.")
        return t.replace("\f", "\n\n").strip() + "\n"

    def copy_all(self):
        self.win.go(self.all_text, lambda t: self.win.copy_text(t, "All the text is copied"))

    def save_text(self):
        self.win.go(self.all_text, lambda t: self.win.ask_save(self.path.stem + ".txt", lambda dst: self.win.write(dst, t.encode())))

    def page_picture(self, then):
        n = self.current() + 1
        self.win.go(lambda: self.draw_page(n), lambda png: then(Gdk.Texture.new_from_bytes(GLib.Bytes.new(png)), f"Page {n} copied as a picture"))

    def save_page(self):
        n = self.current() + 1
        self.win.ask_save(f"{self.path.stem} page {n}.png", lambda dst: self.win.go(lambda: self.draw_page(n), lambda png: self.win.write(dst, png)))

    # search
    def search(self, text, case, done):
        whole, got = self.whole, dict(self.got)

        def look():
            pages = [] if whole else self.words_of(0)
            for i, w in enumerate(pages, 1):
                if w or i not in got:
                    got[i] = w
            return got, [(p, i, j) for p in sorted(got) for i, j in pick.hits(got[p], text, case)][:2000]

        def show(r):
            self.got.update({n: w for n, w in r[0].items() if w or n not in self.got})
            self.whole, self.found = True, r[1]
            say = lambda ws: " ".join(w.text for w in ws)
            done([(f"Page {p}", say(r[0][p][max(0, i - 4):i]) + " ", say(r[0][p][i:j + 1]), " " + say(r[0][p][j + 1:j + 12])) for p, i, j in self.found])
            self.redraw()
        self.win.go(look, show)

    whole, found = False, []

    def first(self):
        here = self.sel[0] if self.sel and self.sel[0][0] in self.bound else (self.current() + 1, 0)
        return next((k for k, h in enumerate(self.found) if h[:2] >= here), 0)

    def goto(self, k):
        p, i, j = self.found[k]
        self.sel, self.everything, self.hold, self.to = ((p, i), (p, j)), False, None, None
        if p not in self.bound:
            self.list.scroll_to(p - 1, Gtk.ListScrollFlags.NONE, None)
        GLib.timeout_add(90 if p not in self.bound else 1, lambda: self.reveal(p, i))
        self.redraw()

    def unsearch(self):
        self.found = []
        self.redraw()

    def lit(self, n):
        """Every hit on a page, more softly than the one chosen."""
        w = self.got.get(n) or []
        return [b for p, i, j in self.found if p == n and ((p, i), (p, j)) != self.sel for b in pick.bars(w[i:j + 1])]

    def reveal(self, p, i):
        paper = self.bound.get(p)
        ok, r = paper.compute_bounds(self.list) if paper else (False, None)
        if ok and i < len(self.got[p]):
            y, h = r.get_y() + self.got[p][i].y0 / paper.page.h * r.get_height(), self.list.get_height()
            if not 30 < y < h - 60:
                a = self.scroll.get_vadjustment()
                a.set_value(a.get_value() + y - h / 3)
        return False

    def current(self):
        """The page in the middle of the window, counted from 0."""
        at = self.under(self.list.get_width() / 2, self.list.get_height() / 2)
        return at[0] - 1 if at else 0

    def key(self, name, ctrl):
        if name in ("plus", "equal", "minus", "0"):
            self.set_zoom({"minus": self.zoom / 1.2, "0": 1}.get(name, self.zoom * 1.2))
        elif ctrl and name == "c":
            self.copy()
        elif ctrl and name == "a":
            self.everything = True
            self.redraw()
        elif name == "escape" and (self.sel or self.everything):
            self.sel, self.everything, self.hold = None, False, None
            self.redraw()
        else:
            return False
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
        self.band = None
        self.h.set_value(0), self.v.set_value(0)
        self.fit(self.get_width(), self.get_height())
        self.queue_draw()

    def grow(self, nr, nc):
        """Room for cells pasted past the edge."""
        self.nr = max(self.nr, nr)
        while self.nc < nc:
            self.x.append(self.x[-1] + 90)
            self.nc += 1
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
        self.band = "all" if x < self.SIDE and y < self.HEAD else "row" if x < self.SIDE else "col" if y < self.HEAD else None
        if self.band:
            r, c = self.cell(x, y)
            self.stretch((0 if self.band != "row" else self.at[0] if shift else r, 0 if self.band != "col" else self.at[1] if shift else c), (r, c))
        else:
            self.select(self.cell(x, y), shift)

    def stretch(self, at, to):
        """Whole rows, whole columns or everything, without moving the view."""
        self.view.commit()
        self.at, self.end = at, (to[0] if self.band == "row" else self.nr - 1, to[1] if self.band == "col" else self.nc - 1)
        self.view.moved()
        self.queue_draw()

    def drag(self, x, y):
        if self.band:
            self.stretch(self.at, self.cell(x, y))
        else:
            self.select(self.cell(x, y), True)

    def select(self, rc, extend=False):
        self.view.commit()
        self.end, self.band = rc, None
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
                elif (r, c) in self.view.lit:
                    snap.append_color(tint(.13, acc), rect(x, y, w, self.ROW))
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
        self.copies = [("Copy the marked cells", self.copy), ("Copy the whole sheet", self.copy_all), *self.file_copy()]
        if self.table:
            self.extras = [("Cut", self.cut), ("Paste", self.paste), ("Empty the marked cells", self.clear), ("Undo", self.back)]
        self.extras.append(("Save this sheet as csv…", self.save_csv))
        self.show(0)

    def rows(self, everything=False):
        """The marked cells (only as far as the sheet has any), and which of them are numbers."""
        r1, c1, r2, c2 = (0, 0, self.grid.nr, self.grid.nc) if everything else self.grid.box()
        r2, c2 = max(r1, min(r2, len(self.sheet.rows) - 1)), max(c1, min(c2, self.sheet.cols - 1))
        return [[self.value(r, c) for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)], {(r - r1, c - c1) for r, c in self.sheet.numbers if r1 <= r <= r2 and c1 <= c <= c2}

    def copy(self, everything=False):
        rows, numbers = self.rows(everything)
        n = sum(map(len, rows))
        if n == 1:                                  # one cell: just what stands in it
            self.win.copy_text(rows[0][0], "Cell copied")
        else:
            self.win.copy_rich(pick.table_html(rows, numbers), pick.tsv(rows), f"{n:,} cells copied")

    def copy_all(self):
        self.copy(True)

    def cut(self):
        self.commit()
        self.copy()
        self.clear()

    def paste(self):
        def got(b, res):
            try:
                text = b.read_text_finish(res)
            except GLib.Error:
                text = None
            if not text:
                return self.win.say("There is no text to paste.")
            rows, (r1, c1, r2, c2) = pick.cells(text), self.grid.box()
            if len(rows) == 1 and len(rows[0]) == 1:                # one thing into every marked cell
                todo = [(r, c, rows[0][0]) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)] if (r2 - r1 + 1) * (c2 - c1 + 1) <= 100_000 else [(r1, c1, rows[0][0])]
            else:
                todo = [(r1 + i, c1 + k, v) for i, row in enumerate(rows) for k, v in enumerate(row)]
            if max(r for r, _, _ in todo) >= kit.MAX_ROWS or max(c for _, c, _ in todo) >= kit.MAX_COLS:
                return self.win.say("That is too much for this sheet.")
            self.grid.grow(max(r for r, _, _ in todo) + 1, max(c for _, c, _ in todo) + 1)
            if self.change(todo) is not False:
                self.grid.at, self.grid.end = (r1, c1), (max(r for r, _, _ in todo), max(c for _, c, _ in todo))
                self.moved()
                self.grid.queue_draw()
        self.commit()
        self.win.get_clipboard().read_text_async(None, got)

    def back(self):
        if self.undo:
            if self.book:
                self.book.undo(self.undo.pop())
                self.dirty = True
                self.save_button.set_sensitive(True)
                self.grid.queue_draw()
            else:
                self.change(self.undo.pop(), False)
            self.moved()

    def save_csv(self):
        import csv
        import io
        b = io.StringIO()
        csv.writer(b, lineterminator="\n").writerows(self.sheet.rows)
        name = self.path.stem + (f" {self.sheet.name}" if len(self.sheets) > 1 else "") + ".csv"
        self.win.ask_save(name.replace("/", "-"), lambda dst: self.win.write(dst, b.getvalue().encode("utf-8-sig")))

    def pointed(self, x, y):
        ok, q = self.widget.compute_point(self.grid, Graphene.Point().init(x, y))
        if ok and q.x > self.grid.SIDE and q.y > self.grid.HEAD:
            r, c = self.grid.cell(q.x, q.y)
            r1, c1, r2, c2 = self.grid.box()
            if not (r1 <= r <= r2 and c1 <= c <= c2):
                self.grid.select((r, c))

    def show(self, i):
        self.sheet = self.sheets[i]
        self.grid.load(self.sheet, 30 if self.table else 0)
        self.note = f"{len(self.sheet.rows):,} rows, {self.sheet.cols} columns" + (", the rest isn't shown" if self.sheet.cut else "")
        self.win.named(self.path, self.note)
        self.win.finder.again()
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
        if name == "c":
            self.copy()
            return True
        if name == "a":
            self.grid.band = "all"
            self.grid.stretch((0, 0), (0, 0))
            return True
        if self.table and name in "xvz":
            {"x": self.cut, "v": self.paste, "z": self.back}[name]()
            return True
        if self.table and name == "s":
            self.save()
            return True

    def search(self, text, case, done):
        self.found, out = [], []
        for r, row in enumerate(self.sheet.rows):
            for c, x in enumerate(row):
                if x and (q := pick.places(x, text, case, 1)) and len(self.found) < 2000:
                    self.found.append((r, c))
                    out.append((f"{kit.letters(c)}{r + 1}", *pick.around(x, *q[0])))
        self.lit = set(self.found)
        self.grid.queue_draw()
        done(out)

    found, lit = [], set()

    def first(self):
        return next((k for k, h in enumerate(self.found) if h >= self.grid.end), 0)

    def goto(self, k):
        self.grid.select(self.found[k])

    def unsearch(self):
        self.found, self.lit = [], set()
        self.grid.queue_draw()


# ── documents, slides and text ───────────────────────────────────────────────
class TextFind:
    tables = {}                                     # a document's tables: where they stand → their labels
    found, label = [], None

    def search(self, text, case, done):
        b = self.text.get_buffer()
        all_ = b.get_slice(b.get_start_iter(), b.get_end_iter(), True)
        self.unsearch()
        found = [(a, z, None) for a, z in pick.places(all_, text, case)]
        for at, labels in self.tables.items():
            found += [(at + n / 1e6, z, (w, a)) for n, w in enumerate(labels) for a, z in pick.places(w.get_text(), text, case)]
        self.found = sorted(found, key=lambda h: h[0])[:2000]
        out = []
        for a, z, cell in self.found:
            if cell:
                out.append((self.where(int(a), all_), *pick.around(cell[0].get_text(), cell[1], z)))
            else:
                b.apply_tag(self.hit_tag(b), b.get_iter_at_offset(a), b.get_iter_at_offset(z))
                out.append((self.where(a, all_), *pick.around(all_, a, z)))
        done(out)

    def hit_tag(self, b):
        """Softly behind every hit; the one chosen gets the full colour."""
        table = b.get_tag_table()
        if not table.lookup("hit"):
            b.create_tag("hit", background_rgba=colour(self.win.app.accent, .24))
            b.create_tag("now", background=self.win.app.accent, foreground="#0b0d12")
        return table.lookup("hit")

    def unchoose(self, b):
        self.hit_tag(b)
        b.remove_tag_by_name("now", b.get_start_iter(), b.get_end_iter())
        if self.label:
            self.label.select_region(0, 0)
            self.label.set_attributes(None)
            self.label = None

    def first(self):
        b = self.text.get_buffer()
        here = (b.get_selection_bounds()[-2] if b.get_has_selection() else b.get_iter_at_mark(b.get_insert())).get_offset()
        return next((k for k, h in enumerate(self.found) if h[0] >= here), 0)

    def goto(self, k):
        b, (a, z, cell) = self.text.get_buffer(), self.found[k]
        self.unchoose(b)
        at = b.get_iter_at_offset(int(a))
        if cell:
            self.label = cell[0]
            self.label.select_region(cell[1], z)
            t, (r, g, q) = self.label.get_text(), (int(self.win.app.accent[i:i + 2], 16) * 257 for i in (1, 3, 5))
            look = Pango.AttrList()
            for mark in (Pango.attr_background_new(r, g, q), Pango.attr_foreground_new(0x0b0b, 0x0d0d, 0x1212)):
                mark.start_index, mark.end_index = len(t[:cell[1]].encode()), len(t[:z].encode())
                look.insert(mark)
            self.label.set_attributes(look)
            b.place_cursor(at)
        else:
            b.select_range(at, b.get_iter_at_offset(z))
            b.apply_tag_by_name("now", at, b.get_iter_at_offset(z))
        self.text.scroll_to_iter(at, .1, True, .5, .35)

    def unsearch(self):
        b = self.text.get_buffer()
        self.unchoose(b)
        b.remove_tag(self.hit_tag(b), b.get_start_iter(), b.get_end_iter())
        self.found = []

    def marked_line(self):
        """A few marked words are what one wants to look for."""
        b = self.text.get_buffer()
        t = b.get_text(*b.get_selection_bounds()[-2:], True) if b.get_has_selection() else ""
        return t if len(t) < 80 and "\n" not in t else ""


class Doc(TextFind, Sized, View):
    def __init__(self, win, path, blocks):
        super().__init__(win, path)
        self.blocks, self.spans, self.tables, self.labels = blocks, [], {}, []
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
            start = b.get_char_count()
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
                if x[0] == "table":
                    self.tables[start], self.labels = self.labels, []
                if child:
                    self.text.add_child_at_anchor(child, b.create_child_anchor(b.get_end_iter()))
                    add("\n")
            self.spans.append((start, b.get_char_count(), x))
        b.place_cursor(b.get_start_iter())
        paper = Gtk.Box(css_classes=["paper"], margin_top=10, margin_bottom=26, margin_start=12, margin_end=12)
        self.text.set_hexpand(True)
        paper.append(self.text)
        self.widget = scroller(Adw.Clamp(maximum_size=880, child=paper), hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.note = f"{slides} slides, text and pictures only" if slides else "Reading view"
        self.side = [button("zoom-out-symbolic", "Smaller letters", lambda: self.resize(-1)), button("zoom-in-symbolic", "Larger letters", lambda: self.resize(1))]
        self.copies = [("Copy the marked text", self.copy), ("Copy everything, with its look", self.copy_all), ("Copy everything as plain text", lambda: win.copy_text(pick.to_text(blocks), "All the text is copied")), *self.file_copy()]
        self.extras = [("Save as a web page or text…", self.save_as)]
        if shutil.which("soffice"):
            self.extras.append(("Save as PDF…", self.save_pdf))
        self.text.connect("copy-clipboard", lambda t: (t.stop_emission_by_name("copy-clipboard"), self.copy()) and None)
        self.text.set_extra_menu(win.items("d", [("Copy everything", self.copy_all), *self.extras]))

    def where(self, a, _text):
        """The slide or the heading a place belongs to."""
        name = ""
        for start, _, x in self.spans:
            if start > a:
                break
            if x[0] == "slide":
                name = f"Slide {x[1]}"
            elif x[0] == "heading" and not name.startswith("Slide "):
                name = "".join(t for t, _ in x[-1])
        return name

    def marked(self):
        """The marked part as headings, paragraphs, tables and so on."""
        b = self.text.get_buffer()
        if not b.get_has_selection():
            return []
        a, z = (i.get_offset() for i in b.get_selection_bounds()[-2:])
        out = []
        for start, end, x in self.spans:
            if start < z and end > a:
                if x[0] in ("heading", "para", "item"):
                    skip = len(x[2]) + 2 if x[0] == "item" else 0
                    x = pick.cut(x, a - start - skip, z - start - skip)
                out.append(x)
        return out

    def copy(self):
        got = self.marked()
        if not got:
            return self.copy_all()
        one = len(got) == 1 and got[0][0] in ("heading", "para", "item")       # a few words, not a paragraph of their own
        text = "".join(t for t, _ in got[0][-1]) if one else pick.to_text(got)
        self.win.copy_rich(pick.run_html(got[0][-1]) if one else pick.to_html(got), text, "Copied")

    def copy_all(self):
        self.win.copy_rich(pick.to_html(self.blocks), pick.to_text(self.blocks), "Everything is copied, with its look")

    def save_as(self):
        def to(dst):
            web = kit.ext(dst) in ("html", "htm")
            self.win.write(dst, (pick.page_html(self.path.stem, pick.to_html(self.blocks, 2**30)) if web else pick.to_text(self.blocks) + "\n").encode())
        self.win.ask_save(self.path.stem + ".html", to)

    def save_pdf(self):
        def to(dst):
            def do():
                with tempfile.TemporaryDirectory(dir=self.win.app.temp()) as t:         # its own profile: an open LibreOffice isn't disturbed
                    subprocess.run(["soffice", f"-env:UserInstallation=file://{t}/profile", "--headless", "--convert-to", "pdf", "--outdir", t, str(self.path)], capture_output=True, timeout=180)
                    made = next(Path(t).glob("*.pdf"), None)
                    if not made:
                        raise kit.Problem("LibreOffice couldn't make a PDF of this file.")
                    kit.save_bytes(dst, made.read_bytes())
                return dst
            self.win.say("Making the PDF…")
            self.win.go(do, lambda p: self.win.done(f"Saved {shown(p.name)}", p))
        self.win.ask_save(self.path.stem + ".pdf", to)

    def key(self, name, ctrl):
        if ctrl and name == "c":
            self.copy()
            return True
        return self.sizing(name, ctrl)

    def menu_on(self, w, items):
        g = Gtk.GestureClick(button=3, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.connect("pressed", lambda g, _n, x, y: (g.set_state(Gtk.EventSequenceState.CLAIMED), self.win.popup(w, x, y, items)))
        w.add_controller(g)

    def table(self, rows):
        g = Gtk.Grid(margin_top=6, margin_bottom=10)
        cols = max(map(len, rows), default=1)
        longest = [max([len(x) for row in rows[:300] if c < len(row) for x in row[c].split("\n")] + [3]) for c in range(min(cols, 40))]
        room = 88 - 3 * len(longest)                # share the page between the columns by what they hold
        k = min(1, room / max(1, sum(longest)))
        for r, row in enumerate(rows[:300]):
            for c, s in enumerate(row[:40]):
                n = max(4, int(longest[c] * k)) + 1
                w = Gtk.Label(label=s, xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, width_chars=n, max_width_chars=n, selectable=True, css_classes=["tablecell"])
                self.labels.append(w)
                g.attach(w, c, r, 1, 1)
        if len(rows) > 300:
            g.attach(Gtk.Label(label=f"… and {len(rows) - 300} more rows", xalign=0, css_classes=["dim-label", "tablecell"]), 0, 300, max(map(len, rows[:300])), 1)

        def cell():
            f = self.win.get_focus()
            f = f if isinstance(f, Gtk.Label) and f.is_ancestor(g) else None
            self.win.copy_text(f.get_text()[slice(*(chosen(f) or (None, None)))], "Copied") if f else self.win.say("Click a cell first.")
        self.menu_on(g, [("Copy this table", lambda: self.win.copy_rich(pick.table_html(rows), pick.tsv(rows), "Table copied")), ("Copy the clicked cell", cell), ("Copy everything", self.copy_all)])
        return g

    def picture(self, data):
        try:
            t = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data or b""))
        except GLib.Error:                          # a drawing format from Windows
            return Gtk.Label(label="[a picture that can't be shown here]", css_classes=["dim-label"])
        k = min(1, 720 / t.get_width(), 620 / t.get_height())
        p = Gtk.Picture(paintable=t, can_shrink=True)
        p.set_size_request(int(t.get_width() * k), int(t.get_height() * k))
        p.set_tooltip_text("Right-click to copy or save this picture")
        self.menu_on(p, [("Copy this picture", lambda: self.win.copy_picture(t)), ("Save this picture…", lambda: self.win.ask_save(f"{self.path.stem} picture.png", lambda dst: self.win.write(dst, t.save_to_png_bytes().get_data()))), ("Copy everything", self.copy_all)])
        return p


class Editor(TextFind, Sized, View):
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
        b.connect("changed", lambda *_: win.finder.again())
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
        self.copies = [("Copy the marked text", self.copy), ("Copy everything", self.copy_all), *self.file_copy()]
        self.extras = [("Break long lines, or don't", self.wrap), ("Save under another name…", self.save_as)]
        if not locked:
            self.extras.insert(0, ("Find and replace… (Ctrl+H)", win.ask_swap))
        self.text.set_extra_menu(win.items("d", [("Copy everything", self.copy_all), *self.extras]))

    def where(self, a, text):
        if a < self.last[0]:
            self.last = (0, 1)
        self.last = (a, self.last[1] + text.count("\n", self.last[0], a))
        return f"Line {self.last[1]:,}"

    last = (0, 1)

    def search(self, *a):
        self.last = (0, 1)
        super().search(*a)

    def all(self):
        b = self.text.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), True)

    def copy(self):
        b = self.text.get_buffer()
        if not b.get_has_selection():
            return self.copy_all()
        self.win.copy_text(b.get_text(*b.get_selection_bounds()[-2:], True), "Copied")

    def copy_all(self):
        self.win.copy_text(self.all(), "Everything is copied")

    def wrap(self):
        self.text.set_wrap_mode(Gtk.WrapMode.NONE if self.text.get_wrap_mode() != Gtk.WrapMode.NONE else Gtk.WrapMode.WORD_CHAR)

    def save_as(self):
        self.win.ask_save(self.path.name, lambda dst: self.win.write(dst, self.all().replace("\n", self.data.newline).encode()))

    def swap(self, old, new, case, everywhere):
        """Find and replace. Gives how many were replaced."""
        b, n = self.text.get_buffer(), 0
        if not old or self.locked:
            return 0
        if everywhere:
            todo = pick.places(b.get_slice(b.get_start_iter(), b.get_end_iter(), True), old, case, 10**9)
        else:
            todo = [tuple(i.get_offset() for i in b.get_selection_bounds()[-2:])] if b.get_has_selection() else []
            if not todo or not pick.places(b.get_text(*b.get_selection_bounds()[-2:], True), old, case) or todo[0][1] - todo[0][0] != len(old):
                return 0
        b.begin_user_action()
        for a, z in reversed(todo):
            i, j = b.get_iter_at_offset(a), b.get_iter_at_offset(z)
            b.delete(i, j)
            b.insert(i, new)
            n += 1
        b.end_user_action()
        if not everywhere:
            b.place_cursor(b.get_iter_at_offset(todo[0][0] + len(new)))
        return n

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
        return self.sizing(name, ctrl)


SOUND = {"mp3", "m4a", "ogg", "opus", "flac", "wav", "aac", "wma", "oga"}


def clock(t):
    return f"{int(t) // 60}:{int(t) % 60:02d}"


class Media(View):
    def __init__(self, win, path, _):
        super().__init__(win, path)
        self.video = Gtk.Video(autoplay=True, hexpand=True, vexpand=True)
        self.video.set_file(Gio.File.new_for_path(str(path)))
        s = self.video.get_media_stream()
        if s:
            s.connect("notify::error", lambda s, *_: s.get_error() and win.message("video-x-generic-symbolic", "This can't be played here", "Try another player.", path))
        self.widget, self.start = self.video, None
        reads = [("Copy the text in this frame", self.copy_words)] if pick.can_read() else []
        sound = kit.ext(path) in SOUND
        self.copies = self.file_copy() if sound else [("Copy this frame", self.copy), *reads, *self.file_copy()]
        self.extras = [] if sound else [("Save this frame as a picture…", self.save_frame)]
        self.extras += [("Repeat, or don't (L)", self.loop), ("Sound off, or on (M)", self.mute)]
        if shutil.which("ffmpeg"):
            self.extras += [("Cut out a part: it starts here", self.part_from), ("Cut out a part: it ends here…", self.part_to)] + ([] if sound else [("Save only the sound…", self.save_sound)])
        self.side = [button("media-seek-backward-symbolic", "5 seconds back (←)", lambda: self.jump(-5)), button("media-seek-forward-symbolic", "5 seconds on (→)", lambda: self.jump(5)),
                      button("view-fullscreen-symbolic", "Full screen (F11)", win.whole_screen)]

    def stream(self):
        return self.video.get_media_stream()

    def frame(self):
        """The picture on screen now, in the video's own size."""
        m = self.stream()
        w, h = (m.get_intrinsic_width(), m.get_intrinsic_height()) if m else (0, 0)
        if not w or not h:
            self.win.say("There is no picture to copy.")
            return None
        snap = Gtk.Snapshot()
        m.snapshot(snap, w, h)
        node = snap.to_node()
        return self.win.get_renderer().render_texture(node, rect(0, 0, w, h)) if node else None

    def copy(self):
        if t := self.frame():
            self.win.copy_picture(t, "This frame is copied")

    def copy_words(self):
        if t := self.frame():
            b = Gdk.pixbuf_get_from_texture(t)
            self.win.go(lambda: words_in(b), lambda w: self.win.copy_text(pick.said(w), f"{len(w)} {'word' if len(w) == 1 else 'words'} copied") if w else self.win.say("No words found in this frame."))

    def save_frame(self):
        if t := self.frame():
            self.win.ask_save(f"{self.path.stem} frame.png", lambda dst: self.win.write(dst, t.save_to_png_bytes().get_data()))

    def jump(self, seconds):
        if (m := self.stream()) and m.is_seekable():
            m.seek(int(max(0, min(m.get_timestamp() + seconds * 1_000_000, m.get_duration()))))

    def loop(self):
        if m := self.stream():
            m.set_loop(not m.get_loop())
            self.win.say("It repeats" if m.get_loop() else "It plays once")

    def mute(self):
        if m := self.stream():
            m.set_muted(not m.get_muted())
            self.win.say("Sound off" if m.get_muted() else "Sound on")

    def part_from(self):
        self.start = self.stream().get_timestamp() / 1e6 if self.stream() else 0
        self.win.say(f"The part starts at {clock(self.start)}. Go to its end, then choose “it ends here”.")

    def part_to(self):
        end, start = self.stream().get_timestamp() / 1e6 if self.stream() else 0, self.start or 0
        if end - start < .1:
            return self.win.say("The end must come after the start.")
        self.make(f"{self.path.stem} {clock(start)}-{clock(end)}".replace(":", ".") + self.path.suffix, ["-ss", f"{start:.3f}", "-i", str(self.path), "-t", f"{end - start:.3f}"])

    def save_sound(self):
        self.make(self.path.stem + ".mp3", ["-i", str(self.path), "-vn"])

    def make(self, name, how):
        def to(dst):
            def do():
                with tempfile.TemporaryDirectory(dir=self.win.app.temp()) as t:
                    out = Path(t) / ("out" + (dst.suffix or Path(name).suffix))
                    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *how, str(out)], capture_output=True)
                    if r.returncode or not out.exists() or not out.stat().st_size:
                        raise kit.Problem("That couldn't be saved. It may have no sound, or the ending of the name isn't known.")
                    shutil.move(out, dst)
                return dst
            self.win.say("Saving…")
            self.win.go(do, lambda p: self.win.done(f"Saved {shown(p.name)}", p))
        self.win.ask_save(name, to)

    def key(self, name, ctrl):
        if ctrl and name == "c":
            self.copy() if self.copies and self.copies[0][1] == self.copy else super().copy()
            return True
        do = {"space": lambda: self.stream() and self.stream().set_playing(not self.stream().get_playing()), "left": lambda: self.jump(-5), "right": lambda: self.jump(5), "m": self.mute, "l": self.loop, "f": self.win.whole_screen}.get(name) if not ctrl else None
        if do:
            do()
            return True

    def close(self):
        self.video.set_file(None)


# ── search ───────────────────────────────────────────────────────────────────
class Finder(Gtk.Revealer):
    """The search card: finds while you type, counts, steps through the hits and lists them with the words around."""

    def __init__(self, win):
        super().__init__(transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=160, halign=Gtk.Align.END, valign=Gtk.Align.START, can_target=False)
        self.win, self.hits, self.nth, self.run_no, self.timer, self.quiet = win, [], None, 0, 0, False
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["finder"], margin_top=10, margin_bottom=26, margin_start=24, margin_end=22, width_request=440)
        top = Gtk.Box(spacing=2)
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="Search")
        self.entry.connect("changed", lambda *_: self.quiet or self.soon(140))
        self.entry.connect("activate", lambda *_: self.step(1))
        self.count = Gtk.Label(css_classes=["count", "dim-label", "numeric"])
        self.case = Gtk.ToggleButton(label="Aa", tooltip_text="Capital letters matter", css_classes=["flat", "case"], valign=Gtk.Align.CENTER)
        self.case.connect("toggled", lambda *_: self.soon(1))
        self.up, self.down = button("go-up-symbolic", "Previous (Shift+Enter)", lambda: self.step(-1), css=["flat"]), button("go-down-symbolic", "Next (Enter)", lambda: self.step(1), css=["flat"])
        self.all = Gtk.ToggleButton(icon_name="view-list-symbolic", tooltip_text="Show every result", css_classes=["flat"], valign=Gtk.Align.CENTER)
        self.all.connect("toggled", lambda *_: self.fill())
        for w in (Gtk.Image(icon_name="system-search-symbolic", css_classes=["glass"]), self.entry, self.count, self.case, self.up, self.down, self.all, button("window-close-symbolic", "Close (Esc)", self.shut, css=["flat"])):
            w.set_valign(Gtk.Align.CENTER)
            top.append(w)
        card.append(top)
        self.new = Gtk.Entry(hexpand=True, placeholder_text="Replace with", css_classes=["line2"])
        self.new.connect("activate", lambda *_: self.swap(False))
        self.line2 = Gtk.Box(spacing=6, margin_top=6, margin_start=4, visible=False)
        for w in (self.new, button(label="Replace", do=lambda: self.swap(False), css=["flat", "wide"]), button(label="All", tip="Replace every one", do=lambda: self.swap(True), css=["flat", "wide"])):
            w.set_valign(Gtk.Align.CENTER)
            self.line2.append(w)
        card.append(self.line2)
        self.list = Gtk.ListBox(css_classes=["results"], activate_on_single_click=True)
        self.list.connect("row-activated", lambda _, r: self.show(r.get_index()))
        self.sheet = Gtk.ScrolledWindow(child=self.list, max_content_height=330, propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER, visible=False)
        card.append(self.sheet)
        self.set_child(card)
        self.tell()

    def open(self, swap=False):
        v = self.win.view
        if not v or not v.search:
            return
        self.line2.set_visible(isinstance(v, Editor) and not v.locked and (swap or self.line2.get_visible()))
        self.set_can_target(True)
        self.set_reveal_child(True)
        if words_ := getattr(v, "marked_line", lambda: "")():
            self.entry.set_text(words_)
        self.entry.grab_focus()
        self.entry.select_region(0, -1)
        self.soon(1)

    def shut(self, back=True):
        if not self.get_reveal_child():
            return
        self.set_reveal_child(False)
        self.set_can_target(False)
        self.run_no += 1
        self.hits, self.nth = [], None
        if self.win.view:
            self.win.view.unsearch()
            if back:
                self.win.to_view()

    def toggle(self):
        self.shut() if self.get_reveal_child() else self.open()

    def soon(self, ms, stay=False):
        if self.timer:
            GLib.source_remove(self.timer)

        def go():
            self.timer = 0
            self.look(stay)
            return False
        self.timer = GLib.timeout_add(ms, go)

    def again(self):
        """The file itself was changed: count anew, but leave the reader where they are."""
        if self.get_reveal_child():
            self.soon(250, True)

    def look(self, stay=False):
        v, text = self.win.view, self.entry.get_text()
        if not v or not self.get_reveal_child():
            return
        self.run_no += 1
        no = self.run_no
        if not text.strip():
            v.unsearch()
            self.hits, self.nth = [], None
            return self.tell()

        def done(hits):
            if no != self.run_no:
                return
            self.hits, self.nth = hits, None
            if hits and not stay:
                return self.show(v.first(), True)
            self.tell()
            self.fill()
        v.search(text, self.case.get_active(), done)

    def step(self, n):
        if self.timer:                              # Enter right after typing
            GLib.source_remove(self.timer)
            self.timer = 0
            return self.look()
        if self.hits:
            self.show((self.win.view.first() if self.nth is None else self.nth + n) % len(self.hits))

    def show(self, k, fresh=False):
        self.nth = k
        self.win.view.goto(k)
        self.tell()
        if fresh:
            self.fill()
        elif self.all.get_active() and (r := self.list.get_row_at_index(k)):
            self.list.select_row(r)

    def tell(self):
        n, typed = len(self.hits), bool(self.entry.get_text().strip())
        many = f"{n:,}" + "+" * (n >= 2000)
        self.count.set_label("" if not typed else "No results" if not n else f"{self.nth + 1:,} of {many}" if self.nth is not None else f"{many} found")
        (self.count.add_css_class if typed and not n else self.count.remove_css_class)("none")
        for w in (self.up, self.down, self.all):
            w.set_sensitive(n > 0)
        self.sheet.set_visible(self.all.get_active() and n > 0)

    def fill(self):
        self.tell()
        self.list.remove_all()
        if not self.all.get_active():
            return
        esc = GLib.markup_escape_text
        for where, before, it, after in self.hits[:300]:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            row.append(Gtk.Label(use_markup=True, label=f'<span alpha="75%">{esc(before)}</span><span weight="bold" foreground="{self.win.app.accent}">{esc(it)}</span><span alpha="75%">{esc(after)}</span>', xalign=0, ellipsize=Pango.EllipsizeMode.END, single_line_mode=True))
            if where:
                row.append(Gtk.Label(label=where, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["place"]))
            self.list.append(row)
        if self.nth is not None and (r := self.list.get_row_at_index(self.nth)):
            self.list.select_row(r)

    def swap(self, everywhere):
        v = self.win.view
        n = v.swap(self.entry.get_text(), self.new.get_text(), self.case.get_active(), everywhere) if isinstance(v, Editor) else 0
        if everywhere:
            self.win.say(f"{n:,} replaced. Ctrl+Z brings them back." if n else "Nothing found")
        else:
            self.soon(1)

    def key(self, name, focus, shift):
        mine = focus and focus.is_ancestor(self)
        if name == "escape":
            self.shut()
        elif mine and name in ("return", "kp_enter") and shift:
            self.step(-1)
        elif focus and focus.is_ancestor(self.entry) and name in ("up", "down"):
            self.step(1 if name == "down" else -1)
        else:
            return False
        return True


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
        self.tools, self.side = Gtk.Box(spacing=6), Gtk.Box(spacing=6)
        self.set_size_request(380, 300)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 780px"))
        narrow.add_setter(self.side, "visible", False)
        self.add_breakpoint(narrow)
        self.bar.pack_end(self.tools)
        self.magnifier = button("system-search-symbolic", "Search in this file (Ctrl+F)", lambda: self.finder.toggle())
        self.finder = Finder(self)
        self.body = Adw.Bin()
        over = Gtk.Overlay(child=self.body)
        over.add_overlay(self.finder)
        self.toasts = Adw.ToastOverlay(child=over)
        g = Gtk.GestureClick(button=3)
        g.connect("pressed", self.right_click)
        self.body.add_controller(g)
        self.frame = tv = Adw.ToolbarView(content=self.toasts)
        self.connect("notify::fullscreened", lambda *_: tv.set_reveal_top_bars(not self.is_fullscreen()))
        tv.add_top_bar(self.bar)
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
        self.finder.shut(False)
        self.view = view
        while w := self.tools.get_first_child():
            self.tools.remove(w)
        if view and view.copies:
            first, *more = view.copies
            name = Adw.ButtonContent(icon_name="edit-copy-symbolic", label="Copy")
            b = Adw.SplitButton(child=name, tooltip_text=f"{first[0]} (Ctrl+C)", dropdown_tooltip="More to copy", menu_model=self.items("copy", more)) if more else Gtk.Button(child=name, tooltip_text=f"{first[0]} (Ctrl+C)")
            b.connect("clicked", lambda *_: first[1]())
            self.tools.append(b)
        while w := self.side.get_first_child():
            self.side.remove(w)
        for t in view.side if view else ():
            self.side.append(t)
        self.tools.append(self.side)
        for t in view.tools if view else ():
            self.tools.append(t)
        if view and view.search:
            if p := self.magnifier.get_parent():
                p.remove(self.magnifier)
            self.tools.prepend(self.magnifier)

    # menus
    def items(self, group, items):
        """A menu of (words, what it does)."""
        m, g = Gio.Menu(), Gio.SimpleActionGroup()
        for i, (label, do) in enumerate(items):
            a = Gio.SimpleAction.new(f"n{i}", None)
            a.connect("activate", lambda *_a, do=do: do() and None)
            g.add_action(a)
            m.append(label, f"{group}.n{i}")
        self.insert_action_group(group, g)
        return m

    def fill_more(self, view=None):
        m = Gio.Menu()
        if view and view.extras:
            m.append_section(None, self.items("extra", view.extras))
        m.append_section(None, self.others)
        self.more.set_menu_model(m)

    def popup(self, widget, x, y, items):
        ok, q = widget.compute_point(self.body, Graphene.Point().init(x, y))
        pop = Gtk.PopoverMenu.new_from_model(self.items("here", items))
        pop.set_parent(self.body)
        pop.set_has_arrow(False), pop.set_halign(Gtk.Align.START)
        r = Gdk.Rectangle()
        r.x, r.y, r.width, r.height = int(q.x), int(q.y), 1, 1
        pop.set_pointing_to(r)
        pop.connect("closed", lambda p: GLib.timeout_add(400, lambda: p.unparent() and False or False))
        pop.popup()

    def right_click(self, _g, _n, x, y):
        v = self.view
        if v and v.copies:
            ok, q = self.body.compute_point(v.widget, Graphene.Point().init(x, y))
            v.pointed(q.x, q.y)
            self.popup(self.body, x, y, v.copies + v.extras)

    def whole_screen(self):
        self.unfullscreen() if self.is_fullscreen() else self.fullscreen()

    # the clipboard
    def clip(self, provider, told):
        self.get_clipboard().set_content(provider)
        self.say(told)

    def copy_text(self, text, told="Copied"):
        self.clip(Gdk.ContentProvider.new_union(self.plain(text)), told)

    @staticmethod
    def plain(text):
        b = GLib.Bytes.new(text.encode("utf-8", "replace"))         # the toolkit's own text/plain spells é and • out as codes
        return [Gdk.ContentProvider.new_for_bytes("text/plain;charset=utf-8", b), Gdk.ContentProvider.new_for_bytes("text/plain", b), Gdk.ContentProvider.new_for_value(text)]

    def copy_rich(self, html, text, told):
        """With its look for Word, mail and the like; plain for everything else."""
        self.clip(Gdk.ContentProvider.new_union([Gdk.ContentProvider.new_for_bytes("text/html", GLib.Bytes.new(html.encode())), *self.plain(text)]), told)

    def copy_picture(self, texture, told="Picture copied"):
        self.clip(Gdk.ContentProvider.new_for_value(GObject.Value(Gdk.Texture, texture)), told)       # said to be a texture, or nobody is offered a png

    def copy_file(self, path, told="File copied. Paste it into a folder or a chat."):
        f = Gio.File.new_for_path(str(path))
        self.clip(Gdk.ContentProvider.new_union([Gdk.ContentProvider.new_for_bytes("x-special/gnome-copied-files", GLib.Bytes.new(b"copy\n" + f.get_uri().encode())), Gdk.ContentProvider.new_for_value(Gdk.FileList.new_from_array([f]))]), told)

    # work that takes a moment
    def go(self, fn, done):
        self.busy(True)
        work(fn, lambda r: (self.busy(False), done(r)), lambda e: (self.busy(False), self.say(words(e))))

    def write(self, dst, data):
        self.go(lambda: kit.save_bytes(dst, data), lambda _: self.done(f"Saved {shown(dst.name)}", dst))

    def ask_swap(self):
        self.finder.open(True)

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
        self.others = m
        self.fill_more()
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
            self.fill_more(v)
            self.body.set_child(v.widget)
            self.named(v.path, v.note)
            self.to_view()
            if not self.inside:
                Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(str(path)).get_uri())
        self.put(None)
        self.body.set_child(None)
        GLib.timeout_add(350, lambda: self.path == path and not self.body.get_child() and self.spin.get_visible() and self.body.set_child(Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, width_request=56, height_request=56)) or False)
        work(lambda: load(path, kind, password), done, fail)

    def to_view(self):
        if v := self.view:
            (getattr(v, "grid", None) or getattr(v, "text", None) or v.widget).grab_focus()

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
        self.toasts.dismiss_all()
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def done(self, text, path):
        self.toasts.dismiss_all()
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
    def key(self, _c, val, _code, state):
        name, ctrl = (Gdk.keyval_name(val) or "").lower(), bool(state & Gdk.ModifierType.CONTROL_MASK)
        f, finding = self.get_focus(), self.finder.get_reveal_child()
        if finding and self.finder.key(name, f, bool(state & Gdk.ModifierType.SHIFT_MASK)):
            return True
        line = isinstance(f, Gtk.Text) or isinstance(f, Gtk.Label) and bool(chosen(f))
        if line and name == "c" and isinstance(f, Gtk.Text) and not chosen(f):
            line = False                            # nothing is marked in the search line: copy what the search found
        if ctrl and line and name in ("a", "c", "x", "v", "z"):
            return False                            # a line of text being typed, or words marked in a table, copy by themselves
        if ctrl and name == "o":
            self.ask_open()
        elif ctrl and name in ("w", "q"):
            self.close()
        elif name == "f11" and self.view:
            self.whole_screen()
        elif ctrl and name in ("f", "h") and self.view and self.view.search:
            self.finder.open(name == "h")
        elif name == "escape":
            if isinstance(f, Gtk.Text):
                return False
            if not (self.view and self.view.key(name, False)):
                if not self.is_fullscreen():
                    return False
                self.unfullscreen()
        elif self.view:
            typing = isinstance(f, Gtk.Text) or isinstance(self.view, Editor)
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
        if not self.holds_copy():
            self.tidy()
        self.hold()

        def leave():
            if self.holds_copy():                   # what was copied here can only be pasted while this runs
                return True
            self.tidy()
            self.rest = 0
            self.release()
            return False
        self.rest = GLib.timeout_add_seconds(300, leave)

    def holds_copy(self):
        return Gdk.Display.get_default().get_clipboard().is_local()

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
