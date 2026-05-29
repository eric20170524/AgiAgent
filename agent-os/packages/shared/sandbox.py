import os
import sys
import shutil
import subprocess
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger("SandboxManager")

class SandboxManager:
    """
    Manages OS-level process sandboxing and dynamic virtual environment generation.
    Utilizes 'uv venv --system-site-packages' to instantly provision lightweight, 
    isolated workspaces under ~/.nanobot/workspaces/task-{task_id}/.
    """
    def __init__(self, base_workspaces_dir: Optional[str] = None):
        if base_workspaces_dir:
            self.base_dir = Path(base_workspaces_dir).resolve()
        else:
            self.base_dir = Path.home() / ".nanobot" / "workspaces"
        
        self.base_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"SandboxManager initialized at: {self.base_dir}")

    def _get_sandbox_dir(self, task_id: str) -> Path:
        """
        Sanitizes task_id to make it safe for file paths on all platforms (specifically Windows).
        """
        safe_id = task_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        return self.base_dir / f"task-{safe_id}"

    def create_sandbox(self, task_id: str) -> Path:
        """
        Creates a clean localized sandbox directory for the task and initializes
        an isolated virtual environment inheriting system site-packages.
        """
        sandbox_dir = self._get_sandbox_dir(task_id)
        if sandbox_dir.exists():
            logger.info(f"Sandbox directory {sandbox_dir} already exists. Cleaning up older contents...")
            shutil.rmtree(sandbox_dir)
            
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize virtual environment inside workspace using uv venv
        # --system-site-packages flag inherits all core dependencies instantly with zero disk overhead.
        venv_dir = sandbox_dir / ".venv"
        try:
            logger.info(f"Initializing virtual environment at {venv_dir}...")
            cmd = ["uv", "venv", "--system-site-packages", str(venv_dir)]
            
            # Run command using subprocess
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True
            )
            logger.info(f"Successfully provisioned isolated venv for task {task_id}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to create virtual environment: {e.stderr}")
            raise RuntimeError(f"Sandbox venv creation failed: {e.stderr}")
            
        return sandbox_dir

    def get_venv_python(self, task_id: str) -> Path:
        """
        Returns the absolute path to the sandbox's virtualenv Python interpreter.
        """
        sandbox_dir = self._get_sandbox_dir(task_id)
        # On Windows, python is inside Scripts/, on Unix/Mac it is inside bin/
        if sys.platform == "win32":
            python_path = sandbox_dir / ".venv" / "Scripts" / "python.exe"
        else:
            python_path = sandbox_dir / ".venv" / "bin" / "python"
            
        return python_path

    def destroy_sandbox(self, task_id: str):
        """
        Deletes the sandbox workspace to free up local disk space.
        """
        sandbox_dir = self._get_sandbox_dir(task_id)
        if sandbox_dir.exists():
            shutil.rmtree(sandbox_dir)
            logger.info(f"Destroyed sandbox workspace for task {task_id}")
