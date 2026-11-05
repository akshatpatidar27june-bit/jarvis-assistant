import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../../components"
import ".."

ColumnLayout {
    spacing: 16
    readonly property var voice: settingsModel.values.voice || ({})
    Component.onCompleted: core.refreshDevices()

    SettingsSection {
        title: "Voice"
        description: "Only your speech is streamed to the AI — silence stays on this computer."
        SettingRow {
            label: "Microphone"
            AppCombo {
                model: ["System default"].concat(settingsModel.inputDevices)
                currentIndex: voice.input_device ? Math.max(0, model.indexOf(voice.input_device)) : 0
                onActivated: (i) => core.updateSetting("voice", "input_device", i === 0 ? null : model[i])
            }
        }
        SettingRow {
            label: "Speaker"
            AppCombo {
                model: ["System default"].concat(settingsModel.outputDevices)
                currentIndex: voice.output_device ? Math.max(0, model.indexOf(voice.output_device)) : 0
                onActivated: (i) => core.updateSetting("voice", "output_device", i === 0 ? null : model[i])
            }
        }
        SettingRow {
            label: "Stop listening after"
            description: "Seconds of silence before the mic switches off."
            AppCombo {
                readonly property var values: [20, 45, 90, 180]
                model: ["20 seconds", "45 seconds", "90 seconds", "3 minutes"]
                currentIndex: Math.max(0, values.indexOf(voice.listen_timeout_s))
                onActivated: (i) => core.updateSetting("voice", "listen_timeout_s", values[i])
            }
        }
        SettingRow {
            label: "Ignore mic while speaking"
            description: "Prevents the assistant hearing itself through your speakers."
            AppSwitch {
                checked: !!voice.half_duplex
                onToggled: core.updateSetting("voice", "half_duplex", checked)
            }
        }
        SettingRow {
            label: "Let me interrupt when headphones are in use"
            description: "With wired or Bluetooth headphones the assistant can't hear itself, so the mic stays open and you can talk over it."
            visible: !!voice.half_duplex
            AppSwitch {
                checked: !!voice.headphones_auto
                onToggled: core.updateSetting("voice", "headphones_auto", checked)
            }
        }
        SettingRow {
            label: "Interrupt me on speakers (experimental)"
            description: "Removes " + statusModel.assistantName + "'s own voice from the microphone on this computer, so you can talk over it or say “stop” without headphones. The mic stays on only while it's already listening."
            AppSwitch {
                checked: !!voice.echo_cancel
                onToggled: core.updateSetting("voice", "echo_cancel", checked)
            }
        }
        SettingRow {
            label: "Confirm by voice"
            description: "Allow a spoken “yes” for messages and events. Destructive actions always need a click."
            AppSwitch {
                checked: !!voice.voice_confirmation
                onToggled: core.updateSetting("voice", "voice_confirmation", checked)
            }
        }
        SettingRow {
            label: "Only answer when called by name during music"
            description: "While music or a video plays, the assistant ignores speech that doesn't start with its name, so lyrics don't trigger it."
            AppSwitch {
                checked: !!voice.wake_word_during_media
                onToggled: core.updateSetting("voice", "wake_word_during_media", checked)
            }
        }
        SettingRow {
            label: "Assistant voice"
            AppCombo {
                readonly property var values: ["Puck", "Charon", "Kore", "Fenrir", "Aoede"]
                model: values
                currentIndex: Math.max(0, values.indexOf(voice.assistant_voice))
                onActivated: (i) => core.updateSetting("voice", "assistant_voice", values[i])
            }
        }
    }
}
