#!/usr/bin/env python3
"""
NanoMate Release Builder (Node.js-Free Build Version)

此脚本用于构建生产发布版本：
1. 使用 PyArmor 对 Python 源代码（nanobot和backend）进行混淆和保护。
2. 收集已预先构建好的前端 (web/dist)。
3. 将所需文件打包压缩为自定义后缀名的 `NanoMate.ai` 文件。
4. 生成 Mac 的一键启动脚本。

运行要求：
- 当前环境中已安装 uv
- 【重要】运行此脚本前，必须先在 web 目录下手动或通过 CI 执行 npm run build。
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


def run_cmd(cmd, cwd=None, shell=False):
    try:
        print(f"  Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True)
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed with exit code {e.returncode}")
        sys.exit(1)


def check_dependencies():
    print_step("Checking dependencies...")
    
    # Check Python version
    print("  Checking Python version...")
    sys_version = sys.version_info
    if sys_version.major < 3 or (sys_version.major == 3 and sys_version.minor < 11):
        print_warning(f"Python 3.11+ is recommended. Current version: {sys_version.major}.{sys_version.minor}")
    else:
        print(f"  Python version: {sys_version.major}.{sys_version.minor} (OK)")
    
    # 移除了对 npm 的检查，因为此脚本不再负责编译前端
    
    # Check uv
    print("  Checking uv...")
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
            print("  uv installed via pip (OK)")
        except subprocess.CalledProcessError:
            pass
        
        if not installed:
            try:
                print("  Trying uv-custom China mirror...")
                subprocess.run(
                    "curl -LsSf https://uv.agentsmirror.com/install-cn.sh | sh",
                    shell=True,
                    check=True
                )
                installed = True
                print("  uv installed via uv-custom mirror (OK)")
            except subprocess.CalledProcessError:
                pass
        
        if not installed:
            try:
                print("  Trying official uv installer...")
                subprocess.run(
                    "curl -LsSf https://astral.sh/uv/install.sh | sh",
                    shell=True,
                    check=True
                )
                installed = True
                print("  uv installed via official script (OK)")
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
        print("  Configuring uv to use China PyPI mirror...")
        os.environ["UV_INDEX_URL"] = "https://pypi.tuna.tsinghua.edu.cn/simple"
        os.environ["UV_DEFAULT_INDEX"] = "https://pypi.tuna.tsinghua.edu.cn/simple"
        print("  PyPI mirror configured (OK)")
    else:
        print(f"  Using existing UV_INDEX_URL: {os.environ['UV_INDEX_URL']}")
    
    print("  Ensuring Python 3.11 is available...")
    try:
        result = subprocess.run(
            ["uv", "python", "list"],
            capture_output=True,
            text=True,
            check=False
        )
        if "3.11" not in result.stdout:
            print("  Installing Python 3.11 via uv...")
            subprocess.run(
                ["uv", "python", "install", "3.11"],
                check=True,
                text=True
            )
            print("  Python 3.11 installed (OK)")
        else:
            print("  Python 3.11 is already available (OK)")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install Python 3.11: {e}")
        sys.exit(1)


def main():
    if sys.platform == "win32":
        print_error(
            "This script is now optimized for macOS/Linux only. Please use the original build process for Windows.")
        sys.exit(1)
    
    root_dir = Path(__file__).resolve().parent
    release_dir = root_dir / "release_build"
    dist_dir = release_dir / "dist"
    web_dist = root_dir / "web" / "dist"
    
    print(f"{Colors.BOLD}Starting NanoMate Release Build (macOS/Linux)...{Colors.RESET}")
    
    check_dependencies()
    
    # 暂时固化：
    # nanobot版本 6829b8b4 作者 dongzeyu001 <dongzeyu001@ke.com>，2026/4/15 16:36
    # myclaw ai版本 b608fcfd 作者 MyClaw AI <guardian@myclaw.ai>，2026/4/13 10:03

    # print_step("Updating git submodules to the latest...")
    # run_cmd(["git", "submodule", "update", "--init", "--recursive", "--remote"], cwd=root_dir)
    
    if release_dir.exists():
        print("  Cleaning up old release directory...")
        shutil.rmtree(release_dir)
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

    # 直接复制 nanobot 核心（不再混淆，保持稳定与开源特性）
    print("  Copying nanobot core (no obfuscation)...")
    nanobot_src_dir = root_dir / "nanobot_core" / "nanobot"
    shutil.copytree(nanobot_src_dir, dist_dir / "nanobot", dirs_exist_ok=True)
    
    # 补充复制 bridge 目录
    bridge_src_dir = root_dir / "nanobot_core" / "bridge"
    if bridge_src_dir.exists():
        print("  Copying nanobot bridge...")
        shutil.copytree(bridge_src_dir, dist_dir / "nanobot" / "bridge", dirs_exist_ok=True)

    # 混淆 backend/app
    print("  Obfuscating backend/app...")
    backend_out = dist_dir / "backend"
    run_cmd([
        "pyarmor", "gen", "-i", "-O", str(backend_out)
    ] + platforms + ["-r", "backend/app"], cwd=root_dir)

    # 复制 backend 入口文件（不混淆，确保 uvicorn 加载正常）
    print("  Copying backend entry point...")
    shutil.copy(root_dir / "backend" / "main.py", backend_out / "main.py")
    
    # 复制 GUI 入口文件
    print("  Copying GUI entry points...")
    shutil.copy(root_dir / "run_gui.py", dist_dir / "run_gui.py")
    if (root_dir / "run_nanomate.py").exists():
        shutil.copy(root_dir / "run_nanomate.py", dist_dir / "run_nanomate.py")

    print("  Copying and patching pyproject.toml...")
    pyproject_content = (root_dir / "pyproject.toml").read_text(encoding="utf-8")
    
    # 提取版本号
    version_match = re.search(r'version\s*=\s*"([^"]+)"', pyproject_content)
    pkg_version = version_match.group(1) if version_match else "unknown"
    
    # 修复打包后的相对路径，防止新环境 uv sync 失败
    pyproject_content = pyproject_content.replace('"nanobot_core/nanobot', '"nanobot')
    pyproject_content = pyproject_content.replace('"nanobot_core/bridge', '"nanobot/bridge')
    (dist_dir / "pyproject.toml").write_text(pyproject_content, encoding="utf-8")
    
    if (root_dir / "uv.lock").exists():
        print("  Copying uv.lock...")
        shutil.copy(root_dir / "uv.lock", dist_dir / "uv.lock")
        
    for doc_file in ["README.md", "README-cn.md", "LICENSE", "nanomate_tray.png"]:
        if (root_dir / doc_file).exists():
            shutil.copy(root_dir / doc_file, dist_dir / doc_file)
    
    # 3. 下载离线依赖包 (实现解压即用，规避编译工具缺失问题)
    print_step("Downloading and compiling offline dependency packages (from uv.lock)...")
    packages_dir = dist_dir / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)

    import hashlib
    uv_lock_path = root_dir / "uv.lock"
    bencao_src = root_dir.parent / "bencao-graph"
    bencao_lock_path = bencao_src / "uv.lock"
    pkg_cache_dir = root_dir / ".pkg_cache"
    cache_packages_dir = pkg_cache_dir / "packages"
    cache_md5_file = pkg_cache_dir / "uv_lock_md5.txt"
    
    current_md5 = ""
    if uv_lock_path.exists():
        with open(uv_lock_path, "rb") as f:
            current_md5 += hashlib.md5(f.read()).hexdigest()
    if bencao_lock_path.exists():
        with open(bencao_lock_path, "rb") as f:
            current_md5 += hashlib.md5(f.read()).hexdigest()
            
    cache_valid = False
    if cache_md5_file.exists() and cache_packages_dir.exists():
        if cache_md5_file.read_text(encoding="utf-8").strip() == current_md5:
            cache_valid = True
            
    if cache_valid:
        print("  Using cached dependencies from .pkg_cache")
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
    else:
        print("  Cache miss or outdated. Downloading and compiling dependencies...")
        if pkg_cache_dir.exists():
            shutil.rmtree(pkg_cache_dir)
        cache_packages_dir.mkdir(parents=True)
        
        # 导出基于 uv.lock 的严格需求文件
        req_file = release_dir / "requirements.txt"
        run_cmd(["uv", "export", "--format", "requirements.txt", "--no-hashes", "--no-dev", "--output-file", str(req_file), "--all-extras"], cwd=root_dir)

        bencao_req_file = None
        # 同样导出 bencao-graph 的需求文件（不合并，以避免精确版本冲突）
        if bencao_src.exists() and bencao_lock_path.exists():
            bencao_req_file = release_dir / "bencao_requirements.txt"
            run_cmd(["uv", "export", "--format", "requirements.txt", "--no-hashes", "--output-file", str(bencao_req_file)], cwd=bencao_src)

        # Ensure pip uses the same index if configured
        pip_args = []
        if "UV_INDEX_URL" in os.environ:
            pip_args += ["-i", os.environ["UV_INDEX_URL"]]

        # 确保当前环境有 pip
        try:
            import pip
        except ImportError:
            print("  pip not found, installing via ensurepip...")
            run_cmd([sys.executable, "-m", "ensurepip", "--upgrade"])
            run_cmd([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
        
        print("  Downloading NanoMate dependencies...")
        run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=root_dir)

        if bencao_req_file and bencao_req_file.exists():
            print("  Downloading bencao-graph dependencies...")
            run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(bencao_req_file), "--wheel-dir", str(cache_packages_dir)], cwd=bencao_src)

        # 同时把基础构建工具也带上，确保万无一失
        run_cmd([sys.executable, "-m", "pip", "download"] + pip_args + ["setuptools", "hatchling", "uv", "wheel", "packaging", "--dest", str(cache_packages_dir)])
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")

    # 4. 复制已构建的前端 (不再执行 npm build)
    print_step("Copying Pre-built Web Frontend...")
    if not web_dist.exists():
        web_dist.mkdir(parents=True)
        print_warning(f"Frontend dist not found at {web_dist}. Building now...")
        run_cmd(["npm", "install", "--silent"], cwd=root_dir/"web")
        run_cmd(["npm", "run", "build"], cwd=root_dir/"web")
        
    shutil.copytree(web_dist, dist_dir / "web" / "dist", dirs_exist_ok=True)
    print("Web frontend copied successfully.")
    
    # 4.5 集成 bencao-graph 知识库
    print_step("Integrating bencao-graph knowledge base...")
    bencao_src = root_dir.parent / "bencao-graph"
    bencao_dist = dist_dir / "bencao-graph"
    if bencao_src.exists():
        bencao_dist.mkdir(parents=True, exist_ok=True)
        
        # 复制核心代码和配置
        print("  Copying bencao-graph app and configs...")
        shutil.copytree(bencao_src / "app", bencao_dist / "app", dirs_exist_ok=True)
        for f in ["pyproject.toml", "uv.lock", "README.md"]:
            if (bencao_src / f).exists():
                shutil.copy(bencao_src / f, bencao_dist / f)
                
        # 精确复制数据库和元数据
        print("  Copying Kuzu database and metadata...")
        dest_data_dir = bencao_dist / "data"
        dest_data_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Kuzu Databases (Legacy and CMKG)
        for db_name in ["kuzu_db", "cmkg_kuzu_db"]:
            bencao_db_src = bencao_src / "data" / db_name
            if bencao_db_src.exists():
                if bencao_db_src.is_dir():
                    shutil.copytree(bencao_db_src, dest_data_dir / db_name, dirs_exist_ok=True)
                else:
                    shutil.copy(bencao_db_src, dest_data_dir / db_name)
            else:
                if db_name == "cmkg_kuzu_db":
                    print_warning(f"data/{db_name} not found in bencao-graph. CMKG knowledge base might be missing.")
            
        # 2. docs_metadata.db
        docs_db_src = bencao_src / "data" / "docs_metadata.db"
        if docs_db_src.exists():
            shutil.copy(docs_db_src, dest_data_dir / "docs_metadata.db")
            
        # 3. processed csv (only nodes for NLU entity extraction)
        bencao_processed_src = bencao_src / "data" / "processed"
        if bencao_processed_src.exists():
            dest_processed_dir = dest_data_dir / "processed"
            dest_processed_dir.mkdir(parents=True, exist_ok=True)
            for csv_file in bencao_processed_src.glob("nodes_*.csv"):
                shutil.copy(csv_file, dest_processed_dir / csv_file.name)
            
            # Phase 11: Copy CMKG processed nodes if they exist
            bencao_cmkg_processed_src = bencao_processed_src / "cmkg"
            if bencao_cmkg_processed_src.exists():
                dest_cmkg_processed_dir = dest_processed_dir / "cmkg"
                dest_cmkg_processed_dir.mkdir(parents=True, exist_ok=True)
                for csv_file in bencao_cmkg_processed_src.glob("nodes_*.csv"):
                    shutil.copy(csv_file, dest_cmkg_processed_dir / csv_file.name)
        
        # 4. intent files
        bencao_intent_src = bencao_src / "data" / "intent"
        if bencao_intent_src.exists():
            shutil.copytree(bencao_intent_src, dest_data_dir / "intent", dirs_exist_ok=True)
            
        # 4.6 Copy model files (offline embedding models if present, or download them)
        bencao_model_src = bencao_src / "data" / "model"
        model_dir = bencao_model_src / "bge-small-zh-v1.5"
        if not model_dir.exists():
            print("  Model not found locally. Downloading BAAI/bge-small-zh-v1.5 via uv run to cache it before packaging...")
            try:
                # Use HF mirror for Chinese network environments
                env = os.environ.copy()
                env["HF_ENDPOINT"] = "https://hf-mirror.com"
                
                # Make sure the directory exists
                model_dir.mkdir(parents=True, exist_ok=True)
                
                # Run uv run to download and save the model
                download_cmd = [
                    "uv", "run", "--with", "sentence-transformers", "python", "-c",
                    f"from sentence_transformers import SentenceTransformer; "
                    f"model = SentenceTransformer('BAAI/bge-small-zh-v1.5'); "
                    f"model.save('{model_dir.as_posix()}')"
                ]
                print(f"  Running: {' '.join(download_cmd)}")
                subprocess.run(download_cmd, check=True, env=env)
                print("  Model downloaded and saved successfully.")
            except Exception as e:
                print(f"  WARNING: Failed to download model: {e}")
                print("  Please ensure the model is manually placed in bencao-graph/data/model/bge-small-zh-v1.5")

        if bencao_model_src.exists():
            print("  Copying pre-downloaded Embedding models...")
            shutil.copytree(bencao_model_src, dest_data_dir / "model", dirs_exist_ok=True)
            
        print("bencao-graph integrated successfully.")
    else:
        print_warning(f"bencao-graph source not found at {bencao_src}. Skipping integration.")

    # 5. 打包为自定义后缀文件 (.ai)
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    archive_name = f"NanoMate_v{pkg_version}_{now_str}.ai"
    print_step(f"Packaging project into {archive_name}...")
    archive_path = release_dir / archive_name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(dist_dir)
                zf.write(file_path, arcname)
    
    print(f"  Archive created: {archive_path}")
    
    # 6. 生成 Mac 一键启动脚本 (更新为优先离线安装模式)
    print_step("Generating Launch Scripts...")
    mac_script = release_dir / "start_mac.sh"
    mac_script_content = """#!/bin/bash
