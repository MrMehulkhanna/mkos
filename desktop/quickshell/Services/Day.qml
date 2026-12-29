pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// Your day: tasks in time slots, what is done, what you ate. Kept by the
// backend (src/core/plan.py) on this PC; here is what the pages show of it.
Singleton {
    id: root
    property var view: ({ day: "", today: "", now: 0, items: [], left: [], marks: {}, clashes: [], streak: 0, food: { list: [], protein: 0, fibre: 0, kcal: 0, goal: { protein: 50, fibre: 28 } }, settings: {} })
    property string day: ""                       // on screen; empty: today
    property string reply: ""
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
                root.busy = false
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
    function go(d) { day = d === view.today ? "" : d; reply = ""; asking = ""; removed = null; refresh() }
    function say(text) {
        busy = true; reply = ""; removed = null
        call("POST", "/api/plan/say", { text: text, day: day, asking: asking }, r => { reply = r.reply; asking = ""; show(r.view) })
    }
    function change(id, what) { call("POST", "/api/plan/task", Object.assign({ id: id }, what), () => refresh()) }
    function remove(i) { removed = i; change(i.id, { gone: true }) }
    function undo() { if (removed) change(removed.id, { gone: false }); removed = null }
    function mend() { busy = true; call("POST", "/api/plan/mend", null, r => { reply = r.reply; day = ""; show(r.view) }) }
    function carry() { busy = true; call("POST", "/api/plan/carry", null, r => { reply = r.reply; day = ""; show(r.view) }) }
    function set(what) { call("POST", "/api/plan/settings", what, () => refresh()) }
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
    function answer(how) {
        const q = question; question = null
        if (!q) return
        if (how === "done") call("POST", "/api/plan/say", { text: "yes", asking: q.key }, r => show(r.view))
        else if (how === "later") call("POST", "/api/plan/say", { text: "not yet", asking: q.key }, r => show(r.view))
        else if (how === "answer") open("", q)
        else if (how === "open") open("")
    }
    IpcHandler {
        target: "day"
        function ask(json: string): void { try { root.ask(JSON.parse(json)) } catch (e) {} }
        function open(date: string): void { root.open(date === "today" ? "" : date) }
        function refresh(): void { root.refresh() }
    }
    Connections { target: Aios; function onOnlineChanged() { if (Aios.online) root.refresh() } }
}
