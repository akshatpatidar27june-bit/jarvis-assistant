import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: companion
    objectName: "desktopCompanion"
    title: statusModel.assistantName + " companion"
    transientParent: null
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: "transparent"
    width: 352
    height: content.implicitHeight + 28
    x: Screen.virtualX + Screen.width - width - 24
    y: Screen.virtualY + 84

    property bool expanded: false
    property string notice: ""
    readonly property string state: statusModel.assistantState
    readonly property string folder: (settingsModel.values.recordings || {}).folder || ""
    readonly property bool working: tasksModel.activeCount > 0
    signal openDashboard()

    onWorkingChanged: if (working && visible) expanded = true

    FolderDialog {
        id: locationDialog
        title: "Choose your OBS recording folder"
        onAccepted: core.setRecordingsFolder(selectedFolder)
    }
    Timer { id: noticeTimer; interval: 8000; onTriggered: companion.notice = "" }
    Connections {
        target: noticesModel
        function onPosted() {
            if (companion.visible) {
                companion.notice = noticesModel.message
                noticeTimer.restart()
            }
        }
    }

    GlassPanel {
        anchors.fill: parent
        color: Theme.bgRaised
        tint: Theme.stateColor(companion.state)
        emphasized: true
    }

    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Item {
                Layout.fillWidth: true
                implicitHeight: 28
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: statusModel.assistantName
                    color: Theme.text
                    font.pixelSize: Theme.fontBody
                    font.weight: Font.DemiBold
                    font.letterSpacing: 2.5
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    property point lastPoint
                    onPressed: mouse => lastPoint = mapToGlobal(mouse.x, mouse.y)
                    onPositionChanged: mouse => {
                        if (!pressed) return
                        const point = mapToGlobal(mouse.x, mouse.y)
                        companion.x += point.x - lastPoint.x
                        companion.y += point.y - lastPoint.y
                        lastPoint = point
                    }
                }
            }
            AppButton { text: "Dashboard"; kind: "ghost"; onClicked: companion.openDashboard() }
            AppButton {
                objectName: "companionHide"
                text: "×"
                Accessible.name: "Hide companion"
                leftPadding: 8; rightPadding: 8
                kind: "ghost"
                onClicked: core.updateSetting("appearance", "floating_companion", false)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            CoreOrb {
                objectName: "companionAvatar"
                Layout.preferredWidth: 95
                Layout.preferredHeight: 108
                mode: companion.state
                micLevel: statusModel.micLevel
                speakerLevel: statusModel.speakerLevel
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                StatusChip { text: Theme.stateLabel(companion.state); tone: Theme.stateColor(companion.state) }
                Text {
                    Layout.fillWidth: true
                    text: statusModel.listening ? "Mic on"
                          : statusModel.needsSetup ? "Connect Gemini to talk"
                          : statusModel.stateDetail || "Mic off"
                    color: statusModel.listening ? Theme.listening : Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                    elide: Text.ElideRight
                }
                VoiceScope {
                    Layout.fillWidth: true
                    level: companion.state === "speaking" ? statusModel.speakerLevel : statusModel.micLevel
                    active: statusModel.listening || companion.state === "speaking"
                    tone: Theme.stateColor(companion.state)
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            AppButton {
                objectName: "companionTalk"
                text: statusModel.listening ? "Mic off" : "Talk"
                iconName: statusModel.listening ? "mute" : "mic"
                kind: "primary"
                onClicked: core.toggleListening()
            }
            AppButton {
                objectName: "companionStop"
                text: "Stop"
                kind: "danger"
                onClicked: core.interrupt()
            }
            Item { Layout.fillWidth: true }
            AppButton {
                objectName: "companionTasks"
                text: companion.expanded ? "Hide tasks" : "Tasks"
                kind: "ghost"
                onClicked: companion.expanded = !companion.expanded
            }
        }
        Text {
            Layout.fillWidth: true
            visible: companion.notice !== ""
            text: companion.notice
            color: Theme.gold
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            elide: Text.ElideRight
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: companion.expanded
            spacing: 10
            ScrollView {
                id: taskView
                visible: tasksModel.hasCurrent
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(225, timeline.implicitHeight)
                contentWidth: availableWidth
                contentHeight: timeline.implicitHeight
                clip: true
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                TaskTimeline { id: timeline; width: taskView.availableWidth }
            }
            SectionLabel { text: "Recording check" }
            Text {
                Layout.fillWidth: true
                text: companion.folder || "Choose the folder where OBS saves recordings."
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                elide: Text.ElideMiddle
            }
            RowLayout {
                Layout.fillWidth: true
                AppButton { text: "Folder…"; onClicked: locationDialog.open() }
                AppButton {
                    objectName: "companionCheck"
                    text: "Check audio"
                    enabled: companion.folder !== "" && !companion.working
                    onClicked: core.runQuickAction("recording_check")
                }
                AppButton {
                    text: "Check & open"
                    enabled: companion.folder !== "" && !companion.working
                    onClicked: core.runQuickAction("recording_open")
                }
            }
        }
    }
}
