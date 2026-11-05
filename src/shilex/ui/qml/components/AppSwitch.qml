import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: control
    implicitHeight: 28
    implicitWidth: 48
    padding: 0
    hoverEnabled: true
    indicator: Rectangle {
        implicitWidth: 40; implicitHeight: 22
        x: control.leftPadding
        y: (control.height - height) / 2
        radius: 11
        color: control.checked ? Theme.withAlpha(Theme.accent, 0.85) : Theme.surfaceStrong
        border.width: 1
        border.color: control.checked ? Theme.accent : Theme.borderStrong
        opacity: control.enabled ? 1 : 0.4
        Rectangle {
            x: control.checked ? parent.width - width - 3 : 3
            y: 3; implicitWidth: 16; implicitHeight: 16; radius: 8
            color: control.checked ? "#06231F" : Theme.textMuted
            Behavior on x { NumberAnimation { duration: Theme.fast } }
        }
    }
    contentItem: Item {}
}
