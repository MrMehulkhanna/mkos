pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "root:/Config"

// Global UI state: which overlay is open, which screen overlays appear on,
// and the IPC entry points Hyprland keybinds use.
Singleton {
    id: root

    // "" | "launcher" | "cc" | "ai" | "settings"
    property string overlay: ""
    property string settingsSection: "General"
    // the pages of Settings; `words` is what else people type to find one (launcher)
    // `tint` is a colour of the theme and marks a family of pages; `about` stands under the page's title
    readonly property var settingsPages: [
        { id: "General", icon: "info", tint: "blue", about: "This PC, updates and start-up", words: "about system version update" },
        { id: "Date & Time", icon: "clock", tint: "blue", about: "Time zone and how the clock looks", words: "clock timezone calendar" },
        { id: "Profiles", icon: "user", tint: "blue", about: "One click sets colours, bar and performance for what you are doing", words: "" },
        { id: "Health", icon: "pulse", tint: "blue", about: "Checks this PC and fixes what it can", words: "doctor check problems" },
        { id: "Appearance", icon: "eye", tint: "purple", about: "Colour, glass and motion", words: "accent colour color theme transparency motion animation glass" },
        { id: "Wallpaper", icon: "image", tint: "purple", about: "Still and live pictures for the desktop", words: "background picture live" },
        { id: "Dock", icon: "dock", tint: "purple", about: "Size, place and the apps in it", words: "apps bar" },
        { id: "Windows", icon: "layers", tint: "purple", about: "Gaps, corners, snapping and focus", words: "tiling layout gaps border snap" },
        { id: "Shortcuts", icon: "keyboard", tint: "purple", about: "Every key and gesture, searchable", words: "keyboard keys bindings" },
        { id: "Display", icon: "monitor", tint: "teal", about: "Screens, brightness, scale and night light", words: "screen monitor resolution refresh scale brightness hdmi" },
        { id: "Audio", icon: "volume-high", tint: "teal", about: "Volume, speakers and microphones", words: "sound volume speaker microphone" },
        { id: "Touchpad & Mouse", icon: "touchpad", tint: "teal", about: "Pointer, gestures, and volume at your fingertips", words: "pointer scroll gesture tap volume brightness music control pad edges slide tutorial" },
        { id: "Power", icon: "bolt", tint: "teal", about: "Battery, performance and sleep", words: "battery saver sleep nvidia" },
        { id: "Network", icon: "wifi", tint: "green", about: "Wi-Fi and hotspot", words: "wifi wi-fi internet hotspot vpn" },
        { id: "Bluetooth", icon: "bluetooth", tint: "green", about: "Headphones, keyboards and other devices", words: "headphones pair" },
        { id: "Screen share", icon: "cast", tint: "green", about: "Use another PC as a second screen", words: "second laptop extend cable" },
        { id: "AI", icon: "sparkle", tint: "yellow", about: "Models that run on this PC, for the jobs you want done", words: "model assistant download uncensored image video generation analysis" },
    ]
    property string activityInitialView: ""

    function toggle(name) { overlay = (overlay === name) ? "" : name }
    function open(name)  { overlay = name }
    function closeAll()  { overlay = "" }

    // "Arrange this window" (windows/ArrangeMenu.qml): which window, and where the button is
    property var arrangeWindow: null
    property string arrangeAddress: ""
    property real arrangeX: 0
    function arrange(w, address, x) { arrangeWindow = w; arrangeAddress = address; arrangeX = x; toggle("arrange") }

    // overlays follow the focused monitor (or a pinned one, for demos/automation)
    property string pinnedMonitor: ""
    readonly property var activeScreen: {
        const fm = Hyprland.focusedMonitor
        const scr = Quickshell.screens
        const want = pinnedMonitor || (fm ? fm.name : "")
        if (want) for (let i = 0; i < scr.length; i++) if (scr[i].name === want) return scr[i]
        return scr.length ? scr[0] : null
    }

    // `quickshell ipc call shell toggle launcher`
    property string launcherPrefill: ""
    IpcHandler {
        target: "shell"
        function toggle(name: string): void { root.toggle(name) }
        function open(name: string): void { root.open(name) }
        function close(): void { root.closeAll() }
        // automation / demo hooks
        function ask(text: string): void { root.open("ai"); Aios.send(text) }
        function control(text: string): void { root.open("ai"); Aios.control(text) }
        function search(text: string): void { root.launcherPrefill = text; root.open("launcher") }
        function settings(section: string): void { root.settingsSection = section; root.open("settings") }
        function profile(name: string): void { Settings.profile = name }
        function pin(monitor: string): void { root.pinnedMonitor = monitor === "none" ? "" : monitor }
    }

    // profiles change real system state, not just colours
    Connections {
        target: Settings
        function onProfileChanged() {
            switch (Settings.profile) {
                case "Development":  Power.setProfile("performance"); if (Notifs.dnd) Notifs.toggleDnd(); break
                case "Cyber Lab":    Power.setProfile("balanced");    if (Notifs.dnd) Notifs.toggleDnd(); break
                case "Presentation": Power.setProfile("balanced");    if (!Notifs.dnd) Notifs.toggleDnd(); Settings.animations = 0.7; break
                default:             Power.setProfile("balanced");    if (Notifs.dnd) Notifs.toggleDnd(); Settings.animations = 1.0
            }
        }
    }

    // launching helpers used by dock / launcher / voice
    // MKOS's own apps that live in this shell: opened right here, with no program to start first
    readonly property var ownApps: ({
        "mkos-settings": () => { settingsSection = "General"; open("settings") },
        "mkos-wallpapers": () => { settingsSection = "Wallpaper"; open("settings") },
        "mkos-assistant": () => open("ai"),
        "mkos-tasks": () => open("activity"),
        "mkos-share": () => open("share"),
        "mkos-update": () => open("update"),
        "mkos-store": () => open("store"),
        "mkos-widgets": () => open("widgets"),
        "mkos-today": () => Day.open(""),
    })
    // What you open most, and lately, comes first in the launcher. It stays in this PC's settings file.
    function used(id) {
        const all = Object.assign({}, Settings.appUse), now = Math.floor(Date.now() / 1000)
        all[id] = [Math.min(500, (all[id] ? all[id][0] : 0) + 1), now]
        const ids = Object.keys(all)
        if (ids.length > 60) delete all[ids.reduce((a, b) => all[a][1] < all[b][1] ? a : b)]
        Settings.appUse = all
    }
    function useOf(id) {                 // a week without it halves it
        const u = Settings.appUse[id]
        return u ? u[0] * Math.pow(0.5, (Date.now() / 1000 - u[1]) / 604800) : 0
    }
    function start(entry) {
        const id = String(entry.id).replace(/\.desktop$/, "")
        used(id)
        const own = ownApps[id]
        if (own) own(); else entry.execute()
    }
    function launch(entry) {
        if (!entry) return
        overlay = ""
        start(entry)
    }
    function run(cmd) { Quickshell.execDetached(["bash", "-lc", cmd]) }
}
