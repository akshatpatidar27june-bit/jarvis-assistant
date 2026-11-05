import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: control
    implicitWidth: 220
    implicitHeight: 34
    font.pixelSize: Theme.fontBody
    hoverEnabled: true
    contentItem: Text {
        leftPadding: 12
        rightPadding: 28
        text: control.displayText
        color: control.enabled ? Theme.text : Theme.textFaint
        font: control.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: Icon {
        x: control.width - width - 8
        y: (control.height - height) / 2
        implicitWidth: 14; implicitHeight: 14
        name: "chevron"
        rotation: 90
        color: Theme.textMuted
    }
    background: Rectangle {
        radius: Theme.radiusSmall
        color: control.hovered ? Theme.surfaceHover : Theme.surface
        border.width: 1
        border.color: control.activeFocus ? Theme.accent : Theme.borderStrong
    }
    delegate: ItemDelegate {
        required property var modelData
        required property int index
        width: control.width
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: typeof modelData === "object" ? modelData[control.textRole] : modelData
            color: Theme.text
            font.pixelSize: Theme.fontBody
            elide: Text.ElideRight
        }
        background: Rectangle { color: highlighted ? Theme.surfaceStrong : "transparent" }
    }
    popup.background: Rectangle {
        color: Theme.bgRaised
        radius: Theme.radiusSmall
        border.width: 1
        border.color: Theme.borderStrong
    }
}
