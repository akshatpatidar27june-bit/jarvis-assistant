import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Collects an API key (Gemini, Brave Search…). The key goes straight to the OS
// credential vault.
Popup {
    id: dialog
    property string connectorId: "gemini"
    property string heading: "Connect Gemini"
    property string help: "1. Open Google AI Studio and sign in with any Google account.\n"
                          + "2. Click \u201cCreate API key\u201d, then copy it.\n"
                          + "3. Paste it below. It's free to start and stays in your Mac's keychain, never in files or logs.\n\n"
                          + "On the free tier Google may use your requests to improve its products; a billed key avoids that."
    property string linkText: "Open Google AI Studio"
    property string linkUrl: "https://aistudio.google.com/apikey"
    modal: true
    focus: true
    width: 480
    padding: 24
    anchors.centerIn: Overlay.overlay
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    property bool busy: connectionsModel.busyId === connectorId
    property string message: ""

    onOpened: { key.text = ""; message = ""; key.forceActiveFocus() }
    Connections {
        target: connectionsModel
        function onChanged() {
            var r = connectionsModel.lastResult
            if (!dialog.opened || !r || r.id !== dialog.connectorId || dialog.busy) return
            if (r.ok) dialog.close()
            else dialog.message = r.detail
        }
    }

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.55) }

    contentItem: ColumnLayout {
        spacing: 14
        RowLayout {
            spacing: 10
            Icon { name: "key"; color: Theme.accent; implicitWidth: 22; implicitHeight: 22 }
            Text { text: dialog.heading; color: Theme.text; font.pixelSize: Theme.fontHeading; font.weight: Font.DemiBold }
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.textMuted
            font.pixelSize: Theme.fontBody
            text: dialog.help
        }
        AppButton {
            visible: dialog.linkUrl !== ""
            text: dialog.linkText
            iconName: "link"
            onClicked: Qt.openUrlExternally(dialog.linkUrl)
        }
        TextField {
            id: key
            Layout.fillWidth: true
            implicitHeight: 42
            echoMode: TextInput.Password
            placeholderText: "API key"
            placeholderTextColor: Theme.textFaint
            color: Theme.text
            leftPadding: 12
            enabled: !dialog.busy
            background: Rectangle {
                radius: Theme.radiusSmall
                color: Theme.surface
                border.width: 1
                border.color: key.activeFocus ? Theme.accent : Theme.borderStrong
            }
            onAccepted: save.clicked()
        }
        Text {
            visible: dialog.message !== ""
            text: dialog.message
            color: Theme.danger
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            AppButton { text: "Cancel"; kind: "ghost"; onClicked: dialog.close() }
            AppButton {
                id: save
                text: dialog.busy ? "Checking…" : "Save & test"
                kind: "primary"
                enabled: !dialog.busy && key.text.trim().length > 0
                onClicked: { dialog.message = ""; core.connectorConnect(dialog.connectorId, key.text.trim()) }
            }
        }
    }
}
