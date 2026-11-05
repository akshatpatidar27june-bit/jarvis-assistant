import QtQuick
import QtQuick.Layouts
import "../components"

DashCard {
    id: card
    title: "Connections"
    iconName: "link"
    signal manageRequested()

    function tone(state) {
        return state === "connected" ? Theme.success
             : state === "needs_attention" ? Theme.confirm
             : state === "disconnected" ? Theme.danger : Theme.textFaint
    }
    Repeater {
        model: connectionsModel.connectors
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 8
            Rectangle { implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: card.tone(modelData.state) }
            Text { text: modelData.name; color: Theme.text; font.pixelSize: Theme.fontSmall; Layout.fillWidth: true }
            Text {
                text: modelData.state === "unavailable" ? "Soon" : modelData.state.replace("_", " ")
                color: Theme.textMuted; font.pixelSize: Theme.fontCaption
            }
        }
    }
    AppButton { text: "Manage"; kind: "ghost"; implicitHeight: 28; onClicked: card.manageRequested() }
}
