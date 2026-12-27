import QtQuick
import Quickshell
import "root:/Config"
import "root:/Services"

// A live miniature of the windows in front, in the top bar. Pull it and the
// line between the windows follows the pointer, one pixel for one pixel; the
// wheel moves it in small steps, a right click makes both sides equal, a
// click opens the Arrange panel.
Item {
    id: gauge
    property bool on: false
    signal clicked()
    readonly property var line: Tiles.heldLine || Tiles.line
    readonly property bool pulled: ma.moved && ma.pressed
    readonly property int share: line ? Math.round(line.share * 100) : 0
    width: 38; height: 20
    anchors.verticalCenter: parent.verticalCenter
    Accessible.role: Accessible.Button
    Accessible.name: line ? "Arrange windows. Pull to move the line between them" : "Arrange windows"
    Accessible.onPressAction: gauge.clicked()

    Rectangle {
        anchors.fill: parent; radius: 7
        color: Theme.alpha(Theme.accent, gauge.on || gauge.pulled ? 0.9 : ma.containsMouse ? 0.3 : 0)
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    Item {
        id: mini
        x: 5; y: 3; width: 28; height: 14
        readonly property color ink: gauge.on || gauge.pulled ? Theme.onAccent : ma.containsMouse ? Theme.text : Theme.text2
        // nothing open, or one window over everything: a plain frame
        Rectangle { visible: Tiles.covered || !Tiles.tiles.length; anchors.fill: parent; radius: 3; color: "transparent"; border.width: 1.5; border.color: mini.ink }
        Repeater {
            model: Tiles.covered ? 0 : Tiles.tiles.length
            Rectangle {
                required property int index
                readonly property var t: Tiles.tiles[index] || { x: 0, y: 0, w: 1, h: 1, address: "" }
                readonly property bool active: t.address === Tiles.address(Tiles.activeWindow)
                x: (t.x - Tiles.area.x) / Tiles.area.w * mini.width + 0.75
                y: (t.y - Tiles.area.y) / Tiles.area.h * mini.height + 0.75
                width: Math.max(2, t.w / Tiles.area.w * mini.width - 1.5)
                height: Math.max(2, t.h / Tiles.area.h * mini.height - 1.5)
                radius: 2.2
                color: active ? mini.ink : Theme.alpha(mini.ink, 0.4)
            }
        }
    }
    MouseArea {
        id: ma
        property real from: 0
        property real at: 0
        property bool moved: false
        property real turned: 0
        anchors.fill: parent; anchors.margins: -3
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: !gauge.line ? Qt.PointingHandCursor : gauge.line.across ? Qt.SplitHCursor : Qt.SplitVCursor
        function along(m) { const p = mapToItem(null, m.x, m.y); return gauge.line && !gauge.line.across ? p.y : p.x }
        onEntered: Tiles.refresh()
        onPressed: m => { moved = false; from = along(m) }
        onPositionChanged: m => {
            if (!(pressedButtons & Qt.LeftButton) || !gauge.line) return
            const p = along(m), d = p - from
            // at the edge of the screen the hand can go no further: the line glides on
            edge.way = !moved ? 0 : p <= 2 ? -1 : p >= edge.end ? 1 : 0
            if (!moved) {
                if (Math.abs(d) < 4) return
                moved = true; Tiles.hold(gauge.line); at = Tiles.wanted
            }
            if (!edge.way) Tiles.moveTo(at + d)
        }
        onReleased: { edge.way = 0; if (moved) Tiles.release() }
        onCanceled: { edge.way = 0; if (moved) Tiles.release(); moved = false }
        onClicked: m => {
            if (moved) return
            if (m.button === Qt.RightButton) Tiles.shareTo(gauge.line, 0.5)
            else gauge.clicked()
        }
        onWheel: w => {
            turned += w.angleDelta.y / 120
            const n = Math.trunc(turned)
            if (n) { turned -= n; Tiles.nudge(n * 0.02); wheelSaid.restart() }
        }
    }

    // what it does, and while pulling: how the screen is shared
    PopupWindow {
        anchor.item: gauge
        anchor.edges: Edges.Bottom | Edges.Left
        anchor.gravity: Edges.Bottom | Edges.Right
        anchor.margins.top: 8
        visible: gauge.visible && (gauge.pulled || wheelSaid.running || rest.containsHint)
        implicitWidth: tip.width; implicitHeight: tip.height
        color: "transparent"
        mask: Region {}
        Rectangle {
            id: tip
            width: said.implicitWidth + 22; height: 28; radius: 10
            color: Theme.bg; border.width: 1; border.color: Theme.borderStrong
            Text {
                id: said
                anchors.centerIn: parent
                text: gauge.pulled || wheelSaid.running ? `${gauge.share}  |  ${100 - gauge.share}`
                    : gauge.line ? "Pull to move the line between the windows  ·  click to arrange" : "Arrange windows"
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold
                font.features: { "tnum": 1 }
            }
        }
    }
    Timer { id: wheelSaid; interval: 900 }
    Timer {
        id: edge
        property int way: 0
        readonly property real end: (Shell.activeScreen ? (gauge.line && !gauge.line.across ? Shell.activeScreen.height : Shell.activeScreen.width) : 1920) - 2
        interval: 16; repeat: true; running: way !== 0
        onTriggered: { ma.at += way * 9; Tiles.moveTo(Tiles.wanted + way * 9, true) }
    }
    QtObject {
        id: rest
        property bool containsHint: false
    }
    Timer { interval: 650; running: ma.containsMouse && !ma.pressed && !gauge.on; onTriggered: rest.containsHint = true }
    Connections { target: ma; function onContainsMouseChanged() { if (!ma.containsMouse) rest.containsHint = false } function onPressedChanged() { rest.containsHint = false } }
}
