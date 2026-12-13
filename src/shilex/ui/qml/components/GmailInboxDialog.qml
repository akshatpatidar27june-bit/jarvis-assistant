import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: dialog
    objectName: "gmailInboxDialog"
    modal: true
    focus: true
    width: Math.min(650, Overlay.overlay.width - 28)
    height: Math.min(470, Overlay.overlay.height - 28)
    padding: 19
    anchors.centerIn: Overlay.overlay
    readonly property var inbox: openMailModel.inbox
    onOpened: { query.clear(); core.searchGmail("") }

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.6) }
    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            Text { Layout.fillWidth: true; text: "Gmail inbox"; color: Theme.text; font.pixelSize: Theme.fontHeading }
            AppButton { text: "Close"; kind: "ghost"; onClicked: dialog.close() }
        }
        Text {
            Layout.fillWidth: true
            text: dialog.inbox.address || "Fetch mail from your connected account."
            textFormat: Text.PlainText
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
        }
        RowLayout {
            Layout.fillWidth: true
            TextField {
                id: query
                Layout.fillWidth: true
                implicitHeight: 38
                maximumLength: 256
                placeholderText: "Search Gmail, e.g. is:unread"
                color: Theme.text
                placeholderTextColor: Theme.textFaint
                background: GlassPanel { color: Theme.surface }
                onAccepted: core.searchGmail(text)
            }
            AppButton {
                text: "Search"
                enabled: !openMailModel.inboxLoading
                onClicked: core.searchGmail(query.text)
            }
        }
        Text {
            Layout.fillWidth: true
            visible: openMailModel.inboxLoading || !!dialog.inbox.error
                     || (!!dialog.inbox.items && !dialog.inbox.items.length)
            text: openMailModel.inboxLoading ? "Fetching Gmail…"
                : dialog.inbox.error || "No matching messages."
            textFormat: Text.PlainText
            color: dialog.inbox.error ? Theme.danger : Theme.textMuted
            wrapMode: Text.WordWrap
        }
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 6
            model: dialog.inbox.items || []
            ScrollBar.vertical: ScrollBar {}
            delegate: GlassPanel {
                id: message
                required property var modelData
                width: ListView.view.width
                implicitHeight: 62
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    ColumnLayout {
                        Layout.fillWidth: true
                        Text { Layout.fillWidth: true; text: message.modelData.subject; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text }
                        Text { Layout.fillWidth: true; text: message.modelData.sender; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.textMuted }
                    }
                    AppButton {
                        objectName: "openGmailMessage"
                        text: "Open"
                        onClicked: {
                            const address = dialog.inbox.address
                            dialog.close()
                            core.showMail("gmail", message.modelData.id, address)
                        }
                    }
                }
            }
        }
    }
}
