pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Where an app's picture is. The icon theme remembers a name it did not find until the shell
// starts again, and apps from the App Store arrive while it runs: their pictures are looked up
// as files, again each time the apps change.
Singleton {
    id: root
    property var files: ({})             // name -> file, of the apps from the App Store

    function of(name) {
        if (!name) return ""
        const f = files[name]
        return f ? "file://" + f : Quickshell.iconPath(name, true)
    }
    function rank(path) {                // the drawing that fits every size, then the largest picture
        const m = /\/hicolor\/(\d+)x\d+(@2)?\//.exec(path)
        return /\/scalable\//.test(path) ? 1e6 : m ? +m[1] : 0
    }
    function look() { if (find.running) again.restart(); else find.running = true }

    Process {
        id: find
        running: true
        command: ["sh", "-c", "find -L \"$HOME/.local/share/flatpak/exports/share/icons/hicolor\" /var/lib/flatpak/exports/share/icons/hicolor -path '*/apps/*' \\( -name '*.svg' -o -name '*.png' \\) 2>/dev/null"]
        stdout: StdioCollector {
            onStreamFinished: {
                const best = {}
                for (const p of this.text.split("\n")) {
                    const n = p.slice(p.lastIndexOf("/") + 1).replace(/\.(svg|png)$/, "")
                    if (n && (!best[n] || root.rank(p) > root.rank(best[n]))) best[n] = p
                }
                if (JSON.stringify(best) !== JSON.stringify(root.files)) root.files = best
            }
        }
    }
    // the entry of an app can be there a moment before its picture
    Timer { id: again; interval: 700; onTriggered: root.look() }
    Connections { target: DesktopEntries.applications; function onValuesChanged() { again.restart() } }
}
