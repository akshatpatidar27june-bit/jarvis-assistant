import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// One email opened from the dashboard. Reading doesn't mark it as read.
// "Reply with …" hands it to the assistant; the send still needs approval.
Popup {
    id: dialog
    readonly property var mail: openMailModel.mail
    modal: true
    focus: true
    width: Math.min(720, parent ? parent.width - 80 : 720)
    height: Math.min(640, parent ? parent.height - 80 : 640)
    padding: 22
    anchors.centerIn: Overlay.overlay
    visible: openMailModel.loading || !!mail.subject || !!mail.error
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    onClosed: core.closeMail()

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.55) }

    contentItem: ColumnLayout {
        spacing: 10
        Text {
            visible: openMailModel.loading
            text: "Opening…"; color: Theme.textMuted; font.pixelSize: Theme.fontBody
        }
        Text {
            visible: !!dialog.mail.error
            text: dialog.mail.error || ""; color: Theme.danger; font.pixelSize: Theme.fontBody
            wrapMode: Text.WordWrap; Layout.fillWidth: true
        }
        Text {
            visible: !!dialog.mail.subject
            text: dialog.mail.subject || ""
            color: Theme.text; font.pixelSize: Theme.fontHeading; font.weight: Font.DemiBold
            wrapMode: Text.WordWrap; Layout.fillWidth: true; textFormat: Text.PlainText
        }
        GridLayout {
            visible: !!dialog.mail.subject
            columns: 2; columnSpacing: 10; rowSpacing: 3
            Text { text: "From"; color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
            Text { text: dialog.mail.from || ""; color: Theme.text; font.pixelSize: Theme.fontSmall; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight }
            Text { text: "To"; color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
            Text { text: dialog.mail.to || ""; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight }
            Text { text: "Date"; color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
            Text { text: dialog.mail.date || ""; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; textFormat: Text.PlainText }
            Text { text: "Inbox"; color: Theme.textFaint; font.pixelSize: Theme.fontSmall }
            Text { text: dialog.mail.address || ""; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; textFormat: Text.PlainText }
        }
        ScrollView {
            visible: !!dialog.mail.subject
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            TextArea {
                readOnly: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                text: dialog.mail.body || ""
                color: Theme.text
                selectByMouse: true
                background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            AppButton {
                visible: !!dialog.mail.subject
                text: "Reply with " + statusModel.assistantName
                kind: "primary"
                onClicked: core.replyMail(dialog.mail.account, dialog.mail.id, dialog.mail.from, dialog.mail.subject)
            }
            AppButton {
                visible: !!dialog.mail.link
                text: dialog.mail.account === "gmail" ? "Open in Gmail" : "Open webmail"
                onClicked: Qt.openUrlExternally(dialog.mail.link)
            }
            Item { Layout.fillWidth: true }
            AppButton { text: "Close"; kind: "ghost"; onClicked: dialog.close() }
        }
    }
}
