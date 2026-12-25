import QtQuick
import "root:/Config"

// One of the window buttons in the top bar: a quiet icon that lights up in its
// own colour. (A file of its own: a component defined inside WinControls.qml
// is not found when the running desktop reloads itself after an update.)
Rectangle {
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
