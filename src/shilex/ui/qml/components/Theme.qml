pragma Singleton
import QtQuick

// Design tokens. Every colour, size and duration in the UI comes from here.
QtObject {
    // Surfaces
    readonly property color bg: "#080B11"
    readonly property color bgRaised: "#0D121A"
    readonly property color surface: Qt.rgba(1, 1, 1, 0.035)
    readonly property color surfaceHover: Qt.rgba(1, 1, 1, 0.06)
    readonly property color surfaceStrong: Qt.rgba(1, 1, 1, 0.085)
    readonly property color border: Qt.rgba(1, 1, 1, 0.075)
    readonly property color borderStrong: Qt.rgba(1, 1, 1, 0.14)

    // Text
    readonly property color text: "#E9EEF6"
    readonly property color textMuted: "#9AA7BA"
    readonly property color textFaint: "#627086"

    // Accents / states
    readonly property color accent: "#5EEAD4"
    readonly property color idle: "#5EEAD4"
    readonly property color listening: "#38BDF8"
    readonly property color thinking: "#A78BFA"
    readonly property color speaking: "#7DD3FC"
    readonly property color executing: "#60A5FA"
    readonly property color confirm: "#FBBF24"
    readonly property color success: "#4ADE80"
    readonly property color danger: "#F87171"
    readonly property color offline: "#64748B"

    // Shape & rhythm
    readonly property int radius: 14
    readonly property int radiusSmall: 9
    readonly property int gap: 12
    readonly property int pad: 16

    // Type scale (pixel sizes; nothing smaller than 11)
    readonly property int fontCaption: 11
    readonly property int fontSmall: 12
    readonly property int fontBody: 13
    readonly property int fontTitle: 15
    readonly property int fontHeading: 20
    readonly property int fontDisplay: 26
    readonly property string mono: Qt.platform.os === "osx" ? "Menlo" : Qt.platform.os === "windows" ? "Consolas" : "monospace"

    // Motion
    readonly property int fast: 140
    readonly property int normal: 240
    readonly property int slow: 480
    property bool reduceMotion: false

    function stateColor(state) {
        switch (state) {
        case "listening": return listening
        case "thinking": return thinking
        case "speaking": return speaking
        case "executing": return executing
        case "awaiting_confirmation": return confirm
        case "success": return success
        case "error": return danger
        case "offline": return offline
        default: return idle
        }
    }

    function stateLabel(state) {
        switch (state) {
        case "listening": return "LISTENING"
        case "thinking": return "THINKING"
        case "speaking": return "SPEAKING"
        case "executing": return "EXECUTING"
        case "awaiting_confirmation": return "NEEDS APPROVAL"
        case "success": return "DONE"
        case "error": return "ERROR"
        case "offline": return "OFFLINE"
        default: return "READY"
        }
    }

    function withAlpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
}
