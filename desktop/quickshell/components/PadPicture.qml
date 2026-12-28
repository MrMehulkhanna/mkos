import QtQuick
import "root:/Config"

// A touchpad with a finger on it that shows what to do. `act` is the lesson;
// without `playing` nothing moves and nothing is redrawn.
Rectangle {
    id: root
    property string act: "volume"                // "volume" | "light" | "song" | "corner" | "swipe"
    property bool playing: true
    property real shown: -1                      // 0..1: a real finger is doing it, show that instead of the demonstration
    property int round: 0                        // how often the demonstration has run
    readonly property real k: width / 440        // everything is measured on a pad 440 wide
    readonly property bool leftSide: (act === "volume") !== Settings.padSwap
    readonly property bool side: act === "volume" || act === "light"
    readonly property color glow: act === "volume" ? Theme.blue : act === "light" ? Theme.yellow : act === "song" ? Theme.purple : Theme.teal

    // t runs 0..1 once a round; `go` is where the finger is on its way there and back
    property real t: 0
    readonly property real go: shown >= 0 ? shown : 0.5 - 0.5 * Math.cos(2 * Math.PI * t)
    NumberAnimation on t { running: root.playing && root.visible; from: 0; to: 1; duration: 3200; loops: Animation.Infinite }
    onTChanged: { if (t < _last) round++; _last = t }
    property real _last: 0

    radius: 26 * k
    border.width: 1; border.color: Theme.borderStrong
    gradient: Gradient {
        GradientStop { position: 0; color: Theme.surface3 }
        GradientStop { position: 1; color: Theme.surface }
    }

    // ── the part of the pad that counts ──
    Rectangle {
        visible: root.side
        x: root.leftSide ? 9 * root.k : parent.width - width - 9 * root.k; y: 9 * root.k
        width: 40 * root.k; height: parent.height - 18 * root.k; radius: 18 * root.k
        color: Theme.alpha(root.glow, 0.12); border.width: 1; border.color: Theme.alpha(root.glow, 0.45)
        Rectangle {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 3 * root.k }
            height: Math.max(34 * root.k, (parent.height - 6 * root.k) * (0.18 + 0.64 * root.go)); radius: 15 * root.k
            color: Theme.alpha(root.glow, 0.55)
        }
    }
    Rectangle {
        visible: root.act === "song"
        x: 60 * root.k; y: 9 * root.k; width: parent.width - 120 * root.k; height: 40 * root.k; radius: 18 * root.k
        color: Theme.alpha(root.glow, 0.12); border.width: 1; border.color: Theme.alpha(root.glow, 0.45)
        Rectangle {
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 3 * root.k }
            width: (parent.width - 6 * root.k) * (0.1 + 0.8 * root.go); radius: 15 * root.k; color: Theme.alpha(root.glow, 0.55)
        }
    }

    // ── what it does ──
    Column {
        anchors.centerIn: parent
        spacing: 10 * root.k
        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            name: ({ volume: "volume-high", light: "sun", song: "play", corner: "sliders", swipe: "layers" })[root.act] || "touchpad"
            size: Math.round(46 * root.k); color: root.glow
        }
        Rectangle {
            visible: root.side || root.act === "song"
            anchors.horizontalCenter: parent.horizontalCenter
            width: 130 * root.k; height: 6 * root.k; radius: height / 2; color: Theme.alpha(Theme.text, 0.12)
            Rectangle { height: parent.height; radius: height / 2; color: root.glow; width: parent.width * (root.shown >= 0 ? root.shown : 0.18 + 0.64 * root.go) }
        }
        Row {                                    // workspaces: the middle one moves on
            visible: root.act === "swipe"
            anchors.horizontalCenter: parent.horizontalCenter; spacing: 8 * root.k
            Repeater { model: 3; Rectangle { width: 40 * root.k; height: 25 * root.k; radius: 6 * root.k; color: Math.round(root.go * 2) === index ? root.glow : Theme.alpha(Theme.text, 0.12); Behavior on color { ColorAnimation { duration: 160 } } } }
        }
    }

    // ── the fingers ──
    component Tip: Item {
        id: tip
        property real ring: 0
        width: 38 * root.k; height: width
        Rectangle { anchors.centerIn: parent; width: parent.width * 1.75; height: width; radius: width / 2; color: Theme.alpha(root.glow, 0.20) }
        Rectangle { anchors.fill: parent; radius: width / 2; color: Qt.rgba(1, 1, 1, 0.94) }
    }
    Tip {
        visible: root.side
        x: (root.leftSide ? 29 * root.k : root.width - 29 * root.k) - width / 2
        y: root.height * (0.80 - 0.60 * root.go) - height / 2
    }
    Tip { visible: root.act === "song"; y: 29 * root.k - height / 2; x: root.width * (0.22 + 0.56 * root.go) - width / 2 }
    Item {                                       // resting in the corner until the ring is full
        visible: root.act === "corner"
        x: root.width - 40 * root.k; y: 40 * root.k
        readonly property real full: root.shown >= 0 ? root.shown : Math.max(0, Math.min(1, (root.t - 0.2) / 0.45))
        Tip { anchors.centerIn: parent }
        Repeater {
            model: 20
            Rectangle {
                required property int index
                readonly property real a: index / 20 * 2 * Math.PI - Math.PI / 2
                x: Math.cos(a) * 31 * root.k - width / 2; y: Math.sin(a) * 31 * root.k - height / 2
                width: 5 * root.k; height: width; radius: width / 2
                color: index / 20 < parent.full ? root.glow : Theme.alpha(Theme.text, 0.14)
            }
        }
    }
    Repeater {
        model: root.act === "swipe" ? 3 : 0
        Tip { required property int index; x: root.width * (0.22 + 0.36 * root.go) + index * 48 * root.k - width / 2; y: root.height * 0.80 - Math.abs(index - 1) * -7 * root.k - height / 2 }
    }
}
