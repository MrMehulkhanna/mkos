pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// Your day: tasks in time slots, what is done, what you ate. Kept by the
// backend (src/core/plan.py) on this PC; here is what the pages show of it.
Singleton {
    id: root
    property var view: ({ day: "", today: "", now: 0, items: [], left: [], marks: {}, clashes: [], streak: 0, food: { list: [], protein: 0, fibre: 0, kcal: 0, nokcal: 0, junk: { today: 0, kcal: 0, week: 0, week_kcal: 0 }, goal: { protein: 50, fibre: 28, kcal: 0 } }, habits: [], week: null, draft: null, settings: {} })
    property string day: ""                       // on screen; empty: today
    property string tab: "tasks"                  // tasks, food, habits, week, setup
    property string reply: ""
    property bool looking: false                  // a photo is being looked at
    readonly property string shownDay: view.day || ""
    property bool busy: false
    property string problem: ""
    property var question: null                   // what is asked right now
    property string asking: ""                    // the question the next sentence answers
    property var removed: null                    // the last task taken off, for Undo
    property bool talk: false                     // open with the microphone on

    readonly property var items: view.items || []
    readonly property int done: items.filter(i => i.done_at).length
    readonly property bool isToday: view.day === view.today
    readonly property var next: isToday ? items.find(i => !i.done_at && i.start !== null && i.start + i.mins > now) || null : null
    readonly property int now: clock.date.getHours() * 60 + clock.date.getMinutes()
    SystemClock { id: clock; precision: SystemClock.Minutes; onDateChanged: if (Qt.formatDate(date, "yyyy-MM-dd") !== root.view.today) root.refresh() }

    function time(m) {
        if (m === null || m === undefined) return "any time"
        const h = Math.floor(m / 60), mm = String(m % 60).padStart(2, "0")
        return Settings.clock24h ? h + ":" + mm : (h % 12 || 12) + ":" + mm + (h < 12 ? " AM" : " PM")
    }
    function long(mins) { return mins < 60 ? mins + " min" : Math.floor(mins / 60) + " h" + (mins % 60 ? " " + mins % 60 : "") }

    // ── talking to the backend ─────────────────────────────────────────
    Component {
        id: request
        Process {
            id: rq
            property var then: null
            running: true
            stdout: StdioCollector { id: out }
            onExited: {
                let r = null; try { r = JSON.parse(out.text) } catch (e) {}
                root.problem = r && !r.detail ? "" : r && r.detail ? String(r.detail) : "The assistant is off. Turn it on in Control Center."
                if (r && !r.detail && rq.then) rq.then(r)
                root.busy = false; root.looking = false
                rq.destroy()
            }
        }
    }
    function call(method, path, body, then) {
        const cmd = ["curl", "-s", "-m", "120", "-H", Aios.authHeader, "-X", method, Aios.base + path]
        request.createObject(root, { command: body ? cmd.concat(["-H", "Content-Type: application/json", "-d", JSON.stringify(body)]) : cmd, then: then })
    }
    function show(v) { if (v && v.items && (v.day === (day || v.today) || !view.day)) view = v }
    function refresh() { if (Aios.token) call("GET", "/api/plan" + (day ? "?day=" + day : ""), null, show) }
    function toggle() { if (Shell.overlay === "day") Shell.closeAll(); else open("") }
    function go(d) { day = d === view.today ? "" : d; reply = ""; asking = ""; removed = null; refresh() }
    function say(text) {
        busy = true; reply = ""; removed = null
        call("POST", "/api/plan/say", { text: text, day: day, asking: asking }, r => { reply = r.reply; if (!r.again) asking = ""; show(r.view) })
    }
    function change(id, what) { call("POST", "/api/plan/task", Object.assign({ id: id }, what), () => refresh()) }
    function remove(i) { removed = i; change(i.id, { gone: true }) }
    function undo() { if (removed) change(removed.id, { gone: false }); removed = null }
    function mend() { busy = true; call("POST", "/api/plan/mend", null, r => { reply = r.reply; day = ""; show(r.view) }) }
    function carry() { busy = true; call("POST", "/api/plan/carry", null, r => { reply = r.reply; day = ""; show(r.view) }) }
    function set(what) { call("POST", "/api/plan/settings", what, () => refresh()) }
    function habit(id, what) { call("POST", "/api/plan/habit", Object.assign({ id: id, day: shownDay }, what), show) }
    function eat(items, seen) { call("POST", "/api/plan/food", { day: shownDay, items: items, seen: !!seen }, show) }
    function junk(id, on) { call("POST", "/api/plan/food/" + id, { junk: on, day: shownDay }, show) }
    function total(kcal) { busy = true; call("POST", "/api/plan/total?day=" + shownDay, { name: "total", kcal: kcal }, r => { reply = r.reply; show(r.view) }) }
    function correct(items) { call("POST", "/api/plan/draft", { items: items }, r => { view = Object.assign({}, view, { draft: r.draft }) }) }      // so “add it” means the corrected list

    // ── a photo of the meal ──
    // The file dialog and the screen selection open underneath a full-screen page: it steps aside while they run.
    function photo(how) {
        if (chooser.running || looking) return
        const back = Shell.overlay === "day"
        chooser.command = ["bash", "-c", (back ? "sleep 0.45; " : "") + "exec mkos-chat-image " + how]
        if (how !== "paste") Shell.closeAll()
        chooser.running = true
    }
    function look(paths) {
        const all = paths.map(p => p.trim().replace(/^file:\/\//, "")).filter(p => /\.(png|jpe?g|webp|gif|bmp|heic|avif)$/i.test(p)).slice(0, 4)
        if (!all.length) { if (paths.length) problem = "That is not a picture."; return }
        tab = "food"; looking = true; busy = true; reply = ""; removed = null
        call("POST", "/api/plan/photo", { images: all, day: shownDay }, r => { reply = r.view.draft ? "" : r.reply; show(r.view) })
    }
    Process {
        id: chooser
        stdout: StdioCollector { id: chosen }
        onExited: {
            if (Shell.overlay !== "day") Shell.open("day")            // the day on screen stays the one it was
            const all = chosen.text.split("\n").filter(l => l.trim())
            if (all.length) root.look(all)
        }
    }
    function uneat(id) { call("DELETE", "/api/plan/food/" + id + (day ? "?day=" + day : ""), null, show) }
    // q: the question to answer there. It is set before the page opens, and forgotten when the page closes.
    function open(d, q) {
        day = d && d !== view.today ? d : ""; problem = ""; removed = null
        asking = q ? q.key : ""; reply = q ? q.title : ""; talk = !!q
        refresh(); Shell.open("day")
    }
    Connections { target: Shell; function onOverlayChanged() { if (Shell.overlay !== "day") { root.asking = ""; root.talk = false } } }

    // ── questions ──────────────────────────────────────────────────────
    function ask(q) {
        refresh()
        if (Notifs.dnd) return
        question = q
        if (q.speak) call("POST", "/api/plan/speak", { text: q.say }, null)
    }
    // answered on the card itself: the reply takes its place for a moment
    function quick(q, text) { call("POST", "/api/plan/say", { text: text, asking: q.key }, r => { question = { key: "", title: r.reply, text: "", buttons: [], brief: true }; show(r.view) }) }
    function answer(how) {
        const q = question; question = null
        if (!q) return
        if (how === "done") call("POST", "/api/plan/say", { text: "yes", asking: q.key }, r => show(r.view))
        else if (how === "later") call("POST", "/api/plan/say", { text: "not yet", asking: q.key }, r => show(r.view))
        else if (how === "defer") quick(q, "move the rest to tomorrow")
        else if (how === "bedok") quick(q, "yes")
        else if (how === "bedlate") quick(q, "30 minutes later")
        else if (how === "answer") open("", q)
        else if (how === "open") { if (q.tab) tab = q.tab; open("") }
    }
    IpcHandler {
        target: "day"
        function ask(json: string): void { try { root.ask(JSON.parse(json)) } catch (e) {} }
        function open(date: string): void { root.open(date === "today" ? "" : date) }
        function refresh(): void { root.refresh() }
        function toggle(): void { root.toggle() }
        function page(tab: string): void { root.tab = tab; root.open("") }
        function photo(): void { root.tab = "food"; root.day = ""; root.refresh(); root.photo("pick") }
    }
    Connections { target: Aios; function onOnlineChanged() { if (Aios.online) root.refresh() } }
}
