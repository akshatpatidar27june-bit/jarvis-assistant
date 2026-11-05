import QtQuick
import QtQuick.Window

// Original line icons drawn on a 24x24 grid and tinted with `color`.
Item {
    id: root
    property string name: "dot"
    property color color: Theme.text
    property real stroke: 1.8
    implicitWidth: 20
    implicitHeight: 20

    readonly property var paths: ({
        "volume": "M4 9.5h3.5L12 5.5v13l-4.5-4H4z M15.5 9a4 4 0 0 1 0 6 M18 6.5a7.5 7.5 0 0 1 0 11",
        "volume-up": "M4 9.5h3.5L12 5.5v13l-4.5-4H4z M15.5 9a4 4 0 0 1 0 6 M18 6.5a7.5 7.5 0 0 1 0 11",
        "volume-down": "M4 9.5h3.5L12 5.5v13l-4.5-4H4z M15.5 9a4 4 0 0 1 0 6",
        "mute": "M4 9.5h3.5L12 5.5v13l-4.5-4H4z M15.5 9.5l5 5 M20.5 9.5l-5 5",
        "mic": "M12 3.5a3 3 0 0 1 3 3v5.5a3 3 0 0 1-6 0V6.5a3 3 0 0 1 3-3z M5.5 11.5a6.5 6.5 0 0 0 13 0 M12 18v3",
        "stop": "M7 7h10v10H7z",
        "send": "M4 12L20 4l-5 16-3-6.5z M12 13.5L20 4",
        "home": "M4 11l8-6.5 8 6.5v8.5h-5.5v-5h-5v5H4z",
        "link": "M10.5 13.5a3.5 3.5 0 0 0 5 0l3-3a3.5 3.5 0 0 0-5-5l-1 1 M13.5 10.5a3.5 3.5 0 0 0-5 0l-3 3a3.5 3.5 0 0 0 5 5l1-1",
        "users": "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6 M16 4.3a3.5 3.5 0 0 1 0 6.4 M18 14.3c1.8.8 3 2.7 3 4.7",
        "pulse": "M3 12h4l2.5-6 5 12 2.5-6h4",
        "sliders": "M4 7h9 M17 7h3 M15 5v4 M4 12h3 M11 12h9 M9 10v4 M4 17h11 M19 17h1 M17 15v4",
        "bolt": "M13 3L5 13.5h6L10 21l8-10.5h-6z",
        "clip": "M19 11.5l-7.5 7.5a4.5 4.5 0 0 1-6.4-6.4l8-8a3 3 0 0 1 4.3 4.3l-7.7 7.7a1.5 1.5 0 0 1-2.1-2.1l7-7",
        "screen": "M3.5 5h17v11h-17z M8 20h8 M12 16v4",
        "check": "M5 12.5l4.5 4.5L19 7",
        "close": "M6.5 6.5l11 11 M17.5 6.5l-11 11",
        "alert": "M12 4l9 16H3z M12 10v4.5 M12 17.5v.5",
        "cpu": "M7 7h10v10H7z M10 3v4 M14 3v4 M10 17v4 M14 17v4 M3 10h4 M3 14h4 M17 10h4 M17 14h4",
        "calendar": "M4.5 6h15v13.5h-15z M4.5 10h15 M8.5 3.5v4 M15.5 3.5v4",
        "mail": "M3.5 6h17v12h-17z M3.5 7l8.5 6.5L20.5 7",
        "activity": "M12 4.5a7.5 7.5 0 1 0 7.5 7.5 M12 8v4l3 2",
        "refresh": "M19 12a7 7 0 1 1-2.1-5 M19 4.5V9h-4.5",
        "copy": "M8.5 8.5h11v11h-11z M15.5 8.5V4.5h-11v11h4",
        "key": "M14.5 9.5a4 4 0 1 1-1.5-3.1 M13 12.5l7 7 M17 16.5l2-2",
        "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4.5 20a7.5 7.5 0 0 1 15 0",
        "chevron": "M9 6l6 6-6 6",
        "memory": "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M12 3v2.5 M12 18.5V21 M3 12h2.5 M18.5 12H21 M5.6 5.6l1.8 1.8 M16.6 16.6l1.8 1.8 M5.6 18.4l1.8-1.8 M16.6 7.4l1.8-1.8",
        "pin": "M9 4h6l-1 6 3 3H7l3-3z M12 13v7",
        "trash": "M5 7h14 M10 7V4.5h4V7 M7 7l1 12.5h8L17 7",
        "edit": "M5 19l1-4 10-10 3 3-10 10z M14 7l3 3",
        "hand": "M8 13V6.5a1.5 1.5 0 0 1 3 0V12 M11 11V5a1.5 1.5 0 0 1 3 0v6 M14 11V6.5a1.5 1.5 0 0 1 3 0V14a6 6 0 0 1-6 6h-1a5 5 0 0 1-4.2-2.3L4.5 14a1.5 1.5 0 0 1 2.5-1.6L8 13.5",
        "dot": "M12 11.5v1"
    })

    // Rendered as an SVG image (not a Shape) so it clips correctly on every
    // scene-graph backend, including software rendering on VMs/remote desktops.
    readonly property string svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        + 'stroke="' + root.color.toString() + '" stroke-opacity="' + root.color.a + '" '
        + 'stroke-width="' + root.stroke + '" stroke-linecap="round" stroke-linejoin="round">'
        + '<path d="' + (root.paths[root.name] || root.paths["dot"]) + '"/></svg>'

    Image {
        anchors.fill: parent
        source: "data:image/svg+xml;utf8," + encodeURIComponent(root.svg)
        sourceSize: Qt.size(Math.ceil(root.width * Screen.devicePixelRatio),
                            Math.ceil(root.height * Screen.devicePixelRatio))
        smooth: true
        mipmap: false
        cache: true
        asynchronous: false
    }
}
