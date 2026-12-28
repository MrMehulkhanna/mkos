import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Hyprland
import "root:/Config"
import "root:/Services"
import "root:/components"

// Workspace overview (Super+Tab, 3-finger swipe up). Every workspace in use is
// a scaled picture of its screen with each window shown live, where it really
// sits, so you see what is happening in it, not just its title. Click a
// window to go straight to it, empty space to switch to that workspace, the
// last tile for a fresh one. Drag a window onto another tile to move it there:
// an app, or a video that keeps playing, to another workspace or screen.
// Capture runs only while the overview is open.
OverlayWindow {
    id: win
    name: "ws"

    property var slots: []
    readonly property real gap: 26
    readonly property int cols: slots.length <= 4 ? Math.max(slots.length, 1) : slots.length <= 6 ? 3 : 4
    readonly property int rows: Math.ceil(slots.length / cols)
    // the focused screen's shape, so every tile looks like a real screen
    readonly property var mon: Hyprland.focusedMonitor
    readonly property real monW: mon ? mon.width / (mon.lastIpcObject.scale || 1) : 1920
    readonly property real monH: mon ? mon.height / (mon.lastIpcObject.scale || 1) : 1080
    readonly property real aspect: monH / monW
    readonly property real tileW: Math.min(slots.length <= 2 ? 780 : slots.length <= 4 ? 600 : 520,
        (width * 0.88 - (cols - 1) * gap) / cols,
        (height * 0.72 - (rows - 1) * (gap + 30)) / rows / aspect)
    readonly property real tileH: tileW * aspect

    // the window being dragged: { address, title, wayland, w, h }, and where
    property var  carried: null
    property real carryX: 0
    property real carryY: 0
    property int  over: -1                          // the tile under it
    readonly property bool manyScreens: Hyprland.monitors.values.length > 1

    function carry(px, py) {
        carryX = px; carryY = py
        over = -1
        for (let i = 0; i < tiles.count; i++) {
            const t = tiles.itemAt(i), q = t ? t.tile.mapFromItem(carryLayer, px, py) : null
            if (q && q.x >= 0 && q.y >= 0 && q.x <= t.tile.width && q.y <= t.tile.height) { over = i; return }
        }
    }
    function drop() {
        const c = carried, to = over >= 0 ? slots[over] : null
        carried = null; over = -1
        if (!c || !to || to.id === c.from) return
        HyprOpts.dispatch(`hl.dsp.window.move({ workspace = ${to.id}, follow = false, window = "address:${c.address}" })`)
        settle.restart()
    }
    // Hyprland needs a moment before it reports the window's new place
    Timer { id: settle; interval: 160; onTriggered: { Hyprland.refreshWorkspaces(); Hyprland.refreshToplevels(); rebuilt.restart() } }
    Timer { id: rebuilt; interval: 120; onTriggered: if (win.open) win.build() }
    onOpenChanged: if (!open) { carried = null; over = -1 }

    function build() {
        const focusedId = Hyprland.focusedWorkspace ? Hyprland.focusedWorkspace.id : 1
        const used = {}
        // what each screen shows now, even when it is empty: a place to drop
        const shown = Hyprland.monitors.values.map(m => m.activeWorkspace ? m.activeWorkspace.id : 0)
        for (const w of Hyprland.workspaces.values)
            if (w.id > 0 && w.id <= 12 && (w.toplevels.values.length > 0 || w.id === focusedId || shown.includes(w.id))) used[w.id] = w
        const out = Object.keys(used).map(Number).sort((a, b) => a - b)
            .map(id => ({ id: id, ws: used[id], focused: id === focusedId, fresh: false }))
        let fresh = 1
        while (used[fresh] && fresh < 12) fresh++
        if (!used[fresh]) out.push({ id: fresh, ws: null, focused: false, fresh: true })
        slots = out
    }
    onOpened: { Hyprland.refreshMonitors(); Hyprland.refreshToplevels(); build() }

    function go(ws) {
        HyprOpts.dispatch(`hl.dsp.focus({ workspace = ${ws} })`)
        Shell.closeAll()
    }

    // a panel of its own: over a bright window the names were unreadable
    Rectangle {
        anchors.centerIn: parent
        width: board.width + 56; height: board.height + 48
        radius: Theme.radiusLg
        color: Theme.alpha(Theme.bg, 0.9); border.width: 1; border.color: Theme.border
        opacity: board.opacity; scale: board.scale
    }
    Column {
        id: board
        anchors.centerIn: parent
        spacing: 22
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.94
        Behavior on opacity { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }

        Grid {
            anchors.horizontalCenter: parent.horizontalCenter
            columns: win.cols
            columnSpacing: win.gap
            rowSpacing: win.gap

            Repeater {
                id: tiles
                model: win.slots
                Column {
                    id: slot
                    property alias tile: screenTile
                    readonly property bool target: win.over === index && win.carried !== null && win.carried.from !== modelData.id
                    required property var modelData
                    required property int index
                    spacing: 8
                    // tiles drift in one after another
                    opacity: win.open ? 1 : 0
                    transform: Translate { y: win.open ? 0 : 14; Behavior on y { NumberAnimation { duration: Theme.normal + slot.index * 30; easing.type: Easing.OutCubic } } }
                    Behavior on opacity { NumberAnimation { duration: Theme.normal + slot.index * 30; easing.type: Easing.OutCubic } }

                    Rectangle {
                        id: screenTile
                        width: win.tileW; height: win.tileH
                        radius: Theme.radiusMd
                        clip: true
                        color: slot.modelData.fresh ? "transparent" : Theme.alpha(Theme.bg, 0.92)
                        border.width: slot.target ? 3 : slot.modelData.focused ? 2 : 1
                        border.color: slot.target || slot.modelData.focused ? Theme.accent
                            : tileHover.hovered ? Theme.alpha(Theme.text, 0.45) : Theme.alpha(Theme.text, 0.14)
                        scale: slot.target ? 1.05 : tileHover.hovered && !win.carried ? 1.025 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
                        Behavior on border.color { ColorAnimation { duration: Theme.fast } }
                        HoverHandler { id: tileHover }

                        // your wallpaper, as on the screen itself, a little darker so the windows stand out
                        ClippingRectangle {
                            visible: !slot.modelData.fresh && Wallpaper.picture !== ""
                            anchors { fill: parent; margins: parent.border.width }
                            radius: parent.radius - 1; color: Theme.bg
                            Image {
                                anchors.fill: parent; opacity: 0.8
                                source: Wallpaper.picture ? "file://" + Wallpaper.picture : ""
                                fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize: Qt.size(480, 270)
                            }
                        }

                        // empty space: switch to this workspace
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: win.go(slot.modelData.id)
                        }

                        // the windows, live, at their real place on the screen
                        Repeater {
                            model: slot.modelData.ws ? slot.modelData.ws.toplevels.values : []
                            Rectangle {
                                id: winTile
                                required property var modelData
                                readonly property var ipc: modelData.lastIpcObject || ({})
                                readonly property var m: modelData.monitor ? modelData.monitor.lastIpcObject : null
                                // measured against its own screen, which may be another size
                                readonly property real sx: screenTile.width / (m ? m.width / (m.scale || 1) : win.monW)
                                readonly property real sy: screenTile.height / (m ? m.height / (m.scale || 1) : win.monH)
                                readonly property string address: ipc.address || ("0x" + String(modelData.address).replace(/^0x/, ""))
                                opacity: win.carried && win.carried.address === address ? 0.3 : 1
                                Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                                visible: !!(ipc.at && ipc.size)
                                x: visible ? (ipc.at[0] - (m ? m.x : 0)) * sx : 0
                                y: visible ? (ipc.at[1] - (m ? m.y : 0)) * sy : 0
                                width: visible ? Math.max(ipc.size[0] * sx, 24) : 0
                                height: visible ? Math.max(ipc.size[1] * sy, 18) : 0
                                radius: 6
                                clip: true
                                color: Theme.surface2
                                border.width: winHover.hovered ? 2 : 0
                                border.color: Theme.accent
                                HoverHandler { id: winHover }

                                ScreencopyView {
                                    id: live
                                    anchors.fill: parent
                                    anchors.margins: winTile.border.width
                                    captureSource: win.open && winTile.modelData.wayland ? winTile.modelData.wayland : null
                                    live: win.open
                                    paintCursor: false
                                }
                                // until the first frame arrives (or for windows that refuse
                                // capture): the app's title instead of a black box
                                Text {
                                    visible: !live.hasContent
                                    anchors.centerIn: parent
                                    width: parent.width - 12
                                    horizontalAlignment: Text.AlignHCenter
                                    elide: Text.ElideRight
                                    text: winTile.modelData.title || ""
                                    color: Theme.text2
                                    font.family: Theme.font; font.pixelSize: Theme.fontXs
                                }
                                MouseArea {
                                    id: grab
                                    property real downX: 0
                                    property real downY: 0
                                    property bool moved: false
                                    anchors.fill: parent
                                    preventStealing: true
                                    cursorShape: moved ? Qt.ClosedHandCursor : Qt.PointingHandCursor
                                    onPressed: m => { moved = false; downX = m.x; downY = m.y }
                                    onPositionChanged: m => {
                                        if (!pressed) return
                                        if (!moved && Math.hypot(m.x - downX, m.y - downY) < 8) return
                                        if (!moved) {
                                            moved = true
                                            win.carried = { address: winTile.address, title: winTile.modelData.title || "", wayland: winTile.modelData.wayland,
                                                            w: winTile.width, h: winTile.height, from: slot.modelData.id }
                                        }
                                        const q = mapToItem(carryLayer, m.x, m.y)
                                        win.carry(q.x, q.y)
                                    }
                                    onReleased: if (moved) win.drop()
                                    onCanceled: { win.carried = null; win.over = -1 }
                                    onClicked: {
                                        if (moved) return
                                        HyprOpts.dispatch(`hl.dsp.focus({ window = "address:${winTile.address}" })`)
                                        Shell.closeAll()
                                    }
                                }
                            }
                        }

                        // the fresh-workspace tile
                        Rectangle {
                            visible: slot.modelData.fresh
                            anchors.fill: parent
                            radius: parent.radius
                            color: "transparent"
                            border.width: 1
                            border.color: Theme.alpha(Theme.text, tileHover.hovered ? 0.5 : 0.22)
                            Text {
                                anchors.centerIn: parent
                                text: "+"
                                color: Theme.alpha(Theme.text, tileHover.hovered ? 0.9 : 0.5)
                                font.family: Theme.font; font.pixelSize: 40; font.weight: Font.Light
                            }
                        }
                    }

                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 8
                        Rectangle {
                            visible: slot.modelData.focused
                            width: 7; height: 7; radius: 3.5
                            color: Theme.accent
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: (slot.modelData.fresh ? "New workspace" : "Workspace " + slot.modelData.id)
                                + (win.manyScreens && slot.modelData.ws && slot.modelData.ws.monitor ? "  ·  " + slot.modelData.ws.monitor.name : "")
                            color: Theme.text
                            font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
                        }
                        Text {
                            visible: !slot.modelData.fresh
                            readonly property int n: slot.modelData.ws ? slot.modelData.ws.toplevels.values.length : 0
                            text: n === 0 ? "empty" : n + (n === 1 ? " window" : " windows")
                            color: Theme.muted
                            font.family: Theme.font; font.pixelSize: Theme.fontXs
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                }
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: win.manyScreens ? "Drag a window to another workspace or screen  ·  Click to open  ·  Esc to close"
                                  : "Drag a window to another workspace  ·  Click to open  ·  Esc to close"
            color: Theme.text2
            font.family: Theme.font; font.pixelSize: Theme.fontXs
        }
    }

    Item {
        id: carryLayer
        anchors.fill: parent
        z: 10
        Rectangle {
            visible: win.carried !== null
            width: win.carried ? win.carried.w * 0.72 : 0
            height: win.carried ? win.carried.h * 0.72 : 0
            x: win.carryX - width / 2
            y: win.carryY - height / 2
            radius: 8
            clip: true
            color: Theme.surface2
            border.width: 2; border.color: Theme.accent
            ScreencopyView {
                id: carriedLive
                anchors { fill: parent; margins: 2 }
                captureSource: win.carried ? win.carried.wayland : null
                live: win.carried !== null
                paintCursor: false
            }
            Text {
                visible: !carriedLive.hasContent
                anchors.centerIn: parent
                width: parent.width - 12
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: win.carried ? win.carried.title : ""
                color: Theme.text2
                font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
        }
    }
}
