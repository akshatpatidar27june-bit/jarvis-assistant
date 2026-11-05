import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// "JARVIS Update Available": shown once per version when an update has been
// downloaded and verified. Installing always waits for the user's click.
Popup {
    id: card
    readonly property var status: settingsModel.update || ({})
    readonly property string version: (status.available || {}).version || ""
    property string dismissedFor: ""
    readonly property bool wanted: status.phase === "ready_to_restart" && version !== ""
                                   && version !== dismissedFor
    onWantedChanged: if (wanted) open(); else close()

    modal: false
    closePolicy: Popup.NoAutoClose
    width: 380
    x: parent ? parent.width - width - 24 : 0
    y: 64
    padding: 18
    background: GlassPanel { color: Theme.bgRaised; emphasized: true }

    contentItem: ColumnLayout {
        spacing: 10
        Text {
            text: statusModel.assistantName + " Update Available"
            color: Theme.text; font.pixelSize: Theme.fontTitle; font.weight: Font.DemiBold
        }
        Text {
            Layout.fillWidth: true
            text: "Version " + card.version + " is ready to install. " + statusModel.assistantName
                  + " closes, updates and reopens; your settings and data stay."
            wrapMode: Text.Wrap; color: Theme.textMuted; font.pixelSize: Theme.fontBody
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            AppButton {
                text: "Later"; kind: "ghost"
                onClicked: { card.dismissedFor = card.version; core.updateLater(); card.close() }
            }
            AppButton {
                text: "Restart & Update"; kind: "primary"
                onClicked: core.installUpdate()
            }
        }
    }
}
