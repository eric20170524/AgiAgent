#!/usr/bin/env python3
"""
NanoMate Release Builder for macOS/Linux (Modular Package)

此脚本用于构建 NanoMate macOS/Linux 独立发布版本：
1. 使用 PyArmor 对 Python 源代码（nanobot和backend）进行保护。
2. 收集预构建好的前端 (NanoMate/web/dist)。
3. 打包为 `NanoMate_v{version}_{date}_mac.ai` 文件。
4. 生成 Mac 一键启动脚本，支持检测并联合解压 bencao-graph.ai 和 agent-os.ai。
"""

import os
import sys
import shutil
import subprocess
import zipfile
import datetime
import re
from pathlib import Path


class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    RESET = '\033[0m'
    BOLD = '\033[1m'


def print_step(message):
    print(f"\n{Colors.BOLD}{Colors.GREEN}==>{Colors.RESET} {Colors.BOLD}{message}{Colors.RESET}")


def print_error(message):
    print(f"{Colors.RED}ERROR:{Colors.RESET} {message}")


def print_warning(message):
    print(f"{Colors.YELLOW}WARNING:{Colors.RESET} {message}")


def run_cmd(cmd, cwd=None, shell=False, env=None):
    try:
        print(f"  Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True, env=env)
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed with exit code {e.returncode}")
        sys.exit(1)


def check_dependencies():
    print_step("Checking dependencies...")
    sys_version = sys.version_info
    if sys_version.major < 3 or (sys_version.major == 3 and sys_version.minor < 11):
        print_warning(f"Python 3.11+ is recommended. Current version: {sys_version.major}.{sys_version.minor}")
    else:
        print(f"  Python version: {sys_version.major}.{sys_version.minor} (OK)")
    
    if shutil.which("uv") is None:
        print_warning("uv is not installed. Installing automatically...")
        installed = False
        try:
            print("  Trying pip install uv...")
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "uv", "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"],
                check=True,
                capture_output=True
            )
            installed = True
        except subprocess.CalledProcessError:
            pass
        
        if not installed:
            try:
                print("  Trying uv-custom China mirror...")
                subprocess.run("curl -LsSf https://uv.agentsmirror.com/install-cn.sh | sh", shell=True, check=True)
                installed = True
            except subprocess.CalledProcessError:
                pass
        
        os.environ["PATH"] = f"{os.path.expanduser('~')}/.local/bin:" + os.environ["PATH"]
        os.environ["PATH"] = f"{os.path.expanduser('~')}/.cargo/bin:" + os.environ["PATH"]
        
        if installed:
            print("  uv installed successfully (OK)")
        else:
            print_error("Failed to install uv automatically")
            sys.exit(1)
    else:
        print("  uv is installed (OK)")
    
    if "UV_INDEX_URL" not in os.environ:
        os.environ["UV_INDEX_URL"] = "https://pypi.tuna.tsinghua.edu.cn/simple"
        os.environ["UV_DEFAULT_INDEX"] = "https://pypi.tuna.tsinghua.edu.cn/simple"
    
    try:
        result = subprocess.run(["uv", "python", "list"], capture_output=True, text=True, check=False)
        if "3.11" not in result.stdout:
            print("  Installing Python 3.11 via uv...")
            subprocess.run(["uv", "python", "install", "3.11"], check=True)
        else:
            print("  Python 3.11 is already available (OK)")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install Python 3.11: {e}")
        sys.exit(1)


