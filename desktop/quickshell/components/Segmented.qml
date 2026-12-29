import QtQuick
import "root:/Config"

// Segmented control. `options` = [{value, label}] ; `value` owner-controlled.
Rectangle {
    id: root
    property var options: []
    property var value
    property int size: 28
    signal selected(var v)
    height: size; width: row.width + 6; radius: size / 2
    color: Theme.alpha(Theme.text, 0.06); border.width: 1; border.color: Theme.border
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: root.options
            Rectangle {
                required property var modelData
                readonly property bool on: modelData.value === root.value
                height: root.size - 6; width: t.implicitWidth + (root.size > 32 ? 32 : 22); radius: height / 2
                color: on ? Theme.accent : sma.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.fast } }
                Text { id: t; anchors.centerIn: parent; text: modelData.label; color: parent.on ? Theme.onAccent : Theme.text2; font.family: Theme.font; font.pixelSize: root.size > 32 ? Theme.fontSm : Theme.fontXs; font.weight: parent.on ? Font.DemiBold : Font.Medium }
                MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; onClicked: root.selected(modelData.value) }
            }
        }
    }
}
