from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from PyQt5.QtCore import QObject, QTimer, QUrl, pyqtProperty, pyqtSignal, pyqtSlot

from ktrmnl.config.defaults import ContentMode
from ktrmnl.config.store import CREDENTIAL_KEYS, KtrmnlConfig, TrmnlAccess
from ktrmnl.content.http import (
    SPECIAL_FUNCTION_HEADER,
    DisplayFetchFailure,
    DisplayFetchResult,
    RequestsWorker,
    SetupIdentity,
    display_headers,
)
from ktrmnl.content.images import (
    ImageValidationError,
    logical_display_size,
    validate_image_bytes,
)
from ktrmnl.content.inbox import InterruptMessage, PushImage, PushImageStore, PushInbox
from ktrmnl.content.interrupts import InterruptOverlay
from ktrmnl.content.local import LocalImages

LOGGER = logging.getLogger("ktrmnl.content")
SPECIAL_FUNCTION_SLEEP_SECONDS = 8 * 60 * 60


class PresentationState(str, Enum):
    EMPTY = "empty"
    LOADING = "loading"
    OFFLINE = "offline"
    PAIRING = "pairing"
    WRONG_DEVICE = "wrong_device"
    ERROR = "error"
    READY = "ready"


class ContentState(Enum):
    STOPPED = auto()
    IDLE = auto()  # No scheduled work: missing configuration or waiting for a push.
    WAITING_NETWORK = auto()
    FETCHING = auto()
    SCHEDULED = auto()
    RETRY_SCHEDULED = auto()
    PAUSED = auto()
    CLOSED = auto()


@dataclass(frozen=True)
class RefreshDeadline:
    generation: int
    remaining_ms: int
    state: ContentState


