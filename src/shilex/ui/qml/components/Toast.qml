import QtQuick

// Transient notice in the top-right corner. Errors stay longer.
GlassPanel {
    id: toast
    property string message: noticesModel.message
    property string level: noticesModel.level
    readonly property color tone: level === "error" ? Theme.danger
                                 : level === "warning" ? Theme.confirm : Theme.accent
    width: Math.min(420, Math.max(260, label.implicitWidth + 64))
    height: label.implicitHeight + 28
    emphasized: true
    tint: tone
    opacity: 0
    visible: opacity > 0
    color: Theme.bgRaised

    Connections {
        target: noticesModel
        function onPosted() {
            toast.opacity = 1
            hideTimer.interval = toast.level === "error" ? 9000 : 4500
            hideTimer.restart()
        }
    }
    Timer { id: hideTimer; onTriggered: toast.opacity = 0 }
    Behavior on opacity { NumberAnimation { duration: Theme.normal } }

    Icon {
        id: glyph
        anchors.left: parent.left
        anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 18; implicitHeight: 18
        name: toast.level === "info" ? "check" : "alert"
        color: toast.tone
    }
    Text {
        id: label
        anchors.left: glyph.right
        anchors.leftMargin: 10
        anchors.right: parent.right
        anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        text: toast.message
        color: Theme.text
        font.pixelSize: Theme.fontBody
        wrapMode: Text.WordWrap
    }
    MouseArea { anchors.fill: parent; onClicked: toast.opacity = 0 }
}
