pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// The microphone of the text lines: the words appear in the line while you
// speak. The backend listens (src/core/voice/live.py); it stops when this
// request ends, so closing a window also closes the microphone.
Singleton {
    id: root
    property var field: null                      // the line that is being spoken into
    property bool on: false
    property bool ending: false                   // the last words are being worked out
    property real level: 0
    property string problem: ""
    property string note: ""                      // what it waits for
    readonly property string hint: note || "Listening…"
    property string before: ""                    // what was in the line already
    signal finished(var field)

    function toggle(f) { if (on && field === f) stop(); else start(f) }
    function start(f) {
        if (!Aios.online) { problem = "The assistant is off"; return }
        if (proc.running) proc.running = false
        field = f; problem = ""; note = ""; ending = false
        before = f.text.trim() ? f.text.trim() + " " : ""
        on = true
        proc.command = ["curl", "-sN", "-H", Aios.authHeader, "-X", "POST", Aios.base + "/api/voice/live"]
        proc.running = true
        f.forceActiveFocus()
    }
    function stop() {                             // finish the sentence, then end
        if (!on || ending) return
        ending = true; level = 0
        Quickshell.execDetached(["curl", "-s", "-m", "5", "-H", Aios.authHeader, "-X", "POST", Aios.base + "/api/voice/live/stop"])
    }
    function cancel() { proc.running = false; on = false; ending = false; level = 0; field = null }

    function put(words) {
        if (!field) return
        field.text = before + words
        field.cursorPosition = field.text.length
    }
    Process {
        id: proc
        stdout: SplitParser {
            splitMarker: "\n\n"
            onRead: block => {
                const ev = Aios.parseSse(block)
                if (!ev || !root.on) return
                let v; try { v = JSON.parse(ev.data) } catch (e) { return }
                if (ev.event === "level") root.level = root.ending ? 0 : v
                else if (ev.event === "text") root.put(v)
                else if (ev.event === "note") root.note = v
                else if (ev.event === "error") root.problem = v
                else if (ev.event === "done") {
                    if (v) root.put(v); else if (!root.problem) root.problem = "Nothing was heard"
                }
            }
        }
        onExited: { const f = root.field; const was = root.on; root.on = false; root.ending = false; root.level = 0; if (was && f) root.finished(f) }
    }
    Connections { target: Shell; function onOverlayChanged() { if (root.on) root.cancel() } }
}
