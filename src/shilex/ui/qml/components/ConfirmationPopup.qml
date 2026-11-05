import QtQuick
import QtQuick.Layouts
import QtQuick.Window

// Approval card that floats above every app while the main window is in the
// background or minimized, so the user can approve with one click (or by voice)
// without switching back to JARVIS.
Window {
    id: popup
    property bool mainWindowInFront: true
    // Hide instantly on click; don't wait for the core round-trip.
    property string dismissedId: ""
    readonly property var request: confirmationsModel.first
    readonly property bool pending: confirmationsModel.count > 0 && !!request && !!request.preview
    readonly property bool voiceAllowed: pending && !!request.allowed_origins
                                         && request.allowed_origins.indexOf("voice") >= 0

    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: 400
    height: card.implicitHeight
    x: Screen.virtualX + Screen.width - width - 16
    y: Screen.virtualY + 52
    // Stay put while the pointer is on the card, even if the main window comes
    // forward mid-click, so the click always lands.
    visible: pending && request.id !== dismissedId && (!mainWindowInFront || hover.hovered)
    title: statusModel.assistantName + " approval"

    HoverHandler { id: hover }

    Rectangle {
        id: card
        anchors.fill: parent
        implicitHeight: content.implicitHeight + 32
        radius: 16
        color: "#F20F121A"
        border.width: 1.5
        border.color: Theme.confirm

        ColumnLayout {
            id: content
            anchors.fill: parent
            anchors.margins: 16
            spacing: 8

            RowLayout {
                spacing: 8
                Icon { name: "alert"; color: Theme.confirm; implicitWidth: 18; implicitHeight: 18 }
                Text {
                    text: statusModel.assistantName + " NEEDS YOUR APPROVAL"
                    color: Theme.confirm
                    font.pixelSize: 11
                    font.weight: Font.Bold
                    font.letterSpacing: 1.1
                    Layout.fillWidth: true
                }
                Text {
                    visible: confirmationsModel.count > 1
                    text: "+" + (confirmationsModel.count - 1)
                    color: Theme.textMuted
                    font.pixelSize: 11
                }
            }
            Text {
                text: popup.pending ? popup.request.preview.title : ""
                color: "white"
                font.pixelSize: 16
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Text {
                visible: popup.pending && !!popup.request.preview.summary
                text: popup.pending && popup.request.preview.summary ? popup.request.preview.summary : ""
                color: Theme.accent
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Repeater {
                model: popup.pending ? popup.request.preview.fields : []
                ColumnLayout {
                    required property var modelData
                    spacing: 1
                    Layout.fillWidth: true
                    Text { text: modelData.label; color: Theme.textMuted; font.pixelSize: 11 }
                    Text {
                        text: modelData.value
                        color: "white"
                        font.pixelSize: 13
                        wrapMode: Text.WordWrap
                        maximumLineCount: 6
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                }
            }
            Text {
                visible: popup.pending && !!popup.request.preview.warning
                text: popup.pending && popup.request.preview.warning ? "⚠  " + popup.request.preview.warning : ""
                color: Theme.confirm
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Text {
                text: !popup.voiceAllowed ? "Needs a click — voice can't approve this action."
                    : request.risk >= 3 ? "🎙  Say yes with the action, e.g. “haan, delete karo” · or “cancel”"
                    : statusModel.mediaPlaying ? "🎵  Music is playing — say “" + statusModel.assistantName + ", confirm” or “" + statusModel.assistantName + ", cancel”"
                    : statusModel.listening ? "🎙  Listening — say “confirm” / “haan” · “cancel” / “nahi”"
                    : "🎙  Say “confirm” or “cancel” (turning the mic on…)"
                color: Theme.textMuted
                font.pixelSize: 11
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 4
                spacing: 8
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 34
                    radius: 9
                    color: cancelArea.containsMouse ? Theme.surfaceHover : Theme.surface
                    border.width: 1
                    border.color: Theme.borderStrong
                    Text { anchors.centerIn: parent; text: "Cancel"; color: "white"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    MouseArea {
                        id: cancelArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            popup.dismissedId = popup.request.id
                            core.resolveConfirmation(popup.request.id, false)
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 34
                    radius: 9
                    color: confirmArea.containsMouse ? Qt.lighter(Theme.confirm, 1.1) : Theme.confirm
                    Text { anchors.centerIn: parent; text: "Confirm"; color: "#231800"; font.pixelSize: 13; font.weight: Font.Bold }
                    MouseArea {
                        id: confirmArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            popup.dismissedId = popup.request.id
                            core.resolveConfirmation(popup.request.id, true)
                        }
                    }
                }
            }
            // "Always allow" for routine steps in one app (only offered when the core allows it).
            Text {
                visible: popup.pending && !!popup.request.allow_scope
                text: "Always allow this in " + (popup.request.allow_scope || "")
                color: Theme.textMuted
                font.pixelSize: 12
                font.underline: alwaysArea.containsMouse
                Layout.alignment: Qt.AlignHCenter
                Accessible.role: Accessible.Button
                Accessible.name: text
                MouseArea {
                    id: alwaysArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        popup.dismissedId = popup.request.id
                        core.approveAlways(popup.request.id)
                    }
                }
            }
        }
    }
}
