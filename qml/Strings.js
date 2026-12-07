// Reading the language in the binding makes open pages update when it changes.
function text(key, fallback) {
    return i18n.textFor(i18n.language, key, fallback || "")
}
