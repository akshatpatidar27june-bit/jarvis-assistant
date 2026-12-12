import QtQuick
import QtQuick.Layouts

Item {
    id: empty
    property string title: "Nothing here yet"
    property string description: ""
    property string iconName: "memory"
    property color tone: Theme.accent
    implicitHeight: content.implicitHeight + 36

    ColumnLayout {
        id: content
        anchors.centerIn: parent
        width: Math.min(420, Math.max(120, empty.width - 40))
        spacing: 12
        Item {
            visible: empty.height >= 180
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 70
            implicitHeight: 70
            Rectangle {
                anchors.centerIn: parent
                width: 54; height: 54; radius: 17; rotation: 45
                color: Theme.withAlpha(empty.tone, 0.045)
                border.color: Theme.withAlpha(empty.tone, 0.18)
            }
            Rectangle {
                anchors.centerIn: parent
                width: 68; height: 68; radius: 22; rotation: 45
                color: "transparent"
                border.color: Theme.withAlpha(empty.tone, 0.045)
            }
            Icon { anchors.centerIn: parent; name: empty.iconName; color: empty.tone; width: 25; height: 25 }
        }
        Text {
            text: empty.title
            color: Theme.text
            font.pixelSize: Theme.fontTitle + 1
            font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Text {
            text: empty.description
            color: Theme.textMuted
            font.pixelSize: Theme.fontBody
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            lineHeight: 1.3
            Layout.fillWidth: true
        }
    }
}
