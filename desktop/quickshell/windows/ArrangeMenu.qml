import QtQuick
import Quickshell
import Quickshell.Widgets
import Quickshell.Hyprland
import "root:/Config"
import "root:/Services"
import "root:/components"

// "Arrange", opened from the split gauge in the top bar: a live map of the
// windows in front. Pull a line and the real windows follow, drop one tile on
// another to swap them, bring any other open window beside this one.
OverlayWindow {
    id: win
    name: "arrange"
    scrim: false
    // the window it was opened for, as long as that one is here
    readonly property string base: Tiles.here.some(t => t.address === Shell.arrangeAddress) ? Shell.arrangeAddress : Tiles.here.length ? Tiles.here[0].address : ""
    property string picked: ""                  // the line chosen on the map; none = the one beside the window in use
    readonly property var line: Tiles.heldLine || Tiles.lines.find(l => Tiles.key(l) === picked) || Tiles.line
    readonly property var others: Hyprland.toplevels.values.filter(t => t.workspace && t.workspace.id !== Tiles.workspace && t.lastIpcObject && t.lastIpcObject.mapped !== false)
        .sort((a, b) => ((a.lastIpcObject || {}).focusHistoryID || 0) - ((b.lastIpcObject || {}).focusHistoryID || 0))
    onOpened: { picked = ""; Tiles.refresh() }
    function go(verb) { if (base) Tiles.win(...verb, base); Shell.closeAll() }
    function bring(t) { Tiles.win(...["beside", Tiles.address(t), base].filter(a => a)) }

    component Label: Text { color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
    component Tiny: Rectangle { width: 18; height: 18; radius: 9; color: Theme.alpha(Theme.bg, 0.85) }
    component Act: Rectangle {
        id: act
        property string icon
        property string text
        property bool usable: true
        signal clicked()
        width: actRow.width + 20; height: 26; radius: 13
        opacity: usable ? 1 : 0.4
        color: Theme.alpha(Theme.text, actMa.containsMouse && usable ? 0.16 : 0.06)
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Accessible.role: Accessible.Button; Accessible.name: act.text; Accessible.onPressAction: if (usable) act.clicked()
        Row { id: actRow; anchors.centerIn: parent; spacing: 6
            Icon { name: act.icon; size: 13; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
            Text { text: act.text; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter } }
        MouseArea { id: actMa; anchors.fill: parent; hoverEnabled: true; onClicked: if (act.usable) act.clicked() }
    }

    Rectangle {
        id: card
        x: Math.max(8, Math.min(Shell.arrangeX, parent.width - width - 8))
        y: 6                    // this window already starts below the bar
        width: body.width + 28; height: body.height + 26
        radius: Theme.radiusMd
        color: Theme.bg; border.width: 1; border.color: Theme.borderStrong
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.95; transformOrigin: Item.TopLeft
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
        Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
        MouseArea { anchors.fill: parent }      // a click between the tiles does not close it

        Column {
            id: body
            x: 14; y: 12; width: 344; spacing: 10

            // ── the map ───────────────────────────────────────────────
            Item {
                width: parent.width; height: 16
                Label { text: Tiles.covered ? "One window fills the screen" : Tiles.lines.length ? "Pull a line, or drop one window on another" : "Your windows"; anchors.verticalCenter: parent.verticalCenter }
                Label { anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    text: win.line ? Math.round(win.line.share * 100) + "  |  " + (100 - Math.round(win.line.share * 100)) : ""; color: Theme.text; font.features: { "tnum": 1 } }
            }
            Rectangle {
                id: map
                readonly property real k: width / Tiles.area.w
                property string over: ""        // the tile another one is held above
                property string lifted: ""
                width: parent.width; height: Math.round(Tiles.area.h * k)
                radius: 10; color: Theme.alpha(Theme.text, 0.05); border.width: 1; border.color: Theme.border
                Repeater {
                    model: Tiles.here.length
                    Rectangle {
                        id: tile
                        required property int index
                        readonly property var t: Tiles.here[index] || { address: "", app: "", title: "", x: 0, y: 0, w: 1, h: 1 }
                        readonly property bool active: t.address === Tiles.address(Tiles.activeWindow)
                        readonly property bool roomy: width > 86 && height > 58
                        x: (t.x - Tiles.area.x) * map.k + 1.5; y: (t.y - Tiles.area.y) * map.k + 1.5
                        width: Math.max(14, t.w * map.k - 3); height: Math.max(12, t.h * map.k - 3)
                        z: t.big ? 3 : t.floating ? 2 : 1
                        radius: 7
                        color: map.over === t.address ? Theme.alpha(Theme.accent, 0.45) : t.floating || t.big ? Theme.card : Theme.alpha(Theme.text, active ? 0.14 : 0.08)
                        border.width: active || map.over === t.address ? 1.5 : 1
                        border.color: active || map.over === t.address ? Theme.accent : Theme.border
                        opacity: map.lifted === t.address ? 0.45 : 1
                        Accessible.role: Accessible.Button; Accessible.name: "Go to " + t.title; Accessible.onPressAction: Tiles.focus(t.address)
                        Column {
                            anchors.centerIn: parent; spacing: 4; width: parent.width - 12
                            IconImage { anchors.horizontalCenter: parent.horizontalCenter; implicitSize: Math.min(26, tile.height - 10, tile.width - 8); source: Tiles.iconOf(tile.t.app) }
                            Text { visible: tile.roomy; width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; textFormat: Text.PlainText
                                text: tile.t.title; color: Theme.text2; font.family: Theme.font; font.pixelSize: 10 }
                        }
                        MouseArea {
                            id: tm
                            property point from
                            property bool moved: false
                            anchors.fill: parent; hoverEnabled: true
                            function below(m) {
                                const p = mapToItem(map, m.x, m.y), x = p.x / map.k + Tiles.area.x, y = p.y / map.k + Tiles.area.y
                                const hit = Tiles.tiles.find(o => o.address !== tile.t.address && x >= o.x && x <= o.x + o.w && y >= o.y && y <= o.y + o.h)
                                return hit ? hit.address : ""
                            }
                            onPressed: m => { from = Qt.point(m.x, m.y); moved = false }
                            onPositionChanged: m => {
                                if (!pressed || tile.t.floating || tile.t.big) return
                                if (!moved && Math.hypot(m.x - from.x, m.y - from.y) < 6) return
                                moved = true; map.lifted = tile.t.address; map.over = below(m)
                                const p = mapToItem(map, m.x, m.y); ghost.x = p.x - 14; ghost.y = p.y - 14; ghost.source = Tiles.iconOf(tile.t.app)
                            }
                            onReleased: { if (moved && map.over) Tiles.swap(tile.t.address, map.over); map.over = ""; map.lifted = "" }
                            onCanceled: { map.over = ""; map.lifted = "" }
                            onClicked: if (!moved) Tiles.focus(tile.t.address)
                        }
                        // its own buttons, on the window they act on: nothing else can be hit by mistake
                        Row {
                            anchors { top: parent.top; right: parent.right; margins: 3 }
                            spacing: 2
                            visible: (tm.containsMouse || b1.containsMouse || b2.containsMouse || b3.containsMouse) && !map.lifted && tile.width > 62 && tile.height > 30
                            Tiny { Icon { anchors.centerIn: parent; name: "chevron-down"; size: 10; stroke: 2.4; color: b1.containsMouse ? Theme.yellow : Theme.text2 }
                                Accessible.role: Accessible.Button; Accessible.name: "Minimise " + tile.t.title; Accessible.onPressAction: Tiles.win("minimize", tile.t.address)
                                MouseArea { id: b1; anchors.fill: parent; hoverEnabled: true; onClicked: Tiles.win("minimize", tile.t.address) } }
                            Tiny { Icon { anchors.centerIn: parent; name: tile.t.floating ? "arrange" : tile.t.big ? "shrink" : "grow"; size: 10; stroke: 2.4; color: b2.containsMouse ? Theme.green : Theme.text2 }
                                Accessible.role: Accessible.Button; Accessible.name: (tile.t.floating || tile.t.big ? "Put back into the tiles: " : "Maximise ") + tile.t.title
                                Accessible.onPressAction: Tiles.win("snap", tile.t.floating || tile.t.big ? "restore" : "max", tile.t.address)
                                MouseArea { id: b2; anchors.fill: parent; hoverEnabled: true; onClicked: Tiles.win("snap", tile.t.floating || tile.t.big ? "restore" : "max", tile.t.address) } }
                            Tiny { Icon { anchors.centerIn: parent; name: "x"; size: 10; stroke: 2.4; color: b3.containsMouse ? Theme.red : Theme.text2 }
                                Accessible.role: Accessible.Button; Accessible.name: "Close " + tile.t.title; Accessible.onPressAction: Tiles.win("close", tile.t.address)
                                MouseArea { id: b3; anchors.fill: parent; hoverEnabled: true; onClicked: Tiles.win("close", tile.t.address) } }
                        }
                    }
                }
                // the lines between the tiles
                Repeater {
                    model: Tiles.lines.length
                    Item {
                        id: handle
                        required property int index
                        readonly property var l: Tiles.lines[index] || { across: true, pos: 0, from: 0, to: 0, before: [], after: [] }
                        readonly property bool chosen: win.line && Tiles.key(win.line) === Tiles.key(l)
                        readonly property bool hot: hm.containsMouse || hm.pressed
                        z: 5
                        x: l.across ? (l.pos - Tiles.area.x) * map.k - 8 : (l.from - Tiles.area.x) * map.k
                        y: l.across ? (l.from - Tiles.area.y) * map.k : (l.pos - Tiles.area.y) * map.k - 8
                        width: l.across ? 16 : (l.to - l.from) * map.k; height: l.across ? (l.to - l.from) * map.k : 16
                        Rectangle {     // the whole line lights up, the grip in its middle is what one sees at rest
                            anchors.centerIn: parent; radius: 1.5
                            width: handle.l.across ? 3 : parent.width - 8; height: handle.l.across ? parent.height - 8 : 3
                            color: Theme.accent; opacity: handle.hot ? 0.9 : 0
                            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                        }
                        Rectangle {
                            anchors.centerIn: parent; radius: 3
                            width: handle.l.across ? 6 : 30; height: handle.l.across ? 30 : 6
                            color: handle.chosen || handle.hot ? Theme.accent : Theme.alpha(Theme.text, 0.5)
                            border.width: 1; border.color: Theme.bg
                        }
                        MouseArea {
                            id: hm
                            property real from: 0
                            property real at: 0
                            anchors.fill: parent; hoverEnabled: true
                            cursorShape: handle.l.across ? Qt.SplitHCursor : Qt.SplitVCursor
                            function along(m) { const p = mapToItem(map, m.x, m.y); return (handle.l.across ? p.x : p.y) / map.k }
                            onPressed: m => { win.picked = Tiles.key(handle.l); Tiles.hold(handle.l); from = along(m); at = Tiles.wanted }
                            onPositionChanged: m => { if (pressed) Tiles.moveTo(at + along(m) - from) }
                            onReleased: Tiles.release()
                            onCanceled: Tiles.release()
                            onDoubleClicked: Tiles.shareTo(handle.l, 0.5)
                            onWheel: w => Tiles.nudge(w.angleDelta.y > 0 ? 0.01 : -0.01)
                        }
                    }
                }
                IconImage { id: ghost; visible: map.lifted !== ""; z: 9; implicitSize: 28 }
            }

            // ── sizes for the line that is chosen ─────────────────────
            Row {
                visible: !!win.line
                spacing: 6
                Repeater {
                    model: [0.3, 0.4, 0.5, 0.6, 0.7]
                    Rectangle {
                        id: size
                        required property real modelData
                        readonly property bool here: win.line && Math.abs(win.line.share - modelData) < 0.012
                        readonly property bool across: !win.line || win.line.across
                        width: 34; height: 26; radius: 7
                        color: here ? Theme.alpha(Theme.accent, 0.25) : Theme.alpha(Theme.text, sizeMa.containsMouse ? 0.14 : 0.05)
                        border.width: 1; border.color: here || sizeMa.containsMouse ? Theme.accent : Theme.border
                        Accessible.role: Accessible.Button; Accessible.name: Math.round(modelData * 100) + " to " + Math.round(100 - modelData * 100)
                        Accessible.onPressAction: Tiles.shareTo(win.line, modelData)
                        readonly property real span: across ? 24 : 16
                        Rectangle { x: 5; y: 5; radius: 2; color: Theme.alpha(Theme.text, 0.75)
                            width: size.across ? size.span * size.modelData - 1 : 24; height: size.across ? 16 : size.span * size.modelData - 1 }
                        Rectangle { radius: 2; color: Theme.alpha(Theme.text, 0.35)
                            x: size.across ? 5 + size.span * size.modelData + 1 : 5; y: size.across ? 5 : 5 + size.span * size.modelData + 1
                            width: size.across ? size.span * (1 - size.modelData) - 1 : 24; height: size.across ? 16 : size.span * (1 - size.modelData) - 1 }
                        MouseArea { id: sizeMa; anchors.fill: parent; hoverEnabled: true; onClicked: Tiles.shareTo(win.line, size.modelData) }
                    }
                }
                Act { icon: "swap"; text: "Swap"; onClicked: Tiles.swapSides(win.line) }
                Act { icon: win.line && win.line.across ? "split-v" : "split-h"; text: win.line && win.line.across ? "Stack" : "Side by side"
                    onClicked: Tiles.win("turn", (win.line.before.length === 1 ? win.line.before[0] : win.line.after[0]).address) }
            }

            // ── any other open window ─────────────────────────────────
            Label { visible: win.others.length > 0; text: "Bring another window beside it" }
            Flow {
                visible: win.others.length > 0
                width: parent.width; spacing: 6
                Repeater {
                    model: win.others.slice(0, 8)
                    Rectangle {
                        id: chip
                        required property var modelData
                        readonly property string app: (modelData.lastIpcObject || {}).class || ""
                        readonly property bool away: !!modelData.workspace && (modelData.workspace.id < 0 || (modelData.workspace.name || "").startsWith("special"))
                        width: 169; height: 30; radius: 10
                        color: Theme.alpha(Theme.text, chipMa.containsMouse ? 0.14 : 0.05)
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        Accessible.role: Accessible.Button; Accessible.name: "Put beside it: " + modelData.title
                        Accessible.onPressAction: win.bring(modelData)
                        IconImage { id: chipIcon; x: 8; anchors.verticalCenter: parent.verticalCenter; implicitSize: 16; source: Tiles.iconOf(chip.app) }
                        Text { anchors { left: chipIcon.right; right: chipWs.left; leftMargin: 7; rightMargin: 6; verticalCenter: parent.verticalCenter }
                            text: chip.modelData.title || chip.app; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                        Text { id: chipWs; anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter }
                            text: chip.away ? "hidden" : chip.modelData.workspace.id; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.Bold }
                        MouseArea { id: chipMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.bring(chip.modelData) }
                    }
                }
            }

            // ── places and workspaces for the window in use ───────────
            Label { visible: win.base !== ""; text: "Put this window" }
            Grid {
                visible: win.base !== ""
                columns: 5; spacing: 8
                Repeater {
                    // name, x, y, width, height as shares of the screen
                    model: [["left", 0, 0, 1/2, 1], ["right", 1/2, 0, 1/2, 1], ["max", 0, 0, 1, 1], ["restore", 1/5, 1/5, 3/5, 3/5], ["left3", 0, 0, 1/3, 1],
                            ["topleft", 0, 0, 1/2, 1/2], ["topright", 1/2, 0, 1/2, 1/2], ["bottomleft", 0, 1/2, 1/2, 1/2], ["bottomright", 1/2, 1/2, 1/2, 1/2], ["right3", 2/3, 0, 1/3, 1]]
                    Rectangle {
                        required property var modelData
                        width: 62; height: 32; radius: 6
                        color: Theme.alpha(Theme.text, pm.containsMouse ? 0.12 : 0.05)
                        border.width: 1; border.color: pm.containsMouse ? Theme.accent : Theme.border
                        Accessible.role: Accessible.Button
                        Accessible.name: ({ left: "Left half", right: "Right half", max: "Maximise", restore: "Back into the tiles", left3: "Left third", right3: "Right third",
                                            topleft: "Top left quarter", topright: "Top right quarter", bottomleft: "Bottom left quarter", bottomright: "Bottom right quarter" })[modelData[0]]
                        Accessible.onPressAction: win.go(["snap", modelData[0]])
                        Rectangle {
                            x: 3 + modelData[1] * 56; y: 3 + modelData[2] * 26
                            width: modelData[3] * 56; height: modelData[4] * 26; radius: 3.5
                            color: pm.containsMouse ? Theme.accent : Theme.alpha(Theme.text, 0.35)
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                        }
                        MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; onClicked: win.go(["snap", modelData[0]]) }
                    }
                }
            }
            Label { visible: win.base !== ""; text: "Move it to workspace" }
            Row {
                visible: win.base !== ""
                spacing: 10
                Repeater {
                    model: 9
                    Rectangle {
                        required property int index
                        readonly property bool here: Tiles.workspace === index + 1
                        width: 29; height: 26; radius: 13
                        color: here ? Theme.accent : Theme.alpha(Theme.text, wm.containsMouse ? 0.16 : 0.06)
                        Accessible.role: Accessible.Button
                        Accessible.name: "Workspace " + (index + 1)
                        Accessible.onPressAction: win.go(["send", String(index + 1)])
                        Text { anchors.centerIn: parent; text: index + 1; color: parent.here ? Theme.onAccent : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Bold }
                        MouseArea { id: wm; anchors.fill: parent; hoverEnabled: true; enabled: !parent.here; onClicked: win.go(["send", String(index + 1)]) }
                    }
                }
            }
            Rectangle {
                visible: Quickshell.screens.length > 1 && win.base !== ""
                width: parent.width; height: 28; radius: 14
                color: Theme.alpha(Theme.text, sm.containsMouse ? 0.14 : 0.06)
                Accessible.role: Accessible.Button
                Accessible.name: "Move to the other screen"
                Accessible.onPressAction: win.go(["send", "next-screen"])
                Row { anchors.centerIn: parent; spacing: 7
                    Icon { name: "monitor"; size: 13; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: "Move to the other screen"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm } }
                MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; onClicked: win.go(["send", "next-screen"]) }
            }
        }
    }
}
