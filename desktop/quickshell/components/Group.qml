import QtQuick
import "root:/Config"

// Settings that belong together: a heading, one quiet surface with the rows on
// it, and a word of explanation below. Without visible rows it takes no room.
Column {
    id: root
    property string title: ""
    property string note: ""
    property int gap: 26                       // to what is above it
    default property alias rows: body.data
    readonly property bool any: body.height > 0

    width: parent ? parent.width : 400

    Item { width: 1; height: root.any && root.y > 0 ? root.gap : 0 }
    Text {
        visible: root.any && root.title !== ""
        width: parent.width; elide: Text.ElideRight
        text: root.title; leftPadding: 4; bottomPadding: 9
        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold
    }
    Rectangle {
        width: parent.width; height: body.height; radius: Theme.radiusLg
        color: Theme.alpha(Theme.text, 0.035)
        border.width: root.any ? 1 : 0; border.color: Theme.border
        Column { id: body; readonly property bool isGroup: true; width: parent.width }
    }
    Text {
        visible: root.any && root.note !== ""
        width: parent.width; wrapMode: Text.WordWrap
        text: root.note; leftPadding: 4; rightPadding: 4; topPadding: 9
        color: Theme.text2; opacity: 0.85; font.family: Theme.font; font.pixelSize: Theme.fontSm; lineHeight: 1.15
    }
}
