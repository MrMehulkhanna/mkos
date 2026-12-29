import QtQuick
import "root:/Config"
import "root:/Services"
import "root:/components"

// Goals, questions, and which model helps.
Flickable {
    id: page
    contentHeight: col.implicitHeight + 8; clip: true; boundsBehavior: Flickable.StopAtBounds
    readonly property var set: Day.view.settings
    readonly property var here: Aios.models.filter(m => m.provider === "local" && m.available)
    component Title: Text { color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold; topPadding: 10; bottomPadding: 4 }
    component Label: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight }
    component Line: Item {
        id: ln
        property string name: ""
        property string about: ""
        default property alias control: slot.data
        width: col.width; height: 38
        Column {
            anchors { left: parent.left; right: slot.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            Text { width: parent.width; elide: Text.ElideRight; text: ln.name; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm }
            Label { visible: text !== ""; width: parent.width; text: ln.about; font.pixelSize: 10 }
        }
        Row { id: slot; anchors { right: parent.right; verticalCenter: parent.verticalCenter } spacing: 6 }
    }
    function put(key, v) { const o = {}; o[key] = v; Day.set(o) }

    Column {
        id: col
        width: page.width
        Item {
            width: parent.width; height: 34
            Label { anchors.verticalCenter: parent.verticalCenter; text: "Open this from anywhere with Super+Y, or click the date in the top bar." }
            IconButton { anchors { right: parent.right; verticalCenter: parent.verticalCenter } icon: "info"; iconSize: 13; label: "How it works"; implicitHeight: 28; padding: 11; radius: 9; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.07); onClicked: { Day.tab = "tasks"; Day.say("how do i use the planner") } }
        }
        Title { text: "Every day" }
        Repeater {
            model: [["protein", "Protein, in grams", ""], ["fibre", "Fibre, in grams", ""], ["kcal", "Calories", "Leave it empty for no goal"]]
            Line {
                required property var modelData
                name: modelData[1]; about: modelData[2]
                Field { width: 80; number: true; hint: "no goal"; text: page.set[modelData[0]] || ""; input.horizontalAlignment: TextInput.AlignRight
                    onAccepted: page.put(modelData[0], parseInt(text) || 0); input.onActiveFocusChanged: if (!input.activeFocus && (parseInt(text) || 0) !== page.set[modelData[0]]) page.put(modelData[0], parseInt(text) || 0) }
            }
        }
        Title { text: "Evening" }
        Line {
            name: "Bedtime"; about: page.set.bed_ask && page.set.remind ? "I ask about your day at " + Day.time((page.set.bed - 120) % 1440) + " and remind you at " + Day.time((page.set.bed - 60) % 1440) : ""
            Field { id: bedField; width: 96; hint: "11:00 pm"; text: Day.time((page.set.bed || 1380) % 1440); input.horizontalAlignment: TextInput.AlignRight
                function put() { if (text.trim() && text !== Day.time((page.set.bed || 1380) % 1440)) Day.set({ bed_at: text }) }
                onAccepted: put(); input.onActiveFocusChanged: if (!input.activeFocus) put() }
        }
        Title { text: "AI model for your day" }
        Label { width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; bottomPadding: 6; text: "It reads long sentences, looks at photos of food and estimates food that is not in the table. It always runs on this PC." }
        Repeater {
            model: [{ id: "auto", label: "Automatic", note: "The best one here for each job", vision: true }].concat(page.here)
            Rectangle {
                id: md
                required property var modelData
                readonly property bool on: page.set.model === modelData.id
                width: col.width; height: 40; radius: 10; color: on ? Theme.alpha(Theme.accent, 0.13) : mdMa.containsMouse ? Theme.alpha(Theme.text, 0.045) : "transparent"
                Column {
                    anchors { left: parent.left; leftMargin: 10; right: eye.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    Text { width: parent.width; elide: Text.ElideRight; text: md.modelData.label; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium }
                    Label { width: parent.width; font.pixelSize: 10; text: md.modelData.note || "" }
                }
                Label { id: eye; anchors { right: tick.left; rightMargin: 12; verticalCenter: parent.verticalCenter } text: md.modelData.vision ? "" : "no photos"; font.pixelSize: 10 }
                Icon { id: tick; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } name: "check"; size: 13; color: Theme.accent; opacity: md.on ? 1 : 0 }
                MouseArea { id: mdMa; anchors.fill: parent; hoverEnabled: true; onClicked: page.put("model", md.modelData.id) }
            }
        }
        Title { text: "Questions" }
        Repeater {
            model: [["remind", "Remind me of tasks"], ["food_ask", "Ask what I ate"], ["bed_ask", "Ask about my day before bed"], ["speak", "Ask aloud"]]
            Line { required property var modelData; name: modelData[1]; Toggle { checked: !!page.set[modelData[0]]; onToggled: v => page.put(modelData[0], v) } }
        }
    }
}
