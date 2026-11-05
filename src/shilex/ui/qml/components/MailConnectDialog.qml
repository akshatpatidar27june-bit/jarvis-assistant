import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Connects an email account that isn't Gmail (Hostinger, Zoho, own domain…).
// The password goes straight to the system keychain.
Popup {
    id: dialog
    modal: true
    focus: true
    width: 500
    padding: 24
    anchors.centerIn: Overlay.overlay
    closePolicy: Popup.CloseOnEscape
    property bool busy: connectionsModel.busyId === "mail"
    property string message: ""
    readonly property var providers: ["hostinger", "zoho", "zoho_com", "yahoo", "icloud", "other"]
    readonly property bool custom: provider.currentIndex === providers.length - 1

    onOpened: { password.text = ""; message = "" }
    Connections {
        target: connectionsModel
        function onChanged() {
            var r = connectionsModel.lastResult
            if (!dialog.opened || !r || r.id !== "mail" || dialog.busy) return
            if (r.ok) dialog.close()
            else dialog.message = r.detail
        }
    }

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.55) }

    component Field: TextField {
        Layout.fillWidth: true
        implicitHeight: 40
        color: Theme.text
        placeholderTextColor: Theme.textFaint
        leftPadding: 12
        enabled: !dialog.busy
        background: Rectangle {
            radius: Theme.radiusSmall; color: Theme.surface; border.width: 1
            border.color: parent.activeFocus ? Theme.accent : Theme.borderStrong
        }
    }

    contentItem: ColumnLayout {
        spacing: 12
        Text { text: "Connect an email account"; color: Theme.text; font.pixelSize: Theme.fontHeading; font.weight: Font.DemiBold }
        Text {
            Layout.fillWidth: true; wrapMode: Text.WordWrap
            color: Theme.textMuted; font.pixelSize: Theme.fontSmall
            text: "For email that isn't Gmail. The password is stored only in your keychain. "
                  + "If your provider offers an app password, use that instead of your main password. "
                  + "Every email " + statusModel.assistantName + " sends needs your approval."
        }
        AppCombo {
            id: provider
            Layout.fillWidth: true
            model: ["Hostinger", "Zoho Mail (India)", "Zoho Mail (global)", "Yahoo Mail", "iCloud Mail", "Other (enter servers)"]
        }
        Field { id: name; placeholderText: "Your name (shown to recipients)"; text: settingsModel.values.general ? settingsModel.values.general.user_display_name : "" }
        Field { id: address; placeholderText: "Email address, e.g. you@yourdomain.com"; inputMethodHints: Qt.ImhEmailCharactersOnly }
        Field { id: password; placeholderText: "Password or app password"; echoMode: TextInput.Password; onAccepted: save.clicked() }
        GridLayout {
            visible: dialog.custom
            Layout.fillWidth: true
            columns: 2; columnSpacing: 8; rowSpacing: 8
            Field { id: imapHost; placeholderText: "IMAP server (e.g. imap.example.com)" }
            Field { id: imapPort; placeholderText: "993"; text: "993"; Layout.maximumWidth: 90 }
            Field { id: smtpHost; placeholderText: "SMTP server (e.g. smtp.example.com)" }
            Field { id: smtpPort; placeholderText: "465"; text: "465"; Layout.maximumWidth: 90 }
        }
        Text {
            visible: dialog.message !== ""
            text: dialog.message; color: Theme.danger; font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap; Layout.fillWidth: true
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            AppButton { text: "Cancel"; kind: "ghost"; onClicked: dialog.close() }
            AppButton {
                id: save
                text: dialog.busy ? "Checking…" : "Save & test"
                kind: "primary"
                enabled: !dialog.busy && address.text.trim() !== "" && password.text !== ""
                onClicked: {
                    dialog.message = ""
                    var data = { provider: dialog.providers[provider.currentIndex], name: name.text.trim(),
                                 email: address.text.trim(), password: password.text }
                    if (dialog.custom) {
                        data.imap_host = imapHost.text.trim(); data.imap_port = parseInt(imapPort.text) || 993
                        data.smtp_host = smtpHost.text.trim(); data.smtp_port = parseInt(smtpPort.text) || 465
                    }
                    core.connectorConnect("mail", JSON.stringify(data))
                    password.text = ""
                }
            }
        }
    }
}
