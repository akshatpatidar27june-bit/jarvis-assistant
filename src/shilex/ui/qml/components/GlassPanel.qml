import QtQuick

// Translucent surface with a hairline border and a soft top highlight.
Rectangle {
    id: panel
    property color tint: "transparent"
    property bool emphasized: false
    radius: Theme.radius
    color: emphasized ? Theme.panelRaised : Theme.panel
    border.width: 1
    border.color: tint.a > 0 ? Theme.withAlpha(tint, 0.28) : Theme.border

    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0.72, 0.95, 0.87, 0.035) }
            GradientStop { position: 0.35; color: "transparent" }
        }
    }
    Rectangle {
        visible: panel.tint.a > 0
        anchors.fill: parent
        radius: parent.radius
        color: Theme.withAlpha(panel.tint, 0.025)
    }
    Behavior on border.color { ColorAnimation { duration: Theme.reduceMotion ? 0 : Theme.normal } }
}
