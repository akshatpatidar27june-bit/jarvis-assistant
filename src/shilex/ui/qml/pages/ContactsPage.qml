import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Everyone the assistant can reach: Google Contacts (kept in sync) plus
// JARVIS's own contacts and nicknames. Frequent contacts come first.
Item {
    id: page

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

    function syncedText() {
        if (!contactsModel.enabled) return "Contacts are turned off — " + statusModel.assistantName + " can't see or use them. Turn them on in Settings → Connections."
        if (!contactsModel.googleConnected) return statusModel.googleSignIn
            ? "Google isn't connected — connect it in Connections to sync your contacts."
            : "Contacts you save here (and on a Mac, the Contacts app) are used to find people."
        if (contactsModel.problem) return "Sync problem: " + contactsModel.problem
        if (!contactsModel.syncedAt) return "Downloading your Google Contacts…"
        var when = new Date(contactsModel.syncedAt)
        return contactsModel.googleTotal + " Google contacts · synced " + when.toLocaleTimeString(Qt.locale(), Locale.ShortFormat)
    }

    Component.onCompleted: core.refreshContacts("")

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 4
                Text { text: "Contacts"; color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold }
                Text {
                    text: (statusModel.googleSignIn ? "Your Google Contacts, kept in sync, plus nicknames you give people. "
                                                    : "People you save, with their nicknames. ")
                          + "Stored only on this computer. People you message often are marked ★ and picked first when names clash."
                    color: Theme.textMuted; font.pixelSize: Theme.fontBody
                    wrapMode: Text.WordWrap; Layout.preferredWidth: 640
                }
            }
            Item { Layout.fillWidth: true }
            Input {
                id: search
                Layout.preferredWidth: 260
                placeholderText: "Search name, nickname or number…"
                onTextChanged: searchTimer.restart()
                Timer { id: searchTimer; interval: 250; onTriggered: core.refreshContacts(search.text) }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Text {
                text: page.syncedText()
                color: contactsModel.problem ? Theme.confirm : Theme.textMuted
                font.pixelSize: Theme.fontSmall
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }
            AppButton {
                text: "Sync now"
                enabled: contactsModel.googleConnected && contactsModel.enabled
                onClicked: core.syncContacts()
            }
        }

        Text {
            visible: contactsModel.items.length === 0
            text: search.text ? "No one matches “" + search.text + "”." : "No contacts yet."
            color: Theme.textFaint; font.pixelSize: Theme.fontBody
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: contactsModel.items
            ScrollBar.vertical: ScrollBar {}

            delegate: GlassPanel {
                id: card
                required property var modelData
                property bool adding: false
                width: ListView.view.width - 12
                implicitHeight: body.implicitHeight + 2 * 12

                ColumnLayout {
                    id: body
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 6
                    RowLayout {
                        spacing: 8
                        Layout.fillWidth: true
                        Text {
                            text: (card.modelData.frequent ? "★ " : "") + card.modelData.name
                            color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold
                        }
                        StatusChip { text: card.modelData.source === "own" ? statusModel.assistantName : "Google"; tone: Theme.textMuted }
                        Repeater {
                            model: card.modelData.nicknames
                            StatusChip {
                                required property var modelData
                                text: "“" + modelData + "”" + (card.modelData.source === "own" ? "  ✕" : "")
                                tone: Theme.accent
                                MouseArea {
                                    anchors.fill: parent
                                    enabled: card.modelData.source === "own"
                                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: core.removeNickname(card.modelData.id, parent.modelData)
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                        AppButton {
                            visible: !card.adding
                            text: "Add nickname"
                            onClicked: { card.adding = true; nick.forceActiveFocus() }
                        }
                    }
                    Text {
                        visible: card.modelData.phones.length > 0 || card.modelData.emails.length > 0
                        text: card.modelData.phones.concat(card.modelData.emails).join("   ·   ")
                        color: Theme.textMuted; font.pixelSize: Theme.fontSmall
                        wrapMode: Text.WordWrap; Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                    RowLayout {
                        visible: card.adding
                        spacing: 8
                        Input {
                            id: nick
                            Layout.preferredWidth: 220
                            placeholderText: "e.g. Papa, KP, Didi"
                            onAccepted: save.clicked()
                        }
                        AppButton {
                            id: save
                            text: "Save"; kind: "primary"
                            enabled: nick.text.trim() !== ""
                            onClicked: { core.addNickname(card.modelData.id, nick.text.trim()); nick.text = ""; card.adding = false }
                        }
                        AppButton { text: "Cancel"; onClicked: { nick.text = ""; card.adding = false } }
                    }
                }
            }
        }
    }
}
