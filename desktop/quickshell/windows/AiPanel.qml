import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"
import "root:/Services"
import "root:/components"

// AI drawer: chat + PC control through the same backend as the CLI and
// browser. Model selection here changes it everywhere.
OverlayWindow {
    id: win
    name: "ai"
    scrim: false
    readonly property bool stays: Aios.budgetMode === "ZERO_COST" || Aios.budgetMode === "LOCAL_ONLY"
    onOpened: { Aios.refreshWanted++; Aios.refresh(); input.forceActiveFocus() }
    onOpenChanged: if (!open) { Aios.refreshWanted = Math.max(0, Aios.refreshWanted - 1); picker.shown = false }

    Glass {
        id: card
        anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
        anchors.topMargin: Theme.barHeight + Theme.barMargin + 8
        anchors.bottomMargin: Theme.dockIcon + 16 + Theme.dockMargin + 12
        anchors.rightMargin: win.open ? Theme.barMargin : -(width + 24)
        Behavior on anchors.rightMargin { NumberAnimation { duration: Theme.slow; easing.type: Theme.easeMove } }
        width: 440
        radius: Theme.radiusXl
        color: Theme.glassStrong
        MouseArea { anchors.fill: parent; onClicked: picker.shown = false }

        // staged attachments (paths): images go to a vision model, other
        // files are read into the prompt by mkos-chat-image text
        property var attachments: []
        readonly property var stagedImages: attachments.filter(p => isImage(p) || Aios.isVideo(p))      // what a model looks at
        readonly property var stagedFiles: attachments.filter(p => !isImage(p) && !Aios.isVideo(p))
        property bool reading: false
        function isImage(p) { return /\.(png|jpe?g|webp|gif|bmp)$/i.test(p) }
        function baseName(p) { return p.replace(/.*\//, "") }
        function addPaths(out) {
            const add = out.split("\n").map(l => l.trim().replace(/^file:\/\//, "")).filter(l => l && attachments.indexOf(l) === -1)
            if (add.length) attachments = attachments.concat(add)
        }

        // The panel covers the screen and holds the keyboard, so the file
        // dialog and the screen selection would open underneath it: step
        // aside while they run, come back with the result.
        property var helperCmd: []
        function runHelper(cmd) {
            if (helper.running) return
            helperCmd = cmd
            Shell.closeAll()
            helperDelay.restart()
        }
        Timer {    // let the panel slide away first, so a screenshot doesn't catch it
            id: helperDelay; interval: Theme.slow + 80
            onTriggered: { helper.command = card.helperCmd; helper.running = true }
        }
        Process {
            id: helper
            stdout: StdioCollector { onStreamFinished: card.addPaths(this.text) }
            onExited: Shell.open("ai")
        }
        // Ctrl+V: an image or files copied in a file manager become
        // attachments; anything else is pasted as text
        Process {
            id: pasteProc
            command: ["mkos-chat-image", "paste"]
            stdout: StdioCollector { id: pasteOut }
            onExited: code => { if (code === 0) card.addPaths(pasteOut.text); else input.paste() }
        }
        // documents → text for the model, then send
        property string pendingText: ""
        Process {
            id: readProc
            stdout: StdioCollector {
                onStreamFinished: {
                    Aios.send(card.pendingText, card.stagedImages, card.stagedFiles, this.text)
                    card.attachments = []
                    card.reading = false
                }
            }
        }

        DropArea {
            anchors.fill: parent
            onEntered: drag => { if (drag.hasUrls) drag.acceptProposedAction() }
            onDropped: drop => {
                if (drop.hasUrls)
                    card.addPaths(Array.from(drop.urls).map(u => decodeURIComponent(u.toString())).join("\n"))
            }
        }

        // ── header ──
        Item {
            id: header
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: 14 }
            height: 40
            Row {
                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                spacing: 10
                Rectangle {
                    width: 32; height: 32; radius: 16; color: Theme.alpha(Theme.accent, 0.15)
                    anchors.verticalCenter: parent.verticalCenter
                    Icon { anchors.centerIn: parent; name: "sparkle"; size: 17; color: Theme.accent }
                    Rectangle {
                        width: 9; height: 9; radius: 4.5; color: Aios.online ? Theme.green : Theme.red
                        anchors { right: parent.right; bottom: parent.bottom }
                        border.width: 2; border.color: Theme.surface
                    }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Text { text: "Assistant"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.Bold }
                    Text {
                        text: !Aios.online ? (Modes.aiOn ? "Starting…" : Modes.game ? "Off while Game mode is on" : "Off") : Aios.streaming ? "Thinking…" : Aios.loadedModel ? "Ready" : "Ready"
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                    }
                }
            }
            Row {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 4
                // model selector
                Rectangle {
                    id: modelBtn
                    height: 30; width: mrow.width + 20; radius: 15
                    color: picker.shown ? Theme.alpha(Theme.accent, 0.2) : mbMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.06)
                    border.width: 1; border.color: Theme.border
                    anchors.verticalCenter: parent.verticalCenter
                    Row {
                        id: mrow; anchors.centerIn: parent; spacing: 6
                        Icon { name: Aios.making === "picture" ? "image" : Aios.making === "video" ? "camera" : Aios.autoRouting ? "layers" : Aios.selectedInfo && Aios.selectedInfo.paid ? "cloud" : "chip"; size: 13; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                        Text { text: (Aios.selectedLabel || "model").replace(/ (Uncensored|Abliterated)$/, ""); width: Math.min(implicitWidth, 128); elide: Text.ElideRight; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                        Icon { name: "chevron-down"; size: 12; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                    }
                    MouseArea { id: mbMa; anchors.fill: parent; hoverEnabled: true; onClicked: picker.shown = !picker.shown }
                }
                // Forget stored conversations — destructive, so it needs a second
                // click within 3 s (the button turns red and says so).
                IconButton {
                    id: forgetBtn
                    property bool armed: false
                    icon: "trash"; iconSize: 14
                    iconColor: armed ? Theme.red : Theme.text2
                    label: armed ? "Forget all chats?" : ""
                    anchors.verticalCenter: parent.verticalCenter
                    onClicked: {
                        if (!armed) { armed = true; disarm.restart(); return }
                        armed = false
                        Aios.forgetConversations()
                    }
                    Timer { id: disarm; interval: 3000; onTriggered: forgetBtn.armed = false }
                }
                // Open the full MKOS web UI served by the AIOS backend
                IconButton { icon: "monitor"; iconSize: 14; anchors.verticalCenter: parent.verticalCenter; onClicked: { Quickshell.execDetached(["xdg-open", Aios.base + "/"]); Shell.closeAll(); } }
                IconButton { icon: "plus"; iconSize: 14; anchors.verticalCenter: parent.verticalCenter; onClicked: { Aios.clearChat(); picker.shown = false } }
                IconButton { icon: "x"; iconSize: 14; onClicked: Shell.closeAll(); anchors.verticalCenter: parent.verticalCenter }
            }
        }

        // ── status chips ──
        Flow {
            id: chips
            anchors { top: header.bottom; left: parent.left; right: parent.right; margins: 14; topMargin: 8 }
            spacing: 6
            component Chip: Rectangle {
                property string icon: ""
                property string text: ""
                property bool on: false
                property bool clickable: false
                signal clicked()
                height: 24; width: cr.width + 16; radius: 12
                color: on ? Theme.alpha(Theme.accent, 0.2) : cma.containsMouse && clickable ? Theme.hover : Theme.alpha(Theme.text, 0.05)
                border.width: 1; border.color: on ? Theme.alpha(Theme.accent, 0.5) : Theme.border
                Row {
                    id: cr; anchors.centerIn: parent; spacing: 5
                    Icon { visible: parent.parent.icon !== ""; name: parent.parent.icon; size: 11; color: parent.parent.on ? Theme.accent : Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: parent.parent.text; color: parent.parent.on ? Theme.text : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; anchors.verticalCenter: parent.verticalCenter }
                }
                MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true; enabled: parent.clickable; onClicked: parent.clicked() }
            }
            Chip { visible: Aios.lastRoute.mode === "CLOUD"; icon: (Aios.lastRoute.mode === "CLOUD") ? "cloud" : "chip"; text: "Answered by " + ((Aios.models.find(m => m.id === Aios.lastRoute.model) || {}).label || Aios.lastRoute.model || "") + (Aios.lastRoute.mode === "CLOUD" ? ", online" : ""); on: Aios.lastRoute.mode === "CLOUD" }
            Chip { visible: !Modes.aiOn; icon: "power"; text: Modes.game ? "Game mode is on · end it" : "AI is off · turn on"; on: true; clickable: true; onClicked: Modes.game ? Modes.toggleGame() : Modes.toggleAi() }
            Chip { visible: Aios.memoryObjects > 0; icon: "brain"; text: Aios.memoryObjects + (Aios.memoryObjects === 1 ? " thing remembered" : " things remembered") }
            Chip { visible: !Aios.netOnline; icon: "wifi-off"; text: "No internet, and none needed" }
            Chip { icon: win.stays ? "lock" : "cloud"; text: win.stays ? "Stays on this PC" : Aios.budgetMode === "FREE_ONLINE" ? "May use free online models" : Aios.budgetMode === "APPROVAL" ? "Asks before going online" : "May use online models"; clickable: true; onClicked: { Shell.settingsSection = "AI"; Shell.open("settings") } }
            Chip { icon: "pulse"; text: "Deep thinking"; on: Aios.thinking; clickable: true; onClicked: Aios.setThinking(!Aios.thinking) }
            Chip { visible: Aios.loadedModel !== ""; icon: "gpu"; text: "Free the graphics card"; clickable: true; onClicked: Aios.unload() }
        }

        // ── messages ──
        ListView {
            id: list
            anchors { top: chips.bottom; left: parent.left; right: parent.right; bottom: stagedTray.visible ? stagedTray.top : (pendingCard.visible ? pendingCard.top : inputBar.top); margins: 14; topMargin: 10; bottomMargin: 10 }
            model: Aios.messages
            spacing: 8
            clip: true
            onCountChanged: positionViewAtEnd()
            Connections { target: Aios; function onStreamingChanged() { list.positionViewAtEnd() } }
            header: Item {
                width: list.width; height: Aios.messages.count ? 0 : hello.height + 40
                visible: Aios.messages.count === 0
                Column {
                    id: hello
                    y: 26; width: parent.width; spacing: 8
                    Text { text: "What can I do for you?"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontTitle; font.weight: Font.Bold; font.letterSpacing: -0.3 }
                    Text {
                        width: parent.width; bottomPadding: 10; wrapMode: Text.Wrap; lineHeight: 1.25
                        text: win.stays ? "It runs on this PC and works offline. Pick an example, or drop in a picture, a video or a document." : "Pick an example, or drop in a picture, a video or a document."
                        color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontMd
                    }
                    Repeater {
                        // a click writes it into the field, so nothing starts by accident
                        model: [
                            { icon: "pulse",  t: "Why is my PC slow right now?",              what: "Checks the PC, then answers" },
                            { icon: "bolt",   t: "! make a folder called Trips on the desktop", what: "Does it, and asks before anything risky" },
                            { icon: "image",  t: "Make a picture of a red fox in the snow",   what: "Drawn on this PC" },
                            { icon: "edit",   t: "Write a short email asking for a day off",  what: "Writes a draft" },
                        ]
                        Rectangle {
                            id: ex
                            required property var modelData
                            width: hello.width; height: 58; radius: 16
                            color: Theme.alpha(Theme.text, exMa.containsMouse ? 0.09 : 0.045)
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                            Rectangle {
                                x: 12; anchors.verticalCenter: parent.verticalCenter
                                width: 34; height: 34; radius: 10; color: Theme.alpha(Theme.accent, 0.14)
                                Icon { anchors.centerIn: parent; name: ex.modelData.icon; size: 17; color: Theme.accent }
                            }
                            Column {
                                anchors { left: parent.left; leftMargin: 59; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                                spacing: 1
                                Text { width: parent.width; elide: Text.ElideRight; text: ex.modelData.t.replace(/^! m/, "M"); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium }
                                Text { width: parent.width; elide: Text.ElideRight; text: ex.modelData.what; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                            }
                            MouseArea { id: exMa; anchors.fill: parent; hoverEnabled: true; onClicked: { input.text = ex.modelData.t; input.cursorPosition = input.length; input.forceActiveFocus() } }
                        }
                    }
                }
            }
            delegate: Item {
                id: msg
                required property var model
                required property int index
                width: list.width
                height: bubble.height + (metaTxt.visible ? metaTxt.height + 3 : 0)
                readonly property bool isUser: model.role === "user"
                readonly property bool isSys: model.role === "sys"
                readonly property var imgs: (model.images || "").split("\n").filter(p => p)
                readonly property var docs: (model.files || "").split("\n").filter(p => p)
                HoverHandler { id: msgHover }
                Rectangle {
                    id: bubble
                    anchors.right: isUser ? parent.right : undefined
                    anchors.left: isUser ? undefined : parent.left
                    width: Math.min(list.width * 0.88, Math.max(body.implicitWidth, attFlow.implicitWidth) + 24)
                    height: bCol.implicitHeight + 18
                    radius: Theme.radiusLg
                    color: isUser ? Theme.alpha(Theme.accent, 0.22) : isSys ? Theme.alpha(Theme.green, 0.08) : Theme.alpha(Theme.text, 0.06)
                    border.width: 1; border.color: isUser ? Theme.alpha(Theme.accent, 0.35) : Theme.border
                    Column {
                        id: bCol
                        anchors { left: parent.left; top: parent.top; margins: 12; topMargin: 9 }
                        spacing: 6
                        Flow {
                            id: attFlow
                            visible: msg.imgs.length + msg.docs.length > 0
                            width: Math.min(list.width * 0.88 - 24, 320)
                            spacing: 6
                            Repeater {
                                model: msg.imgs
                                Rectangle {
                                    required property var modelData
                                    width: Math.min(attFlow.width, 220)
                                    height: 130
                                    radius: Theme.radiusSm
                                    color: Theme.surface2
                                    clip: true
                                    Image {
                                        anchors.fill: parent
                                        source: "file://" + parent.modelData
                                        fillMode: Image.PreserveAspectFit
                                        asynchronous: true
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: Quickshell.execDetached(["xdg-open", parent.modelData])
                                    }
                                }
                            }
                            Repeater {
                                model: msg.docs
                                Rectangle {
                                    required property var modelData
                                    width: Math.min(docRow.implicitWidth + 18, attFlow.width); height: 28
                                    radius: Theme.radiusSm
                                    color: docMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.06)
                                    border.width: 1; border.color: Theme.border
                                    Row {
                                        id: docRow
                                        anchors { left: parent.left; leftMargin: 9; verticalCenter: parent.verticalCenter }
                                        spacing: 5
                                        Icon { name: "paperclip"; size: 12; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                                        Text {
                                            text: card.baseName(parent.parent.modelData); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs
                                            elide: Text.ElideMiddle; width: Math.min(implicitWidth, attFlow.width - 40)
                                            anchors.verticalCenter: parent.verticalCenter
                                        }
                                    }
                                    MouseArea {
                                        id: docMa; anchors.fill: parent; hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: Quickshell.execDetached(["xdg-open", parent.modelData])
                                    }
                                }
                            }
                        }
                        MessageBody {
                            id: body
                            visible: model.text.length > 0 || !attFlow.visible
                            text: model.text.length ? model.text : (model.note || "…")
                            maxWidth: list.width * 0.88 - 24
                            mono: isSys
                            opacity: model.text.length ? 1 : 0.5
                        }
                    }
                }
                // copy the whole message — beside the bubble, on hover
                IconButton {
                    id: copyMsg
                    property bool done: false
                    visible: model.text.length > 0 && (msgHover.hovered || done)
                    anchors { top: bubble.top; topMargin: 2 }
                    anchors.left: isUser ? undefined : bubble.right
                    anchors.right: isUser ? bubble.left : undefined
                    anchors.leftMargin: 4; anchors.rightMargin: 4
                    icon: done ? "check" : "copy"; iconSize: 13; implicitWidth: 26; implicitHeight: 26; radius: 13
                    iconColor: done ? Theme.green : Theme.text2
                    onClicked: {
                        Quickshell.execDetached(["wl-copy", "--", model.text])
                        done = true; copyMsgReset.restart()
                    }
                    Timer { id: copyMsgReset; interval: 1400; onTriggered: copyMsg.done = false }
                }
                Text {
                    id: metaTxt
                    visible: model.meta && model.meta.length > 0
                    anchors { top: bubble.bottom; topMargin: 3 }
                    anchors.right: isUser ? parent.right : undefined
                    anchors.left: isUser ? undefined : parent.left
                    text: model.meta || ""
                    color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                    elide: Text.ElideMiddle; width: Math.min(implicitWidth, list.width * 0.86)
                }
            }
        }

        // ── pending confirmation ──
        Rectangle {
            id: pendingCard
            visible: !!Aios.pending
            anchors { left: parent.left; right: parent.right; bottom: stagedTray.visible ? stagedTray.top : inputBar.top; margins: 14; bottomMargin: 10 }
            height: pcol.implicitHeight + 24
            radius: Theme.radiusLg
            color: Theme.alpha(Theme.yellow, 0.10); border.width: 1; border.color: Theme.alpha(Theme.yellow, 0.45)
            Column {
                id: pcol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 8
                Row {
                    spacing: 8
                    Icon { name: "lock"; size: 14; color: Theme.yellow; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: Aios.pending && Aios.pending.reason && Aios.pending.reason.indexOf("fix") >= 0 ? "Proposed fix — needs your confirmation" : "Needs your confirmation"; color: Theme.yellow; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                }
                Rectangle {
                    width: parent.width; height: cmdTxt.implicitHeight + 16; radius: Theme.radiusSm
                    color: Theme.alpha(Theme.bg, 0.6); border.width: 1; border.color: Theme.border
                    Text {
                        id: cmdTxt
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                        text: Aios.pending ? "$ " + Aios.pending.cmd : ""; color: Theme.text; font.family: Theme.fontMono; font.pixelSize: Theme.fontSm; wrapMode: Text.WrapAnywhere
                    }
                }
                Text { text: Aios.pending ? Aios.pending.reason : ""; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; width: parent.width; wrapMode: Text.WordWrap }
                Row {
                    spacing: 8
                    IconButton { icon: "check"; label: "Run"; active: true; activeColor: Theme.green; iconColor: Theme.bg; implicitHeight: 32; onClicked: Aios.confirmPending() }
                    IconButton { icon: "x"; label: "Cancel"; implicitHeight: 32; onClicked: Aios.cancelPending() }
                }
            }
        }

        // ── staged attachments ──
        Flow {
            id: stagedTray
            visible: card.attachments.length > 0
            anchors { left: parent.left; right: parent.right; bottom: inputBar.top; margins: 14; bottomMargin: 6 }
            spacing: 8
            Repeater {
                model: card.attachments
                Rectangle {
                    id: att
                    required property var modelData
                    required property int index
                    readonly property bool img: card.isImage(modelData)
                    width: img ? 52 : Math.min(fileRow.implicitWidth + 34, stagedTray.width)
                    height: img ? 52 : 30
                    radius: Theme.radiusSm
                    color: Theme.surface2; border.width: 1; border.color: Theme.alpha(Theme.accent, 0.6)
                    clip: true
                    Image {
                        visible: att.img
                        anchors.fill: parent
                        source: att.img ? "file://" + att.modelData : ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                    }
                    Row {
                        id: fileRow
                        visible: !att.img
                        anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                        spacing: 5
                        Icon { name: "paperclip"; size: 12; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            text: card.baseName(att.modelData); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs
                            elide: Text.ElideMiddle; width: Math.min(implicitWidth, stagedTray.width - 60)
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                    Rectangle {
                        anchors { top: att.img ? parent.top : undefined; verticalCenter: att.img ? undefined : parent.verticalCenter; right: parent.right; margins: att.img ? 2 : 6 }
                        width: 16; height: 16; radius: 8
                        color: Qt.rgba(0, 0, 0, 0.75)
                        Text { anchors.centerIn: parent; text: "×"; color: "#fff"; font.pixelSize: 12; font.weight: Font.Bold }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                const arr = [...card.attachments]
                                arr.splice(att.index, 1)
                                card.attachments = arr
                            }
                        }
                    }
                }
            }
        }

        // ── input ── (grows with the text; Enter sends, Shift+Enter breaks the line)
        Rectangle {
            id: inputBar
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 14 }
            height: Math.min(Math.max(46, input.contentHeight + 26), 150)
            Behavior on height { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
            radius: 23
            color: Theme.alpha(Theme.text, 0.06)
            border.width: 1; border.color: input.activeFocus ? Theme.alpha(Theme.accent, 0.6) : Theme.border
            Behavior on border.color { ColorAnimation { duration: Theme.fast } }
            readonly property bool controlMode: input.text.trim().startsWith("!")
            readonly property bool canSend: input.text.trim().length > 0 || card.attachments.length > 0
            Icon {
                id: inIcon
                anchors { left: parent.left; leftMargin: 12; bottom: parent.bottom; bottomMargin: 15 }
                name: inputBar.controlMode ? "terminal" : "sparkle"; size: 15; color: inputBar.controlMode ? Theme.yellow : Theme.accent
            }
            IconButton {
                id: attachBtn
                anchors { left: inIcon.right; leftMargin: 4; bottom: parent.bottom; bottomMargin: 10 }
                icon: "paperclip"; iconSize: 14; implicitWidth: 26; implicitHeight: 26; radius: 13
                onClicked: card.runHelper(["mkos-chat-image", "pick"])
            }
            IconButton {
                id: shotBtn
                anchors { left: attachBtn.right; leftMargin: 2; bottom: parent.bottom; bottomMargin: 10 }
                icon: "camera"; iconSize: 14; implicitWidth: 26; implicitHeight: 26; radius: 13
                onClicked: card.runHelper(["mkos-chat-image", "shot"])
            }
            Flickable {
                id: inputFlick
                anchors { left: shotBtn.right; leftMargin: 8; right: micBtn.left; rightMargin: 8; top: parent.top; bottom: parent.bottom; topMargin: 13; bottomMargin: 13 }
                contentHeight: input.contentHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                function follow(r) {    // keep the cursor in view
                    if (contentY >= r.y) contentY = r.y
                    else if (contentY + height <= r.y + r.height) contentY = r.y + r.height - height
                }
                TextEdit {
                    id: input
                    width: inputFlick.width
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    selectionColor: Theme.alpha(Theme.accent, 0.4)
                    textFormat: TextEdit.PlainText
                    onCursorRectangleChanged: inputFlick.follow(cursorRectangle)
                    Text {
                        visible: !input.text
                        text: micBtn.on ? Listen.hint : Listen.problem ? Listen.problem : card.reading ? "Reading…" : Aios.making ? (card.attachments.length ? "Say what to change" : Aios.making === "picture" ? "Describe the picture" : "Describe the video") : card.attachments.length ? "Ask about it" : "Ask, or say what to do"
                        color: Theme.muted; font: input.font
                    }
                    function submit() {
                        const t = text.trim()
                        if ((!t && !card.attachments.length) || card.reading || Aios.streaming) return
                        Listen.cancel()
                        if (t.startsWith("!")) {
                            Aios.control(t.slice(1))
                        } else if (card.stagedFiles.length) {
                            card.pendingText = t
                            card.reading = true
                            readProc.command = ["mkos-chat-image", "text"].concat(card.stagedFiles)
                            readProc.running = true
                        } else {
                            Aios.send(t, card.stagedImages)
                            card.attachments = []
                        }
                        text = ""
                    }
                    Keys.onPressed: event => {
                        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) {
                            submit(); event.accepted = true
                        } else if (event.key === Qt.Key_V && (event.modifiers & Qt.ControlModifier)) {
                            pasteProc.running = true; event.accepted = true
                        } else if (event.key === Qt.Key_Escape) {
                            Shell.closeAll(); event.accepted = true
                        }
                    }
                }
            }
            MicButton { id: micBtn; field: input; size: 30; anchors { right: sendBtn.left; rightMargin: 4; bottom: parent.bottom; bottomMargin: 8 } }
            IconButton {
                id: sendBtn
                anchors { right: parent.right; rightMargin: 6; bottom: parent.bottom; bottomMargin: 6 }
                // while an answer streams this is a stop button (frees the GPU right away)
                icon: Aios.streaming ? "stop" : "send"; iconSize: 15; implicitWidth: 34; implicitHeight: 34; radius: 17
                active: Aios.streaming || inputBar.canSend
                onClicked: Aios.streaming ? Aios.stopAnswer() : input.submit()
            }
        }


        // ── model picker popover ──
        Glass {
            id: picker
            property bool shown: false
            onShownChanged: if (shown) Aios.loadRecommended()
            visible: opacity > 0
            opacity: shown ? 1 : 0
            scale: shown ? 1 : 0.96
            transformOrigin: Item.TopRight
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Theme.easePop } }
            anchors { top: header.bottom; right: parent.right; rightMargin: 14 }
            width: 380; height: Math.min(pl.implicitHeight + 24, win.height - card.y - header.y - header.height - 12)
            radius: Theme.radiusLg; color: Theme.surface
            borderColor: Theme.borderStrong
            MouseArea { anchors.fill: parent }
            Flickable {
                id: plScroll
                anchors { fill: parent; margins: 12 }
                contentHeight: pl.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: pl
                width: plScroll.width
                // the chat model made for this PC, in the edition chosen above the list
                readonly property var best: { const c = Aios.recommended ? Aios.recommended.picks.find(p => p.kind === "chat") : null; return c && c.id ? Aios.edition(c) : null }
                readonly property string bestId: best ? "local-" + best.id : ""      // the service puts "local-" in front
                readonly property var jobs: Aios.recommended ? Aios.recommended.picks.filter(p => p.kind !== "chat" && p.id !== "") : []
                readonly property var makers: Aios.recommended ? Aios.recommended.makers || [] : []
                spacing: 4
                Item {
                    width: pl.width; height: 36
                    Text { anchors { left: parent.left; verticalCenter: parent.verticalCenter } text: "Which brain answers"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
                    Segmented { visible: !!Aios.recommended; anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        options: [{ value: "standard", label: "Standard" }, { value: "uncensored", label: "Uncensored" }]
                        value: Settings.modelEdition; onSelected: v => Settings.modelEdition = v }
                }
                Rectangle {
                    readonly property bool sel: Aios.autoRouting && !Aios.making
                    width: pl.width; height: 54; radius: Theme.radiusMd
                    color: sel ? Theme.alpha(Theme.accent, 0.18) : autoMa.containsMouse ? Theme.hover : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.fast } }
                    Row {
                        anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                        spacing: 10
                        Icon { name: "layers"; size: 16; color: parent.parent.sel ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter; spacing: 2
                            Text { text: "Auto"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
                            Text { text: "Uses the best one you have for each question"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; width: pl.width - 60; elide: Text.ElideRight }
                        }
                    }
                    Text { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                        text: parent.sel ? "✓" : ""; color: Theme.accent; font.pixelSize: Theme.fontXs }
                    MouseArea { id: autoMa; anchors.fill: parent; hoverEnabled: true; onClicked: { Aios.selectModel("auto"); picker.shown = false } }
                }
                // the models that make something: picked like the others, then every message is a wish for them
                Text { visible: pl.makers.length > 0; text: "Make pictures and videos"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; topPadding: 8; bottomPadding: 2 }
                Repeater {
                    model: pl.makers
                    Rectangle {
                        id: mk
                        required property var modelData
                        readonly property var m: Aios.edition(modelData)
                        readonly property bool here: m.installed || modelData.covered
                        readonly property bool sel: Aios.making === modelData.make
                        readonly property var dl: Aios.downloads[m.id] || null
                        readonly property bool busy: !m.installed && !!dl && (dl.state === "loading" || dl.state === "checking")
                        width: pl.width; height: 54; radius: Theme.radiusMd
                        color: sel ? Theme.alpha(Theme.accent, 0.18) : mkMa.containsMouse ? Theme.hover : "transparent"
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        Icon { id: mkIcon; anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter } name: mk.modelData.make === "picture" ? "image" : "camera"; size: 16; color: mk.sel ? Theme.accent : Theme.text2 }
                        Column {
                            anchors { left: mkIcon.right; leftMargin: 10; right: mkState.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                            spacing: 2
                            Text { width: parent.width; elide: Text.ElideRight; text: mk.m.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
                            Text { width: parent.width; elide: Text.ElideRight; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10
                                text: (mk.modelData.make === "picture" ? "Makes pictures" : "Makes videos") + (!mk.modelData.good ? "  ·  very slow on this PC" : mk.modelData.tried === false && !mk.m.same ? "  ·  for strong PCs, not tried by us yet" : "  ·  recommended for this PC") + (Settings.modelEdition === "uncensored" ? "  ·  refuses nothing" : "") }
                        }
                        Text { id: mkState; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            text: mk.sel ? "✓" : mk.busy ? Math.floor(100 * mk.dl.have / Math.max(1, mk.dl.size)) + " %" : mk.here ? "" : mk.m.room ? "Get, " + mk.m.get_gb.toFixed(1) + " GB" : "Needs space"
                            color: mk.m.room || mk.here ? Theme.accent : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
                        MouseArea { id: mkMa; anchors.fill: parent; hoverEnabled: true
                            onClicked: { if (mk.here) { Aios.making = mk.modelData.make; picker.shown = false; input.forceActiveFocus() } else if (mk.busy) Aios.pauseModel(mk.m.id); else if (mk.m.room) Aios.getModel(mk.m.id) } }
                    }
                }
                Text { visible: pl.makers.length > 0; text: "Chat, answer and do tasks"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; topPadding: 8; bottomPadding: 2 }
                Repeater {
                    model: { const own = Aios.models.filter(m => m.available); return own.filter(m => m.id === pl.bestId).concat(own.filter(m => m.id !== pl.bestId)) }      // the recommended one first
                    Rectangle {
                        required property var modelData
                        readonly property bool sel: modelData.id === Aios.selectedModel && !Aios.making
                        width: pl.width; height: 54; radius: Theme.radiusMd
                        color: sel ? Theme.alpha(Theme.accent, 0.18) : rma.containsMouse && modelData.available ? Theme.hover : "transparent"
                        opacity: modelData.available ? 1 : 0.5
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        Row {
                            anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                            spacing: 10
                            Icon { name: modelData.paid ? "cloud" : "chip"; size: 16; color: sel ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Column {
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 2
                                Row {
                                    spacing: 6
                                    Text { text: modelData.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
                                    Text { readonly property bool best: modelData.id === pl.bestId; text: best ? "Recommended for this PC" : modelData.role; color: best ? Theme.accent : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; anchors.baseline: parent.children[0].baseline }
                                }
                                Row {
                                    spacing: 8
                                    Text { text: "★".repeat(modelData.quality) + "☆".repeat(5 - modelData.quality); color: Theme.yellow; font.pixelSize: 10 }
                                    Text {
                                        text: modelData.speed + (modelData.measured && modelData.measured.tok_per_s ? " · " + modelData.measured.tok_per_s + " tok/s here" : "")
                                              + " · " + modelData.vram + (modelData.paid ? " · paid" : "")
                                        color: Theme.muted; font.family: Theme.font; font.pixelSize: 10
                                    }
                                }
                            }
                        }
                        Text {
                            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            text: sel ? "✓" : ""
                            color: sel ? Theme.accent : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                        }
                        MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; enabled: modelData.available; onClicked: { Aios.selectModel(modelData.id); picker.shown = false } }
                    }
                }
                // the other jobs: which model does each, in the chosen edition; a click picks it
                Text { visible: pl.jobs.length > 0; text: "Recommended for the other jobs"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; topPadding: 8; bottomPadding: 2 }
                Repeater {
                    model: pl.jobs
                    Item {
                        id: job
                        required property var modelData
                        readonly property var m: Aios.edition(modelData)
                        width: pl.width; height: 26
                        Rectangle { anchors.fill: parent; radius: Theme.radiusSm; color: jobMa.containsMouse && job.m.installed ? Theme.hover : "transparent" }
                        MouseArea { id: jobMa; anchors.fill: parent; hoverEnabled: true; enabled: job.m.installed; onClicked: { Aios.selectModel("local-" + job.m.id); picker.shown = false } }
                        Text { id: jobName; anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter } width: 112; text: job.modelData.title; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight }
                        Text { anchors { left: jobName.right; leftMargin: 6; right: jobState.left; rightMargin: 8; verticalCenter: parent.verticalCenter } text: job.m.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        Text { id: jobState; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } text: job.m.installed ? "Ready" : job.m.room ? "Not here yet" : "Needs space"; color: job.m.installed ? Theme.green : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                    }
                }
                // what suits this PC and is not here yet
                Repeater {
                    id: offers
                    model: Aios.recommended ? Aios.recommended.picks.filter(p => {
                        const m = Aios.edition(p)
                        return m && p.id !== "" && !p.same_as && !m.installed && m.room && !(p.covered && Settings.modelEdition !== "uncensored")
                    }) : []
                    Rectangle {
                        id: offer
                        required property var modelData
                        readonly property var m: Aios.edition(modelData)
                        readonly property var dl: Aios.downloads[m.id] || null
                        readonly property bool busy: !!dl && (dl.state === "loading" || dl.state === "checking")
                        width: pl.width; height: 46; radius: Theme.radiusMd; color: "transparent"
                        Column {
                            anchors { left: parent.left; leftMargin: 10; right: getBtn.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                            spacing: 2
                            Text { text: modelData.title + "  ·  " + offer.m.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; width: parent.width; elide: Text.ElideRight }
                            Text { text: modelData.what; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; width: parent.width; elide: Text.ElideRight }
                        }
                        Rectangle {
                            id: getBtn
                            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            width: getRow.width + 16; height: 26; radius: 13
                            color: getMa.containsMouse ? Theme.accent : Theme.alpha(Theme.accent, 0.15)
                            border.width: 1; border.color: Theme.accent
                            Row {
                                id: getRow; anchors.centerIn: parent; spacing: 4
                                Icon { name: offer.busy ? "pause" : "download"; size: 12; color: getMa.containsMouse ? Theme.onAccent : Theme.accent }
                                Text { text: offer.busy ? Math.floor(100 * offer.dl.have / Math.max(1, offer.dl.size)) + " %" : offer.m.get_gb.toFixed(1) + " GB"; color: getMa.containsMouse ? Theme.onAccent : Theme.accent; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
                            }
                            MouseArea { id: getMa; anchors.fill: parent; hoverEnabled: true; onClicked: offer.busy ? Aios.pauseModel(offer.m.id) : Aios.getModel(offer.m.id) }
                        }
                    }
                }
                Rectangle { width: pl.width; height: 1; color: Theme.border }
                Text { text: "Another one, from Hugging Face (GGUF):"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold }
                Row {
                    width: pl.width; spacing: 6
                    Rectangle {
                        width: parent.width - 86; height: 28; radius: Theme.radiusSm
                        color: Theme.surface3; border.width: 1; border.color: Theme.border
                        TextInput {
                            id: customDlInput
                            anchors { fill: parent; margins: 5 }
                            clip: true
                            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs
                            Text { visible: !customDlInput.text; text: "e.g. Qwen/Qwen2.5-7B-Instruct-GGUF"; color: Theme.muted; font: parent.font; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                    Rectangle {
                        width: 80; height: 28; radius: Theme.radiusSm
                        color: customDlMa.containsMouse ? Theme.accent : Theme.alpha(Theme.accent, 0.2)
                        border.width: 1; border.color: Theme.accent
                        Text { anchors.centerIn: parent; text: "Download"; color: customDlMa.containsMouse ? Theme.onAccent : Theme.accent; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold }
                        MouseArea {
                            id: customDlMa; anchors.fill: parent; hoverEnabled: true
                            onClicked: {
                                if (customDlInput.text.trim()) {
                                    Aios.downloadModel(customDlInput.text.trim())
                                    customDlInput.text = ""
                                    picker.shown = false
                                }
                            }
                        }
                    }
                }
                Row {
                    width: pl.width; spacing: 8
                    Rectangle {
                        height: 24; width: keyRow.width + 14; radius: 12
                        color: keyMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.05)
                        border.width: 1; border.color: Theme.border
                        Row { id: keyRow; anchors.centerIn: parent; spacing: 4
                            Icon { name: "gear"; size: 11; color: Theme.muted }
                            Text { text: "Configure Cloud API Keys"; color: Theme.text2; font.family: Theme.font; font.pixelSize: 10 }
                        }
                        MouseArea { id: keyMa; anchors.fill: parent; hoverEnabled: true; onClicked: { Shell.settings("AI"); picker.shown = false } }
                    }
                }
                Text { text: "Cloud providers (" + Aios.providers.length + " configured in providers.json) appear once an API key is set and budget mode allows them."; color: Theme.muted; font.family: Theme.font; font.pixelSize: 10; width: pl.width; wrapMode: Text.WordWrap; topPadding: 4 }
            }
            }
        }
    }
}
