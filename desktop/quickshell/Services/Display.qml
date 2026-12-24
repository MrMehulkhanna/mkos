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
                try {
                    const allMons = projJson ? JSON.parse(projJson) : []
                    const phys = allMons.filter(m => !String(m.name).startsWith("HEADLESS"))
                    const edp = phys.find(m => String(m.name).startsWith("eDP"))
                    const exts = phys.filter(m => m !== edp)
                    if (edp && edp.disabled) root.projectionMode = "second"
                    else if (exts.some(m => !m.disabled && m.mirrorOf && m.mirrorOf !== "none")) root.projectionMode = "duplicate"
                    else if (exts.length > 0 && exts.every(m => m.disabled)) root.projectionMode = "pc"
                    else root.projectionMode = "extend"

                    const byId = {}
                    for (const m of allMons) byId[String(m.id)] = m.name
                    const anchor = (edp && !edp.disabled) ? edp : (allMons.find(m => !m.disabled) || null)
                    const out = []
                    const sane = t => /^[A-Za-z0-9][A-Za-z0-9 ._+-]{2,}$/.test(t)
                    for (const ipc of allMons) {
                        if (ipc.disabled) continue
                        const e = byConn[ipc.name] || {}
                        const hypr = String(ipc.model || "")
                        const label = (sane(hypr) && !/^0x[0-9a-f]+$/i.test(hypr)) ? hypr
                            : (sane(e.model || "") ? e.model : ipc.name)
                        const mOf = (ipc.mirrorOf && ipc.mirrorOf !== "none") ? String(ipc.mirrorOf) : ""
                        out.push({
                            id: ipc.id, name: ipc.name, w: ipc.width, h: ipc.height,
                            refresh: Math.round(ipc.refreshRate || 0),
                            refreshExact: Math.round((ipc.refreshRate || 60) * 100) / 100,
                            scale: ipc.scale, x: ipc.x, y: ipc.y,
                            modes: ipc.availableModes || [],
                            focused: !!ipc.focused, description: ipc.description || "",
                            mirrorOf: mOf || "none", mirrorName: mOf ? (byId[mOf] || mOf) : "",
                            isPrimary: !!(anchor && ipc.name === anchor.name),
                            oled: !!e.oled, vendor: e.vendor || "", model: label, hdr_nits: e.hdr_nits || ""
                        })
                    }
                    root.probedOled = Object.keys(byConn).some(k => byConn[k].oled)
                    root.panels = out
                    root.refreshProbed = true
                } catch (err) {
                    root.probedOled = Object.keys(byConn).some(k => byConn[k].oled)
                    root.refreshProbed = true
                }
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
    // the times the settings page shows are worked out here, so the text can't drift from what runs
    function idleTimes() {
        const sleep = Settings.sleepTimeout > 0 ? Settings.sleepTimeout * 60 : 0
        return { sleep: sleep,
                 dim: sleep ? Math.max(30, Math.min(240, Math.round(sleep * 0.4))) : 240,
                 lock: sleep ? Math.max(60, Math.min(600, Math.round(sleep * 0.7))) : 600,
                 off: sleep ? Math.max(90, Math.min(sleep - 30, Math.round(sleep * 0.85))) : 660 }
    }
    function idleText(screenOff) {
        const t = idleTimes(), mins = s => s < 90 ? s + " s" : Math.round(s / 60) + " min"
        return "Dims after " + mins(t.dim) + ", locks after " + mins(t.lock)
             + (screenOff ? ", turns the screen off after " + mins(t.off) : "") + (t.sleep ? ", sleeps after " + mins(t.sleep) : ", never sleeps") + "."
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
        const isScreenOff = m === "screenoff"
        const { sleep: sleepSec, lock: lockSec, dim: dimSec, off: offSec } = idleTimes()

        let confLines = [
            "general {",
            "    lock_cmd = pidof hyprlock || hyprlock",
            "    before_sleep_cmd = loginctl lock-session",
            "    after_sleep_cmd = mkos-wake",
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

    // ── Projection & relative positioning ───────────────────────────────
    function relPositionOf(p) {
        if (!p) return "auto-right"
        if (p.mirrorOf && p.mirrorOf !== "none") return "mirror"
        const anchor = panels.find(m => m.isPrimary) || panels[0]
        if (!anchor || anchor.name === p.name) return "auto-right"
        const ah = Math.round(anchor.h / (anchor.scale || 1))
        if (p.x < anchor.x) return "auto-left"
        if (p.y < anchor.y) return "auto-up"
        if (p.y >= anchor.y + ah) return "auto-down"
        return "auto-right"
    }
    Process {
        id: placeProc
        onExited: { root.refresh(); Share.refreshScreens() }
    }
    function setPosition(name, dir) {
        placeProc.command = ["mkos-display", "place-rel", name, dir]
        placeProc.running = true
    }
    Process {
        id: projectProc
        onExited: { root.refresh(); Share.refreshScreens() }
    }
    function setProjection(mode) {
        // mode: "pc", "duplicate", "extend", "second"
        projectProc.command = ["mkos-display", "project", mode]
        projectProc.running = true
    }
    Connections {
        target: Hyprland
        function onRawEvent(ev) {
            if (ev.name === "monitoradded" || ev.name === "monitorremoved"
                || ev.name === "monitoraddedv2" || ev.name === "monitorremovedv2"
                || ev.name === "configreloaded") root.refresh()
        }
    }

    Component.onCompleted: { refresh(); refreshOledColor() }
}
