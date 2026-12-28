import QtQuick
import Quickshell
import "root:/Config"

// An app's picture on a tile of one size, so that icons of every make and shape line up.
// Without a picture: its first letter, in a colour of its own that stays the same.
Rectangle {
    id: root
    property string icon: ""             // a name from the icon theme, or a path
    property string name: ""
    property int size: 44
    property real fill: 0.72             // how much of the tile the picture takes
    readonly property bool there: pic.status === Image.Ready
    readonly property color own: {
        const all = [Theme.blue, Theme.purple, Theme.green, Theme.teal, Theme.yellow, Theme.red]
        let h = 0
        for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 9973
        return all[h % all.length]
    }
    width: size; height: size; radius: Math.round(size * 0.3)
    color: !there ? Theme.alpha(own, 0.2) : Theme.alpha(Theme.text, 0.07)
    Image {
        id: pic
        anchors.centerIn: parent
        width: Math.round(root.size * root.fill); height: width
        source: root.icon ? Quickshell.iconPath(root.icon, true) : ""
        sourceSize: Qt.size(128, 128); smooth: true; mipmap: true; asynchronous: true
    }
    Text {
        anchors.centerIn: parent; visible: !root.there && pic.status !== Image.Loading
        text: root.name.slice(0, 1).toUpperCase(); color: root.own
        font.family: Theme.font; font.pixelSize: Math.round(root.size * 0.44); font.weight: Font.Bold
    }
}
