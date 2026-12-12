import QtQuick
import QtQuick.Layouts

Rectangle {
    id: bar
    implicitHeight: 72
    color: Theme.bgRaised
    readonly property string st: statusModel.assistantState
    readonly property string conn: statusModel.connectionState
    function aiText() {
        switch (conn) {
        case "connected": case "recovered": return "Gemini Live"
        case "connecting": return "AI connecting…"
        case "reconnecting": return "AI reconnecting…"
        case "backoff": return "AI retrying"
        case "degraded": return "AI slow"
        case "offline": return "AI offline"
        default: return statusModel.needsSetup ? "AI needs setup" : "AI standby"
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
        anchors.leftMargin: 22
        anchors.rightMargin: 22
        spacing: bar.width < 1000 ? 14 : 24
        Rectangle {
            implicitWidth: 36; implicitHeight: 38; radius: 11
            color: Theme.withAlpha(Theme.accent, 0.07)
            border.width: 1; border.color: Theme.withAlpha(Theme.accent, 0.3)
            Text { anchors.centerIn: parent; text: statusModel.assistantName.charAt(0); color: Theme.accent; font.pixelSize: 24; font.weight: Font.Light }
            Rectangle { x: parent.width - 6; y: 4; width: 4; height: 4; radius: 2; color: Theme.gold }
        }
        ColumnLayout {
            spacing: 4
            Layout.preferredWidth: bar.width < 1000 ? 100 : 132
            Text {
                text: statusModel.appName
                color: Theme.text
                font.pixelSize: 19
                font.weight: Font.DemiBold
                font.letterSpacing: 4
            }
            Text {
                text: "PERSONAL INTELLIGENCE"
                visible: bar.width >= 1000
                color: Theme.textFaint
                font.pixelSize: Theme.fontCaption
                font.letterSpacing: 0.8
            }
        }
        Rectangle { implicitWidth: 1; implicitHeight: 28; color: Theme.border }
        Flow {
            Layout.fillWidth: true
            Layout.preferredHeight: childrenRect.height
            spacing: 7
            StatusChip {
                text: Theme.stateLabel(bar.st)
                tone: Theme.stateColor(bar.st)
                pulse: bar.st === "listening" || bar.st === "thinking" || bar.st === "awaiting_confirmation"
            }
            StatusChip { text: bar.aiText(); tone: bar.aiTone(); pulse: bar.conn === "connecting" || bar.conn === "reconnecting" }
            StatusChip { text: statusModel.listening ? "Mic on" : "Mic off"; tone: statusModel.listening ? Theme.listening : Theme.textFaint }
            StatusChip {
                visible: statusModel.mediaPlaying && (settingsModel.values.voice || {}).wake_word_during_media !== false
                text: "Say “" + statusModel.assistantName + "…”"
                tone: Theme.listening
            }
            StatusChip {
                id: screenChip
                property bool flashing: false
                text: statusModel.screenActive ? (statusModel.screenPaused ? "Screen paused" : "LIVE SCREEN") : flashing ? "SCREEN SNAPSHOT" : "Screen off"
                tone: statusModel.screenActive || flashing ? Theme.danger : Theme.textFaint
                pulse: (statusModel.screenActive && statusModel.screenPaused === "") || flashing
                property int serial: statusModel.snapshotSerial
                onSerialChanged: if (serial > 0) { flashing = true; flashTimer.restart() }
                Timer { id: flashTimer; interval: 4000; onTriggered: screenChip.flashing = false }
            }
        }
        ColumnLayout {
            visible: bar.width >= 1060
            spacing: 3
            Text {
                id: clock
                Layout.alignment: Qt.AlignRight
                color: Theme.text
                font.pixelSize: Theme.fontTitle
                font.family: Theme.mono
                text: Qt.formatTime(new Date(), "hh:mm AP")
                Timer {
                    interval: 1000; running: bar.visible; repeat: true
                    onTriggered: { clock.text = Qt.formatTime(new Date(), "hh:mm AP"); date.text = Qt.formatDate(new Date(), "ddd, dd MMM").toUpperCase() }
                }
            }
            Text { id: date; Layout.alignment: Qt.AlignRight; text: Qt.formatDate(new Date(), "ddd, dd MMM").toUpperCase(); color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1 }
        }
        AppButton {
            objectName: "desktopCompanionToggle"
            readonly property bool pinned: !!(settingsModel.values.appearance || {}).floating_companion
            text: pinned ? "Companion on" : "Companion"
            iconName: "pin"
            kind: pinned ? "secondary" : "ghost"
            onClicked: core.updateSetting("appearance", "floating_companion", !pinned)
        }
        Text {
            visible: bar.width >= 1400 && (statusModel.version === "" || statusModel.version.startsWith("0."))
            text: "BETA"
            color: Theme.gold
            font.pixelSize: Theme.fontCaption
            font.letterSpacing: 1.5
        }
    }
}
