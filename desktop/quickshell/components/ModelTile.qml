import QtQuick
import "root:/Config"
import "root:/Services"

// One model in one edition: what it is, how big, and what can be done with it
// now. The download runs in the background (mkos-models get), so the tile only
// shows how far it is; closing Settings or restarting the desktop doesn't stop it.
Rectangle {
    id: root
    property string edition: "Standard"          // the small tag on top
    property var    m: ({})                      // { id, label, size_gb, get_gb, begun_gb, installed, room, same }
    property string shared: ""                   // the job it was offered for already: the same download does both
    property bool   chosen: false                // the edition that answers
    signal used()

    readonly property bool same: !!m.same                                      // nothing to remove: both editions are one model
    readonly property var  dl: Aios.downloads[m.id] || null
    readonly property bool busy: !m.installed && !!dl && (dl.state === "loading" || dl.state === "checking")
    readonly property bool failed: !m.installed && !busy && !!dl && dl.state === "failed"
    readonly property real part: busy && dl.size > 0 ? Math.min(1, dl.have / dl.size) : 0
    readonly property real begun: dl && dl.state !== "ready" ? dl.have / 1e9 : m.begun_gb || 0      // GB that an earlier try has brought
    readonly property color tint: edition === "Standard" ? Theme.accent : Theme.purple
    function gb(n) { return (n || 0).toFixed(1) + " GB" }
    function remaining() {
        if (!dl || !dl.speed || dl.state !== "loading") return ""
        const min = (dl.size - dl.have) / dl.speed / 60
        return min < 1 ? "less than a minute left" : min < 90 ? Math.round(min) + " min left" : (min / 60).toFixed(1) + " hours left"
    }

    height: 154
    radius: Theme.radiusLg
    color: chosen && m.installed ? Theme.alpha(tint, 0.10) : Theme.alpha(Theme.text, hover.hovered ? 0.06 : 0.035)
    border.width: 1
    border.color: chosen && m.installed ? Theme.alpha(tint, 0.55) : Theme.border
    Behavior on color { ColorAnimation { duration: Theme.normal } }
    Behavior on border.color { ColorAnimation { duration: Theme.normal } }
    HoverHandler { id: hover }

    Column {
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 17 }
        spacing: 5
        Row {
            spacing: 7
            Rectangle { width: 7; height: 7; radius: 3.5; color: root.tint; anchors.verticalCenter: parent.verticalCenter }
            Text { text: root.edition; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
        }
        Text {
            width: parent.width; elide: Text.ElideRight
            text: root.same ? "The same model" : (root.m.label || "").replace(/ (Uncensored|Abliterated)$/, "")
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXl; font.weight: Font.Bold; font.letterSpacing: -0.2
        }
        Text {
            width: parent.width; elide: Text.ElideRight
            text: root.same ? "It refuses nothing to begin with"
                : root.failed ? root.dl.why
                : root.busy ? (root.dl.state === "checking" ? "Checking that it arrived whole" : root.gb(root.dl.have / 1e9) + " of " + root.gb(root.dl.size / 1e9) + (root.remaining() ? "  ·  " + root.remaining() : ""))
                : root.gb(root.m.size_gb) + (root.shared ? "  ·  the one for " + root.shared.toLowerCase() : root.edition === "Standard" ? "  ·  as its makers released it" : "  ·  answers without refusals")
            color: root.failed ? Theme.red : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
        }
    }

    // ── what can be done now ──
    Item {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
        height: 34
        visible: !root.same
        // how far the download is; a click pauses it
        Rectangle {
            visible: root.busy
            anchors.fill: parent; radius: 17; color: Theme.alpha(Theme.text, 0.08); clip: true
            Rectangle {
                width: Math.max(parent.height, parent.width * root.part); height: parent.height; radius: 17; color: root.tint
                Behavior on width { NumberAnimation { duration: 480 } }
            }
            Text {
                anchors.centerIn: parent
                text: root.dl && root.dl.state === "checking" ? "Checking" : pause.containsMouse ? "Pause" : Math.floor(root.part * 100) + " %"
                color: root.part > 0.55 ? Theme.onAccent : Theme.text
                font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Bold; font.features: { "tnum": 1 }
            }
            MouseArea { id: pause; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Aios.pauseModel(root.m.id) }
        }
        Rectangle {
            visible: !root.busy
            readonly property bool offer: !root.m.installed && root.m.room !== false
            width: words.width + 32; height: 34; radius: 17
            color: root.m.installed ? "transparent" : !offer ? Theme.alpha(Theme.text, 0.05) : get.pressed ? Qt.darker(root.tint, 1.15) : get.containsMouse ? Qt.lighter(root.tint, 1.12) : root.tint
            Behavior on color { ColorAnimation { duration: Theme.fast } }
            x: root.m.installed ? -13 : 0
            Row {
                id: words
                anchors.centerIn: parent; spacing: 6
                Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: root.m.installed ? "check" : parent.parent.offer ? "download" : "x"; size: 14
                    color: root.m.installed ? Theme.green : parent.parent.offer ? Theme.onAccent : Theme.muted
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.m.installed ? "Installed" : !parent.parent.offer ? "Needs " + Math.ceil(root.m.get_gb - (root.m.begun_gb || 0) + 2) + " GB free"
                        : root.failed ? "Try again" : root.m.get_gb === 0 ? "Set up, nothing to download"
                        : root.begun >= 0.1 ? "Go on  ·  " + root.gb(root.begun) + " are here" : "Download  ·  " + root.gb(root.m.get_gb)
                    color: root.m.installed ? Theme.text2 : parent.parent.offer ? Theme.onAccent : Theme.muted
                    font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
                }
            }
            MouseArea {
                id: get; anchors.fill: parent; hoverEnabled: true; enabled: parent.offer
                cursorShape: Qt.PointingHandCursor; onClicked: Aios.getModel(root.m.id)
            }
        }
    }
}
