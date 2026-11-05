import QtQuick
import QtQuick.Layouts

Rectangle {
    id: rail
    property int currentIndex: 0
    signal selected(int index)
    width: 64
    color: Theme.bgRaised

    readonly property var items: [
        { icon: "home", tip: "Mission Control" },
        { icon: "memory", tip: "Memory" },
        { icon: "users", tip: "Contacts" },
        { icon: "link", tip: "Connections" },
        { icon: "pulse", tip: "Diagnostics" },
        { icon: "sliders", tip: "Settings" }
    ]

    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.border }

    ColumnLayout {
        anchors.top: parent.top
        anchors.topMargin: 14
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 8
        Repeater {
            model: rail.items
            IconButton {
                required property var modelData
                required property int index
                iconName: modelData.icon
                tip: modelData.tip
                active: rail.currentIndex === index
                iconColor: Theme.textMuted
                Accessible.name: modelData.tip
                onClicked: rail.selected(index)
            }
        }
    }
}
