import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

GlassPanel {
    id: panel
    clip: true
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Icon { name: "activity"; color: Theme.accent; implicitWidth: 17; implicitHeight: 17 }
            Text { text: "CONVERSATION"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1.4; Layout.fillWidth: true }
            Text { text: list.count > 0 ? list.count + " entries" : "Voice + text"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.family: Theme.mono }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 18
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
                width: ListView.view.width - 10
                height: bubbleContent.implicitHeight + 24
                readonly property bool isUser: role === "user"
                HoverHandler { id: hover }
                Rectangle {
                    anchors.fill: parent
                    radius: 12
                    color: bubble.isUser ? Theme.surfaceHover : Theme.withAlpha(Theme.accent, 0.028)
                    border.width: 1
                    border.color: bubble.isUser ? Theme.border : Theme.withAlpha(Theme.accent, 0.12)
                }
                ColumnLayout {
                    id: bubbleContent
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 12
                    spacing: 9
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 7
                        Rectangle {
                            implicitWidth: 20; implicitHeight: 20; radius: 6
                            color: bubble.isUser ? Theme.surfaceStrong : Theme.withAlpha(Theme.accent, 0.13)
                            Icon { anchors.centerIn: parent; name: bubble.isUser ? "user" : "bolt"; width: 12; height: 12; color: bubble.isUser ? Theme.textMuted : Theme.accent }
                        }
                        Text {
                            text: bubble.isUser ? "YOU" : statusModel.assistantName.toUpperCase()
                            color: bubble.isUser ? Theme.textMuted : Theme.accent
                            font.pixelSize: Theme.fontCaption
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.8
                        }
                        Text { text: bubble.time; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; elide: Text.ElideRight; Layout.fillWidth: true }
                        IconButton {
                            visible: bubble.final
                            opacity: hover.hovered || activeFocus ? 1 : 0.45
                            iconName: "copy"
                            iconColor: Theme.textMuted
                            implicitWidth: 24; implicitHeight: 24
                            tip: "Copy message"
                            onClicked: core.copyText(bubble.text)
                        }
                    }
                    Text {
                        text: bubble.text
                        color: bubble.final ? Theme.text : Theme.textMuted
                        font.pixelSize: Theme.fontBody + 1
                        lineHeight: 1.35
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                }
            }
            ColumnLayout {
                anchors.centerIn: parent
                width: Math.max(0, Math.min(290, parent.width - 30))
                visible: list.count === 0
                spacing: 14
                Rectangle {
                    visible: list.height > 200
                    Layout.alignment: Qt.AlignHCenter
                    implicitWidth: 54; implicitHeight: 54; radius: 17
                    color: Theme.withAlpha(Theme.accent, 0.06)
                    border.width: 1; border.color: Theme.withAlpha(Theme.accent, 0.17)
                    Icon { anchors.centerIn: parent; name: "activity"; width: 24; height: 24; color: Theme.accent }
                }
                Text { text: "Let's begin."; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; color: Theme.text; font.pixelSize: 24; font.weight: Font.Light }
                Text {
                    text: "Speak naturally, in English, Hindi or Hinglish. Your conversation will appear here."
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontBody
                    lineHeight: 1.35
                    visible: list.height > 120
                }
                Rectangle { visible: list.height > 300; Layout.alignment: Qt.AlignHCenter; width: 32; height: 1; color: Theme.borderStrong }
                Text { visible: list.height > 300; text: "TRY SAYING"; Layout.alignment: Qt.AlignHCenter; color: Theme.gold; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1.5 }
                Text {
                    visible: list.height > 300
                    text: "“What's the time?”\n“Chrome kholo”\n“Volume thoda kam kar do”"
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                    lineHeight: 1.8
                }
            }
        }
    }
}
