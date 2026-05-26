import os
import re
from pathlib import Path
from typing import Any
from nanobot.agent.tools.filesystem import _FsTool, _resolve_path

class GrepSearchTool(_FsTool):
    """Tool to search for text or regular expression patterns across files in a directory."""

    _IGNORE_DIRS = {
        ".git", "node_modules", "__pycache__", ".venv", "venv",
        "dist", "build", ".tox", ".mypy_cache", ".pytest_cache",
        "node_modules", ".ruff_cache", ".coverage", "htmlcov",
    }
    
    # Do not grep text in typical binary or very large media extensions
    _IGNORE_EXTS = {
        ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".zip", ".tar", ".gz",
        ".pdf", ".exe", ".dll", ".so", ".dylib", ".woff", ".woff2", ".eot", ".ttf",
        ".mp3", ".mp4", ".wav", ".avi", ".mov", ".db", ".sqlite", ".lock",
    }

    _MAX_FILE_SIZE = 1 * 1024 * 1024  # 1MB max file size to avoid slow scanning
    _MAX_MATCHES = 200

    @property
    def name(self) -> str:
        return "grep_search"

    @property
    def description(self) -> str:
        return (
            "Searches for a text pattern or regular expression recursively across files in a directory. "
            "Excludes binary/large files and common noise folders."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query (string or regular expression pattern).",
                },
                "path": {
                    "type": "string",
                    "description": "The absolute or relative directory path to search in (defaults to workspace root).",
                },
                "is_regex": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to treat the query as a regular expression pattern (default: True).",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "default": False,
                    "description": "Whether to perform case-sensitive matching (default: False).",
                }
            },
            "required": ["query"],
        }

    async def execute(
        self, query: str, path: str | None = None,
        is_regex: bool = True, case_sensitive: bool = False, **kwargs: Any
    ) -> str:
        try:
            search_path = path or str(self._workspace or os.getcwd())
            dp = self._resolve(search_path)

            if not dp.exists():
                return f"Error: Directory not found: {search_path}"
            if not dp.is_dir():
                return f"Error: Not a directory: {search_path}"

            # Prepare regex matcher if needed
            flags = 0 if case_sensitive else re.IGNORECASE
            matcher = None
            if is_regex:
                try:
                    matcher = re.compile(query, flags)
                except re.error as e:
                    return f"Error: Invalid regular expression pattern '{query}': {e}"
            else:
                query_str = query if case_sensitive else query.lower()

            matches = []
            match_count = 0
            
            # Walk directory recursively
            for root, dirs, files in os.walk(str(dp)):
                # Modify dirs in-place to prune ignore folders
                dirs[:] = [d for d in dirs if d not in self._IGNORE_DIRS]
                
                # Check root directory allowed
                try:
                    resolved_root = _resolve_path(root, self._workspace, self._allowed_dir, self._extra_allowed_dirs)
                except PermissionError:
                    dirs[:] = []  # Stop walking this branch if outside sandbox
                    continue

                for file in files:
                    file_path = resolved_root / file
                    if file_path.suffix.lower() in self._IGNORE_EXTS:
                        continue

                    try:
                        # Exclude files that are too large
                        if file_path.stat().st_size > self._MAX_FILE_SIZE:
                            continue
                        
                        # Read text line-by-line using ignore encoding errors
                        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                            for idx, line in enumerate(f, start=1):
                                is_match = False
                                if matcher:
                                    if matcher.search(line):
                                        is_match = True
                                else:
                                    target_line = line if case_sensitive else line.lower()
                                    if query_str in target_line:
                                        is_match = True

                                if is_match:
                                    match_count += 1
                                    if len(matches) < self._MAX_MATCHES:
                                        rel_path = file_path.relative_to(dp)
                                        clean_line = line.strip()
                                        matches.append(f"{rel_path}:{idx}: {clean_line}")
                    except Exception:
                        # Silently skip file if unreadable
                        continue

            if not matches:
                return f"No matches found for query '{query}' in '{search_path}'."

            result = "\n".join(matches)
            if match_count > self._MAX_MATCHES:
                result += f"\n\n(truncated, showing first {self._MAX_MATCHES} of {match_count} matches)"
            return result
        except PermissionError as e:
            return f"Error: {e}"
        except Exception as e:
            return f"Error during grep search: {e}"
