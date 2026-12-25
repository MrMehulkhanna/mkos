import QtQuick
import Quickshell
import "root:/Config"
import "root:/Services"
import "root:/components"

// "Arrange this window", opened from the window buttons in the top bar:
// places on the screen, other workspaces, the other screen.
OverlayWindow {
    id: win
    name: "arrange"
    scrim: false
    readonly property var target: Shell.arrangeWindow
    function go(verb) { Quickshell.execDetached(["mkos-win"].concat(verb, [Shell.arrangeAddress])); Shell.closeAll() }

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
        MouseArea { anchors.fill: parent }      // a click between the tiles does not close it

        Column {
            id: body
            x: 14; y: 12; spacing: 10
            Text { text: "Put this window"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
            Grid {
                columns: 5; spacing: 8
                Repeater {
                    // name, x, y, width, height as shares of the screen
                    model: [["left", 0, 0, 1/2, 1], ["right", 1/2, 0, 1/2, 1], ["max", 0, 0, 1, 1], ["restore", 1/5, 1/5, 3/5, 3/5], ["left3", 0, 0, 1/3, 1],
                            ["topleft", 0, 0, 1/2, 1/2], ["topright", 1/2, 0, 1/2, 1/2], ["bottomleft", 0, 1/2, 1/2, 1/2], ["bottomright", 1/2, 1/2, 1/2, 1/2], ["right3", 2/3, 0, 1/3, 1]]
                    Rectangle {
                        required property var modelData
                        width: 48; height: 32; radius: 6
                        color: Theme.alpha(Theme.text, pm.containsMouse ? 0.12 : 0.05)
                        border.width: 1; border.color: pm.containsMouse ? Theme.accent : Theme.border
                        Accessible.role: Accessible.Button
                        Accessible.name: ({ left: "Left half", right: "Right half", max: "Maximise", restore: "Back into the tiles", left3: "Left third", right3: "Right third",
                                            topleft: "Top left quarter", topright: "Top right quarter", bottomleft: "Bottom left quarter", bottomright: "Bottom right quarter" })[modelData[0]]
                        Accessible.onPressAction: win.go(["snap", modelData[0]])
                        Rectangle {
                            x: 3 + modelData[1] * 42; y: 3 + modelData[2] * 26
                            width: modelData[3] * 42; height: modelData[4] * 26; radius: 3.5
                            color: pm.containsMouse ? Theme.accent : Theme.alpha(Theme.text, 0.35)
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                        }
                        MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; onClicked: win.go(["snap", modelData[0]]) }
                    }
                }
            }
            Text { text: "Move it to workspace"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
            Row {
                spacing: 6
                Repeater {
                    model: 8
                    Rectangle {
                        required property int index
                        readonly property bool here: !!(win.target && win.target.workspace && win.target.workspace.id === index + 1)
                        width: 28; height: 26; radius: 13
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
                visible: Quickshell.screens.length > 1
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
