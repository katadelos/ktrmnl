import QtQuick 2.15
import QtQml.Models 2.15

Rectangle {
    id: root
    property var theme
    property var translator
    property string errorText: ""
    property int selectedIndex: 0
    readonly property string activeLanguage: translator.language
    signal chosen(int index)
    signal backRequested()

    color: theme.paper

    function trText(key) {
        var language = activeLanguage
        return translator.text(key)
    }

    function handleAction(action) {
        if (action === "up" || action === "down") {
            selectedIndex = (selectedIndex + (action === "down" ? 1 : 2)) % 3
            if (selectedIndex < 2) choices.positionViewAtIndex(selectedIndex, ListView.Contain)
        } else if (action === "select" || action === "right") {
            chosen(selectedIndex)
        } else if (action === "back" || action === "left" || action === "menu") {
            backRequested()
        }
    }

    PageHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: root.theme.outerMargin
        anchors.rightMargin: root.theme.outerMargin
        theme: root.theme
        title: root.trText("onboarding.choose_service")
        backVisible: true
        onBackRequested: root.backRequested()
    }

    ListView {
        id: choices
        anchors.top: header.bottom
        anchors.left: header.left
        anchors.right: header.right
        anchors.bottom: footer.top
        anchors.topMargin: root.theme.outerMargin
        anchors.bottomMargin: root.theme.compactMargin
        spacing: root.theme.compactMargin
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: ObjectModel {
            ServiceOption {
                id: hosted
                choiceIndex: 0
                title: "TRMNL.com"
                detail: root.trText("onboarding.hosted_service")
            }
            ServiceOption {
                id: byos
                choiceIndex: 1
                title: "BYOS"
                detail: root.trText("onboarding.byos_service")
            }
        }
    }

    component ServiceOption: Rectangle {
        id: option
        property int choiceIndex
        property string title
        property string detail
        width: choices.width
        implicitHeight: copy.implicitHeight + 2 * root.theme.compactMargin
        height: Math.max(hosted.implicitHeight, byos.implicitHeight)
        readonly property bool inverted: press.highlighted ||
            (root.theme.navigationFocus && root.selectedIndex === choiceIndex)
        color: inverted ? root.theme.ink : root.theme.paper
        border.color: root.theme.ink
        border.width: root.theme.controlBorderWidth

        Column {
            id: copy
            anchors.top: parent.top
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.topMargin: root.theme.compactMargin
            width: parent.width - 2 * root.theme.compactMargin
            spacing: Math.round(8 * root.theme.scale)

            Text {
                width: parent.width
                text: option.title
                font.family: root.theme.displayFont
                font.pixelSize: root.theme.headingSize
                font.bold: true
                color: option.inverted ? root.theme.paper : root.theme.ink
            }
            Text {
                width: parent.width
                text: option.detail
                textFormat: Text.PlainText
                font.family: root.theme.bodyFont
                font.pixelSize: root.theme.dialogBodySize
                wrapMode: Text.Wrap
                color: option.inverted ? root.theme.paper : root.theme.ink
            }
        }

        PressArea {
            id: press
            anchors.fill: parent
            theme: root.theme
            onTriggered: {
                root.selectedIndex = option.choiceIndex
                root.chosen(option.choiceIndex)
            }
        }
    }

    Column {
        id: footer
        anchors.left: header.left
        anchors.right: header.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.theme.compactMargin
        spacing: root.theme.compactMargin

        Text {
            visible: root.errorText.length > 0
            width: parent.width
            text: root.errorText
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.detailSize
            color: root.theme.ink
            wrapMode: Text.Wrap
        }
        ActionButton {
            width: parent.width
            height: root.theme.rowHeight
            theme: root.theme
            text: root.trText("action.skip_for_now")
            selected: root.selectedIndex === 2
            onRequested: root.chosen(2)
        }
    }
}
