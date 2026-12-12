import QtQuick
import QtQuick.Layouts

// Controls move below their labels on compact windows; short switches stay inline.
GridLayout {
    id: row
    property string label: ""
    property string description: ""
    default property alias control: holder.data
    readonly property bool stacked: width < 540 && holder.implicitWidth > 96
    columns: stacked ? 1 : 2
    columnSpacing: 16
    rowSpacing: 10
    Layout.fillWidth: true

    ColumnLayout {
        spacing: 5
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Text {
            text: row.label
            color: Theme.text
            font.pixelSize: Theme.fontBody
            font.weight: Font.Medium
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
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
        Layout.alignment: (row.stacked ? Qt.AlignLeft : Qt.AlignRight) | Qt.AlignVCenter
    }
}
