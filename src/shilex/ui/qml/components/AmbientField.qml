import QtQuick

// Static architectural background; animated state is concentrated in the face.
Item {
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#101A1E" }
            GradientStop { position: 0.6; color: Theme.bg }
            GradientStop { position: 1; color: "#0C1517" }
        }
    }
    Canvas {
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.strokeStyle = Qt.rgba(0.65, 0.85, 0.8, 0.028)
            ctx.lineWidth = 1
            ctx.beginPath()
            for (var x = 0.5; x < width; x += 48) { ctx.moveTo(x, 0); ctx.lineTo(x, height) }
            for (var y = 0.5; y < height; y += 48) { ctx.moveTo(0, y); ctx.lineTo(width, y) }
            ctx.stroke()
            var g = ctx.createRadialGradient(width * 0.35, height * 0.35, 0, width * 0.35, height * 0.35, width * 0.5)
            g.addColorStop(0, Qt.rgba(0.38, 0.74, 0.61, 0.045))
            g.addColorStop(1, "transparent")
            ctx.fillStyle = g
            ctx.fillRect(0, 0, width, height)
        }
    }
}
