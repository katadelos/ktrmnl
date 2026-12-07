from __future__ import annotations

import random
from collections import deque
from pathlib import Path
from typing import Iterator, Optional

from ktrmnl.content.images import IMAGE_SUFFIXES


class LocalImages:
    """Track one pass through the configured image directory."""

    def __init__(self, config, random_source=None):
        self.config = config
        self._random = random_source or random.Random()
        self._last_path: Optional[Path] = None
        self.reset()

    def reset(self):
        self._snapshot: list[Path] = []
        self._remaining: deque[Path] = deque()

    def directory(self) -> Optional[Path]:
        configured = str(self.config.get("local_image_dir", "") or "").strip()
        return Path(configured) if configured else None

    @staticmethod
    def _paths(directory: Optional[Path]) -> list[Path]:
        if directory is None:
            return []
        try:
            return sorted(
                path
                for path in directory.iterdir()
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            )
        except OSError:
            return []

    def _new_order(self, paths: list[Path]) -> list[Path]:
        if not self.config.local_image_shuffle:
            return paths
        order = paths.copy()
        self._random.shuffle(order)
        if len(order) > 1 and order[0] == self._last_path:
            order[0], order[1] = order[1], order[0]
        return order

    def candidates(self, directory: Optional[Path]) -> Iterator[Path]:
        """Scan once and continue the playlist, trying each file at most once."""
        paths = self._paths(directory)
        if paths != self._snapshot:
            self._snapshot = paths
            self._remaining.clear()

        tried = set()
        while len(tried) < len(paths):
            if not self._remaining:
                self._remaining.extend(self._new_order(paths))
            path = self._remaining.popleft()
            if path not in tried:
                tried.add(path)
                self._last_path = path
                yield path
