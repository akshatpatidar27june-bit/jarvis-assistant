import QtQuick
import QtQuick.Window

// Original, entirely procedural portrait. These inputs preserve the voice,
// gesture and assistant-state contract of the previous CoreOrb component.
Item {
    id: avatar
    objectName: "assistantAvatar"
    property string mode: "idle"
    property real micLevel: 0
    property real speakerLevel: 0
    property int gestureSerial: 0
    property bool handVisible: false
    readonly property color tone: Theme.stateColor(mode)
    readonly property bool active: mode !== "offline"
    readonly property bool windowVisible: !Window.window
        || (Window.window.visible && Window.window.visibility !== Window.Minimized)
    readonly property real inputLevel: Math.max(0, Math.min(1,
        mode === "speaking" ? speakerLevel : mode === "listening" ? micLevel : 0))
    implicitWidth: 360
    implicitHeight: 440
    Accessible.role: Accessible.Graphic
    Accessible.name: "Assistant portrait: " + Theme.stateLabel(mode)
    Accessible.description: "The face reflects the assistant's current state and audio levels."

    property real phase: 0
    property real level: 0
    property real ripple: 0
    property color drawTone: tone
    Behavior on drawTone {
        enabled: !Theme.reduceMotion
        ColorAnimation { duration: Theme.slow }
    }

    function repaint() { if (visible && windowVisible) portrait.requestPaint() }
    function updateAudio() {
        if (Theme.reduceMotion) level = inputLevel
        repaint()
    }
    onInputLevelChanged: updateAudio()
    onGestureSerialChanged: { ripple = Theme.reduceMotion ? 0 : 1; repaint() }
    onHandVisibleChanged: repaint()
    onDrawToneChanged: repaint()
    onWidthChanged: repaint()
    onHeightChanged: repaint()
    onVisibleChanged: if (visible) { level = inputLevel; repaint() }
    onWindowVisibleChanged: if (windowVisible) { level = inputLevel; repaint() }
    onModeChanged: { level = inputLevel; repaint() }

    Connections {
        target: Theme
        function onReduceMotionChanged() {
            avatar.level = avatar.inputLevel
            avatar.ripple = 0
            avatar.repaint()
        }
    }
    Timer {
        interval: 34
        repeat: true
        running: avatar.visible && avatar.windowVisible && !Theme.reduceMotion
        onTriggered: {
            avatar.phase += interval / 1000
            avatar.level += (avatar.inputLevel - avatar.level) * 0.28
            avatar.ripple = Math.max(0, avatar.ripple - 0.035)
            portrait.requestPaint()
        }
    }
    AvatarPainter { id: artist }
    Canvas {
        id: portrait
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            artist.paint(ctx, width, height, {
                mode: avatar.mode, phase: Theme.reduceMotion ? 0 : avatar.phase,
                level: avatar.level, ripple: avatar.ripple, hand: avatar.handVisible,
                tone: avatar.drawTone, reduced: Theme.reduceMotion
            })
        }
    }
}
