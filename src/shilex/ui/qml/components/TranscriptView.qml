import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

GlassPanel {
    id: panel

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 10
        SectionLabel { text: "Conversation" }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 14
            model: transcriptModel
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            onCountChanged: Qt.callLater(positionViewAtEnd)

            delegate: Item {
                id: bubble
                required property string role
                required property string text
                required property bool final
                required property string time
                width: ListView.view.width - 12
                height: col.implicitHeight
                readonly property bool isUser: role === "user"

                HoverHandler { id: hover }

                ColumnLayout {
                    id: col
                    width: parent.width
                    spacing: 3
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text {
                            text: (bubble.isUser ? "You" : statusModel.assistantName) + "  ·  " + bubble.time
                            color: bubble.isUser ? Theme.textMuted : Theme.accent
                            font.pixelSize: Theme.fontCaption
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.6
                        }
                        Item { Layout.fillWidth: true }
                        // Copy a reply (e.g. a draft) or what you said; shown on hover.
                        Rectangle {
                            visible: bubble.final && (hover.hovered || copyArea.containsMouse)
                            implicitWidth: copyRow.implicitWidth + 14
                            implicitHeight: 20
                            radius: 6
                            color: copyArea.containsMouse ? Theme.surfaceStrong : Theme.surface
                            border.width: 1
                            border.color: Theme.border
                            Row {
                                id: copyRow
                                anchors.centerIn: parent
                                spacing: 4
                                Icon { name: "copy"; width: 12; height: 12; color: Theme.textMuted; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: "Copy"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption; anchors.verticalCenter: parent.verticalCenter }
                            }
                            MouseArea {
                                id: copyArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: core.copyText(bubble.text)
                            }
                        }
                    }
                    Text {
                        text: bubble.text
                        color: bubble.final ? Theme.text : Theme.textMuted
                        font.pixelSize: Theme.fontBody + 1
                        lineHeight: 1.25
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                }
            }

            Column {
                anchors.centerIn: parent
                visible: list.count === 0
                spacing: 6
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Say something, or type below."
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontTitle
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "“Chrome kholo” · “Volume thoda kam kar do” · “What's the time?”"
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontSmall
                }
            }
        }
    }
}
