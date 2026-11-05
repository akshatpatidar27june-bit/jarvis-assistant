import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import QtQuick.Window
import "components"
import "pages"

ApplicationWindow {
    id: root
    // Fit the screen: Windows laptops with 125-150% scaling have far less room than a Mac,
    // and a taller window would hide the command bar (mic button, text box) below the screen.
    readonly property int roomW: Screen.desktopAvailableWidth > 0 ? Screen.desktopAvailableWidth - 40 : 1380
    readonly property int roomH: Screen.desktopAvailableHeight > 0 ? Screen.desktopAvailableHeight - 60 : 880
    width: Math.min(1380, roomW)
    height: Math.min(880, roomH)
    minimumWidth: Math.min(1040, roomW)
    minimumHeight: Math.min(680, roomH)
    visible: true
    Component.onCompleted: {
        x = Screen.virtualX + Math.max(0, (Screen.desktopAvailableWidth - width) / 2)
        y = Screen.virtualY + Math.max(0, (Screen.desktopAvailableHeight - height) / 2)
    }
    title: statusModel.appName
    color: Theme.bg
    property int currentPage: 0

    // The assistant can show its own pages ("Connections kholo").
    Connections {
        target: core
        function onNavigate(page, section) {
            root.currentPage = page
            if (section !== "") settingsPage.openSection(section)
            root.show(); root.raise(); root.requestActivate()
        }
    }

    // With a menu-bar icon, closing the window keeps the assistant running.
    onClosing: (close) => {
        const general = settingsModel.values.general || {}
        if (menuBar && general.keep_in_menu_bar === true) {
            close.accepted = false
            root.hide()
            menuBar.windowHidden()
        }
    }

    Binding {
        target: Theme
        property: "reduceMotion"
        value: !!(settingsModel.values.appearance && settingsModel.values.appearance.reduce_motion)
    }

    palette.window: Theme.bg
    palette.windowText: Theme.text
    palette.base: Theme.bgRaised
    palette.text: Theme.text
    palette.button: Theme.surface
    palette.buttonText: Theme.text
    palette.highlight: Theme.accent
    palette.highlightedText: "#06231F"
    palette.toolTipBase: Theme.bgRaised
    palette.toolTipText: Theme.text
    palette.placeholderText: Theme.textFaint

    // Ambient background: faint glow tinted by the assistant state.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#0A0E16" }
            GradientStop { position: 1.0; color: Theme.bg }
        }
    }
    Shape {
        id: ambient
        x: 64 + 150 - 450; y: 44 + 180 - 450
        width: 900; height: 900
        property color tone: Theme.stateColor(statusModel.assistantState)
        Behavior on tone { ColorAnimation { duration: Theme.slow } }
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: 450; centerY: 450; centerRadius: 450
                focalX: 450; focalY: 450
                GradientStop { position: 0.0; color: Theme.withAlpha(ambient.tone, 0.10) }
                GradientStop { position: 0.45; color: Theme.withAlpha(ambient.tone, 0.03) }
                GradientStop { position: 1.0; color: Theme.withAlpha(ambient.tone, 0.0) }
            }
            PathRectangle { x: 0; y: 0; width: 900; height: 900 }
        }
    }

    Shortcut { sequences: ["Esc"]; onActivated: core.interrupt() }
    // Window-only fallback; the system-wide shortcut (global_hotkey.py) takes over when available.
    Shortcut { sequence: "Ctrl+Shift+Space"; context: Qt.ApplicationShortcut; enabled: !globalHotkey; onActivated: core.toggleListening() }
    Shortcut { sequence: "Ctrl+K"; onActivated: { root.currentPage = 0; commandBar.focusInput() } }
    Shortcut { sequence: "Ctrl+1"; onActivated: root.currentPage = 0 }
    Shortcut { sequence: "Ctrl+2"; onActivated: root.currentPage = 1 }
    Shortcut { sequence: "Ctrl+3"; onActivated: root.currentPage = 2 }
    Shortcut { sequence: "Ctrl+4"; onActivated: root.currentPage = 3 }
    Shortcut { sequence: "Ctrl+5"; onActivated: root.currentPage = 4 }
    Shortcut { sequence: "Ctrl+,"; onActivated: root.currentPage = 5 }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        StatusBar { Layout.fillWidth: true }
        ConnectionBanner { Layout.fillWidth: true }
        LiveScreenBanner { Layout.fillWidth: true }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            NavRail {
                Layout.fillHeight: true
                currentIndex: root.currentPage
                onSelected: (i) => root.currentPage = i
            }
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: root.currentPage
                MissionControl {
                    onManageConnections: root.currentPage = 3
                    onSetupRequested: apiKeyDialog.open()
                }
                MemoryPage {}
                ContactsPage {}
                ConnectionsPage {
                    onConnectRequested: (id) => {
                        if (id === "gemini") apiKeyDialog.open()
                        else if (id === "brave_search") braveDialog.open()
                        else if (id === "anthropic") claudeDialog.open()
                        else if (id === "openai") openaiDialog.open()
                        else if (id === "mail") mailDialog.open()
                        else if (id === "google" || id === "gmail" || id === "google_calendar") googleDialog.open()
                        else if (id === "whatsapp") core.connectorConnect("whatsapp", "")
                    }
                }
                Loader { active: root.currentPage === 4; sourceComponent: DiagnosticsPage {} }
                SettingsPage { id: settingsPage; onOpenConnections: root.currentPage = 3 }
            }
        }

        ConfirmationDrawer {
            Layout.fillWidth: true
            Layout.leftMargin: 18
            Layout.rightMargin: 18
            Layout.bottomMargin: open ? 12 : 0
        }

        CommandBar {
            id: commandBar
            objectName: "commandBar"
            Layout.fillWidth: true
            onQuickActionsRequested: (anchor) => {
                quickMenu.parent = anchor
                quickMenu.y = -quickMenu.implicitHeight - 8
                quickMenu.open()
            }
        }
    }

    Menu {
        id: quickMenu
        width: 240
        background: GlassPanel { color: Theme.bgRaised; emphasized: true; implicitWidth: 240 }
        Repeater {
            model: settingsModel.quickActions
            MenuItem {
                required property var modelData
                text: modelData.label
                onTriggered: core.runQuickAction(modelData.id)
                contentItem: Text { text: modelData.label; color: Theme.text; font.pixelSize: Theme.fontBody; leftPadding: 8 }
                background: Rectangle { radius: 6; color: parent.highlighted ? Theme.surfaceStrong : "transparent" }
            }
        }
    }

    Toast {
        anchors.top: parent.top
        anchors.topMargin: 56
        anchors.right: parent.right
        anchors.rightMargin: 18
        z: 100
    }

    ApiKeyDialog { id: apiKeyDialog }
    ApiKeyDialog {
        id: braveDialog
        connectorId: "brave_search"
        linkText: "Open Brave Search API"
        linkUrl: "https://api-dashboard.search.brave.com/"
        heading: "Connect Brave Search"
        help: "Free web search for " + statusModel.assistantName + ". Create a free account at api-dashboard.search.brave.com, "
              + "make an API key (Free plan) and paste it here. It is stored in your system keychain."
    }
    ApiKeyDialog {
        id: claudeDialog
        connectorId: "anthropic"
        heading: "Connect Claude (optional)"
        help: "For research and second opinions; " + statusModel.assistantName + " still talks through Gemini.\n"
              + "1. Open the Anthropic Console and sign in.\n2. API keys → Create key, then copy it.\n"
              + "3. Paste it below (kept in your keychain). Anthropic bills usage to your account; only "
              + "the questions " + statusModel.assistantName + " asks are sent."
        linkText: "Open Anthropic Console"
        linkUrl: "https://console.anthropic.com/settings/keys"
    }
    ApiKeyDialog {
        id: openaiDialog
        connectorId: "openai"
        heading: "Connect OpenAI (optional)"
        help: "For research and second opinions; " + statusModel.assistantName + " still talks through Gemini.\n"
              + "1. Open the OpenAI platform and sign in.\n2. API keys → Create new secret key, then copy it.\n"
              + "3. Paste it below (kept in your keychain). OpenAI bills usage to your account (a ChatGPT "
              + "subscription doesn't include API use); only the questions " + statusModel.assistantName + " asks are sent."
        linkText: "Open OpenAI API keys"
        linkUrl: "https://platform.openai.com/api-keys"
    }
    ScreenIndicator {}
    VolumeIndicator {}
    ConfirmationPopup {
        // Float over other apps only when the main window isn't in front.
        mainWindowInFront: root.active && root.visibility !== Window.Minimized
    }
    GoogleConnectDialog { id: googleDialog }
    MailConnectDialog { id: mailDialog }
    MailDialog {}
    LicenseDialog { id: licenseDialog }
    UpdateReadyCard {}
    SetupDialog {
        visible: setupModel.needed && !licenseDialog.needed
        onConnectGemini: apiKeyDialog.open()
        onConnectGoogle: googleDialog.open()
    }
    function openGoogleDialog() { googleDialog.open() }
    function openApiKeyDialog() { apiKeyDialog.open() }
    function closeGoogleDialog() { googleDialog.close() }
}
