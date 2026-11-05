import QtQuick
import QtQuick.Layouts

// The task currently being worked on, step by step.
GlassPanel {
    id: panel
    readonly property var task: tasksModel.current
    readonly property string taskState: task && task.state ? task.state : ""
    readonly property bool live: taskState === "running" || taskState === "created"
                                 || taskState === "retrying" || taskState === "waiting_confirmation"
    tint: live ? Theme.stateColor(taskState === "waiting_confirmation" ? "awaiting_confirmation" : "executing")
               : taskState === "failed" ? Theme.danger : "transparent"
    emphasized: live
    implicitHeight: content.implicitHeight + 2 * Theme.pad

    function stateText(s) {
        switch (s) {
        case "running": case "created": return "In progress"
        case "retrying": return "Retrying"
        case "waiting_confirmation": return "Waiting for your approval"
        case "completed": return "Done"
        case "failed": return "Failed"
        case "cancelled": return "Stopped"
        default: return ""
        }
    }

    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            SectionLabel { text: "Current task" }
            Item { Layout.fillWidth: true }
            Text {
                text: panel.stateText(panel.taskState)
                color: Theme.stateColor(panel.taskState === "completed" ? "success"
                     : panel.taskState === "failed" ? "error"
                     : panel.taskState === "waiting_confirmation" ? "awaiting_confirmation"
                     : panel.live ? "executing" : "offline")
                font.pixelSize: Theme.fontSmall
                font.weight: Font.DemiBold
            }
        }
        Text {
            text: panel.task && panel.task.title ? panel.task.title.toUpperCase() : ""
            color: Theme.text
            font.pixelSize: Theme.fontTitle
            font.weight: Font.Bold
            font.letterSpacing: 0.8
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        Repeater {
            model: panel.task && panel.task.steps ? panel.task.steps : []
            StepRow {
                required property var modelData
                Layout.fillWidth: true
                label: modelData.label
                stepState: modelData.state
                detail: modelData.detail || ""
            }
        }
        Text {
            visible: panel.taskState === "failed" || panel.taskState === "cancelled"
            text: panel.task && panel.task.error ? panel.task.error : ""
            color: panel.taskState === "failed" ? Theme.danger : Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
}
