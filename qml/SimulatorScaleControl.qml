import QtQuick 2.15

Item {
    id: root

    property string title: "Scale"
    property string hint: ""
    property real currentValue: 1.0
    property real minimumValue: 0.5
    property real maximumValue: 5.0
    property real step: 0.1
    property real defaultValue: 1.0
    required property var panel
    enum Editing { Synced, Editing }
    readonly property int editState: valueInput.activeFocus ? SimulatorScaleControl.Editing : SimulatorScaleControl.Synced
    signal valueRequested(real value)

    height: Math.round(94 * panel.hostScale)

    function percentText() {
        return String(Math.round(currentValue * 100))
    }

    function submitText() {
        var percent = parseInt(valueInput.text)
        if (isNaN(percent)) {
            valueInput.text = percentText()
            return
        }
        var bounded = Math.max(
            Math.round(minimumValue * 100),
            Math.min(Math.round(maximumValue * 100), percent)
        )
        valueInput.text = String(bounded)
        valueRequested(bounded / 100)
    }

    onCurrentValueChanged: {
        if (editState === SimulatorScaleControl.Synced)
            valueInput.text = percentText()
    }

    Text {
        id: titleText
        anchors.left: parent.left
        anchors.top: parent.top
        text: root.title
        color: root.panel.inkColor
        font.family: root.panel.headingFont
        font.pixelSize: Math.round(15 * root.panel.hostScale)
    }

    Text {
        anchors.left: titleText.right
        anchors.right: parent.right
        anchors.leftMargin: Math.round(8 * root.panel.hostScale)
        anchors.baseline: titleText.baseline
        text: root.hint
        color: root.panel.secondaryColor
        elide: Text.ElideRight
        font.family: root.panel.bodyFont
        font.pixelSize: Math.round(13 * root.panel.hostScale)
    }

    Row {
        id: controlsRow
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: Math.round(46 * root.panel.hostScale)
        spacing: Math.round(7 * root.panel.hostScale)
        readonly property int smallButtonWidth: Math.round(48 * root.panel.hostScale)
        readonly property int resetButtonWidth: Math.round(62 * root.panel.hostScale)

        SimulatorButton {
            panel: root.panel
            width: controlsRow.smallButtonWidth
            height: parent.height
            enabled: root.currentValue > root.minimumValue
            label: "−"
            font.family: root.panel.bodyFont
            font.pixelSize: Math.round(22 * root.panel.hostScale)
            onClicked: root.valueRequested(root.currentValue - root.step)
        }

        Rectangle {
            width: controlsRow.width - controlsRow.smallButtonWidth * 2
                   - controlsRow.resetButtonWidth - controlsRow.spacing * 3
            height: parent.height
            radius: Math.round(8 * root.panel.hostScale)
            color: root.panel.cardColor
            border.color: valueInput.activeFocus ? root.panel.inkColor : root.panel.lineColor
            border.width: valueInput.activeFocus ? 2 : 1

            TextInput {
                id: valueInput
                anchors.left: parent.left
                anchors.right: percentSign.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.leftMargin: Math.round(10 * root.panel.hostScale)
                horizontalAlignment: TextInput.AlignRight
                verticalAlignment: TextInput.AlignVCenter
                text: root.percentText()
                color: root.panel.inkColor
                selectionColor: root.panel.inkColor
                selectedTextColor: root.panel.selectedInk
                font.family: root.panel.bodyFont
                font.pixelSize: Math.round(16 * root.panel.hostScale)
                selectByMouse: true
                inputMethodHints: Qt.ImhDigitsOnly
                validator: IntValidator {
                    bottom: Math.round(root.minimumValue * 100)
                    top: Math.round(root.maximumValue * 100)
                }
                onAccepted: {
                    root.submitText()
                    focus = false
                }
                onEditingFinished: root.submitText()
            }

            Text {
                id: percentSign
                anchors.right: parent.right
                anchors.rightMargin: Math.round(10 * root.panel.hostScale)
                anchors.verticalCenter: parent.verticalCenter
                text: "%"
                color: root.panel.secondaryColor
                font.family: root.panel.bodyFont
                font.pixelSize: Math.round(15 * root.panel.hostScale)
            }

            MouseArea {
                anchors.fill: parent
                onClicked: {
                    valueInput.forceActiveFocus()
                    valueInput.selectAll()
                }
            }
        }

        SimulatorButton {
            panel: root.panel
            width: controlsRow.smallButtonWidth
            height: parent.height
            enabled: root.currentValue < root.maximumValue
            label: "+"
            font.family: root.panel.bodyFont
            font.pixelSize: Math.round(21 * root.panel.hostScale)
            onClicked: root.valueRequested(root.currentValue + root.step)
        }

        SimulatorButton {
            panel: root.panel
            width: controlsRow.resetButtonWidth
            height: parent.height
            label: "Reset"
            font.pixelSize: Math.round(13 * root.panel.hostScale)
            onClicked: root.valueRequested(root.defaultValue)
        }
    }
}
