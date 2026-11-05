import QtQuick
import QtQuick.Window

// On-screen volume indicator. macOS shows nothing when the volume is set by
// script, so after JARVIS changes it this pill shows the new level for a moment,
// over every app. It never takes clicks or focus.
Window {
    id: hud
    property bool shown: false
    readonly property int level: statusModel.volumeLevel
    readonly property bool muted: statusModel.volumeMuted || level === 0

    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
           | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
    color: "transparent"
    width: 280
    height: 56
    x: Screen.virtualX + (Screen.width - width) / 2
    y: Screen.virtualY + Screen.height - height - 140
    visible: body.opacity > 0
    title: statusModel.assistantName + " volume indicator"

    property int serial: statusModel.volumeSerial
    onSerialChanged: if (serial > 0) { shown = true; hideTimer.restart() }
    Timer { id: hideTimer; interval: 1800; onTriggered: hud.shown = false }

    Rectangle {
        id: body
        anchors.fill: parent
        radius: height / 2
        color: "#E6141018"
        border.width: 1
        border.color: Theme.borderStrong
        opacity: hud.shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.reduceMotion ? 0 : 180 } }

        Row {
            anchors.centerIn: parent
            spacing: 14

            Icon {
                anchors.verticalCenter: parent.verticalCenter
                width: 22; height: 22
                name: hud.muted ? "mute" : "volume"
                color: "white"
            }
            Rectangle {
                id: track
                anchors.verticalCenter: parent.verticalCenter
                width: 160; height: 6; radius: 3
                color: Qt.rgba(1, 1, 1, 0.18)
                Rectangle {
                    width: hud.muted ? 0 : track.width * Math.max(0, Math.min(100, hud.level)) / 100
                    height: parent.height
                    radius: parent.radius
                    color: Theme.accent
                    Behavior on width { NumberAnimation { duration: Theme.reduceMotion ? 0 : 140 } }
                }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: 40
                horizontalAlignment: Text.AlignRight
                color: "white"
                font.pixelSize: 13
                font.weight: Font.DemiBold
                text: statusModel.volumeMuted ? "Muted" : hud.level + "%"
            }
        }
    }
}
