import QtQuick

// Small rounded label: a coloured dot + text.
Rectangle {
    id: chip
    property string text: ""
    property color tone: Theme.textMuted
    property bool pulse: false
    implicitHeight: 24
    implicitWidth: row.implicitWidth + 18
    radius: height / 2
    color: Theme.withAlpha(tone, 0.10)
    border.width: 1
    border.color: Theme.withAlpha(tone, 0.28)

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6
        Rectangle {
            id: dot
            implicitWidth: 7; implicitHeight: 7; radius: 3.5
            anchors.verticalCenter: parent.verticalCenter
            color: chip.tone
            SequentialAnimation on opacity {
                running: chip.pulse && !Theme.reduceMotion
                loops: Animation.Infinite
                NumberAnimation { to: 0.3; duration: 700; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
            }
        }
        Text {
            text: chip.text
            color: Theme.text
            font.pixelSize: Theme.fontSmall
            font.weight: Font.Medium
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
