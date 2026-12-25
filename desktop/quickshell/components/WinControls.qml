import QtQuick
import Quickshell
import "root:/Config"
import "root:/Services"

// Arrange / minimise / maximise / close for the focused window. Focus moves
// only on click (input:follow_mouse = 2 in hyprland.lua), so reaching these
// buttons across other windows never changes which window they act on.
// Settings > Windows can put them at the right end of the bar instead.
Rectangle {
    id: winCtl
    property var current: null            // the focused window (a HyprlandToplevel)
    readonly property bool big: !!(current && current.wayland && (current.wayland.maximized || current.wayland.fullscreen))
    // the address goes along with every action: a click here can move focus
    // first, and "the active window" would then be the wrong one
    readonly property string address: !current ? "" : current.address.startsWith("0x") ? current.address : "0x" + current.address
    readonly property bool menuOpen: Shell.overlay === "arrange"
    function act(verb) { Quickshell.execDetached(["mkos-win"].concat(verb, address ? [address] : [])) }

    // a small pill so the buttons read as one control, wherever it sits
    anchors.verticalCenter: parent.verticalCenter
    height: 26; radius: 13; width: ctlRow.width + 6
    color: Theme.alpha(Theme.text, ctlHover.hovered || menuOpen ? 0.09 : 0.05)
    border.width: 1; border.color: Theme.border
    Behavior on color { ColorAnimation { duration: Theme.fast } }
    HoverHandler { id: ctlHover }

    component Dot: Rectangle {
        id: dot
        property string icon
        property string hint
        property color tint: Theme.accent
        property bool on: false
        signal clicked()
        width: 24; height: 20; radius: 10
        anchors.verticalCenter: parent.verticalCenter
        color: ma.pressed ? tint : ma.containsMouse || on ? Theme.alpha(tint, 0.85) : "transparent"
        scale: ma.pressed ? 0.9 : 1
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Behavior on scale { NumberAnimation { duration: Theme.fast } }
        Accessible.role: Accessible.Button
        Accessible.name: hint
        Accessible.onPressAction: dot.clicked()
        Icon {
            anchors.centerIn: parent; name: dot.icon; size: 13; stroke: 2.2
            color: ma.containsMouse || dot.on ? Theme.onAccent : Theme.text2
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: dot.clicked() }
    }

    Row {
        id: ctlRow
        anchors.centerIn: parent
        spacing: 1
        Dot { icon: "arrange"; hint: "Arrange this window"; on: winCtl.menuOpen
              onClicked: { const p = winCtl.mapToItem(null, 0, winCtl.height); Shell.arrange(winCtl.current, winCtl.address, p.x) } }
        Dot { icon: "chevron-down"; hint: "Minimise"; tint: Theme.yellow; onClicked: winCtl.act(["minimize"]) }
        Dot { icon: winCtl.big ? "shrink" : "grow"; hint: winCtl.big ? "Back to its size" : "Maximise"; tint: Theme.green
              onClicked: winCtl.act(["snap", winCtl.big ? "restore" : "max"]) }
        Dot { icon: "x"; hint: "Close"; tint: Theme.red; onClicked: winCtl.act(["close"]) }
    }
}
