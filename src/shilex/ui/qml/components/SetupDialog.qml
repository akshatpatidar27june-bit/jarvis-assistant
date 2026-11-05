import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// First-run setup: what JARVIS needs, with live status. Shown once; the same
// permissions list lives in Settings → Permissions.
Popup {
    id: dialog
    signal connectGemini()
    signal connectGoogle()

    modal: true
    focus: true
    width: 560
    padding: 26
    anchors.centerIn: Overlay.overlay
    closePolicy: Popup.NoAutoClose
    visible: setupModel.needed

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.6) }

    component Step: RowLayout {
        property bool done: false
        property string title
        property string detail
        property string buttonText
        signal triggered()
        Layout.fillWidth: true
        spacing: 12
        Text { text: parent.done ? "✓" : "○"; color: parent.done ? Theme.success : Theme.textFaint; font.pixelSize: 18; Layout.preferredWidth: 20 }
        ColumnLayout {
            spacing: 2; Layout.fillWidth: true
            Text { text: title; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.DemiBold }
            Text { text: detail; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; wrapMode: Text.WordWrap; Layout.fillWidth: true }
        }
        AppButton { visible: !done; text: buttonText; kind: "primary"; implicitHeight: 32; onClicked: triggered() }
        Text { visible: done; text: "Done"; color: Theme.success; font.pixelSize: Theme.fontSmall }
    }

    contentItem: ColumnLayout {
        spacing: 16
        Text {
            text: "Welcome to " + statusModel.assistantName
            color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.textMuted; font.pixelSize: Theme.fontBody
            text: "A few things so " + statusModel.assistantName + " can help. Each one opens the macOS prompt "
                  + "or the right System Settings page — you stay in control, and you can change them later."
        }
        Step {
            done: setupModel.gemini
            title: "AI voice (Gemini)"
            detail: "Paste your Gemini API key. It's stored in your keychain."
            buttonText: "Add key"
            onTriggered: dialog.connectGemini()
        }
        PermissionList { Layout.fillWidth: true }
        Step {
            visible: statusModel.googleSignIn
            done: setupModel.google
            title: "Google (optional)"
            detail: "Gmail, Calendar, Contacts and YouTube search. You can skip this."
            buttonText: "Connect"
            onTriggered: dialog.connectGoogle()
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 6
            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: setupModel.allGranted && setupModel.gemini ? "All set." : "You can finish now and allow the rest later in Settings → Permissions."
                color: Theme.textMuted; font.pixelSize: Theme.fontSmall
            }
            AppButton {
                text: setupModel.allGranted && setupModel.gemini ? "Start" : "Finish later"
                kind: setupModel.allGranted && setupModel.gemini ? "primary" : "secondary"
                onClicked: core.finishSetup()
            }
        }
    }
}
