pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// What is on the home screen, and where. Kept in settings.json as a list of
//   { t: "app" | "file" | "dir" | "widget", id: desktop id, path or widget name, c: column, r: row }
// Only a pointer is kept: taking a file off the home screen never touches the file.
Singleton {
    id: root
    // (a list read back from settings.json is not a JavaScript array: Array.isArray says no)
    readonly property var items: Array.from(Settings.homeItems || [])
    readonly property var widgets: ({ clock: { name: "Clock", w: 2 }, weather: { name: "Weather", w: 2 }, system: { name: "System", w: 2 }, music: { name: "Now playing", w: 3 } })
    property int columns: 12                       // HomeLayer.qml says how many fit
    property int rows: 6
    property bool picking: false                   // the launcher is open to choose an app for here

    function span(it) { return it.t === "widget" && widgets[it.id] ? widgets[it.id].w : 1 }

    function fits(it, c, r, skip) {
        if (c < 0 || r < 0 || r >= rows || c + span(it) > columns) return false
        return !items.some((o, i) => i !== skip && o.r === r && o.c < c + span(it) && c < o.c + span(o))
    }
    // the asked place, else the nearest free one
    function place(it, c, r, skip) {
        let best = null, far = 1e9
        for (let y = 0; y < rows; y++) for (let x = 0; x < columns; x++) {
            const d = c < 0 ? x * rows + y : (x - c) * (x - c) + (y - r) * (y - r)      // no place asked: fill columns from the left
            if (d < far && fits(it, x, y, skip)) { far = d; best = { c: x, r: y } }
        }
        return best
    }
    function add(t, id, c, r) {
        if (!id || items.some(o => o.t === t && o.id === id) || (t === "app" && !entryFor(id)) || (t === "widget" && !widgets[id])) return false
        const it = { t, id }
        const p = place(it, c ?? -1, r ?? 0, -1)
        if (!p) return false
        Settings.homeItems = [...items, { t, id, c: p.c, r: p.r }]
        return true
    }
    function move(i, c, r) {
        const p = place(items[i], Math.max(0, c), Math.max(0, r), i)
        if (p) Settings.homeItems = items.map((o, k) => k === i ? { t: o.t, id: o.id, c: p.c, r: p.r } : o)
    }
    function remove(i) { Settings.homeItems = items.filter((_, k) => k !== i) }

    // files: a folder opens in the file manager and looks like one
    property var _at: ({ c: -1, r: 0 })
    function addPath(path, c, r) {
        _at = { c: c ?? -1, r: r ?? 0 }
        kind.command = ["bash", "-c", `p=$(realpath -- "$1") && { [ -d "$p" ] && printf 'dir\t%s' "$p" || { [ -f "$p" ] && printf 'file\t%s' "$p"; }; }`, "home", path]
        kind.running = true
    }
    function choose(dir, c, r) {
        _at = { c: c ?? -1, r: r ?? 0 }
        chooser.command = ["zenity", "--file-selection", "--title", dir ? "Folder for the home screen" : "File for the home screen", ...(dir ? ["--directory"] : [])]
        chooser.running = true
    }
    Process {
        id: kind
        stdout: StdioCollector {
            onStreamFinished: { const [t, ...p] = this.text.split("\t"); if (t && p.length) root.add(t, p.join("\t"), root._at.c, root._at.r) }
        }
    }
    Process {
        id: chooser
        stdout: StdioCollector { onStreamFinished: { const p = this.text.replace(/\n$/, ""); if (p) root.addPath(p, root._at.c, root._at.r) } }
    }

    function pickApp() { picking = true; Shell.open("launcher") }
    Connections { target: Shell; function onOverlayChanged() { if (Shell.overlay !== "launcher") root.picking = false } }

    function entryFor(id) {
        const all = DesktopEntries.applications.values          // re-evaluates once the entries are loaded
        return DesktopEntries.byId(id) || all.find(a => a.id === id) || null
    }
    function open(it) {
        if (it.t === "app") { const e = entryFor(it.id); if (e) Shell.start(e) }
        else if (it.t === "file" || it.t === "dir") Quickshell.execDetached(["xdg-open", it.id])
    }
}
