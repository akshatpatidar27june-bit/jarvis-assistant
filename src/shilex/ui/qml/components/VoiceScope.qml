import QtQuick
import QtQuick.Window

// A visual envelope driven only by the existing audio level, not simulated telemetry.
Item {
    id: scope
    property real level: 0
    property color tone: Theme.accent
    property bool active: false
    property real phase: 0
    readonly property bool windowVisible: !Window.window
        || (Window.window.visible && Window.window.visibility !== Window.Minimized)
    implicitHeight: 26
    onLevelChanged: plot.requestPaint()
    onToneChanged: plot.requestPaint()
    onActiveChanged: plot.requestPaint()
    Timer {
        interval: 50
        repeat: true
        running: scope.visible && scope.windowVisible && scope.active && !Theme.reduceMotion
        onTriggered: { scope.phase += 0.22; plot.requestPaint() }
    }
    Canvas {
        id: plot
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d"); ctx.reset()
            var n = Math.max(12, Math.floor(width / 5))
            var amplitude = scope.active ? Math.max(0, Math.min(1, scope.level)) : 0
            for (var i = 0; i < n; i++) {
                var envelope = Math.sin(Math.PI * (i + 0.5) / n)
                var modulation = 0.45 + 0.55 * Math.abs(Math.sin(i * 1.65 + scope.phase))
                var h = 2 + amplitude * (height - 2) * envelope * modulation
                ctx.fillStyle = Theme.withAlpha(scope.tone, amplitude > 0 ? 0.35 + 0.6 * envelope : 0.22)
                ctx.fillRect(i * width / n, (height - h) / 2, 2, h)
            }
        }
    }
}
