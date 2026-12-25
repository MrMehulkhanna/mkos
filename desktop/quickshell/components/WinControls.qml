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

    Row {
        id: ctlRow
        anchors.centerIn: parent
        spacing: 1
        WinButton { icon: "arrange"; hint: "Arrange this window"; on: winCtl.menuOpen
              onClicked: { const p = winCtl.mapToItem(null, 0, winCtl.height); Shell.arrange(winCtl.current, winCtl.address, p.x) } }
        WinButton { icon: "chevron-down"; hint: "Minimise"; tint: Theme.yellow; onClicked: winCtl.act(["minimize"]) }
        WinButton { icon: winCtl.big ? "shrink" : "grow"; hint: winCtl.big ? "Back to its size" : "Maximise"; tint: Theme.green
              onClicked: winCtl.act(["snap", winCtl.big ? "restore" : "max"]) }
        WinButton { icon: "x"; hint: "Close"; tint: Theme.red; onClicked: winCtl.act(["close"]) }
    }
}