set -e

# 隐藏的项目解压目录
TARGET_DIR="$HOME/.nanobot_app"
LOG_FILE="$HOME/.nanobot_app/logs/startup.log"
echo "Initializing NanoMate environment..."

# 检查是否已有同名进程
pkill -f "run_gui.py" || true
pkill -f "uvicorn main:app" || true
pkill -f "nanobot gateway" || true

mkdir -p "$TARGET_DIR/logs"

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
# 查找所有的 .ai 文件，优先解压最新的打包版本
AI_FILE=$(ls "$SCRIPT_DIR"/NanoMate*.ai 2>/dev/null | sort -V | tail -n 1)

# 如果通配符没找到，则尝试回退到打包时确定的具体名称 (虽然通常通配符更准)
if [ -z "$AI_FILE" ] || [ ! -f "$AI_FILE" ]; then
    AI_FILE="$SCRIPT_DIR/ARCHIVE_NAME_PLACEHOLDER"
fi

if [ ! -f "$AI_FILE" ]; then
    echo "❌ Error: NanoMate archive (.ai) not found in $SCRIPT_DIR"
    echo "Please ensure the .ai file is in the same directory as this script."
    exit 1
fi

CURRENT_ARCHIVE_NAME=$(basename "$AI_FILE")
INSTALLED_VERSION_FILE="$TARGET_DIR/.installed_version"

