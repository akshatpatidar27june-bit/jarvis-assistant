import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import QtCore

// Google sign-in. First time only, asks for the OAuth "Desktop app" client.
// The sign-in itself happens on Google's page in the browser.
Popup {
    id: dialog
    modal: true
    focus: true
    width: 520
    padding: 24
    anchors.centerIn: Overlay.overlay
    // Escape and Cancel always work; while Google's page is open they stop the sign-in
    // (Google never answers when it blocks an account, so waiting could take 10 minutes).
    closePolicy: busy ? Popup.CloseOnEscape : (Popup.CloseOnEscape | Popup.CloseOnPressOutside)

    readonly property var account: {
        var list = connectionsModel.connectors
        for (var i = 0; i < list.length; i++) if (list[i].id === "google") return list[i]
        return null
    }
    readonly property bool needsClient: !account || account.connect_kind === "oauth_google_setup" || editClient
    property bool editClient: false
    property bool busy: connectionsModel.busyId === "google"
    property string message: ""

    onOpened: { clientId.text = ""; clientSecret.text = ""; message = ""; editClient = false }
    onClosed: if (busy) core.connectorCancel("google")
    Connections {
        target: connectionsModel
        function onChanged() {
            var r = connectionsModel.lastResult
            if (!dialog.opened || !r || r.id !== "google" || dialog.busy) return
            if (r.ok) dialog.close()
            else dialog.message = r.detail
        }
    }

    FileDialog {
        id: fileDialog
        title: "Choose the Google OAuth client JSON"
        nameFilters: ["Google client JSON (*.json)"]
        currentFolder: StandardPaths.writableLocation(StandardPaths.DownloadLocation)
        onAccepted: { dialog.message = ""; core.connectGoogleFromFile(selectedFile.toString()) }
    }

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.55) }

    component Field: TextField {
        Layout.fillWidth: true
        implicitHeight: 40
        color: Theme.text
        font.pixelSize: Theme.fontBody
        placeholderTextColor: Theme.textFaint
        leftPadding: 12
        enabled: !dialog.busy
        background: Rectangle {
            radius: Theme.radiusSmall; color: Theme.surface; border.width: 1
            border.color: parent.activeFocus ? Theme.accent : Theme.borderStrong
        }
    }

    contentItem: ColumnLayout {
        spacing: 14
        RowLayout {
            spacing: 10
            Icon { name: "user"; color: Theme.accent; implicitWidth: 22; implicitHeight: 22 }
            Text { text: "Connect Google"; color: Theme.text; font.pixelSize: Theme.fontHeading; font.weight: Font.DemiBold }
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.textMuted
            font.pixelSize: Theme.fontBody
            text: dialog.busy
                ? "Finish signing in on the Google page that opened in your browser. This window updates automatically.\n\n"
                  + "If Google says “This app is blocked” or “Access blocked”, this Google account isn't approved "
                  + "as a tester yet: press Cancel and try another account."
                : "You'll sign in on Google's own page in your browser — this app never sees your password. "
                  + "Access is used for sending Gmail, Calendar, Contacts and YouTube, and can be removed any time. "
                  + (dialog.needsClient ? "With your own Google project, reading Gmail works too." : "")
        }
        ColumnLayout {
            visible: dialog.needsClient && !dialog.busy
            spacing: 8
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: Theme.textMuted
                font.pixelSize: Theme.fontSmall
                text: "Your own Google project: paste its OAuth client of type “Desktop app” "
                      + "(Google Cloud → APIs & Services → Credentials; enable the Gmail, Calendar, People and YouTube APIs, "
                      + "and add yourself as a test user). Stored in your keychain. Then sign in again to get full Gmail."
            }
            AppButton {
                text: "Choose downloaded client JSON…"
                iconName: "key"
                kind: "primary"
                Layout.fillWidth: true
                onClicked: fileDialog.open()
            }
            Text {
                text: "or paste the values:"
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
            }
            Field { id: clientId; placeholderText: "Client ID  (…apps.googleusercontent.com)" }
            Field { id: clientSecret; placeholderText: "Client secret"; echoMode: TextInput.Password }
        }
        AppButton {
            visible: !dialog.needsClient && !dialog.busy
            text: "Use my own Google project (full Gmail access)…"
            kind: "ghost"
            implicitHeight: 28
            onClicked: dialog.editClient = true
        }
        Text {
            visible: dialog.message !== ""
            text: dialog.message
            color: Theme.danger
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            AppButton { text: "Cancel"; kind: "ghost"; onClicked: dialog.close() }
            AppButton {
                text: dialog.busy ? "Waiting for Google…" : "Sign in with Google"
                kind: "primary"
                enabled: !dialog.busy && (!dialog.needsClient
                         || (clientId.text.trim() !== "" && clientSecret.text.trim() !== ""))
                onClicked: {
                    dialog.message = ""
                    var secret = dialog.needsClient
                        ? JSON.stringify({ client_id: clientId.text.trim(), client_secret: clientSecret.text.trim() })
                        : ""
                    core.connectorConnect("google", secret)
                }
            }
        }
    }
}
