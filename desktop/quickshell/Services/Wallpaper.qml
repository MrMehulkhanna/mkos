pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Services.UPower
import "root:/Config"

// Wallpapers: stills (hyprpaper) and live videos (mpvpaper), both driven
// through `mkos-wallpaper`, which keeps the choice in
// ~/.config/mkos/wallpaper.state. This service lists what's available,
// mirrors that state for the Settings window, restores it at login, repairs
// the live wallpaper when a monitor is plugged in, and — unless the user opts
// out — shows the still image instead of the video while on battery.
Singleton {
    id: root

    readonly property string dir: Quickshell.env("HOME") + "/.local/share/wallpapers"
    readonly property string thumbDir: Quickshell.env("HOME") + "/.cache/mkos/wallpaper-thumbs"
    readonly property string stateFile: Quickshell.env("HOME") + "/.config/mkos/wallpaper.state"

    property var files: []            // still images
    property var videos: []           // [{ path, thumb }] — only ones ffmpeg could read
    property bool liveSupported: false

    // mirrored from the state file
    property string mode: "still"
    property string still: ""
    property string live: ""
    readonly property bool isLive: mode === "live" && live !== ""
    // may the video play right now? (on battery only if the user allows it)
    readonly property bool liveAllowed: !UPower.onBattery || Settings.liveOnBattery
    readonly property bool liveSuspended: isLive && !liveAllowed
    // a still that was deleted from the folder falls back to one that exists
    readonly property string current: isLive ? live
        : files.indexOf(still) >= 0 ? still
        : files.indexOf(Settings.wallpaper) >= 0 ? Settings.wallpaper
        : (files.find(f => f.endsWith("/mk-contour-ember.jpg")) || files[0] || still || Settings.wallpaper)

    // ── the Blender scenes (tools/blender-wallpapers.py), and the colour that belongs to each ──
    readonly property var scenes: ({ terraces: "#ff9166", pins: "#6ea8ff", ribbons: "#a78bff", silk: "#5fd6a8", dunes: "#f59a5b", city: "#ffb68a",
                                     glass: "#f0688a", beads: "#5fd9cf", moon: "#a9b8e8", monolith: "#ff8d74", peaks: "#ff9d80", clouds: "#f2a3bd",
                                     rain: "#7fb6e6", palms: "#f2a58a", floes: "#79cbe0", lanterns: "#ff9468", forest: "#8fc7c0", folds: "#ff7f8c",
                                     rings: "#a3b6f2", weave: "#58c1a6", bubbles: "#93a6ff", dahlia: "#ff7a70", arches: "#ffa27a", atoll: "#5cc8e8",
                                     cabin: "#ffb070", swell: "#f58aa8", keys: "#ff9a88", paint: "#57c5c9", meadow: "#8bd06c", balloons: "#ff9079" })
    function sceneOf(p) { const m = /\/(?:live-)?mk-([a-z]+)\.(?:jpg|mp4)$/.exec(p || ""); return m && scenes[m[1]] ? m[1] : "" }
    // one tile for each wallpaper: a scene that can move is listed with the live ones only, the scenes first
    readonly property var liveFiles: videos.filter(v => sceneOf(v.path)).sort((a, b) => Object.keys(scenes).indexOf(sceneOf(a.path)) - Object.keys(scenes).indexOf(sceneOf(b.path)))
                                           .concat(videos.filter(v => !sceneOf(v.path)))
    readonly property var stillFiles: files.filter(f => !sceneOf(f) || !liveSupported || !videos.some(v => sceneOf(v.path) === sceneOf(f)))
                                           .sort((a, b) => (sceneOf(b) !== "") - (sceneOf(a) !== "") || Object.keys(scenes).indexOf(sceneOf(a)) - Object.keys(scenes).indexOf(sceneOf(b)))

    // ── accent from the wallpaper (Settings › Appearance) ──────────────────
    // Any other picture is asked for its liveliest colour, made light enough for
    // dark text on it. A grey one has none: then the profile's colour is used.
    readonly property bool wantsAccent: Settings.ready && Settings.accent === "wallpaper"
    readonly property string face: !isLive ? current : sceneOf(live) ? live : ((videos.find(v => v.path === live) || {}).thumb || "")
    // a still picture of whatever is on the screen now
    readonly property string picture: !isLive ? current : ((videos.find(v => v.path === live) || {}).thumb || "")
    ColorQuantizer {
        id: quant
        depth: 4; rescaleSize: 64
        source: root.wantsAccent && root.face && !root.sceneOf(root.face) ? "file://" + root.face.split("/").map(encodeURIComponent).join("/") : ""
        onColorsChanged: root.takeAccent()
    }
    onFaceChanged: takeAccent()
    onWantsAccentChanged: takeAccent()
    function takeAccent() {
        if (!wantsAccent || !face) return
        const scene = sceneOf(face)
        if (!scene && !quant.colors.length) return          // still looking at the picture
        const c = scene ? scenes[scene] : lively(quant.colors)
        if (Settings.wallpaperAccent !== c) Settings.wallpaperAccent = c
    }
    function lively(colors) {
        let best = null, top = 0
        for (const c of colors) {
            const s = c.hsvSaturation * (0.25 + c.hsvValue)
            if (c.hsvSaturation > 0.15 && c.hsvValue > 0.12 && s > top) { best = c; top = s }
        }
        return best ? String(Qt.hsla(best.hslHue, Math.max(0.6, Math.min(0.9, best.hslSaturation)), Math.max(0.68, Math.min(0.78, best.hslLightness)), 1)) : ""
    }

    function refresh() { if (!scan.running) scan.running = true }
    // "live-mk-contour-ember.mp4" -> "Contour Ember"
    function niceName(p) {
        if (!p) return ""
        return p.split("/").pop().replace(/\.[^.]+$/, "").replace(/^(live-)?mk-/, "")
                .split(/[-_]+/).filter(w => w).map(w => w[0].toUpperCase() + w.slice(1)).join(" ")
    }
    Process {
        id: scan
        command: ["bash", "-c", `
            d=$1 t=$2; mkdir -p "$d" "$t"
            command -v mpvpaper >/dev/null && echo M
            find "$d" -maxdepth 1 -type f \\( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \\) | sort | sed 's/^/S\\t/'
            find "$d" -maxdepth 2 -type f \\( -iname '*.mp4' -o -iname '*.webm' -o -iname '*.mkv' -o -iname '*.mov' \\) | sort |
            while IFS= read -r v; do
                th="$t/$(printf '%s' "$v" | md5sum | cut -c1-16).jpg"
                if [ ! -s "$th" ] || [ "$v" -nt "$th" ]; then
                    ffmpeg -v error -y -ss 1 -i "$v" -frames:v 1 -vf scale=400:-2 "$th" </dev/null >/dev/null 2>&1 || rm -f "$th"
                fi
                [ -s "$th" ] && printf 'L\\t%s\\t%s\\n' "$v" "$th"
            done`, "wallpaper-scan", root.dir, root.thumbDir]
        stdout: StdioCollector {
            onStreamFinished: {
                const stills = [], vids = []
                let mpv = false
                for (const line of this.text.split("\n")) {
                    const f = line.split("\t")
                    if (f[0] === "M") mpv = true
                    else if (f[0] === "S" && f[1]) stills.push(f[1])
                    else if (f[0] === "L" && f[1]) vids.push({ path: f[1], thumb: f[2] || "" })
                }
                root.files = stills
                root.videos = vids
                root.liveSupported = mpv
            }
        }
    }

    FileView {
        id: stateView
        path: root.stateFile
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.parseState(text())
        onLoadFailed: root.parseState("")
    }
    function parseState(t) {
        const get = k => { const m = t.match(new RegExp("^" + k + "=(.*)$", "m")); return m ? m[1] : "" }
        root.live = get("live")
        root.still = get("still")
        root.mode = get("mode") || (root.live ? "live" : "still")
    }

    // ── actions ────────────────────────────────────────────────────────────
    function apply(path) {                       // still image
        if (!path) return
        Settings.wallpaper = path
        run(["still", path])
    }
    function applyLive(path) {
        if (!path) return
        if (liveAllowed) { run(["live", path]); return }
        run(["live", path, "--save-only"])
        Notifs.notify("Live wallpaper saved", "You're on battery, so the still image stays for now — the video plays when you plug in. (Settings › Wallpaper › Play on battery)")
    }
    function stopLive() { run(["stop"]) }

    property var queued: null
    function run(args) {
        if (cmd.running) { queued = args; return }
        cmd.command = ["mkos-wallpaper"].concat(args)
        cmd.running = true
    }
    Process {
        id: cmd
        stderr: StdioCollector { id: cmdErr }
        onExited: code => {
            stateView.reload()
            if (code !== 0 && cmdErr.text.trim()) Notifs.notify("Wallpaper", cmdErr.text.trim())
            if (root.queued) { const next = root.queued; root.queued = null; root.run(next) }
        }
    }

    // ── login: once settings are known, put the saved wallpaper back ───────
    // (a still chosen before the state file existed is carried over once)
    property bool started: false
    function start() {
        if (started || !Settings.ready) return
        started = true
        startProc.command = ["bash", "-c",
            `s=$1 f=$2
             if [ -n "$s" ] && ! grep -qs '^still=' "$f"; then mkdir -p "$(dirname "$f")"; echo "still=$s" >> "$f"; fi
             exec mkos-wallpaper "$3"`, "wallpaper-start", Settings.wallpaper, root.stateFile, root.liveAllowed ? "restore" : "suspend"]
        startProc.running = true
    }
    Process { id: startProc; onExited: stateView.reload() }
    Connections { target: Settings; function onReadyChanged() { root.start() } }

    // a monitor that appears later gets the live wallpaper too
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name === "monitoradded" || event.name === "monitoraddedv2") hotplug.restart()
        }
    }
    Timer { id: hotplug; interval: 2000; onTriggered: root.sync() }

    // plugging in / unplugging the charger switches video <-> still
    function sync() { if (root.isLive) root.run([root.liveAllowed ? "restore" : "suspend"]) }
    onLiveAllowedChanged: if (started) sync()

    IpcHandler {
        target: "wallpaper"
        function set(path: string): void { root.apply(path) }
        function live(path: string): void { root.applyLive(path) }
        function stop(): void { root.stopLive() }
    }

    Component.onCompleted: { refresh(); start() }
}
