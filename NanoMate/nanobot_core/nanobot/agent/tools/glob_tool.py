import os
from pathlib import Path
from typing import Any
from nanobot.agent.tools.filesystem import _FsTool

class GlobFilesTool(_FsTool):
    """Tool to search for files matching a glob pattern recursively."""

    _IGNORE_DIRS = {
        ".git", "node_modules", "__pycache__", ".venv", "venv",
        "dist", "build", ".tox", ".mypy_cache", ".pytest_cache",
        ".ruff_cache", ".coverage", "htmlcov",
    }

    @property
    def name(self) -> str:
        return "glob_files"

    @property
    def description(self) -> str:
        return (
            "Find files matching a glob pattern (e.g. '**/*.tsx') recursively. "
            "Excludes common build, dependency, and configuration directories (.git, node_modules, etc.)."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "The glob pattern to search for (e.g. 'src/**/*.py' or '**/*.tsx').",
                },
                "path": {
                    "type": "string",
                    "description": "The absolute or relative directory path to search in (defaults to workspace root).",
                }
            },
            "required": ["pattern"],
        }

    async def execute(self, pattern: str, path: str | None = None, **kwargs: Any) -> str:
        try:
            search_path = path or str(self._workspace or os.getcwd())
            dp = self._resolve(search_path)

            if not dp.exists():
                return f"Error: Directory not found: {search_path}"
            if not dp.is_dir():
                return f"Error: Not a directory: {search_path}"

            matched_files = []
            count = 0
            cap = 500

            # Perform glob matching
            for item in sorted(dp.glob(pattern)):
                # Ignore noise files and directories
                try:
                    rel_parts = item.relative_to(dp).parts
                except ValueError:
                    continue
                if any(part in self._IGNORE_DIRS for part in rel_parts):
                    continue

                if item.is_file():
                    count += 1
                    if len(matched_files) < cap:
                        matched_files.append(str(item.relative_to(dp)))

            if not matched_files:
                return f"No files matched pattern '{pattern}' in directory '{search_path}'."

            result = "\n".join(matched_files)
            if count > cap:
                result += f"\n\n(truncated, showing first {cap} of {count} matches)"
            return result
        except PermissionError as e:
            return f"Error: {e}"
        except Exception as e:
            return f"Error globbing files: {e}"
