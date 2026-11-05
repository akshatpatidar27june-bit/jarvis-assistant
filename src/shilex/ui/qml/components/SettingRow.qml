import QtQuick
import QtQuick.Layouts

// Label + description on the left, a control on the right.
RowLayout {
    id: row
    property string label: ""
    property string description: ""
    default property alias control: holder.data
    spacing: 16
    Layout.fillWidth: true

    ColumnLayout {
        spacing: 2
        Layout.fillWidth: true
        Text {
            text: row.label
            color: Theme.text
            font.pixelSize: Theme.fontBody
            font.weight: Font.Medium
        }
        Text {
            visible: row.description !== ""
            text: row.description
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
    Item {
        id: holder
        implicitWidth: childrenRect.width
        implicitHeight: childrenRect.height
        Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
    }
}
