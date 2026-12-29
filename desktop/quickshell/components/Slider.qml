import QtQuick
import "root:/Config"

// Horizontal slider with an icon. Emits `moved(value)` only for user input;
// external `value` updates are ignored while dragging so live system
// updates never fight the hand.
Item {
    id: root
    property real   value: 0.5            // 0..1, owner-controlled
    property string icon: "sun"
    property bool   dragging: ma.pressed
    property real   shown: dragging ? _drag : value
    property real   _drag: 0
    property color  fillColor: Theme.accent
    property int    valueWidth: 34
    property string valueText: Math.round(shown * 100) + "%"
    signal moved(real v)
    signal iconClicked()

    implicitHeight: 34
    implicitWidth: 200

    Icon {
        id: ic
        visible: root.icon !== ""
        name: root.icon || "sun"; size: 16; color: Theme.text2
        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
        MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: root.iconClicked() }
    }

    Item {
        id: track
        anchors { left: ic.visible ? ic.right : parent.left; leftMargin: ic.visible ? 12 : 0; right: txt.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
        height: 34

        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 4; radius: 2
            color: Theme.surface3
            border.width: 1; border.color: Theme.border
        }
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(4, parent.width * root.shown); height: 4; radius: 2
            color: root.fillColor
            Behavior on width { enabled: !root.dragging; NumberAnimation { duration: Theme.fast } }
        }
        Rectangle {
            id: knob
            width: 14; height: 14; radius: 7
            x: Math.max(0, Math.min(parent.width - width, parent.width * root.shown - width / 2))
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.text
            border.width: 1; border.color: Theme.alpha(Theme.bg, 0.6)
            scale: ma.pressed ? 1.15 : ma.containsMouse ? 1.05 : 1
            Behavior on scale { NumberAnimation { duration: Theme.fast } }
            Behavior on x { enabled: !root.dragging; NumberAnimation { duration: Theme.fast } }
        }
        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            function set(mx) {
                root._drag = Math.max(0, Math.min(1, mx / width))
                root.moved(root._drag)
            }
            onPressed: mouse => set(mouse.x)
            onPositionChanged: mouse => { if (pressed) set(mouse.x) }
            onWheel: wheel => { const v = Math.max(0, Math.min(1, root.value + (wheel.angleDelta.y > 0 ? 0.05 : -0.05))); root.moved(v) }
        }
    }

    Text {
        id: txt
        text: root.valueText
        color: Theme.text2
        font.family: Theme.font; font.pixelSize: Theme.fontXs; font.features: { "tnum": 1 }
        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        width: root.valueWidth; horizontalAlignment: Text.AlignRight
    }
}
