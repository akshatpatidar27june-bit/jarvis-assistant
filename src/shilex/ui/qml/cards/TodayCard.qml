import QtQuick
import QtQuick.Layouts
import "../components"

DashCard {
    title: "Today"
    iconName: "calendar"
    Text {
        id: dateLine
        text: Qt.formatDate(new Date(), "dddd, d MMMM")
        color: Theme.text
        font.pixelSize: Theme.fontTitle
        font.weight: Font.DemiBold
        Timer { interval: 60000; running: true; repeat: true
                onTriggered: dateLine.text = Qt.formatDate(new Date(), "dddd, d MMMM") }
    }
    Repeater {
        model: dashboardModel.upcoming
        ColumnLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 1
            Text {
                text: modelData.title
                color: Theme.text
                font.pixelSize: Theme.fontSmall
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
                textFormat: Text.PlainText
            }
            Text {
                text: modelData.when
                color: Theme.accent
                font.pixelSize: Theme.fontSmall
                Layout.fillWidth: true
            }
        }
    }
    Repeater {
        model: dashboardModel.todayTasks
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                implicitWidth: 10; implicitHeight: 10; radius: 3
                color: "transparent"
                border.width: 1.5
                border.color: modelData.overdue ? Theme.danger : Theme.textMuted
            }
            Text {
                text: modelData.title
                color: modelData.overdue ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontSmall
                elide: Text.ElideRight
                Layout.fillWidth: true
                textFormat: Text.PlainText
            }
        }
    }
    Text {
        visible: dashboardModel.inboxCount > 0
        text: dashboardModel.inboxCount + " task(s) without a date in Inbox"
        color: Theme.textFaint
        font.pixelSize: Theme.fontCaption
    }
    Text {
        visible: dashboardModel.upcoming.length === 0 && dashboardModel.todayTasks.length === 0
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        color: Theme.textMuted
        font.pixelSize: Theme.fontSmall
        text: dashboardModel.calendarConnected
            ? "Nothing scheduled and no tasks due. Try “thumbnail update karna yaad rakhna”."
            : statusModel.googleSignIn
                ? "No tasks due. Connect your Google account to see your schedule here too."
                : "No tasks due. Ask me about your calendar to see your schedule here too."
    }
}
