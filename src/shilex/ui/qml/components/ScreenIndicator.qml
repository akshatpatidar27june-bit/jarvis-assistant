import QtQuick
import QtQuick.Window

// Floating privacy indicator: a small pill that stays on top of every app while
// the assistant can see the screen (and flashes briefly for single snapshots).
// It lives outside the main window so it's visible even when JARVIS is behind
// other apps — which is exactly when screen viewing happens.
Window {
    id: pill
    readonly property bool live: statusModel.screenActive
    property bool flashing: false
    readonly property bool shown: live || flashing

    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: body.implicitWidth
    height: 36
    x: Screen.virtualX + (Screen.width - width) / 2
    y: Screen.virtualY + 8
    visible: shown
    title: statusModel.assistantName + " screen indicator"

    property int serial: statusModel.snapshotSerial
    onSerialChanged: if (serial > 0) { flashing = true; flashTimer.restart() }
    Timer { id: flashTimer; interval: 3000; onTriggered: pill.flashing = false }

    Rectangle {
        id: body
        anchors.fill: parent
        implicitWidth: row.implicitWidth + 28
        radius: height / 2
        color: "#E6141018"
        border.width: 1
        border.color: Theme.withAlpha(Theme.danger, 0.8)

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 10
            Rectangle {
                width: 10; height: 10; radius: 5
                anchors.verticalCenter: parent.verticalCenter
                color: Theme.danger
                SequentialAnimation on opacity {
                    running: pill.shown && !Theme.reduceMotion
                    loops: Animation.Infinite
                    NumberAnimation { to: 0.3; duration: 600 }
                    NumberAnimation { to: 1.0; duration: 600 }
                }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                color: "white"
                font.pixelSize: 13
                font.weight: Font.DemiBold
                text: pill.live
                      ? (statusModel.screenPaused !== "" ? statusModel.assistantName + " paused (private app)"
                                                         : statusModel.assistantName + " is viewing your screen")
                      : "📸 " + statusModel.assistantName + " took a screenshot"
            }
            Rectangle {
                visible: pill.live
                anchors.verticalCenter: parent.verticalCenter
                width: stopLabel.implicitWidth + 20; height: 24; radius: 12
                color: stopArea.containsMouse ? Theme.danger : Theme.withAlpha(Theme.danger, 0.75)
                Text {
                    id: stopLabel
                    anchors.centerIn: parent
                    text: "Stop"
                    color: "white"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                }
                MouseArea {
                    id: stopArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: core.toggleLiveScreen()
                }
            }
        }
    }
}
