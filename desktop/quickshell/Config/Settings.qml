pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// User preferences, persisted as JSON. Every property here is bound to a
// real control in the Settings window and takes effect immediately.
Singleton {
    id: root

    readonly property string path: Quickshell.env("HOME") + "/.config/quickshell/settings.json"

    // proxies so the rest of the shell can write `Settings.profile = ...`
    property alias profile:        s.profile
    property alias accent:         s.accent
    property alias wallpaperAccent: s.wallpaperAccent   // worked out by Services/Wallpaper.qml
    property alias modelEdition:   s.modelEdition
    property alias transparency:   s.transparency
    property alias radius:         s.radius
    property alias animations:     s.animations
    property alias blur:           s.blur
    property alias dockIconSize:   s.dockIconSize
    property alias dockAutoHide:   s.dockAutoHide
    property alias dockHideOnFullscreen: s.dockHideOnFullscreen
    property alias dockVisible:    s.dockVisible
    property alias ambientEnabled: s.ambientGlow
    property alias dockAllScreens: s.dockAllScreens
    property alias dockFavorites:  s.dockFavorites
    property alias homeVisible:    s.homeVisible
    property alias homeItems:      s.homeItems      // what is on the home screen (Services/Home.qml)
    property alias barStats:       s.barStats
    property alias wallpaper:      s.wallpaper
    property alias liveOnBattery:  s.liveOnBattery
    property alias autoSaver:      s.autoSaver
    property alias updateNotice:   s.updateNotice
    property alias updateTold:     s.updateTold
    property alias updateToldAt:   s.updateToldAt
    property alias newsSeen:       s.newsSeen
    property alias idleMode:       s.idleMode
    property alias clock24h:       s.clock24h
    property alias showSeconds:    s.showSeconds
    property alias sleepTimeout:   s.sleepTimeout   // minutes before auto-sleep; 0 = never
    property alias touchGestures:         s.touchGestures         // 3-finger swipe for workspace switching
    property alias dockOffset:            s.dockOffset            // px to raise dock above bottom edge (0 = default)
    property alias touchpadSensitivity:   s.touchpadSensitivity   // -1.0 to 1.0 (0 = default 1:1 speed)
    property alias touchpadScrollFactor:  s.touchpadScrollFactor  // 0.2 to 2.0 (1.0 = default)
    property alias touchpadNaturalScroll: s.touchpadNaturalScroll // true = reverse / natural scrolling
    property alias touchpadTapToClick:    s.touchpadTapToClick    // true = tap to click
    property alias touchpadTapAndDrag:    s.touchpadTapAndDrag    // true = tap and drag
    property alias padEdges:              s.padEdges              // slide along the touchpad's edges: volume, brightness, song (Services/Pad.qml)
    property alias padSwap:               s.padSwap               // volume on the right instead of the left
    property alias padSpeed:              s.padSpeed              // 0.5 to 2.0
    property alias padCorner:             s.padCorner             // hold the top right corner: the control pad
    property alias focusFollowsMouse:     s.focusFollowsMouse     // false = focus on click (default)
    property alias appUse:                s.appUse
    property alias winButtons:            s.winButtons            // "left" (before the title) | "right" (bar end)

    property alias edgeSnap:              s.edgeSnap              // drag a window to a screen edge to snap it (read by mkos-snap.lua)

    property alias hyprOptions:           s.hyprOptions           // window looks chosen here, applied by hypr/mkos-options.lua

    // true once settings.json has been read (or found missing): services that
    // act on a saved choice at startup wait for this instead of racing the load
    property bool ready: false

    FileView {
        id: file
        path: root.path
        watchChanges: true
        onFileChanged: reload()
        onAdapterUpdated: writeAdapter()
        onLoaded: root.ready = true
        onLoadFailed: err => { if (err === FileViewError.FileNotFound) writeAdapter(); root.ready = true }

        JsonAdapter {
            id: s
            property string profile: "Normal"          // Normal | Development | Cyber Lab | Presentation
            property string accent: "auto"             // "auto" (the profile's), "wallpaper" or "#rrggbb"
            property string wallpaperAccent: ""        // the wallpaper's own colour; empty = it has none
            property string modelEdition: "standard"   // which edition of the suggested AI models to offer: standard | uncensored
            property real   transparency: 0.60         // glass alpha
            property int    radius: 18
            property real   animations: 1.0            // 0 = off, 1 = normal, 1.5 = slow & dramatic
            property bool   blur: true
            property int    dockIconSize: 44
            property bool   dockAutoHide: true
            // when true, dock hides while a workspace has a fullscreen window
            property bool   dockHideOnFullscreen: true
            property bool   dockVisible: true          // false = dock fully hidden (saves bottom space on laptop)
            property bool   ambientGlow: false          // 3 drifting glow orbs over the wallpaper: they tint it, so only when asked for
            property bool   dockAllScreens: false
            property var dockFavorites: [
                "firefox", "kitty", "thunar"
            ]
            property bool   homeVisible: true
            property var    homeItems: []
            property string barStats: "auto"           // auto | on | off
            property string wallpaper: ""
            property bool   focusFollowsMouse: false
            property var    appUse: ({})               // app: [how often it was opened, when last]; only for the order in the launcher
            property string winButtons: "left"
            property bool   edgeSnap: true
            property var    hyprOptions: ({})          // e.g. {"general:gaps_in": 5}; empty = as shipped
            property bool   liveOnBattery: false       // keep a live (video) wallpaper playing on battery
            property bool   autoSaver: true            // Battery saver on battery, off on the charger
            property bool   updateNotice: true         // tell when a new MKOS version is out
            property string updateTold: ""             // the version last told about
            property double updateToldAt: 0            // and when
            property string newsSeen: ""               // the slides last shown after an update (Services/News.qml)
            property string idleMode: "screenoff"      // off | oled | screenoff — hypridle profile
            property bool   clock24h: false
            property bool   showSeconds: false
            property int    sleepTimeout: 20           // minutes before auto-sleep; 0 = never
            property bool   touchGestures: true        // 3-finger swipe for workspace switching
            property int    dockOffset: 0              // px to raise dock above bottom edge (0 = flush)
            property real   touchpadSensitivity: 0.0   // -1.0 to 1.0 (0 = default raw speed)
            property real   touchpadScrollFactor: 1.0  // 0.2 to 2.0 (1.0 = standard speed)
            property bool   touchpadNaturalScroll: false // natural scrolling
            property bool   touchpadTapToClick: true   // tap to click
            property bool   touchpadTapAndDrag: true   // tap and drag
            property bool   padEdges: true
            property bool   padSwap: false
            property real   padSpeed: 1.0
            property bool   padCorner: true
        }
    }

    // effective values derived from profile: visible by default unless user sets barStats to "off"
    readonly property bool statsVisible: barStats === "off" ? false : true
}
