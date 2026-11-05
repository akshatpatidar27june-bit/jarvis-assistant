import QtQuick
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: meter
    property string label: ""
    property real value: 0      // 0..100
    property string valueText: Math.round(value) + "%"
    property color tone: value > 85 ? Theme.danger : value > 65 ? Theme.confirm : Theme.accent
    spacing: 4
    Layout.fillWidth: true
    RowLayout {
        Layout.fillWidth: true
        Text { text: meter.label; color: Theme.textMuted; font.pixelSize: Theme.fontSmall; Layout.fillWidth: true }
        Text { text: meter.valueText; color: Theme.text; font.pixelSize: Theme.fontSmall; font.family: Theme.mono }
    }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 4; radius: 2
        color: Theme.surfaceStrong
        Rectangle {
            width: parent.width * Math.max(0, Math.min(1, meter.value / 100))
            height: parent.height; radius: 2
            color: meter.tone
            Behavior on width { NumberAnimation { duration: Theme.slow; easing.type: Easing.OutCubic } }
        }
    }
}
