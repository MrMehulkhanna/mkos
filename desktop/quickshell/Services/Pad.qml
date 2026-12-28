pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import "root:/Config"

// The touchpad as more than a pointer. A slide along its left or right edge
// changes the volume and the brightness, along the top it moves through the
// song; the top right corner, held, turns the whole pad into a control pad
// (windows/ControlPad.qml). The program mkos-pad reads the fingers and tells
// what they do in lines; what that means is decided here.
Singleton {
    id: root

    property bool here: false                    // there is a touchpad, and it can be read
    property bool denied: false                  // there is one, but this account may not read it
    property real padWidth: 125                  // millimetres
    property real padHeight: 72
    property bool on: false                      // the control pad is open
    property real hold: 0                        // 0..1 while a finger rests in the corner

    // what is being changed: "" | "volume" | "light" | "song". `target` is where
    // the finger wants it, `level` follows it smoothly and is what is applied.
    property string what: ""
    property real target: 0
    property real level: 0
    readonly property bool sliding: what !== ""

    signal edgeUsed(string what)                 // a slide along an edge began, also when there is no song to move through
    signal fingerDown(int n, real x, real y)     // on the control pad; 0..1 from the left and from the top
    signal fingerMoved(int n, real x, real y)
    signal fingerUp(int n)

    readonly property var player: Mpris.players.values.length
        ? (Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values[0]) : null
    readonly property bool canSeek: !!player && player.canSeek && player.lengthSupported && player.length > 1

    function open()   { if (here) tell("on"); else on = true }    // without a touchpad it is still there for the mouse
    function close()  { if (here) tell("off"); on = false }
    function toggle() { if (on) close(); else open() }

    // ── changing something ─────────────────────────────────────────────
    function now(which) {
        return which === "volume" ? (Audio.muted ? 0 : Audio.volume) : which === "light" ? Power.brightness
             : canSeek ? Math.max(0, Math.min(1, player.position / player.length)) : 0
    }
    function begin(which) {
        if (which === "song" && !canSeek || which === "volume" && !Audio.sink) return
        if (what) end()
        what = which
        level = target = _applied = now(which)
    }
    // d: 1 is the whole way. For the song it is a time, so that a long film doesn't jump by minutes.
    function by(d) {
        if (!what) return
        const low = what === "light" ? Power.minBrightness : 0
        target = Math.max(low, Math.min(1, target + (what === "song" ? d * Math.min(100, player ? player.length : 0) / Math.max(1, player ? player.length : 1) : d)))
    }
    function end() {
        if (!what) return
        const last = what
        level = target
        if (Math.abs(level - _applied) > 0.0005 || last === "light") _apply(true)
        what = ""
    }

    property real _applied: 0
    property real _wait: 0
    function _apply(last) {
        _applied = level
        if (what === "volume") Audio.setVolume(level)
        else if (what === "light") {
            // during the slide straight to the panel; at the end once through
            // mkos-brightness, which also knows the OLED's wide-colour mode
            if (last || !here) Power.setBrightness(level)
            else { Power.brightness = level; tell("light " + level.toFixed(4)) }
        }
        else if (what === "song" && canSeek) player.position = level * player.length
    }
    FrameAnimation {
        running: root.sliding
        onTriggered: {
            const t = Math.min(0.05, frameTime)
            const next = root.level + (root.target - root.level) * (1 - Math.exp(-t / 0.045))
            root.level = Math.abs(root.target - next) < 0.001 ? root.target : next
            root._wait += t
            if (Math.abs(root.level - root._applied) < 0.002 && root.level !== root.target || root.level === root._applied) return
            if (root._wait < (root.what === "song" ? 0.25 : 0.015)) return
            root._wait = 0
            root._apply(false)
        }
    }

    // ── the program that reads the fingers ─────────────────────────────
    function tell(line) { if (reader.running) reader.write(line + "\n") }
    function _options() {
        tell("edges " + (Settings.padEdges ? 1 : 0))
        tell("corner " + (Settings.padCorner ? 1 : 0))
    }
    Connections {
        target: Settings
        function onPadEdgesChanged() { root._options() }
        function onPadCornerChanged() { root._options() }
    }

    function _edge(side) { return side === "top" ? "song" : (side === "left") !== Settings.padSwap ? "volume" : "light" }
    function _heard(line) {
        const w = line.split(" ")
        switch (w[0]) {
            case "slide":
                if (w[2] === "begin") { begin(_edge(w[1])); edgeUsed(_edge(w[1])) }
                else if (w[2] === "end") end()
                else by(Number(w[2]) * Settings.padSpeed)
                break
            case "down": fingerDown(Number(w[1]), Number(w[2]), Number(w[3])); break
            case "move": fingerMoved(Number(w[1]), Number(w[2]), Number(w[3])); break
            case "up":   fingerUp(Number(w[1])); break
            case "hold": hold = Number(w[1]); if (hold >= 1) holdOver.restart(); break
            case "on":   on = true; break
            case "off":  on = false; end(); break
            case "pad":  here = true; denied = false; padWidth = Number(w[1]) || 125; padHeight = Number(w[2]) || 72; _options(); break
            case "none": here = denied = false; on = false; break
            case "denied": here = false; denied = true; break
        }
    }
    Timer { id: holdOver; interval: 260; onTriggered: root.hold = 0 }

    property int _ended: 0
    Process {
        id: reader
        command: ["mkos-pad"]
        running: true
        stdinEnabled: true
        stdout: SplitParser { onRead: line => root._heard(line.trim()) }
        onExited: {
            root.here = root.on = false
            root.hold = 0
            root.end()
            if (++root._ended <= 5) again.restart()      // it should never end by itself: try again, but not for ever
        }
    }
    Timer { id: again; interval: 5000; onTriggered: reader.running = true }

    // `quickshell ipc call pad toggle` (Super+Shift+P)
    IpcHandler {
        target: "pad"
        function toggle(): void { root.toggle() }
        function open(): void { root.open() }
        function close(): void { root.close() }
    }
}
