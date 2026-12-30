//@ pragma UseQApplication
import QtQuick
import Quickshell
import "root:/Config"
import "root:/Services"
import "windows"

ShellRoot {
    // Ambient background layer — 3 drifting glow orbs, reacts to CPU/mem/time.
    Variants { model: Quickshell.screens; AmbientLayer {} }
    // the home screen: apps, files and widgets on the wallpaper of the first screen
    Variants { model: [Quickshell.screens[0]]; HomeLayer {} }
    Variants { model: Quickshell.screens; TopBar {} }
    Variants {
        model: Settings.dockAllScreens ? Quickshell.screens : [Quickshell.screens[0]]
        Dock {}
    }
    Launcher {}
    ControlCenter {}
    AiPanel {}
    SettingsWindow {}
    ActivityPanel {}
    WidgetBoard {}
    DayPlanner {}
    DayCard {}
    ShareWindow {}
    UpdateWindow {}
    StoreWindow {}
    WorkspaceOverview {}
    SnapPreview {}
    ArrangeMenu {}
    DictationOsd {}
    LevelOsd {}
    PadGuide {}
    ControlPad {}

    // An update replaces these files while the shell runs. Reloading halfway closed the update window;
    // the updater restarts the shell itself when everything is in place.
    settings.watchFiles: false

    // This is the MKOS desktop: never show the toolkit's own "configuration
    // reloaded" pop-up in the corner when the shell starts or restarts.
    Connections {
        target: Quickshell
        function onReloadCompleted() { Quickshell.inhibitReloadPopup() }
        function onReloadFailed(errorString) { Quickshell.inhibitReloadPopup() }
    }

    // singletons that must be alive from the start
    Component.onCompleted: { Shell.overlay; Aios.online; Notifs.count; Net.icon; Audio.icon; Power.profile; Wallpaper.files; HyprOpts.blur; Modes.ai; Pad.here; Day.view; Updates.running; News.newest }
}
