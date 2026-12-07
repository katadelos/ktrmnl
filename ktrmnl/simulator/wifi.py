from __future__ import annotations

from contextlib import nullcontext
from enum import Enum, IntEnum
from types import SimpleNamespace


class Security(IntEnum):
    OPEN = 0
    WPA_PSK = 1
    SAE = 2


class Link(Enum):
    OFF = "off"
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"


class SimulatorRadio:
    """In-memory firmware operations used by the regular Wi-Fi worker."""

    _points = (
        SimpleNamespace(ssid="TRMNL Wi-Fi", signal_dbm=-48, security=Security.WPA_PSK),
        SimpleNamespace(ssid="Kindle Guest", signal_dbm=-67, security=Security.OPEN),
        SimpleNamespace(ssid="Reader Lab", signal_dbm=-79, security=Security.WPA_PSK),
    )

    def __init__(self, device, initial_ssid):
        self.device = device
        self._ssid = initial_ssid if self.get_wifi() else ""
        self._profiles = {
            "sim-"
            + point.ssid: SimpleNamespace(
                id="sim-" + point.ssid, ssid=point.ssid, security=point.security
            )
            for point in self._points
            if point.ssid == initial_ssid
        }

    def new_device(self):
        return nullcontext(self)

    @staticmethod
    def wifi_profile_types():
        return SimpleNamespace, Security

    def get_wifi(self):
        return self.device.radio()["powered"]

    def set_wifi(self, powered):
        self.device.set_radio_powered(powered)
        if not powered:
            self._ssid = ""

    def get_wifi_status(self):
        state = Link.DISCONNECTED if self.get_wifi() else Link.OFF
        signal = None
        if self._ssid:
            state = Link.CONNECTED
            signal = next(
                (p.signal_dbm for p in self._points if p.ssid == self._ssid), -48
            )
        return SimpleNamespace(
            state=state,
            ssid=self._ssid,
            signal_dbm=signal,
            address="192.168.1.42" if self._ssid else "",
        )

    def wifi_scan(self):
        return self._points

    def wifi_list_networks(self):
        return list(self._profiles.values())

    def get_wifi_capabilities(self):
        return SimpleNamespace(security_write=sum(1 << kind for kind in Security))

    def wifi_add_network(self, config):
        return self.wifi_update_network("sim-" + config.ssid, config)

    def wifi_update_network(self, identifier, config):
        if (
            config.security != Security.OPEN
            and not 8 <= len(config.password or "") <= 64
        ):
            raise ValueError("The Wi-Fi password must contain 8 to 64 characters.")
        self._profiles[identifier] = SimpleNamespace(
            id=identifier, ssid=config.ssid, security=config.security
        )
        return SimpleNamespace(network_id=identifier)

    def wifi_connect(self, identifier, **_options):
        self._ssid = self._profiles[identifier].ssid
