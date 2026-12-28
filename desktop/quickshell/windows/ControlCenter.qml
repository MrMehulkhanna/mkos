import QtQuick
import Quickshell
import Quickshell.Services.UPower
import Quickshell.Services.Mpris
import "root:/Config"
import "root:/Services"
import "root:/components"

// Control Center — every value here is live system state.
OverlayWindow {
    id: win
    name: "cc"
    scrim: false
    grabKeyboard: false
    onOpened: { Power.refreshProfile(); Power.refreshBrightness(); Aios.refresh(); Modes.refresh() }

    readonly property var player: Mpris.players.values.length ? (Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values[0]) : null
    readonly property var bat: UPower.displayDevice
    readonly property real batPct: bat ? (bat.percentage > 1 ? bat.percentage / 100 : bat.percentage) : 1
    readonly property bool charging: bat && (bat.state === UPowerDeviceState.Charging || bat.state === UPowerDeviceState.FullyCharged)
    function fmtTime(s) { if (!s || s <= 0) return ""; const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60); return h ? `${h}h ${m}m` : `${m}m` }

    property string confirmAction: ""
    Timer { id: confirmReset; interval: 3000; onTriggered: win.confirmAction = "" }
    function power(action, fn) {
        if (confirmAction === action) { confirmAction = ""; fn(); Shell.closeAll(); return }
        confirmAction = action; confirmReset.restart()
    }

    Glass {
        id: card
        anchors { top: parent.top; right: parent.right; topMargin: Theme.barHeight + Theme.barMargin + 8; rightMargin: Theme.barMargin }
        width: 400
        height: col.implicitHeight + 32
        radius: Theme.radiusXl
        color: Theme.glassStrong
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.96
        transformOrigin: Item.TopRight
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Theme.easePop; easing.overshoot: Theme.popOvershoot } }
        MouseArea { anchors.fill: parent }

        component Tile: Rectangle {
            property string icon: "wifi"
            property string title: ""
            property string subtitle: ""
            property bool on: false
            property bool showChevron: true
            signal toggled()
            signal more()
            width: (col.width - 10) / 2; height: 68
            radius: Theme.radiusLg
            color: on ? Theme.accent : tileHover.hovered ? Theme.alpha(Theme.text, 0.1) : Theme.alpha(Theme.text, 0.06)
            Behavior on color { ColorAnimation { duration: Theme.normal } }
            HoverHandler { id: tileHover }
            Row {
                anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 10
                Rectangle {
                    width: 36; height: 36; radius: 18
                    color: parent.parent.on ? Theme.alpha(Theme.onAccent, 0.15) : Theme.alpha(Theme.text, 0.08)
                    anchors.verticalCenter: parent.verticalCenter
                    Icon { anchors.centerIn: parent; name: parent.parent.parent.icon; size: 18; color: parent.parent.parent.on ? Theme.onAccent : Theme.text }
                    MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: parent.parent.parent.toggled() }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 1
                    Text { text: parent.parent.parent.title; color: parent.parent.parent.on ? Theme.onAccent : Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontMd; font.weight: Font.DemiBold }
                    Text { text: parent.parent.parent.subtitle; color: parent.parent.parent.on ? Theme.alpha(Theme.onAccent, 0.75) : Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight; width: 110 }
                }
            }
            Icon {
                visible: parent.showChevron
                anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                name: "chevron-right"; size: 14; color: parent.on ? Theme.alpha(Theme.onAccent, 0.7) : Theme.muted
            }
            MouseArea { anchors.fill: parent; z: -1; onClicked: parent.more() }
        }

        // one switch of the grid: they all have the same size, and the ones that are on carry the accent
        component Switch: Rectangle {
            id: sw
            property string icon: "moon"
            property string label: ""
            property bool on: false
            signal clicked()
            width: (col.width - 16) / 3; height: 66; radius: Theme.radiusLg
            color: on ? Theme.alpha(Theme.accent, swMa.containsMouse ? 0.3 : 0.22) : Theme.alpha(Theme.text, swMa.containsMouse ? 0.1 : 0.05)
            scale: swMa.pressed ? 0.97 : 1
            Behavior on color { ColorAnimation { duration: Theme.fast } }
            Behavior on scale { NumberAnimation { duration: Theme.fast } }
            Icon { x: 13; y: 12; name: sw.icon; size: 18; color: sw.on ? Theme.accent : Theme.text2 }
            Rectangle { anchors { right: parent.right; top: parent.top; margins: 14 } width: 7; height: 7; radius: 3.5; color: Theme.accent; visible: sw.on }
            Text {
                anchors { left: parent.left; leftMargin: 13; right: parent.right; rightMargin: 6; bottom: parent.bottom; bottomMargin: 10 }
                text: sw.label; elide: Text.ElideRight
                color: sw.on ? Theme.text : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium
            }
            MouseArea { id: swMa; anchors.fill: parent; hoverEnabled: true; onClicked: sw.clicked() }
        }

        Column {
            id: col
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: 16 }
            spacing: 10

            // ── connectivity tiles ──
            Row {
                spacing: 10
                Tile {
                    icon: Net.icon; title: Net.wired ? "Ethernet" : "Wi-Fi"; subtitle: Net.label
                    on: Net.wired || (Net.wifiEnabled && Net.wifiConnected)
                    onToggled: Net.setWifi(!Net.wifiEnabled)
                    onMore: { Shell.open("settings"); Shell.settingsSection = "Network" }
                }
                Tile {
                    icon: "bluetooth"; title: "Bluetooth"; subtitle: Net.btLabel
                    on: Net.btEnabled
                    onToggled: Net.setBt(!Net.btEnabled)
                    onMore: { Shell.open("settings"); Shell.settingsSection = "Bluetooth" }
                }
            }

            // ── switches ──
            Grid {
                columns: 3; spacing: 8
                Switch { icon: Notifs.dnd ? "bell-off" : "bell"; label: "Do Not Disturb"; on: Notifs.dnd; onClicked: Notifs.toggleDnd() }
                Switch { icon: "eye"; label: "Eye Comfort"; on: EyeComfort.enabled; onClicked: EyeComfort.toggle() }
                Switch { icon: "leaf"; label: "Battery saver"; on: Modes.saver; onClicked: Modes.toggleSaver() }
                Switch { icon: "gamepad"; label: "Game mode"; on: Modes.game; onClicked: Modes.toggleGame() }
                Switch { icon: "sparkle"; label: "Assistant"; on: Modes.aiOn; onClicked: Modes.toggleAi() }
                Switch { visible: Pad.here; icon: "touchpad"; label: "Control pad"; on: Pad.on; onClicked: { Shell.closeAll(); Pad.toggle() } }
                Switch { visible: !Pad.here; icon: "lock"; label: "Lock"; onClicked: { Power.lock(); Shell.closeAll() } }
            }
            Rectangle {                                                   // how hard the PC works
                width: parent.width; height: 38; radius: 19; color: Theme.alpha(Theme.text, 0.05)
                Row {
                    anchors { fill: parent; margins: 4 }
                    Repeater {
                        model: [["power-saver", "Quiet"], ["balanced", "Balanced"], ["performance", "Performance"]]
                        Rectangle {
                            required property var modelData
                            readonly property bool on: Power.profile === modelData[0]
                            width: parent.width / 3; height: 30; radius: 15
                            color: on ? Theme.alpha(Theme.text, 0.14) : prMa.containsMouse ? Theme.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                            Text { anchors.centerIn: parent; text: modelData[1]; color: parent.on ? Theme.text : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: parent.on ? Font.DemiBold : Font.Medium }
                            MouseArea { id: prMa; anchors.fill: parent; hoverEnabled: true; onClicked: Power.setProfile(modelData[0]) }
                        }
                    }
                }
            }

            // ── sliders ──
            Rectangle {
                width: parent.width; height: sl.implicitHeight + 20; radius: Theme.radiusLg
                color: Theme.alpha(Theme.text, 0.05)
                Column {
                    id: sl
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 }
                    spacing: 2
                    Slider {
                        // full travel = floor–100 % (10 % on OLED, else 1 %; see Power.minBrightness)
                        width: parent.width; icon: "sun"
                        value: (Power.brightness - Power.minBrightness) / (1 - Power.minBrightness)
                        valueText: Math.round((Power.minBrightness + (1 - Power.minBrightness) * shown) * 100) + "%"
                        onMoved: v => Power.setBrightness(Power.minBrightness + (1 - Power.minBrightness) * v)
                    }
                    Slider {
                        width: parent.width; icon: Audio.icon
                        value: Audio.muted ? 0 : Audio.volume
                        fillColor: Audio.muted ? Theme.muted : Theme.accent
                        onMoved: v => Audio.setVolume(v)
                        onIconClicked: Audio.toggleMute()
                    }
                    Slider {
                        width: parent.width; icon: "mic"
                        value: Audio.micMuted ? 0 : Audio.micVolume
                        fillColor: Audio.micMuted ? Theme.muted : Theme.accent
                        onMoved: v => Audio.setMicVolume(v)
                        onIconClicked: Audio.toggleMicMute()
                    }
                    Slider {
                        visible: EyeComfort.enabled                         // how warm; only of use while it is on
                        width: parent.width; icon: "eye"; valueText: "warm"
                        value: EyeComfort.intensity
                        fillColor: Theme.yellow
                        onMoved: v => EyeComfort.intensity = v
                        onIconClicked: EyeComfort.toggle()
                    }
                    Text {
                        visible: text !== ""
                        text: Audio.sinkName ? "Sound plays on " + Audio.sinkName : ""
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                        elide: Text.ElideRight; width: parent.width; leftPadding: 28
                    }
                }
            }

            // ── media ──
            Rectangle {
                visible: !!win.player
                width: parent.width; height: 74; radius: Theme.radiusLg
                color: Theme.alpha(Theme.text, 0.05)
                Row {
                    anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                    spacing: 12
                    Rectangle {
                        width: 54; height: 54; radius: Theme.radiusMd; color: Theme.surface3; clip: true
                        anchors.verticalCenter: parent.verticalCenter
                        Image { anchors.fill: parent; source: win.player ? win.player.trackArtUrl : ""; fillMode: Image.PreserveAspectCrop; visible: status === Image.Ready }
                        Icon { anchors.centerIn: parent; name: "play"; size: 20; color: Theme.muted; visible: !win.player || !win.player.trackArtUrl }
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        width: card.width - 32 - 54 - 12 - 12 - 120
                        Text { text: win.player ? (win.player.trackTitle || "Nothing playing") : ""; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                        Text { text: win.player ? (win.player.trackArtist || win.player.identity) : ""; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs; elide: Text.ElideRight; width: parent.width }
                    }
                }
                Row {
                    anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    IconButton { icon: "prev"; iconSize: 14; onClicked: win.player.previous(); anchors.verticalCenter: parent.verticalCenter }
                    IconButton {
                        icon: win.player && win.player.isPlaying ? "pause" : "play"; iconSize: 16
                        active: true; implicitWidth: 36; implicitHeight: 36; radius: 18
                        onClicked: win.player.togglePlaying(); anchors.verticalCenter: parent.verticalCenter
                    }
                    IconButton { icon: "next"; iconSize: 14; onClicked: win.player.next(); anchors.verticalCenter: parent.verticalCenter }
                }
            }

            // ── battery + AI status ──
            Row {
                spacing: 10
                Rectangle {
                    visible: win.bat && win.bat.isLaptopBattery
                    width: (col.width - 10) / 2; height: 56; radius: Theme.radiusLg
                    color: Theme.alpha(Theme.text, 0.05)
                    Row {
                        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                        spacing: 10
                        Icon { name: "battery"; size: 22; level: win.batPct; charging: win.charging; color: win.batPct <= 0.15 && !win.charging ? Theme.red : win.charging ? Theme.green : Theme.text; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text { text: Math.round(win.batPct * 100) + "%"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontLg; font.weight: Font.Bold }
                            Text {
                                text: win.charging ? (win.bat.timeToFull > 0 ? win.fmtTime(win.bat.timeToFull) + " to full" : "Charging") : (win.bat && win.bat.timeToEmpty > 0 ? win.fmtTime(win.bat.timeToEmpty) + " left" : "On battery")
                                color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs
                            }
                        }
                    }
                }
                Rectangle {
                    width: (col.width - 10) / 2; height: 56; radius: Theme.radiusLg
                    color: aiMa.containsMouse ? Theme.alpha(Theme.text, 0.09) : Theme.alpha(Theme.text, 0.05)
                    Behavior on color { ColorAnimation { duration: Theme.fast } }
                    Row {
                        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                        spacing: 10
                        Icon { name: "sparkle"; size: 20; color: Aios.online ? Theme.accent : Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text { text: Aios.selectedInfo ? Aios.selectedInfo.label : "Assistant"; color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.DemiBold }
                            Text { text: !Modes.aiOn ? "Off" : !Aios.online ? "Starting…" : Aios.loadedModel ? "In use now" : "Ready when you ask"; color: Theme.muted; font.family: Theme.font; font.pixelSize: Theme.fontXs }
                        }
                    }
                    MouseArea { id: aiMa; anchors.fill: parent; hoverEnabled: true; onClicked: Shell.open("ai") }
                }
            }

            // ── the end of the day: quiet until pointed at, and a second click to be sure ──
            Item {
                width: parent.width; height: 34
                Row {
                    spacing: 2
                    Repeater {
                        model: [
                            { id: "suspend",  icon: "moon",    label: "Sleep",   fn: () => Power.suspend() },
                            { id: "logout",   icon: "user",    label: "Log out", fn: () => Power.logout() },
                            { id: "reboot",   icon: "refresh", label: "Restart", fn: () => Power.reboot() },
                            { id: "poweroff", icon: "power",   label: "Off",     fn: () => Power.poweroff() },
                        ]
                        Rectangle {
                            required property var modelData
                            readonly property bool arming: win.confirmAction === modelData.id
                            width: pwRow.width + 18; height: 34; radius: 12
                            color: arming ? Theme.red : pwMa.containsMouse ? Theme.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                            Row {
                                id: pwRow
                                anchors.centerIn: parent; spacing: 6
                                Icon { name: modelData.icon; size: 14; color: arming ? Theme.bg : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: arming ? "Sure?" : modelData.label; color: arming ? Theme.bg : Theme.text2; font.family: Theme.font; font.pixelSize: Theme.fontSm; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                            }
                            MouseArea { id: pwMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.power(modelData.id, modelData.fn) }
                        }
                    }
                }
                Row {
                    anchors.right: parent.right; spacing: 2
                    IconButton { visible: Settings.profile !== "Normal"; implicitHeight: 34; icon: "layers"; iconSize: 16; onClicked: { Shell.settingsSection = "Profiles"; Shell.open("settings") } }
                    IconButton { visible: Pad.here; implicitHeight: 34; implicitWidth: 34; radius: 12; icon: "lock"; iconSize: 16; onClicked: { Power.lock(); Shell.closeAll() } }
                    IconButton { implicitHeight: 34; implicitWidth: 34; radius: 12; icon: "gear"; iconSize: 16; onClicked: { Shell.closeAll(); Shell.open("settings") } }
                }
            }
        }
    }
}
