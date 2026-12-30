import QtQuick
import Quickshell
import Quickshell.Widgets
import "root:/Config"
import "root:/Services"
import "root:/components"

// The App Store: thousands of apps from Flathub, one click each, no password.
// What it says about an app is the catalogue's text, so it is always shown as plain text.
OverlayWindow {
    id: win
    name: "store"
    property string confirm: ""          // the app that is about to be removed
    property bool withData: false
    onOpened: {
        confirm = ""
        Store.refresh(false)
        if (Store.list.length === 0 && Store.view !== "installed") Store.show("home")
        find.forceActiveFocus()
    }
    Connections { target: Store; function onPageChanged() { win.confirm = ""; win.withData = false } }

    component Btn: IconButton { weight: Font.Medium; iconSize: 14; implicitHeight: 30; padding: 13; radius: 9; restColor: Theme.alpha(Theme.text, 0.07); border.width: active ? 0 : 1; border.color: Theme.border }
    component Words: Text { textFormat: Text.PlainText; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; elide: Text.ElideRight }
    component Picture: Item {
        id: pic
        property string source: ""
        property string name: ""
        property int side: 46
        width: side; height: side
        Rectangle {
            anchors.fill: parent; radius: side * 0.24; visible: img.status !== Image.Ready
            color: Theme.alpha(Theme.accent, 0.14)
            Words { anchors.centerIn: parent; text: pic.name.charAt(0).toUpperCase(); color: Theme.accent; font.pixelSize: pic.side * 0.44; font.weight: Font.DemiBold }
        }
        Image { id: img; anchors.fill: parent; source: pic.source; sourceSize: Qt.size(128, 128); asynchronous: true; smooth: true; mipmap: true; fillMode: Image.PreserveAspectFit }
    }
    component Bar: Rectangle {
        property real value: 0
        height: 4; radius: 2; color: Theme.alpha(Theme.text, 0.1)
        Rectangle { height: parent.height; radius: 2; color: Theme.accent; width: Math.max(height, parent.width * Math.max(0, Math.min(1, parent.value))); Behavior on width { NumberAnimation { duration: Theme.slow } } }
    }

    Glass {
        id: card
        anchors.centerIn: parent
        width: Math.min(parent.width - 60, 1000)
        height: Math.min(parent.height - 90, 660)
        radius: Theme.radiusXl
        color: Theme.glassStrong
        elevation: 3
        MouseArea { anchors.fill: parent }            // a click beside a button does not close the store

        // ── left: search, categories, what is installed ────────────────
        Item {
            id: side
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            width: 204
            Rectangle {
                id: findBox
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                height: 34; radius: 10
                color: Theme.alpha(Theme.text, 0.055); border.width: 1; border.color: find.activeFocus ? Theme.alpha(Theme.accent, 0.5) : Theme.border
                Icon { id: glassIcon; name: "search"; size: 14; color: Theme.text2; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter } }
                TextInput {
                    id: find
                    anchors { left: glassIcon.right; leftMargin: 8; right: parent.right; rightMargin: 10; top: parent.top; bottom: parent.bottom }
                    verticalAlignment: TextInput.AlignVCenter; clip: true; selectByMouse: true; maximumLength: 100
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; selectionColor: Theme.alpha(Theme.accent, 0.4)
                    onTextEdited: typed.restart()
                    onAccepted: { typed.stop(); go() }
                    function go() { if (text.trim()) Store.show("search", text.trim()); else if (Store.view === "search") Store.show("home") }
                    Keys.onEscapePressed: { if (Store.page) Store.page = null; else if (text) { text = ""; go() } else Shell.closeAll() }
                    Timer { id: typed; interval: 550; onTriggered: find.go() }
                    Words { anchors.fill: parent; verticalAlignment: Text.AlignVCenter; visible: !find.text; text: "Search apps"; color: Theme.text2 }
                }
            }
            component Nav: Rectangle {
                id: nav
                property string icon
                property string label
                property string view
                property int badge: 0
                readonly property bool here: Store.view === view
                width: side.width - 20; height: 31; radius: 9
                color: here ? Theme.alpha(Theme.accent, 0.16) : navMa.containsMouse ? Theme.hover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.fast } }
                Icon { id: navIcon; name: nav.icon; size: 14; color: nav.here ? Theme.accent : Theme.text2; anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter } }
                Words { text: nav.label; font.weight: nav.here ? Font.DemiBold : Font.Normal; anchors { left: navIcon.right; leftMargin: 10; verticalCenter: parent.verticalCenter } }
                Rectangle {
                    visible: nav.badge > 0; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    width: Math.max(18, n.implicitWidth + 10); height: 18; radius: 9; color: Theme.accent
                    Words { id: n; anchors.centerIn: parent; text: nav.badge; color: Theme.onAccent; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
                }
                MouseArea { id: navMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { find.text = ""; Store.show(nav.view) } }
            }
            Flickable {
                anchors { left: parent.left; right: parent.right; top: findBox.bottom; topMargin: 12; bottom: own.top; bottomMargin: 8; leftMargin: 10 }
                contentHeight: navs.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                Column { id: navs; spacing: 2; Repeater { model: Store.categories; Nav { required property var modelData; icon: modelData.icon; label: modelData.name; view: modelData.id } } }
            }
            Column {
                id: own
                anchors { left: parent.left; leftMargin: 10; bottom: parent.bottom; bottomMargin: 12 }
                spacing: 8
                Nav { icon: "download"; label: "Installed"; view: "installed"; badge: Store.updates }
                Words { x: 11; width: side.width - 40; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.15; color: Theme.muted; font.pixelSize: Theme.fontXs; text: "Apps come from Flathub, and so do the answers to your searches." }
            }
        }
        Rectangle { anchors { left: side.right; top: parent.top; bottom: parent.bottom } width: 1; color: Theme.border }

        // ── right: a list, or one app ──────────────────────────────────
        Item {
            id: main
            anchors { left: side.right; leftMargin: 1; right: parent.right; top: parent.top; bottom: strip.top }

            Item {
                id: head
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22; topMargin: 18 }
                height: 32
                Btn { id: back; visible: !!Store.page; icon: "arrow-left"; label: "Back"; anchors.verticalCenter: parent.verticalCenter; onClicked: Store.page = null }
                Words {
                    visible: !Store.page; anchors { left: parent.left; right: acts.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    text: Store.title; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold; font.letterSpacing: -0.3
                }
                Row {
                    id: acts
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    spacing: 8
                    Words { visible: Store.looking && Store.view === "installed" && !Store.page; text: "Looking for updates…"; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                    Btn {
                        visible: Store.view === "installed" && !Store.page && (Store.updates > 0 || Store.oldParts > 0) && !Store.busy
                        active: true; icon: "refresh"; label: Store.updates > 0 ? "Update all (" + Store.updates + ")" : "Update shared parts"; onClicked: Store.updateAll()
                    }
                    Btn { icon: "x"; label: ""; padding: 8; onClicked: Shell.closeAll() }
                }
            }

            // the list
            GridView {
                id: grid
                visible: !Store.page
                anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; leftMargin: 16; rightMargin: 12; topMargin: 12 }
                clip: true; boundsBehavior: Flickable.StopAtBounds
                readonly property int cols: Store.view === "installed" ? 1 : width > 700 ? 3 : 2
                cellWidth: Math.floor(width / cols); cellHeight: Store.view === "installed" ? 70 : 88
                model: Store.view === "installed" ? Store.mine : Store.list
                bottomMargin: 14
                delegate: Item {
                    id: cell
                    required property var modelData
                    readonly property bool mine: Store.has(modelData.id)
                    readonly property bool working: Store.busy && Store.job.id === modelData.id
                    width: grid.cellWidth; height: grid.cellHeight
                    Rectangle {
                        anchors { fill: parent; margins: 5 }
                        radius: 14; color: cellMa.containsMouse ? Theme.alpha(Theme.text, 0.075) : Theme.alpha(Theme.text, 0.035); border.width: 1; border.color: Theme.border
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        MouseArea { id: cellMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Store.look(cell.modelData) }
                        Picture { id: pic; anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter } side: Store.view === "installed" ? 36 : 44; source: cell.modelData.icon || ""; name: cell.modelData.name }
                        Column {
                            anchors { left: pic.right; leftMargin: 13; right: right.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                            spacing: 3
                            Words { width: parent.width; text: cell.modelData.name; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                            Words {
                                width: parent.width; color: Theme.text2; font.pixelSize: Theme.fontXs; wrapMode: Text.WordWrap; maximumLineCount: Store.view === "installed" ? 1 : 2; lineHeight: 1.1
                                text: Store.view === "installed" ? [cell.modelData.version, Store.size(cell.modelData.size), cell.modelData.summary].filter(x => x).join("  ·  ") : cell.modelData.summary
                            }
                        }
                        Item {
                            id: right
                            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            width: Store.view === "installed" ? openBtn.width : state.visible ? 16 : 0; height: 30
                            Icon { id: state; visible: Store.view !== "installed" && (cell.mine || !!cell.modelData.native); anchors.centerIn: parent; name: "check"; size: 14; color: Theme.green }
                            Btn { id: openBtn; visible: Store.view === "installed"; icon: ""; anchors.right: parent.right; label: cell.modelData.update ? "Update ready" : "Open"; onClicked: cell.modelData.update ? Store.look(cell.modelData) : Store.launch(cell.modelData.id) }
                        }
                    }
                }
            }
            // nothing to list, and why
            Column {
                visible: !Store.page && grid.count === 0
                anchors.centerIn: parent; spacing: 12; width: 380
                Icon { id: sign; anchors.horizontalCenter: parent.horizontalCenter; name: Store.listing ? "refresh" : Store.listError ? "wifi-off" : "grid"; size: 26; color: Theme.muted
                    RotationAnimation on rotation { running: Store.listing && win.open; loops: Animation.Infinite; from: 0; to: 360; duration: 1200; onStopped: sign.rotation = 0 } }
                Words {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: Theme.text2; font.pixelSize: Theme.fontMd
                    text: Store.listing ? "Opening the store…" : Store.view === "installed" ? (Store.error || "Nothing from the store yet. What you get here shows up in this list and in the launcher.") : Store.listError || "No app by that name. Try another word."
                }
                Btn { visible: !Store.listing && Store.listError !== ""; anchors.horizontalCenter: parent.horizontalCenter; icon: "refresh"; label: "Try again"; onClicked: Store.show(Store.view, Store.words) }
            }

            // one app
            Flickable {
                id: detail
                visible: !!Store.page
                anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 14; leftMargin: 24; rightMargin: 24 }
                contentHeight: app.implicitHeight + 24; clip: true; boundsBehavior: Flickable.StopAtBounds
                readonly property var a: Store.page || ({ id: "", name: "" })
                readonly property bool mine: Store.has(a.id)
                readonly property var here: Store.mine.find(x => x.id === a.id) || ({})
                readonly property bool working: Store.busy && (Store.job.id === a.id)
                onAChanged: if (a.id !== shown) { shown = a.id; contentY = 0 }
                property string shown: ""
                Column {
                    id: app
                    width: parent.width; spacing: 18
                    Item {
                        width: parent.width; height: 76
                        Picture { id: big; side: 72; source: detail.a.icon || ""; name: detail.a.name; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors { left: big.right; leftMargin: 18; right: buttons.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                            spacing: 4
                            Words { width: parent.width; text: detail.a.name; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold; font.letterSpacing: -0.3 }
                            Words { width: parent.width; text: detail.a.summary || ""; color: Theme.text2; font.pixelSize: Theme.fontMd }
                            Row {
                                spacing: 6
                                Icon { visible: detail.a.verified === true; name: "check"; size: 12; color: Theme.green; anchors.verticalCenter: parent.verticalCenter }
                                Words { color: Theme.muted; font.pixelSize: Theme.fontXs
                                    text: [detail.a.maker, detail.a.verified === true ? "confirmed by its maker" : detail.a.verified === false && detail.a.may ? "not confirmed by its maker" : "", detail.a.version, detail.a.license].filter(x => x).join("  ·  ") }
                            }
                        }
                        Row {
                            id: buttons
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            spacing: 8
                            Btn { visible: detail.mine && !detail.working && win.confirm !== detail.a.id; icon: "trash"; label: "Remove"; enabled: !Store.busy; opacity: enabled ? 1 : 0.5; onClicked: win.confirm = detail.a.id }
                            Btn { visible: detail.here.update === true && !detail.working; icon: "refresh"; label: "Update"; enabled: !Store.busy; opacity: enabled ? 1 : 0.5; onClicked: Store.updateAll() }
                            Btn { visible: !detail.mine && !!detail.a.native && !detail.working; active: true; icon: "arrow-right"; label: "Open"; onClicked: Store.launch(detail.a.native) }
                            Btn { visible: detail.mine && !detail.working; active: true; icon: "arrow-right"; label: "Open"; onClicked: Store.launch(detail.a.id) }
                            Btn {
                                readonly property bool can: !Store.busy && !Store.live && !!Store.plan && Store.plan.fits === true
                                visible: !detail.mine && !detail.a.native && !detail.working
                                active: can; enabled: can; opacity: can ? 1 : 0.55
                                icon: "download"; label: Store.plan && Store.plan.download ? "Get  ·  " + Store.size(Store.plan.download) : "Get"
                                onClicked: Store.install(detail.a.id)
                            }
                            Btn { visible: detail.working && Store.job.what === "install"; icon: "stop"; label: "Stop"; onClicked: Store.cancel() }
                        }
                    }

                    // one line that says what is going on
                    Column {
                        width: parent.width; spacing: 8; visible: detail.working
                        Bar { width: parent.width; value: (Store.job.percent || 0) / 100 }
                        Words { color: Theme.text2; text: (Store.job.text || "") + (Store.job.percent ? "  ·  " + Store.job.percent + " %" : "") + "   You can close this window, it goes on." }
                    }
                    Rectangle {
                        width: parent.width; radius: 12; visible: win.confirm === detail.a.id && detail.mine && !detail.working
                        height: 52; color: Theme.alpha(Theme.red, 0.09); border.width: 1; border.color: Theme.alpha(Theme.red, 0.3)
                        Words { anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter } text: "Remove " + detail.a.name + "?" }
                        Row {
                            anchors { right: parent.right; rightMargin: 11; verticalCenter: parent.verticalCenter } spacing: 8
                            Words { visible: detail.here.data === true; text: "Its settings and data too"; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Toggle { visible: detail.here.data === true; anchors.verticalCenter: parent.verticalCenter; checked: win.withData; onToggled: v => win.withData = v }
                            Btn { icon: "x"; label: "Keep it"; onClicked: { win.confirm = ""; win.withData = false } }
                            Btn { icon: "trash"; label: win.withData ? "Remove with its data" : "Remove"; restColor: Theme.alpha(Theme.red, 0.25); onClicked: { const d = win.withData; win.confirm = ""; win.withData = false; Store.remove(detail.a.id, d) } }
                        }
                    }
                    Words {
                        width: parent.width; wrapMode: Text.WordWrap; visible: text !== ""; lineHeight: 1.15
                        readonly property bool bad: Store.pageError !== "" || Store.error !== "" || (Store.job.state === "failed" && Store.job.id === detail.a.id) || (!!Store.plan && (!!Store.plan.error || Store.plan.fits === false))
                        color: bad && !detail.mine ? Theme.yellow : Theme.text2
                        text: Store.pageError ? Store.pageError
                            : Store.error ? Store.error
                            : detail.working ? ""
                            : Store.job.state === "failed" && Store.job.id === detail.a.id ? Store.job.error
                            : detail.mine ? ""
                            : detail.a.native ? "It is already on your PC."
                            : Store.live ? "On the live USB there is no room for apps. Install MKOS first, then get them here."
                            : Store.busy ? "One at a time: " + (Store.job.name || "another app") + " comes first."
                            : !Store.plan ? "Working out the size…"
                            : Store.plan.error ? Store.plan.error
                            : !Store.plan.fits ? "It needs " + Store.size(Store.plan.size) + " on the disk, and " + Store.size(Store.plan.free) + " is free. Free some space first."
                            : Store.plan.download > 3 * Store.plan.own && Store.plan.download > 2e8 ? "The app itself is " + Store.size(Store.plan.own) + ". The rest are shared parts: they come once, and other apps use them too." : ""
                    }

                    ListView {
                        width: parent.width; height: visible ? 236 : 0; visible: count > 0
                        orientation: ListView.Horizontal; spacing: 12; clip: true; boundsBehavior: Flickable.StopAtBounds
                        model: detail.a.shots || []
                        delegate: ClippingRectangle {
                            required property var modelData
                            height: 236; width: Math.max(130, Math.min(460, 236 * modelData.ratio)); radius: 12; color: Theme.alpha(Theme.text, 0.05)
                            Image { anchors.fill: parent; source: modelData.src; asynchronous: true; smooth: true; mipmap: true; fillMode: Image.PreserveAspectFit; opacity: status === Image.Ready ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.normal } } }
                        }
                    }

                    Flow {
                        width: parent.width; spacing: 8; visible: !!detail.a.may
                        Repeater {
                            model: detail.a.may || []
                            Rectangle {
                                required property var modelData
                                readonly property bool wide: modelData[1] === "Can open all your files"
                                width: mayRow.implicitWidth + 22; height: 28; radius: 14
                                color: wide ? Theme.alpha(Theme.yellow, 0.1) : Theme.alpha(Theme.text, 0.05); border.width: 1; border.color: wide ? Theme.alpha(Theme.yellow, 0.35) : Theme.border
                                Row { id: mayRow; anchors.centerIn: parent; spacing: 7
                                    Icon { name: modelData[0]; size: 13; color: wide ? Theme.yellow : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                                    Words { text: modelData[1]; color: Theme.text2; font.pixelSize: Theme.fontXs; anchors.verticalCenter: parent.verticalCenter } }
                            }
                        }
                    }
                    Words { width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: detail.a.text || ""; color: Theme.text2; font.pixelSize: Theme.fontMd; lineHeight: 1.25 }
                }
            }
        }

        // ── the work, wherever you are in the store ────────────────────
        Rectangle {
            id: strip
            readonly property bool on: Store.busy && !(Store.page && Store.page.id === Store.job.id) || (Store.job.state === "failed" && !Store.page && !!Store.job.error)
            anchors { left: side.right; leftMargin: 1; right: parent.right; bottom: parent.bottom; rightMargin: 1; bottomMargin: 1 }
            height: on ? 46 : 0; visible: height > 0; clip: true; color: Theme.alpha(Theme.text, 0.035)
            bottomRightRadius: Theme.radiusXl
            Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
            Rectangle { width: parent.width; height: 1; color: Theme.border }
            Words {
                id: stripText
                anchors { left: parent.left; leftMargin: 22; verticalCenter: parent.verticalCenter } width: Math.min(implicitWidth, parent.width - 260)
                color: Store.busy ? Theme.text : Theme.yellow
                text: !Store.busy ? (Store.job.name ? Store.job.name + ": " : "") + (Store.job.error || "")
                    : (Store.job.name || "Your apps") + "  ·  " + (Store.job.text || "") + (Store.job.percent ? "  " + Store.job.percent + " %" : "")
            }
            Bar { visible: Store.busy; anchors { left: stripText.right; leftMargin: 18; right: stripBtn.left; rightMargin: 18; verticalCenter: parent.verticalCenter } value: (Store.job.percent || 0) / 100 }
            Btn { id: stripBtn; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } icon: Store.busy ? "stop" : "x"; label: Store.busy ? "Stop" : "Close"
                visible: !Store.busy || Store.job.what !== "remove"; onClicked: Store.busy ? Store.cancel() : Store.job = ({}) }
        }
    }
}
