import QtQuick
import "root:/Config"
import "root:/Services"
import "root:/components"

// What you ate: from a sentence, a photo you have checked, or your own numbers.
Flickable {
    id: page
    readonly property var food: Day.view.food
    readonly property var junk: food.junk
    contentHeight: col.implicitHeight + 8; clip: true; boundsBehavior: Flickable.StopAtBounds
    component Label: Text { color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight }
    component Pill: IconButton { implicitHeight: 28; padding: 11; radius: 9; iconSize: 12; weight: Font.Medium; restColor: Theme.alpha(Theme.text, 0.07); icon: "" }
    function n(t) { const v = parseFloat(String(t).replace(",", ".")); return isNaN(v) ? null : v }

    // ── the list from a photo, until you say yes ──
    property var seen: []
    readonly property var draft: Day.view.draft
    onDraftChanged: seen = draft ? draft.items.map(x => { const g = /about (\d+) g/.exec(x.amount); return Object.assign({ grams: g ? +g[1] : 0 }, x) }) : []
    function weigh(i, grams) {                    // another weight: its numbers follow
        const x = seen[i]; if (!x.grams || !grams || grams === x.grams) return
        const k = grams / x.grams, all = seen.slice()
        all[i] = Object.assign({}, x, { grams: grams, protein: x.protein * k, fibre: x.fibre * k, kcal: x.kcal * k, amount: "about " + grams + " g" })
        fix(all)
    }
    function plain(all) { return all.map(x => ({ name: x.name, amount: x.amount, protein: x.protein, fibre: x.fibre, kcal: x.kcal, junk: x.junk, est: x.est })) }
    function fix(all) { seen = all; Day.correct(plain(all)) }

    Column {
        id: col
        width: page.width; spacing: 10
        Rectangle {
            visible: Day.looking
            width: parent.width; height: 44; radius: 12; color: Theme.alpha(Theme.accent, 0.10)
            Text { anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter } text: "Looking at your photo, on this PC…"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm }
        }
        Rectangle {
            visible: page.seen.length > 0
            width: parent.width; height: seenCol.implicitHeight + 24; radius: 14; color: Theme.alpha(Theme.accent, 0.08); border.width: 1; border.color: Theme.alpha(Theme.accent, 0.28)
            Column {
                id: seenCol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 4
                Item {
                    width: parent.width; height: 20
                    Text { text: "In your photo"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                    Label { anchors.right: parent.right; text: "Amounts are a guess. Correct the weight if you know better." }
                }
                Repeater {
                    model: page.seen
                    Item {
                        id: guess
                        required property var modelData
                        required property int index
                        width: seenCol.width; height: 34
                        Column {
                            anchors { left: parent.left; right: gram.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            Text { width: parent.width; elide: Text.ElideRight; text: guess.modelData.name.charAt(0).toUpperCase() + guess.modelData.name.slice(1); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium }
                            Label { width: parent.width; font.pixelSize: 10; text: guess.modelData.amount + (guess.modelData.est ? "  ·  values estimated by the AI" : "") + (guess.modelData.junk ? "  ·  junk" : "") }
                        }
                        Field { id: gram; anchors { right: gramWord.left; rightMargin: 6; verticalCenter: parent.verticalCenter } width: 58; height: 26; number: true; text: guess.modelData.grams; input.horizontalAlignment: TextInput.AlignRight
                            onAccepted: page.weigh(guess.index, page.n(text)); input.onActiveFocusChanged: if (!input.activeFocus) page.weigh(guess.index, page.n(text)) }
                        Label { id: gramWord; anchors { right: nums.left; rightMargin: 12; verticalCenter: parent.verticalCenter } text: "g" }
                        Label { id: nums; anchors { right: off.left; rightMargin: 6; verticalCenter: parent.verticalCenter } width: 170; horizontalAlignment: Text.AlignRight; font.features: { "tnum": 1 }
                            text: Math.round(guess.modelData.protein) + " g protein · " + Math.round(guess.modelData.kcal) + " kcal" }
                        IconButton { id: off; anchors { right: parent.right; verticalCenter: parent.verticalCenter } icon: "x"; iconSize: 10; implicitWidth: 24; implicitHeight: 24; onClicked: { const a = page.seen.slice(); a.splice(guess.index, 1); page.fix(a) } }
                    }
                }
                Row {
                    topPadding: 6; spacing: 6
                    Pill { icon: "check"; label: Day.isToday ? "Add to today" : "Add to this day"; active: true; onClicked: { forceActiveFocus(); Day.eat(page.plain(page.seen), true) } }
                    Pill { label: "Not this"; onClicked: page.fix([]) }
                }
            }
        }

        Row {
            spacing: 6
            Pill { icon: "image"; label: "Photo of a meal"; onClicked: Day.photo("pick") }
            Pill { icon: "camera"; label: "From the screen"; onClicked: Day.photo("shot") }
        }

        // ── the list ──
        Label { visible: page.food.list.length === 0 && !page.seen.length && !Day.looking; width: parent.width; topPadding: 14; bottomPadding: 14; horizontalAlignment: Text.AlignHCenter; font.pixelSize: Theme.fontSm; text: "Nothing noted for this day. Write it above, take a photo, or fill in the numbers below." }
        Column {
            width: parent.width; spacing: 1; visible: page.food.list.length > 0
            Item {
                width: parent.width; height: 20
                Label { x: 8; text: "Food" }
                Label { anchors { right: parent.right; rightMargin: 262 } text: "Protein" }
                Label { anchors { right: parent.right; rightMargin: 202 } text: "Fibre" }
                Label { anchors { right: parent.right; rightMargin: 134 } text: "Calories" }
            }
            Repeater {
                model: page.food.list
                Rectangle {
                    id: meal
                    required property var modelData
                    width: col.width; height: 40; radius: 10; color: over.hovered ? Theme.alpha(Theme.text, 0.045) : "transparent"
                    HoverHandler { id: over }
                    component Num: Text { anchors.verticalCenter: parent.verticalCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.features: { "tnum": 1 } }
                    Column {
                        anchors { left: parent.left; leftMargin: 8; right: parent.right; rightMargin: 320; verticalCenter: parent.verticalCenter }
                        Text { width: parent.width; elide: Text.ElideRight; text: meal.modelData.name.charAt(0).toUpperCase() + meal.modelData.name.slice(1); color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium }
                        Label { width: parent.width; font.pixelSize: 10; text: Day.time(meal.modelData.at) + "  ·  " + meal.modelData.amount + (meal.modelData.est ? "  ·  estimated" : "") }
                    }
                    Num { anchors { right: parent.right; rightMargin: 262 } text: meal.modelData.bare ? "–" : Math.round(meal.modelData.protein) + " g" }
                    Num { anchors { right: parent.right; rightMargin: 202 } text: meal.modelData.bare ? "–" : Math.round(meal.modelData.fibre) + " g" }
                    Num { anchors { right: parent.right; rightMargin: 134 } text: meal.modelData.kcal === null ? "–" : Math.round(meal.modelData.kcal) }
                    IconButton {
                        visible: !!meal.modelData.junk || over.hovered
                        anchors { right: parent.right; rightMargin: 36; verticalCenter: parent.verticalCenter }
                        icon: ""; label: meal.modelData.junk ? "Junk" : "Junk?"; implicitHeight: 22; padding: 9; radius: 11; weight: Font.Medium
                        active: !!meal.modelData.junk; activeColor: Theme.yellow; restColor: Theme.alpha(Theme.text, 0.06); onClicked: Day.junk(meal.modelData.id, !meal.modelData.junk)
                    }
                    IconButton { visible: over.hovered; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter } icon: "x"; iconSize: 10; implicitWidth: 24; implicitHeight: 24; onClicked: Day.uneat(meal.modelData.id) }
                }
            }
            Rectangle { width: parent.width; height: 1; color: Theme.border }
            Item {
                width: parent.width; height: 34
                component Sum: Text { anchors.verticalCenter: parent.verticalCenter; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; font.features: { "tnum": 1 } }
                Sum { x: 8; text: "Total" }
                Sum { anchors { right: parent.right; rightMargin: 262 } text: Math.round(page.food.protein) + " g" }
                Sum { anchors { right: parent.right; rightMargin: 202 } text: Math.round(page.food.fibre) + " g" }
                Sum { anchors { right: parent.right; rightMargin: 134 } text: page.food.kcal + (page.food.nokcal ? " +" : "") }
            }
            Label { visible: page.food.nokcal > 0 || page.food.bare > 0; leftPadding: 8; font.pixelSize: 10; text: "A – is not known, so the real total is higher." }
        }

        // ── junk ──
        Rectangle {
            width: parent.width; height: 40; radius: 12; color: Theme.alpha(Theme.text, 0.035)
            Label { anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter } text: "Junk food"; color: Theme.text; font.pixelSize: Theme.fontSm; font.weight: Font.Medium }
            Label { anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } font.pixelSize: Theme.fontSm; font.features: { "tnum": 1 }
                text: "Today " + page.junk.today + (page.junk.kcal ? " (" + page.junk.kcal + " kcal)" : "") + "    This week " + page.junk.week + (page.junk.week_kcal ? " (" + page.junk.week_kcal + " kcal)" : "") }
        }

        // ── your own numbers: everything but the name may stay empty ──
        Row {
            id: form
            width: parent.width; spacing: 6
            property bool junk: false
            readonly property var kcal: page.n(fKcal.text)
            readonly property bool dayTotal: !fName.text.trim() && kcal !== null && !fProtein.text && !fFibre.text
            function add() {
                if (!fName.text.trim() && kcal === null && !fProtein.text) return
                const item = { name: fName.text.trim() || "Food", amount: "your number", protein: page.n(fProtein.text), fibre: page.n(fFibre.text), kcal: kcal }
                if (item.protein === null && item.fibre !== null) item.protein = 0
                if (junk) item.junk = true
                Day.eat([item]); clear()
            }
            function clear() { fName.text = fKcal.text = fProtein.text = fFibre.text = ""; junk = false }
            Field { id: fName; width: parent.width - 86 * 3 - junkBtn.width - addBtn.width - 5 * 6; hint: "Food, your own numbers"; onAccepted: form.add() }
            Field { id: fKcal; width: 86; number: true; hint: "Calories"; onAccepted: form.add() }
            Field { id: fProtein; width: 86; number: true; hint: "Protein g"; onAccepted: form.add() }
            Field { id: fFibre; width: 86; number: true; hint: "Fibre g"; onAccepted: form.add() }
            Pill { id: junkBtn; implicitHeight: 30; label: "Junk"; active: form.junk; activeColor: Theme.yellow; onClicked: form.junk = !form.junk }
            Pill { id: addBtn; implicitHeight: 30; label: "Add"; icon: "plus"; onClicked: form.add() }
        }
        Row {
            visible: form.dayTotal; spacing: 8
            Pill { label: "Set " + (form.kcal || 0) + " as the total of the day"; onClicked: { Day.total(form.kcal); form.clear() } }
        }
    }
}
