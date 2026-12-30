pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// System updates, with the terminal taken out of the loop.
//
// mkos-update used to be launched inside a kitty window, which meant the
// one operation most likely to need explaining happened in a place with no
// affordances: no progress, no way to tell finished from stuck, and a
// reboot requirement buried in scrollback.
Singleton {
    id: root

    property bool   running:  false
    property bool   finished: false
    property bool   failed:   false
    property string phase:    ""          // the current ==> heading
    property var    lines:    []          // what has been printed so far
    property bool   restartNeeded: false
    property string restartReason: ""
    property string currentCommit:   ""
    property string latestCommit:    ""
    property var    incomingCommits: []
    property bool   upToDate:        true
    property bool   checking:        false
    property bool   offline:         false      // GitHub could not be asked: neither up to date nor not
    property bool   live:            false      // from the install stick: nothing to update here
    property bool   looked:          false      // no answer yet, or none that could be read: never "up to date"

    readonly property string marker: "/var/lib/mkos/restart-required"

    function checkForUpdates() {
        if (!checkProc.running && !root.running) {
            root.checking = true
            checkProc.running = true
        }
    }

    Process {
        id: checkProc
        command: ["mkos-update", "--check-json"]
        stdout: StdioCollector {
            onStreamFinished: {
                root.checking = false
                try {
                    const parsed = JSON.parse(this.text.trim())
                    root.currentCommit = parsed.current || ""
                    root.latestCommit = parsed.latest || parsed.current || ""
                    root.incomingCommits = Array.isArray(parsed.incoming) ? parsed.incoming : []
                    root.offline = parsed.state === "offline"; root.live = parsed.state === "live"
                    root.upToDate = parsed.upToDate !== undefined ? parsed.upToDate : (root.incomingCommits.length === 0)
                    root.looked = true
                } catch (e) {
                    root.looked = false
                }
            }
        }
    }

    function checkRestart() { if (!restartProbe.running) restartProbe.running = true }
    Process {
        id: restartProbe
        command: ["bash", "-c", "cat /var/lib/mkos/restart-required 2>/dev/null || true"]
        stdout: StdioCollector {
            onStreamFinished: {
                const t = this.text.trim()
                root.restartNeeded = t !== ""
                root.restartReason = t
            }
        }
    }

    function start() {
        if (root.running) return
        root.running = true; root.finished = false; root.failed = false
        root.lines = []; root.phase = "Starting"
        News.done = false
        // Decide once, then run once. The obvious form —
        //   sudo -n mkos-update || mkos-update
        // can start the updater a second time while the first is still
        // going, and the two then deadlock on pacman's database lock: the
        // window sits on one phase forever with no error anywhere.
        proc.command = ["bash", "-c",
            // Ask whether *this command* may run passwordless — not `true`.
            // Installed PCs only allow mkos-update and a few tools, so
            // `sudo -n true` failed there, the update ran without admin
            // rights, and every step that writes to the system did nothing.
            "if sudo -n -l /usr/local/bin/mkos-update >/dev/null 2>&1; then exec sudo -n /usr/local/bin/mkos-update 2>&1; " +
            "else exec /usr/local/bin/mkos-update 2>&1; fi"]
        proc.running = true
    }

    function restartNow() { Quickshell.execDetached(["systemctl", "reboot"]) }
    function dismissRestart() {
        Quickshell.execDetached(["bash", "-c",
            "rm -f /var/lib/mkos/restart-required 2>/dev/null || sudo -n /usr/local/bin/mkos-update --dismiss-restart"])
        root.restartNeeded = false
    }

    Process {
        id: proc
        stdout: SplitParser {
            onRead: line => {
                const clean = line.replace(/\x1b\[[0-9;]*m/g, "")
                if (clean.trim() === "") return
                // ==> is the script's own section heading; surfacing it as a
                // phase is what turns a wall of output into progress
                const h = clean.match(/^\s*==>\s*(.+)$/)
                if (h) root.phase = h[1].trim()
                if (clean.indexOf("What is new is ready to read") >= 0) News.look()
                const l = root.lines.slice()
                l.push(clean)
                if (l.length > 400) l.shift()
                root.lines = l
            }
        }
        onExited: code => {
            root.running = false
            root.finished = true
            root.failed = code !== 0
            root.phase = code === 0 ? "done" : "failed"
            root.checkRestart()
            root.checkForUpdates()
        }
    }

    // ── a notice when a new version is out ─────────────────────────────
    // Soon after login and then every hour one small question to GitHub. The clock on the wall
    // counts, so a PC that slept looks soon after it wakes; without a
    // connection it tries again ten minutes later. A version that is not
    // installed is told again the next day, not before.
    property double lookedAt: 0
    readonly property int every: 3600 * 1000
    function look() { if (Settings.updateNotice && !root.running && !lookProc.running && !told.running) lookProc.running = true }
    Timer { interval: 90 * 1000; running: true; onTriggered: root.look() }
    Timer { interval: 10 * 60 * 1000; running: true; repeat: true; onTriggered: if (Date.now() - root.lookedAt >= root.every || Date.now() < root.lookedAt) root.look() }
    Process {
        id: lookProc
        // An older updater does not know this word and would start a whole update: then nothing is asked.
        // Nor while an update runs that was started somewhere else.
        command: ["bash", "-c", 'grep -q -- --check-new "$(command -v mkos-update)" || exit 0; systemctl is-active -q "mkos-update-*.service" && exit 0; exec mkos-update --check-new']
        stdout: StdioCollector {
            onStreamFinished: {
                const t = this.text.trim().split(" ")
                if (["new", "current", "live"].includes(t[0])) root.lookedAt = Date.now()
                if (t[0] !== "new" || !t[1] || root.running) return
                if (t[1] === Settings.updateTold && Date.now() - Settings.updateToldAt < 20 * 3600 * 1000) return
                Settings.updateTold = t[1]; Settings.updateToldAt = Date.now()
                told.running = true
                root.checkForUpdates()
            }
        }
    }
    Process {
        id: told
        command: ["timeout", "3600", "notify-send", "-a", "MKOS", "-i", "mkos-update", "-t", "0", "--wait", "--action=open=See the update",
                  "A new MKOS update is ready", "New features and fixes. It takes a few minutes, and you can keep working."]
        stdout: StdioCollector { onStreamFinished: if (this.text.trim() === "open") Shell.open("update") }
    }

    Component.onCompleted: {
        checkRestart()
        checkForUpdates()
    }
}
