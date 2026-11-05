import QtQuick

// "Lattice Halo": an original visual. Layers, back to front: a soft glow, two
// counter-rotating wireframe shells, a breathing particle lattice, a spiral
// core, and per-state extras — a voice waveform ring while listening/speaking,
// orbiting linked nodes while a tool runs, a pulsing dashed ring while waiting
// for approval, and a ripple whenever a hand gesture is recognised.
Item {
    id: orb
    property string mode: "idle"
    property real micLevel: 0
    property real speakerLevel: 0
    property int gestureSerial: 0     // bump to play the gesture ripple
    property bool handVisible: false  // small marker while gestures see a hand
    readonly property color tone: Theme.stateColor(mode)
    readonly property bool active: mode !== "offline"
    implicitWidth: 240
    implicitHeight: 240

    property real phase: 0
    property real level: 0          // smoothed audio level driving deformation
    property real ripple: 0         // 1 → 0 after a gesture
    property real energy: 0.4       // smoothed per-state intensity
    property color drawTone: tone
    Behavior on drawTone { ColorAnimation { duration: Theme.slow } }

    onGestureSerialChanged: { ripple = 1; canvas.requestPaint() }

    function stateEnergy(m) {
        switch (m) {
        case "listening": return 0.75
        case "thinking": return 0.85
        case "speaking": return 1.0
        case "executing": return 0.9
        case "awaiting_confirmation": return 0.7
        case "error": return 0.6
        case "offline": return 0.15
        default: return 0.4
        }
    }

    Timer {
        id: ticker
        interval: 33
        repeat: true
        running: orb.visible && !Theme.reduceMotion
        onTriggered: {
            var speed = orb.mode === "thinking" ? 0.055
                      : orb.mode === "executing" ? 0.04
                      : orb.mode === "offline" ? 0.006 : 0.018
            orb.phase += speed
            var target = orb.mode === "speaking" ? orb.speakerLevel
                       : orb.mode === "listening" ? orb.micLevel : 0
            orb.level += (target - orb.level) * 0.25
            orb.energy += (orb.stateEnergy(orb.mode) - orb.energy) * 0.06
            if (orb.ripple > 0) orb.ripple = Math.max(0, orb.ripple - 0.035)
            canvas.requestPaint()
        }
    }
    onDrawToneChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onModeChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative

        function rgba(c, a) { return Qt.rgba(c.r, c.g, c.b, Math.max(0, Math.min(1, a))) }

        function drawGlow(ctx, cx, cy, r, c, k) {
            var g = ctx.createRadialGradient(cx, cy, r * 0.1, cx, cy, r * 1.6)
            g.addColorStop(0, rgba(c, 0.24 * k))
            g.addColorStop(0.55, rgba(c, 0.07 * k))
            g.addColorStop(1, rgba(c, 0))
            ctx.fillStyle = g
            ctx.fillRect(0, 0, width, height)
        }

        // A wireframe sphere seen from slightly above: meridians are ellipses
        // whose width follows the spin angle; a few latitude rings stay put.
        function drawShell(ctx, cx, cy, R, c, alpha, spin, tilt) {
            ctx.save()
            ctx.translate(cx, cy)
            ctx.rotate(tilt)
            ctx.lineWidth = 0.8
            for (var m = 0; m < 6; m++) {
                var a = spin + m * Math.PI / 6
                var w = Math.abs(Math.cos(a)) * R
                ctx.strokeStyle = rgba(c, alpha * (0.35 + 0.65 * Math.abs(Math.sin(a))))
                ctx.beginPath()
                ctx.ellipse(-w, -R, 2 * w, 2 * R)
                ctx.stroke()
            }
            ctx.strokeStyle = rgba(c, alpha * 0.7)
            for (var l = -2; l <= 2; l++) {
                var y = R * l / 3
                var lr = Math.sqrt(Math.max(0, R * R - y * y))
                ctx.beginPath()
                ctx.ellipse(-lr, y - lr * 0.18, 2 * lr, lr * 0.36)
                ctx.stroke()
            }
            ctx.restore()
        }

        function drawLattice(ctx, cx, cy, r, c, t, amp, sat) {
            var rings = 11, perRing = 30
            var tilt = 0.42, ct = Math.cos(tilt), st = Math.sin(tilt)
            for (var i = 1; i < rings; i++) {
                var phi = Math.PI * i / rings
                var dir = (i % 2 === 0) ? 1 : -1
                for (var j = 0; j < perRing; j++) {
                    var theta = 2 * Math.PI * j / perRing + t * dir * (0.6 + i * 0.03)
                    var x = Math.sin(phi) * Math.cos(theta)
                    var y = Math.cos(phi)
                    var z = Math.sin(phi) * Math.sin(theta)
                    var y2 = y * ct - z * st
                    var z2 = y * st + z * ct
                    var wobble = 1 + amp * 0.16 * Math.sin(phi * 4 + theta * 2 + t * 6)
                    var depth = (z2 + 1) / 2
                    ctx.fillStyle = rgba(c, (0.10 + 0.80 * depth) * sat)
                    ctx.beginPath()
                    ctx.arc(cx + x * r * wobble, cy + y2 * r * wobble, 0.7 + 1.9 * depth, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
        }

        // Three arms of dots winding out from the centre; spins faster with energy.
        function drawSpiral(ctx, cx, cy, r, c, t, k, sat) {
            var core = ctx.createRadialGradient(cx, cy, 0, cx, cy, r * 0.5)
            core.addColorStop(0, Qt.rgba(1, 1, 1, 0.6 * sat))
            core.addColorStop(0.35, rgba(c, 0.35 * sat))
            core.addColorStop(1, rgba(c, 0))
            ctx.fillStyle = core
            ctx.beginPath()
            ctx.arc(cx, cy, r * 0.5, 0, Math.PI * 2)
            ctx.fill()
            var spin = t * (1.2 + 2.2 * k)
            for (var arm = 0; arm < 3; arm++) {
                for (var s = 0; s < 14; s++) {
                    var f = s / 14
                    var a = spin + arm * 2 * Math.PI / 3 + f * 3.4
                    var rr = r * 0.42 * f
                    ctx.fillStyle = Qt.rgba(1, 1, 1, (0.75 - 0.6 * f) * sat)
                    ctx.beginPath()
                    ctx.arc(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr * 0.9, 1.6 - f, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
        }

        function drawWaveRing(ctx, cx, cy, R, c, t, amp) {
            var n = 72
            ctx.strokeStyle = rgba(c, 0.35 + 0.5 * amp)
            ctx.lineWidth = 1.4
            ctx.beginPath()
            for (var i = 0; i <= n; i++) {
                var a = 2 * Math.PI * i / n
                var d = amp * R * 0.06 * (Math.sin(a * 6 + t * 7) + 0.6 * Math.sin(a * 11 - t * 5))
                var x = cx + Math.cos(a) * (R + d), y = cy + Math.sin(a) * (R + d)
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.stroke()
        }

        // Tool running: linked nodes travelling on a tilted orbit.
        function drawSatellites(ctx, cx, cy, R, c, t) {
            var pts = []
            for (var i = 0; i < 5; i++) {
                var a = t * 1.6 + i * 2 * Math.PI / 5
                pts.push({ x: cx + Math.cos(a) * R, y: cy + Math.sin(a) * R * 0.38 - Math.cos(a) * R * 0.12,
                           d: (Math.sin(a) + 1) / 2 })
            }
            ctx.lineWidth = 0.9
            for (var j = 0; j < pts.length; j++) {
                var p = pts[j], q = pts[(j + 2) % pts.length]
                ctx.strokeStyle = rgba(c, 0.18 + 0.25 * Math.min(p.d, q.d))
                ctx.beginPath()
                ctx.moveTo(p.x, p.y)
                ctx.lineTo(q.x, q.y)
                ctx.stroke()
            }
            for (var k = 0; k < pts.length; k++) {
                ctx.fillStyle = rgba(c, 0.45 + 0.55 * pts[k].d)
                ctx.beginPath()
                ctx.arc(pts[k].x, pts[k].y, 2 + 2.2 * pts[k].d, 0, Math.PI * 2)
                ctx.fill()
            }
        }

        function drawDashedRing(ctx, cx, cy, R, c, t) {
            var dashes = 36
            ctx.strokeStyle = rgba(c, 0.45 + 0.35 * Math.sin(t * 2.4))
            ctx.lineWidth = 2
            for (var i = 0; i < dashes; i++) {
                var a = 2 * Math.PI * i / dashes + t * 0.4
                ctx.beginPath()
                ctx.arc(cx, cy, R, a, a + Math.PI / dashes)
                ctx.stroke()
            }
        }

        onPaint: {
            var ctx = getContext("2d")
            var w = width, h = height
            ctx.reset()
            var cx = w / 2, cy = h / 2
            var t = orb.phase
            var k = orb.energy
            var mode = orb.mode
            if (mode === "error") {  // a small glitchy shake
                cx += Math.sin(t * 37) * 1.5
                cy += Math.cos(t * 29) * 1.0
            }
            var pulse = mode === "thinking" ? 0.06 * Math.sin(t * 3.2)
                      : mode === "awaiting_confirmation" ? 0.04 * Math.sin(t * 2.4)
                      : 0.02 * Math.sin(t * 1.1)
            var r = Math.min(w, h) * 0.30 * (1 + pulse)
            var c = orb.drawTone
            var sat = orb.active ? 1 : 0.5
            var amp = Math.min(1, orb.level * 1.6)

            drawGlow(ctx, cx, cy, r, c, (0.6 + 0.6 * k) * sat)
            drawShell(ctx, cx, cy, r * 1.30, c, 0.16 * sat * (0.5 + k), t * 0.35, -0.18)
            drawShell(ctx, cx, cy, r * 1.12, c, 0.12 * sat * (0.5 + k), -t * 0.5, 0.22)
            ctx.globalCompositeOperation = "lighter"
            drawLattice(ctx, cx, cy, r, c, t, amp, sat)
            drawSpiral(ctx, cx, cy, r, c, t, k, sat)
            ctx.globalCompositeOperation = "source-over"

            if (mode === "listening" || mode === "speaking")
                drawWaveRing(ctx, cx, cy, r * 1.48, c, t, Math.max(0.15, amp))
            else {
                ctx.strokeStyle = rgba(c, 0.30 * sat)
                ctx.lineWidth = 1.2
                ctx.beginPath()
                ctx.ellipse(cx - r * 1.45, cy - r * 1.45 * 0.28, r * 2.9, r * 2.9 * 0.28)
                ctx.stroke()
            }
            if (mode === "executing")
                drawSatellites(ctx, cx, cy, r * 1.5, c, t)
            if (mode === "awaiting_confirmation")
                drawDashedRing(ctx, cx, cy, r * 1.58, c, t)

            if (orb.ripple > 0) {
                var e = 1 - orb.ripple
                ctx.strokeStyle = Qt.rgba(1, 1, 1, 0.7 * orb.ripple)
                ctx.lineWidth = 2.5 * orb.ripple + 0.5
                ctx.beginPath()
                ctx.arc(cx, cy, r * (0.6 + 1.1 * e), 0, Math.PI * 2)
                ctx.stroke()
            }
            if (orb.handVisible) {
                ctx.fillStyle = rgba(c, 0.9)
                ctx.beginPath()
                ctx.arc(w - 10, 10, 3.5, 0, Math.PI * 2)
                ctx.fill()
            }
        }
    }
}
