import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Everything the assistant remembers — searchable, editable, deletable.
Item {
    id: page
    readonly property var categories: ["preference", "fact", "person", "routine"]

    component Input: TextField {
        implicitHeight: 38
        color: Theme.text
        placeholderTextColor: Theme.textFaint
        font.pixelSize: Theme.fontBody
        leftPadding: 12
        background: Rectangle {
            radius: Theme.radiusSmall; color: Theme.surface; border.width: 1
            border.color: parent.activeFocus ? Theme.accent : Theme.borderStrong
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 4
                Text { text: "Memory"; color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold }
                Text {
                    text: "What " + statusModel.assistantName + " remembers about you. Stored only on this computer. "
                          + "Pinned items are applied in every conversation."
                    color: Theme.textMuted; font.pixelSize: Theme.fontBody
                    wrapMode: Text.WordWrap; Layout.preferredWidth: 640
                }
            }
            Item { Layout.fillWidth: true }
            Input {
                id: search
                Layout.preferredWidth: 280
                placeholderText: "Search memory…"
                onTextChanged: searchTimer.restart()
                Timer { id: searchTimer; interval: 250; onTriggered: core.refreshMemory(search.text) }
            }
        }

        GlassPanel {
            Layout.fillWidth: true
            implicitHeight: addRow.implicitHeight + 2 * Theme.pad
            RowLayout {
                id: addRow
                anchors.fill: parent
                anchors.margins: Theme.pad
                spacing: 10
                Input {
                    id: newText
                    Layout.fillWidth: true
                    placeholderText: "Add something to remember, e.g. “I edit videos in the mornings”"
                    onAccepted: addButton.clicked()
                }
                AppCombo { id: newCategory; implicitWidth: 140; model: page.categories }
                RowLayout {
                    spacing: 6
                    AppSwitch { id: newPinned }
                    Text { text: "Pin"; color: Theme.textMuted; font.pixelSize: Theme.fontSmall }
                }
                AppButton {
                    id: addButton
                    text: "Add"
                    kind: "primary"
                    enabled: newText.text.trim() !== ""
                    onClicked: {
                        core.addMemory(newText.text.trim(), page.categories[newCategory.currentIndex], newPinned.checked)
                        newText.text = ""; newPinned.checked = false
                    }
                }
            }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 10
            model: memoryModel.items
            ScrollBar.vertical: ScrollBar {}

            delegate: GlassPanel {
                id: card
                required property var modelData
                property bool editing: false
                property bool confirmDelete: false
                width: ListView.view.width - 12
                implicitHeight: body.implicitHeight + 2 * Theme.pad
                tint: modelData.pinned ? Theme.accent : "transparent"

                RowLayout {
                    id: body
                    anchors.fill: parent
                    anchors.margins: Theme.pad
                    spacing: 12
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        RowLayout {
                            spacing: 8
                            StatusChip { text: card.modelData.category; tone: Theme.textMuted }
                            StatusChip { visible: card.modelData.pinned; text: "pinned"; tone: Theme.accent }
                            Text {
                                text: "Used " + card.modelData.use_count + "×"
                                color: Theme.textFaint; font.pixelSize: Theme.fontCaption
                            }
                        }
                        Text {
                            visible: !card.editing
                            text: card.modelData.content
                            color: Theme.text
                            font.pixelSize: Theme.fontBody + 1
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                            textFormat: Text.PlainText
                        }
                        Input {
                            id: editor
                            visible: card.editing
                            Layout.fillWidth: true
                            text: card.modelData.content
                            onAccepted: save.clicked()
                        }
                    }
                    RowLayout {
                        Layout.alignment: Qt.AlignTop
                        spacing: 4
                        AppButton {
                            id: save
                            visible: card.editing
                            text: "Save"; kind: "primary"; implicitHeight: 32
                            onClicked: {
                                core.updateMemory(card.modelData.id, editor.text.trim(),
                                                  card.modelData.category, card.modelData.pinned)
                                card.editing = false
                            }
                        }
                        IconButton {
                            visible: !card.editing && !card.confirmDelete
                            iconName: "pin"; tip: card.modelData.pinned ? "Unpin" : "Pin (apply in every conversation)"
                            active: card.modelData.pinned
                            onClicked: core.updateMemory(card.modelData.id, card.modelData.content,
                                                         card.modelData.category, !card.modelData.pinned)
                        }
                        IconButton {
                            visible: !card.editing && !card.confirmDelete
                            iconName: "edit"; tip: "Edit"
                            onClicked: { editor.text = card.modelData.content; card.editing = true }
                        }
                        IconButton {
                            visible: !card.editing && !card.confirmDelete
                            iconName: "trash"; tip: "Delete"; iconColor: Theme.danger
                            onClicked: card.confirmDelete = true
                        }
                        AppButton {
                            visible: card.confirmDelete
                            text: "Delete"; kind: "danger"; implicitHeight: 32
                            onClicked: core.deleteMemory(card.modelData.id)
                        }
                        AppButton {
                            visible: card.confirmDelete || card.editing
                            text: "Cancel"; kind: "ghost"; implicitHeight: 32
                            onClicked: { card.confirmDelete = false; card.editing = false }
                        }
                    }
                }
            }

            Text {
                anchors.centerIn: parent
                visible: list.count === 0
                text: memoryModel.query !== "" ? "Nothing matches “" + memoryModel.query + "”."
                    : "Nothing remembered yet. Say “yaad rakhna, main mornings mein editing karta hoon”."
                color: Theme.textMuted
                font.pixelSize: Theme.fontBody
            }
        }
    }
}
