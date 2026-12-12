import QtQuick
import QtQuick.Layouts
import "../../components"
import ".."

// Settings → Phone remote: switch, QR pairing, paired phones.
ColumnLayout {
    spacing: 16
    readonly property var remote: settingsModel.values.remote || ({})
    readonly property string name: statusModel.assistantName
    Component.onCompleted: core.refreshRemote()
    Timer { interval: 3000; repeat: true; running: true; onTriggered: core.refreshRemote() }

    SettingsSection {
        title: "Phone remote"
        description: "Use " + name + " from your phone's browser on the same Wi-Fi: approve actions, type commands, turn the mic on. "
                     + "Only phones you pair can connect, and you can remove them any time."
        SettingRow {
            label: "Phone remote"
            description: remoteModel.running ? "On · " + remoteModel.address + (remoteModel.connected ? " · " + remoteModel.connected + " phone(s) connected" : "")
                         : "Off — nothing on your network can reach " + name + "."
            AppSwitch {
                checked: !!remote.enabled
                onToggled: core.updateSetting("remote", "enabled", checked)
            }
        }
        SettingRow {
            visible: remoteModel.running
            label: "Pair a phone"
            description: "Shows a QR code for 5 minutes. Scan it with the phone's camera."
            AppButton { text: "Show QR code"; kind: "primary"; onClicked: core.pairPhone() }
        }
        ColumnLayout {
            visible: remoteModel.qr !== ""
            Layout.fillWidth: true
            spacing: 10
            RowLayout {
                spacing: 18
                Rectangle {
                    implicitWidth: 220; implicitHeight: 220; radius: 12; color: "white"
                    Image { anchors.centerIn: parent; width: 200; height: 200; source: remoteModel.qr; smooth: false }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 8
                    Text { text: "Scan with your phone"; color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    Text {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        color: Theme.textMuted; font.pixelSize: Theme.fontSmall
                        text: "1. Phone on the same Wi-Fi as this computer.\n2. Scan, then open the link.\n3. The phone warns the connection isn't private: "
                              + "tap Show Details / Advanced → visit anyway (this only happens once; the connection is still encrypted).\n"
                              + "4. Add it to your Home Screen for one-tap access."
                    }
                    Text { text: "Certificate: " + remoteModel.fingerprint; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                    AppButton { text: "Hide"; onClicked: core.closePairing() }
                }
            }
        }
    }
    SettingsSection {
        visible: remoteModel.devices.length > 0
        title: "Paired phones"
        Repeater {
            model: remoteModel.devices
            SettingRow {
                required property var modelData
                label: modelData.name
                description: "Paired " + modelData.created_at.slice(0, 10)
                             + (modelData.last_seen_at ? " · last used " + new Date(modelData.last_seen_at).toLocaleString() : "")
                AppButton { text: "Remove"; kind: "danger"; onClicked: core.removePhone(modelData.id) }
            }
        }
    }
}
