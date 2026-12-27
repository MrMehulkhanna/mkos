pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Power profiles (power-profiles-daemon), brightness, and session actions.
Singleton {
    id: root

    // ── power profile ──────────────────────────────────────────────────
    property string profile: "balanced"       // power-saver | balanced | performance
    readonly property var profiles: ["power-saver", "balanced", "performance"]

    function refreshProfile() { if (!profProc.running) profProc.running = true }
    function setProfile(p) {
        Quickshell.execDetached(["powerprofilesctl", "set", p])
        root.profile = p
        refreshLater.start()
    }
    Process {
        id: profProc
        command: ["powerprofilesctl", "get"]
        stdout: StdioCollector { onStreamFinished: { const t = this.text.trim(); if (t) root.profile = t } }
    }
    Timer { id: refreshLater; interval: 800; onTriggered: root.refreshProfile() }
    Component.onCompleted: refreshProfile()

    // ── brightness ─────────────────────────────────────────────────────
    property real brightness: 0.5              // 0..1
    // Floor for every brightness control. On an OLED panel 0 % switches it
    // fully black (it looks dead), so it keeps 10 %; other screens go to 1 %.
    readonly property real minBrightness: Display.hasOled ? 0.10 : 0.01
    property bool _settingBrightness: false
    function refreshBrightness() { if (!brtProc.running) brtProc.running = true }
    function setBrightness(v) {
        v = Math.max(root.minBrightness, Math.min(1, v))
        root.brightness = v
        if (!brtSet.running) {
            // String(): Process.command is a list of strings, and a bare
            // number is not one. Everywhere else in the shell that passes a
            // number does String(...) — this was the one place that did not.
            brtSet.command = ["env", "MKOS_QUIET=1", "mkos-brightness", "set", String(Math.round(v * 100))]
            brtSet.running = true
        } else _pendingBrt = v
    }
    property real _pendingBrt: -1
    Process {
        id: brtSet
        // A brightness set that fails should say so. Silently swallowing it
        // is how a dead slider looked like a mystery instead of a bug.
        stderr: StdioCollector {
            onStreamFinished: if (this.text.trim()) console.warn("mkos-brightness:", this.text.trim())
        }
        onExited: code => {
            if (code !== 0) console.warn("mkos-brightness set failed, exit", code)
            if (root._pendingBrt >= 0) { const v = root._pendingBrt; root._pendingBrt = -1; root.setBrightness(v) }
        }
    }
    Process {
        id: brtProc
        command: ["bash", "-c", "mkos-brightness get | tr -d %"]
        stdout: StdioCollector { onStreamFinished: { const v = parseInt(this.text.trim()); if (!isNaN(v)) root.brightness = v / 100 } }
    }
    // the brightness keys go through mkos-brightness, which leaves the new level
    // here for the display on the screen (windows/LevelOsd.qml)
    signal brightnessKey()
    property bool _keyed: false                 // the file changed; the first look at it is no key
    Process {
        running: true
        command: ["bash", "-c", 'mkdir -p "$1" && { [ -e "$1/brightness" ] || : > "$1/brightness"; }', "level", Quickshell.env("XDG_RUNTIME_DIR") + "/mkos"]
        onExited: levelFile.reload()
    }
    FileView {
        id: levelFile
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/mkos/brightness"
        watchChanges: true
        printErrors: false
        onFileChanged: { root._keyed = true; reload() }
        onLoaded: {
            const v = parseInt(text())
            if (root._keyed && v > 0) { root.brightness = v / 100; root._keyed = false; root.brightnessKey() }
        }
    }
    Component.onDestruction: {}
    Timer { interval: 15000; running: true; repeat: true; triggeredOnStart: true; onTriggered: root.refreshBrightness() }

    // ── session ────────────────────────────────────────────────────────
    function lock()     { Quickshell.execDetached(["hyprlock"]) }
    function suspend()  { Quickshell.execDetached(["systemctl", "suspend"]) }
    function logout()   { Quickshell.execDetached(["hyprctl", "dispatch", "hl.dsp.exit()"]) }
    function reboot()   { Quickshell.execDetached(["systemctl", "reboot"]) }
    function poweroff() { Quickshell.execDetached(["systemctl", "poweroff"]) }
}
