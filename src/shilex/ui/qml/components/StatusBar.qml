import QtQuick
import QtQuick.Layouts

Rectangle {
    id: bar
    height: 44
    color: Theme.bgRaised
    readonly property string st: statusModel.assistantState
    readonly property string conn: statusModel.connectionState

    function aiText() {
        switch (conn) {
        case "connected": case "recovered": return "Gemini Live"
        case "connecting": return "Gemini · connecting…"
        case "reconnecting": return "Gemini · reconnecting…"
        case "backoff": return "Gemini · retrying"
        case "degraded": return "Gemini · slow"
        case "offline": return "Gemini · offline"
        default: return statusModel.needsSetup ? "Gemini · not set up" : "Gemini · standby"
        }
    }
    function aiTone() {
        if (conn === "connected" || conn === "recovered") return Theme.success
        if (conn === "offline") return Theme.danger
        if (conn === "standby") return statusModel.needsSetup ? Theme.confirm : Theme.textMuted
        return Theme.confirm
    }

    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 18
        anchors.rightMargin: 18
        spacing: 10

        Text {
            text: statusModel.appName
            color: Theme.text
            font.pixelSize: Theme.fontTitle
            font.weight: Font.Bold
            font.letterSpacing: 3
        }
        // Versions before 1.0 are a beta for early users.
        Rectangle {
            visible: statusModel.version === "" || statusModel.version.startsWith("0.")
            implicitWidth: betaText.implicitWidth + 12
            implicitHeight: 18
            radius: 5
            color: "transparent"
            border.width: 1
            border.color: Theme.withAlpha(Theme.accent, 0.6)
            Text {
                id: betaText
                anchors.centerIn: parent
                text: "BETA"
                color: Theme.accent
                font.pixelSize: Theme.fontCaption - 1
                font.weight: Font.Bold
                font.letterSpacing: 1.2
            }
        }
        Item { implicitWidth: 6 }
        StatusChip {
            text: Theme.stateLabel(bar.st)
            tone: Theme.stateColor(bar.st)
            pulse: bar.st === "listening" || bar.st === "thinking" || bar.st === "awaiting_confirmation"
        }
        StatusChip { text: bar.aiText(); tone: bar.aiTone(); pulse: bar.conn === "connecting" || bar.conn === "reconnecting" }
        StatusChip {
            text: statusModel.listening ? "Mic on" : "Mic off"
            tone: statusModel.listening ? Theme.listening : Theme.textFaint
        }
        StatusChip {
            visible: statusModel.mediaPlaying && (settingsModel.values.voice || {}).wake_word_during_media !== false
            text: "♪ Say “" + statusModel.assistantName + "…”"
            tone: Theme.listening
        }
        StatusChip {
            id: screenChip
            property bool flashing: false
            text: statusModel.screenActive ? (statusModel.screenPaused ? "Screen paused" : "LIVE SCREEN")
                : flashing ? "SCREEN SNAPSHOT" : "Screen off"
            tone: statusModel.screenActive || flashing ? Theme.danger : Theme.textFaint
            pulse: (statusModel.screenActive && statusModel.screenPaused === "") || flashing
            property int serial: statusModel.snapshotSerial
            onSerialChanged: if (serial > 0) { flashing = true; flashTimer.restart() }
            Timer { id: flashTimer; interval: 4000; onTriggered: screenChip.flashing = false }
        }
        Item { Layout.fillWidth: true }
        Text {
            visible: statusModel.model !== ""
            text: statusModel.model
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            font.family: Theme.mono
            elide: Text.ElideRight
            Layout.maximumWidth: 260
        }
        Text {
            id: clock
            color: Theme.text
            font.pixelSize: Theme.fontBody
            font.weight: Font.Medium
            text: Qt.formatTime(new Date(), "h:mm AP")
            Timer {
                interval: 1000; running: true; repeat: true
                onTriggered: clock.text = Qt.formatTime(new Date(), "h:mm AP")
            }
        }
    }
}
