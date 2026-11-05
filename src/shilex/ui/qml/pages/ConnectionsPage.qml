import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Connections, grouped: AI · Google (one card with its services) · Messages & email.
Item {
    id: page
    signal connectRequested(string connectorId)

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
        SectionLabel { id: heading }
        GridLayout {
            Layout.fillWidth: true
            columns: Math.max(1, Math.floor(width / 340))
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
        anchors.margins: 24
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: 22
            ColumnLayout {
                spacing: 6
                Layout.fillWidth: true
                Text { text: "Connections"; color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold }
                Text {
                    text: "Services " + statusModel.assistantName + " can use. Accounts connect with their own sign-in — never your password. "
                          + "Turn a switch off and " + statusModel.assistantName + " stops using that service completely."
                    color: Theme.textMuted; font.pixelSize: Theme.fontBody; wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
            }
            Section { title: "AI"; cards: page.pick(page.aiIds) }
            ColumnLayout {
                visible: page.google !== undefined
                Layout.fillWidth: true
                spacing: 10
                SectionLabel { text: "Google" }
                GoogleCard {
                    account: page.google || ({ state: "disconnected", detail: "", can_connect: false, can_test: false, can_disconnect: false })
                    services: page.pick(page.googleIds)
                    onConnectRequested: (id) => page.connectRequested(id)
                }
            }
            Section { title: "Messages & email"; cards: page.pick(page.messageIds) }
            Section { title: "Other"; cards: page.others }
        }
    }
}
