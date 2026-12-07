from __future__ import annotations

import errno
import hashlib
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, Mapping, Optional, Union
from urllib.parse import urljoin

import requests
from PyQt5.QtCore import QObject, pyqtSignal

from ktrmnl import __version__
from ktrmnl.config.validation import validate_friendly_id
from ktrmnl.content.images import (
    ImageValidationError,
    logical_display_size,
    validate_image_bytes,
)

LOGGER = logging.getLogger("ktrmnl.content")
CONNECT_TIMEOUT_SECONDS = 3.05
READ_TIMEOUT_SECONDS = 15.0
SPECIAL_FUNCTION_HEADER = "Special-Function"
_REQUEST_NAMES = {"display": "TRMNL", "setup": "TRMNL setup", "image": "image"}


def _log_transport_error(operation: str, error: BaseException) -> None:
    """Log exception types and errno only; messages can contain URLs and secrets."""
    pending = [error]
    seen = set()
    causes = []
    while pending and len(seen) < 16:
        current = pending.pop()
        if not isinstance(current, BaseException) or id(current) in seen:
            continue
        seen.add(id(current))
        detail = type(current).__name__
        code = getattr(current, "errno", None)
        if type(code) is int:
            detail += f"(errno={code},{errno.errorcode.get(code, 'UNKNOWN')})"
        causes.append(detail)
        pending.extend(
            value
            for value in (
                current.__context__,
                current.__cause__,
                getattr(current, "reason", None),
                *current.args,
            )
            if isinstance(value, BaseException)
        )
    LOGGER.warning(
        "HTTP transport failure operation=%s causes=%s", operation, " -> ".join(causes)
    )


@dataclass(frozen=True)
class DisplayFetchResult:
    path: Path
    refresh_rate: Optional[int]
    special_function: str
    width: int
    height: int
    friendly_id: str = ""


@dataclass(frozen=True)
class DisplayFetchFailure:
    presentation_state: str
    detail: str


@dataclass(frozen=True)
class DisplayMetadata:
    image_url: str
    refresh_rate: Optional[int]
    special_function: str


@dataclass(frozen=True)
class SetupIdentity:
    friendly_id: str
    api_key: str = field(repr=False)


DisplayFetchOutcome = Union[DisplayFetchResult, DisplayFetchFailure]
MetadataOutcome = Union[DisplayMetadata, DisplayFetchFailure]
SetupIdentityOutcome = Union[SetupIdentity, DisplayFetchFailure]


def _image_url(payload: dict, base_url: str) -> str:
    image_url = payload.get("image_url")
    if not isinstance(image_url, str) or not image_url.strip():
        raise ValueError("TRMNL response has no valid image_url")
    try:
        return urljoin(base_url, image_url.strip())
    except ValueError:
        raise ValueError("TRMNL response has no valid image_url") from None


def _parse_identify(payload: dict, base_url: str) -> DisplayMetadata:
    if payload.get("status", 0) != 0 or payload.get("action") != "identify":
        raise ValueError("TRMNL did not confirm Identify")
    # Stock firmware keeps its normal refresh interval after Identify.
    return DisplayMetadata(_image_url(payload, base_url), None, "")


