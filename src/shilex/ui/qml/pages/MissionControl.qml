import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"
import "../cards"

Item {
    id: page
    signal manageConnections()
    signal setupRequested()
    readonly property string st: statusModel.assistantState
    readonly property bool working: st === "executing" || st === "awaiting_confirmation"
    readonly property bool wide: width >= 1180

    RowLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 18

        // LEFT — assistant core
        ColumnLayout {
            Layout.preferredWidth: 260
            Layout.fillHeight: true
            spacing: 10
            Item { Layout.preferredHeight: page.working ? 4 : 30; Behavior on Layout.preferredHeight { NumberAnimation { duration: Theme.slow } } }
            CoreOrb {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: page.working ? 170 : 240
                Layout.preferredHeight: Layout.preferredWidth
                Behavior on Layout.preferredWidth { NumberAnimation { duration: Theme.slow; easing.type: Easing.OutCubic } }
                mode: page.st
                micLevel: statusModel.micLevel
                speakerLevel: statusModel.speakerLevel
                gestureSerial: statusModel.gestureSerial
                handVisible: statusModel.handVisible
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: Theme.stateLabel(page.st)
                color: Theme.stateColor(page.st)
                font.pixelSize: Theme.fontTitle
                font.weight: Font.Bold
                font.letterSpacing: 3
                Behavior on color { ColorAnimation { duration: Theme.normal } }
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: 240
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                text: statusModel.stateDetail !== "" ? statusModel.stateDetail
                    : page.st === "listening" ? (statusModel.userSpeaking ? "Hearing you…" : "Go ahead, I'm listening")
                    : page.st === "idle" ? "Press the mic or type a command"
                    : ""
            }
            Item { Layout.fillHeight: true }
        }

        // CENTER — setup, current task, conversation
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 14

            GlassPanel {
                visible: statusModel.needsSetup
                Layout.fillWidth: true
                implicitHeight: 76
                tint: Theme.accent
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Theme.pad
                    spacing: 14
                    Icon { name: "key"; color: Theme.accent; implicitWidth: 24; implicitHeight: 24 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text { text: "Connect Gemini to start talking"; color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold }
                        Text { text: "Quick actions (⚡) already work without it."; color: Theme.textMuted; font.pixelSize: Theme.fontSmall }
                    }
                    AppButton { text: "Add API key"; kind: "primary"; onClicked: page.setupRequested() }
                }
            }

            TaskTimeline {
                visible: tasksModel.hasCurrent
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
            }

            TranscriptView {
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
        }

        // RIGHT — personal dashboard
        ScrollView {
            visible: page.wide
            Layout.preferredWidth: 300
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: parent.width
                spacing: 12
                TodayCard { Layout.fillWidth: true }
                MailCard { Layout.fillWidth: true }
                SystemCard { Layout.fillWidth: true }
                ConnectionsCard { Layout.fillWidth: true; onManageRequested: page.manageConnections() }
                ActivityCard { Layout.fillWidth: true }
            }
        }
    }
}
