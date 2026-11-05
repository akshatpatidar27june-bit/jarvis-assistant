import QtQuick
import QtQuick.Layouts

// Visible whenever the AI connection is interrupted. Never silent.
Rectangle {
    id: banner
    readonly property string conn: statusModel.connectionState
    readonly property bool problem: conn === "backoff" || conn === "reconnecting" || conn === "offline" || conn === "degraded"
    readonly property color tone: conn === "offline" ? Theme.danger : Theme.confirm
    height: problem ? 38 : 0
    clip: true
    visible: height > 0.5
    color: Theme.withAlpha(tone, 0.10)
    Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }

    property real remaining: statusModel.retryIn
    onConnChanged: remaining = statusModel.retryIn
    Timer {
        running: banner.problem && banner.remaining > 0
        interval: 1000; repeat: true
        onTriggered: banner.remaining = Math.max(0, banner.remaining - 1)
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 20
        anchors.rightMargin: 12
        spacing: 10
        Icon { name: "alert"; color: banner.tone; implicitWidth: 16; implicitHeight: 16 }
        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            color: Theme.text
            font.pixelSize: Theme.fontBody
            text: {
                if (banner.conn === "degraded") return "The AI is slow to respond…"
                var base = statusModel.connectionDetail || "Connection interrupted"
                if (banner.conn === "reconnecting") return base + " — reconnecting…"
                if (banner.remaining > 0) return base + " — retrying in " + Math.ceil(banner.remaining) + "s"
                return base
            }
        }
        AppButton {
            visible: banner.conn !== "degraded" && banner.conn !== "reconnecting"
            text: "Retry now"
            kind: "ghost"
            implicitHeight: 28
            onClicked: core.reconnect()
        }
    }
}
