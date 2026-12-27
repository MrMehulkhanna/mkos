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
    readonly property var settingsPages: [
        { id: "General", icon: "info", words: "about system version update" },
        { id: "Date & Time", icon: "clock", words: "clock timezone calendar" },
        { id: "Appearance", icon: "eye", words: "accent colour color theme transparency motion animation glass" },
        { id: "Dock", icon: "dock", words: "apps bar" },
        { id: "Display", icon: "monitor", words: "screen monitor resolution refresh scale brightness hdmi" },
        { id: "Screen share", icon: "monitor", words: "second laptop extend cable" },
        { id: "Touchpad & Mouse", icon: "touchpad", words: "pointer scroll gesture tap volume brightness music control pad edges slide" },
        { id: "Windows", icon: "layers", words: "tiling layout gaps border snap" },
        { id: "Shortcuts", icon: "keyboard", words: "keyboard keys bindings" },
        { id: "Network", icon: "wifi", words: "wifi wi-fi internet hotspot vpn" },
        { id: "Bluetooth", icon: "bluetooth", words: "headphones pair" },
        { id: "Audio", icon: "volume-high", words: "sound volume speaker microphone" },
        { id: "Power", icon: "bolt", words: "battery saver sleep nvidia" },
        { id: "Wallpaper", icon: "image", words: "background picture live" },
        { id: "Profiles", icon: "user", words: "" },
        { id: "AI", icon: "sparkle", words: "model assistant download uncensored" },
        { id: "Health", icon: "pulse", words: "doctor check problems" },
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
        "mkos-widgets": () => open("widgets"),
    })
    function start(entry) {
        const own = ownApps[String(entry.id).replace(/\.desktop$/, "")]
        if (own) own(); else entry.execute()
    }
    function launch(entry) {
        if (!entry) return
        overlay = ""
        start(entry)
    }
    function run(cmd) { Quickshell.execDetached(["bash", "-lc", cmd]) }
}
