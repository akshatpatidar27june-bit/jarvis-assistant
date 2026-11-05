import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../../components"
import ".."

// Settings → Routines: one phrase runs several steps.
ColumnLayout {
    id: panel
    spacing: 16
    readonly property string name: statusModel.assistantName
    property bool adding: false
    Component.onCompleted: core.refreshRoutines()

    component Box: TextArea {
        Layout.fillWidth: true
        wrapMode: TextEdit.Wrap
        color: Theme.text
        placeholderTextColor: Theme.textFaint
        font.pixelSize: Theme.fontSmall
        background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface; border.width: 1; border.color: parent.activeFocus ? Theme.accent : Theme.borderStrong }
    }

    // Editor used for existing routines and for a new one.
    component Editor: ColumnLayout {
        id: editor
        property string routineId: ""
        property string initialName: ""
        property var initialPhrases: []
        property var initialSteps: []
        spacing: 8
        Layout.fillWidth: true
        Box { id: title; text: editor.initialName; placeholderText: "Name, e.g. Good morning"; implicitHeight: 36 }
        Text { text: "Say any of these to start it (comma-separated)"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption }
        Box { id: phrases; text: editor.initialPhrases.join(", "); placeholderText: "good morning, subah ki briefing"; implicitHeight: 36 }
        Text { text: "Steps, one per line — " + panel.name + " does them in order; approvals still apply"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption }
        Box { id: steps; text: editor.initialSteps.join("\n"); placeholderText: "Tell me today's calendar\nSet volume to 20%"; implicitHeight: 120 }
        RowLayout {
            spacing: 8
            AppButton {
                text: "Save"; kind: "primary"
                enabled: title.text.trim() !== "" && steps.text.trim() !== ""
                onClicked: { core.saveRoutine(editor.routineId, title.text, steps.text, phrases.text); if (!editor.routineId) panel.adding = false }
            }
            AppButton { visible: editor.routineId !== ""; text: "Delete"; kind: "danger"; onClicked: core.deleteRoutine(editor.routineId) }
            AppButton { visible: editor.routineId === ""; text: "Cancel"; kind: "ghost"; onClicked: panel.adding = false }
        }
    }

    SettingsSection {
        title: "Routines"
        description: "One phrase runs several steps. Say “" + name + ", good morning” or the routine's phrase. "
                     + "You can also ask " + name + " to make a routine for you."
        Text {
            visible: routinesModel.error !== ""
            text: routinesModel.error; color: Theme.danger; font.pixelSize: Theme.fontSmall
        }
        AppButton { visible: !panel.adding; text: "New routine"; kind: "primary"; onClicked: panel.adding = true }
        Editor { visible: panel.adding }
    }
    Repeater {
        model: routinesModel.items
        SettingsSection {
            required property var modelData
            title: modelData.name
            Editor {
                routineId: modelData.id
                initialName: modelData.name
                initialPhrases: modelData.phrases
                initialSteps: modelData.steps
            }
        }
    }
}