NEED_INSTALL=true
if [ -f "$INSTALLED_VERSION_FILE" ]; then
    INSTALLED_ARCHIVE_NAME=$(cat "$INSTALLED_VERSION_FILE")
    if [ "$CURRENT_ARCHIVE_NAME" == "$INSTALLED_ARCHIVE_NAME" ]; then
        echo "✅ Version $CURRENT_ARCHIVE_NAME is already installed. Skipping re-installation."
        NEED_INSTALL=false
    fi
fi

if [ "$NEED_INSTALL" = true ]; then
    echo "Cleaning up old code directories..."
    rm -rf "$TARGET_DIR/backend" "$TARGET_DIR/nanobot" "$TARGET_DIR/web" "$TARGET_DIR/packages"
    
    echo "📦 Unpacking $CURRENT_ARCHIVE_NAME..."
    if ! unzip -q -o "$AI_FILE" -d "$TARGET_DIR"; then
        echo "❌ Error: Failed to unpack $CURRENT_ARCHIVE_NAME!"
        echo "Please make sure the file is valid and you have write permissions to $TARGET_DIR."
        exit 1
    fi

    # 移除 macOS 隔离属性，防止运行拦截
    xattr -cr "$TARGET_DIR" >/dev/null 2>&1 || true

    cd "$TARGET_DIR"

    # 恢复 shell 脚本的执行权限
    find . -name "*.sh" -type f -exec chmod +x {} \\;

    # Ensure local bin paths are available
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

    # 检查并安装 uv
    if ! command -v uv &> /dev/null; then
        echo "Installing dependency manager (uv) with China mirror..."
        curl -LsSf https://uv.agentsmirror.com/install-cn.sh | sh || \\
        curl -LsSf https://astral.sh/uv/install.sh | sh || \\
        python3 -m pip install uv -i https://pypi.tuna.tsinghua.edu.cn/simple || \\
        ( [ -d "packages" ] && python3 -m pip install --no-index --find-links packages uv )
        
        # Ensure local bin paths are updated after installation
        export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    fi

    if ! command -v uv &> /dev/null; then
        echo "❌ Error: uv command not found and automatic installation failed."
        echo "Please install uv manually: https://docs.astral.sh/uv/"
        exit 1
    fi

    echo "Configuring mirrors..."
    export UV_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
    export UV_DEFAULT_INDEX="https://pypi.tuna.tsinghua.edu.cn/simple"
    export UV_PYTHON_INSTALL_MIRROR="https://mirrors.huaweicloud.com/python/"

    echo "Checking for Python 3.11..."
    if ! uv python list 2>/dev/null | grep -q "3.11"; then
        echo "Installing Python 3.11 via uv..."
        if ! uv python install 3.11; then
            echo "❌ Error: Failed to install Python 3.11 via uv."
            echo "Please check your internet connection or install Python 3.11 manually."
            exit 1
        fi
    fi

    # 强制锁定此目录下的项目使用的 Python 版本，防止 uv 在遇到问题时自动降级/升级寻找系统的 Python 3.13 等版本
    echo "3.11" > .python-version

    echo "Setting up secure virtual environment (Offline Mode)..."
    # 检查 packages 目录中是否有内容
    HAS_PACKAGES=false
    if [ -d "packages" ] && [ "$(ls -A packages 2>/dev/null)" ]; then
        HAS_PACKAGES=true
    fi

    if [ "$HAS_PACKAGES" = true ]; then
        echo "Installing dependencies from local cache..."
        if ! uv sync --python 3.11 --all-extras --no-index --find-links packages > "$LOG_FILE" 2>&1; then
            echo "⚠️ Offline sync failed. Trying online sync fallback..."
            if ! uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1; then
                echo "❌ Error: Online sync fallback failed!"
                echo "===================== ERROR LOG ====================="
                tail -n 30 "$LOG_FILE"
                echo "====================================================="
                exit 1
            fi
        fi
        
        if [ -d "bencao-graph" ]; then
            echo "Installing bencao-graph dependencies..."
            cd bencao-graph
            if ! uv sync --python 3.11 --all-extras --no-index --find-links ../packages >> "$LOG_FILE" 2>&1; then
                echo "⚠️ Offline bencao-graph sync failed. Trying online sync fallback..."
                if ! uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1; then
                    echo "❌ Error: Online bencao-graph sync failed!"
                    echo "===================== ERROR LOG ====================="
                    tail -n 30 "$LOG_FILE"
                    echo "====================================================="
                    exit 1
                fi
            fi
            cd ..
        fi
    else
        echo "Local cache not found (or empty), performing full sync..."
        if ! uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1; then
            echo "❌ Error: Full sync failed!"
            echo "===================== ERROR LOG ====================="
            tail -n 30 "$LOG_FILE"
            echo "====================================================="
            exit 1
        fi
        
        if [ -d "bencao-graph" ]; then
            echo "Installing bencao-graph dependencies..."
            cd bencao-graph
            if ! uv sync --python 3.11 --all-extras >> "$LOG_FILE" 2>&1; then
                echo "❌ Error: bencao-graph sync failed!"
                echo "===================== ERROR LOG ====================="
                tail -n 30 "$LOG_FILE"
                echo "====================================================="
                exit 1
            fi
            cd ..
        fi
    fi
    
    # 记录当前已安装的版本
    echo "$CURRENT_ARCHIVE_NAME" > "$INSTALLED_VERSION_FILE"
