import QtQuick
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    id: panel
    spacing: 16
    readonly property var permissions: settingsModel.values.permissions || ({})
    SettingsSection {
        readonly property string system: Qt.platform.os === "osx" ? "macOS" : "Windows"
        title: system + " permissions"
        description: "What " + system + " lets " + statusModel.assistantName + " do. Status updates live while this page is open."
        PermissionList { Layout.fillWidth: true }
    }
    SettingsSection {
        title: "Hands-free mode"
        description: "For people who can't use a mouse or keyboard. Everything, including approvals, can be done by voice."
        SettingRow {
            label: "Approve by voice, including deletions"
            description: "Deleting, removing or signing out needs a spoken yes that names the action, e.g. “haan, delete karo” or “yes, delete it”. Purchases and payments still need a click or your paired phone."
            AppSwitch {
                checked: !!panel.permissions.hands_free
                onToggled: core.updateSetting("permissions", "hands_free", checked)
            }
        }
    }
    SettingsSection {
        id: rulesSection
        readonly property var rules: panel.permissions.always_allow || []
        title: "Always allowed"
        description: rules.length === 0
            ? "Nothing yet. On an approval card for a routine step (like typing in ChatGPT), choose “Always allow” and it won't ask again for that step in that app. Deleting, paying, and messages or email to people always ask."
            : "These steps run without asking. Deleting, paying, and messages or email to people always ask anyway."
        Repeater {
            model: rulesSection.rules
            SettingRow {
                required property string modelData
                readonly property var parts: modelData.split("|")
                readonly property var kinds: ({ "ui.click": "Clicking", "ui.type": "Typing and sending",
                                                "ui.key": "Key presses", "screen.click": "Clicking on the screen" })
                label: (kinds[parts[0]] || parts[0]) + " in " + parts.slice(1).join("|")
                AppButton { text: "Remove"; kind: "danger"; onClicked: core.removeAlwaysAllow(modelData) }
            }
        }
    }
    PrivacyPanel { Layout.fillWidth: true }
}
