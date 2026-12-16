import QtQuick
import Quickshell
import Quickshell.Hyprland
import "root:/Config"

// Minimise / maximise / close for the focused window. Focus moves only on
// click (input:follow_mouse = 2 in hyprland.lua), so reaching these
// buttons across other windows never changes which window they act on.
// Settings > Windows can put them at the right end of the bar instead.
Rectangle {
    id: winCtl
    // a small pill so the three buttons read as one control, wherever it sits
    anchors.verticalCenter: parent.verticalCenter
    height: 26; radius: 13; width: ctlRow.width + 4
    color: ctlHover.hovered ? Theme.alpha(Theme.text, 0.07) : "transparent"
    border.width: ctlHover.hovered ? 1 : 0; border.color: Theme.border
    Behavior on color { ColorAnimation { duration: Theme.fast } }
    HoverHandler { id: ctlHover }
    Row {
        id: ctlRow
        anchors.centerIn: parent
        spacing: 1

        IconButton {
            icon: "minus"; iconSize: 12; padding: 5
            // mkos-win, not a bare dispatch: moving the window to
            // special:minimized is only half of minimising. If that
            // workspace happens to be open on the monitor, the window
            // lands somewhere still visible and the button looks dead.
            // mkos-win hides it afterwards.
            //
            // The address is passed explicitly because a click here can
            // move focus before the dispatch lands, and "the active
            // window" would then be the wrong one.
            onClicked: {
                const t = Hyprland.activeToplevel
                const addr = t && t.lastIpcObject ? (t.lastIpcObject.address || "") : ""
                Quickshell.execDetached(addr ? ["mkos-win", "minimize", addr]
                                             : ["mkos-win", "minimize"])
            }
        }
        IconButton {
            icon: "maximize"; iconSize: 12; padding: 5
            onClicked: Quickshell.execDetached(["hyprctl", "dispatch", "hl.dsp.window.fullscreen()"])
        }
        IconButton {
            id: closeBtn
            icon: "x"; iconSize: 12; padding: 5
            iconColor: hovered ? Theme.red : Theme.text2
            onClicked: Quickshell.execDetached(["hyprctl", "dispatch", "hl.dsp.window.close()"])
        }
    }
}
