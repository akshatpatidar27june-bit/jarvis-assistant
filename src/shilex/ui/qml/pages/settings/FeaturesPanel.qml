import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../../components"
import ".."

// What the assistant may use. Off = the AI can't see or use it at all.
ColumnLayout {
    spacing: 16
    readonly property var features: settingsModel.values.features || ({})
    readonly property string name: statusModel.assistantName

    component Feature: SettingRow {
        id: feature
        property string key
        AppSwitch {
            checked: features[feature.key] !== false
            onToggled: core.updateSetting("features", feature.key, checked)
        }
    }

    readonly property var accounts: googleAccountsModel.emails
    Component.onCompleted: core.refreshGoogleAccounts()

    component ServiceAccount: SettingRow {
        id: row
        property string service
        visible: accounts.length > 1
        AppCombo {
            readonly property var info: (googleAccountsModel.services || {})[row.service] || ({})
            implicitWidth: 280
            model: ["First account (" + (accounts[0] || "") + ")"].concat(accounts)
            currentIndex: info.chosen ? Math.max(0, accounts.indexOf(info.chosen) + 1) : 0
            onActivated: (i) => core.updateSetting("google", row.service, i === 0 ? "" : accounts[i - 1])
        }
    }

    SettingsSection {
        visible: statusModel.googleSignIn
        title: "Google accounts"
        description: accounts.length === 0
            ? "No Google account yet. Connect one in Connections → Google account."
            : "Use one Google account for everything, or a different one per service. Each signs in with Google; no passwords are stored."
        Repeater {
            model: accounts
            SettingRow {
                required property string modelData
                required property int index
                label: modelData
                description: index === 0 ? "First account (used when nothing else is chosen)" : "Account " + (index + 1)
                AppButton { text: "Remove"; kind: "danger"; onClicked: core.removeGoogleAccount(modelData) }
            }
        }
        SettingRow {
            visible: accounts.length > 0 && accounts.length < 5
            label: connectionsModel.busyId === "google" ? "Waiting for Google sign-in…" : "Add another Google account"
            description: "Google asks which account to use. Pick a different one to add it."
            AppButton {
                readonly property bool waiting: connectionsModel.busyId === "google"
                text: waiting ? "Cancel" : "Add account"; kind: waiting ? "ghost" : "primary"
                enabled: waiting || connectionsModel.busyId === ""
                onClicked: waiting ? core.connectorCancel("google") : core.connectorConnect("google", "")
            }
        }
        ServiceAccount { service: "gmail"; label: "Gmail uses"; description: "Reading, drafting and sending email." }
        ServiceAccount { service: "calendar"; label: "Calendar uses"; description: "Your schedule and new events." }
        ServiceAccount { service: "contacts"; label: "Contacts uses"; description: "Changing this replaces the contacts copy on this computer." }
        ServiceAccount { service: "youtube"; label: "YouTube search uses"; description: "Finding songs to play." }
    }

    SettingsSection {
        title: "Email signature"
        description: "Added below emails " + name + " sends from your other email account (e.g. Hostinger). "
                     + "Signatures set in webmail are only used by the webmail website."
        TextArea {
            Layout.fillWidth: true
            implicitHeight: 90
            wrapMode: TextEdit.Wrap
            placeholderText: "e.g. Your Name\nYour title · yourwebsite.com"
            placeholderTextColor: Theme.textFaint
            color: Theme.text
            text: (settingsModel.values.mail || {}).signature || ""
            background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface; border.width: 1; border.color: Theme.borderStrong }
            onEditingFinished: core.updateSetting("mail", "signature", text)
        }
    }

    SettingsSection {
        title: "Connections & features"
        description: "Choose what " + name + " is allowed to use. When something is off, " + name
                     + " can't see or use it at all, even if you ask. You can turn it back on any time."
        Feature { visible: statusModel.googleSignIn; key: "gmail"; label: "Gmail"; description: "Read, draft and send email; unread mail on the dashboard." }
        Feature { key: "calendar"; label: statusModel.googleSignIn ? "Google Calendar" : "Calendar"; description: "See and change your events." }
        Feature {
            key: "contacts"; label: "Contacts"
            description: statusModel.googleSignIn
                ? "Find people in your Google Contacts. Turning this off also deletes the copy stored on this computer."
                : "Find the people you name when you message, email or call them."
        }
        Feature { key: "whatsapp"; label: "WhatsApp"; description: "Send WhatsApp messages (always after your approval)." }
        Feature { key: "calls"; label: "Calls"; description: "Phone calls through your iPhone, or FaceTime (always after your approval)." }
        Feature { key: "screen"; label: "Screen"; description: "Look at your screen when you ask, and Live Screen." }
        Feature { key: "computer_control"; label: "Control apps"; description: "Click, type and scroll in other apps." }
        Feature { key: "music"; label: "Music control"; description: "Play, pause and skip in YT Music, Spotify and others." }
        Feature { key: "memory"; label: "Memory"; description: "Remember things you tell " + name + " to remember." }
    }
}
