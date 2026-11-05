import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var ai: settingsModel.values.ai || ({})

    SettingsSection {
        title: "AI"
        description: "Changes apply on the next connection."
        SettingRow {
            label: "Live model"
            description: "Gemini model used for realtime voice."
            TextField {
                width: 280; implicitHeight: 34
                text: ai.model || ""
                color: Theme.text
                font.family: Theme.mono
                leftPadding: 10
                background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface; border.width: 1; border.color: Theme.borderStrong }
                onEditingFinished: if (text.trim() !== "") core.updateSetting("ai", "model", text.trim())
            }
        }
        SettingRow {
            label: "Web search"
            description: ai.search === "google" ? "Google Search through Gemini. Needs a Gemini plan with billing (searches are charged by Google)."
                       : ai.search === "brave" ? "Brave Search, free tier. Add your free key in Connections → Brave Search."
                       : "Off: " + statusModel.assistantName + " answers from what it knows and says when it isn't sure."
            AppCombo {
                readonly property var values: ["off", "google", "brave"]
                implicitWidth: 260
                model: ["Off", "Google (paid Gemini plan)", "Brave Search (free key)"]
                currentIndex: Math.max(0, values.indexOf(ai.search || "off"))
                onActivated: (i) => core.updateSetting("ai", "search", values[i])
            }
        }
        SettingRow {
            label: "Simple commands"
            description: ai.command_mode === "hybrid"
                       ? "Typed commands like “open Notes”, “scroll down”, “new tab” or “type …” run on this computer first, without AI; everything else goes to the AI."
                       : ai.command_mode === "local"
                       ? "Nothing is sent to the AI. Only simple typed commands work (open an app, scroll, tabs, keys, “type …”)."
                       : "Everything goes to the AI, as before. Without internet, simple typed commands still run on this computer."
            AppCombo {
                readonly property var values: ["cloud", "hybrid", "local"]
                implicitWidth: 260
                model: ["Cloud (AI for everything)", "Hybrid (simple ones here)", "Local only (no AI)"]
                currentIndex: Math.max(0, values.indexOf(ai.command_mode || "cloud"))
                onActivated: (i) => core.updateSetting("ai", "command_mode", values[i])
            }
        }
        SettingRow {
            label: "Disconnect when idle"
            description: "Closes the live session after inactivity to save cost."
            AppCombo {
                readonly property var values: [5, 10, 30, 60]
                model: ["5 minutes", "10 minutes", "30 minutes", "1 hour"]
                currentIndex: Math.max(0, values.indexOf(ai.idle_disconnect_minutes))
                onActivated: (i) => core.updateSetting("ai", "idle_disconnect_minutes", values[i])
            }
        }
        SettingRow {
            label: "Connect on startup"
            AppSwitch { checked: !!ai.connect_on_startup; onToggled: core.updateSetting("ai", "connect_on_startup", checked) }
        }
    }
}