def main():
    if sys.platform == "win32":
        print_error("This script is optimized for macOS/Linux. Please run build_nanomate_win.py on Windows.")
        sys.exit(1)
    
    workspace_root = Path(__file__).resolve().parent
    nanomate_dir = workspace_root / "NanoMate"
    release_dir = workspace_root / "release_build"
    dist_dir = release_dir / "nanomate_dist"
    web_dist = nanomate_dir / "web" / "dist"
    
    print(f"{Colors.BOLD}Starting NanoMate Release Build for macOS/Linux...{Colors.RESET}")
    
    check_dependencies()
    
    if dist_dir.exists():
        print("  Cleaning up old nanomate dist directory...")
        shutil.rmtree(dist_dir)
        
    if release_dir.exists():
        print("  Cleaning up old NanoMate .ai packages...")
        for item in release_dir.glob("NanoMate*.ai"):
            try:
                item.unlink()
            except Exception as e:
                print_warning(f"Failed to delete {item}: {e}")
    else:
        release_dir.mkdir(parents=True)
        
    if web_dist.exists():
        shutil.rmtree(web_dist)
    dist_dir.mkdir(parents=True)
    
    # 1. 安装 PyArmor 进行代码混淆保护
    print_step("Installing PyArmor for code obfuscation...")
    run_cmd(["uv", "pip", "install", "--system", "pyarmor>=8.0.0"])
    
    # 2. 混淆 Python 源代码
    print_step("Obfuscating core Python modules...")
    platforms = [
        "--platform", "darwin.x86_64",
        "--platform", "darwin.aarch64",
        "--platform", "linux.x86_64"
    ]

    print("  Copying nanobot core (no obfuscation)...")
    nanobot_src_dir = nanomate_dir / "nanobot_core" / "nanobot"
    shutil.copytree(nanobot_src_dir, dist_dir / "nanobot", dirs_exist_ok=True)
    
    bridge_src_dir = nanomate_dir / "nanobot_core" / "bridge"
    if bridge_src_dir.exists():
        print("  Copying nanobot bridge...")
        shutil.copytree(bridge_src_dir, dist_dir / "nanobot" / "bridge", dirs_exist_ok=True)

    print("  Obfuscating backend/app...")
    backend_out = dist_dir / "backend"
    run_cmd([
        "pyarmor", "gen", "-i", "-O", str(backend_out)
    ] + platforms + ["-r", "backend/app"], cwd=nanomate_dir)

    print("  Copying backend entry point...")
    shutil.copy(nanomate_dir / "backend" / "main.py", backend_out / "main.py")
    
    print("  Copying GUI entry points...")
    shutil.copy(workspace_root / "run_gui.py", dist_dir / "run_gui.py")
    shutil.copy(workspace_root / "run_gui_win.py", dist_dir / "run_gui_win.py")
    shutil.copy(workspace_root / "unified_shell.html", dist_dir / "unified_shell.html")
    
    if (nanomate_dir / "run_gui.py").exists():
        shutil.copy(nanomate_dir / "run_gui.py", dist_dir / "run_gui_standalone.py")
    if (nanomate_dir / "run_gui_win.py").exists():
        shutil.copy(nanomate_dir / "run_gui_win.py", dist_dir / "run_gui_win_standalone.py")
    if (nanomate_dir / "run_nanomate.py").exists():
        shutil.copy(nanomate_dir / "run_nanomate.py", dist_dir / "run_nanomate.py")

    print("  Copying and patching pyproject.toml...")
    pyproject_content = (nanomate_dir / "pyproject.toml").read_text(encoding="utf-8")
    version_match = re.search(r'version\s*=\s*"([^"]+)"', pyproject_content)
    pkg_version = version_match.group(1) if version_match else "unknown"
    pyproject_content = pyproject_content.replace('"nanobot_core/nanobot', '"nanobot')
    pyproject_content = pyproject_content.replace('"nanobot_core/bridge', '"nanobot/bridge')
    (dist_dir / "pyproject.toml").write_text(pyproject_content, encoding="utf-8")
    
    if (nanomate_dir / "uv.lock").exists():
        shutil.copy(nanomate_dir / "uv.lock", dist_dir / "uv.lock")
        
    for doc_file in ["README.md", "README-cn.md", "LICENSE", "nanomate_tray.png"]:
        if (nanomate_dir / doc_file).exists():
            shutil.copy(nanomate_dir / doc_file, dist_dir / doc_file)
    
    # 3. 下载离线依赖包
    print_step("Downloading and compiling offline dependency packages (from uv.lock)...")
    packages_dir = dist_dir / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)

    import hashlib
    uv_lock_path = nanomate_dir / "uv.lock"
    pkg_cache_dir = workspace_root / ".pkg_cache_nanomate"
    cache_packages_dir = pkg_cache_dir / "packages"
    cache_md5_file = pkg_cache_dir / "uv_lock_md5.txt"
    
    current_md5 = ""
    if uv_lock_path.exists():
        with open(uv_lock_path, "rb") as f:
            current_md5 = hashlib.md5(f.read()).hexdigest()
            
    cache_valid = False
    if cache_md5_file.exists() and cache_packages_dir.exists():
        if cache_md5_file.read_text(encoding="utf-8").strip() == current_md5:
            cache_valid = True
            
    if cache_valid:
        print("  Using cached dependencies from .pkg_cache_nanomate")
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
    else:
        print("  Cache miss or outdated. Downloading and compiling dependencies...")
        if pkg_cache_dir.exists():
            shutil.rmtree(pkg_cache_dir)
        cache_packages_dir.mkdir(parents=True)
        
        req_file = release_dir / "requirements.txt"
        run_cmd(["uv", "export", "--format", "requirements.txt", "--no-hashes", "--no-dev", "--output-file", str(req_file), "--all-extras"], cwd=nanomate_dir)

        # Filter out editable installs and local file paths
        req_content = req_file.read_text(encoding="utf-8")
        filtered_lines = [line for line in req_content.splitlines() if not line.strip().startswith("-e") and "file://" not in line]
        req_file.write_text("\n".join(filtered_lines), encoding="utf-8")

        pip_args = ["--extra-index-url", "https://pypi.org/simple"]
        if "UV_INDEX_URL" in os.environ:
            pip_args += ["-i", os.environ["UV_INDEX_URL"]]

        try:
            import pip
        except ImportError:
            run_cmd([sys.executable, "-m", "ensurepip", "--upgrade"])
            run_cmd([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
        
        run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=workspace_root)
        run_cmd([sys.executable, "-m", "pip", "download"] + pip_args + ["setuptools", "hatchling", "uv", "wheel", "packaging", "--dest", str(cache_packages_dir)])
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")

    # 4. 复制已构建的前端
    print_step("Copying Pre-built Web Frontend...")
    if not web_dist.exists():
        web_dist.mkdir(parents=True)
        print_warning(f"Frontend dist not found at {web_dist}. Building now...")
        run_cmd(["npm", "install", "--silent"], cwd=nanomate_dir/"web")
        run_cmd(["npm", "run", "build"], cwd=nanomate_dir/"web")
        
    shutil.copytree(web_dist, dist_dir / "web" / "dist", dirs_exist_ok=True)
    print("Web frontend copied successfully.")
    
    # 5. 打包为自定义后缀文件 (.ai)
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    archive_name = f"NanoMate_v{pkg_version}_{now_str}_mac.ai"
    print_step(f"Packaging project into {archive_name}...")
    archive_path = release_dir / archive_name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(dist_dir)
                zf.write(file_path, arcname)
    
    print(f"  Archive created: {archive_path}")
    
    # 6. 生成 Mac 一键启动脚本
    print_step("Generating Launch Scripts...")
    mac_script = release_dir / "start_mac.sh"
    mac_script_content = """#!/bin/bash
set -e

TARGET_DIR="$HOME/.nanobot_app"
LOG_FILE="$HOME/.nanobot_app/logs/startup.log"
echo "Initializing NanoMate environment..."

pkill -f "run_gui.py" || true
pkill -f "run_gui_win.py" || true
pkill -f "backend/run_api.py" || true
pkill -f "workers/nanobot_worker/daemon.py" || true
pkill -f "uvicorn main:app" || true
pkill -f "uvicorn app.main:app" || true
pkill -f "nanobot gateway" || true
pkill -f "run_nanomate.py gateway" || true
pkill -f "run_nanomate.py chat" || true

mkdir -p "$TARGET_DIR/logs"

archive_signature() {
    local archive_path="$1"
    printf "%s:%s" "$(basename "$archive_path")" "$(openssl dgst -sha256 "$archive_path" | awk '{print $NF}')"
}

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
AI_FILE=$(ls "$SCRIPT_DIR"/NanoMate*.ai 2>/dev/null | sort -V | tail -n 1)

if [ -z "$AI_FILE" ] || [ ! -f "$AI_FILE" ]; then
    AI_FILE="$SCRIPT_DIR/ARCHIVE_NAME_PLACEHOLDER"
fi

if [ ! -f "$AI_FILE" ]; then
    echo "❌ Error: NanoMate archive (.ai) not found in $SCRIPT_DIR"
    exit 1
fi

CURRENT_ARCHIVE_NAME=$(basename "$AI_FILE")
CURRENT_ARCHIVE_SIG=$(archive_signature "$AI_FILE")
INSTALLED_VERSION_FILE="$TARGET_DIR/.installed_version"

NEED_INSTALL=true
if [ -f "$INSTALLED_VERSION_FILE" ]; then
    INSTALLED_ARCHIVE_SIG=$(cat "$INSTALLED_VERSION_FILE")
    if [ "$CURRENT_ARCHIVE_SIG" == "$INSTALLED_ARCHIVE_SIG" ]; then
        echo "✅ Version $CURRENT_ARCHIVE_NAME is already installed. Checking other modules..."
        NEED_INSTALL=false
    fi
fi

if [ "$NEED_INSTALL" = true ]; then
    echo "Cleaning up old code directories..."
    rm -rf "$TARGET_DIR/backend" "$TARGET_DIR/nanobot" "$TARGET_DIR/web" "$TARGET_DIR/packages"
    
    echo "📦 Unpacking $CURRENT_ARCHIVE_NAME..."
    if ! unzip -q -o "$AI_FILE" -d "$TARGET_DIR"; then
        echo "❌ Error: Failed to unpack $CURRENT_ARCHIVE_NAME!"
        exit 1
    fi
    xattr -cr "$TARGET_DIR" >/dev/null 2>&1 || true
    echo "$CURRENT_ARCHIVE_SIG" > "$INSTALLED_VERSION_FILE"
fi

# ==================== 检测并解密/解包附加独立模块 ====================
# 检查是否存在 bencao-graph.ai 并解压
BENCAO_AI=$(ls "$SCRIPT_DIR"/bencao-graph*.ai 2>/dev/null | sort -V | tail -n 1)
if [ -n "$BENCAO_AI" ] && [ -f "$BENCAO_AI" ]; then
    BENCAO_VER_FILE="$TARGET_DIR/bencao-graph/.installed_version"
    BENCAO_CUR_NAME=$(basename "$BENCAO_AI")
    BENCAO_CUR_SIG=$(archive_signature "$BENCAO_AI")
    BENCAO_NEED_UNPACK=true
    if [ -f "$BENCAO_VER_FILE" ]; then
        if [ "$(cat "$BENCAO_VER_FILE")" == "$BENCAO_CUR_SIG" ]; then
            BENCAO_NEED_UNPACK=false
        fi
    fi
    if [ "$BENCAO_NEED_UNPACK" = true ]; then
        echo "📦 Unpacking bencao-graph..."
        rm -rf "$TARGET_DIR/bencao-graph"
        mkdir -p "$TARGET_DIR/bencao-graph"
        unzip -q -o "$BENCAO_AI" -d "$TARGET_DIR/bencao-graph"
        echo "$BENCAO_CUR_SIG" > "$BENCAO_VER_FILE"
    fi
fi

# 检查是否存在 agent-os.ai 并解压
AGENTOS_AI=$(ls "$SCRIPT_DIR"/agent-os*.ai 2>/dev/null | sort -V | tail -n 1)
if [ -n "$AGENTOS_AI" ] && [ -f "$AGENTOS_AI" ]; then
    AGENTOS_VER_FILE="$TARGET_DIR/agent-os/.installed_version"
    AGENTOS_CUR_NAME=$(basename "$AGENTOS_AI")
    AGENTOS_CUR_SIG=$(archive_signature "$AGENTOS_AI")
    AGENTOS_NEED_UNPACK=true
    if [ -f "$AGENTOS_VER_FILE" ]; then
        if [ "$(cat "$AGENTOS_VER_FILE")" == "$AGENTOS_CUR_SIG" ]; then
            AGENTOS_NEED_UNPACK=false
        fi
    fi
    if [ "$AGENTOS_NEED_UNPACK" = true ]; then
        echo "📦 Unpacking agent-os..."
        rm -rf "$TARGET_DIR/agent-os"
        mkdir -p "$TARGET_DIR/agent-os"
        unzip -q -o "$AGENTOS_AI" -d "$TARGET_DIR/agent-os"
        echo "$AGENTOS_CUR_SIG" > "$AGENTOS_VER_FILE"
    fi
fi

cd "$TARGET_DIR"
find . -name "*.sh" -type f -exec chmod +x {} \\;
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if [ -L "NanoMate" ] && [ "$(readlink NanoMate)" != "." ]; then
    rm -f NanoMate
fi
if [ ! -e "NanoMate" ]; then
    ln -s . NanoMate
fi

if ! command -v uv &> /dev/null; then
    echo "Installing dependency manager (uv) with China mirror..."
    curl -LsSf https://uv.agentsmirror.com/install-cn.sh | sh || \\
    python3 -m pip install uv -i https://pypi.tuna.tsinghua.edu.cn/simple || \\
    ( [ -d "packages" ] && python3 -m pip install --no-index --find-links packages uv )
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "Configuring mirrors..."
export UV_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
export UV_DEFAULT_INDEX="https://pypi.tuna.tsinghua.edu.cn/simple"

if ! uv python list 2>/dev/null | grep -q "3.11"; then
    echo "Installing Python 3.11 via uv..."
    uv python install 3.11
fi

echo "3.11" > .python-version

echo "Setting up virtual environments..."
# 1. Sync NanoMate
if [ -d "packages" ]; then
    uv sync --python 3.11 --all-extras --no-index --find-links packages > "$LOG_FILE" 2>&1 || \\
    uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
else
    uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
fi

# 2. Sync bencao-graph if present
if [ -d "bencao-graph" ]; then
    echo "Syncing bencao-graph dependencies..."
    cd bencao-graph
    if [ -d "packages" ]; then
        uv sync --python 3.11 --all-extras --no-index --find-links packages >> "$LOG_FILE" 2>&1 || \\
        uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
    else
        uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
    fi
    cd ..
fi

# 3. Sync agent-os if present
if [ -d "agent-os" ]; then
    echo "Syncing agent-os dependencies..."
    cd agent-os
    # agent-os refers to ../NanoMate; the release layout exposes that path as
    # a symlink to the unpacked app root.
    if [ -d "packages" ]; then
        uv sync --python 3.11 --all-extras --no-index --find-links packages >> "$LOG_FILE" 2>&1 || \\
        uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
    else
        uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1
    fi
    cd ..
fi

echo "Starting NanoMate Services..."
source .venv/bin/activate
export PYTHONPATH="$TARGET_DIR/backend:$TARGET_DIR:$TARGET_DIR/nanobot_core:${PYTHONPATH:-}"
nohup python run_gui.py > logs/gui.log 2>&1 &
GUI_PID=$!
sleep 2
if ! kill -0 "$GUI_PID" 2>/dev/null; then
    echo "❌ NanoMate GUI failed to start. Last logs:"
    tail -n 80 logs/gui.log
    exit 1
fi

echo "========================================="
echo "  NanoMate is successfully running!"
echo "  Check logs/gui.log if the window doesn't appear."
echo "========================================="
echo "Press Ctrl+C to force kill."

trap "echo 'Shutting down NanoMate...'; kill $GUI_PID; exit" INT TERM
wait
"""
    mac_script_content = mac_script_content.replace("ARCHIVE_NAME_PLACEHOLDER", archive_name)
    mac_script.write_text(mac_script_content)
    mac_script.chmod(0o755)
    
    print_step("NanoMate package successfully created!")
    print(f"Directory: {Colors.BOLD}{release_dir}{Colors.RESET}")
    print(f"Archive: {archive_name}")


if __name__ == "__main__":
    main()
