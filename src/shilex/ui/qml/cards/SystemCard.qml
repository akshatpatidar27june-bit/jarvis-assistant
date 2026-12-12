import QtQuick
import QtQuick.Layouts
import "../components"

DashCard {
    id: card
    title: "System vitals"
    iconName: "cpu"
    readonly property bool measured: dashboardModel.cpuHistory.length > 0
    RowLayout {
        Layout.fillWidth: true
        spacing: 18
        Repeater {
            model: [ {label: "PROCESSOR", value: dashboardModel.cpu}, {label: "MEMORY", value: dashboardModel.memory} ]
            ColumnLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    spacing: 3
                    Text { text: card.measured ? Math.round(modelData.value) : "—"; color: Theme.text; font.pixelSize: 28; font.weight: Font.Light; font.family: Theme.mono }
                    Text { text: "%"; color: Theme.textFaint; font.pixelSize: Theme.fontSmall; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 5 }
                }
                Text { text: modelData.label; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.letterSpacing: 0.8 }
            }
        }
    }
    Canvas {
        id: spark
        Layout.fillWidth: true
        Layout.preferredHeight: 40
        property var points: dashboardModel.cpuHistory
        onPointsChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d"); ctx.reset()
            ctx.strokeStyle = Theme.border
            ctx.lineWidth = 1
            for (var row = 1; row <= 3; row++) { ctx.beginPath(); ctx.moveTo(0, row * height / 3); ctx.lineTo(width, row * height / 3); ctx.stroke() }
            var p = points; if (!p || p.length < 2) return
            ctx.beginPath()
            for (var i = 0; i < p.length; i++) {
                var x = width * i / Math.max(1, p.length - 1), y = height - 2 - (height - 4) * Math.max(0, Math.min(100, p[i])) / 100
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.strokeStyle = Theme.accent; ctx.lineWidth = 1.5; ctx.stroke()
            ctx.lineTo(width, height); ctx.lineTo(0, height); ctx.closePath()
            var fade = ctx.createLinearGradient(0, 0, 0, height)
            fade.addColorStop(0, Theme.withAlpha(Theme.accent, 0.15)); fade.addColorStop(1, Theme.withAlpha(Theme.accent, 0))
            ctx.fillStyle = fade; ctx.fill()
        }
    }
    MeterBar {
        visible: dashboardModel.battery >= 0
        label: dashboardModel.onAcPower ? "Battery · charging" : "Battery"
        value: dashboardModel.battery
        tone: value < 15 ? Theme.danger : value < 30 ? Theme.confirm : Theme.success
    }
    RowLayout {
        spacing: 7
        Rectangle { implicitWidth: 6; implicitHeight: 6; radius: 3; color: !card.measured ? Theme.textFaint : dashboardModel.networkUp ? Theme.success : Theme.danger }
        Text { text: !card.measured ? "Waiting for device data" : dashboardModel.networkUp ? "Network connected" : "No network"; color: Theme.textMuted; font.pixelSize: Theme.fontCaption; Layout.fillWidth: true; wrapMode: Text.WordWrap }
    }
}
