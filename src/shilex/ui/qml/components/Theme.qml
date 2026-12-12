pragma Singleton
import QtQuick

// Design tokens. Every colour, size and duration in the UI comes from here.
QtObject {
    // Surfaces
    readonly property color bg: "#080D0F"
    readonly property color bgRaised: "#0D1417"
    readonly property color panel: "#10191C"
    readonly property color panelRaised: "#152125"
    readonly property color surface: Qt.rgba(0.72, 0.86, 0.83, 0.035)
    readonly property color surfaceHover: Qt.rgba(0.72, 0.86, 0.83, 0.075)
    readonly property color surfaceStrong: Qt.rgba(0.72, 0.86, 0.83, 0.10)
    readonly property color border: Qt.rgba(0.72, 0.86, 0.83, 0.10)
    readonly property color borderStrong: Qt.rgba(0.72, 0.86, 0.83, 0.22)

    // Text
    readonly property color text: "#EDF3ED"
    readonly property color textMuted: "#A0B4B3"
    readonly property color textFaint: "#758C8E"

    // Accents / states
    readonly property color accent: "#A5F3CF"
    readonly property color gold: "#D9B782"
    readonly property color idle: "#A5F3CF"
    readonly property color listening: "#7DE7DC"
    readonly property color thinking: "#BAACF0"
    readonly property color speaking: "#C7F5E8"
    readonly property color executing: "#94C8EF"
    readonly property color confirm: "#F0C479"
    readonly property color success: "#A5F3CF"
    readonly property color danger: "#F49A91"
    readonly property color offline: "#809297"

    // Shape & rhythm
    readonly property int radius: 16
    readonly property int radiusSmall: 8
    readonly property int radiusLarge: 24
    readonly property int gap: 12
    readonly property int pad: 16

    // Type scale (pixel sizes; nothing smaller than 11)
    readonly property int fontCaption: 11
    readonly property int fontSmall: 12
    readonly property int fontBody: 13
    readonly property int fontTitle: 15
    readonly property int fontHeading: 22
    readonly property int fontDisplay: 30
    readonly property string fontFamily: Qt.platform.os === "osx" ? "SF Pro Display" : Qt.platform.os === "windows" ? "Segoe UI" : "DejaVu Sans"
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
