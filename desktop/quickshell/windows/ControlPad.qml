import QtQuick
import Quickshell
import Quickshell.Wayland
import "root:/Config"
import "root:/Services"
import "root:/components"

// The control pad: the touchpad itself, drawn on the screen. While it is open
// the fingers on the touchpad belong to it: the sides are sliders, the middle
// has the music, the bottom row a few switches. Where a finger is on the pad,
// a light is on the picture, so nobody has to look down. The mouse works too.
PanelWindow {
    id: win
    screen: Shell.activeScreen
    anchors.bottom: true
    margins.bottom: 40
    implicitWidth: pad.width + 80
    implicitHeight: pad.height + 90
    color: "transparent"
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "quickshell-osd"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    mask: Region { item: Pad.on ? pad : null }
    visible: Pad.on || pad.opacity > 0

    readonly property var player: Pad.player
    function clock(s) { s = Math.max(0, Math.floor(s)); const m = Math.floor(s / 60), h = Math.floor(m / 60); return (h ? h + ":" + String(m % 60).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0") }

    // the song moves on by itself; the player only says where it is when asked
    property real songAt: 0
    Timer { interval: 500; repeat: true; triggeredOnStart: true; running: Pad.on && Pad.canSeek; onTriggered: win.songAt = Pad.now("song") }

    // ── what is where (0..1 of the touchpad) ───────────────────────────
    readonly property real side: 0.17            // width of the sliders
    readonly property real songEnd: 0.40         // the song takes the top of the middle
    readonly property real row: 0.71             // the switches begin here
    readonly property var buttons: [
        { id: "prev", x: side, y: songEnd, w: 0.20, h: row - songEnd },
        { id: "play", x: side + 0.20, y: songEnd, w: 0.26, h: row - songEnd },
        { id: "next", x: side + 0.46, y: songEnd, w: 0.20, h: row - songEnd },
        { id: "mute", x: side, y: row, w: 0.132, h: 1 - row },
        { id: "mic", x: side + 0.132, y: row, w: 0.132, h: 1 - row },
        { id: "eye", x: side + 0.264, y: row, w: 0.132, h: 1 - row },
        { id: "dnd", x: side + 0.396, y: row, w: 0.132, h: 1 - row },
        { id: "done", x: side + 0.528, y: row, w: 0.132, h: 1 - row },
    ]
    function buttonAt(x, y) {
        const b = buttons.find(b => x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h)
        return b ? b.id : ""
    }
    function press(id) {
        if (id === "prev" && player && player.canGoPrevious) player.previous()
        else if (id === "play" && player && player.canTogglePlaying) player.togglePlaying()
        else if (id === "next" && player && player.canGoNext) player.next()
        else if (id === "mute") Audio.toggleMute()
        else if (id === "mic") Audio.toggleMicMute()
        else if (id === "eye") EyeComfort.toggle()
        else if (id === "dnd") Notifs.toggleDnd()
        else if (id === "done") Pad.close()
    }

    // ── the fingers ────────────────────────────────────────────────────
    // A finger that starts on a slider moves it, however far it strays. One that
    // starts on the buttons looks for one: what lies under it lights up, and
    // lifting the finger presses it.
    property var fingers: ({})                   // number → { x, y, slider, lx, ly }
    property string slides: ""                   // the slider in use
    function down(n, x, y) {
        const slider = x < side ? (Settings.padSwap ? "light" : "volume") : x >= 1 - side ? (Settings.padSwap ? "volume" : "light") : y < songEnd ? "song" : ""
        const f = Object.assign({}, fingers)
        f[n] = { x: x, y: y, slider: slider && !slides ? slider : slider ? "-" : "" }
        fingers = f
        if (f[n].slider && f[n].slider !== "-") { slides = slider; Pad.begin(slider) }
    }
    function moved(n, x, y) {
        const was = fingers[n]
        if (!was) return
        if (was.slider && was.slider === Pad.what)
            Pad.by(was.slider === "song" ? (x - was.x) * 1.4 : (was.y - y) * 1.25 * Settings.padSpeed)
        const f = Object.assign({}, fingers)
        f[n] = { x: x, y: y, slider: was.slider }
        fingers = f
    }
    function up(n) {
        const was = fingers[n]
        if (!was) return
        const f = Object.assign({}, fingers)
        delete f[n]
        fingers = f
        if (was.slider && was.slider === slides) { Pad.end(); slides = ""; songAt = Pad.now("song") }
        else if (!was.slider) press(buttonAt(was.x, was.y))
    }
    function under(id) { for (const n in fingers) if (!fingers[n].slider && buttonAt(fingers[n].x, fingers[n].y) === id) return true; return false }
    Connections {
        target: Pad
        function onFingerDown(n, x, y) { win.down(n, x, y) }
        function onFingerMoved(n, x, y) { win.moved(n, x, y) }
        function onFingerUp(n) { win.up(n) }
        function onOnChanged() { win.fingers = ({}); win.slides = ""; if (Pad.on) Audio.icon }
    }

    component Side: Item {
        id: strip
        property string what: "volume"
        property string icon: "volume-high"
        readonly property bool held: Pad.what === what
        readonly property real level: held ? Pad.level : what === "volume" ? (Audio.muted ? 0 : Audio.volume) : Power.brightness
        width: pad.width * win.side; height: pad.height
        Rectangle {
            id: well
            anchors { fill: parent; margins: 10 }
            radius: 22
            color: Theme.alpha(Theme.text, 0.06)
            border.width: 1; border.color: strip.held ? Theme.alpha(Theme.accent, 0.8) : Theme.border
            Behavior on border.color { ColorAnimation { duration: Theme.fast } }
            Item {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 4 }
                height: (parent.height - 8) * strip.level; z: 1
                clip: true
                Behavior on height { enabled: !strip.held; NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: well.height - 8; radius: 18
                    Text {                       // the same number once more, dark, where the colour has reached it
                        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 12 }
                        text: Math.round(strip.level * 100); color: Theme.onAccent
                        font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.Bold; font.features: { "tnum": 1 }
                    }
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.lighter(Theme.accent, 1.2) }
                        GradientStop { position: 1; color: Theme.accent }
                    }
                    opacity: strip.held ? 1 : 0.86
                    Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                }
            }
            Icon { z: 2; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 20 } name: strip.icon; size: 22; color: strip.level > 0.16 ? Theme.onAccent : Theme.text }
            Text {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 16 }
                text: Math.round(strip.level * 100)
                color: Theme.text
                font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.Bold; font.features: { "tnum": 1 }
            }
        }
    }

    component Key: Rectangle {
        property string id2: ""
        property string icon: "play"
        property string label: ""
        property bool lit: false                 // the switch is on
        property bool strong: false
        property bool off: false                 // nothing to do for it now
        readonly property var place: win.buttons.find(b => b.id === id2)
        readonly property bool touched: win.under(id2)
        x: pad.width * place.x + 4; y: pad.height * place.y + 4
        width: pad.width * place.w - 8; height: pad.height * place.h - (place.y >= win.row ? 14 : 8)
        radius: 18
        color: touched ? Theme.alpha(Theme.accent, 0.42) : lit ? Theme.alpha(Theme.accent, 0.24) : Theme.alpha(Theme.text, strong ? 0.10 : 0.055)
        border.width: 1; border.color: touched ? Theme.accent : lit ? Theme.alpha(Theme.accent, 0.5) : Theme.border
        opacity: off ? 0.42 : 1
        scale: touched ? 1.03 : 1
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
        Column {
            anchors.centerIn: parent
            spacing: 5
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: parent.parent.icon; size: parent.parent.strong ? 34 : parent.parent.label ? 18 : 24; color: parent.parent.lit && !parent.parent.touched ? Theme.accent : Theme.text }
            Text { visible: text !== ""; anchors.horizontalCenter: parent.horizontalCenter; text: parent.parent.label; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
        }
    }

    Glass {
        id: pad
        anchors.horizontalCenter: parent.horizontalCenter
        width: 640
        height: Math.round(width * Math.max(0.5, Math.min(0.75, Pad.padHeight / Pad.padWidth)))
        radius: 30
        elevation: 3
        color: Theme.glassStrong
        borderColor: Theme.borderStrong
        property real out: Pad.on ? 1 : 0
        Behavior on out { NumberAnimation { duration: Theme.slow; easing.type: Theme.easeMove } }
        y: 34 + 40 * (1 - out)
        opacity: Math.min(1, out * 1.4)
        scale: 0.95 + 0.05 * out

        Side { what: Settings.padSwap ? "light" : "volume"; icon: Settings.padSwap ? "sun" : Audio.icon }
        Side { x: pad.width - width; what: Settings.padSwap ? "volume" : "light"; icon: Settings.padSwap ? Audio.icon : "sun" }

        // ── the song ──
        Item {
            id: songBox
            x: pad.width * win.side + 4; y: 10
            width: pad.width * (1 - 2 * win.side) - 8; height: pad.height * win.songEnd - 14
            readonly property bool held: Pad.what === "song"
            readonly property real level: held ? Pad.level : win.songAt
            Rectangle {
                anchors.fill: parent; radius: 22
                color: Theme.alpha(Theme.text, 0.045)
                border.width: 1; border.color: songBox.held ? Theme.alpha(Theme.accent, 0.8) : Theme.border
                Behavior on border.color { ColorAnimation { duration: Theme.fast } }
            }
            Rectangle {
                id: art
                x: 12; y: 12; width: 54; height: 54; radius: 14; color: Theme.surface3; clip: true
                Image { id: cover; anchors.fill: parent; source: win.player ? win.player.trackArtUrl : ""; sourceSize.width: 108; sourceSize.height: 108; fillMode: Image.PreserveAspectCrop; asynchronous: true; visible: status === Image.Ready }
                Icon { anchors.centerIn: parent; visible: !cover.visible; name: "play"; size: 20; color: Theme.muted }
            }
            Column {
                anchors { left: art.right; leftMargin: 14; right: parent.right; rightMargin: 16; verticalCenter: art.verticalCenter }
                spacing: 3
                Text { width: parent.width; elide: Text.ElideRight; text: win.player ? (win.player.trackTitle || win.player.identity) : "Nothing is playing"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.Bold }
                Text { width: parent.width; elide: Text.ElideRight; text: win.player ? (win.player.trackArtist || win.player.identity) : "Start some music, and its buttons work here"; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
            }
            Text { id: at; visible: Pad.canSeek; anchors { left: parent.left; leftMargin: 16; bottom: parent.bottom; bottomMargin: 12 } text: win.clock(songBox.level * (win.player ? win.player.length : 0)); color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.features: { "tnum": 1 } }
            Text { id: all; visible: Pad.canSeek; anchors { right: parent.right; rightMargin: 16; bottom: parent.bottom; bottomMargin: 12 } text: win.clock(win.player ? win.player.length : 0); color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.features: { "tnum": 1 } }
            Rectangle {
                visible: Pad.canSeek
                anchors { left: at.right; right: all.left; leftMargin: 12; rightMargin: 12; verticalCenter: at.verticalCenter }
                height: songBox.held ? 9 : 6; radius: height / 2; color: Theme.alpha(Theme.text, 0.12)
                Behavior on height { NumberAnimation { duration: Theme.fast } }
                Rectangle { width: Math.max(parent.height, parent.width * songBox.level); height: parent.height; radius: parent.radius; color: Theme.accent
                    Behavior on width { enabled: !songBox.held; NumberAnimation { duration: 480 } } }
            }
        }

        // ── the buttons ──
        Key { id2: "prev"; icon: "prev"; off: !win.player || !win.player.canGoPrevious }
        Key { id2: "play"; strong: true; icon: win.player && win.player.isPlaying ? "pause" : "play"; off: !win.player }
        Key { id2: "next"; icon: "next"; off: !win.player || !win.player.canGoNext }
        Key { id2: "mute"; icon: Audio.muted ? "volume-mute" : "volume-high"; label: Audio.muted ? "Muted" : "Sound"; lit: Audio.muted }
        Key { id2: "mic"; icon: Audio.micIcon; label: Audio.micMuted ? "Mic off" : "Mic on"; lit: Audio.micMuted }
        Key { id2: "eye"; icon: EyeComfort.enabled ? "eye-off" : "eye"; label: "Eyes"; lit: EyeComfort.enabled }
        Key { id2: "dnd"; icon: Notifs.dnd ? "bell-off" : "moon"; label: "Quiet"; lit: Notifs.dnd }
        Key { id2: "done"; icon: "check"; label: "Done" }

        // ── a light under every finger ──
        Repeater {
            model: Object.keys(win.fingers)
            Item {
                id: dot
                required property string modelData
                readonly property var f: win.fingers[modelData] || ({ x: 0, y: 0 })
                x: pad.width * f.x; y: pad.height * f.y
                Rectangle { anchors.centerIn: parent; width: 78; height: 78; radius: 39; color: Theme.alpha(Theme.accent, 0.14) }
                Rectangle { anchors.centerIn: parent; width: 48; height: 48; radius: 24; color: Theme.alpha(Theme.accent, 0.22) }
                Rectangle { anchors.centerIn: parent; width: 20; height: 20; radius: 10; color: Qt.rgba(1, 1, 1, 0.94); border.width: 3; border.color: Theme.accent }
            }
        }

        MouseArea {
            anchors.fill: parent
            onPressed: m => win.down(99, m.x / width, m.y / height)
            onPositionChanged: m => win.moved(99, m.x / width, m.y / height)
            onReleased: win.up(99)
            onCanceled: { const f = Object.assign({}, win.fingers); delete f[99]; win.fingers = f; win.slides = ""; Pad.end() }
        }
    }
    Text {
        anchors { horizontalCenter: parent.horizontalCenter; top: pad.bottom; topMargin: 12 }
        opacity: pad.opacity
        text: Pad.here ? "This is your touchpad now. Slide on the sides, lift on a button. Hold the top right corner to leave." : "Slide on the sides, click the buttons."
        color: Theme.text; style: Text.Outline; styleColor: Theme.alpha(Theme.bg, 0.55)
        font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
    }
}
