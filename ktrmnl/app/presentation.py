from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from PyQt5.QtCore import (
    QObject,
    QUrl,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import QImage


class DisplayImage(QObject):
    """Invert content images inside the application window for dark mode."""

    changed = pyqtSignal()

    def __init__(
        self,
        source,
        controller: Any,
        parent=None,
    ):
        super().__init__(parent)
        self._source = source
        self._controller = controller
        self._temporary = tempfile.TemporaryDirectory(prefix="ktrmnl-display-")
        self._cache_dir = Path(self._temporary.name)
        self._image_source = self._resolve_image_source()
        self._revision = 0
        source.imageSourceChanged.connect(self._refresh_image)
        controller.darkModeChanged.connect(self._refresh_image)

    def _refresh_image(self) -> None:
        self._image_source = self._resolve_image_source()
        self._revision += 1
        self.changed.emit()

    def _resolve_image_source(self) -> str:
        source = self._source.imageSource
        if not source or not self._controller.darkMode:
            return source
        url = QUrl(source)
        if not url.isLocalFile():
            return source
        source_path = Path(url.toLocalFile())
        image = QImage(str(source_path))
        if image.isNull():
            return source
        image.invertPixels(QImage.InvertRgb)
        destination = self._cache_dir / "inverted.png"
        temporary = destination.with_suffix(".tmp.png")
        if not image.save(str(temporary), "PNG"):
            return source
        try:
            temporary.replace(destination)
        except OSError:
            return source
        return QUrl.fromLocalFile(str(destination.resolve())).toString()

    @pyqtProperty(str, notify=changed)
    def source(self) -> str:
        return self._image_source

    @pyqtProperty(int, notify=changed)
    def revision(self) -> int:
        return self._revision

    def close(self):
        self._temporary.cleanup()
