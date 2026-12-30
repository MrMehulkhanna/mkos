pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// The App Store: mkos-store does the work and talks to Flathub, this holds what the window shows.
// Nothing is asked of the internet until the window is opened.
Singleton {
    id: root

    property string view: "home"        // home | one of the categories | installed | search
    property string words: ""
    property var    list: []
    property string listError: ""
    property bool   listing: false

    property var    page: null          // the app that is open: from the list at first, then complete
    property var    plan: null          // what getting it would download
    property string pageError: ""

    property var    mine: []            // installed through the store
    property var    job: ({})           // { state, what, id, name, percent, text, error }
    property bool   live: false
    property double room: 0
    property int    oldParts: 0         // shared parts with an update
    property string error: ""
    property bool   looking: false      // for updates

    readonly property bool busy: job.state === "working"
    readonly property int  updates: mine.filter(a => a.update).length
    readonly property var categories: [
        { id: "home", name: "Discover", icon: "sparkle" }, { id: "audiovideo", name: "Music and video", icon: "play" }, { id: "game", name: "Games", icon: "gamepad" },
        { id: "graphics", name: "Pictures and design", icon: "image" }, { id: "office", name: "Office", icon: "file" }, { id: "network", name: "Internet", icon: "cloud" },
        { id: "education", name: "Learning", icon: "brain" }, { id: "development", name: "Programming", icon: "terminal" }, { id: "science", name: "Science", icon: "pulse" },
        { id: "utility", name: "Tools", icon: "wrench" }, { id: "system", name: "System", icon: "gear" } ]
    readonly property string title: view === "search" ? "Results for “" + words + "”" : view === "installed" ? "Installed" : (categories.find(c => c.id === view) || { name: "" }).name

    function size(b) { return b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : b >= 1e6 ? Math.round(b / 1e6) + " MB" : b > 0 ? "under 1 MB" : "" }
    function has(id) { return mine.some(a => a.id === id) }

    // ── asking mkos-store ──────────────────────────────────────────────
    // Each question is a process of its own; an answer that was overtaken by a newer question of its kind is dropped.
    property var _latest: ({})
    Component {
        id: question
        Process {
            id: asked
            property string kind
            property int number
            property var then
            stdout: StdioCollector {
                onStreamFinished: {
                    let r
                    try { r = JSON.parse(this.text) } catch (e) { r = { error: "The App Store is not complete yet. Run Update once." } }
                    if (root._latest[asked.kind] === asked.number && asked.then) asked.then(r)
                }
            }
            onExited: destroy(2000)
        }
    }
    function ask(kind, args, then) {
        _latest[kind] = (_latest[kind] || 0) + 1
        question.createObject(root, { kind: kind, number: _latest[kind], then: then, command: ["mkos-store"].concat(args), running: true })
    }

    function show(what, text) {
        page = null; view = what; words = text || ""; listError = ""; error = ""
        if (what === "installed") { _latest.list = (_latest.list || 0) + 1; listing = false; refresh(true); return }
        list = []; listing = true
        ask("list", what === "home" ? ["home"] : what === "search" ? ["search", words] : ["category", what], r => {
            listing = false; listError = r.error || ""; list = r.apps || []
        })
    }
    function look(app) {
        page = app; plan = null; pageError = ""; error = ""
        ask("page", ["app", app.id], r => { if (r.error) pageError = r.error; else page = Object.assign({}, app, r) })
        if (!has(app.id) && !busy) measure(app.id)
    }
    function measure(id) { plan = null; ask("plan", ["plan", id], r => plan = r) }
    function refresh(updatesToo) {
        if (updatesToo) looking = true
        ask("status", updatesToo ? ["status", "--updates"] : ["status"], r => {
            looking = false
            if (r.error) { error = r.error; return }
            const known = {}                        // a quick look does not know about updates: keep what is known
            for (const a of mine) known[a.id] = a.update
            mine = updatesToo ? r.apps : r.apps.map(a => Object.assign(a, { update: !!known[a.id] }))
            if (updatesToo) oldParts = r.runtimes || 0
            live = r.live; room = r.free; job = r.job || {}
        })
    }

    function act(args) {
        if (busy) return
        error = ""
        job = { state: "working", what: args[0], id: args[1] || "", name: page ? page.name : "", percent: 0, text: "Getting ready" }
        ask("act", args, r => { if (r.error) { error = r.error; job = {} } })
    }
    function install(id) { act(["install", id]) }
    function remove(id, data) { act(data ? ["remove", id, "--data"] : ["remove", id]) }
    function updateAll() { act(["update"]) }
    function cancel() { Quickshell.execDetached(["mkos-store", "cancel"]) }

    function entry(id) { return DesktopEntries.byId(id) || DesktopEntries.applications.values.find(e => String(e.id).replace(/\.desktop$/, "") === id) || null }
    function launch(id) {
        const e = entry(id)
        if (e) Shell.launch(e)
        else { Shell.closeAll(); Quickshell.execDetached(["flatpak", "run", id]) }
    }

    IpcHandler {
        target: "store"
        function search(words: string): void { Shell.open("store"); root.show("search", words) }
        function page(id: string): void { Shell.open("store"); root.look({ id: id, name: id.split(".").pop() }) }
        function launch(id: string): void { root.launch(id) }
        function knows(id: string): string { const e = root.entry(id); return e ? e.name : "" }      // is it in the launcher?
        function picture(id: string): string { const e = root.entry(id); return e ? Icons.of(e.icon) : "" }
    }

    // what the work is doing: it runs in a service of its own and writes that down
    Timer { interval: 600; repeat: true; running: root.busy; onTriggered: jobFile.reload() }
    FileView {
        id: jobFile
        path: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/mkos/store.json"
        printErrors: false
        onLoaded: {
            let j
            try { j = JSON.parse(text()) } catch (e) { return }
            if (!root.busy) return
            // still the last job's words, from before this one began
            if (j.what !== root.job.what || (root.job.id && j.id !== root.job.id)) return
            if (j.state === "working" && Date.now() / 1000 - j.at > 25) { root.refresh(false); return }     // silent for long: is it still there?
            const was = root.job
            root.job = j
            if (j.state !== "working") {
                Icons.look()
                root.refresh(false)
                if (j.state === "done" && j.what === "update") { root.mine = root.mine.map(a => Object.assign({}, a, { update: false })); root.oldParts = 0 }
                if (j.state !== "done" && root.page && root.page.id === j.id && !root.has(j.id)) root.measure(j.id)
            }
        }
    }
}
