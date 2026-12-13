import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: panel
    objectName: "dailyToolsDialog"
    anchors.centerIn: Overlay.overlay
    width: Math.min(650, Overlay.overlay.width - 24)
    height: Math.min(475, Overlay.overlay.height - 24)
    padding: 18
    modal: true
    focus: true
    closePolicy: utilitiesModel.highlightBusy ? Popup.NoAutoClose : Popup.CloseOnEscape
    property int tab: 0
    readonly property bool historyOn: !!(settingsModel.values.privacy || {}).clipboard_history
    onTabChanged: utilitiesModel.showHistory(visible && tab === 1)
    onOpened: utilitiesModel.showHistory(tab === 1)
    onClosed: {
        utilitiesModel.showHistory(false)
        utilitiesModel.clearHighlight()
    }
    Connections {
        target: utilitiesModel
        function onHighlightSent() { panel.close() }
        function onTimerCreated() { timerLabel.clear() }
    }

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.64) }

    component CopyText: Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: Theme.textMuted
        font.pixelSize: Theme.fontBody
    }
    component Field: TextField {
        color: Theme.text
        placeholderTextColor: Theme.textFaint
        maximumLength: 160
        implicitHeight: 38
        leftPadding: 10
        background: Rectangle {
            radius: Theme.radiusSmall
            color: Theme.surface
            border.width: 1
            border.color: parent.activeFocus ? Theme.accent : Theme.borderStrong
        }
    }

    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: "Daily tools"
                color: Theme.text
                font.pixelSize: Theme.fontHeading
                font.weight: Font.DemiBold
            }
            AppButton {
                text: "Close"
                kind: "ghost"
                enabled: !utilitiesModel.highlightBusy
                onClicked: panel.close()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: ["Highlight", "Clipboard", "Timers"]
                AppButton {
                    required property int index
                    required property string modelData
                    objectName: "dailyToolsTab" + index
                    Layout.fillWidth: true
                    text: modelData
                    kind: panel.tab === index ? "primary" : "secondary"
                    onClicked: panel.tab = index
                }
            }
        }
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: panel.tab

            ColumnLayout {
                spacing: 10
                CopyText {
                    text: Qt.platform.os !== "windows" && Qt.platform.os !== "osx"
                        ? "Highlight-and-Ask is available on Windows and macOS."
                        : highlightHotkey ? "Select text in another app and press "
                            + (Qt.platform.os === "osx" ? "⌘⇧F8." : "Ctrl+Shift+F8.")
                        : "Select text in another app, then ask JARVIS by voice to explain it. "
                          + "The global shortcut is unavailable in this session."
                }
                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: availableWidth
                    clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    TextArea {
                        objectName: "highlightPreview"
                        readOnly: true
                        textFormat: TextEdit.PlainText
                        text: utilitiesModel.selection
                        placeholderText: "Selected text will appear here before you send it to Gemini."
                        placeholderTextColor: Theme.textFaint
                        color: Theme.text
                        wrapMode: TextEdit.Wrap
                        selectByMouse: true
                        background: GlassPanel { color: Theme.surface }
                    }
                }
                CopyText {
                    visible: utilitiesModel.highlightMessage !== ""
                    color: Theme.gold
                    text: utilitiesModel.highlightMessage
                }
                RowLayout {
                    Layout.alignment: Qt.AlignRight
                    AppButton {
                        text: "Summarize"
                        enabled: utilitiesModel.selection !== "" && !utilitiesModel.highlightBusy
                        onClicked: utilitiesModel.askHighlight("summarize")
                    }
                    AppButton {
                        text: "Fix grammar"
                        enabled: utilitiesModel.selection !== "" && !utilitiesModel.highlightBusy
                        onClicked: utilitiesModel.askHighlight("grammar")
                    }
                    AppButton {
                        objectName: "highlightExplain"
                        text: utilitiesModel.highlightBusy ? "Working…" : "Explain"
                        kind: "primary"
                        enabled: utilitiesModel.selection !== "" && !utilitiesModel.highlightBusy
                        onClicked: utilitiesModel.askHighlight("explain")
                    }
                }
            }

            ColumnLayout {
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    CopyText {
                        text: panel.historyOn
                            ? "Recording up to 20 text items for this session."
                            : "History is paused. You control when it records new copies."
                    }
                    AppButton {
                        objectName: "clipboardHistoryToggle"
                        text: panel.historyOn ? "Pause" : "Enable"
                        kind: panel.historyOn ? "secondary" : "primary"
                        onClicked: core.updateSetting("privacy", "clipboard_history", !panel.historyOn)
                    }
                    AppButton {
                        objectName: "clipboardClear"
                        text: "Clear"
                        kind: "ghost"
                        enabled: utilitiesModel.clipboardItems.length > 0
                        onClicked: utilitiesModel.clearHistory()
                    }
                }
                CopyText {
                    visible: utilitiesModel.clipboardItems.length === 0
                    text: panel.historyOn ? "Copy some text or a link to see it here." : "No items in this session."
                }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 6
                    clip: true
                    model: utilitiesModel.clipboardItems
                    ScrollBar.vertical: ScrollBar {}
                    delegate: GlassPanel {
                        id: clipRow
                        required property var modelData
                        width: ListView.view.width
                        implicitHeight: 60
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                Text { Layout.fillWidth: true; text: clipRow.modelData.text; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: Theme.fontBody }
                                Text { text: new Date(clipRow.modelData.at).toLocaleTimeString(Qt.locale(), "hh:mm:ss"); color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
                            }
                            AppButton { text: "Copy"; onClicked: utilitiesModel.copyItem(clipRow.modelData.text) }
                        }
                    }
                }
            }

            ColumnLayout {
                spacing: 10
                CopyText { text: "Set a timer here, or type “Remind me in 25 minutes to take a break.”" }
                RowLayout {
                    Layout.fillWidth: true
                    Field {
                        id: timerLabel
                        objectName: "timerLabel"
                        Layout.fillWidth: true
                        placeholderText: "What should I remind you about?"
                        Accessible.name: "Reminder label"
                    }
                    SpinBox {
                        id: timerMinutes
                        objectName: "timerMinutes"
                        from: 1; to: 10080; value: 25
                        editable: true
                        Accessible.name: "Timer minutes"
                    }
                    Text { text: "min"; color: Theme.textMuted }
                    AppButton {
                        objectName: "addTimer"
                        text: "Set"
                        kind: "primary"
                        enabled: timerLabel.text.trim() !== ""
                        onClicked: utilitiesModel.addReminder(timerMinutes.value, timerLabel.text)
                    }
                }
                CopyText {
                    visible: utilitiesModel.timerError !== ""
                    text: utilitiesModel.timerError
                    color: Theme.danger
                }
                CopyText {
                    visible: utilitiesModel.lastDue !== ""
                    text: "Last reminder: " + utilitiesModel.lastDue
                    color: Theme.accent
                }
                CopyText {
                    visible: utilitiesModel.reminders.length === 0
                    text: "No pending reminders."
                }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 6
                    clip: true
                    model: utilitiesModel.reminders
                    ScrollBar.vertical: ScrollBar {}
                    delegate: GlassPanel {
                        id: reminderRow
                        required property var modelData
                        width: ListView.view.width
                        implicitHeight: 60
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                Text { Layout.fillWidth: true; text: reminderRow.modelData.label; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: Theme.fontBody }
                                Text { text: new Date(reminderRow.modelData.due_at).toLocaleString(Qt.locale(), "dd MMM · hh:mm AP"); color: Theme.textMuted; font.pixelSize: Theme.fontSmall }
                            }
                            AppButton { text: "Cancel"; onClicked: utilitiesModel.cancelReminder(reminderRow.modelData.id) }
                        }
                    }
                }
            }
        }
    }
}
