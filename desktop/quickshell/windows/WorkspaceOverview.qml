import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import "root:/Config"
import "root:/Services"
import "root:/components"

// Workspace overview (Super+Tab, 3-finger swipe up). Every workspace in use is
// a scaled picture of its screen with each window shown live, where it really
// sits, so you see what is happening in it, not just its title. Click a
// window to go straight to it, empty space to switch to that workspace, the
// last tile for a fresh one. Capture runs only while the overview is open.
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

    function build() {
        const focusedId = Hyprland.focusedWorkspace ? Hyprland.focusedWorkspace.id : 1
        const used = {}
        for (const w of Hyprland.workspaces.values)
            if (w.id > 0 && w.id <= 12 && (w.toplevels.values.length > 0 || w.id === focusedId)) used[w.id] = w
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

    Column {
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
                model: win.slots
                Column {
                    id: slot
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
                        border.width: slot.modelData.focused ? 2 : 1
                        border.color: slot.modelData.focused ? Theme.accent
                            : tileHover.hovered ? Theme.alpha(Theme.text, 0.45) : Theme.alpha(Theme.text, 0.14)
                        scale: tileHover.hovered ? 1.025 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
                        Behavior on border.color { ColorAnimation { duration: Theme.fast } }
                        HoverHandler { id: tileHover }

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
                                readonly property real sx: screenTile.width / win.monW
                                readonly property real sy: screenTile.height / win.monH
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
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        const a = winTile.ipc.address || ("0x" + String(winTile.modelData.address).replace(/^0x/, ""))
                                        HyprOpts.dispatch(`hl.dsp.focus({ window = "address:${a}" })`)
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
                            text: slot.modelData.fresh ? "New workspace" : "Workspace " + slot.modelData.id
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
            text: "Click a window to open it  ·  Esc to close"
            color: Theme.text2
            font.family: Theme.font; font.pixelSize: Theme.fontXs
        }
    }
}
