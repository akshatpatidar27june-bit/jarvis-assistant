import QtQuick
import QtQuick.Layouts
import "../components"

DashCard {
    id: card
    title: "Background"
    iconName: "activity"
    readonly property var lines: {
        var out = []
        if (statusModel.listening) out.push({ t: "Listening for your voice", c: Theme.listening })
        if (tasksModel.activeCount > 0) out.push({ t: tasksModel.activeCount + " task(s) running", c: Theme.executing })
        if (confirmationsModel.count > 0) out.push({ t: confirmationsModel.count + " waiting for approval", c: Theme.confirm })
        if (statusModel.connectionState === "connected") out.push({ t: "Live AI session open", c: Theme.success })
        return out
    }
    Repeater {
        model: card.lines
        RowLayout {
            required property var modelData
            spacing: 8
            Rectangle { implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: modelData.c }
            Text { text: modelData.t; color: Theme.text; font.pixelSize: Theme.fontSmall }
        }
    }
    Text {
        visible: card.lines.length === 0
        text: "Nothing running. Monitors and automations will appear here."
        color: Theme.textMuted
        font.pixelSize: Theme.fontSmall
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }
}
