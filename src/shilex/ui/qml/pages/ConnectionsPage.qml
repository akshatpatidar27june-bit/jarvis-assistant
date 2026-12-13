import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Connections, grouped: AI · Google (one card with its services) · Messages & email.
Item {
    id: page
    signal connectRequested(string connectorId)
    signal gmailInboxRequested()

    readonly property var all: connectionsModel.connectors
    readonly property var googleIds: ["gmail", "google_calendar", "google_contacts", "youtube"]
    readonly property var aiIds: ["gemini", "anthropic", "openai", "brave_search"]
    readonly property var messageIds: ["whatsapp", "mail"]
    function pick(ids) { return ids.map(id => all.find(c => c.id === id)).filter(c => c !== undefined) }
    readonly property var google: all.find(c => c.id === "google")
    readonly property var others: all.filter(c => c.id !== "google" && !googleIds.includes(c.id)
                                                   && !aiIds.includes(c.id) && !messageIds.includes(c.id))
    Component.onCompleted: core.refreshGoogleAccounts()

    component Section: ColumnLayout {
        id: section
        property alias title: heading.text
        property var cards: []
        visible: cards.length > 0
        Layout.fillWidth: true
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            SectionLabel { id: heading }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border; Layout.leftMargin: 8 }
            Text { text: section.cards.length.toString().padStart(2, "0"); color: Theme.textFaint; font.family: Theme.mono; font.pixelSize: Theme.fontCaption }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: width >= 720 ? 2 : 1
            columnSpacing: 14
            rowSpacing: 14
            Repeater {
                model: section.cards
                ConnectorCard {
                    required property var modelData
                    connector: modelData
                    onConnectRequested: (id) => page.connectRequested(id)
                }
            }
        }
    }

    ScrollView {
        anchors.fill: parent
        anchors.margins: width < 780 ? 18 : 26
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: 22
            PageHeader {
                Layout.fillWidth: true
                section: "04 / Service network"
                title: "Connections"
                iconName: "link"
                metaText: page.all.filter(c => c.state === "connected").length + " CONNECTED"
                description: "The services " + statusModel.assistantName + " can use. Connect your accounts, test access and choose which services stay active."
            }
            ColumnLayout {
                visible: page.google !== undefined
                Layout.fillWidth: true
                spacing: 10
                SectionLabel { text: "Google" }
                GoogleCard {
                    account: page.google || ({ state: "disconnected", detail: "", can_connect: false, can_test: false, can_disconnect: false })
                    services: page.pick(page.googleIds)
                    onConnectRequested: (id) => page.connectRequested(id)
                    onInboxRequested: page.gmailInboxRequested()
                }
            }
            Section { title: "AI"; cards: page.pick(page.aiIds) }
            Section { title: "Messages & email"; cards: page.pick(page.messageIds) }
            Section { title: "Other"; cards: page.others }
            Text {
                Layout.fillWidth: true
                text: "Accounts use their own sign-in. Turning a service off stops the assistant from using it."
                color: Theme.textFaint; font.pixelSize: Theme.fontSmall; wrapMode: Text.WordWrap
                Layout.bottomMargin: 8
            }
        }
    }
}
