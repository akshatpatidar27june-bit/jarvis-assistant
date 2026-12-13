import QtQuick
import QtQuick.Layouts
import "../components"

// Newest unread mail from Gmail and the other email account. Click to read.
DashCard {
    title: dashboardModel.mailConnected ? "Mail · " + dashboardModel.mailUnread + " unread" : "Mail"
    iconName: "mail"
    Repeater {
        model: dashboardModel.mailLatest
        Item {
            id: row
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: line.implicitHeight + 6
            Rectangle {
                anchors.fill: parent
                anchors.margins: -3
                radius: 6
                color: hover.containsMouse ? Theme.surfaceHover : "transparent"
            }
            RowLayout {
                id: line
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Rectangle {
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: 5
                    implicitWidth: 6; implicitHeight: 6; radius: 3
                    color: row.modelData.new ? Theme.accent : row.modelData.important ? Theme.confirm : "transparent"
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        visible: dashboardModel.mailAccounts.length > 1
                        text: row.modelData.account === "gmail" ? "Gmail" : row.modelData.address
                        color: Theme.accent
                        font.pixelSize: Theme.fontCaption
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                    Text {
                        text: row.modelData.from
                        color: Theme.text
                        font.pixelSize: Theme.fontSmall
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                    Text {
                        text: row.modelData.subject
                        color: Theme.textMuted
                        font.pixelSize: Theme.fontSmall
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                    }
                }
            }
            MouseArea {
                id: hover
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: core.showMail(row.modelData.account, row.modelData.id, row.modelData.address || "")
            }
        }
    }
    Text {
        visible: !dashboardModel.mailConnected || dashboardModel.mailLatest.length === 0
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        color: Theme.textMuted
        font.pixelSize: Theme.fontSmall
        text: dashboardModel.mailConnected
            ? "Inbox zero — no unread mail."
            : "Connect Gmail or another email account (Connections) to see your latest mail here."
    }
}
