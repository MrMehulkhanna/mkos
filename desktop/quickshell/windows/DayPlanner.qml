import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"
import "root:/Services"
import "root:/components"

// Your day: say it in one sentence, and it becomes a timetable you can tick off.
OverlayWindow {
    id: win
    name: "day"
    onOpened: { Day.refresh(); shownMonth = monthOf(Day.day || Day.view.today); line.forceActiveFocus(); if (Day.talk) { Day.talk = false; talkSoon.restart() } }
    Timer { id: talkSoon; interval: Theme.normal + 60; onTriggered: Listen.start(line) }
    Connections { target: Day; function onTalkChanged() { if (Day.talk && win.open) { Day.talk = false; Listen.start(line) } } }      // answered while the page is open
    Connections { target: Day; function onViewChanged() { if (!win.shownMonth.getFullYear || isNaN(win.shownMonth)) win.shownMonth = win.monthOf(Day.view.day) } }

    property date shownMonth: new Date()
    function monthOf(d) { const p = (d || Qt.formatDate(new Date(), "yyyy-MM-dd")).split("-"); return new Date(+p[0], +p[1] - 1, 1) }
    readonly property date shownDay: { const p = (Day.view.day || Qt.formatDate(new Date(), "yyyy-MM-dd")).split("-"); return new Date(+p[0], +p[1] - 1, +p[2]) }
    // Ctrl+V: a picture is looked at, anything else is text
    Process { id: paste; command: ["mkos-chat-image", "paste"]; stdout: StdioCollector { id: pasted }
        onExited: code => { if (code === 0 && pasted.text.trim()) Day.look(pasted.text.split("\n").filter(l => l.trim())); else line.paste() } }
    function habitText(h) {
        if (h.kind === "yes") return h.value === null ? "–" : h.value ? "yes" : "no"
        return h.value === null ? "–" : +h.value.toFixed(1) + (h.goal ? " of " + h.goal : "") + (h.unit ? " " + h.unit : "")
    }
    Connections { target: Day; function onTabChanged() { if (win.open) line.forceActiveFocus() } }      // the next words go into the line again
    function submit() {
        const t = line.text.trim()
        if (!t || Day.busy) return
        Listen.cancel(); Day.say(t); line.text = ""
    }

    component Label: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs }
    component Ring: Item {
        property string name: ""
        property real has: 0
        property real goal: 1
        property color tint: Theme.accent
        property string unit: " g"
        width: 72; height: 82
        onHasChanged: arc.requestPaint(); onGoalChanged: arc.requestPaint(); onTintChanged: arc.requestPaint()
        Canvas {
            id: arc
            anchors.horizontalCenter: parent.horizontalCenter
            width: 58; height: 58
            onPaint: {
                const c = getContext("2d"); c.reset(); c.lineWidth = 5; c.lineCap = "round"
                c.strokeStyle = Theme.alpha(Theme.text, 0.09); c.beginPath(); c.arc(29, 29, 25, 0, 2 * Math.PI); c.stroke()
                const part = parent.goal ? Math.min(1, parent.has / parent.goal) : 0
                if (part > 0.01) { c.strokeStyle = parent.tint; c.beginPath(); c.arc(29, 29, 25, -Math.PI / 2, -Math.PI / 2 + part * 2 * Math.PI); c.stroke() }
            }
        }
        Column {
            anchors { horizontalCenter: arc.horizontalCenter; verticalCenter: arc.verticalCenter }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: Math.round(has); color: Theme.text; font.family: Theme.font; font.pixelSize: has > 999 ? 13 : 15; font.weight: Font.DemiBold; font.features: { "tnum": 1 } }
            Label { anchors.horizontalCenter: parent.horizontalCenter; text: goal ? "of " + goal + unit : "kcal"; font.pixelSize: 8 }
        }
        Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom } text: name; font.weight: Font.Medium }
    }

    Glass {
        id: card
        anchors.centerIn: parent
        width: Math.min(980, parent.width - 60); height: Math.min(660, parent.height - 56)
        radius: Theme.radiusXl; color: Theme.glassStrong; elevation: 3
        opacity: win.open ? 1 : 0; scale: win.open ? 1 : 0.96
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
        MouseArea { anchors.fill: parent }
        DropArea {
            anchors.fill: parent
            onEntered: drag => { if (drag.hasUrls) drag.acceptProposedAction() }
            onDropped: drop => { if (drop.hasUrls) Day.look(Array.from(drop.urls).map(u => decodeURIComponent(u.toString()))) }
        }

        // ── month, food, switches ──
        Item {
            id: left
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            width: 264
            Rectangle {
                anchors { fill: parent; margins: 1 }
                topLeftRadius: Theme.radiusXl - 1; bottomLeftRadius: Theme.radiusXl - 1; color: Theme.alpha(Theme.text, 0.022)
                Rectangle { anchors { top: parent.top; bottom: parent.bottom; right: parent.right } width: 1; color: Theme.border }
            }
            Flickable {
                anchors { fill: parent; margins: 16 }
                contentHeight: leftCol.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: leftCol
                    width: parent.width; spacing: 14
                    Item {
                        width: parent.width; height: 26
                        Text { anchors.verticalCenter: parent.verticalCenter; leftPadding: 6; text: Qt.formatDate(win.shownMonth, "MMMM yyyy"); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                        Row {
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            IconButton { icon: "chevron-left"; iconSize: 13; implicitWidth: 26; implicitHeight: 26; onClicked: win.shownMonth = new Date(win.shownMonth.getFullYear(), win.shownMonth.getMonth() - 1, 1) }
                            IconButton { icon: "chevron-right"; iconSize: 13; implicitWidth: 26; implicitHeight: 26; onClicked: win.shownMonth = new Date(win.shownMonth.getFullYear(), win.shownMonth.getMonth() + 1, 1) }
                        }
                    }
                    Grid {
                        id: month
                        readonly property int first: win.shownMonth.getDay()
                        readonly property int count: new Date(win.shownMonth.getFullYear(), win.shownMonth.getMonth() + 1, 0).getDate()
                        columns: 7
                        Repeater { model: ["S", "M", "T", "W", "T", "F", "S"]; Label { required property string modelData; width: 33; height: 20; horizontalAlignment: Text.AlignHCenter; text: modelData; font.pixelSize: 10 } }
                        Repeater { model: month.first; Item { width: 33; height: 31 } }
                        Repeater {
                            model: month.count
                            Item {
                                id: cell
                                required property int index
                                readonly property string iso: Qt.formatDate(new Date(win.shownMonth.getFullYear(), win.shownMonth.getMonth(), index + 1), "yyyy-MM-dd")
                                readonly property bool on: iso === Day.view.day
                                readonly property bool today: iso === Day.view.today
                                readonly property var mark: (Day.view.marks || {})[iso] || null
                                width: 33; height: 31
                                Rectangle {
                                    anchors.centerIn: parent; width: 28; height: 28; radius: 14
                                    color: cell.on ? Theme.accent : cellMa.containsMouse ? Theme.hover : "transparent"
                                    border.width: cell.today && !cell.on ? 1 : 0; border.color: Theme.accent
                                    Text { anchors.centerIn: parent; text: cell.index + 1; color: cell.on ? Theme.onAccent : Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: cell.on || cell.today ? Font.DemiBold : Font.Normal; font.features: { "tnum": 1 } }
                                    Rectangle { visible: !!cell.mark; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 3 } width: 4; height: 4; radius: 2
                                        color: cell.on ? Theme.onAccent : cell.mark && cell.mark[1] >= cell.mark[0] ? Theme.green : Theme.accent }
                                }
                                MouseArea { id: cellMa; anchors.fill: parent; hoverEnabled: true; onClicked: Day.go(cell.iso) }
                            }
                        }
                    }
                    Rectangle { width: parent.width; height: 1; color: Theme.border }
                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter; spacing: 6
                        Ring { name: "Protein"; has: Day.view.food.protein; goal: Day.view.food.goal.protein; tint: Theme.accent; MouseArea { anchors.fill: parent; onClicked: Day.tab = "food" } }
                        Ring { name: "Fibre"; has: Day.view.food.fibre; goal: Day.view.food.goal.fibre; tint: Theme.green; MouseArea { anchors.fill: parent; onClicked: Day.tab = "food" } }
                        Ring { name: "Calories"; unit: ""; has: Day.view.food.kcal; goal: Day.view.food.goal.kcal; tint: Theme.yellow; MouseArea { anchors.fill: parent; onClicked: Day.tab = "food" } }
                    }
                    Rectangle { width: parent.width; height: 1; color: Theme.border }
                    // the day in short; a click goes there
                    Column {
                        width: parent.width; spacing: 0
                        Repeater {
                            model: [["tasks", "Tasks", Day.items.length ? Day.done + " of " + Day.items.length : "none", Day.items.length > 0 && Day.done === Day.items.length],
                                    ["food", "Junk food", Day.view.food.junk.today + " today · " + Day.view.food.junk.week + " this week", false]]
                                   .concat((Day.view.habits || []).slice(0, 7).map(h => ["habits", h.name, win.habitText(h), h.done]))
                            Rectangle {
                                id: brief
                                required property var modelData
                                width: parent.width; height: 25; radius: 8; color: briefMa.containsMouse ? Theme.alpha(Theme.text, 0.05) : "transparent"
                                Label { anchors { left: parent.left; leftMargin: 6; right: briefVal.left; rightMargin: 6; verticalCenter: parent.verticalCenter } elide: Text.ElideRight; text: brief.modelData[1]; color: Theme.text }
                                Label { id: briefVal; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter } text: brief.modelData[2]; color: brief.modelData[3] ? Theme.green : Theme.text2; font.features: { "tnum": 1 } }
                                MouseArea { id: briefMa; anchors.fill: parent; hoverEnabled: true; onClicked: Day.tab = brief.modelData[0] }
                            }
                        }
                    }
                }
            }
        }

        // ── the day ──
        Item {
            anchors { left: left.right; right: parent.right; top: parent.top; bottom: parent.bottom; leftMargin: 26; rightMargin: 26; topMargin: 20; bottomMargin: 18 }
            Item {
                id: head
                width: parent.width; height: 48
                Column {
                    spacing: 1
                    Text { text: Day.isToday ? "Today" : Qt.formatDate(win.shownDay, "dddd"); color: Theme.text; font.family: Theme.font; font.pixelSize: 20; font.weight: Font.DemiBold; font.letterSpacing: -0.3 }
                    Text { text: Qt.formatDate(win.shownDay, Day.isToday ? "dddd, d MMMM" : "d MMMM yyyy"); color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm }
                }
                Row {
                    anchors { right: parent.right; top: parent.top; topMargin: 2 }
                    spacing: 10
                    Column {
                        anchors.verticalCenter: parent.verticalCenter; spacing: 6; visible: Day.items.length > 0 && Day.tab === "tasks"
                        Label { anchors.right: parent.right; text: Day.done + " of " + Day.items.length + " done" + (Day.view.streak > 1 ? "  ·  day " + Day.view.streak : ""); font.weight: Font.Medium }
                        Rectangle {
                            width: 120; height: 4; radius: 2; color: Theme.alpha(Theme.text, 0.09)
                            Rectangle { width: Day.items.length ? parent.width * Day.done / Day.items.length : 0; height: 4; radius: 2; color: Theme.green; Behavior on width { NumberAnimation { duration: Theme.normal } } }
                        }
                    }
                    Segmented {
                        anchors.verticalCenter: parent.verticalCenter; size: 29; value: Day.tab
                        options: [{ value: "tasks", label: "Tasks" }, { value: "food", label: "Food" }, { value: "habits", label: "Habits" }, { value: "week", label: "Week" }]
                        onSelected: v => Day.tab = v
                    }
                    IconButton { anchors.verticalCenter: parent.verticalCenter; icon: "gear"; iconSize: 14; implicitWidth: 29; implicitHeight: 29; radius: 9; active: Day.tab === "setup"; restColor: Theme.alpha(Theme.text, 0.07); onClicked: Day.tab = Day.tab === "setup" ? "tasks" : "setup" }
                    IconButton { visible: Day.tab === "tasks" && Day.isToday && Day.items.some(i => !i.done_at); anchors.verticalCenter: parent.verticalCenter; icon: "refresh"; iconSize: 13; label: "Fix my day"; implicitHeight: 29; padding: 11; radius: 9; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.07); onClicked: Day.mend() }
                }
            }
            Rectangle {
                id: ask
                anchors { top: head.bottom; topMargin: 10 }
                width: parent.width; height: Math.min(Math.max(44, line.contentHeight + 26), 112); radius: 22
                Behavior on height { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }
                color: Theme.alpha(Theme.text, 0.055); border.width: 1; border.color: Listen.on ? Theme.alpha(Theme.red, 0.6) : line.activeFocus ? Theme.alpha(Theme.accent, 0.55) : Theme.border
                IconButton { id: cam; anchors { left: parent.left; leftMargin: 7; bottom: parent.bottom; bottomMargin: 7 } icon: "camera"; iconSize: 15; implicitWidth: 30; implicitHeight: 30; radius: 15; onClicked: Day.photo("pick") }
                Flickable {
                    id: roll
                    anchors { left: cam.right; leftMargin: 6; right: mic.left; rightMargin: 8; top: parent.top; bottom: parent.bottom; topMargin: 13; bottomMargin: 13 }
                    contentHeight: line.contentHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                TextEdit {                        // all you say stays in sight
                    id: line
                    width: roll.width; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; selectByMouse: true
                    onCursorRectangleChanged: { const r = cursorRectangle; if (roll.contentY > r.y) roll.contentY = r.y; else if (roll.contentY + roll.height < r.y + r.height) roll.contentY = r.y + r.height - roll.height }
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; selectionColor: Theme.alpha(Theme.accent, 0.4)
                    Keys.onPressed: e => { if (e.key === Qt.Key_V && (e.modifiers & Qt.ControlModifier)) { e.accepted = true; paste.running = true } }
                    Keys.onReturnPressed: win.submit(); Keys.onEnterPressed: win.submit(); Keys.onEscapePressed: Shell.closeAll()
                    Text { width: parent.width; elide: Text.ElideRight; visible: !line.text; color: Theme.muted; font: line.font
                        text: Listen.on ? Listen.hint : Day.asking ? "Your answer" : Day.tab === "food" ? "I ate 2 rotis and dal, or 300 calories, or add a photo" : Day.tab === "habits" ? "I exercised 30 minutes, 2 glasses of water, track reading" : "Study 2 hours, gym at 6, call mom, important: finish the report" }
                }
                }
                MicButton { id: mic; field: line; size: 30; anchors { right: go.left; rightMargin: 4; bottom: parent.bottom; bottomMargin: 7 } }
                IconButton { id: go; anchors { right: parent.right; rightMargin: 6; bottom: parent.bottom; bottomMargin: 6 } icon: Day.busy ? "clock" : "send"; iconSize: 14; implicitWidth: 32; implicitHeight: 32; radius: 16; active: !!line.text.trim(); onClicked: win.submit() }
            }
            Column {
                id: said
                anchors { top: ask.bottom; topMargin: 10 }
                width: parent.width; spacing: 8
                Rectangle {
                    readonly property string text: Listen.problem || Day.problem || Day.reply
                    visible: text !== ""
                    width: parent.width; height: Math.min(300, saidText.implicitHeight + 20); radius: 12; clip: true
                    color: Listen.problem || Day.problem ? Theme.alpha(Theme.red, 0.12) : Theme.alpha(Theme.accent, 0.10)
                    Text { id: saidText; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10; leftMargin: 14; rightMargin: 34 } wrapMode: Text.WordWrap; maximumLineCount: 24; elide: Text.ElideRight; text: parent.text; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; lineHeight: 1.15 }
                    IconButton { anchors { right: parent.right; top: parent.top; margins: 6 } icon: "x"; iconSize: 10; implicitWidth: 22; implicitHeight: 22; onClicked: { Day.reply = ""; Day.problem = ""; Listen.problem = "" } }
                }
                Rectangle {
                    readonly property int n: (Day.view.left || []).length
                    visible: Day.tab === "tasks" && (n > 0 || !!Day.removed)
                    width: parent.width; height: 36; radius: 12; color: Theme.alpha(Theme.text, 0.045)
                    Text { anchors { left: parent.left; leftMargin: 14; right: act.left; rightMargin: 8; verticalCenter: parent.verticalCenter } elide: Text.ElideRight; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
                        text: Day.removed ? "Removed: " + Day.removed.title : parent.n + " unfinished from before: " + (Day.view.left || []).slice(0, 3).map(i => i.title).join(", ") }
                    IconButton { id: act; anchors { right: parent.right; rightMargin: 5; verticalCenter: parent.verticalCenter } label: Day.removed ? "Undo" : "Bring to today"; icon: ""; implicitHeight: 26; padding: 11; radius: 9; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.07); onClicked: Day.removed ? Day.undo() : Day.carry() }
                }
                Label { visible: Day.tab === "tasks" && (Day.view.clashes || []).length > 0; width: parent.width; elide: Text.ElideRight; leftPadding: 14; color: Theme.yellow; text: "At the same time: " + (Day.view.clashes || []).join("; ") }
            }

            // nothing planned
            Column {
                visible: Day.tab === "tasks" && Day.items.length === 0 && !Day.busy
                anchors { horizontalCenter: parent.horizontalCenter; top: said.bottom; topMargin: 56 }
                spacing: 12; width: 420
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "clock"; size: 26; color: Theme.muted }
                Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "Nothing planned yet"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontBody; font.weight: Font.Medium }
                Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; lineHeight: 1.25; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
                    text: "Write or say what you have to do, in one go. A task with a time keeps it, the others get free slots, what matters most first. Add “every day” for a routine." }
            }

            ListView {
                id: list
                visible: Day.tab === "tasks"
                anchors { top: said.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: -8; rightMargin: -8 }
                clip: true; boundsBehavior: Flickable.StopAtBounds; model: Day.items; spacing: 2
                delegate: Item {
                    id: row
                    required property var modelData
                    required property int index
                    readonly property bool done: !!modelData.done_at
                    readonly property bool timed: modelData.start !== null
                    readonly property bool current: Day.isToday && !done && timed && modelData.start <= Day.now && Day.now < modelData.start + modelData.mins
                    readonly property bool missed: Day.isToday && !done && timed && modelData.start + modelData.mins <= Day.now
                    // the line of the present moment stands above the first task still to come
                    readonly property bool nowHere: Day.isToday && timed && modelData.start > Day.now && (index === 0 || Day.items[index - 1].start <= Day.now)
                    width: list.width; height: 44 + (nowHere ? 14 : 0)
                    Row {
                        visible: row.nowHere; x: 8; y: 2; spacing: 8; height: 12
                        Label { text: Day.time(Day.now); color: Theme.red; font.pixelSize: 10; font.weight: Font.DemiBold; width: 60; anchors.verticalCenter: parent.verticalCenter }
                        Rectangle { width: row.width - 84; height: 1; color: Theme.alpha(Theme.red, 0.6); anchors.verticalCenter: parent.verticalCenter }
                    }
                    Rectangle {
                        anchors { fill: parent; topMargin: row.nowHere ? 14 : 0 }
                        radius: 12
                        color: row.current ? Theme.alpha(Theme.accent, 0.13) : over.hovered ? Theme.alpha(Theme.text, 0.045) : "transparent"
                        HoverHandler { id: over; onHoveredChanged: if (!hovered && !edit.activeFocus) edit.on = false }
                        // when: a click makes it a line to type in
                        Text {
                            id: when
                            visible: !edit.on
                            anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                            width: 66; text: Day.time(row.modelData.start); color: row.missed ? Theme.yellow : row.modelData.fixed && !row.done ? Theme.text : Theme.text2
                            font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: row.modelData.fixed ? Font.Medium : Font.Normal; font.features: { "tnum": 1 }
                            MouseArea { anchors { fill: parent; margins: -8 } onClicked: { edit.on = true; edit.text = row.timed ? Day.time(row.modelData.start) : ""; edit.forceActiveFocus(); edit.selectAll() } }
                        }
                        TextInput {
                            id: edit
                            property bool on: false
                            visible: on
                            anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
                            width: 66; color: Theme.accent; font: when.font; selectByMouse: true
                            Keys.onReturnPressed: { on = false; if (text.trim()) Day.change(row.modelData.id, { at: text.trim() }); line.forceActiveFocus() }
                            Keys.onEscapePressed: { on = false; line.forceActiveFocus() }
                            onActiveFocusChanged: if (!activeFocus) on = false
                        }
                        Rectangle {
                            id: tick
                            anchors { left: when.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
                            width: 20; height: 20; radius: 10
                            color: row.done ? Theme.green : "transparent"; border.width: row.done ? 0 : 1.5
                            border.color: row.modelData.priority === 1 ? Theme.accent : Theme.alpha(Theme.text, tickMa.containsMouse ? 0.6 : 0.28)
                            Icon { anchors.centerIn: parent; name: "check"; size: 12; color: Theme.bg; visible: row.done }
                            MouseArea { id: tickMa; anchors { fill: parent; margins: -7 } hoverEnabled: true; onClicked: Day.change(row.modelData.id, { done: !row.done }) }
                        }
                        Column {
                            anchors { left: tick.right; leftMargin: 12; right: tools.visible ? tools.left : tail.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            Text { width: parent.width; elide: Text.ElideRight; text: row.modelData.title; color: row.done ? Theme.muted : Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium; font.strikeout: row.done }
                            Label { width: parent.width; elide: Text.ElideRight; font.pixelSize: 10; opacity: 0.9
                                text: Day.long(row.modelData.mins) + (row.current ? "  ·  now" : row.missed ? "  ·  not ticked off" : !row.timed && !row.done ? "  ·  no free time left" : "") + (row.modelData.series ? "  ·  repeats" : "") }
                        }
                        Rectangle {
                            id: tail
                            visible: !tools.visible && row.modelData.priority !== 2 && !row.done
                            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            width: visible ? tailText.implicitWidth + 16 : 0; height: 20; radius: 10
                            color: row.modelData.priority === 1 ? Theme.alpha(Theme.accent, 0.18) : Theme.alpha(Theme.text, 0.06)
                            Text { id: tailText; anchors.centerIn: parent; text: row.modelData.priority === 1 ? "Top" : "If time"; color: row.modelData.priority === 1 ? Theme.accent : Theme.text2; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold }
                        }
                        Row {
                            id: tools
                            visible: over.hovered
                            anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                            spacing: 2
                            component Tool: IconButton { implicitHeight: 26; padding: 9; radius: 8; iconSize: 12; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.06) }
                            Tool { visible: !row.done; label: row.modelData.priority === 1 ? "Top" : row.modelData.priority === 3 ? "If time" : "Normal"; icon: ""; active: row.modelData.priority === 1; onClicked: Day.change(row.modelData.id, { priority: row.modelData.priority === 1 ? 3 : row.modelData.priority - 1 }) }
                            Tool { label: "Daily"; icon: "refresh"; active: !!row.modelData.series; onClicked: Day.change(row.modelData.id, { daily: !row.modelData.series }) }
                            Tool { visible: !row.done; label: "Tomorrow"; icon: "arrow-right"; onClicked: { const d = new Date(win.shownDay); d.setDate(d.getDate() + 1); Day.change(row.modelData.id, { day: Qt.formatDate(d, "yyyy-MM-dd") }) } }
                            Tool { icon: "x"; onClicked: Day.remove(row.modelData) }
                        }
                    }
                }
            }
            Loader {
                anchors { top: said.bottom; topMargin: 12; left: parent.left; right: parent.right; bottom: parent.bottom }
                active: win.visible && Day.tab !== "tasks"
                source: ({ food: "root:/windows/DayFood.qml", habits: "root:/windows/DayHabits.qml", week: "root:/windows/DayWeek.qml", setup: "root:/windows/DaySetup.qml" })[Day.tab] || ""
            }
        }
    }
}