def _parse_dashboard(payload: dict, base_url: str) -> DisplayMetadata:
    image_url = _image_url(payload, base_url)
    refresh_value = payload.get("refresh_rate")
    try:
        refresh_rate = int(refresh_value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("TRMNL refresh_rate must be a positive integer") from None
    if isinstance(refresh_value, bool) or refresh_rate <= 0:
        raise ValueError("TRMNL refresh_rate must be a positive integer")

    special_function = payload.get("special_function")
    if special_function is None:
        special_function = ""
    if not isinstance(special_function, str):
        raise ValueError("TRMNL special_function must be a string")
    return DisplayMetadata(
        image_url, min(86400, refresh_rate), special_function.strip().lower()
    )


class WorkerState(Enum):
    OPEN = "open"
    CLOSING = "closing"
    CLOSED = "closed"


class RequestsWorker(QObject):
    """Single-worker requests.Session boundary for all outgoing HTTP."""

    resultReady = pyqtSignal(int, object)

    def __init__(
        self,
        cache_dir: Path,
        *,
        session: Optional[requests.Session] = None,
        connect_timeout: float = CONNECT_TIMEOUT_SECONDS,
        read_timeout: float = READ_TIMEOUT_SECONDS,
        parent=None,
    ):
        super().__init__(parent)
        self._cache_dir = Path(cache_dir)
        self._session = session or requests.Session()
        self._timeouts = (
            max(0.05, float(connect_timeout)),
            max(0.05, float(read_timeout)),
        )
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="ktrmnl-http"
        )
        self._lock = threading.Lock()
        self._state = WorkerState.OPEN

    def reset_connections(self) -> None:
        """Discard pre-suspend sockets before subsequent queued HTTP requests."""
        with self._lock:
            if self._state is WorkerState.OPEN:
                self._executor.submit(self._reset_connections)

    def _reset_connections(self) -> None:
        # Session.close clears adapter pools without losing session settings.
        self._session.close()
        LOGGER.info("HTTP connection pools reset after wake")

    def fetch_display(
        self,
        generation: int,
        display_url: str,
        headers: Mapping[str, str],
        setup_url: str = "",
    ) -> None:
        self._submit(
            generation, self._fetch_display, display_url, dict(headers), setup_url
        )

    def provision(
        self, generation: int, setup_url: str, headers: Mapping[str, str]
    ) -> None:
        self._submit(generation, self._fetch_setup_identity, setup_url, dict(headers))

    def _submit(self, generation, operation, *args) -> None:
        def run():
            # Reuse connections within a fetch, then drop them before the idle interval.
            with self._session:
                return operation(*args)

        with self._lock:
            if self._state is not WorkerState.OPEN:
                return
            future = self._executor.submit(run)
        future.add_done_callback(
            lambda completed: self._finished(generation, completed)
        )

    def _fetch_display(
        self,
        display_url: str,
        headers: Dict[str, str],
        setup_url: str = "",
    ) -> DisplayFetchOutcome:
        metadata = self._fetch_metadata(display_url, headers)
        if isinstance(metadata, DisplayFetchFailure):
            return metadata

        image_response = self._get("image", metadata.image_url)
        if isinstance(image_response, DisplayFetchFailure):
            return image_response

        data = image_response.content
        try:
            image_info = validate_image_bytes(data)
            destination = self._cache_image(data, image_info.suffix)
        except ImageValidationError as error:
            return DisplayFetchFailure(
                "error", "invalid downloaded image: " + str(error)
            )
        except OSError:
            return DisplayFetchFailure("error", "downloaded image could not be cached")
        friendly_id = ""
        if setup_url:
            identity = self._fetch_setup_identity(setup_url, headers)
            if isinstance(identity, SetupIdentity):
                friendly_id = identity.friendly_id
            else:
                LOGGER.warning(
                    "TRMNL friendly ID discovery failed after content fetch: %s",
                    identity.detail,
                )
        return DisplayFetchResult(
            path=destination,
            refresh_rate=metadata.refresh_rate,
            special_function=metadata.special_function,
            width=image_info.width,
            height=image_info.height,
            friendly_id=friendly_id,
        )

    def _fetch_setup_identity(
        self,
        setup_url: str,
        headers: Dict[str, str],
    ) -> SetupIdentityOutcome:
        identity_headers = {
            key: headers[key]
            for key in ("ID", "Model", "User-Agent")
            if key in headers and headers[key]
        }
        reply = self._get_json("setup", setup_url, identity_headers)
        if isinstance(reply, DisplayFetchFailure):
            return reply
        _, payload = reply
        status = payload.get("status")
        if status == 404:
            return DisplayFetchFailure("pairing", "Wi-Fi MAC address is not registered")
        if status not in (None, 200):
            return DisplayFetchFailure("error", "TRMNL declined the setup request")
        try:
            friendly_id = validate_friendly_id(payload.get("friendly_id"))
        except ValueError as error:
            return DisplayFetchFailure("error", str(error))
        if not friendly_id:
            return DisplayFetchFailure(
                "error", "TRMNL setup response has no valid friendly_id"
            )
        api_key = payload.get("api_key")
        return SetupIdentity(
            friendly_id, api_key.strip() if isinstance(api_key, str) else ""
        )

    def _fetch_metadata(
        self,
        display_url: str,
        headers: Dict[str, str],
    ) -> MetadataOutcome:
        reply = self._get_json("display", display_url, headers)
        if isinstance(reply, DisplayFetchFailure):
            return reply
        base_url, payload = reply
        try:
            if headers.get(SPECIAL_FUNCTION_HEADER) == "identify":
                return _parse_identify(payload, base_url)
            return _parse_dashboard(payload, base_url)
        except ValueError as error:
            return DisplayFetchFailure("error", str(error))

    def _get(
        self, operation: str, url: str, headers: Optional[Mapping[str, str]] = None
    ) -> Union[requests.Response, DisplayFetchFailure]:
        name = _REQUEST_NAMES[operation]
        action = "image download" if operation == "image" else f"{name} request"
        try:
            response = self._session.get(url, headers=headers, timeout=self._timeouts)
            response.raise_for_status()
            return response
        except requests.Timeout as error:
            _log_transport_error(operation, error)
            return DisplayFetchFailure("offline", f"{action} timed out")
        except requests.ConnectionError as error:
            _log_transport_error(operation, error)
            return DisplayFetchFailure("offline", f"{name} server is unreachable")
        except requests.HTTPError as error:
            status = getattr(error.response, "status_code", 0)
            return DisplayFetchFailure(
                "error", f"{name} server returned HTTP {status or 'error'}"
            )
        except requests.RequestException:
            return DisplayFetchFailure("error", f"{action} failed")

    def _get_json(
        self, operation: str, url: str, headers: Mapping[str, str]
    ) -> Union[tuple[str, dict], DisplayFetchFailure]:
        with self._lock:
            if self._state is not WorkerState.OPEN:
                return DisplayFetchFailure("error", "request was cancelled")
        response = self._get(operation, url, headers)
        if isinstance(response, DisplayFetchFailure):
            return response
        name = _REQUEST_NAMES[operation]
        try:
            payload = response.json()
        except (TypeError, ValueError):
            return DisplayFetchFailure("error", f"{name} response is not valid JSON")
        if not isinstance(payload, dict):
            return DisplayFetchFailure(
                "error", f"{name} response must be a JSON object"
            )
        return response.url, payload

    def _cache_image(self, data: bytes, suffix: str) -> Path:
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        destination = self._cache_dir / (hashlib.sha256(data).hexdigest() + suffix)
        if destination.exists():
            # Keep a reused dashboard among the recent images when Identify is fetched.
            destination.touch()
        else:
            temporary = destination.with_suffix(destination.suffix + ".tmp")
            temporary.write_bytes(data)
            temporary.replace(destination)
        self._prune_cache()
        return destination

    def _prune_cache(self) -> None:
        try:
            paths = sorted(
                self._cache_dir.iterdir(),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
            for path in paths[12:]:
                if path.is_file():
                    path.unlink()
        except OSError:
            return

    def _finished(self, generation: int, future: Future) -> None:
        try:
            outcome = future.result()
        except Exception:
            LOGGER.exception("unexpected outgoing HTTP worker failure")
            outcome = DisplayFetchFailure("error", "unexpected HTTP worker failure")
        self.resultReady.emit(generation, outcome)

    def close(self) -> None:
        with self._lock:
            if self._state is not WorkerState.OPEN:
                return
            self._state = WorkerState.CLOSING
            # Close is serialized after the only possible in-flight operation.
            self._executor.submit(self._close_session)
            self._executor.shutdown(wait=False)

    def _close_session(self) -> None:
        try:
            self._session.close()
        finally:
            with self._lock:
                self._state = WorkerState.CLOSED


def display_headers(config, device, wifi, mac: str) -> Dict[str, str]:
    try:
        battery = device.battery()
        battery_percent = (
            max(0, min(100, int(battery["percent"])))
            if battery.get("available")
            else None
        )
    except Exception:
        battery_percent = None
    width, height = logical_display_size(device, config.rotation)
    rssi = int(getattr(wifi, "signalStrength", 0) or 0)
    headers = {
        "access-token": config.api_key,
        "png-width": str(width),
        "png-height": str(height),
        "rssi": str(rssi),
        "ID": mac,
        "User-Agent": "ktrmnl/" + __version__,
    }
    if config.hosted_trmnl:
        headers.update(
            {"Model": "byod_custom", "Width": str(width), "Height": str(height)}
        )
        if battery_percent is not None:
            headers["Percent-Charged"] = str(battery_percent)
    if battery_percent is not None:
        headers["battery-percent"] = str(battery_percent)
    return headers
