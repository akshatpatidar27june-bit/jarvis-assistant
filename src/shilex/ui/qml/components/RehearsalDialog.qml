import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: rehearsal
    objectName: "rehearsalDialog"
    anchors.centerIn: Overlay.overlay
    width: Math.min(620, Overlay.overlay.width - 28)
    height: Math.min(implicitHeight, Overlay.overlay.height - 28)
    padding: 20
    modal: true
    focus: true
    closePolicy: busy ? Popup.NoAutoClose : Popup.CloseOnEscape

    property string selectedId: ""
    property string message: ""
    property bool busy: false
    property var selectedSteps: []
    property bool valid: false
    readonly property var routines: routinesModel.items
    readonly property int routineIndex: routines.findIndex(routine => routine.id === selectedId)

    function choose(index) {
        steps.clear()
        const routine = routines[index]
        selectedId = routine ? routine.id : ""
        if (routine) {
            for (const instruction of routine.steps)
                steps.append({instruction: instruction, included: true})
        }
        message = ""
        updateSelection()
    }

    function updateSelection() {
        const selected = []
        for (let i = 0; i < steps.count; ++i) {
            const step = steps.get(i)
            if (step.included)
                selected.push(step.instruction.trim())
        }
        selectedSteps = selected
        valid = selected.length > 0 && selected.every(step => step !== "")
    }

    function moveStep(from, to) {
        steps.move(from, to, 1)
        updateSelection()
    }

    onAboutToShow: {
        choose(routines.length > 0 ? 0 : -1)
        core.refreshRoutines()
    }
    onRoutinesChanged: {
        if (visible && !selectedId && routines.length > 0)
            choose(0)
    }

    Connections {
        target: core
        function onRehearsalFinished(error) {
            if (!rehearsal.busy) return
            rehearsal.busy = false
            rehearsal.message = error
            if (!error) rehearsal.close()
        }
    }

    ListModel { id: steps }
    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.62) }

    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            spacing: 9
            Icon { name: "activity"; color: Theme.accent; implicitWidth: 20; implicitHeight: 20 }
            Text {
                text: "Rehearsal Mode"
                color: Theme.text
                font.pixelSize: Theme.fontHeading
                font.weight: Font.DemiBold
            }
        }
        Text {
            text: "Edit, reorder, or skip steps for this run. Approval prompts still apply."
            color: Theme.textMuted
            font.pixelSize: Theme.fontBody
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
        ComboBox {
            objectName: "rehearsalRoutinePicker"
            Layout.fillWidth: true
            model: rehearsal.routines
            textRole: "name"
            currentIndex: rehearsal.routineIndex
            enabled: count > 0 && !rehearsal.busy
            displayText: count > 0 ? currentText : "No saved routines"
            Accessible.name: "Saved routine"
            onActivated: index => rehearsal.choose(index)
        }
        Text {
            visible: rehearsal.routines.length === 0
            text: "Create a routine in Settings → Routines to rehearse it here."
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
        ScrollView {
            visible: steps.count > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(300, stepColumn.implicitHeight)
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                id: stepColumn
                width: parent.width
                spacing: 6
                Repeater {
                    model: steps
                    GlassPanel {
                        id: row
                        required property int index
                        required property string instruction
                        required property bool included
                        Layout.fillWidth: true
                        implicitHeight: controls.implicitHeight + 12
                        color: row.included ? Theme.surface : Theme.bgRaised
                        RowLayout {
                            id: controls
                            anchors.fill: parent
                            anchors.margins: 6
                            spacing: 5
                            enabled: !rehearsal.busy
                            CheckBox {
                                objectName: "rehearsalInclude" + row.index
                                checked: row.included
                                Accessible.name: "Include step " + (row.index + 1)
                                onToggled: {
                                    steps.setProperty(row.index, "included", checked)
                                    rehearsal.updateSelection()
                                }
                            }
                            Text {
                                text: (row.index + 1).toString().padStart(2, "0")
                                color: Theme.textFaint
                                font.family: Theme.mono
                                font.pixelSize: Theme.fontSmall
                            }
                            TextField {
                                objectName: "rehearsalStep" + row.index
                                Layout.fillWidth: true
                                implicitHeight: 36
                                text: row.instruction
                                enabled: row.included
                                color: row.included ? Theme.text : Theme.textMuted
                                font.pixelSize: Theme.fontBody
                                Accessible.name: "Step " + (row.index + 1)
                                onTextEdited: {
                                    steps.setProperty(row.index, "instruction", text)
                                    rehearsal.updateSelection()
                                }
                                background: Rectangle {
                                    radius: Theme.radiusSmall
                                    color: "transparent"
                                    border.width: parent.activeFocus ? 1 : 0
                                    border.color: Theme.accent
                                }
                            }
                            AppButton {
                                objectName: "rehearsalUp" + row.index
                                text: "↑"
                                Accessible.name: "Move step " + (row.index + 1) + " up"
                                leftPadding: 10; rightPadding: 10
                                enabled: row.index > 0
                                onClicked: rehearsal.moveStep(row.index, row.index - 1)
                            }
                            AppButton {
                                objectName: "rehearsalDown" + row.index
                                text: "↓"
                                Accessible.name: "Move step " + (row.index + 1) + " down"
                                leftPadding: 10; rightPadding: 10
                                enabled: row.index < steps.count - 1
                                onClicked: rehearsal.moveStep(row.index, row.index + 1)
                            }
                        }
                    }
                }
            }
        }
        Text {
            visible: rehearsal.message !== ""
            text: rehearsal.message
            color: Theme.gold
            font.pixelSize: Theme.fontSmall
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                visible: steps.count > 0
                text: rehearsal.selectedSteps.length + " of " + steps.count + " steps selected"
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
            }
            Item { Layout.fillWidth: true }
            AppButton {
                text: "Close"
                kind: "ghost"
                enabled: !rehearsal.busy
                onClicked: rehearsal.close()
            }
            AppButton {
                objectName: "rehearsalRun"
                text: rehearsal.busy ? "Connecting…" : "Run plan"
                kind: "primary"
                enabled: !rehearsal.busy && rehearsal.valid && rehearsal.routineIndex >= 0
                onClicked: {
                    rehearsal.busy = true
                    rehearsal.message = ""
                    core.runRehearsal(rehearsal.selectedId, rehearsal.selectedSteps)
                }
            }
        }
    }
}
