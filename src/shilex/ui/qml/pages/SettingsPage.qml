import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"
import "settings"

Item {
    id: page
    signal openConnections()
    property int current: 0
    function openSection(name) {
        const i = sections.indexOf(name)
        if (i >= 0) current = i
    }
    readonly property var sections: [
        "General", "Voice", "AI", "Connections", "Phone remote", "Privacy", "Permissions",
        "Appearance", "Routines", "Updates", "Account", "Advanced"
    ]

    RowLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 24

        ColumnLayout {
            Layout.preferredWidth: 200
            Layout.fillHeight: true
            spacing: 4
            Text { text: "Settings"; color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold; Layout.bottomMargin: 12 }
            Repeater {
                model: page.sections
                AbstractButton {
                    required property string modelData
                    required property int index
                    Layout.fillWidth: true
                    implicitHeight: 34
                    hoverEnabled: true
                    onClicked: modelData === "Connections" ? page.openConnections() : page.current = index
                    background: Rectangle {
                        radius: Theme.radiusSmall
                        color: page.current === index ? Theme.surfaceStrong : parent.hovered ? Theme.surface : "transparent"
                    }
                    contentItem: Text {
                        leftPadding: 12
                        text: modelData
                        color: page.current === index ? Theme.text : Theme.textMuted
                        font.pixelSize: Theme.fontBody
                        font.weight: page.current === index ? Font.DemiBold : Font.Normal
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
            Item { Layout.fillHeight: true }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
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
