import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "root:/Config"

// Shows where a dragged window will land. ~/.config/hypr/mkos-snap.lua calls
// it while a window is dragged against a screen edge; it never takes a click.
PanelWindow {
    id: win
    property string zone: ""
    property string monitor: ""
    // the last real place, kept while the frame fades out
    property string place: "left"

    function show(z, m) {
        if (z) { if (m) monitor = m; if (!zone) grow.from = 0.92; place = z }
        zone = z
        if (z) grow.restart()
        giveUp.restart()
    }
    IpcHandler { target: "snap"; function place(zone: string, monitor: string): void { win.show(zone, monitor) } }
    // the drag always ends with an empty zone; if that message is ever lost, go away
    Timer { id: giveUp; interval: 15000; onTriggered: win.zone = "" }

    screen: Quickshell.screens.find(s => s.name === win.monitor) || Quickshell.screens[0]
    visible: zone !== "" || frame.opacity > 0
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    mask: Region {}
    exclusionMode: ExclusionMode.Normal     // stay inside what the bar leaves free
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "mkos-snap"

    Rectangle {
        id: frame
        readonly property int gap: 5
        readonly property bool half: win.place !== "max"
        readonly property bool quarter: win.place.length > 5
        readonly property bool onRight: win.place.endsWith("right")
        readonly property bool below: win.place.startsWith("bottom")
        width: (parent.width - gap * (half ? 3 : 2)) / (half ? 2 : 1)
        height: (parent.height - gap * (quarter ? 3 : 2)) / (quarter ? 2 : 1)
        x: gap + (half && onRight ? width + gap : 0)
        y: gap + (below ? height + gap : 0)
        radius: Theme.radiusMd
        color: Theme.alpha(Theme.accent, 0.16)
        border.width: 2; border.color: Theme.alpha(Theme.accent, 0.85)
        opacity: win.zone !== "" ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Behavior on x { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        Behavior on y { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        Behavior on width { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        Behavior on height { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        NumberAnimation on scale { id: grow; from: 0.92; to: 1; duration: Theme.normal; easing.type: Theme.easeMove }
    }
}
