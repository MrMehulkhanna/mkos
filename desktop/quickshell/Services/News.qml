pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "root:/Config"

// What is new in MKOS, as slides (news/news.json, one entry per version that has something to show).
//
// While an update runs, its own slides are already there: the updater puts them in /var/lib/mkos/news
// before anything else changes. When it is done it writes updated.json there: from which entry to which
// one this PC went. The shell that starts after it shows those slides once.
Singleton {
    id: root

    readonly property string sent: "/var/lib/mkos/news"
    property var own: []                // the releases this shell came with, newest first
    property var fresh: []              // the ones a running update brought
    property var went: ({})             // { from, to } of the last update

    readonly property bool useFresh: fresh.length > 0 && (own.length === 0 || fresh[0].id > own[0].id)
    readonly property var releases: useFresh ? fresh : own
    readonly property string folder: useFresh ? "file://" + sent : Qt.resolvedUrl("root:/news")
    readonly property string newest: releases.length ? releases[0].id : ""

    // everything since the version this PC had. A PC from before there were slides has seen none of them
    property string since: ""
    readonly property var slides: {
        const out = []
        for (const r of releases) if (r === releases[0] || r.id > since) for (const s of r.slides) out.push(s)
        return out.slice(0, 8)
    }

    property bool done: false           // the window says "MKOS is updated"
    property bool showing: false        // the slides are asked for (Settings, or after an update)
    function show() { showing = true; Shell.open("update") }

    function parse(text) {
        try {
            const r = JSON.parse(text).releases
            return Array.isArray(r) ? r.filter(x => x && typeof x.id === "string" && Array.isArray(x.slides) && x.slides.length) : []
        } catch (e) { return [] }
    }

    // an update brought its slides: all that is newer than what this shell came with
    function look() { since = own.length ? own[0].id : ""; sentFile.reload() }
    FileView { path: Quickshell.shellPath("news/news.json"); onLoaded: root.own = root.parse(text()) }
    FileView { id: sentFile; path: root.sent + "/news.json"; printErrors: false; onLoaded: root.fresh = root.parse(text()) }
    FileView {
        id: wentFile; path: root.sent + "/updated.json"; printErrors: false
        onLoaded: { try { root.went = JSON.parse(text()) } catch (e) { root.went = ({}) } }
    }

    // once, a moment after the desktop is there
    readonly property bool due: Settings.ready && !!went.to && went.to !== Settings.newsSeen && went.to !== went.from && slides.length > 0
    Timer {
        interval: 2500; running: root.due && !Updates.running
        onTriggered: {
            if (Shell.overlay !== "" && Shell.overlay !== "update") { restart(); return }
            root.since = root.went.from || ""
            Settings.newsSeen = root.went.to
            root.done = true
            root.show()
        }
    }
    Connections {
        target: Shell
        function onOverlayChanged() { if (Shell.overlay !== "update") { root.done = false; root.showing = false } }
    }
}
