import QtQuick

// Original facial topology. No photographs, downloaded models, remote assets
// or face-tracking data are used by this decorative visualisation.
QtObject {
    readonly property var profile: [
        [-1.02, 0.05], [-0.96, 0.43], [-0.84, 0.72], [-0.66, 0.91],
        [-0.43, 0.99], [-0.20, 1.0], [0.05, 0.96], [0.28, 0.89],
        [0.48, 0.80], [0.66, 0.69], [0.83, 0.51], [0.96, 0.28], [1.0, 0.08]
    ]
    readonly property var topology: makeMesh()

    function gauss(x, y, cx, cy, sx, sy) {
        return Math.exp(-Math.pow((x - cx) / sx, 2) - Math.pow((y - cy) / sy, 2))
    }
    function radius(y) {
        for (var i = 1; i < profile.length; i++) {
            if (y <= profile[i][0]) {
                var p = profile[i - 1], q = profile[i]
                var f = (y - p[0]) / (q[0] - p[0])
                return p[1] + (q[1] - p[1]) * f
            }
        }
        return profile[profile.length - 1][1]
    }
    function surface(u, v, offset) {
        var z = 38 * Math.sqrt(Math.max(0, 1 - u * u))
        z += 20 * gauss(u, v, 0, 0.14, 0.15, 0.34)   // nose bridge
        z += 19 * gauss(u, v, 0, 0.28, 0.19, 0.12)   // nose tip
        z -= 12 * gauss(u, v, -0.36, -0.14, 0.23, 0.13)
        z -= 12 * gauss(u, v, 0.36, -0.14, 0.23, 0.13)
        z += 6 * gauss(u, v, -0.47, 0.11, 0.28, 0.20)
        z += 6 * gauss(u, v, 0.47, 0.11, 0.28, 0.20)
        z += 4 * gauss(u, v, 0, 0.53, 0.37, 0.12)
        z += 5 * gauss(u, v, 0, 0.78, 0.39, 0.14)
        return {x: u * radius(v) * 91, y: v * 125, z: z + (offset || 0)}
    }
    function project(p, yaw, pitch) {
        var x = p.x * Math.cos(yaw) + p.z * Math.sin(yaw)
        var z = p.z * Math.cos(yaw) - p.x * Math.sin(yaw)
        var y = p.y * Math.cos(pitch) - z * Math.sin(pitch)
        return {x: 180 + x, y: 176 + y, z: z}
    }
    function point(u, v, yaw, pitch, offset) {
        return project(surface(u, v, offset), yaw, pitch)
    }
    function makeMesh() {
        var points = [], faces = [], columns = 23, rows = 29
        for (var row = 0; row < rows; row++) {
            var v = -1.01 + row * 2.0 / (rows - 1)
            for (var col = 0; col < columns; col++) {
                var u = -0.995 + col * 1.99 / (columns - 1)
                points.push(surface(u, v, 0))
            }
        }
        for (var r = 0; r < rows - 1; r++) {
            for (var c = 0; c < columns - 1; c++) {
                var a = r * columns + c, b = a + 1, d = a + columns, e = d + 1
                faces.push([a, b, d]); faces.push([b, e, d])
            }
        }
        // Surface lighting is static. Cache it once instead of recomputing
        // more than a thousand triangle normals on every animation frame.
        var shades = []
        for (var f = 0; f < faces.length; f++) {
            var ids = faces[f], a = points[ids[0]], b = points[ids[1]], d = points[ids[2]]
            var ux = b.x-a.x, uy = b.y-a.y, uz = b.z-a.z
            var vx = d.x-a.x, vy = d.y-a.y, vz = d.z-a.z
            var nx = uy*vz-uz*vy, ny = uz*vx-ux*vz, nz = ux*vy-uy*vx
            var length = Math.sqrt(nx*nx+ny*ny+nz*nz) || 1
            var light = Math.max(0, (-nx*.55-ny*.35+nz*.76)/length)
            var luminance = .18+light*.82
            shades.push(Qt.rgba(.055+luminance*.13, .12+luminance*.23,
                .105+luminance*.19, .98))
        }
        return {points: points, faces: faces, shades: shades, columns: columns, rows: rows}
    }
}
