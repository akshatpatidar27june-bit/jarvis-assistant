import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Everyone the assistant can reach: Google Contacts (kept in sync) plus
// JARVIS's own contacts and nicknames. Frequent contacts come first.
Item {
    id: page

    component Input: TextField {
        implicitHeight: 40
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
        anchors.margins: width < 780 ? 18 : 26
        spacing: 16

        PageHeader {
            Layout.fillWidth: true
            section: "03 / Your people"
            title: "Contacts"
            iconName: "users"
            metaText: contactsModel.items.length + " CONTACTS SHOWN"
            description: (statusModel.googleSignIn ? "Google Contacts and the nicknames you choose, together in one place. " : "Your people and the names you use for them. ")
                + "Frequent contacts are marked ★. Stored on this computer."
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Input {
                id: search
                Layout.fillWidth: true
                Layout.maximumWidth: 470
                placeholderText: "Search name, nickname or number…"
                Accessible.name: "Search contacts"
                onTextChanged: searchTimer.restart()
                Timer { id: searchTimer; interval: 250; onTriggered: core.refreshContacts(search.text) }
            }
            Item { Layout.fillWidth: true }
            AppButton {
                text: "Sync now"
                iconName: "refresh"
                enabled: contactsModel.googleConnected && contactsModel.enabled
                onClicked: core.syncContacts()
            }
        }

        GlassPanel {
            Layout.fillWidth: true
            implicitHeight: syncStatus.implicitHeight + 24
            tint: contactsModel.problem ? Theme.confirm : "transparent"
            Text {
                id: syncStatus
                anchors.fill: parent
                anchors.margins: 12
                text: page.syncedText()
                color: contactsModel.problem ? Theme.confirm : Theme.textMuted
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.WordWrap
            }
        }

        ListView {
            id: contactsList
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 10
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
                        spacing: 12
                        Layout.fillWidth: true
                        Rectangle {
                            implicitWidth: 36; implicitHeight: 36; radius: 12
                            color: Theme.withAlpha(Theme.accent, 0.08)
                            border.color: Theme.withAlpha(Theme.accent, 0.16)
                            Text {
                                anchors.centerIn: parent
                                text: (card.modelData.name || "?").slice(0, 1).toUpperCase()
                                color: Theme.accent; font.pixelSize: Theme.fontTitle; font.weight: Font.Medium
                            }
                        }
                        Text {
                            text: (card.modelData.frequent ? "★ " : "") + card.modelData.name
                            color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold
                            Layout.fillWidth: true; elide: Text.ElideRight
                        }
                        StatusChip { text: card.modelData.source === "own" ? statusModel.assistantName : "Google"; tone: Theme.textMuted }
                        AppButton {
                            visible: !card.adding
                            text: "Add nickname"
                            onClicked: { card.adding = true; nick.forceActiveFocus() }
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 6
                        visible: card.modelData.nicknames.length > 0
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
            EmptyState {
                anchors.fill: parent
                visible: contactsList.count === 0
                iconName: "users"
                title: search.text ? "No matching people" : "Your people, one place"
                description: search.text ? "No one matches “" + search.text + "”. Try a name, nickname or number."
                    : statusModel.googleSignIn ? "Connect Google in Connections to bring in your contacts. Your saved nicknames will appear here."
                    : "Contacts you save with the assistant will appear here, along with the nicknames you give them."
            }
        }
    }
}
