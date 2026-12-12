import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property string kind: "secondary"   // primary | secondary | danger | ghost
    property color accent: kind === "danger" ? Theme.danger : Theme.accent
    property string iconName: ""
    implicitHeight: 38
    leftPadding: 16
    rightPadding: 16
    font.pixelSize: Theme.fontBody
    font.weight: Font.DemiBold
    hoverEnabled: true
    Accessible.name: text

    contentItem: Row {
        spacing: 8
        Icon {
            visible: control.iconName !== ""
            name: control.iconName
            implicitWidth: 16; implicitHeight: 16
            anchors.verticalCenter: parent.verticalCenter
            color: label.color
        }
        Text {
            id: label
            text: control.text
            font: control.font
            anchors.verticalCenter: parent.verticalCenter
            color: !control.enabled ? Theme.textFaint
                 : control.kind === "primary" ? "#06231F"
                 : control.kind === "danger" ? Theme.danger : Theme.text
        }
    }

    background: Rectangle {
        radius: Theme.radiusSmall
        color: {
            if (!control.enabled) return Theme.surface
            if (control.kind === "primary")
                return control.down ? Qt.darker(control.accent, 1.2)
                     : control.hovered ? Qt.lighter(control.accent, 1.08) : control.accent
            if (control.kind === "ghost")
                return control.hovered ? Theme.surfaceHover : "transparent"
            if (control.kind === "danger")
                return control.hovered ? Theme.withAlpha(Theme.danger, 0.16) : Theme.withAlpha(Theme.danger, 0.08)
            return control.down ? Theme.surfaceStrong : control.hovered ? Theme.surfaceHover : Theme.surface
        }
        border.width: control.activeFocus ? 2 : control.kind === "primary" || control.kind === "ghost" ? 0 : 1
        border.color: control.activeFocus ? Theme.text : control.kind === "danger" ? Theme.withAlpha(Theme.danger, 0.4)
                     : control.activeFocus ? Theme.accent : Theme.borderStrong
        Behavior on color { ColorAnimation { duration: Theme.reduceMotion ? 0 : Theme.fast } }
    }
}