class ContentController(QObject):
    imageSourceChanged = pyqtSignal()
    imageRevisionChanged = pyqtSignal()
    imagePresentationChanged = pyqtSignal()
    hasContentChanged = pyqtSignal()
    presentationStateChanged = pyqtSignal()
    statusChanged = pyqtSignal()
    modeChanged = pyqtSignal()
    refreshRateChanged = pyqtSignal()
    busyChanged = pyqtSignal()
    interruptChanged = pyqtSignal()
    friendlyIdChanged = pyqtSignal()
    identifyAssignedChanged = pyqtSignal()
    stateChanged = pyqtSignal()
    _pushPublished = pyqtSignal()
    _interruptPublished = pyqtSignal(object)

    _NETWORK_READY_TIMEOUT_SECONDS = 30.0

    def __init__(
        self,
        config: KtrmnlConfig,
        device,
        *,
        wifi=None,
        network_client: Optional[RequestsWorker] = None,
        cache_dir: Optional[Path] = None,
        push_runtime_dir: Optional[Path] = None,
        random_source: Optional[random.Random] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.config = config
        self.device = device
        self.wifi = wifi
        self._cache_dir = self._resolve_cache_dir(cache_dir)
        self._network = network_client or RequestsWorker(self._cache_dir)
        self._network.resultReady.connect(self._network_result)
        self._local_images = LocalImages(config, random_source)
        self._inbox = PushInbox()
        self._displayed_push_sequence = 0
        self._push_images = PushImageStore(
            push_runtime_dir if push_runtime_dir is not None else Path("/tmp/ktrmnl")
        )
        self._image_source = ""
        self._showing_identify = False
        self._dashboard_before_identify: Optional[tuple[Path, str]] = None
        self._image_revision = 0
        self._image_presentation = "aspect_fit"
        self._presentation_state = PresentationState.EMPTY
        self._presentation_detail = ""
        self._status = "Ready"
        self._mode = ContentMode(config.content_source)
        self._refresh_rate = 0
        self._state = ContentState.STOPPED
        self._generation = 0
        self._identifying = False
        self._paused_refresh: Optional[RefreshDeadline] = None
        self._network_ready_deadline = 0.0
        self._overlay = InterruptOverlay(self)
        self._overlay.changed.connect(self.interruptChanged)
        self._overlay.changed.connect(self.statusChanged)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)
        self._network_ready_timer = QTimer(self)
        self._network_ready_timer.setInterval(250)
        self._network_ready_timer.timeout.connect(self._poll_network_ready)
        self._pushPublished.connect(self._refresh_http_push)
        self._interruptPublished.connect(self._receive_interrupt)
        if self.wifi is not None and hasattr(self.wifi, "connectedChanged"):
            self.wifi.connectedChanged.connect(self._network_connection_changed)

    def _resolve_cache_dir(self, configured: Optional[Path]) -> Path:
        directory = (
            Path(configured)
            if configured is not None
            else self.config.path.parent / "cache"
        )
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @pyqtProperty(str, notify=imageSourceChanged)
    def imageSource(self) -> str:
        return self._image_source

    @pyqtProperty(bool, notify=imageSourceChanged)
    def showingIdentify(self) -> bool:
        return self._showing_identify

    @pyqtProperty(int, notify=imageRevisionChanged)
    def imageRevision(self) -> int:
        return self._image_revision

    @pyqtProperty(str, notify=imagePresentationChanged)
    def imagePresentation(self) -> str:
        return self._image_presentation

    @pyqtProperty(bool, notify=hasContentChanged)
    def hasContent(self) -> bool:
        return bool(self._image_source)

    @pyqtProperty(str, notify=presentationStateChanged)
    def presentationState(self) -> str:
        return self._presentation_state.value

    @pyqtProperty(str, notify=presentationStateChanged)
    def presentationDetail(self) -> str:
        return self._presentation_detail

    @pyqtProperty(str, notify=statusChanged)
    def status(self) -> str:
        return (
            "Interrupt: " + self._overlay.title
            if self._overlay.active
            else self._status
        )

    @pyqtProperty(str, notify=modeChanged)
    def mode(self) -> str:
        return self._mode.value

    @pyqtProperty(int, notify=refreshRateChanged)
    def refreshRate(self) -> int:
        return self._refresh_rate

    @pyqtProperty(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._state in {ContentState.WAITING_NETWORK, ContentState.FETCHING}

    @pyqtProperty(bool, notify=interruptChanged)
    def interruptActive(self) -> bool:
        return self._overlay.active

    @pyqtProperty(str, notify=interruptChanged)
    def interruptTitle(self) -> str:
        return self._overlay.title

    @pyqtProperty(str, notify=interruptChanged)
    def interruptMessage(self) -> str:
        return self._overlay.message

    @pyqtProperty(bool, notify=interruptChanged)
    def interruptInverted(self) -> bool:
        return self._overlay.inverted

    def _set_status(self, value: str) -> None:
        value = str(value)
        if value != self._status:
            self._status = value
            self.statusChanged.emit()

    def setExternalStatus(
        self, value: str, state: Optional[str] = None, *, detail: Optional[str] = None
    ) -> None:
        self._set_status(value)
        if state is not None:
            if detail is None and state in {"error", "offline", "wrong_device"}:
                detail = value
            self._set_presentation_state(state, detail or "")

    def _set_failure(
        self, state: PresentationState, detail: str, prefix: str = ""
    ) -> None:
        self._set_status(prefix + detail)
        self._set_presentation_state(state, detail)

    def _set_presentation_state(self, value: str, detail: str = "") -> None:
        state = PresentationState(value)
        if (state, detail) != (self._presentation_state, self._presentation_detail):
            self._presentation_state = state
            self._presentation_detail = detail
            self.presentationStateChanged.emit()

    @property
    def state(self) -> ContentState:
        return self._state

    def _transition(
        self, state: ContentState, *, delay_ms: Optional[int] = None
    ) -> None:
        """Leave the old state's timers and context before publishing the new state."""
        if state is self._state and delay_ms is None:
            return
        if self._state is ContentState.CLOSED:
            raise RuntimeError("Content is closed")
        was_busy = self.busy
        self._timer.stop()
        self._network_ready_timer.stop()
        if state is not ContentState.PAUSED:
            self._paused_refresh = None
        self._state = state
        if delay_ms is not None:
            self._timer.start(max(1, delay_ms))
        elif state is ContentState.WAITING_NETWORK:
            self._network_ready_timer.start()
        if was_busy != self.busy:
            self.busyChanged.emit()
        self.stateChanged.emit()

    def _set_refresh_rate(self, seconds: int) -> None:
        seconds = max(1, min(86400, int(seconds)))
        if seconds != self._refresh_rate:
            self._refresh_rate = seconds
            self.refreshRateChanged.emit()

    def _set_image(
        self, path: Path, presentation: str, *, identify: bool = False
    ) -> None:
        source = QUrl.fromLocalFile(str(path.resolve())).toString()
        had_content = self.hasContent
        presentation_changed = presentation != self._image_presentation
        if identify and not self._showing_identify and had_content:
            self._dashboard_before_identify = (
                Path(QUrl(self._image_source).toLocalFile()),
                self._image_presentation,
            )
        elif not identify:
            self._dashboard_before_identify = None
        self._image_source = source
        self._showing_identify = identify
        self._image_presentation = presentation
        self._image_revision += 1
        self.imageSourceChanged.emit()
        self.imageRevisionChanged.emit()
        if presentation_changed:
            self.imagePresentationChanged.emit()
        if had_content != self.hasContent:
            self.hasContentChanged.emit()

    def _clear_image(self) -> None:
        self._displayed_push_sequence = 0
        if self._image_source:
            self._image_source = ""
            self._showing_identify = False
            self._dashboard_before_identify = None
            self._image_revision += 1
            self.imageSourceChanged.emit()
            self.imageRevisionChanged.emit()
            self.hasContentChanged.emit()

    def start(self) -> None:
        if self._state is ContentState.STOPPED:
            self.refresh()

    @pyqtSlot(str)
    def setMode(self, mode: str) -> None:
        if self._state is ContentState.CLOSED:
            return
        requested = ContentMode(mode)
        if requested == self._mode:
            self.refresh()
            return
        self.config.set("content_source", requested.value)
        self._restart_mode(requested)

    @pyqtSlot()
    def reloadConfig(self, *, clear_image: bool = False) -> None:
        if self._state is ContentState.CLOSED:
            return
        self._local_images.reset()
        self._restart_mode(
            ContentMode(self.config.content_source), clear_image=clear_image
        )

    def settings_changed(self, changed: set[str]) -> None:
        if self._state is ContentState.CLOSED:
            return
        local_directory = "local_image_dir" in changed
        if local_directory or "local_image_shuffle" in changed:
            self._local_images.reset()
        mode = ContentMode(self.config.content_source)
        new_credentials = mode in {ContentMode.TRMNL, ContentMode.INTERRUPT} and bool(
            CREDENTIAL_KEYS & changed
        )
        if mode != self._mode or new_credentials:
            self._restart_mode(mode, clear_image=new_credentials)
            return
        if mode is ContentMode.LOCAL_IMAGES and local_directory:
            self.refresh()
            return
        scheduled = self._paused_refresh.state if self._paused_refresh else self._state
        if scheduled is ContentState.RETRY_SCHEDULED and "retry_interval" in changed:
            self._schedule_retry()
        elif (
            mode is ContentMode.LOCAL_IMAGES
            and scheduled is ContentState.SCHEDULED
            and "local_image_refresh_rate" in changed
        ):
            self._set_refresh_rate(self.config.local_image_refresh_rate)
            self._schedule(self._refresh_rate)

    def _restart_mode(
        self, requested: ContentMode, *, clear_image: bool = False
    ) -> None:
        previous = self._mode
        self._stop_current_mode()
        self._mode = requested
        if requested != previous:
            self.modeChanged.emit()
        if clear_image or not {previous, requested}.issubset(
            {ContentMode.TRMNL, ContentMode.INTERRUPT}
        ):
            self._clear_image()
        self.refresh()

    def _store_friendly_id(self, friendly_id: str) -> bool:
        if not friendly_id:
            return False
        if friendly_id == self.config.friendly_id:
            return True
        try:
            self.config.set("friendly_id", friendly_id)
        except (OSError, TypeError, ValueError):
            LOGGER.exception("could not persist TRMNL friendly ID")
            return False
        self.friendlyIdChanged.emit()
        return True

    def _accept_setup_identity(
        self, identity: SetupIdentity
    ) -> Optional[DisplayFetchFailure]:
        if identity.friendly_id.casefold() != self.config.friendly_id.casefold():
            return DisplayFetchFailure(
                "wrong_device",
                "This MAC address is linked to a different TRMNL device.",
            )
        if not identity.api_key:
            return DisplayFetchFailure(
                "error", "TRMNL setup returned no device API key"
            )
        try:
            self.config.update(
                {"friendly_id": identity.friendly_id, "api_key": identity.api_key}
            )
        except (OSError, ValueError):
            return DisplayFetchFailure("error", "TRMNL credentials could not be saved")
        self.friendlyIdChanged.emit()
        return None

    def _stop_current_mode(self) -> None:
        self._generation += 1
        self._transition(ContentState.STOPPED)
        self.dismissInterrupt()

    @pyqtSlot()
    def refresh(self) -> None:
        if self._state is ContentState.CLOSED:
            return
        if self.busy:
            self._consume_latest_interrupt()
            return
        self._transition(ContentState.IDLE)
        if self._mode in {ContentMode.TRMNL, ContentMode.INTERRUPT}:
            self._refresh_trmnl()
        elif self._mode is ContentMode.LOCAL_IMAGES:
            self._refresh_local_images()
        else:
            self._refresh_http_push()

    def reset_network_after_sleep(self) -> None:
        self._network.reset_connections()

    def pause_refresh(self) -> Optional[RefreshDeadline]:
        """Transfer a scheduled refresh to power; only this exact token can resume it."""
        if self._state not in {ContentState.SCHEDULED, ContentState.RETRY_SCHEDULED}:
            return None
        self._paused_refresh = RefreshDeadline(
            self._generation, max(0, self._timer.remainingTime()), self._state
        )
        self._transition(ContentState.PAUSED)
        return self._paused_refresh

    def resume_refresh(
        self,
        token: Optional[RefreshDeadline],
        *,
        remaining_ms: Optional[int] = None,
        refresh: bool = False,
    ) -> bool:
        if not self.refresh_paused(token):
            return False
        remaining = token.remaining_ms if remaining_ms is None else remaining_ms
        if refresh or remaining <= 0:
            self.refresh()
        else:
            self._transition(token.state, delay_ms=remaining)
        return True

    def refresh_paused(self, token: Optional[RefreshDeadline]) -> bool:
        return (
            self._state is ContentState.PAUSED
            and token is not None
            and token is self._paused_refresh
            and token.generation == self._generation
        )

    def _schedule(self, seconds: int) -> None:
        self._transition(
            ContentState.SCHEDULED, delay_ms=max(1, min(86400, seconds)) * 1000
        )

    def _schedule_retry(self) -> None:
        self._transition(
            ContentState.RETRY_SCHEDULED, delay_ms=self.config.retry_interval * 1000
        )

    @pyqtSlot()
    def identify(self) -> None:
        if (
            self._state is not ContentState.CLOSED
            and self.config.identify_available
            and not (self.busy and self._identifying)
        ):
            self._refresh_trmnl(identify=True)

    def _refresh_trmnl(self, *, identify: bool = False) -> None:
        if self._showing_identify and not identify:
            dashboard = self._dashboard_before_identify
            if dashboard and dashboard[0].is_file():
                self._set_image(*dashboard)
            else:
                self._clear_image()
        access = self.config.trmnl_access
        if not access.configured:
            self._set_status(access.value + ".")
            self._set_presentation_state(PresentationState.EMPTY)
            self._consume_latest_interrupt()
            return
        self._generation += 1
        self._identifying = identify
        self._set_presentation_state(PresentationState.LOADING)
        self._network_ready_deadline = (
            time.monotonic() + self._NETWORK_READY_TIMEOUT_SECONDS
        )
        self._transition(ContentState.WAITING_NETWORK)
        self._poll_network_ready()
        self._consume_latest_interrupt()

    def _consume_latest_interrupt(self) -> None:
        if self._mode is not ContentMode.INTERRUPT:
            return
        latest_interrupt = self._inbox.latest_interrupt()
        if latest_interrupt is not None:
            self._receive_interrupt(latest_interrupt)

    @pyqtSlot()
    def _network_connection_changed(self) -> None:
        if self._state is ContentState.WAITING_NETWORK:
            self._poll_network_ready()
        elif (
            self._state is ContentState.RETRY_SCHEDULED
            and self._mode in {ContentMode.TRMNL, ContentMode.INTERRUPT}
            and self._presentation_state is PresentationState.OFFLINE
            and self.wifi.connected
        ):
            LOGGER.info(
                "Wi-Fi became ready after an offline result; retrying content now"
            )
            self.refresh()

    @pyqtSlot()
    def _poll_network_ready(self) -> None:
        if self._state is not ContentState.WAITING_NETWORK:
            return
        if self.wifi is None or self.wifi.connected:
            mac = self.device.mac_address()
            # The PW1 driver publishes wlan0 before its ready event installs the MAC.
            if mac and mac != "00:00:00:00:00:00":
                self._submit_network_request(mac)
                return
        if time.monotonic() >= self._network_ready_deadline:
            self._set_failure(
                PresentationState.OFFLINE,
                "Wi-Fi did not become ready",
                "Display offline: ",
            )
            self._schedule_retry()
        else:
            self._set_status("Waiting for Wi-Fi. Connect in Network settings.")

    def _submit_network_request(self, mac: str) -> None:
        base = self.config.base_url.rstrip("/") + "/"
        self._transition(ContentState.FETCHING)
        headers = display_headers(self.config, self.device, self.wifi, mac)
        if self.config.trmnl_access is TrmnlAccess.PROVISION:
            self._set_status("Checking TRMNL device registration.")
            self._network.provision(
                self._generation, urljoin(base, "api/setup"), headers
            )
            return
        if self._identifying:
            LOGGER.info("Requesting the TRMNL identification image")
            headers[SPECIAL_FUNCTION_HEADER] = "identify"
            self._set_status("Requesting identification image.")
        else:
            self._set_status("TRMNL content request active.")
        self._network.fetch_display(
            self._generation,
            urljoin(base, "api/display"),
            headers,
            "" if self.config.friendly_id else urljoin(base, "api/setup"),
        )

    @pyqtSlot(int, object)
    def _network_result(self, generation: int, outcome: object) -> None:
        if self._state is not ContentState.FETCHING or generation != self._generation:
            return
        if isinstance(outcome, DisplayFetchResult):
            self._display_received(outcome)
        elif isinstance(outcome, SetupIdentity):
            failure = self._accept_setup_identity(outcome)
            if failure is None:
                self._transition(ContentState.IDLE)
                self.refresh()
            else:
                self._request_failed(failure)
        elif isinstance(outcome, DisplayFetchFailure):
            self._request_failed(outcome)
        else:
            self._request_failed(DisplayFetchFailure("error", "invalid worker result"))

    def _request_failed(self, failure: DisplayFetchFailure) -> None:
        state = PresentationState(failure.presentation_state)
        if state in {PresentationState.PAIRING, PresentationState.WRONG_DEVICE}:
            self._set_failure(state, failure.detail)
            self._transition(ContentState.IDLE)
            return
        LOGGER.warning(
            "TRMNL %s request failed state=%s detail=%s, dashboard retry in %ss",
            "Identify" if self._identifying else "dashboard",
            state.value,
            failure.detail,
            self.config.retry_interval,
        )
        prefix = (
            "Display offline: "
            if state is PresentationState.OFFLINE
            else "Display error: "
        )
        self._set_failure(state, failure.detail, prefix)
        self._schedule_retry()

    def _display_received(self, outcome: DisplayFetchResult) -> None:
        if outcome.friendly_id and not self._store_friendly_id(outcome.friendly_id):
            LOGGER.warning("content fetched but TRMNL friendly ID was not saved")
        if self._identifying:
            LOGGER.info("TRMNL identification image received")
        else:
            LOGGER.info(
                "TRMNL dashboard received, server refresh interval %ss",
                outcome.refresh_rate,
            )
            self._set_identify_assigned(outcome.special_function == "identify")
        if outcome.refresh_rate is not None:
            self._set_refresh_rate(outcome.refresh_rate)
        expected_size = logical_display_size(self.device, self.config.rotation)
        presentation = (
            "pixel_exact"
            if (outcome.width, outcome.height) == expected_size
            else "aspect_fit"
        )
        if self._identifying or not self._overlay.active:
            self._set_image(outcome.path, presentation, identify=self._identifying)
        self._set_status("Content updated.")
        self._set_presentation_state(PresentationState.READY)
        self._schedule(self._next_display_interval(outcome.special_function))

    def _set_identify_assigned(self, assigned: bool) -> None:
        if assigned == self.config.get("identify_assigned"):
            return
        try:
            self.config.set("identify_assigned", assigned)
        except OSError:
            LOGGER.warning("Could not save TRMNL Identify assignment")
            return
        LOGGER.info("Identify menu action %s", "enabled" if assigned else "removed")
        self.identifyAssignedChanged.emit()

    def _next_display_interval(self, special_function: str) -> int:
        if self._mode is ContentMode.TRMNL and special_function in {"sleep", "suspend"}:
            return SPECIAL_FUNCTION_SLEEP_SECONDS
        if special_function not in {"", "none", "null", "identify"}:
            LOGGER.info(
                "unsupported TRMNL special_function=%r ignored", special_function
            )
        return self._refresh_rate or self.config.retry_interval

    def _refresh_local_images(self) -> None:
        directory = self._local_images.directory()
        last_error = None
        for path in self._local_images.candidates(directory):
            try:
                validate_image_bytes(path.read_bytes())
            except (OSError, ImageValidationError) as error:
                last_error = str(error)
                continue
            self._set_image(path, "aspect_fit")
            self._set_status("Local image: " + path.name)
            self._set_presentation_state(PresentationState.READY)
            refresh_rate = self.config.local_image_refresh_rate
            self._set_refresh_rate(refresh_rate)
            self._schedule(refresh_rate)
            return
        self._clear_image()
        if last_error is None:
            self._set_status(
                f"No local images: {directory}"
                if directory
                else "Local image directory is not configured."
            )
            self._set_presentation_state(PresentationState.EMPTY)
        else:
            self._set_failure(
                PresentationState.ERROR,
                last_error or "no decodable images",
                "Local image error: ",
            )
        self._schedule_retry()

    def _refresh_http_push(self) -> None:
        if (
            self._state is ContentState.CLOSED
            or self._mode is not ContentMode.HTTP_PUSH
        ):
            return
        latest = self._inbox.latest_image()
        if latest is not None:
            if latest.sequence != self._displayed_push_sequence:
                self._display_push(latest)
            return
        self._clear_image()
        self._set_status("No pushed image. Send POST /push/image.")
        self._set_presentation_state(PresentationState.EMPTY)

    def publishPushImage(
        self,
        image_bytes: bytes,
        *,
        filename: str = "",
        content_type: str = "",
    ) -> PushImage:
        item = self._inbox.publish_image(
            image_bytes, filename=filename, content_type=content_type
        )
        self._pushPublished.emit()
        return item

    def _display_push(self, item: PushImage) -> None:
        try:
            destination = self._push_images.write(item)
        except OSError:
            self._set_failure(
                PresentationState.ERROR, "Image could not be displayed.", "Push error: "
            )
            return
        self._displayed_push_sequence = item.sequence
        self._set_image(destination, "aspect_fit")
        self._set_status(f"Pushed image #{item.sequence}.")
        self._set_presentation_state(PresentationState.READY)

    def publishInterrupt(
        self,
        message: str,
        *,
        title: str = "",
        expires_in: Optional[float] = None,
        invert: bool = False,
    ) -> InterruptMessage:
        item = self._inbox.publish_interrupt(
            message,
            title=title,
            expires_in=expires_in,
            invert=invert,
        )
        self._interruptPublished.emit(item)
        return item

    @pyqtSlot(object)
    def _receive_interrupt(self, item: object) -> None:
        if (
            self._state is not ContentState.CLOSED
            and self._mode is ContentMode.INTERRUPT
            and isinstance(item, InterruptMessage)
        ):
            self._overlay.receive(item)

    @pyqtSlot(result=bool)
    def dismissInterrupt(self) -> bool:
        return self._overlay.dismiss()

    @pyqtSlot()
    def close(self) -> None:
        if self._state is ContentState.CLOSED:
            return
        self._stop_current_mode()
        self._transition(ContentState.CLOSED)
        self._network.close()
        self._push_images.close()
