import QtQuick
import QtQuick.Layouts

GlassPanel {
    id: panel
    readonly property string st: statusModel.assistantState
    readonly property color tone: Theme.stateColor(st)
    readonly property bool compact: height < 450 || width < 285
    readonly property bool shortView: height < 360
    tint: tone
    radius: Theme.radiusLarge
    clip: true
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: panel.compact ? 14 : 18
        spacing: panel.compact ? 8 : 10
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle { implicitWidth: 5; implicitHeight: 5; radius: 2.5; color: panel.tone }
            Text { text: "ASSISTANT PRESENCE"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1.4; Layout.fillWidth: true }
            Text { text: "01"; color: Theme.gold; font.family: Theme.mono; font.pixelSize: Theme.fontSmall }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 105
            CoreOrb {
                id: avatar
                objectName: "assistantAvatar"
                anchors.fill: parent
                mode: panel.st
                micLevel: statusModel.micLevel
                speakerLevel: statusModel.speakerLevel
                gestureSerial: statusModel.gestureSerial
                handVisible: statusModel.handVisible
            }
            Text {
                anchors.left: parent.left; anchors.top: parent.top; anchors.topMargin: 10
                text: "SENSORY\nINTERFACE"
                color: Theme.textFaint
                font.pixelSize: Theme.fontCaption
                font.family: Theme.mono
                lineHeight: 1.5
                visible: !panel.compact
            }
            Text {
                anchors.right: parent.right; anchors.bottom: parent.bottom
                text: "VOICE\n" + (statusModel.listening ? "OPEN" : "STANDBY")
                horizontalAlignment: Text.AlignRight
                color: statusModel.listening ? Theme.listening : Theme.textFaint
                font.pixelSize: Theme.fontCaption
                font.family: Theme.mono
                lineHeight: 1.5
                visible: !panel.compact
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: statusModel.assistantName
                color: Theme.text
                font.pixelSize: panel.compact ? 24 : 32
                font.weight: Font.Light
                font.letterSpacing: 5
                elide: Text.ElideRight
            }
            StatusChip { text: Theme.stateLabel(panel.st); tone: panel.tone }
        }
        Text {
            Layout.fillWidth: true
            Layout.preferredHeight: panel.shortView ? 18 : panel.compact ? 30 : 32
            text: statusModel.stateDetail !== "" ? statusModel.stateDetail
                : panel.st === "listening" ? (statusModel.userSpeaking ? "I'm hearing you." : "Go ahead. I'm listening.")
                : panel.st === "thinking" ? "Working through your request."
                : panel.st === "speaking" ? "Here's what I found."
                : panel.st === "executing" ? "Your task is in progress."
                : panel.st === "awaiting_confirmation" ? "Waiting for your decision."
                : panel.st === "offline" ? "The AI is offline. Quick actions are available."
                : panel.st === "error" ? "Check the status message to continue."
                : "Ready when you are. Speak or type a command."
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            maximumLineCount: panel.shortView ? 1 : 2
            elide: Text.ElideRight
        }
        Rectangle { visible: !panel.shortView; Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        RowLayout {
            visible: !panel.shortView
            Layout.fillWidth: true
            spacing: 16
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: "INPUT"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1 }
                    Item { Layout.fillWidth: true }
                    Text { text: statusModel.listening ? "ON" : "OFF"; color: statusModel.listening ? Theme.listening : Theme.textFaint; font.pixelSize: Theme.fontCaption; font.family: Theme.mono }
                }
                VoiceScope { Layout.fillWidth: true; level: statusModel.micLevel; active: statusModel.listening; tone: Theme.listening }
            }
            Rectangle { implicitWidth: 1; implicitHeight: 36; color: Theme.border }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: "VOICE"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1 }
                    Item { Layout.fillWidth: true }
                    Text { text: panel.st === "speaking" ? "ACTIVE" : "IDLE"; color: panel.st === "speaking" ? Theme.speaking : Theme.textFaint; font.pixelSize: Theme.fontCaption; font.family: Theme.mono }
                }
                VoiceScope { Layout.fillWidth: true; level: statusModel.speakerLevel; active: panel.st === "speaking"; tone: Theme.speaking }
            }
        }
        RowLayout {
            visible: !panel.compact
            Layout.fillWidth: true
            spacing: 6
            Icon { name: "screen"; color: statusModel.screenActive ? Theme.danger : Theme.textFaint; width: 14; height: 14 }
            Text { text: statusModel.screenActive ? (statusModel.screenPaused ? "Screen paused" : "Screen sharing active") : "Screen sharing off"; color: statusModel.screenActive ? Theme.danger : Theme.textFaint; font.pixelSize: Theme.fontCaption; Layout.fillWidth: true }
            Icon { name: "hand"; color: statusModel.gesturesActive ? Theme.accent : Theme.textFaint; width: 14; height: 14 }
            Text { text: statusModel.gesturesActive ? "Gestures on" : "Gestures off"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption }
        }
    }
}
