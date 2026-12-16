import QtQuick
import QtMultimedia

// A muted, looping play-through of a live wallpaper. Settings loads this by
// URL through a Loader, so a system without Qt Multimedia simply shows the
// still thumbnail instead of failing to open the page.
Video {
    id: root
    property string path: ""
    source: path ? "file://" + path : ""
    muted: true
    autoPlay: true
    loops: MediaPlayer.Infinite
    fillMode: VideoOutput.PreserveAspectCrop
    opacity: playbackState === MediaPlayer.PlayingState ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
}
