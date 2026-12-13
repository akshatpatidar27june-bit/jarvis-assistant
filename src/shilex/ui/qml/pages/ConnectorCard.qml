import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// One service on the Connections page: status, on/off switch, details, buttons.
GlassPanel {
    id: card
    required property var connector
    signal connectRequested(string connectorId)

    // Connector -> feature switch in settings ("" = no switch, e.g. the AI itself).
    readonly property string feature: ({ gmail: "gmail", google_calendar: "calendar",
        google_contacts: "contacts", whatsapp: "whatsapp", youtube: "music", mail: "mail" })[connector.id] || ""
    readonly property bool on: feature === "" || (settingsModel.values.features || {})[feature] !== false
    readonly property string access: ({ gemini: "Gemini API key", anthropic: "Anthropic API key",
        openai: "OpenAI API key", brave_search: "Brave Search API key",
        whatsapp: "WhatsApp linked device", mail: "Mailbox sign-in or app password" })[connector.id] || ""

    function tone(state) {
        return state === "connected" ? Theme.success
             : state === "needs_attention" ? Theme.confirm
             : state === "disconnected" ? Theme.danger : Theme.textFaint
    }
    function label(state) {
        return state === "connected" ? "Connected"
             : state === "needs_attention" ? "Needs attention"
             : state === "disconnected" ? "Disconnected" : "Coming soon"
    }

    // A Python tuple arrives as a list-like value; copy it into a plain JS array.
    readonly property var accounts: connector.accounts ? Array.from(connector.accounts) : []
    Layout.fillWidth: true
    implicitHeight: Math.max(194, body.implicitHeight + 2 * Theme.pad)
    tint: connector.state === "needs_attention" ? Theme.confirm
        : connector.state === "connected" ? Theme.withAlpha(Theme.accent, 0.5) : "transparent"

    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle {
                implicitWidth: 30; implicitHeight: 30; radius: 9
                color: Theme.withAlpha(card.on ? Theme.accent : Theme.textFaint, 0.08)
                border.color: Theme.withAlpha(card.on ? Theme.accent : Theme.textFaint, 0.12)
                Icon {
                    anchors.centerIn: parent; width: 17; height: 17
                    name: ["gemini", "anthropic", "openai"].includes(card.connector.id) ? "memory"
                        : card.connector.id === "brave_search" ? "screen"
                        : card.connector.id === "mail" ? "mail" : "link"
                    color: card.on ? Theme.accent : Theme.textFaint
                }
            }
            Text { text: card.connector.name; color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideRight }
            StatusChip {
                text: card.on ? card.label(card.connector.state) : "Off"
                tone: card.on ? card.tone(card.connector.state) : Theme.textFaint
            }
            AppSwitch {
                visible: card.feature !== ""
                checked: card.on
                onToggled: core.updateSetting("features", card.feature, checked)
                ToolTip.visible: hovered
                ToolTip.text: checked ? "Turn off: " + statusModel.assistantName + " won't use this" : "Turn on"
            }
        }
        Text { text: card.connector.description; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; wrapMode: Text.WordWrap; Layout.fillWidth: true }
        Text {
            visible: card.access !== ""
            text: "Requires " + card.access
            color: Theme.textFaint
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        Text {
            text: connectionsModel.busyId === card.connector.id
                ? (card.connector.connect_kind === "qr"
                   ? "In the Chrome window: WhatsApp on your phone → Linked devices → Link a device, then scan the QR (up to 3 min)…"
                   : "Working…")
                : (connectionsModel.lastResult.id === card.connector.id ? connectionsModel.lastResult.detail : card.connector.detail)
            color: connectionsModel.lastResult.id === card.connector.id && !connectionsModel.lastResult.ok ? Theme.danger : Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        // Services with several accounts (other email): each one, removable.
        Repeater {
            model: card.accounts.length
            RowLayout {
                required property int index
                readonly property string modelData: card.accounts[index]
                Layout.fillWidth: true
                Text { text: modelData; color: Theme.text; font.pixelSize: Theme.fontBody; Layout.fillWidth: true; elide: Text.ElideRight }
                AppButton { text: "Remove"; kind: "ghost"; implicitHeight: 26; onClicked: core.connectorRemoveAccount(card.connector.id, modelData) }
            }
        }
        Item { Layout.fillHeight: true }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        RowLayout {
            spacing: 8
            AppButton {
                visible: card.connector.can_connect
                text: card.connector.connect_kind === "accessibility" ? "Allow access"
                    : card.connector.state === "disconnected" ? "Connect"
                    : card.accounts.length > 0 ? "Add account"
                    : card.connector.connect_kind === "api_key" ? "Change key" : "Reconnect"
                kind: card.connector.state === "disconnected" ? "primary" : "secondary"
                implicitHeight: 32
                onClicked: card.connectRequested(card.connector.id)
            }
            AppButton {
                visible: card.connector.can_test
                text: "Test"; iconName: "refresh"; implicitHeight: 32
                enabled: connectionsModel.busyId === ""
                onClicked: core.connectorTest(card.connector.id)
            }
            AppButton {
                visible: card.connector.can_disconnect
                text: card.accounts.length > 1 ? "Remove all" : "Disconnect"; kind: "danger"; implicitHeight: 32
                onClicked: core.connectorDisconnect(card.connector.id)
            }
        }
    }
}
