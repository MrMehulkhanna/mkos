import QtQuick
import Quickshell
import Quickshell.Wayland
import "root:/Config"
import "root:/Services"
import "root:/components"

// One small question under the bar: is it done, what did you eat. It leaves by itself.
PanelWindow {
    id: win
    readonly property bool shown: !!Day.question && Shell.overlay !== "day"      // it waits while the day is open, instead of lying over it
    property var q: ({ title: "", text: "", buttons: [] })
    Connections { target: Day; function onQuestionChanged() { if (Day.question) { win.q = Day.question; away.restart() } } }
    screen: Shell.activeScreen
    anchors { top: true; right: true }
    margins { top: Theme.barMargin + 8; right: Theme.barMargin }
    implicitWidth: 340; implicitHeight: card.height + 24
    color: "transparent"; exclusiveZone: 0
    visible: shown || leaving.running
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "quickshell"
    onShownChanged: { if (shown) away.restart(); else leaving.restart() }
    mask: Region { item: win.shown ? card : null }
    Timer { id: leaving; interval: Theme.normal + 40 }
    Timer { id: away; interval: win.q.brief ? 6000 : /^(night|bed):/.test(win.q.key || "") ? 8 * 60000 : 45000; running: win.shown && !over.hovered; onTriggered: Day.question = null }

    Glass {
        id: card
        width: parent.width; height: col.implicitHeight + 28
        radius: Theme.radiusLg; color: Theme.glassStrong; elevation: 2
        opacity: win.shown ? 1 : 0; y: win.shown ? 0 : -10
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on y { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
        HoverHandler { id: over }
        Column {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 3
            Text { width: parent.width - 24; wrapMode: Text.WordWrap; text: win.q.title; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
            Text { width: parent.width; wrapMode: Text.WordWrap; visible: text !== ""; text: win.q.text || ""; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs }
            Row {
                topPadding: 9; spacing: 6
                Repeater {
                    model: win.q.buttons || []
                    IconButton {
                        required property string modelData
                        readonly property var say: ({ done: ["check", "Done"], later: ["clock", "Not yet"], answer: ["mic", "Answer"], open: ["arrow-right", win.q.buttons.length > 2 ? "My day" : "Open my day"], defer: ["arrow-right", "Rest tomorrow"], bedok: ["check", "Yes"], bedlate: ["clock", "30 min later"], skip: ["", "Skip"] })[modelData] || ["", modelData]
                        icon: say[0]; label: say[1]; iconSize: 13; implicitHeight: 28; padding: 11; radius: 9; weight: Font.Medium
                        active: modelData === "done"; restColor: Theme.alpha(Theme.text, 0.07)
                        onClicked: Day.answer(modelData)
                    }
                }
            }
        }
        IconButton { anchors { right: parent.right; top: parent.top; margins: 8 } icon: "x"; iconSize: 11; implicitWidth: 22; implicitHeight: 22; onClicked: Day.question = null }
    }
}
