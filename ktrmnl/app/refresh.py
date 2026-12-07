from __future__ import annotations

from PyQt5.QtCore import QObject, QTimer

from ktrmnl.device.display import RefreshMode


class DisplayRefresh(QObject):
    """Coalesce UI refresh requests and own the display's interactive mode."""

    def __init__(self, display, report_error, parent=None):
        super().__init__(parent)
        self.display = display
        self._report_error = report_error
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._perform)
        self._refresh_mode = RefreshMode.NORMAL

    def set_interactive(self, active: bool) -> None:
        """Keep A2 active for the complete menu visit, then settle once."""

        mode = RefreshMode.INTERACTIVE if active else RefreshMode.NORMAL
        if self._closed or mode is self._refresh_mode:
            return
        try:
            self.display.set_interactive_mode(active)
        except Exception as error:
            self._report_error("Fast refresh error: " + str(error), "error")
            return
        self._refresh_mode = mode

    def request(self) -> None:
        if not self._closed and not self._timer.isActive():
            self._timer.start(0)

    def _perform(self) -> None:
        try:
            self.display.full_refresh()
        except Exception as error:
            self._report_error("Display refresh error: " + str(error), "error")

    def close(self):
        self._timer.stop()
        self.set_interactive(False)
        self._closed = True
