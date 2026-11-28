"""Tribunal test suite package."""

from __future__ import annotations

import sys
from pathlib import Path

_NANOMATE_ROOT = Path(__file__).resolve().parents[2]
_CORE_DIR = _NANOMATE_ROOT / "nanobot_core"

for _p in (_NANOMATE_ROOT, _CORE_DIR):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
