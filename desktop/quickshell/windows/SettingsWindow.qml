import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Services.UPower
import "root:/Config"
import "root:/Services"
import "root:/components"

// Settings — sidebar of sections, each one a live view of real state.
OverlayWindow {
    id: win
    name: "settings"
    onOpened: { HyprOpts.refresh(); Power.refreshProfile(); Wallpaper.refresh(); Aios.refreshWanted++; Aios.refresh(); sysinfo.running = true; binds.running = true }
    onOpenChanged: if (!open) { Aios.refreshWanted = Math.max(0, Aios.refreshWanted - 1); Net.stopWifiScan(); Net.setDiscovering(false); win.wifiPskFor = "" }

    property string wifiPskFor: ""

    // ── hardware snapshot (Power) ──
    property var hw: ({})
    Process {
        id: hwProbe
        command: ["curl", "-sf", "-m", "3", "-H", Aios.authHeader, Aios.base + "/api/hardware"]
        stdout: StdioCollector { onStreamFinished: { try { win.hw = JSON.parse(this.text) } catch (e) {} } }
    }
    Timer { interval: 4000; running: win.open && Shell.settingsSection === "Power"; repeat: true; triggeredOnStart: true; onTriggered: if (!hwProbe.running) hwProbe.running = true }
    function hwSet(what, value) {
        hwSetProc.command = ["curl", "-sf", "-m", "150", "-H", Aios.authHeader, "-X", "POST", Aios.base + "/api/hardware/set", "-H", "Content-Type: application/json",
                             "-d", JSON.stringify({ what, value })]
        hwSetProc.running = true
    }
    Process { id: hwSetProc; stdout: StdioCollector { onStreamFinished: { try { const r = JSON.parse(this.text); if (!r.ok) Notifs.notify("Hardware", r.message) } catch (e) {} hwProbe.running = true } } }

    // ── system info (General) ──
    property var sysInfo: ({})
    Process {
        id: sysinfo
        command: ["bash", "-c", "echo \"host=$(cat /etc/hostname 2>/dev/null || hostnamectl hostname)\"; echo \"kernel=$(uname -r)\"; echo \"cpu=$(lscpu | sed -n 's/^Model name: *//p')\"; g=''; for d in /sys/bus/pci/devices/*; do [ \"$(cat $d/vendor)\" = 0x10de ] && case $(cat $d/class) in 0x03*) g=$d; break;; esac; done; if [ -n \"$g\" ] && [ \"$(cat $g/power/runtime_status)\" = suspended ]; then echo \"gpu=NVIDIA GPU (asleep)\"; else echo \"gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)\"; fi; echo \"ram=$(free -g | awk '/Mem:/{print $2}') GB\"; echo \"uptime=$(uptime -p | sed 's/up //')\"; echo \"qs=$(quickshell --version 2>/dev/null | grep -oE '[0-9]+[.][0-9]+([.][0-9]+)?' | head -1)\""]
        stdout: StdioCollector {
            onStreamFinished: {
                const o = {}
                for (const l of this.text.trim().split("\n")) { const i = l.indexOf("="); if (i > 0) o[l.slice(0, i)] = l.slice(i + 1) }
                win.sysInfo = o
            }
        }
    }
    // ── shortcuts: every key binding with its plain-English description ──
    // descriptions read "Group: What it does"; same action on several keys → one row
    property var bindList: []
    readonly property var bindGroups: ["MKOS", "Apps", "Windows", "Workspaces", "Monitors", "Tools", "Screenshots", "Media", "System"]
    readonly property var gestureList: [
        { group: "Gestures", action: "Switch workspace", keys: "3 or 4 fingers left / right" },
        { group: "Gestures", action: "Overview of all workspaces", keys: "3 fingers up" },
        { group: "Gestures", action: "Show the desktop", keys: "3 fingers down" },
        { group: "Gestures", action: "Action Center", keys: "4 fingers up" },
    ]
    function keyName(k) {
        const names = { left: "←", right: "→", up: "↑", down: "↓", period: ".", comma: ",", bracketleft: "[", bracketright: "]",
            "mouse:272": "Left drag", "mouse:273": "Right drag", mouse_down: "Scroll down", mouse_up: "Scroll up",
            super_l: "tap", super_r: "tap", return: "Enter", escape: "Esc", tab: "Tab", space: "Space", print: "Print Screen",
            xf86audioraisevolume: "Volume +", xf86audiolowervolume: "Volume −", xf86audiomute: "Mute key", xf86audiomicmute: "Mic mute key",
            xf86monbrightnessup: "Brightness +", xf86monbrightnessdown: "Brightness −", xf86audionext: "Next key",
            xf86audioprev: "Previous key", xf86audioplay: "Play key", xf86audiopause: "Pause key" }
        const n = names[k.toLowerCase()]
        return n !== undefined ? n : (k.length === 1 ? k.toUpperCase() : k.charAt(0).toUpperCase() + k.slice(1).toLowerCase())
    }
    Process {
        id: binds
        command: ["hyprctl", "-j", "binds"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const mods = m => { const n = []; if (m & 64) n.push("Super"); if (m & 1) n.push("Shift"); if (m & 4) n.push("Ctrl"); if (m & 8) n.push("Alt"); return n }
                    const rows = [], byAction = {}
                    for (const b of JSON.parse(this.text)) {
                        if (!b.key || !b.description) continue
                        const i = b.description.indexOf(": ")
                        const group = i > 0 ? b.description.slice(0, i) : "Other", action = i > 0 ? b.description.slice(i + 2) : b.description
                        const m = mods(b.modmask), k = win.keyName(b.key)
                        const keys = k === "tap" ? "Super (tap)" : m.concat([k]).join(" + ")
                        const id = group + "|" + action
                        if (byAction[id]) { if (byAction[id].keys.split("   or   ").indexOf(keys) < 0) byAction[id].keys += "   or   " + keys }
                        else { byAction[id] = { group: group, action: action, keys: keys }; rows.push(byAction[id]) }
                    }
                    const order = g => { const n = win.bindGroups.indexOf(g); return n < 0 ? 99 : n }
                    win.bindList = rows.sort((a, b) => order(a.group) - order(b.group))
                } catch (e) { win.bindList = [] }
            }
        }
    }

    Glass {

        elevation: 3
        id: card
        anchors.centerIn: parent
        width: Math.min(980, parent.width - 60)
        height: Math.min(680, parent.height - 60)
        radius: Theme.radiusXl
        color: Theme.glassStrong
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.96
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
        MouseArea { anchors.fill: parent }

        // ── sidebar ──
        Item {
            id: sidebar
            anchors { top: parent.top; bottom: parent.bottom; left: parent.left }
            width: 220
            Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
                width: 1; color: Theme.border }
            // the section list scrolls on short screens instead of running
            // underneath the Close button
            Flickable {
                anchors { top: parent.top; left: parent.left; right: parent.right; bottom: sideClose.top; margins: 14; bottomMargin: 8 }
                contentHeight: sideCol.height; clip: true
                boundsBehavior: Flickable.StopAtBounds
            Column {
                id: sideCol
                width: parent.width
                spacing: 2
                Text { text: "Settings"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold; leftPadding: 8; bottomPadding: 10 }
                Repeater {
                    model: Shell.settingsPages
                    Rectangle {
                        required property var modelData
                        readonly property bool on: Shell.settingsSection === modelData.id
                        width: parent.width; height: 34; radius: Theme.radiusMd
                        color: on ? Theme.alpha(Theme.accent, 0.2) : sma.containsMouse ? Theme.hover : "transparent"
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        Row {
                            anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                            spacing: 10
                            Icon { name: modelData.icon; size: 15; color: parent.parent.on ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: modelData.id; color: parent.parent.on ? Theme.text : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: parent.parent.on ? Font.DemiBold : Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                        }
                        MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; onClicked: Shell.settingsSection = modelData.id }
                    }
                }
            }
            }
            IconButton { id: sideClose; icon: "x"; label: "Close"; anchors { left: parent.left; bottom: parent.bottom; margins: 14 }
                onClicked: Shell.closeAll() }
        }

        // ── content ──
        Flickable {
            id: flick
            anchors { top: parent.top; bottom: parent.bottom; left: sidebar.right; right: parent.right; margins: 26 }
            contentHeight: content.implicitHeight + 20
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: content
                width: flick.width
                spacing: 6
                Text { text: Shell.settingsSection; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold; bottomPadding: 10 }
                Loader {
                    width: parent.width
                    sourceComponent: {
                        switch (Shell.settingsSection) {
                            case "General": return general; case "Date & Time": return dateTime; case "Appearance": return appearance; case "Dock": return dockSec
                            case "Display": return display; case "Screen share": return screenShareSec; case "Touchpad & Mouse": return touchpadSec; case "Windows": return windowsSec; case "Shortcuts": return keyboard
                            case "Network": return network; case "Bluetooth": return bluetooth; case "Audio": return audio
                            case "Power": return powerSec; case "Wallpaper": return wallpaper; case "Profiles": return profiles
                            case "AI": return ai; case "Health": return health; default: return general
                        }
                    }
                }
            }
        }
    }

    component H: Text { color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; topPadding: 14; bottomPadding: 4 }
    component Swatch: Rectangle {
        property color c: Theme.blue
        property bool on: false
        width: 28; height: 28; radius: 14; color: c
        border.width: on ? 3 : 1; border.color: on ? Theme.text : Theme.alpha(Theme.text, 0.2)
        signal clicked()
        MouseArea { anchors.fill: parent; onClicked: parent.clicked() }
    }
    component Btn: IconButton { implicitHeight: 30; padding: 10 }
    component Card: Rectangle { width: parent.width; radius: Theme.radiusLg; color: Theme.alpha(Theme.text, 0.04); border.width: 1; border.color: Theme.border }

    // ═══════════════ GENERAL ═══════════════
    Component {
        id: general
        Column {
            spacing: 0
            Card {
                height: infoCol.implicitHeight + 24
                Column {
                    id: infoCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                    spacing: 4
                    Repeater {
                        model: [["Host", win.sysInfo.host], ["Kernel", win.sysInfo.kernel], ["CPU", win.sysInfo.cpu], ["GPU", win.sysInfo.gpu],
                                ["Memory", win.sysInfo.ram], ["Window manager", HyprOpts.hyprVersion], ["Desktop shell", win.sysInfo.qs], ["Uptime", win.sysInfo.uptime]]
                        Row {
                            spacing: 10
                            Text { text: modelData[0]; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontSm; width: 120 }
                            Text { text: modelData[1] || "…"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; elide: Text.ElideRight; width: infoCol.width - 130 }
                        }
                    }
                }
            }
            H { text: "SYSTEM UPDATES" }
            SettingRow {
                label: "Update MKOS"
                description: "Pull the latest desktop, tools and system packages. Progress and any restart requirement are shown in the window."
                Btn {
                    icon: "refresh"; label: "Update System"
                    onClicked: Shell.open("update")
                }
            }
            H { text: "START-UP" }
            SettingRow {
                id: lockRow
                property bool on: false
                readonly property string flag: Quickshell.env("HOME") + "/.config/mkos/lock-at-login"
                label: "Ask for my password when the computer starts"
                description: "On a MKOS install that logs in automatically, the desktop starts behind the lock screen. (Systems with a login screen already ask.)"
                Toggle { checked: lockRow.on; onToggled: v => { lockRow.on = v; Quickshell.execDetached(["bash", "-c", v ? 'mkdir -p "${1%/*}" && touch "$1"' : 'rm -f "$1"', "lock", lockRow.flag]) } }
                Process { running: true; command: ["test", "-e", lockRow.flag]; onExited: code => lockRow.on = code === 0 }
            }
            H { text: "AI BACKEND" }
            SettingRow { label: "Assistant"; description: Aios.online ? "Running · " + Aios.memoryObjects + " memory objects · " + Aios.runs + " runs logged" : "Not reachable on 127.0.0.1:8778"
                Row { spacing: 6
                    Btn { icon: "refresh"; label: "Restart"; onClicked: { Shell.run("systemctl --user restart aios.service"); Aios.refresh() } }
                    Btn { icon: "arrow"; label: "Open in browser"; onClicked: Quickshell.execDetached(["xdg-open", Aios.base + "/"]) }
                }
            }
        }
    }

    // ═══════════════ DATE & TIME ═══════════════
    Component {
        id: dateTime
        Column {
            spacing: 0
            Card {
                height: 110
                SystemClock { id: dtClock; precision: Settings.showSeconds ? SystemClock.Seconds : SystemClock.Minutes }
                Column {
                    anchors.centerIn: parent
                    spacing: 6
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: Qt.formatDateTime(dtClock.date, Settings.clock24h ? (Settings.showSeconds ? "HH:mm:ss" : "HH:mm") : (Settings.showSeconds ? "h:mm:ss AP" : "h:mm AP"))
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 32; font.weight: Font.Bold
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: Qt.formatDateTime(dtClock.date, "dddd, MMMM d, yyyy")
                        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontMd
                    }
                }
            }
            H { text: "SYNCHRONIZATION & TIMEZONE" }
            SettingRow {
                label: "Timezone & Network Sync"
                description: "Auto-detect timezone via network location and synchronize system clock with NTP"
                Row {
                    spacing: 6
                    Btn {
                        icon: "refresh"; label: "Auto-sync Time"
                        onClicked: Quickshell.execDetached(["mkos-time", "auto"])
                    }
                    Btn {
                        icon: "edit"; label: "Change Timezone"
                        onClicked: Quickshell.execDetached(["kitty", "--title", "Select Timezone", "-e", "mkos-time", "pick"])
                    }
                }
            }
            SettingRow {
                label: "Windows Dual-Boot Clock Fix"
                description: "Sets motherboard RTC to local time so Windows and Linux clocks match exactly"
                Btn {
                    icon: "wrench"; label: "Fix Dual-Boot Time"
                    onClicked: Quickshell.execDetached(["mkos-time", "dualboot"])
                }
            }
            H { text: "DISPLAY FORMAT" }
            SettingRow { label: "24-hour clock"; Toggle { checked: Settings.clock24h; onToggled: v => Settings.clock24h = v } }
            SettingRow { label: "Show seconds"; Toggle { checked: Settings.showSeconds; onToggled: v => Settings.showSeconds = v } }
        }
    }

    // ═══════════════ APPEARANCE ═══════════════
    Component {
        id: appearance
        Column {
            spacing: 0
            H { text: "ACCENT" }
            SettingRow {
                label: "Accent colour"; description: "A follows the active profile, the picture follows your wallpaper"
                Row {
                    spacing: 8
                    Rectangle {
                        width: 28; height: 28; radius: 14; color: Theme.surface3
                        border.width: Settings.accent === "auto" ? 3 : 1; border.color: Settings.accent === "auto" ? Theme.text : Theme.alpha(Theme.text, 0.2)
                        Text { anchors.centerIn: parent; text: "A"; color: Theme.text; font.pixelSize: 12; font.weight: Font.Bold }
                        MouseArea { anchors.fill: parent; onClicked: Settings.accent = "auto" }
                    }
                    Swatch {
                        c: Settings.accent === "wallpaper" ? Theme.accent : Theme.surface3; on: Settings.accent === "wallpaper"
                        onClicked: Settings.accent = "wallpaper"
                        Icon { anchors.centerIn: parent; name: "image"; size: 14; color: parent.on ? Theme.onAccent : Theme.text }
                    }
                    Repeater {
                        model: [Theme.blue, Theme.purple, Theme.green, Theme.teal, Theme.yellow, Theme.red, Theme.orange]
                        Swatch { c: modelData; on: Settings.accent === String(modelData); onClicked: Settings.accent = String(modelData) }
                    }
                }
            }
            H { text: "GLASS" }
            SettingRow { label: "Transparency"; description: Math.round((1 - Settings.transparency) * 100) + "% see-through"
                Slider { width: 220; icon: "layers"; value: Settings.transparency; valueText: ""; onMoved: v => Settings.transparency = Math.max(0.2, Math.min(1, v)) } }
            SettingRow { label: "Background blur"; description: "Frosted glass behind see-through windows and panels"
                Toggle { checked: HyprOpts.blur; onToggled: v => { HyprOpts.set("decoration:blur:enabled", v ? 1 : 0); Settings.blur = v } } }
            SettingRow { label: "Panel corner radius"; description: Settings.radius + " px"
                Slider { width: 220; icon: "layers"; value: (Settings.radius - 6) / 20; valueText: ""; onMoved: v => Settings.radius = Math.round(6 + v * 20) } }
            H { text: "MOTION" }
            SettingRow { label: "Animation intensity"
                Segmented { options: [{ value: 0, label: "Off" }, { value: 0.7, label: "Snappy" }, { value: 1, label: "Normal" }, { value: 1.5, label: "Slow" }]; value: Settings.animations; onSelected: v => Settings.animations = v } }
            SettingRow { label: "Window animations"; description: "Smooth motion when windows open, close and move"
                Toggle { checked: HyprOpts.animations; onToggled: v => HyprOpts.set("animations:enabled", v ? 1 : 0) } }
            SettingRow { label: "Home screen items"; description: "Apps, files and widgets on the wallpaper. Right-click the wallpaper to add some."
                Toggle { checked: Settings.homeVisible; onToggled: v => Settings.homeVisible = v } }
            SettingRow { label: "Ambient glow"; description: "Drifting coloured light over still wallpapers. It changes their colours. Pauses on battery and under fullscreen apps."
                Toggle { checked: Settings.ambientEnabled; onToggled: v => Settings.ambientEnabled = v } }
        }
    }

    // ═══════════════ DOCK ═══════════════
    Component {
        id: dockSec
        Column {
            spacing: 0
            SettingRow { label: "Show dock"; description: "Disable to fully maximize screen area on laptops"
                Toggle { checked: Settings.dockVisible; onToggled: v => Settings.dockVisible = v } }
            SettingRow { label: "Icon size"; description: Settings.dockIconSize + " px"
                Slider { width: 220; icon: "dock"; value: (Settings.dockIconSize - 32) / 40; valueText: ""; onMoved: v => Settings.dockIconSize = Math.round(32 + v * 40) } }
            SettingRow { label: "Bottom lift"; description: Settings.dockOffset === 0 ? "Screen edge (default)" : (Settings.dockOffset + " px above bottom")
                Slider { width: 220; icon: "dock"; value: Settings.dockOffset / 60; valueText: Settings.dockOffset + "px"; onMoved: v => Settings.dockOffset = Math.round(v * 60) } }
            SettingRow { label: "Auto-hide"; description: "Reveal by moving the mouse to the bottom edge"
                Toggle { checked: Settings.dockAutoHide; onToggled: v => Settings.dockAutoHide = v } }
            SettingRow { label: "Hide over fullscreen apps"; description: "Get the dock out of the way of videos and games"
                Toggle { checked: Settings.dockHideOnFullscreen; onToggled: v => Settings.dockHideOnFullscreen = v } }
            SettingRow { label: "Show on every monitor"
                Toggle { checked: Settings.dockAllScreens; onToggled: v => Settings.dockAllScreens = v } }
            H { text: "PINNED APPS  —  right-click any dock icon to pin / unpin" }
            Flow {
                width: parent.width; spacing: 6
                Repeater {
                    model: Settings.dockFavorites
                    Rectangle {
                        required property var modelData
                        required property int index
                        readonly property var entry: DesktopEntries.byId(modelData) || DesktopEntries.heuristicLookup(modelData)
                        height: 32; width: fr.width + 20; radius: 16
                        color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: Theme.border
                        Row {
                            id: fr; anchors.centerIn: parent; spacing: 6
                            Image { width: 16; height: 16; source: entry ? Quickshell.iconPath(entry.icon, true) : ""; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: entry ? entry.name : modelData; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; anchors.verticalCenter: parent.verticalCenter }
                            Icon { name: "x"; size: 12; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter
                                MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: { const f = Settings.dockFavorites.slice(); f.splice(index, 1); Settings.dockFavorites = f } } }
                        }
                    }
                }
            }
            H { text: "ADD APP" }
            Rectangle {
                width: parent.width; height: 36; radius: 18
                color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: addInput.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
                TextInput { id: addInput; anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                    verticalAlignment: TextInput.AlignVCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; clip: true
                    Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !addInput.text; text: "Type an app name…"; color: Theme.muted; font: addInput.font } }
            }
            Flow {
                width: parent.width; spacing: 6; topPadding: 6
                Repeater {
                    model: addInput.text.length < 2 ? [] : DesktopEntries.applications.values.filter(e => !e.noDisplay && e.name.toLowerCase().includes(addInput.text.toLowerCase()) && Settings.dockFavorites.indexOf(e.id) < 0).slice(0, 8)
                    Btn { required property var modelData; icon: "plus"; label: modelData.name; onClicked: { const f = Settings.dockFavorites.slice(); f.push(modelData.id); Settings.dockFavorites = f; addInput.text = "" } }
                }
            }
        }
    }

    // ═══════════════ DISPLAY ═══════════════
    Component {
        id: display
        Column {
            spacing: 10
            Component.onCompleted: Display.refresh()

            // ── a display change waiting to be kept ──
            Card {
                visible: !!Display.pending.pending
                height: 64
                color: Theme.alpha(Theme.accent, 0.12); border.color: Theme.alpha(Theme.accent, 0.5)
                Row {
                    anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 10
                    Icon { name: "monitor"; size: 18; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        Text { text: "Keep these display settings?"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                        Text { text: (Display.pending.output || "") + " · " + (Display.pending.mode || "") + " — going back in " + (Display.pending.left || 0) + " s"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                    }
                }
                Row {
                    anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    spacing: 6
                    Btn { icon: "check"; label: "Keep"; active: true; iconColor: Theme.onAccent; onClicked: Display.keep() }
                    Btn { icon: "refresh"; label: "Go back"; onClicked: Display.revert() }
                }
            }

            // ── arrange: drag the screens to match your desk ──
            Card {
                height: arrangeCol.implicitHeight + 24
                Column {
                    id: arrangeCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                    spacing: 4
                    Text { text: "Arrange screens"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "Drag a screen to where it sits on your desk — beside, above or below another. The pointer crosses where they touch. A PC sharing your mouse and keyboard shows dashed: drag it to the other side to move it. Hold Shift while dropping to skip edge snapping."
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                    }
                    Text {
                        visible: Display.projectionMode === "duplicate"
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "A display is currently mirroring another screen (Duplicate). Switch Project below to Extend — or set its Position to Left/Right — to arrange it separately."
                        color: Theme.accent; font.family: Theme.font; font.pixelSize: Theme.fontXs
                    }
                    ScreenArrange {
                        width: parent.width; height: 220
                        screens: Share.screens
                        mousePeers: Share.mousePeers
                        onPlaced: positions => { Share.place(positions); undoArrange.visible = true }
                        onMouseSide: (from, to) => Share.mouseMove(from, to)
                    }
                    Text {
                        id: undoArrange
                        visible: false
                        text: "Undo last move"
                        color: Theme.accent; font.family: Theme.font; font.pixelSize: Theme.fontXs
                        MouseArea {
                            anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                            onClicked: { Share.undoLayout(); undoArrange.visible = false }
                        }
                    }
                }
                Component.onCompleted: Share.refreshScreens()
            }

            // ── OLED / panel care ──
            Card {
                visible: !!Display.internal
                height: oledCol.implicitHeight + 24
                border.color: Display.hasOled ? Theme.alpha(Theme.accent, 0.4) : Theme.border
                Column {
                    id: oledCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                    spacing: 8
                    Row {
                        spacing: 10
                        Icon { name: "monitor"; size: 18; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            Text {
                                text: Display.internal ? (Display.internal.model || Display.internal.name)
                                    + (Display.hasOled ? "   OLED" : "") : ""
                                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold
                            }
                            Text {
                                text: Display.internal ? `${Display.internal.w}×${Display.internal.h} · ${Display.internal.refresh} Hz`
                                    + (Display.internal.hdr_nits ? ` · HDR ${Math.round(Display.internal.hdr_nits)} nits` : "")
                                    + (Display.internal.vendor ? ` · ${Display.internal.vendor}` : "") : ""
                                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                            }
                        }
                    }
                    SettingRow {
                        id: projRow
                        readonly property bool hasExternal: Display.panels.some(p => !String(p.name).startsWith("eDP") && !String(p.name).startsWith("HEADLESS"))
                        label: "Project (Super+P)"
                        description: hasExternal ? "Choose how the connected monitor is used."
                                                 : "No external monitor detected. Plug one in over HDMI, DisplayPort or USB-C to use these."
                        Segmented {
                            enabled: projRow.hasExternal
                            opacity: enabled ? 1 : 0.4
                            options: [
                                { value: "pc", label: "PC screen only" },
                                { value: "duplicate", label: "Duplicate" },
                                { value: "extend", label: "Extend" },
                                { value: "second", label: "Second screen only" }
                            ]
                            value: Display.projectionMode
                            onSelected: v => Display.setProjection(v)
                        }
                    }
                    SettingRow {
                        label: "Brightness"
                        description: Display.hasOled ? "10–100 %. The floor keeps the OLED panel from going fully black." : "1–100 %."
                        Slider {
                            width: 240; icon: "sun"
                            value: (Power.brightness - Power.minBrightness) / (1 - Power.minBrightness)
                            valueText: Math.round((Power.minBrightness + (1 - Power.minBrightness) * shown) * 100) + "%"
                            onMoved: v => Power.setBrightness(Power.minBrightness + (1 - Power.minBrightness) * v)
                        }
                    }
                    SettingRow {
                        visible: Display.ratesOf(Display.internal).length > 1
                        label: "Refresh rate"
                        description: "Higher is smoother; lower saves battery (Battery saver switches to 60 Hz by itself)."
                        Segmented {
                            options: Display.ratesOf(Display.internal).map(r => ({ value: r, label: r + " Hz" }))
                            value: Display.internal ? Display.internal.refresh : 60
                            onSelected: v => Display.setRefresh(Display.internal.name, v)
                        }
                    }
                    // ── scale: text, icons and windows bigger or smaller, all at
                    // once, per screen. Goes through mkos-display, which
                    // asks to keep or goes back by itself after 15 s.
                    Repeater {
                        model: Display.panels.filter(p => !String(p.name).startsWith("HEADLESS"))
                        delegate: SettingRow {
                            required property var modelData
                            label: "Scale · " + (modelData.model || modelData.name)
                            description: "Makes text, icons and windows bigger on this screen. "
                                + Math.round(modelData.w / modelData.scale) + "×" + Math.round(modelData.h / modelData.scale) + " of space now."
                            Segmented {
                                options: [1, 1.25, 1.5, 1.75, 2].filter(s => modelData.h / s >= 600)
                                    .map(s => ({ value: s, label: Math.round(s * 100) + " %" }))
                                value: Math.round(modelData.scale * 4) / 4
                                onSelected: v => Display.setScale(modelData.name, v)
                            }
                        }
                    }
                    // the screen sent to another PC: its own scale, remembered
                    Repeater {
                        model: Display.panels.filter(p => String(p.name).startsWith("HEADLESS"))
                        delegate: SettingRow {
                            required property var modelData
                            label: "Scale · Shared screen"
                            description: "Bigger text and windows on the screen shown on the other PC. Kept for next time."
                            Segmented {
                                options: [1, 1.25, 1.5, 1.75, 2].map(s => ({ value: s, label: Math.round(s * 100) + " %" }))
                                value: Math.round(modelData.scale * 4) / 4
                                onSelected: v => { Quickshell.execDetached(["mkos-share", "scale", String(v)]); Display.refresh() }
                            }
                        }
                    }
                    // ── OLED colour ───────────────────────────────────
                    // Only on a panel that is actually OLED: hasOled comes
                    // from reading ATNA out of the EDID, so a non-OLED laptop
                    // booting this ISO never sees these rows.
                    // Screen sharing lives here because it is a display
                    // feature, and a keyboard shortcut nobody has been told
                    // about is the same as no feature at all.
                    SettingRow {
                        label: "Share this screen with another PC"
                        description: Share.serving
                            ? "Sharing now on port " + Share.port + ". " + Share.clients + (Share.clients === 1 ? " viewer" : " viewers") + "."
                            : "Use another MKOS machine as a second display, or show its screen here.  Super+D"
                        Btn {
                            icon: "monitor"
                            label: Share.serving ? "Sharing — open" : "Open"
                            onClicked: Shell.open("share")
                        }
                    }
                    SettingRow {
                        visible: Display.hasOled
                        label: "Wide colour (OLED)"
                        description: "Drives the panel at its own gamut in 10-bit instead of sRGB in 8-bit. Richer colour and no banding in dark scenes."
                        Toggle { checked: Display.oledWide; onToggled: v => Display.setOledWide(v) }
                    }
                    SettingRow {
                        visible: Display.hasOled && Display.oledWide
                        label: "OLED brightness"
                        description: "How bright normal content sits in that wider space. Above 100 % uses more power and more of the panel's life."
                        Slider {
                            width: 240; icon: "sun"
                            // 100–200 % across the travel
                            value: (Display.oledBrightPct - 100) / 100
                            valueText: Math.round(100 + shown * 100) + "%"
                            onMoved: v => Display.setOledColor(Math.round(100 + v * 100), Display.oledSatPct)
                        }
                    }
                    SettingRow {
                        visible: Display.hasOled && Display.oledWide
                        label: "OLED colour strength"
                        description: "Saturation of normal content. 100 % is untouched; higher is more vivid."
                        Slider {
                            width: 240; icon: "image"
                            value: (Display.oledSatPct - 100) / 100
                            valueText: Math.round(100 + shown * 100) + "%"
                            onMoved: v => Display.setOledColor(Display.oledBrightPct, Math.round(100 + v * 100))
                        }
                    }
                    SettingRow {
                        visible: Display.hasOled
                        label: "Burn-in protection  ★ recommended"
                        description: Display.idleText(false) + " Never blanks the panel: this protects it from burn-in and does not change colour; the rows above do."
                        Toggle { checked: Display.hypridleOn; onToggled: v => Display.setIdle(v ? "oled" : "off") }
                    }
                    SettingRow {
                        visible: !Display.hasOled
                        label: "Screen off when idle"
                        description: Display.idleText(true) + " Stays on after a restart."
                        Toggle { checked: Display.hypridleOn; onToggled: v => Display.setIdle(v ? "screenoff" : "off") }
                    }
                }
            }

            Repeater {
                model: Display.panels
                Card {
                    required property var modelData
                    // each resolution once per (rounded) refresh rate, the monitor's best modes first
                    readonly property var modes: {
                        const seen = {}, out = []
                        for (const m of (modelData.modes || [])) {
                            const k = m.split("@")[0] + "@" + Math.round(parseFloat(m.split("@")[1]))
                            if (!seen[k]) { seen[k] = true; out.push(m) }
                        }
                        return out.slice(0, 16)
                    }
                    height: mcol.implicitHeight + 24
                    Column {
                        id: mcol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                        spacing: 8
                        Row {
                            spacing: 10
                            Icon { name: "monitor"; size: 18; color: modelData.focused ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Column {
                                Text { text: modelData.name + (modelData.description ? "  ·  " + modelData.description : ""); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold; elide: Text.ElideRight; width: mcol.width - 40 }
                                Text {
                                    text: `${modelData.w}×${modelData.h} @ ${modelData.refresh} Hz  ·  scale ${modelData.scale}`
                                        + (modelData.mirrorName ? `  ·  mirroring ${modelData.mirrorName}` : `  ·  position ${modelData.x},${modelData.y}`)
                                    color: modelData.mirrorName ? Theme.accent : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                                }
                            }
                        }
                        Text { text: "MODE"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold; topPadding: 4 }
                        Flow {
                            width: parent.width; spacing: 6
                            Repeater {
                                model: modes
                                Btn {
                                    required property var modelData
                                    readonly property bool cur: modelData.split("@")[0] === `${mcol.parent.modelData.w}x${mcol.parent.modelData.h}`
                                                                && Math.abs(parseFloat(modelData.split("@")[1]) - (mcol.parent.modelData.refreshExact || 0)) < 0.6
                                    label: modelData.replace(".00Hz", "Hz").replace(/\.\d+Hz/, "Hz"); active: cur
                                    onClicked: Display.setMode(mcol.parent.modelData.name, modelData.replace("Hz", ""))
                                }
                            }
                        }
                        Text { text: "SCALE"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold; topPadding: 4 }
                        Segmented {
                            options: [{ value: 1, label: "1×" }, { value: 1.25, label: "1.25×" }, { value: 1.5, label: "1.5×" }, { value: 2, label: "2×" }]
                            value: Math.round(modelData.scale * 4) / 4
                            // mode = PHYSICAL resolution (never × scale); scale is a separate arg
                            onSelected: v => Display.setMode(modelData.name, `${modelData.w}x${modelData.h}@${modelData.refreshExact || 60}`, v)
                        }
                        Text { visible: !modelData.isPrimary && Display.panels.length > 1; text: "POSITION"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold; topPadding: 4 }
                        Segmented {
                            visible: !modelData.isPrimary && Display.panels.length > 1
                            options: [
                                { value: "auto-left", label: "Left" },
                                { value: "auto-right", label: "Right" },
                                { value: "auto-up", label: "Up" },
                                { value: "auto-down", label: "Down" },
                                { value: "mirror", label: "Mirror" }
                            ]
                            value: Display.relPositionOf(modelData)
                            onSelected: v => Display.setPosition(modelData.name, v)
                        }
                    }
                }
            }
            SettingRow {
                label: "Eye Comfort (Night Light)"
                description: "Reduces blue light to help reduce eye strain at night."
                Toggle { checked: EyeComfort.enabled; onToggled: EyeComfort.toggle() }
            }
            SettingRow {
                label: "Eye Comfort Intensity"
                description: "Adjust the intensity of the blue light filter."
                Slider {
                    width: 220; icon: "sun"
                    value: EyeComfort.intensity; valueText: Math.round(EyeComfort.intensity * 100) + "%"
                    fillColor: EyeComfort.enabled ? Theme.accent : Theme.muted
                    onMoved: v => EyeComfort.intensity = v
                }
            }
            Text { text: "A new mode or scale shows at once and goes back by itself after 15 seconds unless you press Keep — so a mode a monitor can't show never leaves it dark. Kept settings are saved for this computer and come back after a restart."; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; width: parent.width; wrapMode: Text.WordWrap }
        }
    }

    // ═══════════════ SCREEN SHARE ═══════════════
    Component {
        id: screenShareSec
        Column {
            spacing: 12
            H { text: "WIRELESS DISPLAY SHARING" }

            Card {
                height: shareExplCol.implicitHeight + 24
                Column {
                    id: shareExplCol
                    anchors.fill: parent; anchors.margins: 12
                    spacing: 8
                    Text {
                        text: "Share this screen with another PC or view a remote display"
                        color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "MKOS Screen Share connects two computers directly over local Wi-Fi with zero cloud transmission. Add an extra virtual monitor to the right of your screen or mirror an existing display with full audio. Secured by automated device discovery and a 4-digit pairing PIN."
                        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
                    }
                }
            }

            SettingRow {
                label: "Screen share app"
                description: Share.serving
                    ? "Currently sharing on port " + Share.port + " (" + Share.clients + (Share.clients === 1 ? " viewer" : " viewers") + ") · PIN: " + (Share.pairCode || "----")
                    : (Share.viewing ? "Viewing " + Share.viewTarget + " fullscreen" : "Open the screen share window to share or connect · Super+D")
                Btn {
                    icon: "monitor"
                    label: Share.serving ? "Sharing — Open" : (Share.viewing ? "Viewing — Open" : "Open")
                    onClicked: Shell.open("share")
                }
            }

            SettingRow {
                label: "Allow screen share"
                description: Share.serving ? "Screen sharing is active on this PC." : "Turn on to advertise this PC on local Wi-Fi."
                Toggle { checked: Share.serving; onToggled: v => v ? Share.start() : Share.stop() }
            }
        }
    }

    // ═══════════════ TOUCHPAD & MOUSE ═══════════════
    Component {
        id: touchpadSec
        Column {
            spacing: 0
            H { text: "POINTER SPEED & SENSITIVITY" }
            SettingRow {
                label: "Touchpad sensitivity"
                description: "Cursor speed across the desktop (-100% slow to +100% fast)"
                Slider {
                    width: 220; icon: "touchpad"
                    value: Math.max(0, Math.min(1, (HyprOpts.touchpadSensitivity + 1.0) / 2.0))
                    valueText: {
                        const pct = Math.round(HyprOpts.touchpadSensitivity * 100)
                        return pct > 0 ? "+" + pct + "%" : pct + "%"
                    }
                    onMoved: v => {
                        const s = (v * 2.0) - 1.0
                        HyprOpts.setTouchpadSensitivity(s)
                        Settings.touchpadSensitivity = s
                    }
                }
            }
            SettingRow {
                label: "Scroll speed factor"
                description: "Two-finger scroll speed (0.2x to 2.0x)"
                Slider {
                    width: 220; icon: "sliders"
                    value: Math.max(0, Math.min(1, (HyprOpts.touchpadScrollFactor - 0.2) / 1.8))
                    valueText: HyprOpts.touchpadScrollFactor.toFixed(1) + "x"
                    onMoved: v => {
                        const f = 0.2 + (v * 1.8)
                        HyprOpts.setTouchpadScrollFactor(f)
                        Settings.touchpadScrollFactor = f
                    }
                }
            }

            H { text: "GESTURES & BEHAVIOR" }
            SettingRow {
                label: "Natural scrolling"
                description: "Content tracks fingers directly (Windows & macOS natural direction)"
                Toggle {
                    checked: HyprOpts.touchpadNaturalScroll
                    onToggled: v => {
                        HyprOpts.setTouchpadNaturalScroll(v)
                        Settings.touchpadNaturalScroll = v
                    }
                }
            }
            SettingRow {
                label: "Tap to click"
                description: "Tap with 1 finger to click, 2 fingers for right-click context menu"
                Toggle {
                    checked: HyprOpts.touchpadTapToClick
                    onToggled: v => {
                        HyprOpts.setTouchpadTapToClick(v)
                        Settings.touchpadTapToClick = v
                    }
                }
            }
            SettingRow {
                label: "Tap and drag"
                description: "Double tap and hold to drag windows or select text without physical click"
                Toggle {
                    checked: HyprOpts.touchpadTapAndDrag
                    onToggled: v => {
                        HyprOpts.setTouchpadTapAndDrag(v)
                        Settings.touchpadTapAndDrag = v
                    }
                }
            }
            SettingRow {
                label: "Multi-finger swipe gestures"
                description: "3-finger horizontal swipe to switch workspaces, 4 fingers for Action Center"
                Toggle {
                    checked: Settings.touchGestures
                    onToggled: v => HyprOpts.setGestures(v)
                }
            }

            H { visible: Pad.here || Pad.denied; text: "VOLUME, BRIGHTNESS AND MUSIC ON THE TOUCHPAD" }
            SettingRow {
                visible: Pad.denied
                label: "The touchpad can't be read"
                description: "Your account has to be in the group “input” for this. In a terminal: sudo usermod -aG input $USER, then log in again."
            }
            SettingRow {
                visible: Pad.here
                label: "Slide along the edges"
                description: (Settings.padSwap ? "Left edge: brightness. Right edge: volume." : "Left edge: volume. Right edge: brightness.") + " Top edge: forward and back in the song. Slow is fine, quick goes further"
                Toggle { checked: Settings.padEdges; onToggled: v => Settings.padEdges = v }
            }
            SettingRow {
                visible: Pad.here && Settings.padEdges
                label: "Volume is on the"
                Segmented {
                    options: [{ value: false, label: "Left" }, { value: true, label: "Right" }]
                    value: Settings.padSwap; onSelected: v => Settings.padSwap = v
                }
            }
            SettingRow {
                visible: Pad.here && Settings.padEdges
                label: "Slide speed"
                description: "How far a slide goes (0.5x to 2.0x)"
                Slider {
                    width: 220; icon: "gauge"
                    value: Math.max(0, Math.min(1, (Settings.padSpeed - 0.5) / 1.5))
                    valueText: Settings.padSpeed.toFixed(1) + "x"
                    onMoved: v => Settings.padSpeed = Math.round((0.5 + v * 1.5) * 10) / 10
                }
            }
            SettingRow {
                visible: Pad.here
                label: "Control pad"
                description: "Rest a finger in the top right corner of the touchpad: the whole pad becomes sliders and music buttons. Also Super+Shift+P"
                Row {
                    spacing: 12
                    Btn { icon: "touchpad"; label: "Show it"; anchors.verticalCenter: parent.verticalCenter; onClicked: { Shell.closeAll(); Pad.open() } }
                    Toggle { anchors.verticalCenter: parent.verticalCenter; checked: Settings.padCorner; onToggled: v => Settings.padCorner = v }
                }
            }

            H { text: "ALL DETECTED TOUCHPADS & HARDWARE DEVICES" }
            Text {
                text: "Fine-tune individual sensitivity overrides for each detected touchpad or pointing device."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 8
            }
            Repeater {
                model: HyprOpts.touchpadsList
                Card {
                    required property var modelData
                    height: devInnerCol.implicitHeight + 20
                    Column {
                        id: devInnerCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                        spacing: 8
                        Row {
                            width: parent.width
                            spacing: 10
                            Icon { name: "touchpad"; size: 18; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                            Column {
                                width: Math.max(120, devInnerCol.width - 140)
                                spacing: 2
                                Text { text: modelData.displayName; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                                Text {
                                    text: modelData.name + (modelData.hasOverride ? " · Custom Device Override" : " · Following Global Speed")
                                    color: modelData.hasOverride ? Theme.accent : Theme.muted
                                    font.family: Theme.fontMono; font.pixelSize: Theme.fontXs
                                    elide: Text.ElideRight; width: parent.width
                                }
                            }
                            Btn {
                                visible: !!modelData.hasOverride
                                icon: "refresh"; label: "Reset"
                                anchors.verticalCenter: parent.verticalCenter
                                onClicked: HyprOpts.resetDevice(modelData.name)
                            }
                        }
                        SettingRow {
                            label: "Device sensitivity"
                            description: "Custom pointer speed specifically for this hardware unit"
                            Slider {
                                width: 220; icon: "sliders"
                                value: Math.max(0, Math.min(1, (modelData.sensitivity + 1.0) / 2.0))
                                valueText: {
                                    const pct = Math.round(modelData.sensitivity * 100)
                                    return pct === 0 ? "0%" : (pct > 0 ? "+" + pct + "%" : pct + "%")
                                }
                                onMoved: v => {
                                    const devSens = (v * 2.0) - 1.0
                                    HyprOpts.setDeviceSensitivity(modelData.name, devSens)
                                }
                            }
                        }
                    }
                }
            }
            Text {
                visible: HyprOpts.touchpadsList.length === 0
                text: "No external hardware touchpads detected. Global settings apply to all pointer inputs."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontSm; topPadding: 8
            }
            Text {
                text: "Touchpad sensitivity changes take effect immediately in Hyprland and persist in ~/.config/hypr/mkos-local.lua across reboots."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; width: parent.width; wrapMode: Text.WordWrap; topPadding: 12
            }
        }
    }

    // ═══════════════ WINDOWS ═══════════════
    Component {
        id: windowsSec
        Column {
            spacing: 0
            SettingRow { label: "Inner gaps"; description: HyprOpts.gapsIn + " px"
                Slider { width: 220; icon: "layers"; value: HyprOpts.gapsIn / 30; valueText: ""; onMoved: v => HyprOpts.set("general:gaps_in", Math.round(v * 30)) } }
            SettingRow { label: "Outer gaps"; description: HyprOpts.gapsOut + " px"
                Slider { width: 220; icon: "layers"; value: HyprOpts.gapsOut / 60; valueText: ""; onMoved: v => HyprOpts.set("general:gaps_out", Math.round(v * 60)) } }
            SettingRow { label: "Border size"; description: HyprOpts.border + " px"
                Slider { width: 220; icon: "layers"; value: HyprOpts.border / 6; valueText: ""; onMoved: v => HyprOpts.set("general:border_size", Math.round(v * 6)) } }
            SettingRow { label: "Window rounding"; description: HyprOpts.rounding + " px"
                Slider { width: 220; icon: "layers"; value: HyprOpts.rounding / 30; valueText: ""; onMoved: v => HyprOpts.set("decoration:rounding", Math.round(v * 30)) } }
            SettingRow { label: "Active window opacity"; description: Math.round(HyprOpts.activeOpacity * 100) + "%"
                Slider { width: 220; icon: "eye"; value: HyprOpts.activeOpacity; valueText: ""; onMoved: v => HyprOpts.set("decoration:active_opacity", Math.max(0.5, v).toFixed(2)) } }
            SettingRow { label: "Animations"; Toggle { checked: HyprOpts.animations; onToggled: v => HyprOpts.set("animations:enabled", v ? 1 : 0) } }
            SettingRow { label: "Window buttons"; description: "Where minimise, maximise and close sit in the top bar"
                Segmented { options: [{ value: "left", label: "Left" }, { value: "right", label: "Right" }]
                    value: Settings.winButtons; onSelected: v => Settings.winButtons = v } }
            SettingRow { label: "Snap at the screen edges"; description: "Drag a window to the left or right edge for half the screen, a corner for a quarter, the top to maximise"
                Toggle { checked: Settings.edgeSnap; onToggled: v => Settings.edgeSnap = v } }
            SettingRow { label: "Focus follows the pointer"
                description: Settings.focusFollowsMouse ? "Hovering a window focuses it. The bar's buttons act on whatever the pointer last crossed."
                                                        : "Off: a window is focused when you click it, so the bar's buttons always act on the one you are using."
                Toggle { checked: Settings.focusFollowsMouse; onToggled: v => { Settings.focusFollowsMouse = v; HyprOpts.set("input:follow_mouse", v ? 1 : 2) } } }
            SettingRow { label: "Touchpad gestures"; description: "3-finger swipe to switch workspaces, up for the overview, down for the desktop"
                Toggle { checked: Settings.touchGestures; onToggled: v => HyprOpts.setGestures(v) } }
            SettingRow { label: "Window looks"; description: "Changes show at once and stay after a restart."
                Btn { icon: "refresh"; label: "Back to the MKOS defaults"; onClicked: HyprOpts.resetOptions() } }
        }
    }

    // ═══════════════ SHORTCUTS ═══════════════
    Component {
        id: keyboard
        Column {
            id: sc
            spacing: 0
            property string query: ""
            readonly property var rows: win.bindList.concat(win.gestureList).filter(r => !query
                || (r.action + " " + r.keys + " " + r.group).toLowerCase().indexOf(query.toLowerCase()) >= 0)
            Rectangle {
                width: parent.width; height: 36; radius: 18
                color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: scSearch.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
                TextInput { id: scSearch; anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                    verticalAlignment: TextInput.AlignVCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; clip: true
                    onTextChanged: sc.query = text
                    Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !scSearch.text; text: "Search " + win.bindList.length + " shortcuts…"; color: Theme.muted; font: scSearch.font } }
            }
            Repeater {
                model: sc.rows
                Column {
                    width: sc.width
                    H { visible: index === 0 || sc.rows[index - 1].group !== modelData.group; height: visible ? implicitHeight : 0; text: modelData.group.toUpperCase() }
                    SettingRow { label: modelData.action
                        Text { text: modelData.keys; color: Theme.accent; font.family: Theme.fontMono; font.pixelSize: Theme.fontXs } }
                }
            }
            Text { visible: sc.rows.length === 0; text: "No shortcut matches “" + sc.query + "”"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontSm; topPadding: 14 }
        }
    }

    // ═══════════════ NETWORK ═══════════════
    Component {
        id: network
        Column {
            spacing: 0
            Component.onCompleted: if (Net.wifiEnabled) Net.startWifiScan(30)
            Connections { target: Net; function onWifiEnabledChanged() { if (Net.wifiEnabled) Net.startWifiScan(30) } }
            SettingRow {
                label: "Wi-Fi"
                description: Net.wifiScanning
                    ? "Scanning for networks (" + (Net.wifiScanRemaining > 0 ? Net.wifiScanRemaining + "s" : "active") + ")…"
                    : Net.label
                Row {
                    spacing: 8
                    Btn {
                        enabled: Net.wifiEnabled
                        icon: Net.wifiScanning ? "refresh-cw" : "search"
                        label: Net.wifiScanning ? "Scanning (" + (Net.wifiScanRemaining > 0 ? Net.wifiScanRemaining + "s" : "active") + ")…" : "Scan (30s)"
                        active: Net.wifiScanning
                        onClicked: Net.startWifiScan(30)
                    }
                    Toggle { checked: Net.wifiEnabled; onToggled: v => Net.setWifi(v) }
                }
            }
            SettingRow { label: "Connectivity"; description: Net.online ? "Internet reachable" : "Limited or offline"
                Btn { icon: "gear"; label: "Network Manager"; onClicked: { Shell.run("nm-connection-editor"); Shell.closeAll() } } }

            // ── hotspot (mkos-hotspot): shares this PC's internet, keeps its own Wi-Fi ──
            QtObject {
                id: hotspot
                property bool isOn: false
                property bool busy: false
                property string ssid: ""
                property string password: ""
                property int clients: 0
                property string error: ""
            }
            Process {
                id: hsStatus
                command: ["sudo", "-n", "/usr/local/bin/mkos-hotspot", "status"]
                running: true
                stdout: StdioCollector {
                    onStreamFinished: {
                        const kv = {}
                        for (const l of this.text.split("\n")) { const i = l.indexOf("="); if (i > 0) kv[l.slice(0, i)] = l.slice(i + 1) }
                        hotspot.isOn = kv.state === "on"
                        hotspot.ssid = kv.ssid || ""
                        hotspot.password = kv.password || ""
                        hotspot.clients = parseInt(kv.clients || "0") || 0
                    }
                }
            }
            Timer { interval: 4000; repeat: true; running: hotspot.isOn; onTriggered: hsStatus.running = true }
            Process {
                id: hsAction
                property string verb: "on"
                command: ["sudo", "-n", "/usr/local/bin/mkos-hotspot", verb]
                stderr: StdioCollector { onStreamFinished: hotspot.error = this.text.trim() }
                onExited: { hotspot.busy = false; hsStatus.running = true }
            }
            H { text: "HOTSPOT" }
            SettingRow {
                label: "Wi-Fi hotspot"
                description: hotspot.busy ? "Working…"
                    : hotspot.error && !hotspot.isOn ? hotspot.error.replace(/^mkos-hotspot: /, "")
                    : hotspot.isOn ? hotspot.clients + (hotspot.clients === 1 ? " device" : " devices") + " connected · this PC stays on its Wi-Fi"
                    : "Share this PC's internet with your phone or another PC"
                Toggle {
                    checked: hotspot.isOn
                    enabled: !hotspot.busy
                    onToggled: v => { hotspot.busy = true; hotspot.error = ""; hsAction.verb = v ? "on" : "off"; hsAction.running = true }
                }
            }
            SettingRow {
                visible: hotspot.ssid !== ""
                label: hotspot.ssid
                description: "Password  " + (showHsPw.active ? hotspot.password : "••••••••••••")
                Row {
                    spacing: 8
                    IconButton {
                        id: showHsPw
                        property bool active: false
                        anchors.verticalCenter: parent.verticalCenter
                        icon: active ? "eye-off" : "eye"
                        onClicked: active = !active
                    }
                    Btn {
                        icon: "refresh-cw"; label: "New password"
                        enabled: !hotspot.busy
                        onClicked: { hotspot.busy = true; hsAction.verb = "new-password"; hsAction.running = true }
                    }
                }
            }
            H { text: "NETWORKS" }
            Repeater {
                model: Net.wifiNetworks.slice().sort((a, b) => (b.connected - a.connected) || (b.signalStrength - a.signalStrength))
                Column {
                    required property var modelData
                    width: parent.width
                    SettingRow {
                        label: modelData.name || "(hidden)"
                        description: (modelData.connected ? "Connected · " : modelData.known ? "Saved · " : "") + Math.round(Net.level(modelData) * 100) + "% signal"
                        Row {
                            spacing: 6
                            Icon { name: "wifi"; size: 14; color: modelData.connected ? Theme.accent : Theme.muted; opacity: 0.4 + 0.6 * Net.level(modelData); anchors.verticalCenter: parent.verticalCenter }
                            Btn { visible: modelData.connected; icon: "x"; label: "Disconnect"; onClicked: { modelData.disconnect(); Qt.callLater(Net.scan) } }
                            Btn { visible: !modelData.connected && modelData.known; icon: "check"; label: "Connect"; onClicked: { Net.connectWifi(modelData.name); Qt.callLater(Net.scan) } }
                            Btn { visible: !modelData.connected && !modelData.known; icon: "lock"; label: "Join"; onClicked: win.wifiPskFor = (win.wifiPskFor === modelData.name ? "" : modelData.name) }
                            Btn { visible: modelData.known && !modelData.connected; icon: "trash"; onClicked: { modelData.forget(); Qt.callLater(Net.scan) } }
                        }
                    }
                    Rectangle {
                        visible: win.wifiPskFor === modelData.name && !modelData.connected
                        width: parent.width; height: 42; radius: 21
                        color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: Theme.alpha(Theme.accent, 0.5)
                        Row {
                            anchors.fill: parent
                            anchors.leftMargin: 14; anchors.rightMargin: 8
                            spacing: 8
                            TextInput {
                                id: psk
                                width: parent.width - joinBtn.width - showPassBtn.width - 24
                                height: parent.height
                                verticalAlignment: TextInput.AlignVCenter
                                echoMode: showPassBtn.active ? TextInput.Normal : TextInput.Password
                                color: Theme.text
                                font.family: Theme.font
                                font.pixelSize: Theme.fontSm
                                focus: visible
                                Text {
                                    anchors.fill: parent
                                    verticalAlignment: Text.AlignVCenter
                                    visible: !psk.text
                                    text: "Enter password for " + modelData.name
                                    color: Theme.muted
                                    font: psk.font
                                }
                                Keys.onReturnPressed: {
                                    if (psk.text.length > 0) {
                                        Net.connectWifi(modelData.name, psk.text)
                                        try { modelData.connectWithPsk(psk.text) } catch (e) {}
                                    }
                                    psk.text = ""
                                    win.wifiPskFor = ""
                                }
                            }
                            IconButton {
                                id: showPassBtn
                                icon: active ? "eye-off" : "eye"
                                property bool active: false
                                anchors.verticalCenter: parent.verticalCenter
                                onClicked: active = !active
                            }
                            Btn {
                                id: joinBtn
                                anchors.verticalCenter: parent.verticalCenter
                                icon: "check"; label: "Connect"; active: true; iconColor: Theme.onAccent
                                onClicked: {
                                    if (psk.text.length > 0) {
                                        Net.connectWifi(modelData.name, psk.text)
                                        try { modelData.connectWithPsk(psk.text) } catch (e) {}
                                    }
                                    psk.text = ""
                                    win.wifiPskFor = ""
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ═══════════════ BLUETOOTH ═══════════════
    Component {
        id: bluetooth
        Column {
            spacing: 0

            Component.onCompleted: {
                if (Net.btEnabled) {
                    Net.startBtScan(30)
                }
            }

            SettingRow { label: "Bluetooth"; description: Net.btLabel; Toggle { enabled: Net.btAvailable; checked: Net.btEnabled; onToggled: v => Net.setBt(v) } }
            SettingRow {
                label: "Discover new devices"
                description: Net.btScanning
                    ? "Scanning for nearby devices (" + (Net.btScanRemaining > 0 ? Net.btScanRemaining + "s" : "active") + ")…"
                    : "Scan paused. Click scan or toggle to search."
                Row {
                    spacing: 8
                    Btn {
                        enabled: Net.btEnabled
                        icon: Net.btScanning ? "refresh-cw" : "search"
                        label: Net.btScanning ? "Scanning (" + (Net.btScanRemaining > 0 ? Net.btScanRemaining + "s" : "active") + ")…" : "Scan (30s)"
                        onClicked: Net.startBtScan(30)
                    }
                    Toggle {
                        enabled: Net.btEnabled
                        checked: Net.btScanning
                        onToggled: v => { if (v) Net.startBtScan(30); else Net.stopBtScan() }
                    }
                }
            }
            H { text: "DEVICES" }
            Repeater {
                model: Net.btDevices.slice().sort((a, b) => (b.connected - a.connected) || (b.paired - a.paired))
                SettingRow {
                    required property var modelData
                    label: modelData.name || modelData.deviceName || modelData.address
                    description: (modelData.connected ? "Connected" : modelData.paired ? "Paired" : "Available") + (modelData.batteryAvailable ? " · battery " + Math.round(modelData.battery * 100) + "%" : "")
                    Row {
                        spacing: 6
                        Btn { visible: modelData.connected; icon: "x"; label: "Disconnect"; onClicked: modelData.disconnect() }
                        Btn { visible: !modelData.connected && modelData.paired; icon: "check"; label: "Connect"; onClicked: modelData.connect() }
                        Btn { visible: !modelData.paired; icon: "plus"; label: modelData.pairing ? "Pairing…" : "Pair"
                              onClicked: { modelData.trusted = true; modelData.pair() } }   // trusted: it reconnects by itself later
                        Btn {
                            visible: !modelData.paired
                            icon: "key"
                            label: "Pair with PIN"
                            onClicked: {
                                Shell.run(["mkos-bluetooth", "pair", modelData.address, modelData.name || modelData.deviceName || modelData.address])
                            }
                        }
                        Btn { visible: modelData.paired; icon: "trash"; onClicked: modelData.forget() }
                    }
                }
            }
            Btn { icon: "gear"; label: "Blueman manager"; onClicked: { Shell.run("blueman-manager"); Shell.closeAll() } }
        }
    }

    // ═══════════════ AUDIO ═══════════════
    Component {
        id: audio
        Column {
            spacing: 0
            SettingRow { label: "Output volume"; description: Audio.sinkName
                Slider { width: 240; icon: Audio.icon; value: Audio.muted ? 0 : Audio.volume; onMoved: v => Audio.setVolume(v); onIconClicked: Audio.toggleMute() } }
            SettingRow { label: "Input volume"; description: Audio.sourceName
                Slider { width: 240; icon: "mic"; fillColor: Theme.green; value: Audio.micMuted ? 0 : Audio.micVolume; onMoved: v => Audio.setMicVolume(v); onIconClicked: Audio.toggleMicMute() } }
            H { text: "OUTPUT DEVICE" }
            Repeater {
                model: Audio.sinks
                SettingRow { required property var modelData; label: modelData.description || modelData.nickname || modelData.name
                    Btn { icon: Audio.sink === modelData ? "check" : "volume-high"; label: Audio.sink === modelData ? "Default" : "Use"; active: Audio.sink === modelData; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Audio.setDefaultSink(modelData) } }
            }
            // ── several speakers at once, in sync (mkos-audio together) ──
            H { text: "PLAY ON SEVERAL SPEAKERS, IN SYNC" }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 6
                text: "Use all speakers plays on every connected speaker at once, or tick the ones you want and press Play together. The faster speakers wait for the slowest, so every one sounds at the same moment. While a screen share sends sound, the other PC's speakers join in, in step."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
            Item {
                id: together
                width: parent.width; height: togetherCol.implicitHeight
                property var picked: []
                property bool on: Audio.sink && Audio.sink.name === "mkos-together"
                Column {
                    id: togetherCol; width: parent.width; spacing: 0
                    Repeater {
                        model: Audio.sinks.filter(n => n.name !== "mkos-together")
                        SettingRow {
                            required property var modelData
                            label: modelData.description || modelData.nickname || modelData.name
                            Toggle {
                                checked: together.picked.indexOf(modelData.name) >= 0
                                onToggled: v => {
                                    const p = together.picked.filter(x => x !== modelData.name)
                                    if (v) p.push(modelData.name)
                                    together.picked = p
                                }
                            }
                        }
                    }
                    Row {
                        spacing: 8; topPadding: 6; bottomPadding: 6
                        // one press: every connected speaker, in sync (the PC
                        // viewing a shared screen joins in when sound is shared)
                        Btn { icon: "volume-high"; label: "Use all speakers"; active: true; iconColor: Theme.onAccent
                              onClicked: Quickshell.execDetached(["mkos-audio", "all"]) }
                        Btn { icon: "volume-high"; label: "Play together (" + together.picked.length + ")"
                              active: together.picked.length >= 2; iconColor: active ? Theme.onAccent : Theme.text2
                              onClicked: if (together.picked.length >= 2) Quickshell.execDetached(["mkos-audio", "together"].concat(together.picked)) }
                        Btn { visible: together.on; icon: "x"; label: "Back to one speaker"; onClicked: Quickshell.execDetached(["mkos-audio", "single"]) }
                    }
                }
            }
            H { text: "INPUT DEVICE" }
            Repeater {
                model: Audio.sources
                SettingRow { required property var modelData; label: modelData.description || modelData.nickname || modelData.name
                    Btn { icon: Audio.source === modelData ? "check" : "mic"; label: Audio.source === modelData ? "Default" : "Use"; active: Audio.source === modelData; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Audio.setDefaultSource(modelData) } }
            }
            Btn { icon: "gear"; label: "PulseAudio Volume Control"; onClicked: { Shell.run("pavucontrol"); Shell.closeAll() } }
        }
    }

    // ═══════════════ POWER ═══════════════
    Component {
        id: powerSec
        Column {
            spacing: 0
            readonly property var bat: UPower.displayDevice
            H { text: "MODES" }
            SettingRow { label: "Battery saver"; description: "Power-saver profile, the built-in screen at 60 Hz, still wallpaper, idle AI model unloaded."
                Toggle { checked: Modes.saver; onToggled: v => { if (v !== Modes.saver) Modes.toggleSaver() } } }
            SettingRow { label: "Battery saver on battery"; description: "Turns on by itself when the charger is pulled, and off again when it's plugged back in."
                Toggle { checked: Settings.autoSaver; onToggled: v => { Settings.autoSaver = v; if (v) Modes.autoSaver() } } }
            SettingRow {
                visible: nv.state !== "" && nv.state !== "unsupported"
                label: "Turn off the NVIDIA card on battery"
                description: nv.busy ? "One moment…"
                    : nv.state === "restart" ? "Restart your PC to finish turning this on."
                    : nv.state === "refused" ? "The NVIDIA driver does not allow this on your PC, so it saves nothing here. You can turn it off again."
                    : "It switches off when nothing uses it, and wakes for games and AI models. With the charger in it stays on. An HDMI monitor plugged in on battery may stay dark until you connect the charger."
                Toggle { checked: nv.state !== "off"; onToggled: v => nv.set(v) }
                // works with the assistant switched off too, so it does not go through its service
                Item {
                    id: nv
                    property string state: ""
                    property bool busy: false
                    function set(on) { if (busy) return; busy = true; nvSet.command = ["pkexec", "/usr/local/bin/mkos-nvidia-sleep", on ? "on" : "off"]; nvSet.running = true }
                    Process { id: nvGet; command: ["mkos-nvidia-sleep", "status"]; running: true
                        stdout: StdioCollector { onStreamFinished: nv.state = this.text.trim() } }
                    Process { id: nvSet
                        onExited: code => { nv.busy = false; nvGet.running = true
                            if (code !== 0) Notifs.notify("NVIDIA card", code === 126 || code === 127 ? "Not changed: the password was not given." : "This could not be changed.") } }
                }
            }
            SettingRow { label: "Game mode"; description: "Hands the whole GPU to your game: AI off, performance profile, no notifications, no blur or animations. Everything comes back when you turn it off."
                Toggle { checked: Modes.game; onToggled: v => { if (v !== Modes.game) Modes.toggleGame() } } }
            H { text: "PERFORMANCE" }
            SettingRow { label: "Thermal & power mode"; description: "The Linux power profile — plus the firmware's cooling mode on laptops that have one."
                Segmented { options: [{ value: "power-saver", label: "Quiet" }, { value: "balanced", label: "Balanced" }, { value: "performance", label: "Performance" }]; value: Power.profile; onSelected: v => { Power.profile = v; win.hwSet("profile", v) } } }
            H { text: "BATTERY" }
            Repeater {
                model: bat ? [["Charge", Math.round((bat.percentage > 1 ? bat.percentage : bat.percentage * 100)) + "%"],
                              ["State", ["Unknown", "Charging", "Discharging", "Empty", "Fully charged", "Pending charge", "Pending discharge"][bat.state] || "—"],
                              ["Health", bat.healthSupported ? Math.round(bat.healthPercentage) + "%" : "n/a"],
                              ["Energy", bat.energy.toFixed(1) + " / " + bat.energyCapacity.toFixed(1) + " Wh"],
                              ["Rate", Math.abs(bat.changeRate).toFixed(1) + " W"],
                              ["Model", bat.model || "—"]] : []
                SettingRow { label: modelData[0]; Text { text: modelData[1]; color: Theme.text2; font.family: Theme.fontMono; font.pixelSize: Theme.fontSm } }
            }
            // only what this machine actually has
            H { text: "HARDWARE  —  " + (win.hw.model || "") }
            SettingRow { visible: !!(win.hw.fans && win.hw.fans.present); label: "Fan"
                description: (win.hw.fans && win.hw.fans.present ? win.hw.fans.rpm + " rpm · " : "") + "Managed by the firmware — cooling follows the Thermal & power mode above."
                Icon { name: "fan"; size: 14; color: Theme.muted } }
            SettingRow { visible: !!(win.hw.keyboard && win.hw.keyboard.present); label: "Keyboard backlight"
                Segmented {
                    readonly property int maxLevel: win.hw.keyboard && win.hw.keyboard.max ? win.hw.keyboard.max : 3
                    // up to four stops, whatever range the keyboard's driver uses
                    options: (maxLevel <= 3 ? Array.from({ length: maxLevel + 1 }, (_, i) => i) : [0, Math.round(maxLevel / 3), Math.round(2 * maxLevel / 3), maxLevel])
                        .map((v, i, all) => ({ value: v, label: i === 0 ? "Off" : i === all.length - 1 ? "High" : all.length === 4 && i === 1 ? "Low" : "Mid" }))
                    value: win.hw.keyboard ? win.hw.keyboard.level : 0; onSelected: v => win.hwSet("keyboard", String(v)) } }
            SettingRow { visible: !!(win.hw.battery && win.hw.battery.charge_limit_supported); label: "Battery charge limit"; description: "Stops charging at this level to extend battery life."
                Segmented { options: [{ value: 60, label: "60%" }, { value: 80, label: "80%" }, { value: 100, label: "100%" }]; value: win.hw.battery ? win.hw.battery.charge_limit : 100; onSelected: v => win.hwSet("charge_limit", String(v)) } }
            SettingRow {
                id: gpuRow
                readonly property var mux: (win.hw.gpu && win.hw.gpu.mux) || ({})
                visible: !!mux.supported
                label: "GPU mode"
                description: mux.pending_reboot ? "Restart to switch to " + (mux.requested === "1" ? "Hybrid" : "NVIDIA only") + " — until then the current mode stays active."
                    : mux.value === "1" ? "Hybrid: the Intel GPU draws the desktop; the NVIDIA GPU sleeps until something needs it — AI models, games, or a monitor on its HDMI port. Best for battery."
                    : "NVIDIA only: the NVIDIA GPU draws every screen — most GPU performance, but it never sleeps (~15 W at idle)."
                Segmented { options: [{ value: "1", label: "Hybrid" }, { value: "0", label: "NVIDIA only" }]; value: gpuRow.mux.requested || gpuRow.mux.value || ""
                    onSelected: v => win.hwSet("gpu_mux", v === "1" ? "hybrid" : "dgpu") }
            }
            SettingRow { label: "Temperatures"; description: win.hw.temps ? Object.keys(win.hw.temps).map(k => k + " " + win.hw.temps[k] + "°C").join(" · ") : "…"; Icon { name: "sun"; size: 14; color: Theme.muted } }
            H { text: "SESSION" }
            SettingRow { label: "Sleep when idle"; description: Settings.sleepTimeout > 0 ? "Suspends after " + Settings.sleepTimeout + " minutes of inactivity" : "Never sleep automatically"
                Segmented {
                    options: [
                        { value: 0, label: "Never" },
                        { value: 5, label: "5m" },
                        { value: 10, label: "10m" },
                        { value: 15, label: "15m" },
                        { value: 30, label: "30m" },
                        { value: 60, label: "1h" }
                    ]
                    value: Settings.sleepTimeout
                    onSelected: v => Settings.sleepTimeout = parseInt(v)
                }
            }
            SettingRow { label: "Lock screen"; Btn { icon: "lock"; label: "Lock now"; onClicked: { Power.lock(); Shell.closeAll() } } }
            SettingRow { label: "Suspend"; Btn { icon: "moon"; label: "Sleep now"; onClicked: { Power.suspend(); Shell.closeAll() } } }
        }
    }

    // ═══════════════ WALLPAPER ═══════════════
    // A large preview of what is on the desktop now, then the collection as
    // 16:9 tiles. Live tiles play themselves while the pointer rests on them.
    Component {
        id: wallpaper
        Column {
            id: wpPage
            spacing: 12
            readonly property int cols: width > 820 ? 4 : 3
            readonly property real tileW: Math.floor((width - (cols - 1) * 14) / cols)
            readonly property var curVideo: Wallpaper.videos.find(x => x.path === Wallpaper.live) || null

            // ── now showing ──
            Item {
                width: parent.width; height: Math.round(width * 0.42)
                Rectangle {
                    anchors.fill: parent; radius: Theme.radiusLg + 4; clip: true; color: Theme.surface3
                    Image {
                        id: heroImg
                        anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true
                        sourceSize: Qt.size(1280, 720)
                        source: Wallpaper.isLive ? (wpPage.curVideo && wpPage.curVideo.thumb ? "file://" + wpPage.curVideo.thumb : "")
                                                 : (Wallpaper.current ? "file://" + Wallpaper.current : "")
                    }
                    Loader {              // the live one keeps moving here too
                        anchors.fill: parent
                        active: Wallpaper.isLive && !Wallpaper.liveSuspended && win.visible
                        source: Qt.resolvedUrl("../components/LivePreview.qml")
                        onLoaded: item.path = Wallpaper.live
                    }
                    Rectangle {
                        anchors.fill: parent
                        gradient: Gradient {
                            GradientStop { position: 0.45; color: "transparent" }
                            GradientStop { position: 1; color: Qt.rgba(0, 0, 0, 0.78) }
                        }
                    }
                    Column {
                        anchors { left: parent.left; bottom: parent.bottom; margins: 22 }
                        spacing: 4
                        Text { text: Wallpaper.isLive ? (Wallpaper.liveSuspended ? "LIVE · PAUSED ON BATTERY" : "LIVE WALLPAPER") : "WALLPAPER"
                               color: Qt.rgba(1, 1, 1, 0.7); font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.4 }
                        Text { text: Wallpaper.niceName(Wallpaper.isLive ? Wallpaper.live : Wallpaper.current) || "None"
                               color: "white"; font.family: Theme.font; font.pixelSize: 26; font.weight: Font.DemiBold }
                    }
                    Row {
                        anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
                        spacing: 6
                        Btn { icon: "pause"; label: "Stop live"; visible: Wallpaper.isLive; onClicked: Wallpaper.stopLive() }
                        Btn { icon: "refresh"; label: "Rescan"; onClicked: Wallpaper.refresh() }
                        Btn { icon: "image"; label: "Folder"; onClicked: { Shell.run("thunar ~/.local/share/wallpapers"); Shell.closeAll() } }
                    }
                }
            }

            // ── live ──
            H { text: "LIVE"; visible: Wallpaper.liveSupported }
            Text {
                visible: !Wallpaper.liveSupported
                width: parent.width; wrapMode: Text.WordWrap
                text: "Live wallpapers need mpvpaper. Install it with:  yay -S mpvpaper"
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
            Flow {
                width: parent.width; spacing: 14
                visible: Wallpaper.liveSupported
                Repeater {
                    model: Wallpaper.liveFiles
                    WpTile {
                        required property var modelData
                        width: wpPage.tileW
                        path: modelData.path; thumb: modelData.thumb || ""; live: true
                        cur: Wallpaper.isLive && Wallpaper.live === modelData.path
                        onPicked: Wallpaper.applyLive(modelData.path)
                    }
                }
            }
            SettingRow {
                visible: Wallpaper.liveSupported
                label: "Play on battery"
                description: Wallpaper.liveSuspended ? "On battery now — showing a still frame; the video resumes when you plug in."
                                                     : "Off saves power: a still frame shows while unplugged."
                Toggle { checked: Settings.liveOnBattery; onToggled: v => Settings.liveOnBattery = v }
            }

            SettingRow {
                label: "Colours follow the wallpaper"
                description: "Buttons and highlights take the wallpaper's own colour."
                Toggle { checked: Settings.accent === "wallpaper"; onToggled: v => Settings.accent = v ? "wallpaper" : "auto" }
            }

            // ── still ──
            H { text: "STILL" }
            Flow {
                width: parent.width; spacing: 14
                Repeater {
                    model: Wallpaper.stillFiles
                    WpTile {
                        required property var modelData
                        width: wpPage.tileW
                        path: modelData
                        cur: !Wallpaper.isLive && Wallpaper.current === modelData
                        onPicked: Wallpaper.apply(modelData)
                    }
                }
            }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; topPadding: 4
                text: "Add your own: drop images into ~/.local/share/wallpapers, or videos into its live folder."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
        }
    }

    // ═══════════════ PROFILES ═══════════════
    Component {
        id: profiles
        Column {
            spacing: 10
            Repeater {
                model: [
                    { id: "Normal", desc: "Balanced everyday desktop. Blue accent, stats hidden.", color: Theme.blue },
                    { id: "Development", desc: "Purple accent, CPU/RAM/GPU in the bar, performance power profile.", color: Theme.purple },
                    { id: "Cyber Lab", desc: "Green accent, all stats visible, notifications on.", color: Theme.green },
                    { id: "Presentation", desc: "Neutral accent, stats hidden, Do Not Disturb on, animations snappy.", color: Theme.text },
                ]
                Card {
                    required property var modelData
                    readonly property bool on: Settings.profile === modelData.id
                    height: 64
                    border.color: on ? Theme.alpha(modelData.color, 0.6) : Theme.border
                    color: on ? Theme.alpha(modelData.color, 0.10) : Theme.alpha(Theme.text, 0.04)
                    Row {
                        anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
                        spacing: 12
                        Rectangle { width: 14; height: 14; radius: 7; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text { text: modelData.id; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                            Text { text: modelData.desc; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                        }
                    }
                    Icon { visible: on; name: "check"; size: 16; color: modelData.color; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } }
                    MouseArea { anchors.fill: parent; onClicked: Settings.profile = modelData.id }
                }
            }
        }
    }

    // ═══════════════ HEALTH ═══════════════
    // mkos-doctor's findings, problems first, each with its fix
    Component {
        id: health
        Column {
            id: hc
            spacing: 0
            property var items: []
            property bool busy: false
            property string fixing: ""
            function run() { if (!probe.running) { busy = true; probe.running = true } }
            Component.onCompleted: run()
            Process {
                id: probe
                command: ["mkos-doctor", "--json"]
                stdout: StdioCollector { onStreamFinished: { try { hc.items = JSON.parse(this.text) } catch (e) {} hc.busy = false } }
            }
            Process {
                id: fixer
                onExited: { hc.fixing = ""; hc.run() }
            }
            readonly property int problems: items.filter(i => i.status === "fail" || i.status === "warn").length
            SettingRow {
                label: hc.busy ? "Checking…" : hc.problems === 0 ? "Everything looks fine" : hc.problems + (hc.problems === 1 ? " thing to look at" : " things to look at")
                description: "Services, disk, memory protection, GPU, power, temperatures, the AI, network, desktop and security. Same as `mkos-doctor` in a terminal."
                Btn { icon: "refresh"; label: "Check again"; onClicked: hc.run() }
            }
            Repeater {
                model: hc.items.filter(i => i.status !== "ok")
                SettingRow {
                    required property var modelData
                    label: (modelData.status === "fail" ? "✗  " : modelData.status === "warn" ? "!  " : "·  ") + modelData.title
                    description: [modelData.detail, modelData.fix && modelData.status !== "info" ? "→ " + modelData.fix : ""].filter(t => t).join("\n")
                    Btn {
                        visible: modelData.auto && (modelData.status === "fail" || modelData.status === "warn" || modelData.id === "tpm")
                        icon: hc.fixing === modelData.id ? "refresh" : "check"
                        label: hc.fixing === modelData.id ? "Fixing…" : "Fix"
                        onClicked: { if (fixer.running) return; hc.fixing = modelData.id; fixer.command = ["mkos-doctor", "--fix", modelData.id]; fixer.running = true }
                    }
                }
            }
            H { visible: hc.items.some(i => i.status === "ok"); text: "FINE" }
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: hc.items.filter(i => i.status === "ok").map(i => "✓ " + i.title).join("     ")
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; lineHeight: 1.4
            }
        }
    }

    // ═══════════════ AI ═══════════════
    Component {
        id: ai
        Column {
            spacing: 0
            SettingRow { label: "AI assistant"; description: Modes.aiOn ? "On — models load when you ask something and unload when idle." : "Off — the GPU and the model's memory are free. Stays off after a restart until you turn it on."
                Toggle { checked: Modes.aiOn; onToggled: v => { if (v !== Modes.aiOn) Modes.toggleAi() } } }
            H { width: parent.width; elide: Text.ElideRight; text: "THE RIGHT MODELS FOR THIS PC" + (Aios.recommended && Aios.recommended.gpu ? "  —  " + Aios.recommended.gpu : "") }
            Text {
                Component.onCompleted: Aios.loadRecommended()
                width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 4
                text: Aios.recommendFailed ? "This PC's hardware could not be read. Update MKOS, or run  mkos-models recommend  in a terminal."
                    : !Aios.recommended ? "Looking at your graphics card and memory…"
                    : "One is enough to start: take the first. They run on this PC and work without internet."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
            SettingRow {
                visible: !!Aios.recommended
                label: "Edition"
                description: Settings.modelEdition === "uncensored"
                    ? "Uncensored (abliterated): the same models with their refusals removed. They answer everything, wrong or harmful ideas too, so judge what they say yourself."
                    : "Standard: as their makers released them. They refuse some requests."
                Segmented { options: [{ value: "standard", label: "Standard" }, { value: "uncensored", label: "Uncensored" }]
                    value: Settings.modelEdition; onSelected: v => Settings.modelEdition = v }
            }
            Repeater {
                model: Aios.recommended ? Aios.recommended.picks : []
                SettingRow {
                    id: pickRow
                    required property var modelData
                    readonly property var m: Aios.edition(modelData)
                    readonly property bool offer: modelData.id !== "" && !m.installed && m.room && modelData.same_as === ""
                    label: modelData.title + (m.label ? "  ·  " + m.label : "")
                    description: modelData.what + ". " + modelData.why
                        + (!m.installed && modelData.covered ? (Settings.modelEdition === "uncensored" ? " You have the standard edition." : " You have the uncensored edition, one is enough.") : "")
                    Btn {
                        visible: modelData.id !== ""
                        icon: pickRow.offer ? "download" : pickRow.m.installed || modelData.same_as !== "" ? "check" : "x"
                        label: pickRow.m.installed ? "Installed" : modelData.same_as !== "" ? "Same as " + modelData.same_as
                             : !pickRow.m.room ? "Disk too full" : "Download  " + pickRow.m.size_gb.toFixed(1) + " GB"
                        opacity: pickRow.offer ? 1 : 0.6
                        onClicked: if (pickRow.offer) Aios.downloadModel(pickRow.m.id)
                    }
                }
            }
            Repeater {                                      // making pictures and videos: not a chat model, so it has its own rows
                model: Aios.recommended ? Aios.recommended.makers || [] : []
                SettingRow {
                    id: makeRow
                    required property var modelData
                    readonly property var m: Aios.edition(modelData)
                    readonly property bool offer: !m.installed && m.room
                    label: modelData.title + "  ·  " + m.label
                    description: modelData.what + ". " + modelData.runs
                        + (m.installed || modelData.covered ? " Say “make a " + (modelData.id === "make-videos" ? "video" : "picture") + " of …” to the assistant." : "")
                        + (Settings.modelEdition !== "uncensored" ? "" : modelData.alt ? " The part that reads your sentence comes without refusals." : " It has no refusals to remove, so both editions are the same.")
                    Btn {
                        icon: makeRow.offer ? "download" : makeRow.m.installed ? "check" : "x"
                        label: makeRow.m.installed ? "Installed" : !makeRow.m.room ? "Needs " + Math.ceil(makeRow.m.size_gb + 2) + " GB free" : "Download  " + makeRow.m.size_gb.toFixed(1) + " GB"
                        opacity: makeRow.offer ? 1 : 0.6
                        onClicked: if (makeRow.offer) Aios.downloadModel(makeRow.m.id)
                    }
                }
            }
            H { text: "MORE OF THE BEST OPEN MODELS"; visible: moreModels.count > 0 }
            Text {
                visible: moreModels.count > 0
                width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 4
                text: "Bigger models know more and answer slower. Take any you like; each line says how it will run on this PC."
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
            Repeater {
                id: moreModels
                model: Aios.recommended ? Aios.recommended.more || [] : []
                SettingRow {
                    id: moreRow
                    required property var modelData
                    readonly property var m: Settings.modelEdition === "uncensored" ? modelData.alt : modelData
                    readonly property bool offer: !m.installed && m.room
                    label: modelData.label + "  ·  " + modelData.params + " parameters"
                    description: modelData.desc + " " + m.runs + (modelData.note ? " " + modelData.note : "") + (!m.installed && modelData.covered ? " You have its other edition." : "")
                    Btn {
                        icon: moreRow.offer ? "download" : moreRow.m.installed ? "check" : "x"
                        label: moreRow.m.installed ? "Installed" : !moreRow.m.room ? "Needs " + Math.ceil(moreRow.m.size_gb + 2) + " GB free" : "Download  " + moreRow.m.size_gb.toFixed(1) + " GB"
                        opacity: moreRow.offer ? 1 : 0.6
                        onClicked: if (moreRow.offer) Aios.downloadModel(moreRow.m.id)
                    }
                }
            }
            H { text: "WHICH BRAIN ANSWERS  —  applies to the shell, browser UI, CLI and voice" }
            SettingRow {
                label: "Auto routing   ★ recommended"; description: "Classifies each request (code / debug / system / reasoning / chat / image) and picks the best available model. Keeps the loaded model when it is close enough, to avoid a 10–20 s swap."
                Btn { icon: Aios.autoRouting ? "check" : "layers"; label: Aios.autoRouting ? "Selected" : "Use"; active: Aios.autoRouting; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Aios.selectModel("auto") }
            }
            Repeater {
                model: Aios.models.filter(m => m.provider === "local" && m.available)
                SettingRow {
                    required property var modelData
                    label: modelData.label + "  ·  " + modelData.role + "   " + "★".repeat(modelData.quality) + "☆".repeat(5 - modelData.quality)
                    description: modelData.note + "  ·  " + modelData.speed + (modelData.measured && modelData.measured.tok_per_s ? " (" + modelData.measured.tok_per_s + " tok/s measured here)" : "") + "  ·  VRAM " + modelData.vram + "  ·  RAM " + modelData.ram
                    Btn {
                        icon: modelData.id === Aios.selectedModel ? "check" : modelData.paid ? "cloud" : "chip"
                        label: modelData.id === Aios.selectedModel ? "Selected" : "Use"
                        active: modelData.id === Aios.selectedModel; iconColor: active ? Theme.onAccent : Theme.text2
                        opacity: modelData.available ? 1 : 0.5
                        onClicked: if (modelData.available) Aios.selectModel(modelData.id)
                    }
                }
            }
            H { text: "CLOUD  —  " + (Aios.netOnline ? "internet reachable" : "OFFLINE: local models only") }
            SettingRow { label: "Let auto routing use cloud for"; description: "Only when a provider is configured and the budget mode allows it. Empty = never leave the machine automatically."
                Flow { width: 300; spacing: 4
                    Repeater { model: ["code", "debug", "sysadmin", "reasoning", "general"]
                        Btn { required property var modelData; label: modelData; active: Aios.preferCloudFor.indexOf(modelData) >= 0; iconSize: 0; icon: ""
                              onClicked: { const l = Aios.preferCloudFor.slice(); const i = l.indexOf(modelData); if (i >= 0) l.splice(i, 1); else l.push(modelData); Aios.setCloudFor(l) } } } } }
            Repeater {
                model: Aios.providers
                SettingRow {
                    required property var modelData
                    label: modelData.name + "   " + (modelData.paid ? "paid" : "free tier")
                    description: (modelData.enabled ? "enabled" : "disabled in providers.json") + " · key " + (modelData.configured ? "set" : "missing (" + modelData.key_env + " in aios.env)") + " · " + modelData.state + (modelData.reason ? " — " + modelData.reason : "") + " · quota " + modelData.quota + " · " + modelData.models.join(", ")
                    Icon { name: "cloud"; size: 14; color: modelData.state === "ok" ? Theme.green : modelData.state === "quota" || modelData.state === "offline" ? Theme.yellow : Theme.muted }
                }
            }
            H { text: "COST" }
            SettingRow { label: "Budget mode"; description: Aios.budgetMode === "ZERO_COST" || Aios.budgetMode === "LOCAL_ONLY" ? "No request can ever reach a paid provider." : Aios.budgetMode === "APPROVAL" ? "Each paid request must be approved first." : "Paid providers allowed (keys required)."
                Segmented { options: [{ value: "ZERO_COST", label: "₹0 local" }, { value: "FREE_ONLINE", label: "Free tiers" }, { value: "APPROVAL", label: "Ask first" }, { value: "UNRESTRICTED", label: "Open" }]; value: Aios.budgetMode === "LOCAL_ONLY" ? "ZERO_COST" : Aios.budgetMode; onSelected: v => Aios.setBudget(v) } }
            H { text: "BEHAVIOUR" }
            SettingRow { label: "Deep thinking"; description: "Qwen3 reasoning mode. Much better on hard questions, several times slower."; Toggle { checked: Aios.thinking; onToggled: v => Aios.setThinking(v) } }
            SettingRow { label: "Model in VRAM"; description: Aios.loadedModel ? Aios.loadedModel + " is loaded (leaves by itself after 5 min idle)" : "Nothing loaded — VRAM is free"
                Btn { visible: Aios.loadedModel !== ""; icon: "gpu"; label: "Free VRAM now"; onClicked: Aios.unload() } }
            SettingRow { label: "Memory & usage"; description: Aios.memoryObjects + " objects in the context store · " + Aios.runs + " model runs in the ledger · `ai usage` for per-model tokens, latency and failure rate"
                Row { spacing: 6
                    Btn { icon: "eye"; label: "Activity"; onClicked: Shell.open("activity") }
                    Btn { icon: "arrow"; label: "Open full UI"; onClicked: { Quickshell.execDetached(["xdg-open", Aios.base + "/"]); Shell.closeAll() } } } }
            H { text: "ANOTHER MODEL" }
            SettingRow {
                label: "Download by link"
                description: "Paste the address of a model's page on huggingface.co. MKOS finds the packed edition that runs on this PC, and tells you when it is a model for something else."
                Row {
                    spacing: 6
                    Rectangle {
                        width: 380; height: 32; radius: Theme.radiusSm
                        color: Theme.surface3; border.width: 1; border.color: Theme.border
                        TextInput {
                            id: hfInput
                            anchors { fill: parent; margins: 6 }
                            clip: true
                            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm
                            selectByMouse: true
                            Text { visible: !hfInput.text; text: "https://huggingface.co/owner/repo"; color: Theme.muted; font: parent.font; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                    Btn {
                        icon: "download"; label: "Download"; active: hfInput.text.trim().length > 3
                        onClicked: {
                            if (hfInput.text.trim().length > 3) {
                                Aios.downloadModel(hfInput.text.trim())
                                hfInput.text = ""
                            }
                        }
                    }
                }
            }
            H { text: "API KEYS & CONFIGURATION" }
            SettingRow {
                label: "Cloud API Keys"
                description: "Configure Anthropic, OpenAI, Gemini, Groq, OpenRouter keys in aios.env"
                Btn {
                    icon: "gear"; label: "Edit API Keys (aios.env)"
                    onClicked: Quickshell.execDetached(["kitty", "--title", "MKOS: API keys", "-e", "bash", "-c", "nano ~/aios/config/aios.env; systemctl --user restart aios.service"])
                }
            }
            Text { text: "Add your provider API keys (ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY, GROQ_API_KEY) into ~/aios/config/aios.env. Nothing is sent to a provider unless the budget mode allows it."; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; width: parent.width; wrapMode: Text.WordWrap; topPadding: 4 }
        }
    }
}
