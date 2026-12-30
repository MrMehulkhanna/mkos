import QtQuick
import Quickshell.Widgets
import "root:/Config"
import "root:/Services"

// The slides of an update: a picture, what is new, and one sentence about it.
// They turn by themselves, and wait while the pointer is on them.
Item {
    id: deck
    property var slides: News.slides
    property int at: 0
    property bool playing: true
    readonly property int count: slides.length
    readonly property var now: count ? slides[Math.min(at, count - 1)] : null
    implicitHeight: count ? Math.round(width / 2) + 96 : 0
    visible: count > 0

    function go(n) { if (count) { at = (n + count) % count; turn.restart() } }
    onSlidesChanged: at = 0
    Timer { id: turn; interval: 7000; repeat: true; running: deck.visible && deck.playing && deck.count > 1 && !over.hovered; onTriggered: deck.at = (deck.at + 1) % deck.count }
    HoverHandler { id: over }

    ClippingRectangle {
        id: frame
        width: parent.width; height: Math.round(width / 2)
        radius: Theme.radiusLg
        color: Theme.surface
        Repeater {
            model: deck.slides
            Image {
                required property var modelData
                required property int index
                readonly property bool here: index === deck.at
                width: frame.width; height: frame.height
                source: modelData.picture ? News.folder + "/" + modelData.picture : ""
                sourceSize.width: 1440
                fillMode: Image.PreserveAspectCrop
                asynchronous: true; smooth: true; mipmap: true
                opacity: here && status === Image.Ready ? 1 : 0
                scale: here ? 1 : 1.03
                Behavior on opacity { NumberAnimation { duration: Theme.slow * 1.6; easing.type: Easing.InOutQuad } }
                Behavior on scale { NumberAnimation { duration: Theme.slow * 2.4; easing.type: Easing.OutCubic } }
            }
        }
        Rectangle { anchors.fill: parent; radius: frame.radius; color: "transparent"; border.width: 1; border.color: Theme.borderStrong }

        component Turn: IconButton {
            anchors.verticalCenter: parent.verticalCenter
            implicitWidth: 34; implicitHeight: 34; radius: 17
            restColor: Theme.alpha(Theme.bg, 0.62)
            opacity: over.hovered && deck.count > 1 ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        }
        Turn { icon: "chevron-left"; anchors { left: parent.left; leftMargin: 12 } onClicked: deck.go(deck.at - 1) }
        Turn { icon: "chevron-right"; anchors { right: parent.right; rightMargin: 12 } onClicked: deck.go(deck.at + 1) }
    }

    Column {
        anchors { left: parent.left; right: dots.left; rightMargin: 20; top: frame.bottom; topMargin: 16 }
        spacing: 5
        Text {
            width: parent.width; elide: Text.ElideRight
            text: deck.now ? deck.now.title : ""
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXl; font.weight: Font.DemiBold
        }
        Text {
            width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
            text: deck.now ? deck.now.text : ""
            color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontMd; lineHeight: 1.25
        }
    }
    Row {
        id: dots
        anchors { right: parent.right; top: frame.bottom; topMargin: 24 }
        spacing: 6
        visible: deck.count > 1
        Repeater {
            model: deck.count
            Rectangle {
                required property int index
                readonly property bool here: index === deck.at
                width: here ? 18 : 6; height: 6; radius: 3
                color: here ? Theme.accent : Theme.alpha(Theme.text, 0.22)
                Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
                Behavior on color { ColorAnimation { duration: Theme.normal } }
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: deck.go(parent.index) }
            }
        }
    }
}
