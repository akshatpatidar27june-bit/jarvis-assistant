import QtQuick
import QtQuick.Layouts

// Always visible while the screen is being shared. Never hidden or dismissable.
Rectangle {
    id: banner
    readonly property bool on: statusModel.screenActive
    height: on ? 34 : 0
    visible: height > 0.5
    clip: true
    color: Theme.withAlpha(Theme.danger, 0.14)
    Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 20
        anchors.rightMargin: 12
        spacing: 10
        Rectangle {
            implicitWidth: 9; implicitHeight: 9; radius: 4.5
            color: Theme.danger
            SequentialAnimation on opacity {
                running: banner.on && !Theme.reduceMotion
                loops: Animation.Infinite
                NumberAnimation { to: 0.3; duration: 650 }
                NumberAnimation { to: 1.0; duration: 650 }
            }
        }
        Text {
            text: "LIVE SCREEN ACTIVE"
            color: Theme.danger
            font.pixelSize: Theme.fontSmall
            font.weight: Font.Bold
            font.letterSpacing: 1.2
        }
        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            color: Theme.text
            font.pixelSize: Theme.fontSmall
            text: statusModel.screenPaused !== "" ? statusModel.screenPaused
                : statusModel.assistantName + " can see your screen · turns off by itself when idle"
        }
        AppButton {
            text: "Stop"
            kind: "danger"
            implicitHeight: 26
            onClicked: core.toggleLiveScreen()
        }
    }
}
