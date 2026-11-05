import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: bar
    height: 68
    color: Theme.bgRaised
    readonly property bool listening: statusModel.listening
    readonly property string st: statusModel.assistantState
    readonly property bool busy: st === "speaking" || st === "executing" || st === "thinking" || listening
    signal quickActionsRequested(Item anchor)

    function focusInput() { input.forceActiveFocus() }

    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 10

        // Voice button with a live level ring
        AbstractButton {
            id: mic
            implicitWidth: 46; implicitHeight: 46
            hoverEnabled: true
            Accessible.name: bar.listening ? "Stop listening" : "Start listening"
            onClicked: core.toggleListening()
            background: Rectangle {
                radius: width / 2
                color: bar.listening ? Theme.withAlpha(Theme.listening, 0.22)
                     : mic.hovered ? Theme.surfaceHover : Theme.surface
                border.width: 1.5
                border.color: bar.listening ? Theme.listening : Theme.borderStrong
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width + 10 + statusModel.micLevel * 16
                    height: width; radius: width / 2
                    color: "transparent"
                    border.width: 2
                    border.color: Theme.withAlpha(Theme.listening, 0.15 + statusModel.micLevel * 0.6)
                    visible: bar.listening
                }
            }
            contentItem: Item {
                Icon { anchors.centerIn: parent; name: "mic"; implicitWidth: 22; implicitHeight: 22
                       color: bar.listening ? Theme.listening : Theme.text }
            }
            ToolTip.visible: hovered
            ToolTip.delay: 500
            readonly property string keys: Qt.platform.os === "osx" ? "⌘⇧Space" : "Ctrl+Shift+Space"
            ToolTip.text: bar.listening ? "Stop listening (" + keys + ")" : "Talk (" + keys + ")"
        }

        TextField {
            id: input
            Layout.fillWidth: true
            implicitHeight: 44
            placeholderText: "Type a command…  e.g. “Chrome kholo”"
            placeholderTextColor: Theme.textFaint
            color: Theme.text
            font.pixelSize: Theme.fontBody + 1
            leftPadding: 16
            rightPadding: 48
            selectByMouse: true
            background: Rectangle {
                radius: Theme.radiusSmall
                color: Theme.surface
                border.width: 1
                border.color: input.activeFocus ? Theme.withAlpha(Theme.accent, 0.7) : Theme.borderStrong
            }
            onAccepted: send()
            function send() {
                if (text.trim() === "") return
                core.sendText(text)
                text = ""
            }
            IconButton {
                anchors.right: parent.right
                anchors.rightMargin: 4
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: 36; implicitHeight: 36
                iconName: "send"
                enabled: input.text.trim() !== ""
                tip: "Send (Enter)"
                onClicked: input.send()
            }
        }

        IconButton {
            iconName: "clip"
            enabled: false
            tip: "Attach a file — coming in a later milestone"
        }
        IconButton {
            id: quick
            iconName: "bolt"
            tip: "Quick actions (work even when the AI is offline)"
            onClicked: bar.quickActionsRequested(quick)
        }
        IconButton {
            iconName: "screen"
            active: statusModel.screenActive
            activeColor: Theme.danger
            tip: statusModel.screenActive ? "Stop sharing your screen" : "Share your screen with the AI (Live Screen)"
            Accessible.name: tip
            onClicked: core.toggleLiveScreen()
        }
        IconButton {
            iconName: "hand"
            active: statusModel.gesturesActive
            tip: statusModel.gesturesActive
                 ? "Hand gestures on (camera stays on this computer). Click to turn off"
                 : "Hand gestures: open palm = Stop, pinch = mic on/off"
            Accessible.name: tip
            onClicked: core.toggleGestures()
        }
        IconButton {
            iconName: "stop"
            enabled: bar.busy
            iconColor: Theme.danger
            tip: "Stop (Esc)"
            Accessible.name: "Stop"
            onClicked: core.interrupt()
        }
    }
}
