import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import "root:/Config"
import "root:/Services"
import "root:/components"

// The home screen: apps, files, folders and small widgets on the wallpaper,
// behind every window. Drag to arrange, double-click to open, right-click for
// the menu, drop files from the file manager onto it.
PanelWindow {
    id: home
    required property var modelData
    screen: modelData

    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "mkos-home"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    visible: Settings.homeVisible

    readonly property int cellW: 104
    readonly property int cellH: 112
    readonly property int left_: 22
    readonly property int top_: 56                              // below the bar
    readonly property int cols: Math.max(1, Math.floor((width - left_ * 2) / cellW))
    readonly property int rows: Math.max(1, Math.floor((height - top_ - 76) / cellH))
    onColsChanged: Home.columns = cols
    onRowsChanged: Home.rows = rows
    Component.onCompleted: { Home.columns = cols; Home.rows = rows }
    function col(x) { return Math.round((x - left_) / cellW) }
    function row(y) { return Math.round((y - top_) / cellH) }

    readonly property var hyprMon: Hyprland.monitorFor(screen)
    readonly property bool covered: !!(hyprMon && hyprMon.activeWorkspace && hyprMon.activeWorkspace.hasFullscreen)
    function has(w) { return Home.items.some(i => i.t === "widget" && i.id === w) }

    // the numbers are only measured while a widget that shows them can be seen
    readonly property bool wantsSys: visible && !covered && has("system")
    readonly property bool wantsWeather: visible && has("weather")
    property bool _sys: false
    property bool _weather: false
    function count() {
        if (wantsSys !== _sys) { _sys = wantsSys; Sys.active = Math.max(0, Sys.active + (_sys ? 1 : -1)) }
        if (wantsWeather !== _weather) { _weather = wantsWeather; Weather.active = Math.max(0, Weather.active + (_weather ? 1 : -1)) }
    }
    onWantsSysChanged: count()
    onWantsWeatherChanged: count()
    Component.onDestruction: { if (_sys) Sys.active = Math.max(0, Sys.active - 1); if (_weather) Weather.active = Math.max(0, Weather.active - 1) }

    SystemClock { id: clock; precision: SystemClock.Minutes }
    readonly property var player: Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values[0] || null

    property int picked: -1                                     // the selected item
    property int dragging: -1

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPressed: m => {
            home.picked = -1
            if (m.button === Qt.RightButton) menu.openAt(m.x, m.y, -1)
            else menu.shown = false
        }
    }
    DropArea {
        id: drop
        anchors.fill: parent
        keys: ["text/uri-list"]
        onDropped: d => {
            for (const u of d.urls) {
                const s = String(u)
                if (s.startsWith("file://")) Home.addPath(decodeURIComponent(s.slice(7)), home.col(d.x - home.cellW / 2), home.row(d.y - home.cellH / 2))
                break
            }
            d.accept(Qt.LinkAction)                             // a pointer to the file: it stays where it is
        }
    }
    Rectangle {                                                 // where it will land
        readonly property var it: home.dragging >= 0 ? Home.items[home.dragging] : null
        visible: it !== null && it !== undefined || drop.containsDrag
        property int c: 0
        property int r: 0
        x: home.left_ + (drop.containsDrag ? home.col(drop.drag.x - home.cellW / 2) : c) * home.cellW + 4
        y: home.top_ + (drop.containsDrag ? home.row(drop.drag.y - home.cellH / 2) : r) * home.cellH + 4
        id: target
        width: home.cellW * (it ? Home.span(it) : 1) - 8; height: home.cellH - 8
        radius: Theme.radiusLg
        color: Theme.alpha(Theme.accent, 0.10); border.width: 1; border.color: Theme.alpha(Theme.accent, 0.55)
    }

    Repeater {
        model: Home.items
        Item {
            id: slot
            required property var modelData
            required property int index
            readonly property bool widget: modelData.t === "widget"
            readonly property var entry: modelData.t === "app" ? Home.entryFor(modelData.id) : null
            readonly property string label: entry ? entry.name : modelData.id.split("/").pop()
            readonly property bool picture: modelData.t === "file" && /\.(png|jpe?g|webp|gif|bmp|svg)$/i.test(modelData.id)
            // an app that was uninstalled leaves no dead icon
            visible: modelData.t !== "app" || entry !== null
            width: home.cellW * Home.span(modelData); height: home.cellH
            property real homeX: home.left_ + modelData.c * home.cellW
            property real homeY: home.top_ + modelData.r * home.cellH
            x: homeX; y: homeY
            z: ma.drag.active ? 10 : 1
            scale: ma.drag.active ? 1.05 : 1
            Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }

            Rectangle {
                anchors { fill: parent; margins: 4 }
                radius: Theme.radiusLg
                visible: !slot.widget
                color: home.picked === slot.index ? Theme.alpha(Theme.accent, 0.22) : ma.containsMouse ? Qt.rgba(1, 1, 1, 0.08) : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.fast } }
            }
            Column {
                visible: !slot.widget
                anchors.centerIn: parent
                spacing: 6
                Item {
                    width: 54; height: 54
                    anchors.horizontalCenter: parent.horizontalCenter
                    Image {
                        id: pic
                        anchors.fill: parent
                        fillMode: slot.picture ? Image.PreserveAspectCrop : Image.PreserveAspectFit
                        sourceSize: Qt.size(128, 128); smooth: true; mipmap: true
                        // Theme icons (image://) must load on the main thread: Qt's icon
                        // loader crashes when two threads use it. Pictures may take their time.
                        asynchronous: slot.picture
                        source: slot.entry ? Quickshell.iconPath(slot.entry.icon, true)
                              : slot.picture ? "file://" + slot.modelData.id.split("/").map(encodeURIComponent).join("/")
                              : slot.modelData.t === "dir" ? home.themed("places", "folder")
                              : slot.modelData.t === "file" ? home.themed("mimetypes", home.fileIcon(slot.modelData.id)) : ""
                    }
                    Rectangle {                                 // no icon in the theme: a plain tile with a letter
                        anchors.fill: parent; radius: 14
                        visible: pic.source == "" || pic.status === Image.Error
                        color: Theme.surface3; border.width: 1; border.color: Theme.borderStrong
                        Text { anchors.centerIn: parent; text: slot.label.slice(0, 1).toUpperCase(); color: Theme.text; font.family: Theme.font; font.pixelSize: 22; font.weight: Font.DemiBold }
                    }
                }
                Text {
                    width: home.cellW - 14
                    text: slot.label
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideMiddle; maximumLineCount: 2; wrapMode: Text.Wrap; lineHeight: 0.95
                    color: "#ffffff"; style: Text.Raised; styleColor: "#a0000000"        // readable on any wallpaper
                    font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                }
            }

            Loader {
                active: slot.widget
                anchors { fill: parent; margins: 5 }
                sourceComponent: slot.modelData.id === "clock" ? clockW : slot.modelData.id === "weather" ? weatherW
                               : slot.modelData.id === "system" ? systemW : slot.modelData.id === "music" ? musicW : null
            }

            MouseArea {
                id: ma
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                drag.target: slot
                drag.threshold: 8
                onPressed: m => {
                    home.picked = slot.index
                    if (m.button === Qt.RightButton) { const p = mapToItem(null, m.x, m.y); menu.openAt(p.x, p.y, slot.index) }
                    else menu.shown = false
                }
                onPositionChanged: if (drag.active) {
                    const p = Home.place(slot.modelData, home.col(slot.x), home.row(slot.y), slot.index)
                    if (p) { target.c = p.c; target.r = p.r }
                    home.dragging = slot.index
                }
                onReleased: {
                    if (home.dragging !== slot.index) return
                    home.dragging = -1
                    const c = home.col(slot.x), r = home.row(slot.y), i = slot.index
                    slot.x = Qt.binding(() => slot.homeX); slot.y = Qt.binding(() => slot.homeY)
                    Home.move(i, c, r)
                }
                onCanceled: { home.dragging = -1; slot.x = Qt.binding(() => slot.homeX); slot.y = Qt.binding(() => slot.homeY) }
                onDoubleClicked: m => { if (m.button === Qt.LeftButton) Home.open(slot.modelData) }
            }
        }
    }

    // from the icon theme, or from Papirus, which MKOS installs, when the theme in use lacks it
    function themed(group, name) { return Quickshell.iconPath(name, true) || `file:///usr/share/icons/Papirus/64x64/${group}/${name}.svg` }
    function fileIcon(path) {
        const e = path.toLowerCase().split(".").pop()
        if (e === "pdf") return "application-pdf"
        if (/^(mp4|mkv|webm|mov|avi)$/.test(e)) return "video-x-generic"
        if (/^(mp3|flac|ogg|wav|m4a|opus)$/.test(e)) return "audio-x-generic"
        if (/^(zip|tar|gz|xz|zst|7z|rar|iso)$/.test(e)) return "package-x-generic"
        if (/^(docx?|odt|rtf)$/.test(e)) return "x-office-document"
        if (/^(xlsx?|ods|csv)$/.test(e)) return "x-office-spreadsheet"
        if (/^(pptx?|odp)$/.test(e)) return "x-office-presentation"
        return "text-x-generic"
    }

    // ── widgets ──────────────────────────────────────────────────────────
    component Tile: Rectangle { radius: Theme.radiusLg; color: Qt.rgba(0.04, 0.047, 0.07, 0.66); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.10) }
    component Big: Text { color: "#ffffff"; font.family: Theme.font; font.pixelSize: 34; font.weight: Font.DemiBold }
    component Small: Text { color: Qt.rgba(1, 1, 1, 0.66); font.family: Theme.font; font.pixelSize: Theme.fontSm; elide: Text.ElideRight }
    Component {
        id: clockW
        Tile {
            Column {
                anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
                Big { text: Settings.clock24h ? Qt.formatDateTime(clock.date, "HH:mm") : Qt.formatDateTime(clock.date, "h:mm AP").split(" ")[0] }
                Small { text: Qt.formatDateTime(clock.date, "dddd, d MMMM") }
            }
        }
    }
    Component {
        id: weatherW
        Tile {
            Column {
                anchors { left: parent.left; leftMargin: 18; right: wic.left; verticalCenter: parent.verticalCenter }
                Big { text: Weather.tempC || "—" }
                Small { width: parent.width; text: Weather.cond || (Weather.lastFetch === 0 ? "fetching…" : "offline") }
            }
            Icon { id: wic; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } name: Weather.icon; size: 34; color: Weather.icon === "sun" ? Theme.yellow : Qt.rgba(1, 1, 1, 0.75) }
        }
    }
    Component {
        id: systemW
        Tile {
            Column {
                anchors { left: parent.left; right: parent.right; margins: 16; verticalCenter: parent.verticalCenter }
                spacing: 9
                Repeater {
                    model: [["CPU", Sys.cpu], ["Memory", Sys.mem], ["GPU", Sys.gpu]]
                    Row {
                        required property var modelData
                        spacing: 8
                        Small { width: 54; text: modelData[0] }
                        Rectangle {
                            width: 58; height: 5; radius: 3; color: Qt.rgba(1, 1, 1, 0.14); anchors.verticalCenter: parent.verticalCenter
                            Rectangle { width: parent.width * Math.min(1, modelData[1] / 100); height: 5; radius: 3; color: modelData[1] > 88 ? Theme.red : Theme.accent
                                Behavior on width { NumberAnimation { duration: 500; easing.type: Easing.OutCubic } } }
                        }
                        Small { width: 34; horizontalAlignment: Text.AlignRight; text: Math.round(modelData[1]) + "%" }
                    }
                }
            }
        }
    }
    Component {
        id: musicW
        Tile {
            Row {
                anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 12
                Rectangle {
                    width: 78; height: 78; radius: 12; color: Qt.rgba(1, 1, 1, 0.08); clip: true
                    anchors.verticalCenter: parent.verticalCenter
                    Icon { anchors.centerIn: parent; name: "play"; size: 22; color: Qt.rgba(1, 1, 1, 0.5) }
                    Image { anchors.fill: parent; source: home.player ? home.player.trackArtUrl || "" : ""; fillMode: Image.PreserveAspectCrop; sourceSize: Qt.size(160, 160); asynchronous: true }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4
                    Text { width: 182; text: home.player ? home.player.trackTitle || "Nothing playing" : "Nothing playing"; elide: Text.ElideRight; color: "#ffffff"; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                    Small { width: 182; text: home.player ? home.player.trackArtist || "" : "Play something and it shows here" }
                    Row {
                        spacing: 4; visible: home.player !== null
                        IconButton { icon: "prev"; iconColor: "#ffffff"; onClicked: home.player.previous() }
                        IconButton { icon: home.player && home.player.isPlaying ? "pause" : "play"; iconColor: "#ffffff"; onClicked: home.player.togglePlaying() }
                        IconButton { icon: "next"; iconColor: "#ffffff"; onClicked: home.player.next() }
                    }
                }
            }
        }
    }

    // ── menu ─────────────────────────────────────────────────────────────
    Glass {
        id: menu
        z: 50
        property bool shown: false
        property int item: -1
        property int c: 0
        property int r: 0
        readonly property var it: item >= 0 ? Home.items[item] || null : null
        readonly property var rows: it
            ? [...(it.t === "widget" ? [] : [["arrow", "Open", () => Home.open(it)]]),
               ...(it.t === "file" || it.t === "dir" ? [["search", "Show in its folder", () => Quickshell.execDetached(["xdg-open", it.id.replace(/\/[^/]*$/, "") || "/"])]] : []),
               ["x", it.t === "file" || it.t === "dir" ? "Take off (the file stays)" : "Take off the home screen", () => Home.remove(item)]]
            : [["grid", "Add an app", () => Home.pickApp()],
               ["paperclip", "Add a file", () => Home.choose(false, c, r)],
               ["layers", "Add a folder", () => Home.choose(true, c, r)],
               ...Object.keys(Home.widgets).filter(w => !home.has(w)).map(w => [w === "clock" ? "clock" : w === "weather" ? "sun" : w === "system" ? "gauge" : "play", Home.widgets[w].name + " widget", () => Home.add("widget", w, c, r)]),
               ["image", "Change wallpaper", () => { Shell.settingsSection = "Wallpaper"; Shell.open("settings") }],
               ["gear", "Settings", () => Shell.open("settings")]]
        function openAt(px, py, i) {
            item = i; c = Math.floor((px - home.left_) / home.cellW); r = Math.floor((py - home.top_) / home.cellH)
            x = Math.min(px, home.width - width - 12); y = Math.min(py, home.height - height - 12)
            shown = true
        }
        elevation: 2
        width: 268; height: list.height + 12
        radius: Theme.radiusLg; color: Theme.surface
        visible: opacity > 0
        opacity: shown ? 1 : 0
        scale: shown ? 1 : 0.96
        transformOrigin: Item.TopLeft
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        Column {
            id: list
            x: 6; y: 6; width: parent.width - 12
            Repeater {
                model: menu.rows
                Rectangle {
                    id: line
                    required property var modelData
                    width: list.width; height: 34; radius: Theme.radiusSm
                    color: lma.containsMouse ? Theme.hover : "transparent"
                    Icon { x: 10; anchors.verticalCenter: parent.verticalCenter; name: line.modelData[0]; size: 14; color: Theme.text2 }
                    Text { x: 36; anchors.verticalCenter: parent.verticalCenter; text: line.modelData[1]; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd }
                    MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; onClicked: { const f = line.modelData[2]; menu.shown = false; f() } }
                }
            }
        }
    }
}
