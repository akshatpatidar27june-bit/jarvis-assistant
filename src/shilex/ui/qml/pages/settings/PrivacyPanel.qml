import QtQuick
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var privacy: settingsModel.values.privacy || ({})
    readonly property var permissions: settingsModel.values.permissions || ({})
    readonly property var screen: settingsModel.values.screen || ({})

    SettingsSection {
        title: "Privacy"
        description: "Everything is stored on this computer. Nothing is synced."
        SettingRow {
            label: "Keep conversation history"
            AppCombo {
                readonly property var values: [0, 7, 30]
                model: ["Don't keep", "7 days", "30 days"]
                currentIndex: Math.max(0, values.indexOf(privacy.transcript_retention_days))
                onActivated: (i) => core.updateSetting("privacy", "transcript_retention_days", values[i])
            }
        }
        SettingRow {
            label: "Remember recent conversations"
            description: "After a restart, " + statusModel.assistantName + " knows what you talked about recently (from the history above)."
            AppSwitch {
                checked: privacy.remember_conversations !== false
                enabled: privacy.transcript_retention_days !== 0
                onToggled: core.updateSetting("privacy", "remember_conversations", checked)
            }
        }
        SettingRow {
            label: "Remember for"
            visible: privacy.remember_conversations !== false && privacy.transcript_retention_days !== 0
            AppCombo {
                readonly property var values: [1, 3, 7]
                model: ["1 day", "3 days", "7 days"]
                currentIndex: Math.max(0, values.indexOf(privacy.remember_days))
                onActivated: (i) => core.updateSetting("privacy", "remember_days", values[i])
            }
        }
        SettingRow {
            label: "Forget conversation history"
            description: "Deletes the saved conversations on this computer. Memory items stay (Memory page)."
            AppButton { text: "Forget"; kind: "danger"; onClicked: core.forgetHistory() }
        }
    }
    SettingsSection {
        title: "Live Screen"
        description: "Only changed frames are sent while you talk. Password managers and Keychain are never shared."
        SettingRow {
            label: "Turn off after"
            description: "Minutes without conversation before sharing stops by itself."
            AppCombo {
                readonly property var values: [1, 3, 10]
                model: ["1 minute", "3 minutes", "10 minutes"]
                currentIndex: Math.max(0, values.indexOf(screen.auto_off_minutes))
                onActivated: (i) => core.updateSetting("screen", "auto_off_minutes", values[i])
            }
        }
    }
    SettingsSection {
        title: "Permissions"
        description: "Sending, deleting and other risky actions always ask first. The AI can never approve its own actions."
        SettingRow {
            label: "Approval timeout"
            description: "Unanswered requests are cancelled after this long."
            AppCombo {
                readonly property var values: [60, 120, 300]
                model: ["1 minute", "2 minutes", "5 minutes"]
                currentIndex: Math.max(0, values.indexOf(permissions.confirmation_timeout_s))
                onActivated: (i) => core.updateSetting("permissions", "confirmation_timeout_s", values[i])
            }
        }
        SettingRow {
            label: "System permissions"
            description: "Screen Recording and Accessibility are checked on the Diagnostics page."
            AppButton { text: "Open Diagnostics"; kind: "ghost"; onClicked: root.currentPage = 4 }
        }
    }
}
