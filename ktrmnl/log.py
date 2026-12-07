"""Application logging to stderr."""

from __future__ import annotations

import faulthandler
import logging
import os
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "ktrmnl"


class _CrashLog(RotatingFileHandler):
    """Complete the current record on disk before returning to device code."""

    def flush(self):
        super().flush()
        if self.stream is not None:
            os.fsync(self.stream.fileno())


def configure(runtime: str = "device") -> logging.Logger:
    """Configure process-wide application logging once.

    Messages go to stderr. ``KTRMNL_LOG_LEVEL`` selects the logging level;
    use ``DEBUG`` for detailed content and network diagnostics.
    """

    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger

    level_name = os.environ.get("KTRMNL_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    capture = os.environ.get("KTRMNL_DIAGNOSTICS_DIR")
    if capture and runtime == "device":
        directory = Path(capture)
        directory.mkdir(parents=True, exist_ok=True)
        journal = _CrashLog(
            directory / f"{runtime}.log", maxBytes=131072, backupCount=1
        )
        journal.setFormatter(
            logging.Formatter(
                "%(asctime)s pid=%(process)d %(threadName)s %(name)s %(message)s"
            )
        )
        logger.addHandler(journal)
        # Keep the descriptor open until process exit. A fatal signal bypasses logging.
        fd = os.open(
            directory / f"{runtime}.fault",
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_SYNC,
            0o600,
        )
        faulthandler.enable(fd, all_threads=True)
        faulthandler.register(signal.SIGUSR1, fd, all_threads=True)
    elif runtime == "device":
        faulthandler.enable()

    logging.captureWarnings(True)
    logger.info("logging initialized runtime=%s level=%s", runtime, level_name)
    return logger
