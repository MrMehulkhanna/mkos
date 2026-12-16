import QtQuick
import "root:/Config"
import "root:/Services"

// One wallpaper in the Settings collection: 16:9, lifts on hover, and a
// live one plays itself while the pointer rests on it.
Item {
    id: tile
    required property string path
    property string thumb: ""
    property bool live: false
    property bool cur: false
    signal picked()
    readonly property bool hot: tma.containsMouse
    height: Math.round(width * 9 / 16)
    scale: tma.pressed ? 0.97 : hot ? 1.035 : 1
    z: hot ? 2 : 0
    Behavior on scale { NumberAnimation { duration: 260; easing.type: Easing.OutBack; easing.overshoot: 1.6 } }

    Rectangle {               // soft lift under the tile on hover
        anchors.fill: parent; anchors.margins: -1; anchors.topMargin: 6
        radius: Theme.radiusLg + 1; color: "black"
        opacity: tile.hot ? 0.45 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }
    Rectangle {
        id: frame
        anchors.fill: parent; radius: Theme.radiusLg; clip: true
        color: Theme.surface3
        Image {
            anchors.fill: parent
            source: (tile.live ? tile.thumb : tile.path) ? "file://" + (tile.live ? tile.thumb : tile.path) : ""
            fillMode: Image.PreserveAspectCrop; asynchronous: true; cache: true
            sourceSize: Qt.size(480, 270)
            opacity: status === Image.Ready ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 320 } }
        }
        Loader {
            anchors.fill: parent
            active: tile.live && tile.hot
            source: Qt.resolvedUrl("LivePreview.qml")
            onLoaded: item.path = tile.path
        }
        Rectangle {           // name sits on a fade, not a hard bar
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 46
            gradient: Gradient {
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 1; color: Qt.rgba(0, 0, 0, 0.72) }
            }
            Text {
                anchors { left: parent.left; bottom: parent.bottom; leftMargin: 12; bottomMargin: 9; right: parent.right; rightMargin: 12 }
                text: Wallpaper.niceName(tile.path); elide: Text.ElideRight
                color: "white"; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
            }
        }
        Rectangle {
            visible: tile.live
            x: 10; y: 10; height: 20; radius: 10; width: liveTag.implicitWidth + 16
            color: tile.cur ? Theme.accent : Qt.rgba(0, 0, 0, 0.55)
            Text { id: liveTag; anchors.centerIn: parent
                text: tile.cur ? (Wallpaper.liveSuspended ? "❚❚ ON AC" : "● LIVE") : tile.hot ? "▶ PREVIEW" : "LIVE"
                color: tile.cur ? Theme.onAccent : "white"
                font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.8 }
        }
        Rectangle {           // check badge on the one in use
            visible: tile.cur
            anchors { right: parent.right; top: parent.top; margins: 10 }
            width: 24; height: 24; radius: 12; color: Theme.accent
            Icon { anchors.centerIn: parent; name: "check"; size: 14; color: Theme.onAccent }
        }
    }
    Rectangle {               // selection ring drawn outside the image
        anchors.fill: parent; anchors.margins: -3
        radius: Theme.radiusLg + 3; color: "transparent"
        border.width: 2; border.color: tile.cur ? Theme.accent : tile.hot ? Theme.borderStrong : "transparent"
        Behavior on border.color { ColorAnimation { duration: 180 } }
    }
    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: tile.picked() }
}
