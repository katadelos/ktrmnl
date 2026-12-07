import QtQuick 2.15
import "Strings.js" as Strings

Rectangle {
    id: root
    objectName: "wifiPage"
    property var theme
    property var wifiBackend
    property string page: "wifi"
    property int selectedIndex: 0
    property int previousNetworkCount: -1
    readonly property int networkCount: wifiBackend ? wifiBackend.networks.length : 0
    readonly property int scanIndex: networkCount
    readonly property int backIndex: networkCount + 1
    readonly property int itemCount: backIndex + 1
    signal networkActivated(int index)
    signal selectionRequested(int index)
    signal backRequested()
    signal passwordEditRequested()

    color: theme.paper

    function pageTitle() {
        if (page === "wifi-connect") return Strings.text("wifi.connection")
        return Strings.text("wifi.setup")
    }

    function handleAction(action) {
        if (page === "wifi-connect") {
            if (action === "select" || action === "right") {
                if (!activateConnectionAction()) backRequested()
            } else if (action === "back" || action === "left" || action === "menu") backRequested()
            return
        }
        if (action === "up" && networkCount > 0)
            selectionRequested(Math.max(0, Math.min(selectedIndex - 1, networkCount - 1)))
        else if (action === "down" && selectedIndex < scanIndex)
            selectionRequested(selectedIndex + 1)
        else if (action === "left" && selectedIndex === backIndex)
            selectionRequested(scanIndex)
        else if (action === "right" && selectedIndex === scanIndex)
            selectionRequested(backIndex)
        else if (action === "select" || (action === "right" && selectedIndex < scanIndex))
            networkActivated(selectedIndex)
        else if (action === "back" || action === "menu" || (action === "left" && selectedIndex < scanIndex))
            backRequested()
    }
    function activateIndex(index) {
        selectionRequested(index)
        networkActivated(index)
    }

    function activateConnectionAction() {
        if (!wifiBackend.passwordEditable || wifiBackend.connecting) return false
        passwordEditRequested()
        return true
    }
    onNetworkCountChanged: {
        if (previousNetworkCount < 0) {
            previousNetworkCount = networkCount
            return
        }
        if (page === "wifi") {
            if (selectedIndex === previousNetworkCount)
                selectionRequested(scanIndex)
            else if (selectedIndex === previousNetworkCount + 1)
                selectionRequested(backIndex)
            else if (selectedIndex >= networkCount)
                selectionRequested(scanIndex)
        }
        previousNetworkCount = networkCount
    }

    Component.onCompleted: previousNetworkCount = networkCount

    PageHeader {
        id: header
        theme: root.theme
        title: root.pageTitle()
        onBackRequested: root.backRequested()
    }

    Item {
        id: networkPicker
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: header.bottom
        anchors.bottom: parent.bottom
        visible: root.page === "wifi"

        Text {
            id: wifiStatus
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.leftMargin: root.theme.outerMargin
            anchors.rightMargin: root.theme.outerMargin
            height: Math.round(42 * root.theme.scale)
            text: root.wifiBackend.scanning
                ? Strings.text("wifi.scan_active") : root.wifiBackend.statusText
            color: root.theme.ink
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.controlSize
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        ReaderList {
            id: networkList
            objectName: "wifiNetworkList"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: wifiStatus.bottom
            anchors.bottom: wifiFooter.top
            anchors.leftMargin: root.theme.outerMargin
            anchors.rightMargin: root.theme.outerMargin
            anchors.bottomMargin: root.theme.compactMargin
            interactive: true
            highlightResizeDuration: 0
            model: root.networkCount
            currentIndex: root.theme.navigationFocus && root.selectedIndex < root.networkCount
                          ? root.selectedIndex : -1

            delegate: Rectangle {
                id: networkRow
                width: networkList.width
                height: root.theme.rowHeight
                property var network: root.wifiBackend.networks[index]
                property bool selected: networkPress.highlighted
                    || (root.theme.navigationFocus && index === root.selectedIndex)
                property real signalLevel: Number(network.signal)
                property int signalBars: isNaN(signalLevel) ? 0
                                         : signalLevel >= -55 ? 4
                                         : signalLevel >= -67 ? 3
                                         : signalLevel >= -75 ? 2
                                         : 1
                color: selected ? root.theme.selectedPaper : root.theme.paper

                RowDivider { color: root.theme.ink }

                ListRowText {
                    anchors.right: signalIcon.left
                    theme: root.theme
                    ink: networkRow.selected ? root.theme.selectedInk : root.theme.ink
                    spacing: 1
                    title: networkRow.network.ssid || "Hidden network"
                    detail: (networkRow.network.security || "Open")
                        + (networkRow.network.saved ? " · " + Strings.text("detail.stored") : "")
                }

                Item {
                    id: signalIcon
                    anchors.right: arrow.left
                    anchors.rightMargin: Math.round(10 * root.theme.scale)
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.round(34 * root.theme.scale)
                    height: Math.round(24 * root.theme.scale)

                    Repeater {
                        model: 4

                        Rectangle {
                            readonly property int barHeight: Math.max(
                                                                 4,
                                                                 Math.round((5 + index * 4)
                                                                            * root.theme.scale))
                            x: index * Math.round(8 * root.theme.scale)
                            anchors.bottom: parent.bottom
                            width: Math.max(3, Math.round(5 * root.theme.scale))
                            height: barHeight
                            color: index < networkRow.signalBars
                                   ? (networkRow.selected ? root.theme.selectedInk : root.theme.ink)
                                   : (networkRow.selected ? root.theme.selectedPaper : root.theme.paper)
                            border.color: networkRow.selected ? root.theme.selectedInk : root.theme.ink
                            border.width: 1
                        }
                    }
                }

                Text {
                    id: arrow
                    anchors.right: parent.right
                    anchors.rightMargin: root.theme.compactMargin
                    anchors.verticalCenter: parent.verticalCenter
                    text: "›"
                    color: networkRow.selected ? root.theme.selectedInk : root.theme.ink
                    font.family: root.theme.displayFont
                    font.pixelSize: Math.round(root.theme.controlSize * 1.35)
                    font.bold: true
                }

                PressArea {
                    id: networkPress
                    anchors.fill: parent
                    theme: root.theme
                    actionData: String(networkRow.network.ssid)
                    onTriggered: function(ssid) {
                        for (var row = 0; row < root.networkCount; row++) {
                            if (String(root.wifiBackend.networks[row].ssid) === ssid) {
                                root.activateIndex(row)
                                break
                            }
                        }
                    }
                }
            }

        }

        Text {
            anchors.centerIn: networkList
            width: Math.min(networkList.width, Math.round(420 * root.theme.scale))
            visible: root.networkCount === 0 && !root.wifiBackend.scanning
            text: Strings.text("wifi.no_networks")
            color: root.theme.ink
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.bodySize
            horizontalAlignment: Text.AlignHCenter
            lineHeight: 1.35
        }

        ActionButtonRow {
            id: wifiFooter
            objectName: "wifiFooterButtons"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.leftMargin: root.theme.outerMargin
            anchors.rightMargin: root.theme.outerMargin
            anchors.bottomMargin: root.theme.compactMargin
            theme: root.theme
            leftText: Strings.text(root.wifiBackend.scanning ? "wifi.scan_active" : "action.scan_again")
            rightText: Strings.text("action.back")
            leftSelected: root.selectedIndex === root.scanIndex
            rightSelected: root.selectedIndex === root.backIndex
            rightPrimary: false
            onLeftRequested: root.activateIndex(root.scanIndex)
            onRightRequested: root.activateIndex(root.backIndex)
        }
    }

    Column {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: header.bottom
        anchors.leftMargin: root.theme.outerMargin
        anchors.rightMargin: root.theme.outerMargin
        anchors.topMargin: root.theme.outerMargin
        spacing: Math.round(18 * root.theme.scale)
        visible: root.page === "wifi-connect"

        Text {
            width: parent.width
            text: root.wifiBackend.connecting
                ? Strings.text("wifi.connecting")
                : (root.wifiBackend.connected
                   ? Strings.text("wifi.connected")
                   : Strings.text("wifi.connection_status"))
            color: root.theme.ink
            font.family: root.theme.displayFont
            font.pixelSize: root.theme.titleSize
            font.bold: true
        }

        Rectangle { width: parent.width; height: root.theme.divider; color: root.theme.ink }

        Text {
            width: parent.width
            text: root.wifiBackend.statusText
            color: root.theme.ink
            font.family: root.theme.bodyFont
            font.pixelSize: root.theme.bodySize
            wrapMode: Text.Wrap
        }

        ActionButton {
            objectName: "wifiChangePasswordButton"
            width: parent.width
            visible: root.wifiBackend.passwordEditable
            enabled: !root.wifiBackend.connecting
            theme: root.theme
            text: Strings.text("wifi.change_password")
            selected: enabled
            onRequested: root.passwordEditRequested()
        }

    }

}
