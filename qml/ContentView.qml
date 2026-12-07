import QtQuick 2.15

Rectangle {
    id: root
    objectName: "contentView"
    property var theme
    property var translator
    property string imageSource: ""
    property int imageRevision: 0
    property string imagePresentation: "aspect_fit"
    property bool hasContent: false
    property bool showingIdentify: false
    property bool busy: false
    property string presentationState: "ready"
    property string presentationDetail: ""
    property string statusText: ""
    property string contentMode: "trmnl"
    property bool hostedTrmnl: false
    property string deviceId: ""
    property string wifiMac: ""
    property bool wifiConnected: true
    enum RecoveryAction { Secondary, Primary }
    property int selectedAction: ContentView.Primary
    readonly property var screen: resolveScreen()
    readonly property string primaryAction: screen.primary || "content"
    readonly property string secondaryAction: screen.secondary || ""
    readonly property string activeLanguage: translator
        ? String(translator.language) : "en"
    signal menuRequested(bool touch)
    signal advanceRequested()
    signal contentSettingsRequested()
    signal imageFolderRequested()
    signal wifiSettingsRequested()
    signal retryRequested()

    color: theme.paper

    function translatedText(key) {
        var language = activeLanguage
        return translator.text(String(key))
    }

    function resolveScreen() {
        if (presentationState === "ready")
            return {title: "content.ready"}
        if (presentationState === "loading")
            return {title: "content.loading", body: "content.loading_message"}

        var local = contentMode === "local_images"
        if (!local && !wifiConnected)
            return {title: "content.wifi_disconnected", body: "content.wifi_disconnected_message",
                    primary: "wifi", secondary: "content"}
        if (presentationState === "pairing" || presentationState === "wrong_device")
            return {title: "service.pair_title", pairing: true, primary: "retry", secondary: "content",
                    detail: presentationState === "wrong_device" ? presentationDetail : ""}
        if (presentationState === "empty") {
            if (local)
                return {title: "content.no_images", body: "content.no_images_message",
                        primary: "folder", secondary: "retry"}
            if (contentMode === "http_push")
                return {title: "content.waiting_image", body: "content.waiting_image_message", primary: "content"}
            return {title: "content.empty", body: hostedTrmnl ? "service.enter_id" : "content.setup_message",
                    primary: "content"}
        }
        var offline = presentationState === "offline"
        return {title: offline ? "content.server_unavailable" : "content.error",
                body: offline ? "content.server_unavailable_message"
                              : local ? "content.local_error_message" : "content.error_message",
                primary: local ? "folder" : "retry", secondary: local ? "retry" : "content",
                detail: presentationDetail}
    }

    function actionLabel(action) {
        if (action === "wifi") return translatedText("content.wifi_settings")
        if (action === "folder") return translatedText("content.choose_folder")
        if (action === "retry") return translatedText("action.retry")
        return translatedText("content.open_settings")
    }

    function recover(action) {
        if (action === "wifi") wifiSettingsRequested()
        else if (action === "folder") imageFolderRequested()
        else if (action === "retry") retryRequested()
        else contentSettingsRequested()
    }

    function handleAction(action) {
        if (!displayImage.visible && handleRecoveryAction(action)) return
        if (["menu", "select", "home"].includes(action)) menuRequested(false)
        else if (action === "next") retryRequested()
    }

    function handleRecoveryAction(action) {
        if (action === "left" || action === "up") selectedAction = ContentView.Secondary
        else if (action === "right" || action === "down") selectedAction = ContentView.Primary
        else if (action === "select") {
            var target = selectedAction === ContentView.Secondary && secondaryAction
                         ? secondaryAction : primaryAction
            if (target !== "retry" || !busy) recover(target)
        } else return false
        return true
    }

    // Keep the background tap target behind the recovery controls.
    MouseArea {
        anchors.fill: parent
        onClicked: {
            if (root.showingIdentify && displayImage.visible) root.advanceRequested()
            else root.menuRequested(true)
        }
    }

    Image {
        id: displayImage
        objectName: "displayImage"
        anchors.fill: parent
        visible: root.hasContent && root.imageSource.length > 0
        source: visible
                ? root.imageSource
                  + (root.imageSource.indexOf("?") >= 0 ? "&" : "?")
                  + "revision=" + root.imageRevision
                : ""
        cache: false
        asynchronous: false
        smooth: false
        mipmap: false
        fillMode: root.imagePresentation === "pixel_exact"
                  ? Image.Pad : Image.PreserveAspectFit
    }

    Column {
        anchors.centerIn: parent
        width: Math.min(parent.width - 2 * root.theme.outerMargin, 650 * root.theme.scale)
        spacing: Math.round(14 * root.theme.scale)
        visible: !displayImage.visible

        Text {
            width: parent.width
            text: root.translatedText(root.screen.title)
            color: root.theme.ink
            font.family: root.theme.displayFont
            font.pixelSize: root.theme.titleSize
            font.bold: true
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignLeft
        }

        Rectangle {
            width: parent.width
            height: root.theme.divider
            color: root.theme.ink
        }

        Column {
            visible: Boolean(root.screen.pairing)
            width: parent.width
            spacing: root.theme.outerMargin
            bottomPadding: root.theme.compactMargin

            Repeater {
                model: [
                    { instruction: root.translatedText("service.add_device"), value: root.deviceId },
                    { instruction: root.translatedText("service.save_mac"), value: root.wifiMac }
                ]

                Column {
                    width: parent.width
                    spacing: Math.round(14 * root.theme.scale)

                    Text {
                        width: parent.width
                        text: modelData.instruction
                        textFormat: Text.StyledText
                        color: root.theme.ink
                        font.family: root.theme.bodyFont
                        font.pixelSize: root.theme.dialogBodySize
                        wrapMode: Text.Wrap
                    }

                    Text {
                        width: parent.width
                        text: modelData.value
                        textFormat: Text.PlainText
                        color: root.theme.ink
                        font.family: root.theme.displayFont
                        font.pixelSize: index === 0 ? root.theme.titleSize : root.theme.headingSize
                        font.bold: true
                        font.letterSpacing: root.theme.scale
                        fontSizeMode: Text.HorizontalFit
                        minimumPixelSize: root.theme.detailSize
                    }
                }
            }

            Text {
                visible: runtimeFamily === "kindle"
                width: parent.width
                text: root.translatedText("service.kindle_rotation")
                textFormat: Text.StyledText
                color: root.theme.ink
                font.family: root.theme.bodyFont
                font.pixelSize: root.theme.dialogBodySize
                wrapMode: Text.Wrap
            }
        }

        Text {
            width: parent.width
            visible: !root.screen.pairing
            text: root.screen.body ? root.translatedText(root.screen.body) : root.statusText
            color: root.theme.ink
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.dialogBodySize
            wrapMode: Text.Wrap
            lineHeight: 1.15
            horizontalAlignment: Text.AlignLeft
        }

        Text {
            width: parent.width
            text: root.screen.detail || ""
            visible: text.length > 0
            color: root.theme.ink
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.hintSize
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignLeft
        }

        ActionButtonRow {
            visible: root.secondaryAction.length > 0
            width: parent.width
            theme: root.theme
            leftText: root.actionLabel(root.secondaryAction)
            rightText: root.actionLabel(root.primaryAction)
            rightEnabled: root.primaryAction !== "retry" || !root.busy
            leftEnabled: root.secondaryAction !== "retry" || !root.busy
            leftSelected: root.selectedAction === ContentView.Secondary
            rightSelected: root.selectedAction === ContentView.Primary
            onLeftRequested: root.recover(root.secondaryAction)
            onRightRequested: root.recover(root.primaryAction)
        }

        ActionButton {
            visible: root.secondaryAction.length === 0
            width: parent.width
            height: root.theme.rowHeight
            theme: root.theme
            text: root.actionLabel(root.primaryAction)
            primary: Boolean(root.screen.primary)
            selected: true
            enabled: root.primaryAction !== "retry" || !root.busy
            onRequested: root.recover(root.primaryAction)
        }

    }
}
