import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"
import "root:/Services"
import "root:/components"

// Spotlight-style launcher. Type to find apps, files, settings, wallpapers and
// actions; ">" runs a PC command through the AI permission gate; "?" or no
// match asks the AI.
OverlayWindow {
    id: win
    name: "launcher"
    // Apps are found one by one while the desktop starts. Filling the tiles each time took 150 MB.
    property bool wanted: false
    onOpened: { wanted = true; input.text = Shell.launcherPrefill; Shell.launcherPrefill = ""; list.currentIndex = 0; input.forceActiveFocus() }

    readonly property var actions: [
        { name: "Settings",     hint: "Open shell settings",  icon: "gear",  run: () => Shell.open("settings") },
        { name: "Overview",     hint: "Every workspace at once", icon: "layers", run: () => Shell.open("ws") },
        { name: "Today",        hint: "Your day: tasks, timetable, protein and fibre", icon: "check", run: () => Day.open("") },
        { name: "Widgets",      hint: "Clock, calendar, weather, music", icon: "grid", run: () => Shell.open("widgets") },
        { name: "Control Center", hint: "Wi-Fi, sound, brightness", icon: "sliders", run: () => Shell.open("cc") },
        { name: "Touchpad tutorial", hint: "Volume, brightness and music on the touchpad", icon: "touchpad", run: () => Shell.open("padguide") },
        { name: "Game mode",    hint: Modes.game ? "On now, switch it off" : "No effects, no notifications", icon: "gamepad", run: () => Modes.toggleGame() },
        { name: "Battery saver", hint: Modes.saver ? "On now, switch it off" : "60 Hz, a still wallpaper, less power", icon: "leaf", run: () => Modes.toggleSaver() },
        { name: "Lock screen",  hint: "Asks for your password",             icon: "lock",  run: () => Power.lock() },
        { name: "Suspend",      hint: "Sleep now",            icon: "moon",  run: () => Power.suspend(), confirm: true },
        { name: "Reboot",       hint: "Restart the computer", icon: "refresh", run: () => Power.reboot(), confirm: true },
        { name: "Power off",    hint: "Shut down",            icon: "power", run: () => Power.poweroff(), confirm: true },
        { name: "Log out",      hint: "End this session",     icon: "user",  run: () => Power.logout(), confirm: true },
    ]

    property int _appRevision: 0
    Connections {
        target: DesktopEntries.applications
        function onValuesChanged() { win._appRevision++ }
    }

    // keywords/categories come back as QStringList, not strings — String() normalises
    // both (and null) so a single bad field can't throw and kill the whole filter.
    function norm(v) { return v == null ? "" : String(v).toLowerCase() }

    function score(entry, q) {
        const id = norm(entry.id).replace(/\.desktop$/, "")
        const n = norm(entry.name)
        const g = norm(entry.genericName)
        const cmd = norm(entry.execString)
        const cls = norm(entry.startupClass)
        const k = norm(entry.keywords) + " " + norm(entry.categories)
        const c = norm(entry.comment)

        if (id === q || n === q || cmd === q || cmd.startsWith(q + " ")) return 120
        if (id.startsWith(q) || n.startsWith(q) || cmd.startsWith(q)) return 100
        if (n.split(/\s+/).some(w => w.startsWith(q)) || id.split(/[-_.]/).some(w => w.startsWith(q))) return 80
        if (n.includes(q) || id.includes(q)) return 60
        if (cmd.includes(q) || cls.includes(q)) return 50
        if (g.includes(q) || k.includes(q)) return 30
        if (c.includes(q)) return 10
        return 0
    }

    // how well a page, action or wallpaper matches; apps score as in score()
    function near(name, q, begins, inside) {
        const n = name.toLowerCase()
        return n === q ? 118 : n.startsWith(q) ? begins : inside && n.includes(q) ? inside : 0
    }
    function openPage(id) { Shell.settingsSection = id; Shell.open("settings") }
    function found(q) {                 // everything that is not an app or a file
        const out = []
        const isApp = n => DesktopEntries.applications.values.some(e => e.name === n)     // listed as an app already
        for (const p of Shell.settingsPages) {
            if (p.id === "Wallpaper" && isApp("Wallpapers")) continue
            const s = near(p.id, q, 78, 55) || (p.words.split(" ").some(w => w.startsWith(q)) ? 50 : 0)
            if (s) out.push({ s, row: { kind: "action", action: { icon: p.icon, run: () => openPage(p.id) }, name: p.id, hint: "Settings" } })
        }
        for (const a of actions) {
            if (isApp(a.name)) continue
            const s = near(a.name, q, 79, 56)
            if (s) out.push({ s, row: { kind: "action", action: a, name: a.name, hint: a.hint } })
        }
        for (const [path, live] of Wallpaper.stillFiles.map(f => [f, false]).concat(Wallpaper.liveSupported ? Wallpaper.liveFiles.map(v => [v.path, true]) : [])) {
            const n = Wallpaper.niceName(path)
            const s = near(n, q, 45, 0) || (q.length > 3 && ("wallpaper " + n.toLowerCase()).startsWith(q) ? 45 : 0)
            if (s) out.push({ s, row: { kind: "action", action: { icon: "image", run: () => live ? Wallpaper.applyLive(path) : Wallpaper.apply(path) }, name: n, hint: live ? "Live wallpaper" : "Set as wallpaper" } })
        }
        return out
    }

    // ── files by name: your own folders only, a moment after the last key ──
    property var files: []              // [{ path, dir }]
    property string filesFor: ""        // the words they were found for
    Timer { id: fileWait; interval: 160; onTriggered: win.findFiles() }
    function findFiles() {
        if (mode !== "search" || query.length < 2 || Home.picking) return
        if (fileProc.running) { fileProc.running = false; fileWait.restart(); return }
        fileProc.words = query
        fileProc.running = true
    }
    Process {
        id: fileProc
        property string words: ""
        command: ["bash", "-c", `
            q=$(printf '%s' "$1" | sed 's/[][*?\\]/\\\\&/g'); dirs=()
            f="\${XDG_CONFIG_HOME:-$HOME/.config}/user-dirs.dirs"; [ -f "$f" ] && . "$f"
            for d in "\${XDG_DESKTOP_DIR:-$HOME/Desktop}" "\${XDG_DOCUMENTS_DIR:-$HOME/Documents}" "\${XDG_DOWNLOAD_DIR:-$HOME/Downloads}" \\
                     "\${XDG_PICTURES_DIR:-$HOME/Pictures}" "\${XDG_MUSIC_DIR:-$HOME/Music}" "\${XDG_VIDEOS_DIR:-$HOME/Videos}"; do
                [ -d "$d" ] && [ "$d" != "$HOME" ] && dirs+=("$d")
            done
            { find "$HOME" -maxdepth 1 -mindepth 1 ! -name '.*' -iname "*$q*" -printf '%T@\t%y\t%p\n'
              [ \${#dirs[@]} -gt 0 ] && timeout 2 find "\${dirs[@]}" -maxdepth 5 -mindepth 1 '(' -name '.*' -o -name node_modules ')' -prune -o -iname "*$q*" -printf '%T@\t%y\t%p\n'
            } 2>/dev/null | sort -rn | awk -F'\t' '!seen[$3]++' | head -6 | cut -f2-`, "launcher-files", words]
        stdout: StdioCollector {
            onStreamFinished: {
                if (fileProc.words !== win.query) return
                const was = win.results[list.currentIndex], moved = list.currentIndex > 0
                win.files = this.text.split("\n").filter(l => l).map(l => { const [y, path] = l.split("\t"); return { path, dir: y === "d" } })
                win.filesFor = fileProc.words
                // rows came in between: stay on the one that was chosen
                if (moved && was) list.currentIndex = Math.max(0, win.results.findIndex(r => r.kind === was.kind && r.name === was.name))
            }
        }
    }

    readonly property int across: 6
    readonly property bool tiles: mode === "search" && !query
    readonly property int apps: results.filter(r => r.kind === "app").length
    function step(dx, dy) {                 // over the tiles: apps in rows, the four places below them
        let i = list.currentIndex
        if (dx) i += dx
        else if (dy > 0) i = i >= apps ? i : i + across < apps ? i + across : apps + Math.min(3, Math.floor(i % across / across * 4))
        else i = i >= apps ? Math.max(0, apps - across + Math.round((i - apps) / 4 * across)) : i >= across ? i - across : i
        list.currentIndex = Math.max(0, Math.min(results.length - 1, i))
    }
    readonly property int room: Math.max(6, Math.floor((height * 0.8 - 160) / 48))      // rows that fit on the screen
    readonly property string query: input.text.trim()
    readonly property string mode: query.startsWith(">") ? "control" : query.startsWith("?") ? "ask" : "search"
    readonly property var results: {
        const _rev = win._appRevision
        if (mode !== "search" || !wanted) return []
        const q = query.toLowerCase()
        const apps = DesktopEntries.applications.values.filter(e => !e.noDisplay && e.name)
        let rows = []
        if (!q) {
            // nothing typed: what you use, then what is in the dock, then MKOS's own apps, then the alphabet
            const pins = Settings.dockFavorites.map(f => norm(f).replace(/\.desktop$/, ""))
            const worth = e => { const id = norm(e.id).replace(/\.desktop$/, ""); return Shell.useOf(String(e.id).replace(/\.desktop$/, "")) * 1000 + (pins.includes(id) ? 100 - pins.indexOf(id) : 0) + (own.includes(id) ? 20 - own.indexOf(id) : 0) - (/settings|system/.test(norm(e.categories)) ? 1 : 0) }
            const places = ["Control Center", "Overview", "Widgets", "Settings"], own = ["mkos-assistant", "mkos-store", "mkos-wallpapers", "mkos-tasks", "mkos-update", "mkos-share"]
            return apps.filter(e => Home.picking || !places.includes(e.name)).map(e => ({ w: worth(e), e })).sort((a, b) => b.w - a.w || a.e.name.localeCompare(b.e.name)).slice(0, across * 2)
                .map(x => ({ kind: "app", entry: x.e, name: x.e.name, hint: "" }))
                .concat(Home.picking ? [] : places.map(n => { const a = actions.find(x => x.name === n); return { kind: "action", action: a, name: a.name, hint: a.hint } }))
        } else {
            const scored = apps.map(e => ({ s: score(e, q), e })).filter(x => x.s > 0).sort((a, b) => b.s - a.s || a.e.name.localeCompare(b.e.name))
            const hits = scored.slice(0, 7).map(x => ({ s: x.s, row: { kind: "app", entry: x.e, name: x.e.name, hint: x.e.genericName || x.e.comment || "" } }))
            if (Home.picking) return hits.map(x => x.row)
            rows = hits.concat(found(q)).map((x, i) => ({ s: x.s, i, row: x.row })).sort((a, b) => b.s - a.s || a.i - b.i).slice(0, Math.min(7, room - 3)).map(x => x.row)
            const none = rows.length === 0
            if (filesFor === query)
                for (const f of files.slice(0, Math.max(0, Math.min(none ? 6 : 3, room - 4 - rows.length))))
                    rows.push({ kind: "file", path: f.path, dir: f.dir, name: f.path.split("/").pop(), hint: f.path.replace(/\/[^/]*$/, "").replace(Quickshell.env("HOME"), "~") })
            if (!hits.length && query.length > 2) rows.push({ kind: "action", action: { icon: "download", run: () => { Shell.open("store"); Store.show("search", query) } }, name: "Get an app: " + query, hint: "In the App Store" })
            rows.push({ kind: "web", name: "Search the web: " + query, hint: "Google, in your browser" })
            // nothing by that name: it may be a command
            if (none) rows.push({ kind: "run", name: "Run: " + query, hint: "As a command", cmd: query })
            rows.push({ kind: "ask", name: "Ask: " + query, hint: "Send to " + (Aios.selectedInfo ? Aios.selectedInfo.label : "the assistant") })
            rows.push({ kind: "control", name: "Do it: " + query, hint: "The assistant does it on this PC, and asks before anything risky" })
        }
        // by kind, the best match and its kind first
        const kind = r => r.kind === "app" ? "Apps" : r.kind === "file" ? "Files" : r.kind === "action" ? (r.hint === "Settings" ? "Settings" : /wallpaper/i.test(r.hint) ? "Wallpapers" : "Actions") : "More"
        const order = [...new Set(rows.map(kind))]
        rows = order.reduce((all, k) => all.concat(rows.filter(r => kind(r) === k).map((r, i) => Object.assign(r, { head: i ? "" : k }))), [])
        return rows
    }

    property int confirmIndex: -1

    function activate(i) {
        const r = results[i]
        if (Home.picking) {                         // opened from the home screen to choose an app for it
            if (r && r.kind === "app") { Home.add("app", r.entry.id); Shell.closeAll() }
            return
        }
        if (!r) {
            if (mode === "control") { Aios.control(query.slice(1)); Shell.open("ai") }
            else if (mode === "ask") { Aios.send(query.slice(1)); Shell.open("ai") }
            else if (query.length > 0) {
                Quickshell.execDetached(["bash", "-lc", `gtk-launch "${query}" 2>/dev/null || exec ${query} &`])
                Shell.closeAll()
            }
            return
        }
        if (r.kind === "app") {
            Shell.closeAll()                            // first: some of them open a window of their own
            try {
                if (r.entry) Shell.start(r.entry)
                else Quickshell.execDetached(["bash", "-lc", `gtk-launch "${r.name}" 2>/dev/null || exec "${r.name}" &`])
            } catch (e) {
                Quickshell.execDetached(["bash", "-lc", `gtk-launch "${r.name}" 2>/dev/null || exec "${r.name}" &`])
            }
        }
        else if (r.kind === "run") {
            Quickshell.execDetached(["bash", "-lc", `gtk-launch "${r.cmd}" 2>/dev/null || exec ${r.cmd} &`])
            Shell.closeAll()
        }
        else if (r.kind === "action") {
            if (r.action.confirm && confirmIndex !== i) { confirmIndex = i; return }
            Shell.closeAll(); r.action.run()            // in this order: some of them open a window of their own
        }
        else if (r.kind === "file") { Quickshell.execDetached(["xdg-open", r.path]); Shell.closeAll() }
        else if (r.kind === "web") { Shell.run("xdg-open 'https://www.google.com/search?q=" + encodeURIComponent(query).replace(/'/g, "%27") + "'"); Shell.closeAll() }
        else if (r.kind === "ask") { Aios.send(query); Shell.open("ai") }
        else if (r.kind === "control") { Aios.control(query); Shell.open("ai") }
    }
    onQueryChanged: { confirmIndex = -1; list.currentIndex = 0; fileWait.restart() }

    Glass {

        elevation: 3
        id: card
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.16
        width: Math.min(560, parent.width - 80)
        height: 52 + (win.tiles ? board.height + 28 : list.count ? list.contentHeight + 17 : win.mode !== "search" ? 64 : 0)
        radius: Theme.radiusXl
        color: Theme.glassStrong
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.94
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
        Behavior on height { NumberAnimation { duration: Theme.fast; easing.type: Theme.easeMove } }

        MouseArea { anchors.fill: parent }   // swallow clicks so backdrop doesn't close

        // search field
        Item {
            id: field
            anchors { top: parent.top; left: parent.left; right: parent.right }
            height: 52
            Icon {
                id: fieldIcon
                anchors { left: parent.left; leftMargin: 20; verticalCenter: parent.verticalCenter }
                name: win.mode === "control" ? "terminal" : win.mode === "ask" ? "sparkle" : "search"
                size: 17; color: win.mode === "search" ? Theme.text2 : Theme.accent
            }
            TextInput {
                id: input
                anchors { left: fieldIcon.right; leftMargin: 14; right: hintTxt.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                color: Theme.text
                font.family: Theme.font; font.pixelSize: 16; font.weight: Font.Normal
                selectionColor: Theme.alpha(Theme.accent, 0.4)
                clip: true
                Text {
                    anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                    visible: !input.text
                    text: Home.picking ? "Which app goes on the home screen?" : "Search apps, files and settings"
                    color: Theme.muted; font: input.font
                }
                Keys.onRightPressed: e => { if (win.tiles) win.step(1, 0); else e.accepted = false }
                Keys.onLeftPressed: e => { if (win.tiles) win.step(-1, 0); else e.accepted = false }
                Keys.onDownPressed: if (win.tiles) win.step(0, 1); else list.currentIndex = Math.min(list.count - 1, list.currentIndex + 1)
                Keys.onUpPressed: if (win.tiles) win.step(0, -1); else list.currentIndex = Math.max(0, list.currentIndex - 1)
                Keys.onReturnPressed: win.activate(list.currentIndex)
                Keys.onEnterPressed: win.activate(list.currentIndex)
                Keys.onTabPressed: list.currentIndex = (list.currentIndex + 1) % Math.max(1, list.count)
                Keys.onEscapePressed: Shell.closeAll()
            }
            Text {
                id: hintTxt
                anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter }
                text: Home.picking ? "" : win.mode === "control" ? "Enter to do it" : win.mode === "ask" ? "Enter to ask" : win.query ? "" : ">  do     ?  ask"
                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
            }
        }
        Rectangle {
            anchors { top: field.bottom; left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 16 }
            height: 1; color: Theme.border; visible: list.count > 0 || win.mode !== "search"
        }

        // direct-mode hint row
        Item {
            anchors { top: field.bottom; left: parent.left; right: parent.right; margins: 8 }
            height: 48; visible: win.mode !== "search"
            Row {
                anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
                spacing: 12
                Icon { name: win.mode === "control" ? "terminal" : "sparkle"; size: 16; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    text: win.mode === "control"
                        ? "The assistant does it on this PC, and asks before anything risky."
                        : "Sent to " + (Aios.selectedInfo ? Aios.selectedInfo.label : "the selected model") + ", on this PC unless you chose an online one."
                    color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }

        // ── nothing typed yet: your apps, and four places to go ──
        Column {
            id: board
            visible: win.tiles
            anchors { top: field.bottom; topMargin: 15; left: parent.left; leftMargin: 14; right: parent.right; rightMargin: 14 }
            spacing: 14
            Grid {
                columns: win.across
                Repeater {
                    model: win.tiles ? win.results.slice(0, win.apps) : []
                    Rectangle {
                        id: tile
                        required property var modelData
                        required property int index
                        readonly property bool on: index === list.currentIndex
                        width: board.width / win.across; height: 84; radius: 14
                        color: on ? Theme.alpha(Theme.accent, 0.16) : "transparent"
                        AppIcon {
                            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 }
                            size: 42; name: tile.modelData.name; icon: tile.modelData.entry ? tile.modelData.entry.icon : ""
                            scale: tileMa.pressed ? 0.93 : 1
                            Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        }
                        Text {
                            anchors { left: parent.left; right: parent.right; margins: 7; bottom: parent.bottom; bottomMargin: 9 }
                            text: tile.modelData.name; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                            color: tile.on ? Theme.text : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Medium
                        }
                        MouseArea {
                            id: tileMa
                            anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton
                            onPositionChanged: list.currentIndex = tile.index       // not onEntered: the panel opening under a resting pointer chooses nothing
                            onClicked: m => { if (m.button === Qt.LeftButton) win.activate(tile.index); else { Home.add("app", tile.modelData.entry.id); Shell.closeAll() } }
                        }
                    }
                }
            }
            Row {
                visible: !Home.picking
                spacing: 8
                Repeater {
                    model: win.tiles ? win.results.slice(win.apps) : []
                    Rectangle {
                        id: place
                        required property var modelData
                        required property int index
                        readonly property bool on: index + win.apps === list.currentIndex
                        width: (board.width - 24) / 4; height: 34; radius: 11
                        color: on ? Theme.alpha(Theme.accent, 0.2) : Theme.alpha(Theme.text, 0.05)
                        Row {
                            anchors.centerIn: parent; spacing: 9
                            Icon { name: place.modelData.action ? place.modelData.action.icon : "grid"; size: 14; color: place.on ? Theme.accent : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: place.modelData.name; color: Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                        }
                        MouseArea { anchors.fill: parent; hoverEnabled: true; onPositionChanged: list.currentIndex = place.index + win.apps; onClicked: win.activate(place.index + win.apps) }
                    }
                }
            }
        }

        ListView {
            id: list
            anchors { top: field.bottom; left: parent.left; right: parent.right; margins: 8; topMargin: 9 }
            height: contentHeight
            model: win.results
            interactive: false
            visible: !win.tiles
            clip: true
            highlightMoveDuration: Theme.fast
            delegate: Rectangle {
                required property var modelData
                required property int index
                id: line
                readonly property string head: modelData.head || ""
                width: list.width; height: 42 + (head ? 24 : 0)
                color: "transparent"
                Text {
                    visible: line.head !== ""
                    x: 14; y: index ? 9 : 5
                    text: line.head; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold
                }
                Rectangle {
                    anchors.fill: hit; radius: 11
                    color: index === list.currentIndex ? Theme.alpha(Theme.accent, 0.18) : rowMa.containsMouse ? Theme.hover : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.fast } }
                }
                Item { id: hit; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 42 }
                Row {
                    anchors { left: parent.left; leftMargin: 10; verticalCenter: hit.verticalCenter }
                    spacing: 13
                    Item {
                        width: 28; height: 28; anchors.verticalCenter: parent.verticalCenter
                        AppIcon { visible: modelData.kind === "app"; size: 28; name: modelData.name; icon: modelData.kind === "app" ? modelData.entry.icon : "" }
                        Rectangle {
                            visible: modelData.kind !== "app"
                            anchors.fill: parent; radius: 8; color: Theme.alpha(Theme.accent, 0.14)
                            Icon {
                                anchors.centerIn: parent
                                name: modelData.kind === "ask" ? "sparkle" : modelData.kind === "control" ? "bolt" : modelData.kind === "web" ? "search" : modelData.kind === "file" ? (modelData.dir ? "folder" : "file") : modelData.kind === "run" ? "terminal" : (modelData.action ? modelData.action.icon : "grid")
                                size: 14; color: Theme.accent
                            }
                        }
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 0
                        Text {
                            text: modelData.name
                            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Medium
                            elide: Text.ElideRight; width: list.width - 140
                        }
                        Text {
                            visible: text.length > 0
                            text: modelData.hint
                            color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                            elide: Text.ElideRight; width: list.width - 140
                        }
                    }
                }
                Text {
                    anchors { right: parent.right; rightMargin: 14; verticalCenter: hit.verticalCenter }
                    text: win.confirmIndex === index ? "Enter again to confirm" : rowMa.containsMouse && modelData.kind === "app" && !Home.picking ? "right-click: home screen" : index === list.currentIndex ? "↵" : ""
                    color: win.confirmIndex === index ? Theme.yellow : Theme.muted
                    font.family: Theme.font; font.pixelSize: Theme.fontXs
                }
                MouseArea {
                    id: rowMa
                    anchors.fill: hit; hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onEntered: list.currentIndex = index
                    onClicked: m => {
                        if (m.button === Qt.LeftButton) win.activate(index)
                        else if (modelData.kind === "app") { Home.add("app", modelData.entry.id); Shell.closeAll() }     // right-click: onto the home screen
                    }
                }
            }
        }
    }
}
