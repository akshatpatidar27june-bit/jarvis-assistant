import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: control
    property string iconName: "dot"
    property color iconColor: Theme.text
    property color activeColor: Theme.accent
    property bool active: false
    property string tip: ""
    implicitWidth: 40
    implicitHeight: 40
    hoverEnabled: true

    background: Rectangle {
        radius: Theme.radiusSmall
        color: control.active ? Theme.withAlpha(control.activeColor, 0.16)
             : control.down ? Theme.surfaceStrong
             : control.hovered ? Theme.surfaceHover : "transparent"
        border.width: control.active ? 1 : 0
        border.color: Theme.withAlpha(control.activeColor, 0.5)
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            implicitWidth: 20; implicitHeight: 20
            name: control.iconName
            color: !control.enabled ? Theme.textFaint : control.active ? control.activeColor : control.iconColor
        }
    }
    ToolTip.visible: hovered && tip !== ""
    ToolTip.text: tip
    ToolTip.delay: 500
}