else
    cd "$TARGET_DIR"
    # Ensure local bin paths are available for subsequent runs as well
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "Setting up AgentMate configuration..."
if [ ! -f .env ]; then
    touch .env
    echo "  Created empty .env"
fi

echo "Starting NanoMate Services..."
source .venv/bin/activate

# 启动 GUI 应用
# 使用 run_gui.py 作为主入口，同时作为后端 API 和前端 Webview。
nohup python run_gui.py > logs/gui.log 2>&1 &
GUI_PID=$!

echo "========================================="
echo "  NanoMate GUI is successfully running!"
echo "  Check logs/gui.log if the window doesn't appear."
echo "  Installation details logged to: $LOG_FILE"
echo "========================================="
echo "Press Ctrl+C to force kill."

trap "echo 'Shutting down NanoMate...'; kill $GUI_PID; exit" INT TERM
wait
"""
    mac_script_content = mac_script_content.replace("ARCHIVE_NAME_PLACEHOLDER", archive_name)
    mac_script.write_text(mac_script_content)
    mac_script.chmod(0o755)
    
    print_step("Release package successfully created!")
    print(f"Directory: {Colors.BOLD}{release_dir}{Colors.RESET}")
    print("Files to distribute:")
    print(f"  - {archive_name} (The protected source archive)")
    print("  - start_mac.sh (Mac/Linux Launcher)")


if __name__ == "__main__":
    main()