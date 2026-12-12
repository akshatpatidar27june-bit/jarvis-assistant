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
        spacing: 16
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle { implicitWidth: 3; implicitHeight: 18; radius: 1; color: Theme.accent }
            Text {
                text: section.title
                color: Theme.text
                font.pixelSize: Theme.fontTitle + 1
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }
        }
        Text {
            visible: section.description !== ""
            text: section.description
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
    }
}
