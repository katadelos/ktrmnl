import QtQuick 2.15

FocusScope {
    id: root
    objectName: "appView"
    focus: true

    property var controller
    property var frame
    property var contentModel
    property var wifiBackend
    property var inputBackend
    property var translator
    property color paperColor: "#ffffff"
    property color inkColor: "#000000"
    property real textScale: 1.0
    property real rowHeightScale: 1.0
    property real keyboardHeightRatio: 0.43
    property bool initialMenuOpen: false
    property string initialMenuPage: "root"

    enum Overlay { NoOverlay, ClearConfig }
    enum Lifecycle { Constructing, Ready }
    property string destination: "dashboard"
    property int overlay: AppView.NoOverlay
    property int lifecycle: AppView.Constructing
    property string setupUrl: ""
    property string editorReturnPage: "root"
    readonly property string menuPage: destination === "editor" ? editorReturnPage
        : destination === "dashboard" ? "root" : destination
    property int menuIndex: 0
    property int languageIndex: 0
    property int appOverlayChoice: 0
    readonly property var pages: ({
        "dashboard": contentView, "language": languageSelection, "setup-language": languageSelection,
        "setup-welcome": welcomePage, "setup-guide": modeGuide, "setup-service": serviceChoice,
        "editor": keyboardLayer, "setup-device-id": keyboardLayer, "setup-url": keyboardLayer,
        "setup-token": keyboardLayer, "trmnl-id": identifierPage, "wifi-mac": identifierPage,
        "wifi": wifiPage, "wifi-password": keyboardLayer, "wifi-connect": wifiPage, "status": statusPage
    })
    readonly property Item activePage: pages[destination] || settingsMenu
    readonly property bool onboardingActive: destination.startsWith("setup-")
    readonly property bool settingEditing: activePage === keyboardLayer
    readonly property bool setupEditing: settingEditing && onboardingActive
    readonly property bool languageSelectionActive: activePage === languageSelection
    readonly property bool welcomeActive: activePage === welcomePage
    readonly property bool menuOpen: activePage === settingsMenu || settingEditing
        || activePage === statusPage || activePage === wifiPage || destination === "language"
    readonly property string appOverlay: overlay === AppView.ClearConfig ? "clear-config" : ""
    readonly property bool lowBatteryWarningActive: Boolean(
        controller && controller.lowBatteryWarningActive
    )
    readonly property bool uiModalActive: uiPolicy(destination, overlay) === "modal"
    readonly property bool entryKeyboardVisible: settingEditing && keyboardLayer.keyboardVisible
    readonly property int displayRotation: controller.rotation
    readonly property int menuRowHeight: theme.rowHeight
    readonly property string activeLanguage: translator ? String(translator.language) : "en"

    function uiPolicy(nextScreen, nextOverlay) {
        if (nextOverlay !== AppView.NoOverlay || nextScreen.startsWith("setup-")
                || nextScreen === "language" || pages[nextScreen] === identifierPage)
            return "modal"
        return nextScreen === "dashboard" ? "content" : "menu"
    }

    function syncUiState() {
        if (!controller || lifecycle !== AppView.Ready) return
        // Read the state directly: derived bindings can update after this handler.
        controller.setUiState(uiPolicy(destination, overlay))
        Qt.callLater(controller.requestFullRefresh)
    }
    onDestinationChanged: syncUiState()
    onOverlayChanged: syncUiState()

    function showScreen(next) {
        overlay = AppView.NoOverlay
        destination = next
        forceActiveFocus()
    }

    Theme {
        id: theme
        viewportWidth: root.width
        viewportHeight: root.height
        textScale: root.textScale
        rowHeightScale: root.rowHeightScale
        keyboardHeightRatio: root.keyboardHeightRatio
        language: root.translator.language
        touchAvailable: root.controller.touchAvailable
        paper: root.paperColor
        ink: root.inkColor
    }

    function translatedText(key, fallback) {
        var language = activeLanguage
        return translator.text(String(key), String(fallback || ""))
    }

    function translatedFormat(key, values) {
        var language = activeLanguage
        return translator.format(String(key), values)
    }

    function titleForPage(page) {
        if (page === "start") return translatedText("page.select_mode")
        if (page === "root") return "ktrmnl"
        if (page === "content") return translatedText("page.content")
        if (page === "display") return translatedText("page.display")
        if (page === "wifi-settings") return translatedText("page.network")
        if (page === "system") return translatedText("page.system")
        return "ktrmnl"
    }

    function modeLabel(mode) {
        if (mode === "trmnl") return translatedText("mode.trmnl")
        if (mode === "interrupt") return translatedText("mode.interrupt")
        if (mode === "local_images") return translatedText("mode.local_images")
        if (mode === "http_push") return translatedText("mode.http_push")
        return mode
    }

    function syncLanguageIndex() {
        for (var index = 0; index < translator.languages.length; index++) {
            if (String(translator.languages[index].code) === String(translator.language)) {
                languageIndex = index
                return
            }
        }
        languageIndex = 0
    }

    function openLanguageMenu() {
        syncLanguageIndex()
        openMenu("language")
    }

    function chooseLanguage(language) {
        var choosingForOnboarding = onboardingActive
        if (!translator.setLanguage(String(language), !choosingForOnboarding)) return
        syncLanguageIndex()
        if (choosingForOnboarding) {
            showScreen("setup-welcome")
        } else {
            backFromMenu()
        }
    }

    function showFirstRunPreview() {
        syncLanguageIndex()
        showScreen("setup-language")
    }

    function finishFirstRunPreview() { showScreen("dashboard") }

    function beginFirstRunSetup() { showScreen("setup-guide") }

    function openServiceChoice() {
        controller.clearSettingError()
        showScreen("setup-service")
    }

    function startServiceSetup(index) {
        if (index === 2) {
            if (controller.finishFirstTimeSetup()) openMenu("content")
            return
        }
        setupUrl = controller.hostedTrmnl ? "" : controller.baseUrl
        openSetupField(index === 0 ? "setup-device-id" : "setup-url")
    }

    function openSetupField(next) {
        controller.clearSettingError()
        var urlField = next === "setup-url"
        var tokenField = next === "setup-token"
        var titleKey = urlField ? "setting.server_url" : tokenField ? "setting.api_token" : "setting.device_id"
        var definition = {
            editorTitle: (next === "setup-device-id" ? "TRMNL.com" : "BYOS") + " · " + translatedText(titleKey),
            kind: "text", secret: tokenField, deviceIdInput: next === "setup-device-id",
            value: urlField ? setupUrl : next === "setup-device-id" && controller.hostedTrmnl ? controller.friendlyId : ""
        }
        showScreen(next)
        keyboardLayer.begin(definition)
    }

    function showClearConfigConfirmation() {
        appOverlayChoice = 0
        overlay = AppView.ClearConfig
    }

    function showTrmnlId() {
        if (!controller || String(controller.friendlyId || "").length === 0)
            return
        showScreen("trmnl-id")
    }

    function resolveAppOverlay(index) {
        if (index === 0) overlay = AppView.NoOverlay
        else if (controller.clearConfig()) showFirstRunPreview()
    }

    function handleAppOverlayAction(action) {
        if (appOverlay.length === 0) return false
        if (action === "left" || action === "up") appOverlayChoice = 0
        else if (action === "right" || action === "down") appOverlayChoice = 1
        else if (action === "select") resolveAppOverlay(appOverlayChoice)
        else if (action === "back" || action === "menu") resolveAppOverlay(0)
        return true
    }

    function appOverlayTitle() {
        return translatedText("config.clear_confirm_title")
    }

    function appOverlayMessage() {
        return translatedText("config.clear_confirm_message")
    }

    function appOverlayConfirmLabel() {
        return translatedText("action.reset")
    }

    function openMenu(page) {
        menuIndex = 0
        showScreen(page)
        if (activePage === settingsMenu) controller.openMenuPage(page)
        if (page === "wifi") wifiBackend.scan()
        if (page === "wifi-password") {
            keyboardLayer.begin({
                editorTitle: translatedText("wifi.password"), secret: true, maximumLength: 64,
                subtitle: wifiBackend.selectedSsid ? wifiBackend.selectedSsid + "  ·  " + wifiBackend.selectedSecurity
                                                   : translatedText("wifi.current_network"),
                placeholderKey: "keyboard.enter_password", submitKey: "action.connect"
            })
        }
    }

    readonly property var menuParents: ({
        "language": "system", "status": "wifi-settings", "wifi": "wifi-settings",
        "wifi-password": "wifi", "wifi-connect": "wifi"
    })

    function backFromMenu() {
        if (activePage === identifierPage) openMenu("system")
        else if (menuPage === "root") closeMenu()
        else if (menuPage === "start") controller.requestExit()
        else openMenu(menuParents[menuPage] || "root")
    }

    function closeMenu() { showScreen("dashboard") }
    function closeEditor() {
        if (destination === "wifi-password") backFromMenu()
        else if (destination === "setup-token") openSetupField("setup-url")
        else if (setupEditing) openServiceChoice()
        else showScreen(editorReturnPage)
    }

    function chooseMode(mode) {
        controller.setMode(mode)
        closeMenu()
    }

    function openSetting(itemId) {
        for (var row = 0; row < controller.menuItems.length; row++) {
            if (String(controller.menuItems[row].id) === String(itemId)) {
                menuIndex = row
                break
            }
        }
        var definition = controller.settingDefinition(itemId)
        if (!definition || !definition.kind) return
        if (definition.kind === "toggle") {
            controller.toggleSetting(itemId)
            return
        }
        if (definition.kind === "choice") {
            cycleChoice(itemId, 1)
        } else {
            editorReturnPage = destination
            showScreen("editor")
            keyboardLayer.begin(definition)
        }
    }

    function applyChoice(itemId, value) {
        controller.applySetting(String(itemId), value)
    }

    function saveSetting(value) {
        if (destination === "setup-url") {
            var url = controller.setupByosUrl(value)
            if (url.length) {
                setupUrl = url
                openSetupField("setup-token")
            }
            return
        }
        if (setupEditing) {
            var service = destination === "setup-device-id" ? "hosted" : "byos"
            if (controller.finishServiceSetup(service, setupUrl, value)) closeMenu()
            return
        }
        var wasConfigured = controller.trmnlConfigured
        if (!controller.applySetting(String(keyboardLayer.definition.itemId), value)) return
        if (keyboardLayer.definition.itemId === "setting-device-id" || (!wasConfigured && controller.trmnlConfigured)) closeMenu()
        else closeEditor()
    }

    function cycleChoice(itemId, direction) {
        var definition = controller.settingDefinition(itemId)
        if (!definition || !definition.choices || definition.choices.length === 0) return
        var selected = 0
        for (var index = 0; index < definition.choices.length; index++) {
            if (definition.choices[index].selected) {
                selected = index
                break
            }
        }
        var next = (selected + direction + definition.choices.length) % definition.choices.length
        applyChoice(itemId, definition.choices[next].value)
    }

    function selectWifiIndex(index) {
        var networkCount = wifiBackend.networks.length
        if (index < networkCount) {
            var network = wifiBackend.networks[index]
            wifiBackend.selectNetwork(network.ssid)
            if (wifiBackend.requiresPassword) {
                openMenu("wifi-password")
            } else if (wifiBackend.connectNetwork(network.ssid, "")) {
                openMenu("wifi-connect")
            }
        } else if (index === networkCount) {
            wifiBackend.scan()
        } else {
            backFromMenu()
        }
    }

    function submitPassword(password) {
        if (!wifiBackend.selectedSsid || !password.length) return
        if (wifiBackend.connectNetwork(wifiBackend.selectedSsid, password))
            openMenu("wifi-connect")
    }

    function activate(itemId) {
        if (itemId === "mode-trmnl") chooseMode("trmnl")
        else if (itemId === "mode-interrupt") chooseMode("interrupt")
        else if (itemId === "mode-local") chooseMode("local_images")
        else if (itemId === "mode-push") chooseMode("http_push")
        else if (itemId === "change-mode") openMenu("start")
        else if (itemId === "content-settings") openMenu("content")
        else if (itemId === "display-settings") openMenu("display")
        else if (itemId === "wifi-settings") openMenu("wifi-settings")
        else if (itemId === "system-settings") openMenu("system")
        else if (itemId === "refresh") {
            closeMenu()
            controller.refresh()
        } else if (itemId === "identify") {
            controller.identify()
            closeMenu()
        } else if (itemId === "status") {
            controller.refreshDeviceStatus()
            openMenu("status")
        } else if (itemId === "wifi-setup") openMenu("wifi")
        else if (itemId === "language") openLanguageMenu()
        else if (itemId === "show-trmnl-id") showTrmnlId()
        else if (itemId === "show-wifi-mac") showScreen("wifi-mac")
        else if (itemId === "clear-config") showClearConfigConfirmation()
        else if (itemId === "exit") controller.requestExit()
        else if (itemId.indexOf("setting-") === 0) openSetting(itemId)
        else if (itemId === "back") backFromMenu()
    }

    // Raw reader buttons are described in physical axes. Qt keyboard events
    // already describe the logical viewport and therefore bypass this mapping.
    function orientedAction(action) {
        var rotation = ((-displayRotation % 360) + 360) % 360
        if (action !== "up" && action !== "down" && action !== "left" && action !== "right") return action
        if (rotation === 90) {
            if (action === "up") return "right"
            if (action === "right") return "down"
            if (action === "down") return "left"
            return "up"
        }
        if (rotation === 180) {
            if (action === "up") return "down"
            if (action === "right") return "left"
            if (action === "down") return "up"
            return "right"
        }
        if (rotation === 270) {
            if (action === "up") return "left"
            if (action === "right") return "up"
            if (action === "down") return "right"
            return "down"
        }
        return action
    }

    function handleAction(action) {
        if (!controller.handleInput(action))
            navigate(action)
    }

    function navigate(action) {
        if (["up", "down", "left", "right", "select", "menu", "back", "home", "keyboard"].includes(action))
            theme.inputMode = Theme.Navigation
        if (overlay !== AppView.NoOverlay) handleAppOverlayAction(action)
        else activePage.handleAction(action)
    }

    Component.onCompleted: {
        syncLanguageIndex()
        if (controller.firstRun) showFirstRunPreview()
        else if (initialMenuOpen) openMenu(initialMenuPage)
        lifecycle = AppView.Ready
        syncUiState()
        forceActiveFocus()
    }

    readonly property var keyActions: ({
        [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Left]: "left", [Qt.Key_Right]: "right",
        [Qt.Key_Return]: "select", [Qt.Key_Enter]: "select", [Qt.Key_Space]: "select",
        [Qt.Key_Escape]: "back", [Qt.Key_Backspace]: "back",
        [Qt.Key_M]: "menu", [Qt.Key_R]: "next", [Qt.Key_Home]: "home"
    })
    readonly property var textEditor: settingEditing ? keyboardLayer : null

    Keys.onPressed: function(event) {
        if (controller.handleInput("key")) {
            event.accepted = true
            return
        }
        if (textEditor && event.key === Qt.Key_Backspace)
            textEditor.deletePreviousCharacter()
        else if (textEditor && event.key === Qt.Key_Space)
            textEditor.insertText(" ")
        else if (textEditor && event.text.length && event.text.charCodeAt(0) >= 32
                 && !(event.modifiers & (Qt.ControlModifier | Qt.MetaModifier)))
            textEditor.insertText(event.text)
        else if (keyActions[event.key])
            navigate(keyActions[event.key])
        else return
        event.accepted = true
    }

    Connections {
        target: root.inputBackend
        function onActionReceived(action) { root.navigate(root.orientedAction(action)) }
        function onTextReceived(text) {
            if (root.textEditor) root.textEditor.insertText(text)
        }
    }

    Connections {
        target: root.controller
        function onBatteryAlertChanged() {
            if (root.lifecycle === AppView.Ready)
                Qt.callLater(root.controller.requestFullRefresh)
        }
        function onConfigStateChanged() {
            if (root.controller.firstRun && !root.onboardingActive) root.showFirstRunPreview()
            else if (root.destination === "trmnl-id" && !root.controller.friendlyId.length)
                root.openMenu("system")
        }
    }

    LanguageSelection {
        id: languageSelection
        anchors.fill: parent
        visible: root.activePage === languageSelection
        z: 45
        theme: theme
        translator: root.translator
        onboarding: root.onboardingActive
        selectedIndex: root.languageIndex
        onSelectionRequested: function(index) { root.languageIndex = index }
        onLanguageRequested: function(language) { root.chooseLanguage(language) }
        onBackRequested: {
            if (!root.onboardingActive) root.backFromMenu()
        }
    }

    FirstRunWelcome {
        id: welcomePage
        anchors.fill: parent
        visible: root.activePage === welcomePage
        z: 45
        theme: theme
        translator: root.translator
        onBeginRequested: root.beginFirstRunSetup()
        onBackRequested: root.showFirstRunPreview()
    }

    ModeGuidePage {
        id: modeGuide
        anchors.fill: parent
        visible: root.activePage === modeGuide
        z: 45
        theme: theme
        translator: root.translator
        onFinishRequested: root.openServiceChoice()
    }

    ServiceChoicePage {
        id: serviceChoice
        anchors.fill: parent
        visible: root.activePage === serviceChoice
        z: 45
        theme: theme
        translator: root.translator
        errorText: root.controller.settingError
        onChosen: function(index) { root.startServiceSetup(index) }
        onBackRequested: root.beginFirstRunSetup()
    }

    DeviceIdentifierPage {
        id: identifierPage
        anchors.fill: parent
        visible: root.activePage === identifierPage
        z: 45
        theme: theme
        translator: root.translator
        identifier: root.destination === "wifi-mac"
            ? (root.controller.wifiMac || root.translatedText("detail.unavailable"))
            : root.controller.friendlyId
        caption: root.destination === "wifi-mac"
            ? root.translatedText("system.wifi_mac") : root.controller.deviceName
        onBackRequested: root.backFromMenu()
    }

    ContentView {
        id: contentView
        anchors.fill: parent
        visible: root.activePage === contentView
        theme: theme
        translator: root.translator
        imageSource: root.frame.source
        imageRevision: root.frame.revision
        imagePresentation: root.contentModel.imagePresentation
        hasContent: root.contentModel.hasContent
        showingIdentify: root.contentModel.showingIdentify
        busy: root.contentModel.busy
        presentationState: root.contentModel.presentationState
        presentationDetail: root.contentModel.presentationDetail
        statusText: root.contentModel.status
        contentMode: root.contentModel.mode
        hostedTrmnl: root.controller.hostedTrmnl
        deviceId: root.controller.friendlyId
        wifiMac: root.controller.wifiMac
        wifiConnected: Boolean(root.wifiBackend && root.wifiBackend.connected)
        onMenuRequested: function(touch) {
            if (touch) theme.inputMode = Theme.Touch
            root.openMenu("root")
        }
        onAdvanceRequested: {
            theme.inputMode = Theme.Touch
            if (!root.controller.handleInput("tap")) root.contentModel.refresh()
        }
        onContentSettingsRequested: root.openMenu("content")
        onImageFolderRequested: {
            root.openMenu("content")
            root.openSetting("setting-local-directory")
        }
        onWifiSettingsRequested: root.openMenu("wifi")
        onRetryRequested: root.contentModel.refresh()
    }

    MenuPage {
        id: settingsMenu
        anchors.fill: parent
        visible: root.activePage === settingsMenu
        theme: theme
        translator: root.translator
        title: root.titleForPage(root.menuPage)
        headerDetail: root.menuPage === "root" && root.controller.batteryPercent >= 0
                      ? root.controller.batteryPercent + "%" : ""
        hint: root.controller.settingError || (root.menuPage === "display" && root.controller.qtBackendAvailable
              ? root.translatedText("backend.next_launch",
                                    "Qt backend changes take effect when you reopen the app.")
              : "")
        items: root.controller.menuItems
        selectedIndex: root.menuIndex
        onSelectionRequested: function(index) { if (visible) root.menuIndex = index }
        onActivated: function(itemId) { root.activate(itemId) }
        onCloseRequested: root.closeMenu()
        onCycleRequested: function(itemId, direction) { root.cycleChoice(itemId, direction) }
        onChoiceRequested: function(itemId, value) { root.applyChoice(itemId, value) }
        onBackRequested: root.backFromMenu()
    }

    KeyboardLayer {
        id: keyboardLayer
        anchors.fill: parent
        visible: root.activePage === keyboardLayer
        z: 40
        theme: theme
        translator: root.translator
        controller: root.controller
        errorText: root.destination === "wifi-password" ? "" : root.controller.settingError
        onSaveRequested: function(value) {
            if (root.destination === "wifi-password") root.submitPassword(value)
            else root.saveSetting(value)
        }
        onCancelRequested: root.closeEditor()
    }

    StatusPage {
        id: statusPage
        anchors.fill: parent
        visible: root.activePage === statusPage
        theme: theme
        translator: root.translator
        rows: [
            {"label": root.translatedText("status.ssid"), "value": root.controller.wifiNetworkText},
            {"label": root.translatedText("status.signal_strength"), "value": root.controller.wifiSignalText},
            {"label": root.translatedText("status.device"), "value": root.controller.model},
            {"label": root.translatedText("status.battery"), "value": root.controller.batteryText},
            {"label": root.translatedText("sleep.title"), "value": root.controller.powerStatus}
        ]
        onBackRequested: root.backFromMenu()
    }

    WifiPage {
        id: wifiPage
        anchors.fill: parent
        visible: root.activePage === wifiPage
        theme: theme
        translator: root.translator
        wifiBackend: root.wifiBackend
        page: root.menuPage
        selectedIndex: root.menuIndex
        onSelectionRequested: function(index) { if (visible) root.menuIndex = index }
        onNetworkActivated: function(index) { root.selectWifiIndex(index) }
        onBackRequested: root.backFromMenu()
        onPasswordEditRequested: root.openMenu("wifi-password")
    }

    InterruptOverlay {
        anchors.fill: parent
        visible: root.contentModel.interruptActive && !root.menuOpen
                 && !root.uiModalActive
        z: 50
        theme: theme
        translator: root.translator
        title: root.contentModel.interruptTitle
        message: root.contentModel.interruptMessage
        inverted: root.contentModel.interruptInverted
        onDismissRequested: root.controller.dismissInterrupt()
    }

    InterruptOverlay {
        objectName: "lowBatteryOverlay"
        anchors.fill: parent
        visible: root.lowBatteryWarningActive

        z: 70
        theme: theme
        translator: root.translator
        title: root.translatedText("battery.low_title")
        message: root.translatedText("battery.low_message").replace(
            "%1", String(root.controller.batteryPercent)
        )
        opaqueBackdrop: true
        dismissLabel: root.translatedText("action.done")
        onDismissRequested: root.controller.dismissLowBatteryWarning()
    }

    InterruptOverlay {
        objectName: "appInterruptOverlay"
        anchors.fill: parent
        visible: root.appOverlay.length > 0
        z: 60
        theme: theme
        translator: root.translator
        title: root.appOverlayTitle()
        message: root.appOverlayMessage()
        opaqueBackdrop: true
        choices: [root.translatedText("action.cancel"), root.appOverlayConfirmLabel()]
        selectedIndex: root.appOverlayChoice
        onChoiceRequested: function(index) { root.resolveAppOverlay(index) }
    }

}
