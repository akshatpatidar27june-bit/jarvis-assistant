import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"
import "settings"

Item {
    id: page
    signal openConnections()
    property int current: 0
    onCurrentChanged: Qt.callLater(function() { sectionScroll.reveal(page.current) })
    function openSection(name) {
        const i = sections.indexOf(name)
        if (i >= 0) current = i
    }
    readonly property var sections: [
        "General", "Voice", "AI", "Connections", "Phone remote", "Privacy", "Permissions",
        "Appearance", "Routines", "Updates", "Account", "Advanced"
    ]

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: width < 780 ? 18 : 26
        spacing: 18

        PageHeader {
            Layout.fillWidth: true
            section: "06 / Personal configuration"
            title: "Settings"
            iconName: "sliders"
            metaText: page.sections[page.current].toUpperCase()
            description: "Make your assistant work the way you do. Changes are saved on this computer."
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: page.width < 900 ? 16 : 24

            GlassPanel {
                Layout.preferredWidth: page.width < 900 ? 160 : 210
                Layout.fillHeight: true
                ScrollView {
                    id: sectionScroll
                    anchors.fill: parent
                    anchors.margins: 8
                    contentWidth: availableWidth
                    clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    onHeightChanged: Qt.callLater(function() { sectionScroll.reveal(page.current) })
                    function reveal(index) {
                        const item = sectionRepeater.itemAt(index)
                        const view = contentItem as Flickable
                        if (!item || !view || view.contentY === undefined) return
                        if (item.y < view.contentY) view.contentY = item.y
                        else if (item.y + item.height > view.contentY + view.height)
                            view.contentY = Math.max(0, item.y + item.height - view.height)
                    }
                    ColumnLayout {
                        width: parent.width
                        spacing: 4
                        Text {
                            text: "CONFIGURATION"
                            color: Theme.textFaint
                            font.pixelSize: Theme.fontCaption
                            font.family: Theme.mono
                            font.letterSpacing: 1.2
                            Layout.leftMargin: 12
                            Layout.topMargin: 10
                            Layout.bottomMargin: 10
                        }
                        Repeater {
                            id: sectionRepeater
                            model: page.sections
                            AbstractButton {
                                id: sectionButton
                                required property string modelData
                                required property int index
                                Layout.fillWidth: true
                                implicitHeight: 38
                                hoverEnabled: true
                                Accessible.name: modelData + " settings"
                                Accessible.role: Accessible.PageTab
                                onClicked: modelData === "Connections" ? page.openConnections() : page.current = index
                                background: Rectangle {
                                    radius: Theme.radiusSmall
                                    color: page.current === index ? Theme.withAlpha(Theme.accent, 0.09)
                                        : sectionButton.hovered ? Theme.surfaceHover : "transparent"
                                    border.color: page.current === index ? Theme.withAlpha(Theme.accent, 0.18) : "transparent"
                                    Rectangle {
                                        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                                        width: 2; height: 14; radius: 1
                                        color: Theme.accent
                                        visible: page.current === index
                                    }
                                }
                                contentItem: Text {
                                    leftPadding: 13
                                    text: modelData
                                    color: page.current === index ? Theme.accent : Theme.textMuted
                                    font.pixelSize: Theme.fontBody
                                    font.weight: page.current === index ? Font.DemiBold : Font.Normal
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                        Item { implicitHeight: 6 }
                    }
                }
            }

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                clip: true
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                Loader {
                    width: parent.width
                    sourceComponent: {
                        switch (page.sections[page.current]) {
                        case "Voice": return voice
                        case "AI": return ai
                        case "Connections": return features
                        case "Phone remote": return remotePanel
                        case "Privacy": return privacy
                        case "Permissions": return permissionsPanel
                        case "Appearance": return general
                        case "Routines": return routinesPanel
                        case "Advanced": return advanced
                        case "Updates": case "Account": return updates
                        default: return general
                        }
                    }
                }
            }
        }
    }
    Component { id: general; GeneralPanel {} }
    Component { id: voice; VoicePanel {} }
    Component { id: ai; AIPanel {} }
    Component { id: features; FeaturesPanel {} }
    Component { id: remotePanel; RemotePanel {} }
    Component { id: routinesPanel; RoutinesPanel {} }
    Component { id: privacy; PrivacyPanel {} }
    Component { id: permissionsPanel; PermissionsPanel {} }
    Component { id: advanced; AdvancedPanel {} }
    Component { id: updates; UpdatesPanel {} }
}
