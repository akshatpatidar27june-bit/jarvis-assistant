import QtQuick
import QtQuick.Layouts

// macOS permissions with live status and one button each. Used by the setup
// screen and Settings → Permissions.
ColumnLayout {
    id: list
    spacing: 10

    // Re-check while visible: grants happen in System Settings, outside the app.
    Timer {
        interval: 2000; repeat: true; running: list.visible
        triggeredOnStart: true
        onTriggered: core.refreshSetup()
    }

    Repeater {
        model: setupModel.permissions
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 12
            Text {
                text: modelData.state === "granted" ? "✓" : "○"
                color: modelData.state === "granted" ? Theme.success : Theme.textFaint
                font.pixelSize: 18
                Layout.preferredWidth: 20
            }
            ColumnLayout {
                spacing: 2
                Layout.fillWidth: true
                Text { text: modelData.label; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
                Text {
                    text: modelData.note || (modelData.state === "denied"
                          ? modelData.why + " It was turned off — switch it on in System Settings."
                          : modelData.why)
                    color: modelData.note ? Theme.confirm : Theme.textMuted
                    font.pixelSize: Theme.fontSmall
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
            AppButton {
                visible: modelData.state !== "granted"
                text: modelData.state === "denied" ? "Open Settings" : "Allow"
                kind: "primary"
                implicitHeight: 32
                onClicked: core.requestPermission(modelData.id)
            }
            Text {
                visible: modelData.state === "granted"
                text: "Allowed"; color: Theme.success; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
