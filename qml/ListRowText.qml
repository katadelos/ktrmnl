import QtQuick 2.15

Column {
    id: root
    property var theme
    property string title
    property string detail
    property color ink: theme.ink
    property int detailLines: 1

    anchors.left: parent.left
    anchors.leftMargin: theme.compactMargin
    anchors.rightMargin: theme.compactMargin
    anchors.verticalCenter: parent.verticalCenter
    spacing: Math.round(2 * theme.scale)

    Text {
        width: parent.width
        text: root.title
        color: root.ink
        font.family: root.theme.displayFont
        font.pixelSize: root.theme.bodySize
        elide: Text.ElideRight
    }

    Text {
        width: parent.width
        visible: root.detail.length > 0
        text: root.detail
        color: root.ink
        font.family: root.theme.bodyFont
        font.pixelSize: root.theme.detailSize
        wrapMode: root.detailLines > 1 ? Text.Wrap : Text.NoWrap
        maximumLineCount: root.detailLines
        elide: Text.ElideRight
    }
}
