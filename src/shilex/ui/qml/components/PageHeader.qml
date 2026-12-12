import QtQuick
import QtQuick.Layouts

// Shared page hierarchy. The metadata always describes the real model below.
Item {
    id: header
    property string section: ""
    property string title: ""
    property string description: ""
    property string metaText: ""
    property string iconName: "sliders"
    property color tone: Theme.accent
    implicitHeight: content.implicitHeight

    ColumnLayout {
        id: content
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 9
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle { implicitWidth: 5; implicitHeight: 5; radius: 1; color: header.tone }
            Text {
                text: header.section.toUpperCase()
                color: header.tone
                font.family: Theme.mono
                font.pixelSize: Theme.fontCaption
                font.letterSpacing: 2
            }
            Item { Layout.fillWidth: true }
            Text {
                visible: header.metaText !== ""
                text: header.metaText
                color: Theme.textFaint
                font.family: Theme.mono
                font.pixelSize: Theme.fontCaption
                elide: Text.ElideRight
                Layout.maximumWidth: Math.max(80, header.width * 0.4)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Text {
                text: header.title
                color: Theme.text
                font.pixelSize: Theme.fontDisplay + 4
                font.weight: Font.DemiBold
                font.letterSpacing: -0.7
                Layout.fillWidth: true
            }
            Icon { name: header.iconName; color: Theme.withAlpha(header.tone, 0.7); implicitWidth: 25; implicitHeight: 25 }
        }
        Text {
            visible: header.description !== ""
            text: header.description
            color: Theme.textMuted
            font.pixelSize: Theme.fontBody
            lineHeight: 1.25
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border; Layout.topMargin: 7 }
    }
}
