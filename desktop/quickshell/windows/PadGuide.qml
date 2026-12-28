import QtQuick
import Quickshell
import Quickshell.Hyprland
import "root:/Config"
import "root:/Services"
import "root:/components"

// "How to use it" for the touchpad: one thing at a time, shown on a drawn pad.
// The real touchpad works while this is open, so doing it ticks the step off.
OverlayWindow {
    id: win
    name: "padguide"
    property int step: 0
    property bool done: false                    // this step was just done with a real finger
    readonly property bool finished: step >= steps.length
    readonly property string volumeSide: Settings.padSwap ? "right" : "left"
    readonly property string lightSide: Settings.padSwap ? "left" : "right"
    readonly property var steps: [
        { act: "volume", title: "Volume", text: "Put a finger on the " + volumeSide + " edge and slide up or down.", on: Settings.padEdges },
        { act: "light", title: "Brightness", text: "The same on the " + lightSide + " edge.", on: Settings.padEdges },
        { act: "song", title: "Music", text: "Slide along the top edge to move forward and back in the song.", on: Settings.padEdges },
        { act: "corner", title: "The control pad", text: "Rest a finger in the top right corner until the ring is full. The whole touchpad becomes sliders and buttons. Press Done on it to come back.", on: Settings.padCorner },
        { act: "swipe", title: "Between workspaces", text: "Three fingers to the left or right. Three up shows everything that is open, three down shows the desktop.", on: Settings.touchGestures },
    ]
    readonly property var cur: steps[Math.min(step, steps.length - 1)]
    readonly property bool waiting: open && !finished && !done && Pad.here && cur.on

    onOpened: { step = 0; done = false }
    onOpenChanged: if (!open) onward.stop()
    function go(n) { onward.stop(); done = false; if (n > steps.length) Shell.closeAll(); else step = Math.max(0, n) }
    function did(act) { if (waiting && cur.act === act) { done = true; onward.restart() } }
    function turnOn() { if (cur.act === "corner") Settings.padCorner = true; else if (cur.act === "swipe") HyprOpts.setGestures(true); else Settings.padEdges = true }
    // on to the next one, but not while the finger is still at it
    Timer { id: onward; interval: 1500; onTriggered: if (Pad.sliding || Pad.on) restart(); else win.go(win.step + 1) }
    Connections {
        target: Pad
        function onEdgeUsed(what) { win.did(what) }
        function onOnChanged() { if (Pad.on) win.did("corner") }
    }
    Connections { target: Hyprland; function onFocusedWorkspaceChanged() { win.did("swipe") } }

    Glass {
        elevation: 3
        anchors.centerIn: parent
        width: Math.min(720, parent.width - 60); height: Math.min(610, parent.height - 56)
        radius: Theme.radiusXl; color: Theme.glassStrong
        opacity: win.open ? 1 : 0; scale: win.open ? 1 : 0.96
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
        MouseArea { anchors.fill: parent }

        // how far you are
        Row {
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 30 }
            spacing: 7
            Repeater {
                model: win.steps.length
                Rectangle {
                    required property int index
                    width: index === win.step ? 28 : 8; height: 8; radius: 4
                    color: index === win.step ? Theme.teal : index < win.step ? Theme.alpha(Theme.teal, 0.5) : Theme.alpha(Theme.text, 0.15)
                    Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
                    MouseArea { anchors.fill: parent; anchors.margins: -5; onClicked: win.go(parent.index) }
                }
            }
        }
        IconButton { icon: "x"; anchors { right: parent.right; top: parent.top; margins: 18 } onClicked: Shell.closeAll() }

        PadPicture {
            id: picture
            visible: !win.finished
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 66 }
            width: 420; height: 250
            act: win.cur.act; playing: win.open && !win.finished
            shown: Pad.what !== "" && Pad.what === win.cur.act ? Pad.level : win.cur.act === "corner" && Pad.hold > 0 ? Pad.hold : -1
        }
        Rectangle {
            visible: win.finished
            anchors.centerIn: picture
            width: 104; height: 104; radius: 52; color: Theme.alpha(Theme.green, 0.16); border.width: 1; border.color: Theme.alpha(Theme.green, 0.5)
            Icon { anchors.centerIn: parent; name: "check"; size: 50; color: Theme.green }
        }

        Column {
            anchors { left: parent.left; right: parent.right; top: picture.bottom; topMargin: 28; leftMargin: 70; rightMargin: 70 }
            spacing: 9
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: win.finished ? "That's all of it" : win.cur.title; color: Theme.text; font.family: Theme.font; font.pixelSize: 25; font.weight: Font.Bold; font.letterSpacing: -0.4 }
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: win.finished ? "Sides, speed and switches are in Settings, on the page Touchpad & Mouse." : win.cur.text; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontBody; lineHeight: 1.2 }
        }

        // whether it worked, or what is in the way
        Rectangle {
            visible: !win.finished
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 84 }
            width: say.width + 30; height: 34; radius: 17
            color: win.done ? Theme.alpha(Theme.green, 0.18) : Theme.alpha(Theme.text, 0.06)
            Behavior on color { ColorAnimation { duration: Theme.normal } }
            Row {
                id: say
                anchors.centerIn: parent; spacing: 8
                Icon { anchors.verticalCenter: parent.verticalCenter; visible: win.done || !win.cur.on; name: win.done ? "check" : "power"; size: 15; color: win.done ? Theme.green : Theme.text2 }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: win.done ? "Yes, like that" : !Pad.here ? "No touchpad to try it on" : !win.cur.on ? "This is off. Turn it on" : "Try it now on your touchpad"
                    color: win.done ? Theme.green : Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold
                }
            }
            MouseArea { anchors.fill: parent; enabled: Pad.here && !win.cur.on; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: win.turnOn() }
        }

        component Go: IconButton { implicitHeight: 38; padding: 20; radius: 11; iconSize: 14; restColor: Theme.alpha(Theme.text, 0.07) }
        Go { visible: win.step > 0; icon: "arrow-left"; label: "Back"; anchors { left: parent.left; bottom: parent.bottom; margins: 24 } onClicked: win.go(win.step - 1) }
        Go { visible: win.finished; icon: "gear"; label: "Settings"; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 24 } onClicked: { Shell.settingsSection = "Touchpad & Mouse"; Shell.open("settings") } }
        Go { icon: win.finished ? "check" : "arrow-right"; label: win.finished ? "Done" : "Next"; active: true; activeColor: Theme.teal; anchors { right: parent.right; bottom: parent.bottom; margins: 24 } onClicked: win.go(win.step + 1) }
    }
}
