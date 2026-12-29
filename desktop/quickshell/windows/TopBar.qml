import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Services.UPower
import Quickshell.Services.Mpris
import "root:/Config"
import "root:/Services"
import "root:/components"

// One bar per monitor. Left: workspaces + focused window. Centre: clock.
// Right: live system status and the entry points to every panel.
PanelWindow {
    id: bar
    required property var modelData
    screen: modelData

    anchors { top: true; left: true; right: true }
    implicitHeight: Theme.barHeight + Theme.barMargin
    exclusiveZone: fullscreenHere ? 0 : Theme.barHeight + Theme.barMargin
    color: "transparent"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "quickshell"

    readonly property var hyprMon: Hyprland.monitorFor(screen)
    // Really full screen, not just maximised: a maximised window keeps the bar,
    // or there would be no button left to make it smaller again.
    readonly property bool fullscreenHere: !!(hyprMon && hyprMon.activeWorkspace && hyprMon.activeWorkspace.hasFullscreen
        && hyprMon.activeWorkspace.toplevels.values.some(t => t.wayland && t.wayland.fullscreen))
    visible: !fullscreenHere
    // activeToplevel stays empty after the shell restarts until the focus moves,
    // and keeps the last window when you go to an empty workspace: the window
    // buttons must never act on something that is not on the screen.
    readonly property var activeWindow: {
        const t = Hyprland.activeToplevel || Hyprland.toplevels.values.find(t => t.wayland && t.wayland.activated)
        if (t && t.workspace && (t.workspace.active || t.workspace.id < 0)) return t
        // the window used last has gone somewhere else, others are still in view: the last used of those
        const ws = hyprMon && hyprMon.activeWorkspace
        const last = o => (o.lastIpcObject || {}).focusHistoryID ?? 99
        return ws ? Hyprland.toplevels.values.filter(o => o.workspace && o.workspace.id === ws.id).sort((a, b) => last(a) - last(b))[0] || null : null
    }
    readonly property bool isFocusedScreen: Hyprland.focusedMonitor && hyprMon && Hyprland.focusedMonitor.name === hyprMon.name
    readonly property bool isSecondScreen: Quickshell.screens.length > 1 && (bar.hyprMon ? bar.hyprMon.id !== 0 : screen !== Quickshell.screens[0])

    // Responsive tiers from the SCREEN width (never from measured content or the
    // window width, which layer-shell can derive from content → binding loop).
    //   0  ≥ 1800 px   everything
    //   1  ≥ 1300 px   shorter title + media text, CPU/RAM stats only,
    //                  web-UI and activity buttons folded away (both are
    //                  reachable from the AI panel / right-click on the AI chip)
    //   2  < 1300 px   media icon only, no stats, no search button
    readonly property int tier: !screen ? 0 : screen.width >= 1800 ? 0 : screen.width >= 1300 ? 1 : 2

    // What gives way when the bar gets full, one thing after the other: the
    // song's title, a shorter window title, the date. Nothing may ever lie on
    // top of something else: the clock used to cover the buttons beside it.
    property int squeeze: 0
    function fit() {
        const free = glass.width - 10 - 8 - 28
        const title = titleText.text && bar.isFocusedScreen ? Math.min(titleSize.advanceWidth, 240) : 0, left = leftRow.width - (titleText.visible ? titleText.width : 0)
        const song = mediaTitle.visible ? mediaTitle.width + mediaRow.spacing : 0, right = rightRow.width - song
        const songFull = mediaChip.visible && bar.tier < 2 ? songWidth + mediaRow.spacing : 0
        const day = dayText.implicitWidth + clockRow.spacing, time = timeText.implicitWidth + 20, less = Math.min(title, 130)
        const needs = [left + title + right + songFull + day + time, left + title + right + day + time, left + less + right + day + time, left + less + right + time]
        const n = needs.findIndex(w => w <= free)
        squeeze = n < 0 ? 4 : n
    }
    Timer { id: fitSoon; interval: 30; onTriggered: bar.fit() }
    // measured on their own: a Text that is hidden or squeezed to nothing no longer knows how wide it would like to be
    TextMetrics { id: titleSize; font: titleText.font; text: titleText.text; onAdvanceWidthChanged: fitSoon.restart() }
    TextMetrics { id: songSize; font: mediaTitle.font; text: mediaTitle.text; onAdvanceWidthChanged: fitSoon.restart() }
    readonly property real songWidth: Math.min(Math.ceil(songSize.advanceWidth) + 1, tier === 0 ? 150 : 84)

    Glass {
        id: glass
        onWidthChanged: fitSoon.restart()
        anchors { fill: parent; leftMargin: Theme.barMargin; rightMargin: Theme.barMargin; topMargin: Theme.barMargin; bottomMargin: 0 }
        radius: Theme.radiusMd
        elevation: 1
        shadowStrength: 0.8

        // ── LEFT ────────────────────────────────────────────────────────
        Row {
            id: leftRow
            onWidthChanged: fitSoon.restart()
            anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 10

            // workspaces on this monitor
            Row {
                spacing: 4
                anchors.verticalCenter: parent.verticalCenter
                Repeater {
                    model: ScriptModel {
                        values: Hyprland.workspaces.values
                            .filter(w => w.id > 0)
                            .sort((a, b) => a.id - b.id)
                    }
                    Rectangle {
                        required property var modelData
                        readonly property bool isHere: !modelData.monitor || !bar.hyprMon || modelData.monitor.name === bar.hyprMon.name
                        readonly property bool isActive: modelData.active && isHere
                        readonly property bool isOtherActive: modelData.active && !isHere
                        width: isActive ? 30 : 22; height: 22
                        radius: 11
                        color: isActive ? Theme.accent : isOtherActive ? Theme.alpha(Theme.accent, 0.25) : wsMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.06)
                        border.width: 1
                        border.color: isActive ? "transparent" : modelData.urgent ? Theme.red : isOtherActive ? Theme.accent : Theme.border
                        Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
                        Behavior on color { ColorAnimation { duration: Theme.fast } }
                        Text {
                            anchors.centerIn: parent
                            text: modelData.name.length <= 2 ? modelData.name : modelData.id
                            color: parent.isActive ? Theme.onAccent : parent.isOtherActive ? Theme.accent : Theme.text2
                            font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Bold
                        }
                        MouseArea {
                            id: wsMa; anchors.fill: parent; hoverEnabled: true
                            onClicked: HyprOpts.dispatch(`hl.dsp.focus({ workspace = ${modelData.id} })`)
                            onWheel: wheel => HyprOpts.dispatch(wheel.angleDelta.y > 0 ? 'hl.dsp.focus({ workspace = "e-1" })' : 'hl.dsp.focus({ workspace = "e+1" })')
                        }
                    }
                }
                // "+" new workspace
                Rectangle {
                    width: 22; height: 22; radius: 11
                    color: plusMa.containsMouse ? Theme.hover : "transparent"
                    anchors.verticalCenter: parent.verticalCenter
                    Icon { anchors.centerIn: parent; name: "plus"; size: 12; color: Theme.muted }
                    MouseArea { id: plusMa; anchors.fill: parent; hoverEnabled: true; onClicked: HyprOpts.dispatch('hl.dsp.focus({ workspace = "empty" })') }
                }
            }

            Rectangle { width: 1; height: 16; color: Theme.border; anchors.verticalCenter: parent.verticalCenter }

            // system monitoring stats (shows only on second screen when connected)
            Row {
                id: stats
                visible: Settings.statsVisible && bar.isSecondScreen
                spacing: 8
                anchors.verticalCenter: parent.verticalCenter
                Component.onCompleted: Sys.active++
                Component.onDestruction: Sys.active--
                onVisibleChanged: Sys.active += visible ? 1 : -1
                function fmtBps(bps) {
                    if (bps < 1024)          return Math.round(bps) + "B"
                    if (bps < 1048576)       return Math.round(bps/1024) + "K"
                    if (bps < 1073741824)    return (bps/1048576).toFixed(1) + "M"
                    return (bps/1073741824).toFixed(1) + "G"
                }
                Repeater {
                    model: [
                        { icon: "cpu", v: Sys.cpu, txt: Math.round(Sys.cpu) + "%" },
                        { icon: "memory", v: Sys.mem, txt: Sys.memUsedGb.toFixed(1) + "G" },
                        { icon: "gpu", v: Sys.gpu, txt: Sys.gpuAsleep ? "sleep" : Sys.vramUsedGb.toFixed(1) + "G" },
                        { icon: "pulse", v: Math.min(100, (Sys.netDown + Sys.netUp) / 1e5), txt: stats.fmtBps(Sys.netDown + Sys.netUp) },
                        { icon: "sun", v: Sys.cpuTempC, txt: Sys.cpuTempC + "°" },
                    ]
                    Row {
                        spacing: 4
                        anchors.verticalCenter: parent.verticalCenter
                        Icon { name: modelData.icon; size: 13; color: modelData.v > 85 ? Theme.red : modelData.v > 60 ? Theme.yellow : Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                        Text { text: modelData.txt; color: Theme.text2; font.family: Theme.fontMono; font.pixelSize: Theme.fontXs; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }

            Rectangle { visible: stats.visible; width: 1; height: 16; color: Theme.border; anchors.verticalCenter: parent.verticalCenter }

            // ── window controls ────────────────────────────────────────
            // Dispatchers go through hyprctl in the Lua form the config uses:
            // this Hyprland runs the non-legacy parser, which rejects
            // "killactive" and friends outright.
            //
            // Minimise / maximise / close for the focused window. They live
            // in the bar, which already exists and is already this tall, so
            // they cost no screen space at all — a titlebar would have taken
            // a strip off every window, and Hyprland has no server-side
            // decorations to hang them on anyway.
            //
            // They appear only when something is focused, and stand before the
            // title, so a longer title never moves a button away from the pointer.
            WinControls {
                visible: bar.isFocusedScreen && bar.activeWindow !== null && Settings.winButtons !== "right"
                current: bar.activeWindow
            }

            // focused window title
            Text {
                id: titleText
                anchors.verticalCenter: parent.verticalCenter
                visible: bar.isFocusedScreen && bar.squeeze < 4
                text: bar.activeWindow ? bar.activeWindow.title : "Desktop"
                color: Theme.text2
                font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                elide: Text.ElideRight
                width: Math.min(implicitWidth, bar.squeeze < 2 ? 240 : 130)
            }
        }

        // ── CENTRE: clock (only on focused monitor to avoid duplication) ─
        SystemClock { id: clock; precision: Settings.showSeconds ? SystemClock.Seconds : SystemClock.Minutes }
        Rectangle {
            id: clockBox
            // in the middle, unless something stands there
            anchors.verticalCenter: parent.verticalCenter
            readonly property real first: leftRow.x + leftRow.width + 10
            readonly property real last: rightRow.x - width - 8
            x: Math.max(first, Math.min((parent.width - width) / 2, last))
            Behavior on x { NumberAnimation { duration: Theme.normal; easing.type: Theme.easeMove } }
            visible: !Hyprland.focusedMonitor || !hyprMon || (Hyprland.focusedMonitor.name === hyprMon.name)
            width: clockRow.width + 20; height: 26; radius: 13
            color: clockMa.containsMouse ? Theme.hover : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.fast } }
            Row {
                id: clockRow
                anchors.centerIn: parent
                spacing: 8
                Text {
                    id: dayText
                    visible: bar.squeeze < 3
                    text: Qt.formatDateTime(clock.date, "ddd d MMM")
                    color: clockMa.containsMouse && clockMa.mouseX < clockRow.x + timeText.x - clockRow.spacing / 2 ? Theme.accent : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    id: timeText
                    text: Qt.formatDateTime(clock.date, Settings.clock24h ? (Settings.showSeconds ? "HH:mm:ss" : "HH:mm") : (Settings.showSeconds ? "h:mm:ss AP" : "h:mm AP"))
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.Bold
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            MouseArea {
                id: clockMa
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: mouse => {
                    if (mouse.button === Qt.RightButton) {
                        Quickshell.execDetached(["mkos-time", "auto"])
                    } else if (dayText.visible && mouse.x < clockRow.x + timeText.x - clockRow.spacing / 2) {
                        Day.toggle()              // the date: your day. The time: notifications
                    } else {
                        Notifs.togglePanel()
                    }
                }
            }
        }

        // ── RIGHT ────────────────────────────────────────────────────────
        Row {
            id: rightRow
            onWidthChanged: fitSoon.restart()
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            spacing: 2

            Rectangle {
                id: statusPill
                height: 30; radius: 15
                width: statusRow.width + 6
                color: Theme.alpha(Theme.text, 0.05)
                border.width: 1; border.color: Theme.border
                anchors.verticalCenter: parent.verticalCenter
            Row {
            id: statusRow
            anchors.centerIn: parent
            spacing: 0

            IconButton {
                icon: Net.icon; iconSize: 15
                iconColor: Net.wired || Net.wifiConnected ? Theme.text : Theme.muted
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("cc")
            }
            IconButton {
                visible: Net.btAvailable && Net.btEnabled
                icon: "bluetooth"; iconSize: 15
                iconColor: Net.btConnected.length ? Theme.accent : Theme.text2
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("cc")
            }
            IconButton {
                icon: Audio.icon; iconSize: 15
                iconColor: Audio.muted ? Theme.muted : Theme.text
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("cc")
                onRightClicked: Audio.toggleMute()
                MouseArea {
                    anchors.fill: parent; acceptedButtons: Qt.NoButton
                    onWheel: wheel => Audio.step(wheel.angleDelta.y > 0 ? 0.05 : -0.05)
                }
            }
            // Microphone hardware indicator & recording status: lights up red when mic is in use
            IconButton {
                icon: Audio.micIcon; iconSize: 15
                iconColor: Audio.micInUse ? Theme.red : Audio.micMuted ? Theme.muted : Theme.text
                anchors.verticalCenter: parent.verticalCenter
                badge: Audio.micInUse
                badgeColor: Theme.red
                onClicked: Audio.toggleMicMute()
                onRightClicked: Shell.toggle("cc")
                MouseArea {
                    anchors.fill: parent; acceptedButtons: Qt.NoButton
                    onWheel: wheel => Audio.setMicVolume(Audio.micVolume + (wheel.angleDelta.y > 0 ? 0.05 : -0.05))
                }
            }
            VoiceButton { anchors.verticalCenter: parent.verticalCenter }
            }   // statusRow
            }   // statusPill
            // ── media chip: hides when no MPRIS player is active ────────────
            Rectangle {
                id: mediaChip
                readonly property var player: Mpris.players.values.length
                    ? (Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values[0])
                    : null
                visible: player !== null
                height: 26
                width: visible ? mediaRow.width + 14 : 0
                radius: 13
                color: mediaMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.06)
                border.width: 1; border.color: Theme.border
                anchors.verticalCenter: parent.verticalCenter
                Behavior on color { ColorAnimation { duration: Theme.fast } }
                Behavior on width { NumberAnimation { duration: Theme.normal } }
                Row {
                    id: mediaRow
                    anchors.centerIn: parent
                    spacing: 6
                    Icon {
                        name: mediaChip.player && mediaChip.player.isPlaying ? "pause" : "play"
                        size: 12; color: Theme.muted
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        id: mediaTitle
                        readonly property bool fits: bar.tier < 2 && bar.squeeze < 1
                        text: mediaChip.player ? (mediaChip.player.trackTitle || mediaChip.player.identity || "") : ""
                        color: Theme.text2
                        font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.Medium
                        elide: Text.ElideRight
                        visible: fits
                        width: fits ? bar.songWidth : 0
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                MouseArea {
                    id: mediaMa
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                    onClicked: mouse => {
                        if (!mediaChip.player) return
                        // left = play/pause, right = next, middle = previous
                        if (mouse.button === Qt.LeftButton)       mediaChip.player.togglePlaying()
                        else if (mouse.button === Qt.RightButton) mediaChip.player.next()
                        else                                       mediaChip.player.previous()
                    }
                    onWheel: wheel => {
                        // scroll = volume for the player
                        if (!mediaChip.player) return
                        Audio.step(wheel.angleDelta.y > 0 ? 0.05 : -0.05)
                    }
                }
            }

            IconButton {
                icon: EyeComfort.enabled ? "moon-filled" : "moon"; iconSize: 15
                iconColor: EyeComfort.enabled ? Theme.accent : Theme.text
                anchors.verticalCenter: parent.verticalCenter
                onClicked: EyeComfort.toggle()
            }
            IconButton {
                readonly property var dev: UPower.displayDevice
                readonly property real pct: dev ? (dev.percentage > 1 ? dev.percentage / 100 : dev.percentage) : 1
                readonly property bool chg: dev && (dev.state === UPowerDeviceState.Charging || dev.state === UPowerDeviceState.FullyCharged)
                visible: dev && dev.isLaptopBattery
                icon: "battery"; iconSize: 17; level: pct; charging: chg
                iconColor: pct <= 0.15 && !chg ? Theme.red : chg ? Theme.green : Theme.text
                label: Math.round(pct * 100) + "%"
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("cc")
            }
            IconButton {
                icon: Notifs.dnd ? "bell-off" : "bell"; iconSize: 15
                badge: Notifs.count > 0 && !Notifs.dnd
                active: Notifs.panelVisible
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Notifs.togglePanel()
                onRightClicked: Notifs.toggleDnd()
                // middle-click = clear all notifications
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.MiddleButton
                    onClicked: Notifs.clearAll()
                }
            }

            // hairline: separates passive status readouts from interactive panels
            Rectangle {
                width: 1; height: 14; radius: 0.5
                color: Theme.borderStrong
                anchors.verticalCenter: parent.verticalCenter
                Item { width: 4; height: 1 }
            }

            // AI status chip: model · LOCAL/CLOUD · spinner while a job runs
            Rectangle {
                id: aiChip
                readonly property bool busy: Aios.jobs.length > 0 || Aios.streaming
                readonly property bool cloud: (Aios.lastRoute.mode || "LOCAL") === "CLOUD"
                height: 26; width: aiRow.width + 18; radius: 13
                anchors.verticalCenter: parent.verticalCenter
                color: Shell.overlay === "ai" ? Theme.accent : aiMa.containsMouse ? Theme.hover : Theme.alpha(Theme.text, 0.06)
                border.width: 1; border.color: Shell.overlay === "ai" ? "transparent" : Theme.border
                Behavior on color { ColorAnimation { duration: Theme.fast } }
                Row {
                    id: aiRow; anchors.centerIn: parent; spacing: 6
                    Icon {
                        name: aiChip.busy ? "refresh" : "sparkle"; size: 13
                        color: Shell.overlay === "ai" ? Theme.onAccent : !Aios.online ? Theme.muted : Theme.accent
                        anchors.verticalCenter: parent.verticalCenter
                        RotationAnimation on rotation { running: aiChip.busy; loops: Animation.Infinite; from: 0; to: 360; duration: 1000 }
                        onRotationChanged: if (!aiChip.busy && rotation !== 0) rotation = 0
                    }
                    Text {
                        text: !Modes.aiOn ? "Off" : !Aios.online ? "Starting" : (Aios.loadedInfo ? Aios.loadedInfo.label : Aios.selectedLabel)
                        color: Shell.overlay === "ai" ? Theme.onAccent : Theme.text
                        font.family: Theme.font; font.pixelSize: Theme.fontXs; font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        width: Math.min(implicitWidth, bar.tier === 0 ? 110 : 70)
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Rectangle {
                        visible: Aios.online && Shell.overlay !== "ai" && (aiChip.cloud || Aios.loadedModel !== "")
                        height: 14; width: bt.width + 8; radius: 7
                        color: aiChip.cloud ? Theme.alpha(Theme.purple, 0.25) : Theme.alpha(Theme.green, 0.2)
                        anchors.verticalCenter: parent.verticalCenter
                        Text { id: bt; anchors.centerIn: parent; text: aiChip.cloud ? "online" : "on"; color: aiChip.cloud ? Theme.purple : Theme.green; font.family: Theme.font; font.pixelSize: 10; font.weight: Font.Bold }
                    }
                }
                MouseArea {
                    id: aiMa; anchors.fill: parent; hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: mouse => { if (mouse.button === Qt.RightButton) Shell.toggle("activity"); else Shell.toggle("ai") }
                }
            }
            IconButton {
                icon: "pulse"; iconSize: 15
                active: Shell.overlay === "activity"
                badge: Aios.jobs.length > 0
                anchors.verticalCenter: parent.verticalCenter
                onClicked: {
                    if (Shell.overlay === "activity") {
                        Shell.closeAll()
                    } else {
                        Shell.activityInitialView = "cpu"
                        Shell.open("activity")
                    }
                }
            }
            IconButton {
                visible: bar.tier < 2
                icon: "terminal"; iconSize: 15
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Quickshell.execDetached(["kitty"])
            }
            IconButton {
                visible: bar.tier < 2
                icon: "search"; iconSize: 15
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("launcher")
            }
            IconButton {
                icon: "sliders"; iconSize: 15
                active: Shell.overlay === "cc"
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Shell.toggle("cc")
            }

            // window buttons at the far right, when chosen in Settings > Windows
            Rectangle { visible: rightCtl.visible; width: 1; height: 16; color: Theme.border; anchors.verticalCenter: parent.verticalCenter }
            WinControls {
                id: rightCtl
                visible: bar.isFocusedScreen && bar.activeWindow !== null && Settings.winButtons === "right"
                current: bar.activeWindow
            }
        }
    }
}
