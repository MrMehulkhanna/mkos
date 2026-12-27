import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Wayland
import "root:/Config"
import "root:/Services"
import "root:/components"

// Volume, brightness and the place in the song while they change: a capsule
// slides out of the side of the screen the finger is on. It answers the slides
// on the touchpad (Services/Pad.qml) and the volume and brightness keys alike.
// Click-through, and never in front of a panel that shows the same slider.
PanelWindow {
    id: osd
    screen: Shell.activeScreen
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "quickshell-osd"
    mask: Region {}
    visible: shown || upright.opacity > 0 || song.opacity > 0 || ring.opacity > 0

    property string what: "volume"               // volume | light | song
    property bool shown: Pad.sliding && !Pad.on || lingers.running
    Timer { id: lingers; interval: 1100 }

    readonly property real level: Pad.sliding ? Pad.level : what === "volume" ? (Audio.muted ? 0 : Audio.volume) : what === "light" ? Power.brightness : Pad.now("song")
    readonly property string icon: what === "light" ? "sun" : Pad.sliding && what === "volume"
        ? (level <= 0.001 ? "volume-mute" : level < 0.34 ? "volume-low" : level < 0.67 ? "volume-mid" : "volume-high") : Audio.icon

    // a slider for the same thing is in front of the user already
    readonly property bool elsewhere: Pad.on || Shell.overlay === "cc" || Shell.overlay === "settings"
    function show(which) {
        if (elsewhere || Pad.sliding) return
        what = which
        lingers.restart()
    }

    Connections {
        target: Pad
        function onWhatChanged() {
            if (Pad.what) { osd.what = Pad.what; lingers.stop() }
            else if (!Pad.on) lingers.restart()
        }
        function onOnChanged() { if (Pad.on) lingers.stop() }
    }

    // the keys. A new output (headphones) has a level of its own: that is no change
    property bool settled: false
    Timer { id: settle; interval: 1500; running: true; onTriggered: osd.settled = true }
    Connections {
        target: Audio
        function onSinkChanged() { osd.settled = false; settle.restart() }
        function onVolumeChanged() { if (osd.settled) osd.show("volume") }
        function onMutedChanged() { if (osd.settled) osd.show("volume") }
    }
    Connections { target: Power; function onBrightnessKey() { osd.show("light") } }

    // ── volume and brightness: upright, on their own side ──────────────
    readonly property bool onLeft: (what === "volume") !== Settings.padSwap
    Glass {
        id: upright
        readonly property bool here: osd.shown && osd.what !== "song"
        readonly property bool leftSide: osd.onLeft
        width: 46; height: 208; radius: 23
        color: Theme.glassStrong
        anchors.verticalCenter: parent.verticalCenter
        property real out: here ? 1 : 0
        Behavior on out { NumberAnimation { duration: Theme.slow; easing.type: Theme.easeMove } }
        x: leftSide ? -width - 12 + (width + 34) * out : parent.width + 12 - (width + 34) * out
        opacity: Math.min(1, out * 1.6)

        Item {
            anchors { fill: parent; margins: 5 }
            Rectangle { anchors.fill: parent; radius: width / 2; color: Theme.alpha(Theme.text, 0.07) }
            // the filled part keeps its round ends at every height, also close to nothing
            Item {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: parent.height * osd.level
                clip: true
                Behavior on height { enabled: !Pad.sliding; NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: 198; radius: width / 2
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.lighter(Theme.accent, 1.18) }
                        GradientStop { position: 1; color: Theme.accent }
                    }
                }
            }
            Icon {
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 11 }
                name: osd.icon; size: 17
                color: osd.level > 0.12 ? Theme.onAccent : Theme.text2
                Behavior on color { ColorAnimation { duration: Theme.fast } }
            }
            Text {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 11 }
                text: Math.round(osd.level * 100)
                color: osd.level > 0.92 ? Theme.onAccent : Theme.text
                font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Bold
                font.features: { "tnum": 1 }
            }
        }
    }

    // ── the song: along the top ────────────────────────────────────────
    function clock(s) { s = Math.max(0, Math.floor(s)); const m = Math.floor(s / 60), h = Math.floor(m / 60); return (h ? h + ":" + String(m % 60).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0") }
    Glass {
        id: song
        readonly property bool here: osd.shown && osd.what === "song"
        width: 380; height: 58; radius: 22
        color: Theme.glassStrong
        anchors.horizontalCenter: parent.horizontalCenter
        property real out: here ? 1 : 0
        Behavior on out { NumberAnimation { duration: Theme.slow; easing.type: Theme.easeMove } }
        y: -height - 10 + (height + 10 + Theme.barHeight + Theme.barMargin + 12) * out
        opacity: Math.min(1, out * 1.6)
        readonly property real length: Pad.player ? Pad.player.length : 0

        Text {
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 11 }
            text: Pad.player ? (Pad.player.trackTitle || Pad.player.identity) : ""
            horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
        }
        Text {
            id: at
            anchors { left: parent.left; leftMargin: 18; bottom: parent.bottom; bottomMargin: 10 }
            text: osd.clock(osd.level * song.length)
            color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.features: { "tnum": 1 }
        }
        Text {
            id: all
            anchors { right: parent.right; rightMargin: 18; bottom: parent.bottom; bottomMargin: 10 }
            text: osd.clock(song.length)
            color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.features: { "tnum": 1 }
        }
        Rectangle {
            anchors { left: at.right; right: all.left; leftMargin: 10; rightMargin: 10; verticalCenter: at.verticalCenter }
            height: 6; radius: 3; color: Theme.alpha(Theme.text, 0.12)
            Rectangle { width: Math.max(6, parent.width * osd.level); height: parent.height; radius: 3; color: Theme.accent }
        }
    }

    // ── the corner is held: a ring closes, then the control pad opens ──
    Item {
        id: ring
        width: 58; height: 58
        anchors { right: parent.right; top: parent.top; rightMargin: 26; topMargin: Theme.barHeight + Theme.barMargin + 18 }
        opacity: Pad.hold > 0.02 && (Settings.padCorner) ? 1 : 0
        scale: Pad.hold >= 1 ? 1.12 : 0.9 + 0.1 * Pad.hold
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Behavior on scale { NumberAnimation { duration: Theme.fast } }
        Rectangle { anchors.fill: parent; radius: width / 2; color: Theme.glassStrong; border.width: 1; border.color: Theme.border }
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.accent; strokeWidth: 4; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                PathAngleArc {
                    centerX: 29; centerY: 29; radiusX: 23; radiusY: 23; startAngle: -90; sweepAngle: 360 * arc
                    property real arc: Pad.hold
                    Behavior on arc { enabled: Pad.hold > 0; NumberAnimation { duration: 60 } }
                }
            }
        }
        Icon { anchors.centerIn: parent; name: Pad.on ? "x" : "touchpad"; size: 20; color: Theme.text }
    }
}
