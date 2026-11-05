import QtQuick
import QtQuick.Layouts

// Persistent, unmissable approval panel. Only a click here (or a verified
// spoken yes, when allowed) approves an action — never the AI itself.
GlassPanel {
    id: drawer
    readonly property var request: confirmationsModel.first
    readonly property bool open: confirmationsModel.count > 0 && !!request && !!request.preview
    readonly property bool voiceAllowed: open && !!request.allowed_origins
                                         && request.allowed_origins.indexOf("voice") >= 0
    tint: Theme.confirm
    emphasized: true
    color: Theme.withAlpha(Theme.confirm, 0.07)
    implicitHeight: open ? content.implicitHeight + 2 * Theme.pad : 0
    Layout.preferredHeight: implicitHeight
    opacity: open ? 1 : 0
    visible: implicitHeight > 1
    clip: true
    Behavior on implicitHeight { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
    Behavior on opacity { NumberAnimation { duration: Theme.normal } }

    property real secondsLeft: 0
    function refreshCountdown() {
        if (!open) return
        secondsLeft = Math.max(0, (Date.parse(request.expires_at) - Date.now()) / 1000)
    }
    onRequestChanged: refreshCountdown()
    Timer { running: drawer.open; interval: 1000; repeat: true; triggeredOnStart: true; onTriggered: drawer.refreshCountdown() }

    RowLayout {
        id: content
        anchors.fill: parent
        anchors.margins: Theme.pad
        spacing: 18

        Rectangle {
            Layout.alignment: Qt.AlignTop
            implicitWidth: 40; implicitHeight: 40; radius: 12
            color: Theme.withAlpha(Theme.confirm, 0.16)
            Icon { anchors.centerIn: parent; name: "alert"; color: Theme.confirm; implicitWidth: 22; implicitHeight: 22 }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            RowLayout {
                spacing: 10
                Text {
                    text: "ACTION REQUIRES APPROVAL"
                    color: Theme.confirm
                    font.pixelSize: Theme.fontCaption
                    font.weight: Font.Bold
                    font.letterSpacing: 1.2
                }
                Text {
                    visible: confirmationsModel.count > 1
                    text: "+" + (confirmationsModel.count - 1) + " more waiting"
                    color: Theme.textMuted
                    font.pixelSize: Theme.fontCaption
                }
            }
            Text {
                text: drawer.open ? drawer.request.preview.title : ""
                color: Theme.text
                font.pixelSize: Theme.fontHeading
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }
            Text {
                visible: drawer.open && !!drawer.request.preview.summary
                text: drawer.open && drawer.request.preview.summary ? drawer.request.preview.summary : ""
                color: Theme.accent
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Repeater {
                model: drawer.open ? drawer.request.preview.fields : []
                RowLayout {
                    required property var modelData
                    spacing: 10
                    Layout.fillWidth: true
                    Text {
                        text: modelData.label
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall
                        Layout.preferredWidth: 90
                    }
                    Text {
                        text: modelData.value
                        color: Theme.text
                        font.pixelSize: Theme.fontBody
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                }
            }
            Text {
                visible: drawer.open && !!drawer.request.preview.warning
                text: drawer.open && drawer.request.preview.warning ? "⚠  " + drawer.request.preview.warning : ""
                color: Theme.confirm
                font.pixelSize: Theme.fontSmall
            }
            Text {
                text: (!drawer.voiceAllowed ? "Click to decide — voice can't approve this action. "
                       : request.risk >= 3 ? "You can also say yes with the action, e.g. “haan, delete karo”, or “no”. "
                       : "You can also say “yes” or “no”. ")
                      + "Expires in " + Math.ceil(drawer.secondsLeft) + "s."
                color: Theme.textFaint
                font.pixelSize: Theme.fontSmall
            }
        }

        ColumnLayout {
            Layout.alignment: Qt.AlignVCenter
            spacing: 8
            AppButton {
                text: "Confirm"
                kind: "primary"
                accent: Theme.confirm
                iconName: "check"
                Layout.preferredWidth: 140
                Accessible.name: "Confirm action"
                onClicked: core.resolveConfirmation(drawer.request.id, true)
            }
            AppButton {
                text: "Cancel"
                iconName: "close"
                Layout.preferredWidth: 140
                Accessible.name: "Cancel action"
                onClicked: core.resolveConfirmation(drawer.request.id, false)
            }
            AppButton {
                visible: !!drawer.request && !!drawer.request.allow_scope
                text: "Always allow"
                Layout.preferredWidth: 140
                Accessible.name: "Always allow this in " + (drawer.request ? drawer.request.allow_scope : "")
                onClicked: core.approveAlways(drawer.request.id)
            }
        }
    }
}
