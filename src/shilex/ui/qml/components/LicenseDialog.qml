import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Shown once at first launch (and again when the terms change): the beta
// license in short, with links to the full terms and privacy policy.
Popup {
    id: dialog
    readonly property var general: settingsModel.values.general
    readonly property bool needed: general !== undefined
                                   && general.license_accepted !== statusModel.licenseVersion

    modal: true
    focus: true
    width: 540
    padding: 26
    anchors.centerIn: Overlay.overlay
    closePolicy: Popup.NoAutoClose
    visible: needed

    background: GlassPanel { color: Theme.bgRaised; emphasized: true }
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.7) }

    component Point: Text {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        color: Theme.textMuted
        font.pixelSize: Theme.fontBody
    }

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            text: "Welcome to " + statusModel.appName + " (beta)"
            color: Theme.text
            font.pixelSize: Theme.fontHeading
            font.weight: Font.DemiBold
        }
        Point { text: "Before you start, please agree to the terms. In short:" }
        Point { text: "• " + statusModel.appName + " runs on your Mac. Your requests are processed by Google's Gemini AI with your own key." }
        Point { text: "• Anything that sends, changes or deletes something waits for your approval. You're responsible for what you approve, and AI can make mistakes." }
        Point { text: "• It's beta software, free and provided as is." }
        Point { text: "• You may not copy, modify, redistribute or reverse-engineer the app." }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            textFormat: Text.StyledText
            color: Theme.textMuted
            linkColor: Theme.accent
            font.pixelSize: Theme.fontSmall
            text: "Read the full <a href=\"" + statusModel.termsUrl + "\">Terms of service</a> and "
                  + "<a href=\"" + statusModel.privacyUrl + "\">Privacy policy</a>."
            onLinkActivated: (link) => Qt.openUrlExternally(link)
            HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            Layout.topMargin: 6
            spacing: 10
            AppButton { text: "Quit"; kind: "ghost"; onClicked: Qt.quit() }
            AppButton {
                text: "I agree"
                kind: "primary"
                onClicked: core.updateSetting("general", "license_accepted", statusModel.licenseVersion)
            }
        }
    }
}
