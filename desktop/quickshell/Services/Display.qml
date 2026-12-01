pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "root:/Config"

// Display + OLED care. Reads panel identity from EDID (Samsung ATNA = OLED),
// switches refresh rate live, and manages hypridle (burn-in protection).
Singleton {
    id: root

    property var panels: []          // [{name, w, h, refresh, scale, oled, vendor, model, hdr_nits}]
    property string projectionMode: "extend"
    property bool hypridleOn: false
    property bool refreshProbed: false

    function refresh() { if (!probe.running) probe.running = true; hypridleCheck() }

    // ── EDID + monitor probe ────────────────────────────────────────────
    Process {
        id: probe
        command: ["bash", "-c", `
for e in /sys/class/drm/card*-eDP-*/edid /sys/class/drm/card*-DP-*/edid /sys/class/drm/card*-HDMI-*/edid; do
  [ -f "$e" ] || continue
  conn=$(basename $(dirname "$e") | sed 's/^card[0-9]*-//')
  vendor=""; model=""; oled=0; nits=""
  if command -v edid-decode >/dev/null 2>&1; then
    dec=$(edid-decode "$e" 2>/dev/null)
    vendor=$(echo "$dec" | sed -n 's/.*Manufacturer: *//p' | head -1)
    model=$(echo "$dec" | sed -n 's/.*Display Product Name: .*//p' | head -1)
    nits=$(echo "$dec" | sed -n "s/.*max luminance: [0-9]* (\\([0-9.]*\\) cd.*/\\1/p" | head -1)
  fi
  raw=$(strings "$e" 2>/dev/null | head -1)
  # Samsung OLED panels start with ATNA; also treat SDC vendor + known prefixes
  case "$raw" in ATNA*) oled=1 ;; esac
  echo "PANEL|$conn|$vendor|$raw|$oled|$nits"
done
echo "PROJ|$(hyprctl -j monitors all 2>/dev/null | tr '\n' ' ')"`]
        stdout: StdioCollector {
            onStreamFinished: {
                const byConn = {}
                let projJson = ""
                for (const l of this.text.trim().split("\n")) {
                    if (l.startsWith("PROJ|")) { projJson = l.slice(5); continue }
                    if (!l.startsWith("PANEL|")) continue
                    const [, conn, vendor, raw, oled, nits] = l.split("|")
                    byConn[conn] = { vendor, model: raw, oled: oled === "1", hdr_nits: nits }
                }
                if (projJson) {
                    try {
                        const all = JSON.parse(projJson).filter(m => !String(m.name).startsWith("HEADLESS"))
                        const edp = all.find(m => String(m.name).startsWith("eDP"))
                        const exts = all.filter(m => m !== edp)
                        if (edp && edp.disabled) root.projectionMode = "second"
                        else if (exts.some(m => !m.disabled && m.mirrorOf && m.mirrorOf !== "none")) root.projectionMode = "duplicate"
                        else if (exts.length > 0 && exts.every(m => m.disabled)) root.projectionMode = "pc"
                        else root.projectionMode = "extend"
                    } catch (e) {}
                }
                const out = []
                for (const m of Hyprland.monitors.values) {
                    const ipc = m.lastIpcObject || {}
                    const e = byConn[m.name] || {}
                    // A readable name: the model Hyprland reports ("KG271 X1"),
                    // unless that is only a hex code ("0x4180"); then the first
                    // text in the EDID ("ATNA56AC02-1"), if it is real text —
                    // for some monitors that is binary noise like <"x*)% —
                    // and otherwise the connector.
                    const hypr = String(ipc.model || "")
                    const sane = t => /^[A-Za-z0-9][A-Za-z0-9 ._+-]{2,}$/.test(t)
                    const label = (sane(hypr) && !/^0x[0-9a-f]+$/i.test(hypr)) ? hypr
                        : (sane(e.model || "") ? e.model : m.name)
                    out.push({ name: m.name, w: m.width, h: m.height, refresh: Math.round(ipc.refreshRate || 0),
                               scale: m.scale, x: m.x, y: m.y, modes: ipc.availableModes || [],
                               oled: !!e.oled, vendor: e.vendor || "", model: label, hdr_nits: e.hdr_nits || "" })
                }
                // Record the EDID verdict on its own. panels is a join
                // against Hyprland.monitors, and if that list has not arrived
                // when the probe returns, the join is empty and hasOled was
                // stuck false for the session — hiding the OLED rows and
                // dropping the brightness floor to 1 % on a panel that needs 10.
                root.probedOled = Object.keys(byConn).some(k => byConn[k].oled)
                root.panels = out
                root.refreshProbed = true
            }
        }
    }

    readonly property var internal: {
        for (const p of panels) if (p.name.startsWith("eDP")) return p
        return panels.length ? panels[0] : null
    }
    property bool probedOled: false
    readonly property bool hasOled: probedOled || panels.some(p => p.oled)

    // ── OLED colour (mkos-display color) ─────────────────────────────
    // Hyprland drives outputs through the srgb preset at 8 bits unless told
    // otherwise; on a wide-gamut OLED that is the narrowest pipeline the
    // panel has. These are percentages because that is how the vendor tools
    // put it, and how the user thinks about it.
    property int  oledBrightPct: 100
    property int  oledSatPct:    100
    property bool oledWide:      false

    function refreshOledColor() { if (!oledProbe.running) oledProbe.running = true }
    Process {
        id: oledProbe
        command: ["bash", "-c",
            "hyprctl -j monitors | jq -r '[.[] | select(.name | startswith(\"eDP\"))][0] | \"\\(.sdrBrightness) \\(.sdrSaturation) \\(.colorManagementPreset)\"'"]
        stdout: StdioCollector {
            onStreamFinished: {
                const f = this.text.trim().split(/\s+/)
                if (f.length >= 3 && f[0] !== "null") {
                    root.oledBrightPct = Math.round(parseFloat(f[0]) * 100) || 100
                    root.oledSatPct    = Math.round(parseFloat(f[1]) * 100) || 100
                    root.oledWide      = f[2] === "wide"
                }
            }
        }
    }
    // Applying colour re-applies the whole monitor rule, which is a modeset
    // and a config-file rewrite. A slider emits moved() continuously while
    // it is dragged, so firing on every event meant dozens of modesets in a
    // second — the display reconfigures faster than it can settle, and
    // everything touching the panel (including the brightness slider) reads
    // garbage for as long as it lasts. Coalesce: move the numbers live so
    // the UI tracks the finger, apply once the drag has stopped.
    property int _pendingBright: -1
    property int _pendingSat: -1
    function setOledColor(brightPct, satPct) {
        root.oledBrightPct = brightPct
        root.oledSatPct    = satPct
        root._pendingBright = brightPct
        root._pendingSat    = satPct
        colorDebounce.restart()
    }
    Timer {
        id: colorDebounce
        interval: 350
        onTriggered: {
            if (root._pendingBright < 0 || colorSet.running) { if (colorSet.running) colorDebounce.restart(); return }
            colorSet.command = ["mkos-display", "color",
                                String(root._pendingBright), String(root._pendingSat)]
            root._pendingBright = -1; root._pendingSat = -1
            colorSet.running = true
        }
    }
    function setOledWide(on) {
        colorSet.command = on ? ["mkos-display", "color", String(root.oledBrightPct), String(root.oledSatPct)]
                              : ["mkos-display", "color", "off"]
        colorSet.running = true
        root.oledWide = on
    }
    Process {
        id: colorSet
        stderr: StdioCollector { onStreamFinished: if (this.text.trim()) console.warn("mkos-display color:", this.text.trim()) }
        onExited: oledLater.start()
    }
    Timer { id: oledLater; interval: 900; onTriggered: root.refreshOledColor() }

    // ── modes, refresh rate, scale: through mkos-display ──────────────
    // A change applies at once and goes back by itself after 15 s unless kept
    // (Settings shows "Keep these display settings?") — a mode the monitor
    // can't show never leaves it dark. Kept changes survive a restart.
    function setMode(name, mode, scale) {
        Quickshell.execDetached(["mkos-display", "set", name, mode].concat(scale !== undefined ? [String(scale)] : []))
        pendingPoll.restart(); refreshLater.start()
    }
    function setRefresh(name, hz) {
        const p = panels.find(x => x.name === name)
        if (!p) return
        const m = (p.modes || []).find(md => md.startsWith(`${p.w}x${p.h}@`) && Math.abs(parseFloat(md.split("@")[1]) - hz) < 0.6)
        setMode(name, m ? m.replace("Hz", "") : `${p.w}x${p.h}@${hz}`)
    }
    function setScale(name, scale) {
        const p = panels.find(x => x.name === name)
        if (!p) return
        setMode(name, `${p.w}x${p.h}@${p.refresh}`, scale)
    }
    // refresh rates this panel offers at its current resolution, e.g. [60, 120] or [60, 144, 165]
    function ratesOf(p) {
        if (!p) return []
        const rates = (p.modes || []).filter(m => m.startsWith(`${p.w}x${p.h}@`)).map(m => Math.round(parseFloat(m.split("@")[1])))
        return [...new Set(rates)].sort((a, b) => a - b)
    }
    property var pending: ({ pending: false })
    function keep()   { Quickshell.execDetached(["mkos-display", "keep"]); pending = { pending: false }; refreshLater.start() }
    function revert() { Quickshell.execDetached(["mkos-display", "revert"]); pending = { pending: false }; refreshLater.start() }
    property bool _sawPending: false
    property int _polls: 0
    Process {
        id: pendingProc
        command: ["mkos-display", "status"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.pending = JSON.parse(this.text) } catch (e) { return }
                if (root.pending.pending) root._sawPending = true
                else if (root._sawPending || root._polls <= 0) { pendingPoll.stop(); root._sawPending = false }
            }
        }
    }
    // polls only while a change waits to be kept (or for 20 s after one was made)
    Timer {
        id: pendingPoll; interval: 1000; repeat: true
        onRunningChanged: if (running) { root._polls = 20; root._sawPending = false }
        onTriggered: { root._polls--; if (!pendingProc.running) pendingProc.running = true }
    }
    Timer { id: refreshLater; interval: 700; onTriggered: root.refresh() }

    // ── idle: dim, lock, (screen off), suspend — via hypridle ────────
    function hypridleCheck() { if (!idleCheck.running) idleCheck.running = true }
    Process { id: idleCheck; command: ["bash", "-c", "pgrep -x hypridle >/dev/null && echo on || echo off"]
        stdout: StdioCollector { onStreamFinished: root.hypridleOn = this.text.trim() === "on" } }
    function setIdle(mode) {                  // off | oled | screenoff
        Settings.idleMode = mode
        applyIdle()
    }
    function applyIdle() {
        const m = Settings.idleMode
        const sleepMins = Settings.sleepTimeout
        if (m === "off" && sleepMins <= 0) {
            Quickshell.execDetached(["pkill", "-x", "hypridle"])
            root.hypridleOn = false
            careLater.start()
            return
        }
        const sleepSec = sleepMins > 0 ? sleepMins * 60 : 0
        const isScreenOff = m === "screenoff"
        const lockSec = sleepSec > 0 ? Math.max(60, Math.min(600, Math.round(sleepSec * 0.7))) : 600
        const dimSec = sleepSec > 0 ? Math.max(30, Math.min(240, Math.round(sleepSec * 0.4))) : 240
        const offSec = sleepSec > 0 ? Math.max(90, Math.min(sleepSec - 30, Math.round(sleepSec * 0.85))) : 660

        let confLines = [
            "general {",
            "    lock_cmd = pidof hyprlock || hyprlock",
            "    before_sleep_cmd = loginctl lock-session",
            "    after_sleep_cmd = hyprctl dispatch 'hl.dsp.dpms({action = \"on\"})'",
            "    ignore_dbus_inhibit = false",
            "}",
            "",
            "listener {",
            "    timeout = " + dimSec,
            "    on-timeout = mkos-brightness save 15",
            "    on-resume  = mkos-brightness restore",
            "}",
            "",
            "listener {",
            "    timeout = " + lockSec,
            "    on-timeout = pidof hyprlock || hyprlock",
            "}"
        ]
        if (isScreenOff) {
            confLines.push("")
            confLines.push("listener {")
            confLines.push("    timeout = " + offSec)
            confLines.push("    on-timeout = hyprctl dispatch 'hl.dsp.dpms({action = \"off\"})'")
            confLines.push("    on-resume  = hyprctl dispatch 'hl.dsp.dpms({action = \"on\"})'")
            confLines.push("}")
        }
        if (sleepSec > 0) {
            confLines.push("")
            confLines.push("listener {")
            confLines.push("    timeout = " + sleepSec)
            confLines.push("    on-timeout = systemctl suspend")
            confLines.push("}")
        }
        // The config contains single quotes (hyprctl dispatch '...'), so it can
        // never be pasted into a shell string: printf '<conf>' ends at the first
        // one and bash dies with a syntax error. execDetached swallowed it, so
        // Sleep-when-idle, Screen-off-when-idle and OLED care silently did
        // nothing. base64 has no quotes, so the text never meets the parser.
        const confText = confLines.join("\n")
        const b64 = Qt.btoa(confText)
        const cmd = 'set -e; RUN="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/mkos"; mkdir -p "$RUN"; '
                  + 'printf %s ' + b64 + ' | base64 -d > "$RUN/hypridle.conf"; '
                  + 'pkill -x hypridle 2>/dev/null || true; sleep 0.2; '
                  + 'setsid hypridle -c "$RUN/hypridle.conf" >/dev/null 2>&1 &'
        Quickshell.execDetached(["bash", "-c", cmd])
        root.hypridleOn = true
        careLater.start()
    }
    function setOledCare(on) { setIdle(on ? "oled" : "off") }
    Connections {
        target: Settings
        function onReadyChanged() { if (Settings.ready) root.applyIdle() }
        function onSleepTimeoutChanged() { if (Settings.ready) root.applyIdle() }
        function onIdleModeChanged() { if (Settings.ready) root.applyIdle() }
    }
    Timer { id: careLater; interval: 900; onTriggered: root.hypridleCheck() }

    // ── Projection (Super+P) ────────────────────────────────────────────
    Process {
        id: projectProc
        onExited: root.refresh()
    }
    function setProjection(mode) {
        // mode: "pc", "duplicate", "extend", "second"
        projectProc.command = ["mkos-display", "project", mode]
        projectProc.running = true
    }

    Component.onCompleted: { refresh(); refreshOledColor() }
}
