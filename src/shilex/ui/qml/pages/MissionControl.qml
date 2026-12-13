import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"
import "../cards"

Item {
    id: page
    signal manageConnections()
    signal setupRequested()
    signal rehearsalRequested()
    signal toolsRequested()
    readonly property string st: statusModel.assistantState
    readonly property bool wide: width >= 1120
    readonly property bool shortView: height < 560
    property bool showOverview: false
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: page.width < 850 ? 14 : 24
        spacing: page.shortView ? 12 : 18
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                spacing: 6
                Text { text: "01 / YOUR WORKSPACE"; color: Theme.gold; font.pixelSize: Theme.fontCaption; font.family: Theme.mono; font.letterSpacing: 1.5 }
                Text { text: "Mission control"; color: Theme.text; font.pixelSize: page.shortView ? 24 : 30; font.weight: Font.Light; font.letterSpacing: -0.4 }
                Text { visible: !page.shortView; text: "A familiar voice. A new presence."; color: Theme.textMuted; font.pixelSize: Theme.fontBody }
            }
            Item { Layout.fillWidth: true }
            AppButton {
                objectName: "dailyToolsButton"
                text: "Tools"
                iconName: "bolt"
                onClicked: page.toolsRequested()
            }
            AppButton {
                objectName: "rehearsalButton"
                text: "Rehearse"
                iconName: "activity"
                onClicked: page.rehearsalRequested()
            }
            AppButton {
                visible: !page.wide
                text: page.showOverview ? "Conversation" : "Overview"
                iconName: page.showOverview ? "activity" : "calendar"
                kind: "ghost"
                onClicked: page.showOverview = !page.showOverview
            }
            ColumnLayout {
                visible: page.wide
                spacing: 5
                Text { Layout.alignment: Qt.AlignRight; text: "DESKTOP ASSISTANT"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1.4 }
                Text { Layout.alignment: Qt.AlignRight; text: statusModel.model || "Choose your AI in Settings"; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; font.family: Theme.mono; elide: Text.ElideRight; Layout.maximumWidth: 330 }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16
            PresencePanel {
                Layout.preferredWidth: page.width < 850 ? 242 : page.wide ? 350 : 320
                Layout.minimumWidth: 210
                Layout.fillHeight: true
            }
            ColumnLayout {
                visible: page.wide || !page.showOverview
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 245
                spacing: 12
                GlassPanel {
                    visible: statusModel.needsSetup
                    Layout.fillWidth: true
                    implicitHeight: setupContents.implicitHeight + 24
                    tint: Theme.gold
                    RowLayout {
                        id: setupContents
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 10
                        Icon { name: "key"; color: Theme.gold; implicitWidth: 20; implicitHeight: 20; visible: page.width >= 900 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Text { text: "Give your assistant a voice"; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { visible: !page.shortView; text: "Connect Gemini. Quick actions already work."; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                        AppButton { text: "Connect"; kind: "primary"; onClicked: page.setupRequested() }
                    }
                }
                ScrollView {
                    visible: tasksModel.hasCurrent
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(taskTimeline.implicitHeight, page.height * 0.38)
                    contentWidth: availableWidth
                    contentHeight: taskTimeline.implicitHeight
                    clip: true
                    TaskTimeline { id: taskTimeline; width: parent.width }
                }
                TranscriptView { Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 80 }
            }
            ScrollView {
                visible: page.wide || page.showOverview
                Layout.preferredWidth: page.wide ? 258 : 320
                Layout.fillWidth: !page.wide
                Layout.fillHeight: true
                contentWidth: availableWidth
                clip: true
                ColumnLayout {
                    width: parent.width
                    spacing: 12
                    SystemCard { Layout.fillWidth: true }
                    TodayCard { Layout.fillWidth: true }
                    MailCard { Layout.fillWidth: true }
                    ConnectionsCard { Layout.fillWidth: true; onManageRequested: page.manageConnections() }
                    ActivityCard { Layout.fillWidth: true }
                }
            }
        }
    }
}
