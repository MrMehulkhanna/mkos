import QtQuick
import "root:/Config"
import "root:/Services"

// Monday to Sunday, one number a day, and the sum.
Flickable {
    id: page
    contentHeight: col.implicitHeight + 8; clip: true; boundsBehavior: Flickable.StopAtBounds
    readonly property var w: Day.view.week
    readonly property real cell: (width - 130 - 92) / 7
    function sum(a) { return a.reduce((x, y) => x + (y || 0), 0) }
    function mean(a) { const b = a.filter(v => v); return b.length ? Math.round(sum(b) / b.length) + " a day" : "–" }
    readonly property var rows: !w ? [] : [
        { name: "Tasks done", values: w.tasks.map(t => t ? t[0] + "/" + t[1] : ""), good: w.tasks.map(t => !!t && t[0] === t[1]), sum: sum(w.tasks.map(t => t ? t[0] : 0)) + " of " + sum(w.tasks.map(t => t ? t[1] : 0)) },
        { name: "Calories", values: w.kcal.map(v => v || ""), sum: mean(w.kcal) },
        { name: "Protein, g", values: w.protein.map(v => v || ""), good: w.protein.map(v => v >= Day.view.food.goal.protein), sum: mean(w.protein) },
        { name: "Fibre, g", values: w.fibre.map(v => v || ""), good: w.fibre.map(v => v >= Day.view.food.goal.fibre), sum: mean(w.fibre) },
        { name: "Junk food", values: w.junk.map(v => v === null ? "" : v), sum: sum(w.junk) + (sum(w.junk_kcal) ? " · " + sum(w.junk_kcal) + " kcal" : "") }
    ].concat((Day.view.habits || []).map(h => ({ name: h.name + (h.unit ? ", " + h.unit : ""), values: h.week.map(v => v === null ? "" : h.kind === "yes" ? (v ? "yes" : "no") : +v.toFixed(1)), good: h.days, sum: h.kind === "yes" ? sum(h.week) + (sum(h.week) === 1 ? " day" : " days") : +sum(h.week).toFixed(1) + " in all" })))
    component Label: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight; font.features: { "tnum": 1 } }

    Column {
        id: col
        width: page.width; spacing: 0
        Row {
            height: 34
            Item { width: 130; height: 1 }
            Repeater {
                model: page.w ? page.w.days : []
                Rectangle {
                    id: head
                    required property string modelData
                    required property int index
                    width: page.cell; height: 28; radius: 9; color: modelData === Day.view.day ? Theme.alpha(Theme.accent, 0.18) : headMa.containsMouse ? Theme.hover : "transparent"
                    Label { anchors.centerIn: parent; text: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][head.index] + " " + parseInt(head.modelData.slice(8)); color: head.modelData === Day.view.today ? Theme.accent : Theme.text2; font.weight: Font.Medium }
                    MouseArea { id: headMa; anchors.fill: parent; hoverEnabled: true; onClicked: Day.go(head.modelData) }
                }
            }
            Label { width: 92; height: 28; horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter; text: "Week" }
        }
        Repeater {
            model: page.rows
            Rectangle {
                id: line
                required property var modelData
                width: col.width; height: 36; color: "transparent"
                Rectangle { width: parent.width; height: 1; color: Theme.border }
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    Label { width: 130; text: line.modelData.name; color: Theme.text; font.pixelSize: Theme.fontSm }
                    Repeater {
                        model: line.modelData.values
                        Label { required property var modelData; required property int index; width: page.cell; horizontalAlignment: Text.AlignHCenter; font.pixelSize: Theme.fontSm
                            text: modelData === "" ? "·" : modelData; color: line.modelData.good && line.modelData.good[index] ? Theme.green : modelData === "" ? Theme.muted : Theme.text }
                    }
                    Label { width: 92; horizontalAlignment: Text.AlignRight; text: line.modelData.sum }
                }
            }
        }
    }
}
