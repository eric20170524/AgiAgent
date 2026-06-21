#!/usr/bin/env python3
"""
NanoMate Admin Panel Deployment Script

Automates the setup of the nanobot environment, frontend web build, and backend environment.
Supports Windows, macOS, and Linux. Does not use Docker.
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

BUILD_PYTHON_VERSION = "3.12"

# ANSI colors for terminal output
class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

# Fallback for Windows if ANSI is not supported
if sys.platform == 'win32':
    os.system('color')

def print_step(message):
    print(f"\n{Colors.BOLD}{Colors.GREEN}==>{Colors.RESET} {Colors.BOLD}{message}{Colors.RESET}")

def print_warning(message):
    print(f"{Colors.YELLOW}WARNING:{Colors.RESET} {message}")

def print_error(message):
    print(f"{Colors.RED}ERROR:{Colors.RESET} {message}")

def run_cmd(cmd, cwd=None, shell=False):
    """Run a shell command and check for success."""
    try:
        # On Windows, npm is often a .cmd script, requiring shell=True to run reliably
        if sys.platform == 'win32' and isinstance(cmd, list) and cmd[0] == 'npm':
            shell = True
            cmd = " ".join(cmd)
            
        print(f"  Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True, text=True)
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed with exit code {e.returncode}")
        sys.exit(1)
    except FileNotFoundError:
        print_error(f"Command not found: {cmd[0] if isinstance(cmd, list) else cmd}")
        sys.exit(1)

def check_dependencies():
    print_step("Checking dependencies...")
    
    # Check Python version
    print("  Checking Python version...")
    sys_version = sys.version_info
    target_major, target_minor = (int(part) for part in BUILD_PYTHON_VERSION.split(".", 1))
    if sys_version.major < target_major or (
        sys_version.major == target_major and sys_version.minor < target_minor
    ):
        print_warning(
            f"Python {BUILD_PYTHON_VERSION}+ is recommended. "
            f"Current version: {sys_version.major}.{sys_version.minor}"
        )
    else:
        print(f"  Python version: {sys_version.major}.{sys_version.minor} (OK)")

    # Check Node.js/npm
    print("  Checking npm...")
    if shutil.which("npm") is None:
        print_error("npm is not installed. Please install Node.js (https://nodejs.org/).")
        sys.exit(1)
    else:
        print("  npm is installed (OK)")

    # Check uv
    print("  Checking uv...")
    if shutil.which("uv") is None:
        print_error("uv is not installed.")
        print("  Please install uv:")
        print("  macOS/Linux (China): curl -LsSf https://uv.agentsmirror.com/install-cn.sh | sh")
        print("  macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh")
        print("  Windows: powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"")
        sys.exit(1)
    else:
        print("  uv is installed (OK)")

    # Install the target Python via uv if not present.
    print(f"  Ensuring Python {BUILD_PYTHON_VERSION} is available...")
    try:
        result = subprocess.run(
            ["uv", "python", "list"],
            capture_output=True,
            text=True,
            check=False
        )
        if BUILD_PYTHON_VERSION not in result.stdout:
            print(f"  Installing Python {BUILD_PYTHON_VERSION} via uv...")
            subprocess.run(
                ["uv", "python", "install", BUILD_PYTHON_VERSION],
                check=True,
                text=True
            )
            print(f"  Python {BUILD_PYTHON_VERSION} installed (OK)")
        else:
            print(f"  Python {BUILD_PYTHON_VERSION} is already available (OK)")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install Python {BUILD_PYTHON_VERSION}: {e}")
        sys.exit(1)

def setup_nanobot_core(project_root: Path):
    print_step("Setting up NanoMate Core (nanobot) using uv...")
    # Setup nanobot uv environment at the root of NanoMate
    run_cmd(["uv", "sync", "--python", BUILD_PYTHON_VERSION, "--all-extras"], cwd=project_root)
    print("  NanoMate Core environment setup complete.")

def build_frontend(project_root: Path):
    print_step("Building NanoMate Web Frontend...")
    web_dir = project_root / "web"
    
    if not web_dir.exists():
        print_error(f"Frontend directory not found: {web_dir}")
        sys.exit(1)
        
    # Install dependencies
    run_cmd(["npm", "install"], cwd=web_dir)
    
    # Build the project
    run_cmd(["npm", "run", "build"], cwd=web_dir)
    
    dist_dir = web_dir / "dist"
    if dist_dir.exists():
        print(f"  Frontend build successful. Output: {dist_dir}")
    else:
        print_error("Frontend build failed. 'dist' directory not found.")
        sys.exit(1)


def main():
    print(f"{Colors.BOLD}NanoMate Admin Panel Deployment Tool{Colors.RESET}")
    print("==========================================")
    
    # Determine project root (assuming script is in NanoMate/)
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir

    check_dependencies()
    
    setup_nanobot_core(project_root)
    build_frontend(project_root)

    print_step("Deployment Setup Complete!")
    print(f"\n{Colors.BOLD}To start the NanoMate Admin Panel:{Colors.RESET}")
    print("\n1. Start the FastAPI backend server:")
    print(f"   uv run --python {BUILD_PYTHON_VERSION} python backend/main.py")
    print("\n2. Access the Web UI:")
    print("   http://localhost:18000")
    print("\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDeployment cancelled by user.")
        sys.exit(1)
