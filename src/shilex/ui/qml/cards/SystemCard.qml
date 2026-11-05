import QtQuick
import QtQuick.Layouts
import "../components"

DashCard {
    title: "System"
    iconName: "cpu"

    Canvas {
        id: spark
        Layout.fillWidth: true
        Layout.preferredHeight: 34
        property var points: dashboardModel.cpuHistory
        onPointsChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d"); ctx.reset()
            var p = points; if (!p || p.length < 2) return
            ctx.strokeStyle = Theme.accent; ctx.lineWidth = 1.5
            ctx.beginPath()
            for (var i = 0; i < p.length; i++) {
                var x = width * i / 29, y = height - 2 - (height - 4) * p[i] / 100
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.stroke()
        }
    }
    MeterBar { label: "CPU"; value: dashboardModel.cpu }
    MeterBar { label: "Memory"; value: dashboardModel.memory }
    MeterBar {
        visible: dashboardModel.battery >= 0
        label: dashboardModel.onAcPower ? "Battery · charging" : "Battery"
        value: dashboardModel.battery
        tone: value < 15 ? Theme.danger : value < 30 ? Theme.confirm : Theme.success
    }
    RowLayout {
        spacing: 6
        Rectangle { implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: dashboardModel.networkUp ? Theme.success : Theme.danger }
        Text { text: dashboardModel.networkUp ? "Network connected" : "No network"; color: Theme.textMuted; font.pixelSize: Theme.fontSmall }
    }
}
