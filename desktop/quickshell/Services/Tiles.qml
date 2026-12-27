pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland

// The windows in front as tiles, and the lines between them: what the split
// gauge in the top bar and the Arrange panel show and move.
Singleton {
    id: root

    readonly property var monitor: Hyprland.focusedMonitor
    readonly property int workspace: monitor && monitor.activeWorkspace ? monitor.activeWorkspace.id : -1
    readonly property var activeWindow: {
        const t = Hyprland.activeToplevel || Hyprland.toplevels.values.find(t => t.wayland && t.wayland.activated)
        if (t && t.workspace && t.workspace.id === workspace) return t
        const last = here.slice().sort((a, b) => ((a.top.lastIpcObject || {}).focusHistoryID ?? 99) - ((b.top.lastIpcObject || {}).focusHistoryID ?? 99))[0]
        return last ? last.top : null
    }
    // taken in one go, after all of them were updated: with one window already moved and
    // its neighbour not yet, there would be no line between them for a moment
    property var here: []
    readonly property var news: Hyprland.toplevels.values.map(t => [t.lastIpcObject, t.workspace, t.title, workspace])
    onNewsChanged: Qt.callLater(take)
    function take() {
        here = Hyprland.toplevels.values.filter(t => t.workspace && t.workspace.id === workspace && t.lastIpcObject && t.lastIpcObject.size)
            .map(t => {
                const o = t.lastIpcObject
                return { top: t, address: address(t), app: o.class || "", title: t.title || o.class || "", x: o.at[0], y: o.at[1], w: o.size[0], h: o.size[1],
                         floating: !!o.floating, hidden: !!o.hidden, big: (o.fullscreen || 0) > 0 }
            }).filter(t => !t.hidden)
    }
    // one window over all the others: there is no line to move
    readonly property bool covered: here.some(t => t.big)
    readonly property var tiles: here.filter(t => !t.floating)
    readonly property var lines: covered ? [] : between(tiles)
    readonly property var area: {
        const m = monitor && monitor.lastIpcObject
        if (!m || !m.width) return { x: 0, y: 0, w: 1920, h: 1080 }
        const s = m.scale || 1, turned = (m.transform || 0) % 2, r = m.reserved || [0, 0, 0, 0]
        return { x: m.x + r[0], y: m.y + r[1], w: (turned ? m.height : m.width) / s - r[0] - r[2], h: (turned ? m.width : m.height) / s - r[1] - r[3] }
    }
    // the line a plain "make this one bigger" is about: beside the window in use, the longest one
    readonly property var line: {
        const active = address(activeWindow)
        const near = lines.filter(l => [...l.before, ...l.after].some(t => t.address === active))
        return (near.length ? near : lines).slice().sort((a, b) => (b.across - a.across) || (b.to - b.from) - (a.to - a.from))[0] || null
    }

    function address(t) { return !t ? "" : t.address.startsWith("0x") ? t.address : "0x" + t.address }
    function key(l) { return l ? (l.across ? "|" : "-") + l.before.map(t => t.address).sort().join() + "/" + l.after.map(t => t.address).sort().join() : "" }

    // Where two tiles touch there is a line; pieces of the same line are one.
    function between(ts) {
        const out = []
        const add = (across, pos, from, to, a, b) => {
            const l = out.find(l => l.across === across && Math.abs(l.pos - pos) < 5 && from <= l.to + 40 && to >= l.from - 40)
            if (!l) { out.push({ across, pos, from, to, before: [a], after: [b] }); return }
            l.from = Math.min(l.from, from); l.to = Math.max(l.to, to)
            if (!l.before.includes(a)) l.before.push(a)
            if (!l.after.includes(b)) l.after.push(b)
        }
        for (const a of ts) for (const b of ts) {
            if (a === b) continue
            let gap = b.x - a.x - a.w, from = Math.max(a.y, b.y), to = Math.min(a.y + a.h, b.y + b.h)
            if (gap > -3 && gap < 60 && to - from > 30) add(true, a.x + a.w + gap / 2, from, to, a, b)
            gap = b.y - a.y - a.h; from = Math.max(a.x, b.x); to = Math.min(a.x + a.w, b.x + b.w)
            if (gap > -3 && gap < 60 && to - from > 30) add(false, a.y + a.h + gap / 2, from, to, a, b)
        }
        for (const l of out) {
            l.lo = l.across ? Math.min(...l.before.map(t => t.x)) : Math.min(...l.before.map(t => t.y))
            l.hi = l.across ? Math.max(...l.after.map(t => t.x + t.w)) : Math.max(...l.after.map(t => t.y + t.h))
            l.share = (l.pos - l.lo) / Math.max(1, l.hi - l.lo)
        }
        return out
    }

    // The window to size so that this line moves and no other: one that has the line for
    // itself, and no line of the same kind on its far side.
    function holder(l) {
        const alone = [l.before, l.after].filter(s => s.length === 1).map(s => s[0])
        const free = alone.find(t => !lines.some(o => key(o) !== key(l) && o.across === l.across && [...o.before, ...o.after].some(x => x.address === t.address)))
        return free || alone[0] || l.before[0]
    }
    function send(lua) { Hyprland.dispatch(lua) }
    function pull(px) {
        if (px) send(`hl.dsp.window.resize({ x = ${grip.across ? px : 0}, y = ${grip.across ? 0 : px}, relative = true, window = "address:${grip.by}" })`)
    }

    // ── moving a line, following a hand ───────────────────────────────────
    property string held: ""                    // the line being moved
    property var grip: ({})                     // what it was when it was taken: its ends, and the window to size
    property real wanted: 0                     // where it should be, in screen pixels
    property real sent: 0                       // where it is, as far as what was sent goes
    readonly property var heldLine: held ? lines.find(l => key(l) === held) || null : null
    readonly property var stops: [1 / 4, 1 / 3, 1 / 2, 2 / 3, 3 / 4]
    function hold(l) {
        if (!l) return
        settle.stop(); check.stop()
        grip = { across: l.across, lo: l.lo, hi: l.hi, by: holder(l).address }
        held = key(l); sent = wanted = l.pos
    }
    function moveTo(pos, exact) {
        if (!held) return
        const l = grip, span = l.hi - l.lo, least = Math.min(180, span * 0.2)
        let p = Math.max(l.lo + least, Math.min(l.hi - least, pos))
        if (!exact) for (const s of stops) if (Math.abs(l.lo + s * span - p) < 7) p = l.lo + s * span     // lightly magnetic
        wanted = Math.round(p)
        if (!follow.running) { follow.step(); follow.start() }
    }
    function release() { if (held) settle.restart() }
    function shareTo(l, share) { if (!l) return; hold(l); moveTo(l.lo + share * (l.hi - l.lo), true); release() }
    function nudge(share) { const l = heldLine || line; if (!l) return; if (!held) hold(l); moveTo(wanted + share * (l.hi - l.lo), true); release() }
    Timer {
        id: follow
        interval: 16; repeat: true
        function step() {
            const d = Math.round(root.wanted - root.sent)
            if (!d || !root.held) { stop(); return }
            root.pull(d)
            root.sent += d
            Hyprland.refreshToplevels()
        }
        onTriggered: step()
    }
    // when the hand lets go: look where the line really is, and put right what is left
    Timer { id: settle; interval: 90; onTriggered: { Hyprland.refreshToplevels(); check.restart() } }
    Timer { id: check; interval: 60; onTriggered: {
        const l = root.heldLine, off = l ? Math.round(root.wanted - l.pos) : 0
        if (Math.abs(off) > 1 && Math.abs(off) < 60) { root.pull(off); Hyprland.refreshToplevels() }
        root.held = "" } }

    // ── the rest ──────────────────────────────────────────────────────────
    function swap(a, b) { if (a && b && a !== b) { send(`hl.dsp.window.swap({ target = "address:${b}", window = "address:${a}" })`); refresh() } }
    function swapSides(l) { if (l) swap(l.before.length === 1 ? l.before[0].address : l.before[0].address, l.after[0].address) }
    function iconOf(app) {
        const e = DesktopEntries.byId(app) || DesktopEntries.heuristicLookup(app)
        return Quickshell.iconPath(e && e.icon ? e.icon : app, true)
    }
    function nameOf(app) { const e = DesktopEntries.byId(app) || DesktopEntries.heuristicLookup(app); return e ? e.name : app }
    function focus(a) { send(`hl.dsp.focus({ window = "address:${a}" })`) }
    function win(...args) { Quickshell.execDetached(["mkos-win", ...args]); refresh() }

    function refresh() { soon.restart(); later.restart() }
    Timer { id: soon; interval: 40; onTriggered: { Hyprland.refreshToplevels(); Hyprland.refreshMonitors() } }
    Timer { id: later; interval: 420; onTriggered: Hyprland.refreshToplevels() }
    Connections {
        target: Hyprland
        function onRawEvent(e) {
            if (/^(openwindow|closewindow|movewindow|activewindow|changefloatingmode|fullscreen|workspace|focusedmon|moveworkspace|togglegroup)$/.test(e.name)) root.refresh()
        }
    }
    Component.onCompleted: refresh()
}
