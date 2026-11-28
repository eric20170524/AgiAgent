"""Prompt template loader for NanoMate Tribunal roles."""

from __future__ import annotations

import sys
from importlib import resources
from pathlib import Path
from typing import Any

PROMPT_NAMES: tuple[str, ...] = ("chair", "proposer", "critic", "steelman")


class _SafeFormatDict(dict):
    """Leave unmatched {placeholders} intact when formatting markdown templates."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _resolve_prompt_file(stem: str) -> Path | None:
    candidates: list[Path] = [
        Path(__file__).resolve().parent / f"{stem}.md",
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(
            Path(meipass) / "nanomate_ext" / "tribunal" / "prompts" / f"{stem}.md"
        )
    candidates.append(
        Path.cwd() / "nanomate_ext" / "tribunal" / "prompts" / f"{stem}.md"
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def list_prompts() -> list[str]:
    """Return available Tribunal prompt template names."""
    return list(PROMPT_NAMES)


def load_prompt(name: str, **variables: Any) -> str:
    """Load a Tribunal markdown prompt template from source or packaged bundle."""
    stem = name[:-3] if name.endswith(".md") else name
    stem = stem.strip().lower()

    text: str | None = None
    file_path = _resolve_prompt_file(stem)
    if file_path is not None:
        text = file_path.read_text(encoding="utf-8")
    else:
        try:
            pkg_file = resources.files(__package__).joinpath(f"{stem}.md")
            if pkg_file.is_file():
                text = pkg_file.read_text(encoding="utf-8")
        except Exception:
            text = None

    if text is None:
        raise FileNotFoundError(
            f"Tribunal prompt template '{name}' not found. Available: {list(PROMPT_NAMES)}"
        )

    if variables:
        return text.format_map(_SafeFormatDict(variables))
    return text
