import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "root:/Config"
import "root:/Services"
import "root:/components"

// Voice typing indicator: a pill at the bottom of the focused screen while
// `mkos-dictate` listens or types. It follows the tool's state file, so it
// shows however dictation was started (Super+H, the terminal, a script).
// During a longer task it also lists the plan and ticks off each step.
// Click-through: it never takes the focus away from the window being typed into.
PanelWindow {
    id: osd
    screen: Shell.activeScreen
    anchors.bottom: true
    implicitWidth: pill.width + 40
    implicitHeight: pill.height + 60
    color: "transparent"
    exclusiveZone: 0
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "quickshell-osd"
    mask: Region {}

    property string state: "idle"        // idle | listening | working | speaking
    property string mode: "text"         // text | command | control
    readonly property bool shown: state !== "idle"
    visible: shown || hideAnim.running

    readonly property string dir: Quickshell.env("XDG_RUNTIME_DIR") + "/mkos"
    property var task: ({})              // {said, steps, at} while a task is at work (task.json)
    readonly property var steps: mode === "control" && state !== "speaking" && task.steps ? task.steps : []

    // the files must exist before they can be watched
    Process {
        running: true
        command: ["bash", "-c", `mkdir -p "$1" && { [ -e "$1/dictate.state" ] || printf 'state=idle\\n' > "$1/dictate.state"; }; [ -e "$1/task.json" ] || echo '{}' > "$1/task.json"`, "osd", osd.dir]
        onExited: { stateFile.reload(); taskFile.reload() }
    }
    FileView {
        id: stateFile
        path: osd.dir + "/dictate.state"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            const t = text()
            const get = (k, d) => { const m = t.match(new RegExp("^" + k + "=(.*)$", "m")); return m ? m[1] : d }
            osd.state = get("state", "idle")
            osd.mode = get("mode", "text")
        }
        onLoadFailed: osd.state = "idle"
    }
    FileView {
        id: taskFile
        path: osd.dir + "/task.json"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: { try { osd.task = JSON.parse(text()) } catch (e) { osd.task = {} } }
        onLoadFailed: osd.task = {}
    }

    Glass {
        id: pill
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: osd.shown ? 34 : -height
        Behavior on anchors.bottomMargin { NumberAnimation { id: hideAnim; duration: Theme.normal; easing.type: Theme.easeMove } }
        opacity: osd.shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        width: Math.max(row.width + 28, plan.visible ? 360 : 0)
        height: 44 + (plan.visible ? plan.height + 22 : 0)
        radius: 22
        Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
        Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
        clip: true

        Column {
            id: plan
            visible: osd.steps.length > 0
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16; topMargin: 14 }
            spacing: 7
            Repeater {
                model: osd.steps
                Row {
                    id: step
                    required property string modelData
                    required property int index
                    readonly property bool done: index < (osd.task.at || 0)
                    readonly property bool now: index === (osd.task.at || 0)
                    spacing: 9
                    Item {
                        width: 14; height: 14
                        anchors.verticalCenter: parent.verticalCenter
                        Icon { anchors.centerIn: parent; visible: step.done; name: "check"; size: 13; color: Theme.green }
                        Rectangle {
                            anchors.centerIn: parent
                            visible: !step.done
                            width: step.now ? 8 : 5; height: width; radius: width / 2
                            color: step.now ? Theme.accent : Theme.muted
                            SequentialAnimation on opacity {
                                running: step.now && osd.shown; loops: Animation.Infinite
                                NumberAnimation { from: 1; to: 0.35; duration: 600; easing.type: Easing.InOutSine }
                                NumberAnimation { from: 0.35; to: 1; duration: 600; easing.type: Easing.InOutSine }
                            }
                        }
                    }
                    Text {
                        width: plan.width - 23
                        text: step.modelData
                        elide: Text.ElideRight
                        color: step.now ? Theme.text : Theme.muted
                        font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: step.now ? Font.DemiBold : Font.Normal
                    }
                }
            }
        }
        color: Theme.glassStrong

        Row {
            id: row
            x: plan.visible ? 10 : (parent.width - width) / 2
            anchors.bottom: parent.bottom
            anchors.bottomMargin: (44 - height) / 2 + (plan.visible ? 3 : 0)
            spacing: 10

            // pulsing mic while listening, spinning ring while working
            Item {
                width: 26; height: 26
                anchors.verticalCenter: parent.verticalCenter
                Rectangle {
                    anchors.centerIn: parent
                    width: 26; height: 26; radius: 13
                    color: osd.state === "listening" ? Theme.alpha(Theme.red, 0.22) : Theme.alpha(Theme.accent, 0.18)
                    SequentialAnimation on scale {
                        running: osd.state === "listening"; loops: Animation.Infinite
                        NumberAnimation { from: 0.85; to: 1.15; duration: 650; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 1.15; to: 0.85; duration: 650; easing.type: Easing.InOutSine }
                    }
                }
                Icon {
                    anchors.centerIn: parent
                    name: osd.state === "listening" ? "mic" : osd.mode === "command" ? "terminal" : osd.mode === "control" ? "sparkle" : "keyboard"
                    size: 14
                    color: osd.state === "listening" ? Theme.red : Theme.accent
                }
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 1
                Text {
                    text: osd.mode === "control"
                          ? (osd.state === "listening" ? (osd.steps.length ? "What should change?" : "What can I do?") : osd.state === "speaking" ? "Answering…" : osd.task.said ? "“" + osd.task.said + "”" : "On it…")
                          : osd.state === "listening"
                          ? (osd.mode === "command" ? "Listening for a command…" : "Listening…")
                          : (osd.mode === "command" ? "Writing the command…" : "Typing…")
                    width: Math.min(implicitWidth, 300); elide: Text.ElideRight
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
                }
                Text {
                    visible: osd.state === "listening" || osd.steps.length > 0
                    text: osd.steps.length ? (osd.state === "listening" ? "“Use Wikipedia instead” · or “stop”" : "Super+T to change it · Super+X to stop")
                          : osd.mode === "control" ? "Just talk · it stops when you do" : osd.mode === "command" ? "Super+Shift+H when done · it's typed, not run" : "Super+H when done · say “new line”, “press enter”"
                    color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                }
            }
        }
    }
}
