import QtQuick
import "root:/Config"

// Icon, label and description on the left, control on the right. Inside a Group
// it keeps its distance from the edges and draws the line to the next row itself.
Item {
    id: root
    property string icon: ""
    property color tint: Theme.text2
    property string label: ""
    property string description: ""
    default property alias control: slot.data

    // the item that lies in the group: this row, or what wraps it in a Repeater
    readonly property Item host: parent && parent.isGroup !== true && parent.parent && parent.parent.isGroup === true ? parent : root
    readonly property bool grouped: !!host.parent && host.parent.isGroup === true
    readonly property int pad: grouped ? 18 : 0
    readonly property int air: grouped ? 28 : 20

    width: parent ? parent.width : 400
    // as tall as its text or its control, whichever needs more
    height: Math.max(grouped ? 62 : 48, slot.childrenRect.height + air - 4, words.implicitHeight + air)

    Rectangle {
        id: tile
        visible: root.icon !== ""
        width: 34; height: 34; radius: 10
        anchors { left: parent.left; leftMargin: root.pad; verticalCenter: parent.verticalCenter }
        color: Theme.alpha(Theme.text, 0.055)
        Icon { anchors.centerIn: parent; name: root.icon || "info"; size: 17; color: root.tint }
    }
    Column {
        id: words
        anchors { left: tile.visible ? tile.right : parent.left; leftMargin: tile.visible ? 14 : root.pad; verticalCenter: parent.verticalCenter }
        width: parent.width - x - slot.width - root.pad - (slot.width > 0 ? 24 : 0)
        spacing: 3
        Text { text: root.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.Medium; elide: Text.ElideRight; width: parent.width }
        Text { visible: root.description !== ""; text: root.description; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; lineHeight: 1.12; wrapMode: Text.WordWrap; width: parent.width }
    }
    Item {
        id: slot
        anchors { right: parent.right; rightMargin: root.pad; verticalCenter: parent.verticalCenter }
        width: childrenRect.width; height: childrenRect.height
    }
    Rectangle {
        visible: !!root.host.parent && root.host.y + root.host.height < root.host.parent.height - 1
        anchors { left: words.left; right: parent.right; rightMargin: root.pad; bottom: parent.bottom }
        height: 1; color: Theme.border
    }
}
