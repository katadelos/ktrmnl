import QtQuick 2.15

Rectangle {
    id: button

    property var panel
    property alias label: caption.text
    property alias font: caption.font
    property bool selected: false
    signal clicked()

    radius: Math.round(8 * panel.hostScale)
    color: hit.pressed ? panel.inkColor : selected ? panel.selectedColor : panel.cardColor
    border.color: selected ? panel.selectedColor : panel.lineColor
    opacity: enabled ? 1 : 0.4

    Text {
        id: caption
        anchors.centerIn: parent
        color: button.selected || hit.pressed ? button.panel.selectedInk : button.panel.inkColor
        font.family: button.panel.headingFont
        font.pixelSize: Math.round(14 * button.panel.hostScale)
    }

    MouseArea {
        id: hit
        anchors.fill: parent
        onClicked: button.clicked()
    }
}
