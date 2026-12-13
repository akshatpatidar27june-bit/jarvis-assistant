import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// One email opened from the dashboard. Reading doesn't mark it as read.
// "Reply with …" hands it to the assistant; the send still needs approval.
Popup {
    id: dialog
    objectName: "messageDialog"
    readonly property var mail: openMailModel.mail
    readonly property bool gmail: mail.account === "gmail"
    property int tab: 0
    modal: true
    focus: true
    width: Math.min(720, parent ? parent.width - 80 : 720)
    height: Math.min(640, parent ? parent.height - 80 : 640)
    padding: 22
    anchors.centerIn: Overlay.overlay
    visible: openMailModel.loading || !!mail.subject || !!mail.error
    closePolicy: openMailModel.draftBusy ? Popup.NoAutoClose : Popup.CloseOnEscape
    onOpened: tab = 0
    onMailChanged: {
        if (!reply) return
        const key = mail.id ? [mail.account, mail.address, mail.id].join("|") : ""
        if (key === reply.loadedFor) return
        reply.loadedFor = key
        reply.text = mail.reply_body || ""
    }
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
        RowLayout {
            visible: dialog.gmail && !!dialog.mail.subject
            AppButton {
                text: "Key points"
                kind: dialog.tab === 0 ? "primary" : "secondary"
                onClicked: dialog.tab = 0
            }
            AppButton {
                text: "Full message"
                kind: dialog.tab === 1 ? "primary" : "secondary"
                onClicked: dialog.tab = 1
            }
            AppButton {
                objectName: "gmailReplyTab"
                text: "Draft reply"
                kind: dialog.tab === 2 ? "primary" : "secondary"
                enabled: !!dialog.mail.can_draft
                onClicked: dialog.tab = 2
            }
        }
        ScrollView {
            visible: !!dialog.mail.subject && (!dialog.gmail || dialog.tab === 1)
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
        ColumnLayout {
            visible: dialog.gmail && !!dialog.mail.subject && dialog.tab === 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            Text {
                text: "Key sentences selected on this device"
                color: Theme.accent
                font.pixelSize: Theme.fontSmall
            }
            Repeater {
                model: dialog.mail.key_lines || []
                Text {
                    required property string modelData
                    text: "•  " + modelData
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    color: Theme.text
                    font.pixelSize: Theme.fontBody
                }
            }
            Text {
                visible: !dialog.mail.key_lines || !dialog.mail.key_lines.length
                text: "No key sentences found. See the full message."
                color: Theme.textMuted
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }
            Item { Layout.fillHeight: true }
        }
        ColumnLayout {
            visible: dialog.gmail && !!dialog.mail.subject && dialog.tab === 2
            Layout.fillWidth: true
            Layout.fillHeight: true
            Text {
                text: "To " + (dialog.mail.reply_to || "")
                textFormat: Text.PlainText
                Layout.fillWidth: true
                color: Theme.text
                elide: Text.ElideRight
            }
            Text {
                text: dialog.mail.reply_subject || ""
                textFormat: Text.PlainText
                Layout.fillWidth: true
                color: Theme.textMuted
                elide: Text.ElideRight
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    id: reply
                    property string loadedFor: ""
                    objectName: "gmailReplyBody"
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    color: Theme.text
                    readOnly: openMailModel.draftBusy || openMailModel.draftSaved
                    background: GlassPanel { color: Theme.surface }
                }
            }
            Text {
                visible: openMailModel.draftSaved || openMailModel.draftError !== ""
                text: openMailModel.draftSaved ? "Saved in Gmail Drafts." : openMailModel.draftError
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: openMailModel.draftSaved ? Theme.success : Theme.danger
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            AppButton {
                visible: !!dialog.mail.subject && !dialog.gmail
                text: "Reply with " + statusModel.assistantName
                kind: "primary"
                onClicked: core.replyMail(dialog.mail.account, dialog.mail.id, dialog.mail.from, dialog.mail.subject)
            }
            AppButton {
                objectName: "saveGmailDraft"
                visible: dialog.gmail && dialog.tab === 2
                text: openMailModel.draftBusy ? "Saving…" : "Save to Gmail Drafts"
                kind: "primary"
                enabled: !openMailModel.draftBusy && !openMailModel.draftSaved
                         && reply.text.trim() !== "" && reply.text.length <= 12000
                onClicked: core.saveGmailReply(dialog.mail.id, dialog.mail.address, reply.text)
            }
            AppButton {
                visible: !!dialog.mail.link
                text: dialog.mail.account === "gmail" ? "Open in Gmail" : "Open webmail"
                onClicked: Qt.openUrlExternally(dialog.mail.link)
            }
            Item { Layout.fillWidth: true }
            AppButton { text: "Close"; kind: "ghost"; enabled: !openMailModel.draftBusy; onClicked: dialog.close() }
        }
    }
}
