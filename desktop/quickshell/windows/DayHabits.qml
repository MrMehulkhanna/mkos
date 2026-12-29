import QtQuick
import "root:/Config"
import "root:/Services"
import "root:/components"

// What you want to do every day: yes or no, or a number. The dots are Monday to Sunday.
Flickable {
    id: page
    contentHeight: col.implicitHeight + 8; clip: true; boundsBehavior: Flickable.StopAtBounds
    component Label: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight }
    component Pill: IconButton { implicitHeight: 28; padding: 12; radius: 9; iconSize: 12; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.07); icon: "" }
    readonly property var habits: Day.view.habits || []
    readonly property int weekday: Day.view.week ? Day.view.week.days.indexOf(Day.view.day) : -1

    Column {
        id: col
        width: page.width; spacing: 2
        Repeater {
            model: page.habits
            Rectangle {
                id: h
                required property var modelData
                readonly property bool yes: modelData.kind === "yes"
                width: col.width; height: 50; radius: 12; color: over.hovered ? Theme.alpha(Theme.text, 0.045) : "transparent"
                HoverHandler { id: over }
                Column {
                    anchors { left: parent.left; leftMargin: 10; right: dots.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    Text { width: parent.width; elide: Text.ElideRight; text: h.modelData.name; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium }
                    Label { width: parent.width; font.pixelSize: 10; text: h.yes ? (h.modelData.value === null ? "not answered yet" : h.modelData.value ? "yes" : "no")
                            : (h.modelData.goal ? "goal " + h.modelData.goal + " " + h.modelData.unit : h.modelData.unit) + (h.modelData.id === "exercise" ? "  ·  a ticked gym or walk counts" : "") }
                }
                Row {
                    id: dots
                    anchors { right: control.left; rightMargin: 22; verticalCenter: parent.verticalCenter }
                    spacing: 5
                    Repeater {
                        model: h.modelData.days
                        Rectangle { required property bool modelData; required property int index; width: 9; height: 9; radius: 4.5; color: modelData ? Theme.green : Theme.alpha(Theme.text, 0.12); border.width: index === page.weekday ? 1 : 0; border.color: Theme.accent }
                    }
                }
                Item {
                    id: control
                    anchors { right: parent.right; rightMargin: 40; verticalCenter: parent.verticalCenter }
                    width: 150; height: 30
                    Row {
                        visible: h.yes; anchors.right: parent.right; spacing: 6
                        Pill { label: "Yes"; active: h.modelData.value === 1; activeColor: Theme.green; onClicked: Day.habit(h.modelData.id, h.modelData.value === 1 ? { clear: true } : { set: 1 }) }
                        Pill { label: "No"; active: h.modelData.value === 0; activeColor: Theme.muted; onClicked: Day.habit(h.modelData.id, h.modelData.value === 0 ? { clear: true } : { set: 0 }) }
                    }
                    Row {
                        visible: !h.yes; anchors.right: parent.right; spacing: 6
                        IconButton { icon: "minus"; iconSize: 12; implicitWidth: 28; implicitHeight: 28; radius: 9; restColor: Theme.alpha(Theme.text, 0.07); onClicked: Day.habit(h.modelData.id, { add: -h.modelData.step }) }
                        Field { width: 62; height: 28; number: true; hint: "–"; text: h.modelData.value === null ? "" : +h.modelData.value.toFixed(1); input.horizontalAlignment: TextInput.AlignHCenter
                            onAccepted: { const v = parseFloat(text.replace(",", ".")); Day.habit(h.modelData.id, isNaN(v) ? { clear: true } : { set: v }) } }
                        IconButton { icon: "plus"; iconSize: 12; implicitWidth: 28; implicitHeight: 28; radius: 9; restColor: Theme.alpha(Theme.text, 0.07); onClicked: Day.habit(h.modelData.id, { add: h.modelData.step }) }
                    }
                }
                IconButton { visible: over.hovered; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } icon: "x"; iconSize: 10; implicitWidth: 24; implicitHeight: 24; onClicked: Day.habit(h.modelData.id, { gone: true }) }
            }
        }
        Item { width: 1; height: 10 }
        Rectangle { width: parent.width; height: 1; color: Theme.border }
        Item { width: 1; height: 10 }
        // ── one more ──
        Row {
            id: form
            width: parent.width; spacing: 6
            property bool num: false
            function add() { const n = fName.text.trim(); if (!n) return; Day.habit("", { name: n, kind: num ? "num" : "yes", unit: num ? fUnit.text.trim() : "", goal: num && fGoal.text ? parseFloat(fGoal.text.replace(",", ".")) : null }); fName.text = fUnit.text = fGoal.text = "" }
            Field { id: fName; width: parent.width - kind.width - addBtn.width - (form.num ? 86 * 2 + 12 : 0) - 12; hint: "Track something of your own"; onAccepted: form.add() }
            Segmented { id: kind; size: 30; value: form.num; options: [{ value: false, label: "Yes / No" }, { value: true, label: "Number" }]; onSelected: v => form.num = v }
            Field { id: fUnit; visible: form.num; width: 86; hint: "Unit"; onAccepted: form.add() }
            Field { id: fGoal; visible: form.num; width: 86; number: true; hint: "Goal"; onAccepted: form.add() }
            Pill { id: addBtn; implicitHeight: 30; icon: "plus"; label: "Add"; onClicked: form.add() }
        }
        Item { width: 1; height: 8 }
        Flow {
            width: parent.width; spacing: 6
            Repeater {
                model: ["Read", "Meditate", "Medicine", "Study", "Journal", "No phone in bed", "Brush twice", "Coffee"].filter(n => !page.habits.some(h => h.name.toLowerCase() === n.toLowerCase()))
                Pill { required property string modelData; implicitHeight: 26; icon: "plus"; iconSize: 10; label: modelData; onClicked: Day.habit("", modelData === "Coffee" ? { name: modelData, kind: "num", unit: "cups" } : { name: modelData, kind: "yes" }) }
            }
        }
    }
}
