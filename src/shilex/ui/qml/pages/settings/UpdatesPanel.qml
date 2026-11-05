import QtQuick
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var updates: settingsModel.values.updates || ({})
    readonly property var status: settingsModel.update || ({})
    readonly property var profile: settingsModel.profile || ({})

    SettingsSection {
        title: "Updates"
        description: status.detail || ""
        SettingRow {
            label: "Version"
            Text { text: (status.current_version || "") + " · " + (status.channel || ""); color: Theme.text; font.family: Theme.mono; font.pixelSize: Theme.fontBody }
        }
        SettingRow {
            label: "Release channel"
            AppCombo {
                readonly property var values: ["stable", "beta"]
                model: ["Stable", "Beta"]
                currentIndex: Math.max(0, values.indexOf(updates.channel))
                onActivated: (i) => core.updateSetting("updates", "channel", values[i])
            }
        }
        SettingRow {
            label: "Check automatically"
            description: "When " + statusModel.assistantName + " starts and every 6 hours, it reads a small version file from its website."
            AppSwitch {
                checked: updates.check_automatically !== false
                onToggled: core.updateSetting("updates", "check_automatically", checked)
            }
        }
        SettingRow {
            label: "Download updates automatically"
            description: "Downloaded and safety-checked in the background. Nothing is installed until you choose Restart & Update."
            AppSwitch {
                checked: updates.download_automatically !== false
                onToggled: core.updateSetting("updates", "download_automatically", checked)
            }
        }
        SettingRow {
            readonly property var info: status.available || ({})
            label: status.phase === "ready_to_restart" ? "Version " + info.version + " is ready"
                 : status.phase === "downloading" ? "Downloading " + info.version + "… " + (status.progress || 0) + "%"
                 : status.phase === "installing" ? "Installing " + info.version + "…"
                 : status.phase === "available" ? "New version " + info.version
                 : status.phase === "checking" ? "Checking…" : "Check for updates"
            description: (status.phase === "available" || status.phase === "ready_to_restart") ? (info.release_notes || "") : ""
            RowLayout {
                spacing: 8
                AppButton {
                    visible: status.phase === "ready_to_restart"
                    text: "Restart & Update"; kind: "primary"
                    onClicked: core.installUpdate()
                }
                AppButton {
                    visible: status.phase === "ready_to_restart"
                    text: "Later"; kind: "ghost"
                    onClicked: core.updateLater()
                }
                AppButton {
                    // Shown when this copy can't update itself (e.g. running from source).
                    visible: status.phase === "available" && !info.automatic && !!info.download_url
                    text: "Download"; kind: "primary"
                    onClicked: Qt.openUrlExternally(info.download_url)
                }
                AppButton {
                    visible: status.phase !== "ready_to_restart" && status.phase !== "installing"
                    text: "Check now"
                    enabled: status.phase !== "checking" && status.phase !== "downloading"
                    onClicked: core.checkUpdates()
                }
            }
        }
    }
    SettingsSection {
        title: "Account"
        description: "Accounts, cloud sync and multiple devices are coming later. Today everything stays on this computer under a local profile."
        SettingRow {
            label: "Local profile"
            Text { text: profile.local_id || ""; color: Theme.textMuted; font.family: Theme.mono; font.pixelSize: Theme.fontSmall }
        }
    }
}
