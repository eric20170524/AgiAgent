import sys
import os
import shutil
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

def _get_nanobot_cli() -> list:
    script_path = _get_project_root() / "run_nanomate.py"
    base_cmd = ["uv", "run", "python"] if shutil.which("uv") else [sys.executable]
    if script_path.exists():
        return base_cmd + [str(script_path)]
    return base_cmd + ["-m", "nanobot"]

def _get_project_root() -> Path:
    current = Path(__file__).resolve()
    return current.parent.parent.parent.parent.parent

def _get_run_env(extra_env: Optional[dict] = None) -> dict:
    run_env = os.environ.copy()
    run_env["PYTHONIOENCODING"] = "utf-8"
    project_root = str(_get_project_root())
    if "PYTHONPATH" in run_env:
        run_env["PYTHONPATH"] = f"{project_root}{os.pathsep}{run_env['PYTHONPATH']}"
    else:
        run_env["PYTHONPATH"] = project_root
            
    if extra_env:
        run_env.update(extra_env)
    return run_env

def _ensure_nanobot_importable():
    project_root = _get_project_root()
    nanobot_path = project_root / "nanobot"
    if nanobot_path.exists():
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))

_ensure_nanobot_importable()

@dataclass
class CommandResult:
    success: bool
    output: str
    error: str = ""
    returncode: int = 0
