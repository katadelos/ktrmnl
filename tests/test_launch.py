from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ktrmnl import launch
from ktrmnl.config.store import configured_qt_backend


class LaunchTests(unittest.TestCase):
    def test_reader_session_launch_with_saved_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            for backend, platform in (
                ("auto", None),
                ("framebuffer", "ereader"),
                ("x11", "xcb"),
            ):
                with (
                    self.subTest(backend=backend),
                    patch.dict(
                        os.environ,
                        {"KTRMNL_CONFIG": str(path), "QT_QPA_PLATFORM": "offscreen"},
                    ),
                    patch.object(os, "execvp", side_effect=SystemExit) as execute,
                ):
                    path.write_text(json.dumps({"qt_backend": backend}))
                    with self.assertRaises(SystemExit):
                        launch.main(["--family", "kindle", "--menu"])
                    self.assertEqual(os.environ.get("QT_QPA_PLATFORM"), platform)
                    execute.assert_called_once_with(
                        "reader-session",
                        [
                            "reader-session",
                            sys.executable,
                            "-m",
                            "ktrmnl.device",
                            "--family",
                            "kindle",
                            "--config",
                            str(path),
                            "--menu",
                        ],
                    )

    def test_invalid_explicit_config_stops_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text('{"qt_backend":"invalid"}')
            with (
                patch.dict(
                    os.environ, {"KTRMNL_CONFIG": str(path.with_name("missing.json"))}
                ),
                patch.object(os, "execvp") as execute,
                contextlib.redirect_stderr(io.StringIO()) as error,
            ):
                self.assertEqual(
                    launch.main(["--family", "kobo", "--config", str(path)]), 2
                )
                self.assertIn("qt_backend", error.getvalue())
                execute.assert_not_called()

    def test_missing_setting_is_automatic_but_invalid_setting_is_an_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            self.assertEqual(configured_qt_backend(path), "auto")
            path.write_text("{}")
            self.assertEqual(configured_qt_backend(path), "auto")
            path.write_text('{"qt_backend":"invalid"}')
            with self.assertRaisesRegex(ValueError, "qt_backend"):
                configured_qt_backend(path)


if __name__ == "__main__":
    unittest.main()
