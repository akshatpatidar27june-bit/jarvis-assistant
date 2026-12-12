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
        anchors.margins: width < 780 ? 18 : 26
        spacing: 16
        PageHeader {
            Layout.fillWidth: true
            section: "05 / System observatory"
            title: "Diagnostics"
            iconName: "pulse"
            metaText: diagnosticsModel.running ? "CHECKS IN PROGRESS" : diagnosticsModel.results.length + " CHECKS"
            description: "A clear view of your assistant's connections, devices and permissions."
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Text {
                Layout.fillWidth: true
                text: diagnosticsModel.running ? "Running checks…"
                    : diagnosticsModel.generatedAt !== "" ? "Last run · " + diagnosticsModel.generatedAt : "Ready for a system check"
                color: Theme.textMuted; font.pixelSize: Theme.fontSmall
                wrapMode: Text.WordWrap
            }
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
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            StatusChip {
                text: diagnosticsModel.results.filter(r => r.status === "ok").length + " PASSED"
                tone: Theme.success
            }
            StatusChip {
                text: diagnosticsModel.results.filter(r => r.status === "warn").length + " WARNINGS"
                tone: Theme.confirm
            }
            StatusChip {
                text: diagnosticsModel.results.filter(r => r.status === "fail").length + " FAILED"
                tone: diagnosticsModel.results.some(r => r.status === "fail") ? Theme.danger : Theme.textFaint
            }
            StatusChip {
                visible: diagnosticsModel.results.some(r => r.status === "skipped")
                text: diagnosticsModel.results.filter(r => r.status === "skipped").length + " SKIPPED"
                tone: Theme.textFaint
            }
            Item { Layout.fillWidth: true }
        }
        GlassPanel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                id: checks
                anchors.fill: parent
                anchors.margins: 8
                clip: true
                model: diagnosticsModel.results
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: row.implicitHeight + 28
                    color: index % 2 ? "transparent" : Theme.surface
                    radius: Theme.radiusSmall
                    RowLayout {
                        id: row
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        spacing: 14
                        Rectangle {
                            implicitWidth: 30; implicitHeight: 30; radius: 9
                            color: Theme.withAlpha(page.tone(modelData.status), 0.08)
                            Icon { anchors.centerIn: parent; name: page.glyph(modelData.status); color: page.tone(modelData.status); width: 17; height: 17 }
                        }
                        Text { text: modelData.label; color: Theme.text; font.pixelSize: Theme.fontBody; font.weight: Font.Medium; Layout.preferredWidth: page.width < 900 ? 125 : 170; wrapMode: Text.WordWrap }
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
                EmptyState {
                    anchors.fill: parent
                    visible: checks.count === 0
                    iconName: "pulse"
                    title: diagnosticsModel.running ? "Checking your systems" : "Ready when you are"
                    description: diagnosticsModel.running ? "Results appear here as each check completes." : "Run a check to see the current state of your assistant."
                }
            }
        }
        Text {
            text: "Reports never include API keys, tokens, email addresses or phone numbers."
            color: Theme.textFaint; font.pixelSize: Theme.fontSmall
        }
    }
}
