import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// Google on the Connections page: the sign-in (accounts) on top, and one click opens
// Gmail / Calendar / Contacts / YouTube, each with its switch and which account it uses.
GlassPanel {
    id: card
    required property var account          // the "google" connector
    required property var services         // gmail, google_calendar, google_contacts, youtube
    signal connectRequested(string connectorId)
    signal inboxRequested()
    property bool expanded: true

    readonly property var emails: googleAccountsModel.emails
    readonly property var features: settingsModel.values.features || ({})
    readonly property var featureOf: ({ gmail: "gmail", google_calendar: "calendar", google_contacts: "contacts", youtube: "music" })
    readonly property var settingOf: ({ gmail: "gmail", google_calendar: "calendar", google_contacts: "contacts", youtube: "youtube" })
    readonly property int onCount: services.filter(s => features[featureOf[s.id]] !== false).length
    readonly property bool busy: connectionsModel.busyId === "google"

    function tone(state) {
        return state === "connected" ? Theme.success
             : state === "needs_attention" ? Theme.confirm
             : state === "disconnected" ? Theme.danger : Theme.textFaint
    }

    Layout.fillWidth: true
    Layout.columnSpan: 2
    implicitHeight: body.implicitHeight + 2 * Theme.pad
    tint: account.state === "needs_attention" ? Theme.confirm
        : account.state === "connected" ? Theme.withAlpha(Theme.accent, 0.5) : "transparent"

    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 14

        // Header: click to show or hide the services.
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle {
                implicitWidth: 38; implicitHeight: 38; radius: 11
                color: Theme.withAlpha(Theme.accent, 0.07)
                border.color: Theme.withAlpha(Theme.accent, 0.14)
                Icon {
                    anchors.centerIn: parent; width: 18; height: 18
                    name: "chevron"; rotation: card.expanded ? 90 : 0; color: Theme.accent
                    Behavior on rotation { NumberAnimation { duration: Theme.reduceMotion ? 0 : Theme.fast } }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text { text: "Google"; color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold }
                Text {
                    text: "Gmail · Calendar · Contacts · YouTube  —  " + card.onCount + " of " + card.services.length + " on"
                    color: Theme.textMuted; font.pixelSize: Theme.fontSmall; wrapMode: Text.WordWrap; Layout.fillWidth: true
                }
            }
            StatusChip {
                text: card.account.state === "connected" ? "Connected"
                    : card.account.state === "needs_attention" ? "Needs attention" : "Not signed in"
                tone: card.tone(card.account.state)
            }
            TapHandler { onTapped: card.expanded = !card.expanded }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }

        Text {
            text: card.busy ? "Waiting for Google sign-in in your browser…"
                : (connectionsModel.lastResult.id === "google" ? connectionsModel.lastResult.detail : card.account.detail)
            color: connectionsModel.lastResult.id === "google" && !connectionsModel.lastResult.ok ? Theme.danger : Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        // Signed-in accounts.
        Repeater {
            model: card.emails
            RowLayout {
                required property string modelData
                required property int index
                Layout.fillWidth: true
                Text {
                    text: modelData + (index === 0 ? "   (first account)" : "")
                    color: Theme.text; font.pixelSize: Theme.fontBody; Layout.fillWidth: true
                }
                AppButton { text: "Remove"; kind: "ghost"; implicitHeight: 28; onClicked: core.removeGoogleAccount(modelData) }
            }
        }

        RowLayout {
            spacing: 8
            AppButton {
                visible: card.account.can_connect && card.account.state !== "connected"
                text: card.account.state === "disconnected" ? "Sign in with Google" : "Fix access"
                kind: card.account.state === "disconnected" ? "primary" : "secondary"
                implicitHeight: 32
                enabled: !card.busy
                onClicked: card.connectRequested("google")
            }
            AppButton {
                visible: card.account.state !== "disconnected" && card.emails.length < 5
                text: "Add account"; implicitHeight: 32
                enabled: !card.busy
                onClicked: card.connectRequested("google")
            }
            AppButton {
                visible: card.busy
                text: "Cancel sign-in"; kind: "ghost"; implicitHeight: 32
                onClicked: core.connectorCancel("google")
            }
            AppButton {
                visible: card.account.can_test
                text: "Test"; iconName: "refresh"; implicitHeight: 32
                enabled: connectionsModel.busyId === ""
                onClicked: core.connectorTest("google")
            }
            AppButton {
                visible: card.account.can_disconnect
                text: "Disconnect all"; kind: "danger"; implicitHeight: 32
                onClicked: core.connectorDisconnect("google")
            }
            Item { Layout.fillWidth: true }
            AppButton {
                text: card.expanded ? "Hide services" : "Show services"
                kind: "ghost"; implicitHeight: 32
                onClicked: card.expanded = !card.expanded
            }
        }

        // The services, one row each.
        Repeater {
            model: card.expanded ? card.services : []
            Rectangle {
                id: row
                required property var modelData
                readonly property string feature: card.featureOf[modelData.id]
                readonly property bool on: card.features[feature] !== false
                readonly property var info: (googleAccountsModel.services || {})[card.settingOf[modelData.id]] || ({})
                Layout.fillWidth: true
                implicitHeight: rowLayout.implicitHeight + 20
                radius: Theme.radiusSmall
                color: Theme.surface
                border.width: 1
                border.color: Theme.border

                RowLayout {
                    id: rowLayout
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 12
                    Rectangle {
                        implicitWidth: 8; implicitHeight: 8; radius: 4
                        color: row.on ? card.tone(row.modelData.state) : Theme.textFaint
                    }
                    ColumnLayout {
                        spacing: 1
                        Layout.fillWidth: true
                        Text { text: row.modelData.name; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
                        Text {
                            text: row.on ? row.modelData.detail || row.modelData.description : "Off — " + statusModel.assistantName + " won't use it"
                            color: Theme.textMuted; font.pixelSize: Theme.fontSmall
                            elide: Text.ElideRight; Layout.fillWidth: true
                        }
                    }
                    AppButton {
                        objectName: row.modelData.id === "gmail" ? "gmailInboxButton" : ""
                        visible: row.modelData.id === "gmail" && row.on
                        enabled: row.modelData.state === "connected"
                        text: "Open inbox"
                        implicitHeight: 28
                        onClicked: card.inboxRequested()
                    }
                    AppButton {
                        visible: row.on && row.modelData.state !== "connected" && card.account.state !== "disconnected"
                        text: "Fix access"; implicitHeight: 28
                        onClicked: card.connectRequested("google")
                    }
                    AppCombo {
                        visible: card.emails.length > 1
                        implicitWidth: 220
                        model: ["First account"].concat(card.emails)
                        currentIndex: row.info.chosen ? Math.max(0, card.emails.indexOf(row.info.chosen) + 1) : 0
                        onActivated: (i) => core.updateSetting("google", card.settingOf[row.modelData.id], i === 0 ? "" : card.emails[i - 1])
                    }
                    AppSwitch {
                        checked: row.on
                        onToggled: core.updateSetting("features", row.feature, checked)
                    }
                }
            }
        }
    }
}
