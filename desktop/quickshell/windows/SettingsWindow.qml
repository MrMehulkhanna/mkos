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
    onOpenChanged: if (!open) { Aios.refreshWanted = Math.max(0, Aios.refreshWanted - 1); Net.setDiscovering(false); win.wifiPskFor = "" }

    property string wifiPskFor: ""
    property int aiTab: 0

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
        { group: "Gestures", action: "Control Center", keys: "4 fingers up" },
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
        width: Math.min(1000, parent.width - 60)
        height: Math.min(668, parent.height - 56)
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
            width: 204
            Rectangle {
                anchors { fill: parent; margins: 1 }
                topLeftRadius: Theme.radiusXl - 1; bottomLeftRadius: Theme.radiusXl - 1
                color: Theme.alpha(Theme.text, 0.022)
                Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right } width: 1; color: Theme.border }
            }
            // typing finds a page by its name or by what is on it; Enter opens the first
            Rectangle {
                id: finder
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                height: 32; radius: 10
                color: Theme.alpha(Theme.text, 0.05); border.width: 1; border.color: find.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
                Icon { id: glass; name: "search"; size: 14; color: Theme.text2; anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter } }
                TextInput {
                    id: find
                    anchors { left: glass.right; leftMargin: 9; right: parent.right; rightMargin: 12; top: parent.top; bottom: parent.bottom }
                    verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm
                    readonly property var found: Shell.settingsPages.filter(p => !text || (p.id + " " + p.words + " " + p.about).toLowerCase().indexOf(text.trim().toLowerCase()) >= 0)
                    Keys.onReturnPressed: if (found.length) { Shell.settingsSection = found[0].id; text = "" }
                    Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !find.text; text: "Search settings"; color: Theme.text2; font: find.font }
                }
            }
            // always in sight below the list: the App Store, one click away
            Rectangle {
                id: storeRow
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
                height: 36; radius: 10
                color: Theme.alpha(Theme.text, storeMa.containsMouse ? 0.09 : 0.045); border.width: 1; border.color: Theme.border
                Behavior on color { ColorAnimation { duration: Theme.fast } }
                Icon { id: storeMark; size: 15; name: "download"; color: Theme.accent; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter } }
                Text {
                    anchors { left: storeMark.right; leftMargin: 11; right: storeArrow.left; verticalCenter: parent.verticalCenter }
                    text: "App Store"; elide: Text.ElideRight
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                }
                Icon { id: storeArrow; size: 12; name: "arrow-right"; color: Theme.text2; anchors { right: parent.right; rightMargin: 11; verticalCenter: parent.verticalCenter } }
                MouseArea { id: storeMa; anchors.fill: parent; hoverEnabled: true; onClicked: Shell.open("store") }
            }
            // the list scrolls on short screens
            Flickable {
                id: side
                function show(y, h) { contentY = Math.max(0, Math.min(Math.max(contentY, y + h - height), y, contentHeight - height)) }     // the open page stays in sight
                anchors { top: finder.bottom; left: parent.left; right: parent.right; bottom: storeRow.top; margins: 12; topMargin: 10; bottomMargin: 6 }
                contentHeight: sideCol.height; clip: true
                boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: sideCol
                    width: parent.width
                    Repeater {
                        model: find.found
                        Item {
                            id: entry
                            required property var modelData
                            required property int index
                            readonly property bool on: Shell.settingsSection === modelData.id
                            readonly property color tint: Theme[modelData.tint]
                            readonly property int gap: index > 0 && find.found[index - 1].tint !== modelData.tint ? 8 : 0
                            width: parent.width; height: 30 + gap
                            onOnChanged: if (on) side.show(y, height + 8)
                            Rectangle {
                                anchors { fill: parent; topMargin: entry.gap; bottomMargin: 1 }
                                radius: 10
                                color: entry.on ? Theme.alpha(Theme.accent, 0.18) : sma.containsMouse ? Theme.alpha(Theme.text, 0.05) : "transparent"
                                Behavior on color { ColorAnimation { duration: Theme.fast } }
                                Icon { id: mark; size: 15; name: entry.modelData.icon; color: entry.on ? Theme.accent : Theme.text2; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter } }
                                Text {
                                    anchors { left: mark.right; leftMargin: 11; right: parent.right; verticalCenter: parent.verticalCenter }
                                    text: entry.modelData.id; elide: Text.ElideRight
                                    color: entry.on ? Theme.text : Theme.alpha(Theme.text, 0.78)
                                    font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                                }
                                MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; onClicked: Shell.settingsSection = entry.modelData.id }
                            }
                        }
                    }
                    Text { visible: find.found.length === 0; topPadding: 8; leftPadding: 8; text: "Nothing found"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
                }
            }
        }

        // ── content ──
        Flickable {
            id: flick
            anchors { top: parent.top; bottom: parent.bottom; left: sidebar.right; right: parent.right; leftMargin: 28; rightMargin: 28; topMargin: 1; bottomMargin: 1 }
            contentHeight: content.implicitHeight + 40
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: content
                width: flick.width
                topPadding: 22
                Item {
                    readonly property var page: Shell.settingsPages.find(p => p.id === Shell.settingsSection) || Shell.settingsPages[0]
                    width: parent.width; height: 58
                    id: pageMark
                    Column {
                        anchors { left: parent.left; leftMargin: 4; top: parent.top }
                        spacing: 2
                        Text { text: pageMark.page.id; color: Theme.text; font.family: Theme.font; font.pixelSize: 20; font.weight: Font.DemiBold; font.letterSpacing: -0.3 }
                        Text { text: pageMark.page.about; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
                    }
                }
                Loader {
                    width: parent.width
                    onLoaded: { flick.contentY = 0; arrive.restart() }
                    NumberAnimation on opacity { id: arrive; from: 0; to: 1; duration: Theme.normal }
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

    component H: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; topPadding: 20; bottomPadding: 7; leftPadding: 4 }
    component Note: Text { width: parent ? parent.width : 400; wrapMode: Text.WordWrap; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; lineHeight: 1.15 }
    component Slide: Slider { width: 210; icon: ""; valueWidth: 42 }
    // a figure with its name
    component Stat: Rectangle {
        property string name: ""
        property string value: ""
        height: 56; radius: 14; color: Theme.alpha(Theme.text, 0.035); border.width: 1; border.color: Theme.border
        Column {
            anchors { left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 2
            Text { width: parent.width; elide: Text.ElideRight; text: parent.parent.name; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs }
            Text { width: parent.width; elide: Text.ElideRight; text: parent.parent.value || "…"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium; font.features: { "tnum": 1 } }
        }
    }
    // a key of the keyboard
    component Cap: Rectangle {
        property string text: ""
        width: Math.max(26, capText.implicitWidth + 16); height: 26; radius: 7
        color: Theme.alpha(Theme.text, 0.075); border.width: 1; border.color: Theme.borderStrong
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1; leftMargin: 6; rightMargin: 6 } height: 1; color: Theme.alpha(Theme.text, 0.10) }
        Text { id: capText; anchors.centerIn: parent; text: parent.text; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
    }
    component Swatch: Rectangle {
        property color c: Theme.blue
        property bool on: false
        width: 24; height: 24; radius: 12; color: c
        border.width: on ? 3 : 1; border.color: on ? Theme.text : Theme.alpha(Theme.text, 0.2)
        signal clicked()
        MouseArea { anchors.fill: parent; onClicked: parent.clicked() }
    }
    component Btn: IconButton { weight: Font.Medium; iconSize: 14; implicitHeight: 29; padding: 12; radius: 9; restColor: Theme.alpha(Theme.text, 0.07); border.width: active ? 0 : 1; border.color: Theme.border }
    component Card: Rectangle { width: parent.width; radius: 14; color: Theme.alpha(Theme.text, 0.035); border.width: 1; border.color: Theme.border }

    // One job for the AI, and the model this PC gets for it in both editions.
    component JobCard: Rectangle {
        id: job
        property var pick: ({})
        readonly property string kind: pick.kind || (pick.make ? "make-" + pick.make + "s" : pick.id) || ""
        readonly property var hints: ({
            chat: ["send", "Ask anything, or say what to do: “sort my downloads by type”."],
            code: ["terminal", "Ask for a script, or paste one and ask what is wrong with it."],
            pictures: ["image", "Attach a picture and ask about it, or name it: “what is in photo.jpg?”"],
            videos: ["play", "Attach a video and ask about it, or name it: “what happens in party.mp4?”"],
            "make-pictures": ["sparkle", "Say “make a picture of a red fox in the snow”. Attach a photo to change it."],
            "make-videos": ["camera", "Say “make a video of waves at sunset”. Attach a photo to bring it to life."],
        })
        readonly property var hint: hints[kind] || ["sparkle", ""]
        width: parent ? parent.width : 400
        height: jobCol.implicitHeight + 44
        radius: Theme.radiusXl
        color: Theme.alpha(Theme.text, 0.03); border.width: 1; border.color: Theme.border
        Column {
            id: jobCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
            spacing: 18
            Row {
                spacing: 15
                Rectangle {
                    width: 44; height: 44; radius: 13
                    gradient: Gradient {
                        GradientStop { position: 0; color: Theme.alpha(Theme.accent, 0.34) }
                        GradientStop { position: 1; color: Theme.alpha(Theme.accent, 0.12) }
                    }
                    border.width: 1; border.color: Theme.alpha(Theme.accent, 0.35)
                    Icon { anchors.centerIn: parent; name: job.hint[0]; size: 21; color: Theme.text }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter; spacing: 3
                    Text { text: job.pick.title || ""; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.DemiBold; font.letterSpacing: -0.2 }
                    Text { text: job.pick.what || ""; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; width: jobCol.width - 60; elide: Text.ElideRight }
                }
            }
            Row {
                id: both
                visible: !!job.pick.id
                width: parent.width; spacing: 14
                ModelTile { width: (both.width - 14) / 2; edition: "Standard"; m: job.pick; shared: job.pick.same_as || ""; chosen: Settings.modelEdition !== "uncensored" || !(job.pick.alt && job.pick.alt.installed) }
                ModelTile { width: (both.width - 14) / 2; edition: "Uncensored"; m: job.pick.alt || ({}); visible: !!job.pick.alt; shared: job.pick.same_as || ""; chosen: Settings.modelEdition === "uncensored" || !job.pick.installed }
            }
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: (job.pick.why || job.pick.runs || "") + (job.pick.covered || job.pick.installed ? "  " + job.hint[1] : "")
                color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; lineHeight: 1.15
            }
        }
    }

    // ═══════════════ GENERAL ═══════════════
    Component {
        id: general
        Column {
            spacing: 0
            Grid {
                id: facts
                width: parent.width; columns: 2; spacing: 8
                Repeater {
                    model: [["Processor", win.sysInfo.cpu], ["Graphics", win.sysInfo.gpu], ["Memory", win.sysInfo.ram], ["Running for", win.sysInfo.uptime],
                            ["Name of this PC", win.sysInfo.host], ["Versions", "Linux " + (win.sysInfo.kernel || "").split("-")[0] + "  ·  Hyprland " + String(HyprOpts.hyprVersion || "").replace(/^v/, "")]]
                    Stat { required property var modelData; width: (facts.width - 8) / 2; name: modelData[0]; value: modelData[1] || "" }
                }
            }
            Group { title: "Updates"
                SettingRow { icon: "refresh-cw"
                    label: "Update MKOS"
                    description: "The newest desktop, tools and system packages. A window shows the progress and says if a restart is needed."
                    Btn {
                        icon: "refresh"; label: "Update"
                        onClicked: Shell.open("update")
                    }
                }
                SettingRow { icon: "sparkle"; visible: News.slides.length > 0
                    label: "What's new"
                    description: "What the last updates brought, with pictures."
                    Btn { label: "Show"; onClicked: News.show() }
                }
                SettingRow { icon: "bell"
                    label: "Tell me about new versions"
                    description: "A notification when an update is ready. MKOS looks every hour and installs nothing by itself."
                    Toggle { checked: Settings.updateNotice; onToggled: v => { Settings.updateNotice = v; if (v) Updates.look() } }
                }
            }
            Group { title: "Start-up"
                SettingRow { icon: "lock"
                    id: lockRow
                    property bool on: false
                    readonly property string flag: Quickshell.env("HOME") + "/.config/mkos/lock-at-login"
                    label: "Ask for my password when the computer starts"
                    description: "The desktop starts behind the lock screen. A PC with a login screen asks already."
                    Toggle { checked: lockRow.on; onToggled: v => { lockRow.on = v; Quickshell.execDetached(["bash", "-c", v ? 'mkdir -p "${1%/*}" && touch "$1"' : 'rm -f "$1"', "lock", lockRow.flag]) } }
                    Process { running: true; command: ["test", "-e", lockRow.flag]; onExited: code => lockRow.on = code === 0 }
                }
            }
            Group { title: "Assistant service"
                SettingRow { icon: "sparkle"; label: "Assistant"; description: Aios.online ? "Running · " + Aios.memoryObjects + " things remembered · " + Aios.runs + " answers so far" : "Not running"
                    Row { spacing: 6
                        Btn { icon: "refresh"; label: "Restart"; onClicked: { Shell.run("systemctl --user restart aios.service"); Aios.refresh() } }
                        Btn { icon: "arrow"; label: "Open in browser"; onClicked: Quickshell.execDetached(["xdg-open", Aios.base + "/"]) }
                    }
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
                height: 148
                SystemClock { id: dtClock; precision: Settings.showSeconds ? SystemClock.Seconds : SystemClock.Minutes }
                Column {
                    anchors.centerIn: parent
                    spacing: 6
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: Qt.formatDateTime(dtClock.date, Settings.clock24h ? (Settings.showSeconds ? "HH:mm:ss" : "HH:mm") : (Settings.showSeconds ? "h:mm:ss AP" : "h:mm AP"))
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 46; font.weight: Font.DemiBold; font.letterSpacing: -1; font.features: { "tnum": 1 }
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: Qt.formatDateTime(dtClock.date, "dddd, MMMM d, yyyy")
                        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
                    }
                }
            }
            Group { title: "Time zone"
                SettingRow { icon: "clock"
                    label: "Set by the internet"
                    description: "Finds your time zone and keeps the clock exact"
                    Row {
                        spacing: 6
                        Btn {
                            icon: "refresh"; label: "Set now"
                            onClicked: Quickshell.execDetached(["mkos-time", "auto"])
                        }
                        Btn {
                            icon: "edit"; label: "Choose"
                            onClicked: Quickshell.execDetached(["kitty", "--title", "Select Timezone", "-e", "mkos-time", "pick"])
                        }
                    }
                }
                SettingRow { icon: "wrench"
                    label: "Same time in Windows"
                    description: "For PCs that start Windows too: both then show the right time"
                    Btn {
                        icon: "wrench"; label: "Match them"
                        onClicked: Quickshell.execDetached(["mkos-time", "dualboot"])
                    }
                }
            }
            Group { title: "How the clock looks"
                SettingRow { icon: "clock"; label: "24-hour clock"; Toggle { checked: Settings.clock24h; onToggled: v => Settings.clock24h = v } }
                SettingRow { icon: "gauge"; label: "Show seconds"; Toggle { checked: Settings.showSeconds; onToggled: v => Settings.showSeconds = v } }
            }
        }
    }

    // ═══════════════ APPEARANCE ═══════════════
    Component {
        id: appearance
        Column {
            spacing: 0
            Group { title: "Colour"
                SettingRow { icon: "eye"
                    label: "Accent colour"; description: "A follows the active profile, the picture follows your wallpaper"
                    Row {
                        spacing: 8
                        Rectangle {
                            width: 28; height: 28; radius: 14; color: Theme.surface3
                            border.width: Settings.accent === "auto" ? 3 : 1; border.color: Settings.accent === "auto" ? Theme.text : Theme.alpha(Theme.text, 0.2)
                            Text { anchors.centerIn: parent; text: "A"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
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
            }
            Group { title: "Glass"
                SettingRow { icon: "layers"; label: "Transparency"; description: "How far panels let the desktop through"
                    Slide { value: Settings.transparency; valueText: Math.round((1 - Settings.transparency) * 100) + "%"; onMoved: v => Settings.transparency = Math.max(0.2, Math.min(1, v)) } }
                SettingRow { icon: "cloud"; label: "Background blur"; description: "Frosted glass behind see-through windows and panels"
                    Toggle { checked: HyprOpts.blur; onToggled: v => { HyprOpts.set("decoration:blur:enabled", v ? 1 : 0); Settings.blur = v } } }
                SettingRow { icon: "maximize"; label: "Panel corner radius"; description: "How round the corners of panels are"
                    Slide { value: (Settings.radius - 6) / 20; valueText: Settings.radius + " px"; onMoved: v => Settings.radius = Math.round(6 + v * 20) } }
            }
            Group { title: "Motion and desktop"
                SettingRow { icon: "gauge"; label: "Animation intensity"
                    Segmented { options: [{ value: 0, label: "Off" }, { value: 0.7, label: "Snappy" }, { value: 1, label: "Normal" }, { value: 1.5, label: "Slow" }]; value: Settings.animations; onSelected: v => Settings.animations = v } }
                SettingRow { icon: "play"; label: "Window animations"; description: "Smooth motion when windows open, close and move"
                    Toggle { checked: HyprOpts.animations; onToggled: v => HyprOpts.set("animations:enabled", v ? 1 : 0) } }
                SettingRow { icon: "grid"; label: "Home screen items"; description: "Apps, files and widgets on the wallpaper. Right-click the wallpaper to add some."
                    Toggle { checked: Settings.homeVisible; onToggled: v => Settings.homeVisible = v } }
                SettingRow { icon: "sun"; label: "Ambient glow"; description: "Drifting coloured light over still wallpapers. It changes their colours. Pauses on battery and under fullscreen apps."
                    Toggle { checked: Settings.ambientEnabled; onToggled: v => Settings.ambientEnabled = v } }
            }
        }
    }

    // ═══════════════ DOCK ═══════════════
    Component {
        id: dockSec
        Column {
            spacing: 0
            Group {
                SettingRow { icon: "dock"; label: "Show dock"; description: "Disable to fully maximize screen area on laptops"
                    Toggle { checked: Settings.dockVisible; onToggled: v => Settings.dockVisible = v } }
                SettingRow { icon: "grow"; label: "Icon size"; description: "Bigger icons are easier to hit"
                    Slide { value: (Settings.dockIconSize - 32) / 40; valueText: Settings.dockIconSize + " px"; onMoved: v => Settings.dockIconSize = Math.round(32 + v * 40) } }
                SettingRow { icon: "arrow"; label: "Bottom lift"; description: Settings.dockOffset === 0 ? "Screen edge (default)" : (Settings.dockOffset + " px above bottom")
                    Slide { value: Settings.dockOffset / 60; valueText: Settings.dockOffset + " px"; onMoved: v => Settings.dockOffset = Math.round(v * 60) } }
                SettingRow { icon: "eye-off"; label: "Auto-hide"; description: "Reveal by moving the mouse to the bottom edge"
                    Toggle { checked: Settings.dockAutoHide; onToggled: v => Settings.dockAutoHide = v } }
                SettingRow { icon: "maximize"; label: "Hide over fullscreen apps"; description: "Get the dock out of the way of videos and games"
                    Toggle { checked: Settings.dockHideOnFullscreen; onToggled: v => Settings.dockHideOnFullscreen = v } }
                SettingRow { icon: "monitor"; label: "Show on every monitor"
                    Toggle { checked: Settings.dockAllScreens; onToggled: v => Settings.dockAllScreens = v } }
            }
            H { text: "Apps in the dock" }
            Flow {
                width: parent.width; spacing: 6
                Repeater {
                    model: Settings.dockFavorites
                    Rectangle {
                        required property var modelData
                        required property int index
                        readonly property var entry: DesktopEntries.byId(modelData) || DesktopEntries.heuristicLookup(modelData)
                        height: 38; width: fr.width + 26; radius: 12
                        color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: Theme.border
                        Row {
                            id: fr; anchors.centerIn: parent; spacing: 9
                            Image { width: 20; height: 20; sourceSize: Qt.size(40, 40); source: entry ? Quickshell.iconPath(entry.icon, true) : ""; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: entry ? entry.name : modelData; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; anchors.verticalCenter: parent.verticalCenter }
                            Icon { name: "x"; size: 12; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter
                                MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: { const f = Settings.dockFavorites.slice(); f.splice(index, 1); Settings.dockFavorites = f } } }
                        }
                    }
                }
            }
            Item { width: 1; height: 14 }
            Rectangle {
                width: parent.width; height: 42; radius: 13
                color: Theme.alpha(Theme.text, 0.05); border.width: 1; border.color: addInput.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
                TextInput { id: addInput; anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                    verticalAlignment: TextInput.AlignVCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; clip: true
                    Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !addInput.text; text: "Add an app: type its name"; color: Theme.muted; font: addInput.font } }
            }
            Flow {
                width: parent.width; spacing: 8; topPadding: 12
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
            spacing: 18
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
                        Text { text: "Keep these display settings?"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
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
                height: arrangeCol.implicitHeight + 40
                Column {
                    id: arrangeCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
                    spacing: 4
                    Text { text: "Arrange screens"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: "Drag a screen to where it sits on your desk — beside, above or below another. The pointer crosses where they touch. A PC sharing your mouse and keyboard shows dashed: drag it to the other side to move it. Hold Shift while dropping to skip edge snapping."
                        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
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
                height: oledCol.implicitHeight + 40
                border.color: Display.hasOled ? Theme.alpha(Theme.accent, 0.4) : Theme.border
                Column {
                    id: oledCol
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
                    spacing: 8
                    Row {
                        spacing: 10
                        Icon { name: "monitor"; size: 18; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            Text {
                                text: Display.internal ? (Display.internal.model || Display.internal.name)
                                    + (Display.hasOled ? "   OLED" : "") : ""
                                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold
                            }
                            Text {
                                text: Display.internal ? `${Display.internal.w}×${Display.internal.h} · ${Display.internal.refresh} Hz`
                                    + (Display.internal.hdr_nits ? ` · HDR ${Math.round(Display.internal.hdr_nits)} nits` : "")
                                    + (Display.internal.vendor ? ` · ${Display.internal.vendor}` : "") : ""
                                color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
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
                        Slide {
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
                        visible: Display.hasOled
                        label: "Burn-in protection  ★ recommended"
                        description: (Settings.idleMode !== "off" ? Display.idleText(true) : "Off: a still picture, like the lock screen, can stay on for a long time.")
                        Toggle { checked: Settings.idleMode !== "off"; onToggled: v => Display.setIdle(v ? "oled" : "off") }
                    }
                    SettingRow {
                        visible: !Display.hasOled
                        label: "Screen off when idle"
                        description: Display.idleText(true) + " Stays on after a restart."
                        Toggle { checked: Settings.idleMode !== "off"; onToggled: v => Display.setIdle(v ? "screenoff" : "off") }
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
                    height: mcol.implicitHeight + 40
                    Column {
                        id: mcol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
                        spacing: 8
                        Row {
                            spacing: 10
                            Icon { name: "monitor"; size: 18; color: modelData.focused ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Column {
                                Text { text: modelData.name + (modelData.description ? "  ·  " + modelData.description : ""); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold; elide: Text.ElideRight; width: mcol.width - 40 }
                                Text {
                                    text: `${modelData.w}×${modelData.h} @ ${modelData.refresh} Hz  ·  scale ${modelData.scale}`
                                        + (modelData.mirrorName ? `  ·  mirroring ${modelData.mirrorName}` : `  ·  position ${modelData.x},${modelData.y}`)
                                    color: modelData.mirrorName ? Theme.accent : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                                }
                            }
                        }
                        Text { text: "Resolution"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; topPadding: 4 }
                        Flow {
                            width: parent.width; spacing: 6
                            Repeater {
                                model: modes
                                Btn {
                                    required property var modelData
                                    readonly property bool cur: modelData.split("@")[0] === `${mcol.parent.modelData.w}x${mcol.parent.modelData.h}`
                                                                && Math.abs(parseFloat(modelData.split("@")[1]) - (mcol.parent.modelData.refreshExact || 0)) < 0.6
                                    icon: ""; label: modelData.replace(".00Hz", "Hz").replace(/\.\d+Hz/, "Hz"); active: cur
                                    onClicked: Display.setMode(mcol.parent.modelData.name, modelData.replace("Hz", ""))
                                }
                            }
                        }
                        Text { text: "Size of everything"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; topPadding: 4 }
                        Segmented {
                            options: [{ value: 1, label: "1×" }, { value: 1.25, label: "1.25×" }, { value: 1.5, label: "1.5×" }, { value: 2, label: "2×" }]
                            value: Math.round(modelData.scale * 4) / 4
                            // mode = PHYSICAL resolution (never × scale); scale is a separate arg
                            onSelected: v => Display.setMode(modelData.name, `${modelData.w}x${modelData.h}@${modelData.refreshExact || 60}`, v)
                        }
                        Text { visible: !modelData.isPrimary && Display.panels.length > 1; text: "Where it stands"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; topPadding: 4 }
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
            Group { gap: 0
                SettingRow { icon: "moon"
                    label: "Night light"
                    description: "Warmer colours, easier on the eyes at night"
                    Toggle { checked: EyeComfort.enabled; onToggled: EyeComfort.toggle() }
                }
                SettingRow { icon: "sun"
                    label: "Warmth"
                    description: "How strong the night light is"
                    Slide {
                        value: EyeComfort.intensity; valueText: Math.round(EyeComfort.intensity * 100) + "%"
                        fillColor: EyeComfort.enabled ? Theme.accent : Theme.muted
                        onMoved: v => EyeComfort.intensity = v
                    }
                }
            }
            Note { text: "A new mode or scale shows at once and goes back by itself after 15 seconds unless you press Keep — so a mode a monitor can't show never leaves it dark. Kept settings are saved for this computer and come back after a restart." }
        }
    }

    // ═══════════════ SCREEN SHARE ═══════════════
    Component {
        id: screenShareSec
        Column {
            spacing: 0
            Group { note: "Two PCs with MKOS talk to each other directly over your Wi-Fi or a cable, nothing goes through the internet. The other PC becomes one more screen beside this one, or shows the same picture, with sound. The first time it asks for a four-digit code."
                SettingRow { icon: "cast"
                    label: "Screen share"
                    description: Share.serving
                        ? "Currently sharing on port " + Share.port + " (" + Share.clients + (Share.clients === 1 ? " viewer" : " viewers") + ") · PIN: " + (Share.pairCode || "----")
                        : (Share.viewing ? "Viewing " + Share.viewTarget + " fullscreen" : "Open the screen share window to share or connect · Super+D")
                    Btn {
                        icon: "monitor"
                        label: Share.serving ? "Sharing — Open" : (Share.viewing ? "Viewing — Open" : "Open")
                        onClicked: Shell.open("share")
                    }
                }

                SettingRow { icon: "wifi"
                    label: "Let other PCs find this one"
                    description: Share.serving ? "Screen sharing is active on this PC." : "Turn on to advertise this PC on local Wi-Fi."
                    Toggle { checked: Share.serving; onToggled: v => v ? Share.start() : Share.stop() }
                }
            }
        }
    }

    // ═══════════════ TOUCHPAD & MOUSE ═══════════════
    Component {
        id: touchpadSec
        Column {
            spacing: 0
            // ── what the touchpad can do besides pointing: on or off, and shown step by step ──
            Rectangle {
                id: padHero
                readonly property bool on: Settings.padEdges || Settings.padCorner
                width: parent.width; height: 212; radius: Theme.radiusXl
                border.width: 1; border.color: Theme.alpha(Theme.teal, 0.28)
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.alpha(Theme.teal, 0.05) }
                    GradientStop { position: 1; color: Theme.alpha(Theme.teal, 0.17) }
                }
                Column {
                    anchors { left: parent.left; leftMargin: 26; right: padShow.left; rightMargin: 26; verticalCenter: parent.verticalCenter }
                    spacing: 7
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Volume, brightness and music, right on the touchpad"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.DemiBold; font.letterSpacing: -0.2 }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: Pad.here ? "Slide along its edges, or hold its corner for a whole panel of controls." : Pad.denied ? "The touchpad can't be read yet, see below. You can look at how it works already." : "No touchpad was found on this PC. You can still look at how it works."; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; lineHeight: 1.15 }
                    Row {
                        topPadding: 10; spacing: 16
                        Btn { icon: "play"; iconSize: 13; label: "How to use it"; active: true; activeColor: Theme.teal; implicitHeight: 36; padding: 16; onClicked: Shell.open("padguide") }
                        Row {
                            visible: Pad.here; spacing: 10; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: 5
                            Toggle { id: padSwitch; checked: padHero.on; onToggled: v => { Settings.padEdges = v; Settings.padCorner = v } }
                            Text { text: padHero.on ? "On" : "Off"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold; anchors.verticalCenter: padSwitch.verticalCenter }
                        }
                    }
                }
                PadPicture {
                    id: padShow
                    anchors { right: parent.right; rightMargin: 26; verticalCenter: parent.verticalCenter }
                    width: 258; height: 156
                    playing: win.open
                    act: ["volume", "light", "song", "corner"][round % 4]
                }
            }
            Group { title: "Pointer"
                SettingRow { icon: "touchpad"
                    label: "Pointer speed"
                    description: "How fast the pointer moves"
                    Slide {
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
                SettingRow { icon: "sliders"
                    label: "Scroll speed"
                    description: "How far two fingers scroll"
                    Slide {
                        value: Math.max(0, Math.min(1, (HyprOpts.touchpadScrollFactor - 0.2) / 1.8))
                        valueText: HyprOpts.touchpadScrollFactor.toFixed(1) + "x"
                        onMoved: v => {
                            const f = 0.2 + (v * 1.8)
                            HyprOpts.setTouchpadScrollFactor(f)
                            Settings.touchpadScrollFactor = f
                        }
                    }
                }

            }
            Group { title: "Gestures"
                SettingRow { icon: "swap"
                    label: "Natural scrolling"
                    description: "The page follows your fingers, as on a phone"
                    Toggle {
                        checked: HyprOpts.touchpadNaturalScroll
                        onToggled: v => {
                            HyprOpts.setTouchpadNaturalScroll(v)
                            Settings.touchpadNaturalScroll = v
                        }
                    }
                }
                SettingRow { icon: "mouse"
                    label: "Tap to click"
                    description: "One finger clicks, two fingers do a right click"
                    Toggle {
                        checked: HyprOpts.touchpadTapToClick
                        onToggled: v => {
                            HyprOpts.setTouchpadTapToClick(v)
                            Settings.touchpadTapToClick = v
                        }
                    }
                }
                SettingRow { icon: "grow"
                    label: "Tap and drag"
                    description: "Tap twice and hold to move things or mark text"
                    Toggle {
                        checked: HyprOpts.touchpadTapAndDrag
                        onToggled: v => {
                            HyprOpts.setTouchpadTapAndDrag(v)
                            Settings.touchpadTapAndDrag = v
                        }
                    }
                }
                SettingRow { icon: "layers"
                    label: "Three and four fingers"
                    description: "Three left or right: next workspace. Up: everything open. Four up: Control Center"
                    Toggle {
                        checked: Settings.touchGestures
                        onToggled: v => HyprOpts.setGestures(v)
                    }
                }

            }
            Group { title: "Volume, brightness and music"
                SettingRow { icon: "info"
                    visible: Pad.denied
                    label: "The touchpad can't be read"
                    description: "Your account has to be in the group “input” for this. In a terminal: sudo usermod -aG input $USER, then log in again."
                }
                SettingRow { icon: "sliders"
                    visible: Pad.here
                    label: "Slide along the edges"
                    description: (Settings.padSwap ? "Left edge: brightness. Right edge: volume." : "Left edge: volume. Right edge: brightness.") + " Top edge: forward and back in the song. Slow is fine, quick goes further"
                    Toggle { checked: Settings.padEdges; onToggled: v => Settings.padEdges = v }
                }
                SettingRow { icon: "volume-high"
                    visible: Pad.here && Settings.padEdges
                    label: "Volume is on the"
                    Segmented {
                        options: [{ value: false, label: "Left" }, { value: true, label: "Right" }]
                        value: Settings.padSwap; onSelected: v => Settings.padSwap = v
                    }
                }
                SettingRow { icon: "gauge"
                    visible: Pad.here && Settings.padEdges
                    label: "Slide speed"
                    description: "How much one slide changes"
                    Slide {
                        value: Math.max(0, Math.min(1, (Settings.padSpeed - 0.5) / 1.5))
                        valueText: Settings.padSpeed.toFixed(1) + "x"
                        onMoved: v => Settings.padSpeed = Math.round((0.5 + v * 1.5) * 10) / 10
                    }
                }
                SettingRow { icon: "touchpad"
                    visible: Pad.here
                    label: "Control pad"
                    description: "Rest a finger in the top right corner of the touchpad: the whole pad becomes sliders and music buttons. Also Super+Shift+P"
                    Row {
                        spacing: 12
                        Btn { icon: "touchpad"; label: "Show it"; anchors.verticalCenter: parent.verticalCenter; onClicked: { Shell.closeAll(); Pad.open() } }
                        Toggle { anchors.verticalCenter: parent.verticalCenter; checked: Settings.padCorner; onToggled: v => Settings.padCorner = v }
                    }
                }

            }
            H { text: "Each touchpad on its own"; visible: HyprOpts.touchpadsList.length > 0 }
            Group {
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
                                        text: modelData.name + (modelData.hasOverride ? "  ·  has its own speed" : "  ·  follows the speed above")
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
                                label: "Its pointer speed"
                                    Slide {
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
            }
        }
    }

    // ═══════════════ WINDOWS ═══════════════
    Component {
        id: windowsSec
        Column {
            spacing: 0
            Group {
                SettingRow { icon: "split-h"; label: "Inner gaps"; description: "Between two windows"
                    Slide { value: HyprOpts.gapsIn / 30; valueText: HyprOpts.gapsIn + " px"; onMoved: v => HyprOpts.set("general:gaps_in", Math.round(v * 30)) } }
                SettingRow { icon: "maximize"; label: "Outer gaps"; description: "Between the windows and the edge of the screen"
                    Slide { value: HyprOpts.gapsOut / 60; valueText: HyprOpts.gapsOut + " px"; onMoved: v => HyprOpts.set("general:gaps_out", Math.round(v * 60)) } }
                SettingRow { icon: "minus"; label: "Border size"; description: "The line around the window you are using"
                    Slide { value: HyprOpts.border / 6; valueText: HyprOpts.border + " px"; onMoved: v => HyprOpts.set("general:border_size", Math.round(v * 6)) } }
                SettingRow { icon: "restore"; label: "Window rounding"; description: "How round their corners are"
                    Slide { value: HyprOpts.rounding / 30; valueText: HyprOpts.rounding + " px"; onMoved: v => HyprOpts.set("decoration:rounding", Math.round(v * 30)) } }
                SettingRow { icon: "eye"; label: "Active window opacity"; description: "Below 100 % the wallpaper shines through"
                    Slide { value: HyprOpts.activeOpacity; valueText: Math.round(HyprOpts.activeOpacity * 100) + "%"; onMoved: v => HyprOpts.set("decoration:active_opacity", Math.max(0.5, v).toFixed(2)) } }
                SettingRow { icon: "play"; label: "Animations"; Toggle { checked: HyprOpts.animations; onToggled: v => HyprOpts.set("animations:enabled", v ? 1 : 0) } }
                SettingRow { icon: "x"; label: "Window buttons"; description: "Where minimise, maximise and close sit in the top bar"
                    Segmented { options: [{ value: "left", label: "Left" }, { value: "right", label: "Right" }]
                        value: Settings.winButtons; onSelected: v => Settings.winButtons = v } }
                SettingRow { icon: "arrange"; label: "Snap at the screen edges"; description: "Drag a window to the left or right edge for half the screen, a corner for a quarter, the top to maximise"
                    Toggle { checked: Settings.edgeSnap; onToggled: v => Settings.edgeSnap = v } }
                SettingRow { icon: "mouse"; label: "Focus follows the pointer"
                    description: Settings.focusFollowsMouse ? "Hovering a window focuses it. The bar's buttons act on whatever the pointer last crossed."
                                                            : "Off: a window is focused when you click it, so the bar's buttons always act on the one you are using."
                    Toggle { checked: Settings.focusFollowsMouse; onToggled: v => { Settings.focusFollowsMouse = v; HyprOpts.set("input:follow_mouse", v ? 1 : 2) } } }
                SettingRow { icon: "touchpad"; label: "Touchpad gestures"; description: "3-finger swipe to switch workspaces, up for the overview, down for the desktop"
                    Toggle { checked: Settings.touchGestures; onToggled: v => HyprOpts.setGestures(v) } }
                SettingRow { icon: "refresh"; label: "Window looks"; description: "Changes show at once and stay after a restart."
                    Btn { icon: "refresh"; label: "Back to the MKOS defaults"; onClicked: HyprOpts.resetOptions() } }
            }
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
                width: parent.width; height: 42; radius: 13
                color: Theme.alpha(Theme.text, 0.05); border.width: 1; border.color: scSearch.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
                TextInput { id: scSearch; anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                    verticalAlignment: TextInput.AlignVCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; clip: true
                    onTextChanged: sc.query = text
                    Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !scSearch.text; text: "Search " + (win.bindList.length ? win.bindList.length + " " : "") + "shortcuts"; color: Theme.muted; font: scSearch.font } }
            }
            Repeater {
                model: sc.rows.map(r => r.group).filter((g, i, all) => all.indexOf(g) === i)
                Group {
                    id: family
                    required property string modelData
                    title: modelData
                    Repeater {
                        model: sc.rows.filter(r => r.group === family.modelData)
                        SettingRow {
                            id: keyRow
                            required property var modelData
                            height: 50
                            label: modelData.action
                            Row {
                                spacing: 8
                                Repeater {
                                    model: keyRow.modelData.keys.split("   or   ").slice(0, 3)
                                    Row {
                                        id: combo
                                        required property string modelData
                                        required property int index
                                        spacing: 4
                                        Text { visible: combo.index > 0; text: "or"; rightPadding: 4; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; anchors.verticalCenter: parent.verticalCenter }
                                        Repeater { model: combo.modelData.split(" + "); Cap { required property string modelData; text: modelData } }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Text { visible: sc.rows.length === 0; text: "No shortcut matches “" + sc.query + "”"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; topPadding: 14 }
        }
    }

    // ═══════════════ NETWORK ═══════════════
    Component {
        id: network
        Column {
            spacing: 0
            // one look when the page opens, then only when "Scan" is pressed; a field in use holds the list still
            Component.onCompleted: { win.wifiPskFor = ""; Net.joinFailed = ""; Net.scan() }
            Component.onDestruction: Net.holdWifi = false
            Binding { target: Net; property: "holdWifi"; value: win.wifiPskFor !== "" || Net.joining !== "" || overNets.hovered }
            Timer { id: wifiUp; interval: 2500; onTriggered: Net.scan(true) }        // the card needs a moment after it is switched on
            Connections { target: Net
                function onWifiEnabledChanged() { if (Net.wifiEnabled) wifiUp.restart(); else win.wifiPskFor = "" }
                function onJoined(ssid) { if (win.wifiPskFor === ssid) win.wifiPskFor = "" }
                function onJoinFailedChanged() { if (Net.joinFailed) win.wifiPskFor = Net.joinFailed }
            }
            Group {
                SettingRow { icon: "wifi"
                    label: "Wi-Fi"
                    description: Net.wifiScanning ? "Looking for networks…" : Net.label
                    Row {
                        spacing: 8
                        Btn {
                            enabled: Net.wifiEnabled && !Net.wifiScanning
                            icon: "search"; label: "Scan"
                            onClicked: Net.scan(true)
                        }
                        Toggle { anchors.verticalCenter: parent.verticalCenter; checked: Net.wifiEnabled; onToggled: v => Net.setWifi(v) }
                    }
                }
                SettingRow { icon: "ethernet"; label: "Connectivity"; description: Net.online ? "Internet reachable" : "Limited or offline"
                    Btn { icon: "gear"; label: "More options"; onClicked: { Shell.run("nm-connection-editor"); Shell.closeAll() } } }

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
            }
            Group { title: "Hotspot"
                SettingRow { icon: "wifi"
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
                SettingRow { icon: "key"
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
            }
            Group { title: "Networks"; visible: Net.wifiEnabled && Net.wifiList.length > 0
                HoverHandler { id: overNets }
                Repeater {
                    model: ScriptModel { values: Net.wifiList; objectProp: "ssid" }
                    Column {
                        id: netRow
                        required property var modelData
                        readonly property string ssid: modelData.ssid
                        readonly property var  live: Net.wifi(ssid)
                        readonly property bool on: Net.ssid === ssid
                        readonly property bool known: Net.wifiSaved.includes(ssid) || !!live && live.known
                        readonly property bool asking: win.wifiPskFor === ssid && !on
                        function join() { if (psk.text.length > 0) Net.connectWifi(ssid, psk.text) }
                        width: parent.width
                        SettingRow { icon: "wifi"; tint: netRow.on ? Theme.green : Theme.text2
                            label: netRow.ssid
                            description: Net.joining === netRow.ssid ? "Connecting…"
                                : (netRow.on ? "Connected · " : netRow.known ? "Saved · " : netRow.modelData.open ? "Open · " : "") + (netRow.on ? Math.round(Net.strength * 100) : netRow.modelData.signal) + "% signal"
                            Row {
                                spacing: 6
                                Btn { visible: netRow.on; icon: "x"; label: "Disconnect"; onClicked: if (netRow.live) netRow.live.disconnect() }
                                Btn { visible: !netRow.on && !netRow.asking; enabled: Net.joining === ""
                                    readonly property bool free: netRow.known || netRow.modelData.open
                                    icon: free ? "check" : "lock"; label: free ? "Connect" : "Join"
                                    onClicked: { Net.joinFailed = ""; if (free) Net.connectWifi(netRow.ssid); else win.wifiPskFor = netRow.ssid } }
                                Btn { visible: netRow.asking && Net.joining === ""; icon: "x"; label: "Cancel"; onClicked: { Net.joinFailed = ""; win.wifiPskFor = "" } }
                                Btn { visible: netRow.known && !netRow.on && Net.joining === ""; icon: "trash"; onClicked: Net.forgetWifi(netRow.ssid) }
                            }
                        }
                        Rectangle {
                            visible: netRow.asking
                            onVisibleChanged: { psk.text = ""; if (visible) { psk.forceActiveFocus(); Qt.callLater(inSight) } }
                            function inSight() {         // opened at the lower edge: bring the whole field up
                                const y = mapToItem(flick.contentItem, 0, 0).y
                                flick.contentY = Math.max(0, Math.min(Math.max(flick.contentY, y + height + 40 - flick.height), Math.max(0, flick.contentHeight - flick.height)))
                            }
                            width: parent.width - 36; x: 18; height: 46; radius: 14
                            color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: Theme.alpha(Net.joinFailed === netRow.ssid ? Theme.red : Theme.accent, 0.5)
                            Row {
                                anchors.fill: parent
                                anchors.leftMargin: 14; anchors.rightMargin: 8
                                spacing: 8
                                TextInput {
                                    id: psk
                                    width: parent.width - joinBtn.width - showPassBtn.width - 24
                                    height: parent.height
                                    verticalAlignment: TextInput.AlignVCenter
                                    clip: true
                                    readOnly: Net.joining !== ""        // not disabled: that would take the cursor away
                                    echoMode: showPassBtn.active ? TextInput.Normal : TextInput.Password
                                    color: Theme.text
                                    font.family: Theme.font
                                    font.pixelSize: Theme.fontSm
                                    onTextEdited: Net.joinFailed = ""
                                    Text {
                                        anchors.fill: parent
                                        verticalAlignment: Text.AlignVCenter
                                        elide: Text.ElideRight
                                        visible: !psk.text
                                        text: "Password for " + netRow.ssid
                                        color: Theme.muted
                                        font: psk.font
                                    }
                                    Keys.onReturnPressed: netRow.join()
                                    Keys.onEnterPressed: netRow.join()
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
                                    enabled: Net.joining === ""
                                    icon: "check"; label: Net.joining === netRow.ssid ? "Connecting…" : "Connect"; active: true; iconColor: Theme.onAccent
                                    onClicked: netRow.join()
                                }
                            }
                        }
                        Text {
                            visible: netRow.asking && Net.joinFailed === netRow.ssid
                            x: 32; topPadding: 6; bottomPadding: 4
                            text: "That did not work. Check the password and try again."
                            color: Theme.red; font.family: Theme.font; font.pixelSize: Theme.fontXs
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

            Group {
                SettingRow { icon: "bluetooth"; label: "Bluetooth"; description: Net.btLabel; Toggle { enabled: Net.btAvailable; checked: Net.btEnabled; onToggled: v => Net.setBt(v) } }
                SettingRow { icon: "search"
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
                            anchors.verticalCenter: parent.verticalCenter
                            enabled: Net.btEnabled
                            checked: Net.btScanning
                            onToggled: v => { if (v) Net.startBtScan(30); else Net.stopBtScan() }
                        }
                    }
                }
            }
            Group { title: "Devices"
                Repeater {
                    model: Net.btDevices.slice().sort((a, b) => (b.connected - a.connected) || (b.paired - a.paired))
                    SettingRow {
                        required property var modelData
                        icon: "bluetooth"; tint: modelData.connected ? Theme.accent : Theme.text2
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
            }
            Item { width: 1; height: 16 }
            Btn { icon: "gear"; label: "More options"; onClicked: { Shell.run("blueman-manager"); Shell.closeAll() } }
        }
    }

    // ═══════════════ AUDIO ═══════════════
    Component {
        id: audio
        Column {
            spacing: 0
            Group {
                SettingRow { icon: "volume-high"; label: "Output volume"; description: Audio.sinkName
                    Slider { width: 250; valueWidth: 46; icon: Audio.icon; value: Audio.muted ? 0 : Audio.volume; onMoved: v => Audio.setVolume(v); onIconClicked: Audio.toggleMute() } }
                SettingRow { icon: "mic"; label: "Input volume"; description: Audio.sourceName
                    Slider { width: 250; valueWidth: 46; icon: "mic"; fillColor: Theme.green; value: Audio.micMuted ? 0 : Audio.micVolume; onMoved: v => Audio.setMicVolume(v); onIconClicked: Audio.toggleMicMute() } }
            }
            Group { title: "Speakers"
                Repeater {
                    model: Audio.sinks
                    SettingRow { required property var modelData; icon: "volume-high"; tint: Audio.sink === modelData ? Theme.accent : Theme.text2; label: modelData.description || modelData.nickname || modelData.name
                        Btn { icon: Audio.sink === modelData ? "check" : "volume-high"; label: Audio.sink === modelData ? "Default" : "Use"; active: Audio.sink === modelData; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Audio.setDefaultSink(modelData) } }
                }
            // ── several speakers at once, in sync (mkos-audio together) ──
            }
            Group { title: "Several speakers at once"; note: "All of them play the same moment together: the faster ones wait for the slowest. While a shared screen sends sound, the other PC's speakers join in."
                Item {
                    id: together
                    width: parent.width; height: togetherCol.implicitHeight
                    property var picked: []
                    property bool on: Audio.sink && Audio.sink.name === "mkos-together"
                    Column {
                        id: togetherCol; readonly property bool isGroup: true; width: parent.width; spacing: 0
                        Repeater {
                            model: Audio.sinks.filter(n => n.name !== "mkos-together")
                            SettingRow {
                                required property var modelData
                                icon: "volume-high"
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
                            spacing: 8; topPadding: 14; bottomPadding: 14; leftPadding: 18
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
            }
            Group { title: "Microphones"
                Repeater {
                    model: Audio.sources
                    SettingRow { required property var modelData; icon: "mic"; tint: Audio.source === modelData ? Theme.accent : Theme.text2; label: modelData.description || modelData.nickname || modelData.name
                        Btn { icon: Audio.source === modelData ? "check" : "mic"; label: Audio.source === modelData ? "Default" : "Use"; active: Audio.source === modelData; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Audio.setDefaultSource(modelData) } }
                }
            }
            Item { width: 1; height: 16 }
            Btn { icon: "gear"; label: "More options"; onClicked: { Shell.run("pavucontrol"); Shell.closeAll() } }
        }
    }

    // ═══════════════ POWER ═══════════════
    Component {
        id: powerSec
        Column {
            spacing: 0
            readonly property var bat: UPower.displayDevice
            Group { title: "Modes"
                SettingRow { icon: "leaf"; label: "Battery saver"; description: "Power-saver profile, the built-in screen at 60 Hz, still wallpaper, idle AI model unloaded."
                    Toggle { checked: Modes.saver; onToggled: v => { if (v !== Modes.saver) Modes.toggleSaver() } } }
                SettingRow { icon: "battery"; label: "Battery saver on battery"; description: "Turns on by itself when the charger is pulled, and off again when it's plugged back in."
                    Toggle { checked: Settings.autoSaver; onToggled: v => { Settings.autoSaver = v; if (v) Modes.autoSaver() } } }
                SettingRow { icon: "gpu"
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
                SettingRow { icon: "gamepad"; label: "Game mode"; description: "Hands the whole GPU to your game: AI off, performance profile, no notifications, no blur or animations. Everything comes back when you turn it off."
                    Toggle { checked: Modes.game; onToggled: v => { if (v !== Modes.game) Modes.toggleGame() } } }
            }
            Group { title: "Performance"
                SettingRow { icon: "gauge"; label: "Thermal & power mode"; description: "The Linux power profile — plus the firmware's cooling mode on laptops that have one."
                    Segmented { options: [{ value: "power-saver", label: "Quiet" }, { value: "balanced", label: "Balanced" }, { value: "performance", label: "Performance" }]; value: Power.profile; onSelected: v => { Power.profile = v; win.hwSet("profile", v) } } }
            }
            H { text: "Battery"; visible: !!bat }
            Grid {
                id: cells
                visible: !!bat; width: parent.width; columns: 3; spacing: 12
                Repeater {
                    model: bat ? [["Charge", Math.round((bat.percentage > 1 ? bat.percentage : bat.percentage * 100)) + " %"],
                                  ["State", ["Unknown", "Charging", "On battery", "Empty", "Full", "Waiting to charge", "Waiting"][bat.state] || "—"],
                                  ["Health", bat.healthSupported ? Math.round(bat.healthPercentage) + " %" : "Not reported"],
                                  ["Energy", bat.energy.toFixed(1) + " of " + bat.energyCapacity.toFixed(1) + " Wh"],
                                  [bat.state === 1 ? "Charging with" : "Using", Math.abs(bat.changeRate).toFixed(1) + " W"],
                                  ["Battery", bat.model || "—"]] : []
                    Stat { required property var modelData; width: (cells.width - 24) / 3; name: modelData[0]; value: modelData[1] }
                }
            }
            // only what this machine actually has
            Group { title: "Hardware" + (win.hw.model ? "  ·  " + win.hw.model : "")
                SettingRow { icon: "fan"; visible: !!(win.hw.fans && win.hw.fans.present); label: "Fan"
                    description: (win.hw.fans && win.hw.fans.present ? win.hw.fans.rpm + " rpm · " : "") + "Managed by the firmware — cooling follows the Thermal & power mode above."
                     }
                SettingRow { icon: "keyboard"; visible: !!(win.hw.keyboard && win.hw.keyboard.present); label: "Keyboard backlight"
                    Segmented {
                        readonly property int maxLevel: win.hw.keyboard && win.hw.keyboard.max ? win.hw.keyboard.max : 3
                        // up to four stops, whatever range the keyboard's driver uses
                        options: (maxLevel <= 3 ? Array.from({ length: maxLevel + 1 }, (_, i) => i) : [0, Math.round(maxLevel / 3), Math.round(2 * maxLevel / 3), maxLevel])
                            .map((v, i, all) => ({ value: v, label: i === 0 ? "Off" : i === all.length - 1 ? "High" : all.length === 4 && i === 1 ? "Low" : "Mid" }))
                        value: win.hw.keyboard ? win.hw.keyboard.level : 0; onSelected: v => win.hwSet("keyboard", String(v)) } }
                SettingRow { icon: "battery"; visible: !!(win.hw.battery && win.hw.battery.charge_limit_supported); label: "Battery charge limit"; description: "Stops charging at this level to extend battery life."
                    Segmented { options: [{ value: 60, label: "60%" }, { value: 80, label: "80%" }, { value: 100, label: "100%" }]; value: win.hw.battery ? win.hw.battery.charge_limit : 100; onSelected: v => win.hwSet("charge_limit", String(v)) } }
                SettingRow { icon: "gpu"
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
                SettingRow { icon: "sun"; label: "Temperatures"; description: win.hw.temps ? Object.keys(win.hw.temps).map(k => k + " " + win.hw.temps[k] + "°C").join(" · ") : "…";  }
            }
            Group { title: "Sleep and lock"
                SettingRow { icon: "moon"; label: "Sleep when idle"; description: Settings.sleepTimeout > 0 ? "Suspends after " + Settings.sleepTimeout + " minutes of inactivity" : "Never sleep automatically"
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
                SettingRow { icon: "lock"; label: "Lock screen"; Btn { icon: "lock"; label: "Lock now"; onClicked: { Power.lock(); Shell.closeAll() } } }
                SettingRow { icon: "power"; label: "Suspend"; Btn { icon: "moon"; label: "Sleep now"; onClicked: { Power.suspend(); Shell.closeAll() } } }
            }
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
            H { text: "Live"; visible: Wallpaper.liveSupported; topPadding: 14; bottomPadding: 0 }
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
            Group { gap: 8
                SettingRow { icon: "battery"
                    visible: Wallpaper.liveSupported
                    label: "Play on battery"
                    description: Wallpaper.liveSuspended ? "On battery now — showing a still frame; the video resumes when you plug in."
                                                         : "Off saves power: a still frame shows while unplugged."
                    Toggle { checked: Settings.liveOnBattery; onToggled: v => Settings.liveOnBattery = v }
                }

                SettingRow { icon: "eye"
                    label: "Colours follow the wallpaper"
                    description: "Buttons and highlights take the wallpaper's own colour."
                    Toggle { checked: Settings.accent === "wallpaper"; onToggled: v => Settings.accent = v ? "wallpaper" : "auto" }
                }
            }

            // ── still ──
            H { text: "Still"; topPadding: 14; bottomPadding: 0 }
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
            spacing: 14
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
                    height: 84
                    border.color: on ? Theme.alpha(modelData.color, 0.6) : Theme.border
                    color: on ? Theme.alpha(modelData.color, 0.10) : Theme.alpha(Theme.text, 0.04)
                    Row {
                        anchors { left: parent.left; leftMargin: 22; verticalCenter: parent.verticalCenter }
                        spacing: 18
                        Rectangle { width: 36; height: 36; radius: 18; color: Theme.alpha(modelData.color, 0.2); border.width: 1; border.color: Theme.alpha(modelData.color, 0.5); Rectangle { anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: modelData.color } anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text { text: modelData.id; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
                            Text { text: modelData.desc; topPadding: 3; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
                        }
                    }
                    Icon { visible: on; name: "check"; size: 20; color: modelData.color; anchors { right: parent.right; rightMargin: 24; verticalCenter: parent.verticalCenter } }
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
            Group {
                SettingRow { icon: hc.busy ? "refresh" : hc.problems ? "info" : "check"; tint: hc.busy ? Theme.text2 : hc.problems ? Theme.yellow : Theme.green
                    label: hc.busy ? "Checking…" : hc.problems === 0 ? "Everything looks fine" : hc.problems + (hc.problems === 1 ? " thing to look at" : " things to look at")
                    description: "Services, disk, memory protection, GPU, power, temperatures, the AI, network, desktop and security."
                    Btn { icon: "refresh"; label: "Check again"; onClicked: hc.run() }
                }
            }
            Group { title: "To look at"
                Repeater {
                    model: hc.items.filter(i => i.status !== "ok")
                    SettingRow {
                        required property var modelData
                        icon: modelData.status === "fail" ? "x" : "info"; tint: modelData.status === "fail" ? Theme.red : modelData.status === "warn" ? Theme.yellow : Theme.text2
                        label: modelData.title
                        description: [modelData.detail, modelData.fix && modelData.status !== "info" ? "→ " + modelData.fix : ""].filter(t => t).join("\n")
                        Btn {
                            visible: modelData.auto && (modelData.status === "fail" || modelData.status === "warn" || modelData.id === "tpm")
                            icon: hc.fixing === modelData.id ? "refresh" : "check"
                            label: hc.fixing === modelData.id ? "Fixing…" : "Fix"
                            onClicked: { if (fixer.running) return; hc.fixing = modelData.id; fixer.command = ["mkos-doctor", "--fix", modelData.id]; fixer.running = true }
                        }
                    }
                }
            }
            Group { title: "Fine"
                Repeater {
                    model: hc.items.filter(i => i.status === "ok")
                    SettingRow { required property var modelData; height: 50; icon: "check"; tint: Theme.green; label: modelData.title }
                }
            }
        }
    }

    // ═══════════════ AI ═══════════════
    Component {
        id: ai
        Column {
            id: aiPage
            readonly property var jobs: Aios.recommended ? Aios.recommended.picks.concat(Aios.recommended.makers || []) : []
            readonly property int ready: jobs.filter(j => j.installed || j.covered || (j.alt && j.alt.installed)).length
            Component.onCompleted: Aios.loadRecommended()

            // ── on or off, what this PC has, how many of the jobs it can do ──
            Rectangle {
                width: parent.width; height: 150; radius: Theme.radiusXl
                border.width: 1; border.color: Theme.alpha(Theme.accent, 0.26)
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.alpha(Theme.accent, Modes.aiOn ? 0.17 : 0.05) }
                    GradientStop { position: 1; color: Theme.alpha(Theme.purple, Modes.aiOn ? 0.09 : 0.03) }
                }
                Column {
                    anchors { left: parent.left; leftMargin: 26; right: aiSwitch.left; rightMargin: 30; top: parent.top; topMargin: 24 }
                    spacing: 5
                    Text { text: Modes.aiOn ? "The assistant is on" : "The assistant is off"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.DemiBold; font.letterSpacing: -0.2 }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: Modes.aiOn ? "A model loads when you ask something and leaves again when you are done." : "It uses no memory and no power, and stays off until you turn it on."; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
                }
                Toggle { id: aiSwitch; anchors { right: parent.right; rightMargin: 26; top: parent.top; topMargin: 28 } checked: Modes.aiOn; onToggled: v => { if (v !== Modes.aiOn) Modes.toggleAi() } }
                Row {
                    anchors { left: parent.left; leftMargin: 26; bottom: parent.bottom; bottomMargin: 22 }
                    spacing: 9
                    Repeater {
                        model: !Aios.recommended ? [] : [["gpu", String(Aios.recommended.gpu || "No graphics card for this").replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "") + (Aios.recommended.vram_gb ? ", " + Math.round(Aios.recommended.vram_gb) + " GB" : "")],
                                ["memory", ([4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128].find(n => n >= Aios.recommended.ram_gb) || Aios.recommended.ram_gb) + " GB of memory"], ["folder", Math.floor(Aios.recommended.disk_free_gb) + " GB free"], ["check", aiPage.ready + " of " + aiPage.jobs.length + " jobs ready"]]
                        Rectangle {
                            required property var modelData
                            width: fact.width + 24; height: 30; radius: 15; color: Theme.alpha(Theme.text, 0.07)
                            Row {
                                id: fact; anchors.centerIn: parent; spacing: 7
                                Icon { name: modelData[0]; size: 14; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: modelData[1]; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                            }
                        }
                    }
                }
            }
            Item {
                width: parent.width; height: 84
                Segmented { anchors.verticalCenter: parent.verticalCenter; size: 40
                    options: [{ value: 0, label: "Models for each job" }, { value: 1, label: "How it answers" }, { value: 2, label: "Online and cost" }]
                    value: win.aiTab; onSelected: v => win.aiTab = v }
            }

            // ── a model for each job, in both editions ──
            Column {
                visible: win.aiTab === 0
                width: parent.width
                Note {
                    bottomPadding: 16; leftPadding: 4; font.pixelSize: Theme.fontMd
                    text: Aios.recommendFailed ? "This PC's hardware could not be read. Update MKOS, or run  mkos-models recommend  in a terminal."
                        : !Aios.recommended ? "Looking at your graphics card and memory…"
                        : "Picked for the graphics card and memory of this PC. They work without internet, and the first one is enough to start."
                }
                Column {
                    width: parent.width; spacing: 18
                    Repeater { model: aiPage.jobs; JobCard { required property var modelData; pick: modelData } }
                }
                Group { title: "Standard or uncensored"
                    SettingRow { icon: "swap"
                        visible: !!Aios.recommended
                        label: "When both editions are here"
                        description: Settings.modelEdition === "uncensored"
                            ? "The uncensored one answers. Its refusals were removed, so it answers everything, wrong or harmful ideas too: judge what it says yourself."
                            : "The standard one answers, as its makers released it. It refuses some requests."
                        Segmented { options: [{ value: "standard", label: "Standard" }, { value: "uncensored", label: "Uncensored" }]
                            value: Settings.modelEdition; onSelected: v => Settings.modelEdition = v }
                    }
                }
                Group { title: "More of the best open models"; note: "Bigger models know more and answer slower. Each line says how it runs on this PC."
                    Repeater {
                        id: moreModels
                        model: Aios.recommended ? (Aios.recommended.more || []).filter(m => !aiPage.jobs.some(j => j.id === m.id)) : []
                        SettingRow {
                            id: moreRow
                            icon: "chip"
                            required property var modelData
                            readonly property var m: Settings.modelEdition === "uncensored" ? modelData.alt : modelData
                            readonly property bool eyes: m.installed && m.get_gb > 0       // it chats, its picture reader is not here yet
                            readonly property var  dl: Aios.downloads[m.id] || null
                            readonly property bool busy: !!dl && (dl.state === "loading" || dl.state === "checking") && (eyes || !m.installed)
                            readonly property bool offer: !busy && (!m.installed || eyes) && m.room
                            label: modelData.label + "  ·  " + modelData.params + " parameters"
                            description: modelData.desc + " " + m.runs + (modelData.note ? " " + modelData.note : "") + (!m.installed && modelData.covered ? " You have its other edition." : "")
                                + (eyes ? " With one more part it also understands pictures and videos." : "")
                            Btn {
                                icon: moreRow.busy ? "pause" : moreRow.offer ? "download" : moreRow.m.installed ? "check" : "x"
                                label: moreRow.busy ? (moreRow.dl.state === "checking" ? "Checking" : Math.floor(100 * moreRow.dl.have / Math.max(1, moreRow.dl.size)) + " %")
                                     : moreRow.eyes ? "Let it see  " + moreRow.m.get_gb.toFixed(1) + " GB" : moreRow.m.installed ? "Installed"
                                     : !moreRow.m.room ? "Needs " + Math.ceil(moreRow.m.get_gb + 2) + " GB free" : "Download  " + moreRow.m.get_gb.toFixed(1) + " GB"
                                opacity: moreRow.offer || moreRow.busy ? 1 : 0.6
                                onClicked: moreRow.busy ? Aios.pauseModel(moreRow.m.id) : moreRow.offer ? Aios.getModel(moreRow.m.id) : undefined
                            }
                        }
                    }
                }
                Group { title: "Another model"
                    SettingRow { icon: "download"
                        label: "Download by link"
                        description: "Paste the address of a model's page on huggingface.co. MKOS finds the packed edition that runs on this PC, and tells you when it is a model for something else."
                        Row {
                            spacing: 6
                            Rectangle {
                                width: 300; height: 32; radius: Theme.radiusSm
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
                }
            }

            Column {
                visible: win.aiTab === 1
                width: parent.width
                Group { title: "Which model answers"; note: "This counts everywhere: in the desktop, in the browser, on the command line and by voice."
                    SettingRow { icon: "sparkle"
                        label: "Choose the right one each time"; description: "Looks at what you ask and takes the best model here for it. Recommended."
                        Btn { icon: Aios.autoRouting ? "check" : "layers"; label: Aios.autoRouting ? "Selected" : "Use"; active: Aios.autoRouting; iconColor: active ? Theme.onAccent : Theme.text2; onClicked: Aios.selectModel("auto") }
                    }
                    Repeater {
                        model: Aios.models.filter(m => m.provider === "local" && m.available)
                        SettingRow {
                            required property var modelData
                            icon: "chip"; tint: modelData.id === Aios.selectedModel ? Theme.accent : Theme.text2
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
                }
                Group { title: "How it works"
                    SettingRow { icon: "brain"; label: "Deep thinking"; description: "Thinks before it answers: better on hard questions, several times slower."; Toggle { checked: Aios.thinking; onToggled: v => Aios.setThinking(v) } }
                    SettingRow { icon: "gpu"; label: "In the graphics card now"; description: Aios.loadedModel ? Aios.loadedModel + " . It leaves by itself after 5 minutes without a question" : "Nothing, its memory is free"
                        Btn { visible: Aios.loadedModel !== ""; icon: "gpu"; label: "Free it now"; onClicked: Aios.unload() } }
                    SettingRow { icon: "pulse"; label: "What it did"; description: Aios.memoryObjects + " things remembered  ·  " + Aios.runs + " answers so far"
                        Row { spacing: 6
                            Btn { icon: "eye"; label: "Activity"; onClicked: Shell.open("activity") }
                            Btn { icon: "arrow"; label: "Open in browser"; onClicked: { Quickshell.execDetached(["xdg-open", Aios.base + "/"]); Shell.closeAll() } } } }
                }
            }

            Column {
                visible: win.aiTab === 2
                width: parent.width
                Group { title: "What it may cost"
                    SettingRow { icon: "gauge"; label: "Spending"; description: Aios.budgetMode === "ZERO_COST" || Aios.budgetMode === "LOCAL_ONLY" ? "No request can ever reach a paid provider." : Aios.budgetMode === "APPROVAL" ? "Each paid request must be approved first." : "Paid providers allowed (keys required)."
                        Segmented { options: [{ value: "ZERO_COST", label: "₹0 local" }, { value: "FREE_ONLINE", label: "Free tiers" }, { value: "APPROVAL", label: "Ask first" }, { value: "UNRESTRICTED", label: "Open" }]; value: Aios.budgetMode === "LOCAL_ONLY" ? "ZERO_COST" : Aios.budgetMode; onSelected: v => Aios.setBudget(v) } }
                }
                Group { title: "Online models" + (Aios.netOnline ? "" : "  ·  no internet now")
                    SettingRow { icon: "cloud"; label: "May be asked for"; description: "Nothing chosen means: never leave this PC by itself. It also needs a key and a cost setting that allows it."
                        Flow { width: 300; spacing: 4
                            Repeater { model: ["code", "debug", "sysadmin", "reasoning", "general"]
                                Btn { required property var modelData; label: modelData; active: Aios.preferCloudFor.indexOf(modelData) >= 0; iconSize: 0; icon: ""
                                      onClicked: { const l = Aios.preferCloudFor.slice(); const i = l.indexOf(modelData); if (i >= 0) l.splice(i, 1); else l.push(modelData); Aios.setCloudFor(l) } } } } }
                    Repeater {
                        model: Aios.providers
                        SettingRow {
                            required property var modelData
                            icon: "cloud"; tint: modelData.state === "ok" ? Theme.green : Theme.text2
                            label: modelData.name + "  ·  " + (modelData.paid ? "paid" : "free tier")
                            description: (modelData.enabled ? "enabled" : "disabled in providers.json") + " · key " + (modelData.configured ? "set" : "missing (" + modelData.key_env + " in aios.env)") + " · " + modelData.state + (modelData.reason ? " — " + modelData.reason : "") + " · quota " + modelData.quota + " · " + modelData.models.join(", ")
                        }
                    }
                }
                Group { title: "Keys"; note: "Nothing goes to a provider unless the spending setting above allows it."
                    SettingRow { icon: "key"; label: "Your keys"; description: "For Anthropic, OpenAI, Google, Groq or OpenRouter, if you use one of them"
                        Btn { icon: "edit"; label: "Edit"; onClicked: Quickshell.execDetached(["kitty", "--title", "MKOS: API keys", "-e", "bash", "-c", "nano ~/aios/config/aios.env; systemctl --user restart aios.service"]) } }
                }
            }
        }
    }
}
