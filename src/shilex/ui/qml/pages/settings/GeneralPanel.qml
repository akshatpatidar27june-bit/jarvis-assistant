import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var general: settingsModel.values.general || ({})
    readonly property var appearance: settingsModel.values.appearance || ({})

    SettingsSection {
        title: "General"
        SettingRow {
            label: "Your city"
            description: "For the weather (e.g. in the Good morning routine)."
            TextField {
                width: 220; implicitHeight: 34
                text: general.city || ""
                placeholderText: "e.g. Ahmedabad"
                color: Theme.text
                leftPadding: 10
                background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface; border.width: 1; border.color: Theme.borderStrong }
                onEditingFinished: core.updateSetting("general", "city", text.trim())
            }
        }
        SettingRow {
            label: "Your name"
            description: "How the assistant addresses you."
            TextField {
                width: 220; implicitHeight: 34
                text: general.user_display_name || ""
                color: Theme.text
                leftPadding: 10
                background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface; border.width: 1; border.color: Theme.borderStrong }
                onEditingFinished: core.updateSetting("general", "user_display_name", text)
            }
        }
        SettingRow {
            label: "Reply language"
            description: "Auto follows whatever mix you speak — English, Hindi or Hinglish."
            AppCombo {
                readonly property var values: ["auto", "english", "hindi", "hinglish"]
                model: ["Auto", "English", "Hindi", "Hinglish"]
                currentIndex: Math.max(0, values.indexOf(general.preferred_reply_language))
                onActivated: (i) => core.updateSetting("general", "preferred_reply_language", values[i])
            }
        }
    }
    SettingsSection {
        title: Qt.platform.os === "osx" ? "Mac app" : "Windows app"
        description: "How " + statusModel.assistantName + " runs on this computer."
        SettingRow {
            label: Qt.platform.os === "osx" ? "Keep running in the menu bar" : "Keep running near the clock"
            description: Qt.platform.os === "osx"
                ? "Closing the window keeps " + statusModel.assistantName + " available from the menu bar icon. Quit there or with ⌘Q."
                : "Closing the window keeps " + statusModel.assistantName + " available from its icon near the clock. Right-click it to quit."
            AppSwitch {
                checked: general.keep_in_menu_bar === true
                onToggled: core.updateSetting("general", "keep_in_menu_bar", checked)
            }
        }
        SettingRow {
            label: "Morning briefing"
            description: "The first time you talk to " + statusModel.assistantName + " each morning, it starts with the date, weather, today's calendar, important emails and tasks. It may mention email subjects aloud."
            AppSwitch {
                checked: !!general.morning_briefing
                onToggled: core.updateSetting("general", "morning_briefing", checked)
            }
        }
        SettingRow {
            label: "Open at login"
            description: "Start " + statusModel.assistantName + " when you sign in to this computer (installed app only)."
            AppSwitch {
                checked: !!general.open_at_login
                onToggled: core.updateSetting("general", "open_at_login", checked)
            }
        }
    }
    SettingsSection {
        title: "Appearance"
        SettingRow {
            label: "Reduce motion"
            description: "Keep the avatar and interface still. Assistant state changes remain visible."
            AppSwitch {
                checked: !!appearance.reduce_motion
                onToggled: core.updateSetting("appearance", "reduce_motion", checked)
            }
        }
    }
}
