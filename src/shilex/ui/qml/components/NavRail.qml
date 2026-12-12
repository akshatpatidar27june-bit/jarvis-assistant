import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: rail
    objectName: "navRail"
    property int currentIndex: 0
    property bool compact: false
    signal selected(int index)
    implicitWidth: compact ? 72 : 206
    color: Theme.bgRaised
    readonly property var items: [
        { icon: "home", tip: "Mission Control", code: "01" },
        { icon: "memory", tip: "Memory", code: "02" },
        { icon: "users", tip: "Contacts", code: "03" },
        { icon: "link", tip: "Connections", code: "04" },
        { icon: "pulse", tip: "Diagnostics", code: "05" },
        { icon: "sliders", tip: "Settings", code: "06" }
    ]
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.border }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: rail.compact ? 12 : 14
        spacing: 6
        Text {
            visible: !rail.compact
            text: "WORKSPACE"
            color: Theme.textFaint
            font.pixelSize: Theme.fontCaption
            font.letterSpacing: 1.6
            Layout.topMargin: 12
            Layout.bottomMargin: 12
            Layout.leftMargin: 10
        }
        Repeater {
            model: rail.items
            AbstractButton {
                id: nav
                required property var modelData
                required property int index
                readonly property bool chosen: rail.currentIndex === index
                objectName: "navPage" + index
                Layout.fillWidth: true
                implicitHeight: rail.compact ? 46 : 48
                hoverEnabled: true
                Accessible.name: modelData.tip
                Accessible.role: Accessible.PageTab
                Accessible.selected: chosen
                onClicked: rail.selected(index)
                background: Rectangle {
                    radius: 10
                    color: nav.chosen ? Theme.withAlpha(Theme.accent, 0.085) : nav.hovered ? Theme.surfaceHover : "transparent"
                    border.width: nav.activeFocus || nav.chosen ? 1 : 0
                    border.color: nav.activeFocus ? Theme.accent : Theme.withAlpha(Theme.accent, 0.16)
                    Rectangle {
                        visible: nav.chosen
                        width: 3; height: 18; radius: 1.5
                        anchors.left: parent.left; anchors.leftMargin: -7
                        anchors.verticalCenter: parent.verticalCenter
                        color: Theme.accent
                    }
                }
                contentItem: RowLayout {
                    spacing: 10
                    Icon {
                        name: nav.modelData.icon
                        color: nav.chosen ? Theme.accent : Theme.textMuted
                        Layout.leftMargin: rail.compact ? 0 : 12
                        Layout.alignment: Qt.AlignHCenter
                        implicitWidth: 19; implicitHeight: 19
                    }
                    Text {
                        visible: !rail.compact
                        Layout.fillWidth: true
                        text: nav.modelData.tip
                        color: nav.chosen ? Theme.text : Theme.textMuted
                        font.pixelSize: Theme.fontSmall
                        font.weight: nav.chosen ? Font.DemiBold : Font.Normal
                    }
                    Text {
                        visible: !rail.compact
                        Layout.rightMargin: 10
                        text: nav.modelData.code
                        color: nav.chosen ? Theme.accent : Theme.textFaint
                        font.family: Theme.mono
                        font.pixelSize: Theme.fontCaption
                    }
                }
                ToolTip.visible: hovered && rail.compact
                ToolTip.text: modelData.tip
                ToolTip.delay: 350
            }
        }
        Item { Layout.fillHeight: true; Layout.minimumHeight: 4 }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 12
            Layout.bottomMargin: 6
            spacing: 10
            Rectangle {
                implicitWidth: 30; implicitHeight: 30; radius: 9
                color: Theme.surfaceStrong
                Icon { anchors.centerIn: parent; name: "cpu"; width: 16; height: 16; color: Theme.gold }
            }
            ColumnLayout {
                visible: !rail.compact
                Layout.fillWidth: true
                spacing: 3
                Text { text: statusModel.osName || "DESKTOP"; color: Theme.text; font.pixelSize: Theme.fontSmall; font.weight: Font.Medium }
                Text { text: "v" + (statusModel.version || "—"); color: Theme.textFaint; font.family: Theme.mono; font.pixelSize: Theme.fontCaption }
            }
        }
    }
}
