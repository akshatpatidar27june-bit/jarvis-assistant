import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: bar
    implicitHeight: width < 1000 ? 80 : 94
    color: Theme.bgRaised
    readonly property bool listening: statusModel.listening
    readonly property string st: statusModel.assistantState
    readonly property bool busy: st === "speaking" || st === "executing" || st === "thinking" || listening
    signal quickActionsRequested(Item anchor)
    function focusInput() { input.forceActiveFocus() }
    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }
    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 22
        anchors.rightMargin: 22
        anchors.topMargin: bar.width < 1000 ? 12 : 10
        anchors.bottomMargin: 12
        spacing: 7
        RowLayout {
            visible: bar.width >= 1000
            Layout.fillWidth: true
            Text { text: "COMMAND CHANNEL"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 1.4 }
            Item { Layout.fillWidth: true }
            Text { text: "CTRL K  Focus     /     ESC  Stop"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.family: Theme.mono }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10
            AbstractButton {
                id: mic
                objectName: "listenButton"
                implicitWidth: 50; implicitHeight: 50
                hoverEnabled: true
                Accessible.name: bar.listening ? "Stop listening" : "Start listening"
                onClicked: core.toggleListening()
                background: Rectangle {
                    radius: 14
                    color: bar.listening ? Theme.listening : mic.hovered ? Theme.withAlpha(Theme.accent, 0.14) : Theme.withAlpha(Theme.accent, 0.07)
                    border.width: mic.activeFocus ? 2 : 1
                    border.color: mic.activeFocus ? Theme.text : bar.listening ? Theme.listening : Theme.withAlpha(Theme.accent, 0.28)
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width + 6 + statusModel.micLevel * 8
                        height: width; radius: 17
                        color: "transparent"
                        border.width: 1
                        border.color: Theme.withAlpha(Theme.listening, 0.1 + statusModel.micLevel * 0.5)
                        visible: bar.listening
                    }
                }
                contentItem: Item {
                    Icon { anchors.centerIn: parent; name: "mic"; implicitWidth: 23; implicitHeight: 23; color: bar.listening ? Theme.bg : Theme.accent }
                }
                ToolTip.visible: hovered
                ToolTip.delay: 500
                readonly property string keys: Qt.platform.os === "osx" ? "⌘⇧Space" : "Ctrl+Shift+Space"
                ToolTip.text: bar.listening ? "Stop listening (" + keys + ")" : "Talk (" + keys + ")"
            }
            TextField {
                id: input
                objectName: "commandInput"
                Layout.fillWidth: true
                implicitHeight: 50
                placeholderText: bar.width < 900 ? "Ask " + statusModel.assistantName + " anything…" : "Ask " + statusModel.assistantName + " anything, or say “Chrome kholo”…"
                placeholderTextColor: Theme.textFaint
                color: Theme.text
                font.pixelSize: Theme.fontBody + 1
                leftPadding: 18
                rightPadding: 50
                selectByMouse: true
                Accessible.name: "Command"
                background: Rectangle {
                    radius: 13
                    color: Theme.bg
                    border.width: 1
                    border.color: input.activeFocus ? Theme.withAlpha(Theme.accent, 0.7) : Theme.borderStrong
                    Behavior on border.color { ColorAnimation { duration: Theme.reduceMotion ? 0 : Theme.fast } }
                }
                onAccepted: send()
                function send() {
                    if (text.trim() === "") return
                    core.sendText(text)
                    text = ""
                }
                IconButton {
                    objectName: "sendButton"
                    anchors.right: parent.right
                    anchors.rightMargin: 6
                    anchors.verticalCenter: parent.verticalCenter
                    implicitWidth: 36; implicitHeight: 36
                    iconName: "send"
                    iconColor: Theme.accent
                    enabled: input.text.trim() !== ""
                    tip: "Send (Enter)"
                    onClicked: input.send()
                }
            }
            IconButton { iconName: "clip"; enabled: false; tip: "Attach a file — coming in a later milestone" }
            Rectangle { implicitWidth: 1; implicitHeight: 24; color: Theme.border }
            IconButton {
                id: quick
                objectName: "quickActionsButton"
                iconName: "bolt"
                iconColor: Theme.gold
                tip: "Quick actions (work even when the AI is offline)"
                onClicked: bar.quickActionsRequested(quick)
            }
            IconButton {
                objectName: "screenButton"
                iconName: "screen"
                active: statusModel.screenActive
                activeColor: Theme.danger
                tip: statusModel.screenActive ? "Stop sharing your screen" : "Share your screen with the AI (Live Screen)"
                Accessible.name: tip
                onClicked: core.toggleLiveScreen()
            }
            IconButton {
                objectName: "gesturesButton"
                iconName: "hand"
                active: statusModel.gesturesActive
                tip: statusModel.gesturesActive ? "Hand gestures on (camera stays on this computer). Click to turn off" : "Hand gestures: open palm = Stop, pinch = mic on/off"
                Accessible.name: tip
                onClicked: core.toggleGestures()
            }
            IconButton {
                objectName: "stopButton"
                iconName: "stop"
                enabled: bar.busy
                iconColor: Theme.danger
                tip: "Stop (Esc)"
                Accessible.name: "Stop"
                onClicked: core.interrupt()
            }
        }
    }
}
