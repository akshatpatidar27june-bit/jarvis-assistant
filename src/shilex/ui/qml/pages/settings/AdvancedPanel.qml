import QtQuick
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var advanced: settingsModel.values.advanced || ({})

    SettingsSection {
        title: "Advanced"
        SettingRow {
            label: "Log detail"
            description: "Logs are local, rotate daily and never contain secrets."
            AppCombo {
                readonly property var values: ["INFO", "DEBUG", "WARNING"]
                model: ["Normal", "Debug", "Warnings only"]
                currentIndex: Math.max(0, values.indexOf(advanced.log_level))
                onActivated: (i) => core.updateSetting("advanced", "log_level", values[i])
            }
        }
    }
}
