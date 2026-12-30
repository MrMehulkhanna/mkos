import QtQuick
import Quickshell
import "root:/Config"
import "root:/Services"
import "root:/components"

// System update — the same work mkos-update always did, with somewhere to
// watch it happen. Progress is the current section heading rather than a
// guessed percentage, because the script knows what it is doing and a fake
// bar would only be a lie that moves.
OverlayWindow {
    id: win
    name: "update"
    // after an update it comes up by itself: it must not take the keyboard from what you are writing
    grabKeyboard: !News.done
    readonly property bool news: (Updates.running || News.showing) && News.slides.length > 0 && !Updates.failed
    property bool details: false        // the steps instead of the slides
    onOpened: {
        details = false
        Updates.checkRestart()
        Updates.checkForUpdates()
    }

    component Btn: IconButton { implicitHeight: 30; padding: 10 }

    Glass {
        anchors.centerIn: parent
        width: win.news ? 760 : 680
        height: Math.min(parent.height - 80, panel.implicitHeight + 52)
        radius: Theme.radiusXl
        color: Theme.glassStrong
        elevation: 3

        Column {
            id: panel
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 26 }
            spacing: Theme.spaceMd

            // ── header ─────────────────────────────────────────────────
            Item {
                width: parent.width; height: 36
                Column {
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Text {
                        text: News.done ? "MKOS is updated" : win.news && !Updates.running ? "What's new" : Updates.running ? "Updating MKOS" : "Update"
                        color: Theme.text
                        font.family: Theme.font; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold
                    }
                    Text {
                        text: News.done ? "This is new. You find it again in Settings, General."
                            : win.news && !Updates.running ? "What the last updates brought"
                            : Updates.running ? Updates.phase
                            : Updates.failed ? "Something went wrong. The steps below say what"
                            : Updates.finished ? "Everything is up to date"
                            : !Updates.upToDate ? "A new version is ready. It takes a few minutes, and you can keep working"
                            : "The desktop, its tools and the system, in one go."
                        color: Updates.failed ? Theme.red : (Updates.running ? Theme.accent : Theme.muted)
                        font.family: Theme.font; font.pixelSize: Theme.fontSm
                        elide: Text.ElideRight
                        width: 480
                    }
                }
                // a spinner, not a progress bar: honest about not knowing
                Rectangle {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    visible: Updates.running
                    width: 18; height: 18; radius: 9
                    color: "transparent"
                    border.width: 2; border.color: Theme.alpha(Theme.accent, 0.25)
                    Rectangle {
                        width: 18; height: 18; radius: 9
                        color: "transparent"
                        border.width: 2; border.color: "transparent"
                        Rectangle { width: 4; height: 4; radius: 2; color: Theme.accent; x: 7; y: -1 }
                        RotationAnimation on rotation {
                            running: Updates.running; loops: Animation.Infinite
                            from: 0; to: 360; duration: 1100
                        }
                    }
                }
            }

            NewsDeck { width: parent.width; visible: win.news && !win.details; playing: win.open }

            // ── commit & repository status ─────────────────────────────
            Rectangle {
                visible: !win.news
                width: parent.width
                implicitHeight: repoCol.implicitHeight + 16
                radius: Theme.radiusMd
                color: Theme.alpha(Theme.bg, 0.5)
                border.width: 1; border.color: Theme.border

                Column {
                    id: repoCol
                    anchors.fill: parent; anchors.margins: 10
                    spacing: 6

                    Item {
                        width: parent.width
                        height: 20
                        Row {
                            anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                            spacing: Theme.spaceSm
                            Text {
                                text: "MKOS"
                                color: Theme.text
                                font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
                            }
                            Text {
                                text: Updates.currentCommit ? ("version " + Updates.currentCommit) : ""
                                color: Theme.muted
                                font.family: Theme.fontMono; font.pixelSize: Theme.fontXs
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        Text {
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            text: Updates.checking ? "Looking for updates…"
                                : Updates.live ? "Running from the install stick. Install MKOS to get updates"
                                : Updates.offline ? "No connection, so I could not look"
                                : !Updates.looked ? "I could not look. \"Update system\" works anyway"
                                : (Updates.upToDate ? "Up to date" : !Updates.incomingCommits.length ? "A new version is ready" : (Updates.incomingCommits.length + (Updates.incomingCommits.length === 1 ? " change is ready" : " changes are ready")))
                            color: Updates.offline || Updates.live || !Updates.looked ? Theme.yellow : Updates.upToDate ? Theme.green : Theme.accent
                            font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                        }
                    }

                    Repeater {
                        model: Updates.incomingCommits.slice(0, 3)
                        delegate: Row {
                            spacing: 8
                            width: parent.width
                            Text { text: "•"; color: Theme.accent; font.pixelSize: Theme.fontXs }
                            Text {
                                text: modelData
                                color: Theme.text2
                                font.family: Theme.font; font.pixelSize: Theme.fontXs
                                elide: Text.ElideRight
                                width: parent.width - 24
                            }
                        }
                    }
                }
            }

            // ── restart banner ─────────────────────────────────────────
            // Only here when it is true, and it says what needs it. A
            // reboot nag with no reason gets dismissed on reflex.
            Rectangle {
                width: parent.width
                height: visible ? banner.implicitHeight + 22 : 0
                visible: Updates.restartNeeded && !Updates.running        // never an invitation to restart halfway
                radius: Theme.radiusLg
                color: Theme.alpha(Theme.yellow, 0.12)
                border.width: 1; border.color: Theme.alpha(Theme.yellow, 0.4)
                Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }

                Row {
                    id: banner
                    anchors.fill: parent; anchors.margins: 11
                    spacing: Theme.spaceMd
                    Icon { name: "refresh"; size: 16; color: Theme.yellow; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        width: parent.width - 220
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        Text {
                            text: "Restart to finish"
                            color: Theme.yellow
                            font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold
                        }
                        Text {
                            text: "Updated and still running the old version: " + Updates.restartReason
                            color: Theme.text2
                            font.family: Theme.font; font.pixelSize: Theme.fontXs
                            wrapMode: Text.WordWrap; width: parent.width
                        }
                    }
                    Row {
                        spacing: Theme.spaceSm
                        anchors.verticalCenter: parent.verticalCenter
                        Btn { icon: "refresh"; label: "Restart now"; onClicked: Updates.restartNow() }
                        Btn { icon: "x"; label: "Later"; onClicked: Updates.dismissRestart() }
                    }
                }
            }

            // ── log ────────────────────────────────────────────────────
            Rectangle {
                width: parent.width
                height: 230
                visible: !win.news || win.details
                radius: Theme.radiusLg
                color: Theme.alpha(Theme.bg, 0.65)
                border.width: 1; border.color: Theme.border
                clip: true

                ListView {
                    id: logView
                    anchors.fill: parent; anchors.margins: 10
                    model: Updates.lines
                    spacing: 1
                    // follow the tail while it runs, but stop fighting the
                    // user the moment they scroll back to read something
                    property bool pinned: true
                    onMovementStarted: pinned = false
                    onCountChanged: if (pinned) positionViewAtEnd()
                    delegate: Text {
                        required property string modelData
                        width: logView.width
                        text: modelData
                        color: modelData.indexOf("==>") >= 0 ? Theme.accent
                             : (modelData.toLowerCase().indexOf("error") >= 0 ? Theme.red : Theme.text2)
                        font.family: Theme.fontMono; font.pixelSize: Theme.fontXs
                        wrapMode: Text.WrapAnywhere
                    }
                }
                Text {
                    anchors.centerIn: parent
                    visible: Updates.lines.length === 0
                    text: Updates.running ? "Starting…" : "Each step of an update appears here"
                    color: Theme.muted
                    font.family: Theme.font; font.pixelSize: Theme.fontSm
                }
                // let the user get back to following the tail
                Btn {
                    anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 8
                    visible: !logView.pinned && Updates.running
                    icon: "chevron-down"; label: "Follow"
                    onClicked: { logView.pinned = true; logView.positionViewAtEnd() }
                }
            }

            // ── actions ────────────────────────────────────────────────
            Item {
                width: parent.width; height: 32
                Row {
                    anchors.left: parent.left
                    spacing: Theme.spaceSm
                    Btn {
                        visible: win.news && !Updates.running
                        icon: "check"; label: "Done"; active: true
                        onClicked: Shell.closeAll()
                    }
                    Btn {
                        visible: Updates.running && win.news
                        icon: win.details ? "sparkle" : "terminal"; label: win.details ? "What's new" : "Show the steps"
                        onClicked: win.details = !win.details
                    }
                    Btn {
                        visible: !win.news && !Updates.running && News.slides.length > 0
                        icon: "sparkle"; label: "What's new"
                        onClicked: News.showing = true
                    }
                    Btn {
                        visible: !win.news
                        icon: "refresh"
                        label: Updates.running ? "Updating…" : (!Updates.upToDate ? "Update now" : "Update system")
                        enabled: !Updates.running
                        active: !Updates.upToDate && !Updates.running
                        onClicked: Updates.start()
                    }
                    Btn {
                        visible: !win.news
                        icon: "refresh"
                        label: Updates.checking ? "Checking…" : "Check again"
                        enabled: !Updates.running && !Updates.checking
                        onClicked: Updates.checkForUpdates()
                    }
                }
                Text {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: Updates.running ? "You can close this and keep working" : "No password needed, and never a forced restart"
                    visible: Updates.running
                    color: Theme.muted
                    font.family: Theme.font; font.pixelSize: Theme.fontXs
                }
            }
        }
    }
}
