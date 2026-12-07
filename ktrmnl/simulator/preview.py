from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from PyQt5.QtCore import (
    QCoreApplication,
    QObject,
    Qt,
    QTimer,
    pyqtSlot,
)
from PyQt5.QtGui import QImage, QPainter, QPen

from ktrmnl.app.runtime import (
    ApplicationRuntime,
)
from ktrmnl.content.controller import ImageFrame

LOGGER = logging.getLogger("ktrmnl.simulator")


def write_scenario_content(path: Path, size: Tuple[int, int]) -> None:
    """Create an exact-viewport fixture entirely inside the host boundary."""

    width, height = size
    path.parent.mkdir(parents=True, exist_ok=True)
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setPen(QPen(Qt.black, 1))
    painter.drawRect(0, 0, width - 1, height - 1)
    painter.drawLine(0, 0, width - 1, height - 1)
    painter.drawLine(width - 1, 0, 0, height - 1)
    painter.drawText(24, 40, f"Exact viewport · {width} × {height}")
    painter.end()
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"could not create simulator content fixture: {path}")


def prepare_scenario(name, config, size):
    """Prepare fixtures before content starts and return any initial screen override."""
    root = config.path.parent
    if name in {"content", "empty"}:
        directory = root / f"scenario-{name}"
        config.update(
            {
                "content_source": "local_images",
                "local_image_dir": str(directory),
                "local_image_shuffle": False,
            },
            persist=False,
        )
        if name == "content":
            write_scenario_content(directory / "exact-viewport.png", size)
            return None
        return lambda content: content.setExternalStatus("No local images.", "empty")
    if name == "offline":
        config.update({"content_source": "trmnl", "base_url": ""}, persist=False)
        return lambda content: content.setExternalStatus(
            "TRMNL server not available.", "offline", detail=""
        )
    if name == "loading":
        config.set("content_source", "trmnl", persist=False)
        return lambda content: content.setExternalStatus(
            "TRMNL content request active.", "loading"
        )
    if name == "error":
        config.set("content_source", "trmnl", persist=False)
        return lambda content: content.setExternalStatus(
            "Invalid content response.", "error"
        )
    if name == "interrupt":
        config.set("content_source", "interrupt", persist=False)
        path = root / "scenario-interrupt" / f"underlying-{size[0]}x{size[1]}.png"
        write_scenario_content(path, size)

        def show_interrupt(content):
            content.publish_frame(ImageFrame(path, "pixel_exact"))
            content.setExternalStatus("Content updated.", "ready")
            content.publishInterrupt(
                "The front door was opened.",
                title="Home alert",
                expires_in=300,
                invert=True,
            )

        return show_interrupt
    return None


class ScreenshotController(QObject):
    @pyqtSlot()
    def finish(self) -> None:
        QCoreApplication.quit()


class QmlWatcher(QObject):
    def __init__(self, runtime: ApplicationRuntime, paths: Sequence[Path], parent=None):
        super().__init__(parent)
        self.runtime = runtime
        self.paths = tuple(paths)
        self._files = self._snapshot()
        self._timer = QTimer(self)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        QCoreApplication.instance().aboutToQuit.connect(self._timer.stop)

    def _snapshot(self) -> Dict[str, int]:
        files: List[Path] = []
        for path in self.paths:
            if path.is_dir():
                files.extend(path.rglob("*.qml"))
                files.extend(path.rglob("*.js"))
            else:
                files.append(path)
        return {str(path): path.stat().st_mtime_ns for path in files if path.exists()}

    def _poll(self) -> None:
        current = self._snapshot()
        if current == self._files:
            return
        self._files = current
        if not self.runtime.reload():
            LOGGER.error("QML reload failed; watching for the next change")
