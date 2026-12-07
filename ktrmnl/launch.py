"""Translate ktrmnl's saved display preference into a reader-session launch."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from ktrmnl.config.store import configured_qt_backend, device_config_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--family", required=True, choices=("kindle", "kobo"))
    parser.add_argument("--config", type=Path, default=device_config_path())
    args, arguments = parser.parse_known_args(sys.argv[1:] if argv is None else argv)
    try:
        backend = configured_qt_backend(args.config)
        if backend == "auto":
            os.environ.pop("QT_QPA_PLATFORM", None)
        else:
            os.environ["QT_QPA_PLATFORM"] = {"x11": "xcb", "framebuffer": "ereader"}[
                backend
            ]

        os.execvp(
            "reader-session",
            [
                "reader-session",
                sys.executable,
                "-m",
                "ktrmnl.device",
                "--family",
                args.family,
                "--config",
                str(args.config),
                *arguments,
            ],
        )
    except (OSError, ValueError) as error:
        print(f"ktrmnl: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
