import QtQuick
import QtQuick.Layouts
import "../components"

GlassPanel {
    id: card
    property string title: ""
    property string iconName: "dot"
    default property alias body: column.data
    implicitHeight: column.implicitHeight + header.height + 2 * Theme.pad + 8

    RowLayout {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: Theme.pad
        height: 26
        spacing: 8
        Rectangle {
            implicitWidth: 26; implicitHeight: 26; radius: 8
            color: Theme.withAlpha(Theme.accent, 0.055)
            Icon { anchors.centerIn: parent; name: card.iconName; color: Theme.accent; width: 14; height: 14 }
        }
        SectionLabel { text: card.title; Layout.fillWidth: true }
    }
    ColumnLayout {
        id: column
        anchors.top: header.bottom
        anchors.topMargin: 10
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: Theme.pad
        anchors.rightMargin: Theme.pad
        spacing: 8
    }
}
