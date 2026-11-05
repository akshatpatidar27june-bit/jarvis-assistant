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
        height: 18
        spacing: 8
        Icon { name: card.iconName; color: Theme.textMuted; implicitWidth: 16; implicitHeight: 16 }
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
