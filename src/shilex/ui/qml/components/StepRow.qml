import QtQuick
import QtQuick.Layouts

// One step in the execution timeline: ✓ done, spinner running, amber waiting…
RowLayout {
    id: row
    property string label: ""
    property string stepState: "pending"
    property string detail: ""
    spacing: 10

    readonly property color tone: stepState === "done" ? Theme.success
                                : stepState === "running" ? Theme.executing
                                : stepState === "waiting" ? Theme.confirm
                                : stepState === "failed" ? Theme.danger : Theme.textFaint

    Item {
        implicitWidth: 20; implicitHeight: 20
        Layout.alignment: Qt.AlignTop
        Icon {
            anchors.fill: parent
            visible: row.stepState === "done" || row.stepState === "failed"
            name: row.stepState === "done" ? "check" : "close"
            color: row.tone
            stroke: 2.2
        }
        Rectangle {   // running: spinning arc
            visible: row.stepState === "running"
            anchors.centerIn: parent
            implicitWidth: 14; implicitHeight: 14; radius: 7
            color: "transparent"
            border.width: 2
            border.color: Theme.withAlpha(row.tone, 0.25)
            Rectangle {
                implicitWidth: 4; implicitHeight: 4; radius: 2; color: row.tone
                x: 5; y: -1
            }
            RotationAnimation on rotation {
                running: row.stepState === "running" && !Theme.reduceMotion
                from: 0; to: 360; duration: 900; loops: Animation.Infinite
            }
        }
        Rectangle {   // waiting / pending / skipped
            visible: row.stepState === "waiting" || row.stepState === "pending" || row.stepState === "skipped"
            anchors.centerIn: parent
            implicitWidth: 10; implicitHeight: 10; radius: 5
            color: row.stepState === "waiting" ? row.tone : "transparent"
            border.width: row.stepState === "waiting" ? 0 : 1.5
            border.color: row.tone
            SequentialAnimation on opacity {
                running: row.stepState === "waiting" && !Theme.reduceMotion
                loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 600 }
                NumberAnimation { to: 1; duration: 600 }
            }
        }
    }
    ColumnLayout {
        spacing: 1
        Layout.fillWidth: true
        Text {
            text: row.label
            color: row.stepState === "pending" || row.stepState === "skipped" ? Theme.textMuted : Theme.text
            font.pixelSize: Theme.fontBody
            font.strikeout: row.stepState === "skipped"
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        Text {
            visible: row.detail !== ""
            text: row.detail
            color: Theme.textMuted
            font.pixelSize: Theme.fontSmall
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
    }
}
