import QtQuick
import "root:/Config"

// A small line to type in, for forms.
Rectangle {
    id: root
    property alias text: input.text
    property alias input: input
    property string hint: ""
    property bool number: false
    signal accepted()
    height: 30; radius: 9
    color: Theme.alpha(Theme.text, 0.055); border.width: 1; border.color: input.activeFocus ? Theme.alpha(Theme.accent, 0.55) : Theme.border
    TextInput {
        id: input
        anchors { fill: parent; leftMargin: 10; rightMargin: 8 }
        verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true
        color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; selectionColor: Theme.alpha(Theme.accent, 0.4)
        validator: root.number ? numbers : null
        onAccepted: root.accepted()
        Text { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; visible: !input.text; text: root.hint; color: Theme.muted; font: input.font }
    }
    RegularExpressionValidator { id: numbers; regularExpression: /\d{0,5}([.,]\d?)?/ }
}
