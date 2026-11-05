import QtQuick
import QtQuick.Layouts
import "../components"

// A titled group of SettingRows on a glass panel.
GlassPanel {
    id: section
    property string title: ""
    property string description: ""
    default property alias rows: column.data
    Layout.fillWidth: true
    implicitHeight: column.implicitHeight + 2 * Theme.pad

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 14
        Text { text: section.title; color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold }
        Text {
            visible: section.description !== ""
            text: section.description
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
}
