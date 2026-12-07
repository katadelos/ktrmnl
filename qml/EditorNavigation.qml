import QtQuick 2.15

QtObject {
    id: root
    property var theme
    property var controller
    property var field
    property var keypad
    enum Zone { Keys, Field, Reveal, Actions }
    property int focusZone: EditorNavigation.Keys
    property bool keyboardVisible: true
    property int actionIndex: 1
    signal submitRequested()
    signal cancelRequested()

    function reset(numeric) {
        actionIndex = 1
        keypad.reset(numeric)
        focusKeys()
    }

    function focusKeys() {
        focusZone = EditorNavigation.Keys
        keyboardVisible = true
        keypad.selectionActive = theme.navigationFocus
    }

    function focusActions() {
        focusZone = EditorNavigation.Actions
        keyboardVisible = false
        keypad.selectionActive = false
    }

    function toggleKeyboard() {
        if (keyboardVisible) focusActions()
        else focusKeys()
    }

    function touchField() {
        focusZone = EditorNavigation.Keys
        keyboardVisible = true
        keypad.selectionActive = false
    }

    function handleAction(action) {
        if (action === "keyboard") {
            toggleKeyboard()
            return true
        }
        if (action === "back" || action === "menu") {
            cancelRequested()
            return true
        }
        if (action === "backspace") {
            keypad.erase()
            return true
        }
        if (action !== "left" && action !== "right" && action !== "up"
                && action !== "down" && action !== "select") return false
        theme.inputMode = Theme.Navigation

        switch (focusZone) {
        case EditorNavigation.Keys: moveOnKeyboard(action); break
        case EditorNavigation.Field: moveInField(action); break
        case EditorNavigation.Reveal:
            if (action === "select") field.toggleReveal()
            else if (action === "left") focusZone = EditorNavigation.Field
            else if (action === "down") focusKeys()
            else focusActions()
            break
        case EditorNavigation.Actions:
            if (action === "left" || action === "right") actionIndex = 1 - actionIndex
            else if (action === "up") focusZone = EditorNavigation.Field
            else if (action === "down") focusKeys()
            else if (actionIndex === 0) cancelRequested()
            else submitRequested()
            break
        }
        return true
    }

    function moveOnKeyboard(action) {
        if (!keypad.selectionActive) keypad.selectionActive = true
        else if (action === "up" && keypad.currentRow === 0) {
            focusZone = EditorNavigation.Field
            keypad.selectionActive = false
        } else if (action === "down" && keypad.currentRow === keypad.rowCount - 1) focusActions()
        else keypad.handleAction(action)
    }

    function moveInField(action) {
        if (action === "up") focusActions()
        else if (action === "down" || action === "select") focusKeys()
        else if (action === "right" && field.secret && field.editor.cursorPosition === field.text.length)
            focusZone = EditorNavigation.Reveal
        else {
            field.editor.deselect()
            field.editor.cursorPosition = controller.textCursorPosition(
                field.text, field.editor.cursorPosition, action === "left" ? -1 : 1)
        }
    }
}
