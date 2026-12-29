import QtQuick
import "root:/Config"
import "root:/Services"

// Speak into a text line: click, talk, and the words appear in it. Click again to end.
Item {
    id: root
    required property var field                   // a TextInput or TextEdit
    property int size: 26
    readonly property bool on: Listen.on && Listen.field === field
    implicitWidth: size; implicitHeight: size
    Rectangle {                                   // how loud you are
        anchors.centerIn: parent
        width: root.size + 14 * Listen.level; height: width; radius: width / 2
        visible: root.on && !Listen.ending
        color: Theme.alpha(Theme.red, 0.25)
        Behavior on width { NumberAnimation { duration: 180 } }
    }
    Rectangle {
        anchors.fill: parent; radius: width / 2
        color: root.on ? (Listen.ending ? Theme.alpha(Theme.accent, 0.25) : Theme.red) : ma.containsMouse ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Icon {
            id: ic
            anchors.centerIn: parent; size: Math.round(root.size * 0.56)
            name: root.on && Listen.ending ? "refresh" : "mic"
            color: root.on ? (Listen.ending ? Theme.accent : "white") : Theme.text2
            RotationAnimation on rotation { running: root.on && Listen.ending; loops: Animation.Infinite; from: 0; to: 360; duration: 900; onStopped: ic.rotation = 0 }
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: Listen.toggle(root.field) }
    }
}
