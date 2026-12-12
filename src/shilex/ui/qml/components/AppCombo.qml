import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: control
    implicitWidth: 220
    implicitHeight: 38
    padding: 0
    font.pixelSize: Theme.fontBody
    focusPolicy: Qt.StrongFocus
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
        rotation: control.popup.visible ? -90 : 90
        color: control.activeFocus || control.popup.visible ? Theme.accent : Theme.textMuted
        Behavior on rotation { NumberAnimation { duration: Theme.reduceMotion ? 0 : Theme.fast } }
    }
    background: Rectangle {
        radius: Theme.radiusSmall
        color: control.activeFocus ? Theme.withAlpha(Theme.accent, 0.045)
            : control.hovered ? Theme.surfaceHover : Theme.surface
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.borderStrong
    }
    delegate: ItemDelegate {
        id: choice
        required property var modelData
        required property int index
        width: control.width
        implicitHeight: 38
        highlighted: control.highlightedIndex === index
        text: typeof modelData === "object" ? modelData[control.textRole] : modelData
        contentItem: Item {
            implicitHeight: optionText.implicitHeight
            Text {
                id: optionText
                anchors.left: parent.left
                anchors.right: check.left
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 4
                text: choice.text
                color: choice.highlighted ? Theme.accent : Theme.text
                font.pixelSize: Theme.fontBody
                elide: Text.ElideRight
            }
            Icon {
                id: check
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                width: 15; height: 15
                name: "check"; color: Theme.accent
                visible: control.currentIndex === choice.index
            }
        }
        background: Rectangle {
            radius: Theme.radiusSmall - 2
            color: choice.highlighted ? Theme.withAlpha(Theme.accent, 0.09) : "transparent"
        }
    }
    popup.background: Rectangle {
        color: Theme.panelRaised
        radius: Theme.radiusSmall
        border.width: 1
        border.color: Theme.borderStrong
    }
}
