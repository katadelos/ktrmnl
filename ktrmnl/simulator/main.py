from __future__ import annotations

import logging
import os
import secrets
import sys
from pathlib import Path
from typing import Optional, Sequence

from PyQt5.QtCore import (
    QLockFile,
    QSettings,
    QStandardPaths,
    Qt,
    QTimer,
)
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import QApplication

from ktrmnl.app.controller import KtrmnlController
from ktrmnl.app.runtime import (
    ApplicationDependencies,
    ApplicationOptions,
    ApplicationRuntime,
)
from ktrmnl.config.store import KtrmnlConfig
from ktrmnl.content.controller import ContentController
from ktrmnl.i18n import TranslationManager
from ktrmnl.log import configure as configure_logging
from ktrmnl.network.push import PushWebServer
from ktrmnl.network.wifi import WifiManager
from ktrmnl.resources import RESOURCE_ROOT
from ktrmnl.simulator.backends import (
    SimulatorDevice,
    SimulatorDisplayBackend,
    SimulatorInputBackend,
)
from ktrmnl.simulator.backends import (
    logical_size as display_size_for_rotation,
)
from ktrmnl.simulator.controls import SimulatorControls
from ktrmnl.simulator.headless import HeadlessController
from ktrmnl.simulator.options import parse_args
from ktrmnl.simulator.preview import (
    QmlWatcher,
    ScreenshotController,
    prepare_scenario,
)
from ktrmnl.simulator.wifi import SimulatorRadio

LOGGER = logging.getLogger("ktrmnl.simulator")


def simulator_mac() -> str:
    user_data = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
    data_dir = Path(user_data) / "ktrmnl"
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(data_dir / "simulator-init.lock"))
    if not lock.tryLock(5000):
        raise OSError("Could not lock the simulator identity")
    try:
        settings = QSettings(str(data_dir / "simulator.ini"), QSettings.IniFormat)
        address = settings.value("mac_address", type=str)
        if not address:
            address = (b"\x02" + secrets.token_bytes(5)).hex(":").upper()
            settings.setValue("mac_address", address)
            settings.sync()
        if settings.status() != QSettings.NoError:
            raise OSError("Could not access the simulator Wi-Fi MAC address")
        return address
    finally:
        lock.unlock()


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.headless or args.screenshot:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    configure_logging(runtime="simulator")

    config_path = Path(args.config)
    config = KtrmnlConfig(
        config_path,
        defaults={
            "local_image_dir": str(Path.home() / "Pictures" / "ktrmnl"),
        },
    )
    if args.rotation is not None:
        config.set("rotation", args.rotation, persist=False)
    native_size = (
        (args.width, args.height) if args.width is not None else args.display_size
    )
    logical_size = display_size_for_rotation(native_size, config.rotation)

    QGuiApplication.setAttribute(Qt.AA_SynthesizeMouseForUnhandledTouchEvents, True)
    application = QApplication(sys.argv[:1])
    application.setApplicationName("ktrmnl-sim")
    application.setOrganizationName("ktrmnl")
    translator = TranslationManager(config, parent=application)
    if args.watch or args.headless or args.screenshot:
        application.setQuitOnLastWindowClosed(False)
    show_scenario = prepare_scenario(args.scenario, config, logical_size)
    if args.mode:
        config.set("content_source", args.mode, persist=False)
    LOGGER.info(
        "starting host runtime config=%s mode=%s size=%sx%s headless=%s screenshot=%s",
        config.path,
        config.content_source,
        logical_size[0],
        logical_size[1],
        bool(args.headless),
        args.screenshot or "none",
    )

    device = SimulatorDevice(
        mac_address=simulator_mac(),
        display_size=native_size,
        battery_percent=args.battery_percent,
        battery_status=args.battery_status,
        radio_powered=not args.radio_off,
        board=args.fake_board,
        model=args.fake_model,
    )
    display = SimulatorDisplayBackend(native_size, config.rotation, application)
    radio = SimulatorRadio(device, args.wifi_ssid)
    wifi = WifiManager(config, radio, application)
    if radio.get_wifi():
        wifi.scan()
    content = ContentController(
        config,
        device,
        wifi=wifi,
        cache_dir=config.path.parent / "cache",
        parent=application,
    )
    controller = KtrmnlController(
        config=config,
        hal=device,
        wifi=wifi,
        content=content,
        display=display,
        menu_path=RESOURCE_ROOT / "menu.json",
        show_exit_item=True,
        initial_first_run=bool(args.first_run),
        translator=translator,
        parent=application,
    )
    simulator_controls = SimulatorControls(
        config, device, display, controller, wifi, application
    )
    if show_scenario is not None:
        show_scenario(content)
    input_backend = SimulatorInputBackend(application)
    push_server = PushWebServer(
        config,
        controller,
        wifi,
        host="127.0.0.1",
        public_host="127.0.0.1",
        port=max(1, min(65535, int(args.push_port))),
    )
    screenshot_controller = ScreenshotController(application)
    screenshot_path = ""
    if args.screenshot:
        resolved = args.screenshot.resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        screenshot_path = str(resolved)

    runtime = ApplicationRuntime(
        application,
        ApplicationDependencies(
            config=config,
            device=device,
            wifi=wifi,
            content=content,
            display=display,
            input_backend=input_backend,
            controller=controller,
            push_server=push_server,
        ),
        ApplicationOptions(
            qml_path=RESOURCE_ROOT / "qml" / "SimulatorMain.qml",
            display_size=logical_size,
            family=args.family,
            initial_menu_open=bool(args.menu),
            initial_menu_page=args.menu_page,
            context_properties={
                "runtimeIsHeadless": bool(args.headless),
                "runtimeScreenshotPath": screenshot_path,
                "runtimeInitialEditSetting": str(args.edit_setting or ""),
                "i18n": translator,
                "screenshotController": screenshot_controller,
                "simulatorDisplay": display,
                "simulatorControls": simulator_controls,
                "runtimeSimulatorPanelEnabled": bool(args.controls)
                or (not args.headless and not bool(args.screenshot)),
                "runtimeInitialSimulatorPanelOpen": bool(args.controls),
            },
        ),
    )
    if not runtime.load():
        runtime.close()
        return 1

    watcher = None
    if args.watch:
        watcher = QmlWatcher(
            runtime,
            (RESOURCE_ROOT / "qml", RESOURCE_ROOT / "menu.json"),
            application,
        )

    headless_controller = None
    if args.headless and not args.screenshot:
        headless_controller = HeadlessController(
            runtime.engine, controller, content, display, device, application
        )
        QTimer.singleShot(0, headless_controller.ready)

    # Keep Python references alive for the complete Qt event loop.
    application._ktrmnl_watcher = watcher  # type: ignore[attr-defined]
    application._ktrmnl_headless = headless_controller  # type: ignore[attr-defined]
    return int(application.exec_())
