import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Item {
    id: page
    Component.onCompleted: if (diagnosticsModel.results.length === 0) core.runDiagnostics()

    function tone(s) {
        return s === "ok" ? Theme.success : s === "warn" ? Theme.confirm : s === "fail" ? Theme.danger : Theme.textFaint
    }
    function glyph(s) { return s === "ok" ? "check" : s === "skipped" ? "dot" : s === "warn" ? "alert" : "close" }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text { text: "Diagnostics"; color: Theme.text; font.pixelSize: Theme.fontDisplay; font.weight: Font.DemiBold }
                Text {
                    text: diagnosticsModel.running ? "Running checks…"
                        : diagnosticsModel.generatedAt !== "" ? "Last run at " + diagnosticsModel.generatedAt : ""
                    color: Theme.textMuted; font.pixelSize: Theme.fontBody
                }
            }
            Item { Layout.fillWidth: true }
            AppButton { text: "Run again"; iconName: "refresh"; enabled: !diagnosticsModel.running; onClicked: core.runDiagnostics() }
            AppButton {
                text: "Report a problem"; iconName: "send"
                enabled: diagnosticsModel.reportText !== ""
                onClicked: core.reportProblem(diagnosticsModel.reportText)
            }
            AppButton {
                text: "Copy report"; iconName: "copy"; kind: "primary"
                enabled: diagnosticsModel.reportText !== ""
                onClicked: core.copyText(diagnosticsModel.reportText)
            }
        }
        GlassPanel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                anchors.fill: parent
                anchors.margins: 8
                clip: true
                model: diagnosticsModel.results
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: row.implicitHeight + 20
                    color: index % 2 ? "transparent" : Qt.rgba(1, 1, 1, 0.015)
                    radius: 8
                    RowLayout {
                        id: row
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        spacing: 14
                        Icon { name: page.glyph(modelData.status); color: page.tone(modelData.status); implicitWidth: 18; implicitHeight: 18 }
                        Text { text: modelData.label; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.Medium; Layout.preferredWidth: 170 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: modelData.detail; color: Theme.textMuted; font.pixelSize: Theme.fontBody; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text {
                                visible: modelData.fix !== "" && (modelData.status === "warn" || modelData.status === "fail")
                                text: "→ " + modelData.fix
                                color: page.tone(modelData.status); font.pixelSize: Theme.fontSmall
                                wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                        }
                        Text { text: modelData.duration_ms + " ms"; color: Theme.textFaint; font.pixelSize: Theme.fontCaption; font.family: Theme.mono }
                    }
                }
            }
        }
        Text {
            text: "Reports never include API keys, tokens, email addresses or phone numbers."
            color: Theme.textFaint; font.pixelSize: Theme.fontSmall
        }
    }
}
