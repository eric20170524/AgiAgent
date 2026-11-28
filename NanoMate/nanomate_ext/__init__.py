"""NanoMate extensions package."""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_nanobot_on_path() -> None:
    """Idempotently add NanoMate/nanobot_core to sys.path if needed."""
    root = Path(__file__).resolve().parent.parent
    core_dir = root / "nanobot_core"
    for candidate in (root, core_dir):
        if candidate.exists() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
