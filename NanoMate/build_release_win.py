#!/usr/bin/env python3
"""
NanoMate Release Builder (Windows Version)

此脚本用于构建 Windows 生产发布版本：
1. 使用 PyArmor 对 Python 源代码（nanobot和backend）进行混淆和保护（目标平台：Windows）。
2. 收集已预先构建好的前端 (web/dist)。
3. 将所需文件打包压缩为自定义后缀名的 `NanoMate.ai` 文件。
4. 生成 Windows 的一键启动脚本 (start_win.bat)。

运行要求：
- 建议在 Windows 环境下运行此脚本。
- 【重要】运行此脚本前，必须先在 web 目录下手动或通过 CI 执行 npm run build。
"""

import os
import sys
import shutil
import subprocess
import zipfile
import datetime
from pathlib import Path

class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    RESET = '\033[0m'
    BOLD = '\033[1m'
    # Windows 控制台如果不开启 ANSI 转义可能显示异常，但大多数现代终端已支持

def print_step(message):
    print(f"\n{Colors.BOLD}{Colors.GREEN}==>{Colors.RESET} {Colors.BOLD}{message}{Colors.RESET}")

def print_error(message):
    print(f"{Colors.RED}ERROR:{Colors.RESET} {message}")

def print_warning(message):
    print(f"{Colors.YELLOW}WARNING:{Colors.RESET} {message}")

def run_cmd(cmd, cwd=None, shell=False):
    try:
        print(f"  Running: {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True, env=env)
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
    
    # Check uv
    print("  Checking uv...")
    if shutil.which("uv") is None:
        print_warning("uv is not installed. Installing automatically...")
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "uv", "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"],
                check=True
            )
            print("  uv installed via pip (OK)")
        except subprocess.CalledProcessError as e:
            print_error(f"Failed to install uv: {e}")
            sys.exit(1)
    else:
        print("  uv is installed (OK)")

def main():
    root_dir = Path(__file__).resolve().parent
    release_dir = root_dir / "release_build_win"
    dist_dir = release_dir / "dist"
    web_dist = root_dir / "web" / "dist"
    
    print(f"{Colors.BOLD}Starting NanoMate Release Build (Windows)...{Colors.RESET}")
    
    if sys.platform != "win32":
        print_warning("You are running the Windows build script on a non-Windows platform. Cross-compiling may have unexpected results.")

    check_dependencies()
    
    # print_step("Updating git submodules to the latest...")
    # # 检查 submodule 是否已存在
    # if not (root_dir / "nanobot_core" / "nanobot").exists():
    #     print_warning("nanobot_core not found, attempting to init submodules...")
    #     run_cmd(["git", "submodule", "update", "--init", "--recursive"], cwd=root_dir)
    # else:
    #     print("  nanobot_core already exists, skipping submodule update...")
    
    if release_dir.exists():
        print("  Cleaning up old release directory...")
        for item in release_dir.iterdir():
            try:
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
            except Exception as e:
                print_warning(f"Failed to clean {item}: {e}")
    # if web_dist.exists():
    #     shutil.rmtree(web_dist)
    dist_dir.mkdir(parents=True, exist_ok=True)
    # web_dist.mkdir(parents=True)
    
    # 1. 安装 PyArmor 进行代码混淆保护
    print_step("Installing PyArmor for code obfuscation...")
    run_cmd(["uv", "pip", "install", "--system", "pyarmor>=8.0.0"])
    
    # 2. 混淆 Python 源代码
    print_step("Obfuscating core Python modules for Windows...")
    
    # 针对 Windows 平台的编译指令
    platforms = [
        "--platform", "windows.x86_64"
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

    # 混淆 nanomate_ext，但排除插件和外部技能目录 (如果存在)
    nanomate_ext_src = root_dir / "nanomate_ext"
    if nanomate_ext_src.exists():
        print("  Obfuscating nanomate_ext (excluding skills and external)...")
        run_cmd([
            "pyarmor", "gen", "-i", "-O", str(dist_dir)
        ] + platforms + [
            "--exclude", "nanomate_ext/skills",
            "--exclude", "nanomate_ext/external",
            "--exclude", "nanomate_ext/templates",
            "-r", "nanomate_ext"
        ], cwd=root_dir)

        # 补填被排除的 nanomate_ext 目录
        for folder in ["skills", "external", "templates"]:
            folder_src = root_dir / "nanomate_ext" / folder
            if folder_src.exists():
                print(f"  Copying nanomate_ext/{folder} (no obfuscation)...")
                shutil.copytree(folder_src, dist_dir / "nanomate_ext" / folder, dirs_exist_ok=True)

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
    if (root_dir / "run_gui_win.py").exists():
        shutil.copy(root_dir / "run_gui_win.py", dist_dir / "run_gui_win.py")
    if (root_dir / "run_nanomate.py").exists():
        shutil.copy(root_dir / "run_nanomate.py", dist_dir / "run_nanomate.py")

    print("  Copying and patching pyproject.toml...")
    pyproject_content = (root_dir / "pyproject.toml").read_text(encoding="utf-8")
    # 修复打包后的相对路径，防止新环境 uv sync 失败
    pyproject_content = pyproject_content.replace('"nanobot_core/nanobot', '"nanobot')
    pyproject_content = pyproject_content.replace('"nanobot_core/bridge', '"nanobot/bridge')
    (dist_dir / "pyproject.toml").write_text(pyproject_content, encoding="utf-8")
    
    if (root_dir / "uv.lock").exists():
        print("  Copying uv.lock...")
        shutil.copy(root_dir / "uv.lock", dist_dir / "uv.lock")
        
    for doc_file in ["README.md", "README-cn.md", "LICENSE", "nanomate_tray.png", "nanomate_tray.ico"]:
        if (root_dir / doc_file).exists():
            shutil.copy(root_dir / doc_file, dist_dir / doc_file)
    
    for ext in ['*.md', '*.sh', '*.txt', '*.json', '*.bat']:
        for file_path in (root_dir / "nanomate_ext").rglob(ext):
            rel_path = file_path.relative_to(root_dir / "nanomate_ext")
            target = dist_dir / "nanomate_ext" / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file_path, target)

    # 3. 下载离线依赖包 (实现解压即用，规避编译工具缺失问题)
    print_step("Downloading and compiling offline dependency packages (from uv.lock)...")
    packages_dir = dist_dir / "packages"
    tools_dir = dist_dir / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    
    # 内嵌 uv.exe
    uv_path = shutil.which("uv")
    if uv_path:
        print(f"  Copying uv.exe from {uv_path} to tools...")
        shutil.copy(uv_path, tools_dir / "uv.exe")
    else:
        print_error("uv.exe not found in PATH. Cannot embed uv.")
        sys.exit(1)

    # 提取 Python 3.11 运行环境及必要的 C 运行库
    print("  Locating uv-managed Python 3.11...")
    try:
        # 1. 确保打包机上有真正的独立母体 Python
        print("    Ensuring standalone Python 3.11 is installed...")
        subprocess.run(
            ["uv", "python", "install", "3.11"], 
            check=True, capture_output=True
        )

        # 2. 强制无视当前 .venv，寻找系统/托管级别的真实 Python 环境
        python_find_res = subprocess.run(
            ["uv", "python", "find", "3.11", "--system"], 
            capture_output=True, text=True, check=True
        )
        python_exe_path = Path(python_find_res.stdout.strip())
        # 通常 python.exe 在类似 .../python/cpython-3.11.9-windows-x86_64-none/install/python.exe 的位置
        # 我们需要复制整个 install 目录
        python_install_dir = python_exe_path.parent
        if python_exe_path.name.lower() == "scripts":
             # 处理某些环境嵌套情况
             python_install_dir = python_install_dir.parent
        
        print(f"  Copying Python 3.11 from {python_install_dir} to tools/python...")
        shutil.copytree(python_install_dir, tools_dir / "python", dirs_exist_ok=True)
        
        # 收集关键的 C 运行库，放入专门的 tools/dlls 目录备用
        dlls_dir = tools_dir / "dlls"
        dlls_dir.mkdir(parents=True, exist_ok=True)
        print(f"  Collecting MSVC Runtime DLLs into {dlls_dir}...")
        for dll_name in ["vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"]:
            dll_src = python_install_dir / dll_name
            if dll_src.exists():
                shutil.copy(dll_src, dlls_dir / dll_name)
                print(f"    - Copied {dll_name}")
            else:
                # Fallback: 尝试在全局目录中寻找，以备极度异常的 Python 安装
                sys32_src = Path("C:/Windows/System32") / dll_name
                if sys32_src.exists():
                    shutil.copy(sys32_src, dlls_dir / dll_name)
                    print(f"    - Copied {dll_name} from System32")
                else:
                    print_warning(f"    - Could not find {dll_name}. PyArmor might fail on clean machines.")

    except subprocess.CalledProcessError as e:
        print_error("Failed to find Python 3.11 via uv. Ensure 'uv python install 3.11' was run.")
        sys.exit(1)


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
            
    bencao_lock_path = root_dir.parent / "bencao-graph" / "uv.lock"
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

        # 确保当前环境有 pip
        try:
            import pip
        except ImportError:
            print("  pip not found, installing via ensurepip...")
            run_cmd([sys.executable, "-m", "ensurepip", "--upgrade"])
            run_cmd([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
        
        print("  Downloading NanoMate dependencies...")
        run_cmd([sys.executable, "-m", "pip", "wheel", "-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=root_dir)

        if bencao_req_file and bencao_req_file.exists():
            print("  Downloading bencao-graph dependencies...")
            run_cmd([sys.executable, "-m", "pip", "wheel", "-r", str(bencao_req_file), "--wheel-dir", str(cache_packages_dir)], cwd=bencao_src)

        # 同时把基础构建工具也带上，确保万无一失
        run_cmd([sys.executable, "-m", "pip", "download", "setuptools", "hatchling", "uv", "wheel", "packaging", "--dest", str(cache_packages_dir)])
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")    
    # 4. 复制已构建的前端
    print_step("Copying Pre-built Web Frontend...")
    # run_cmd(["npm", "run", "build"], cwd=root_dir / "web", shell=True)
    shutil.copytree(web_dist, dist_dir / "web" / "dist", dirs_exist_ok=True)
    print("  Web frontend copied successfully.")

    # 4.5 集成 bencao-graph 知识库
    print("=========================================")
    print("Integrating bencao-graph knowledge base...")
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

        # 精确复制嵌入式图数据库，排除 raw 大文件
        print("  Copying Kuzu database and essential data...")
        dest_dir = bencao_dist / "data"
        dest_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Kuzu Databases (Legacy and CMKG)
        for db_name in ["kuzu_db", "cmkg_kuzu_db"]:
            bencao_db_src = bencao_src / "data" / db_name
            if bencao_db_src.exists():
                if bencao_db_src.is_dir():
                    shutil.copytree(bencao_db_src, dest_dir / db_name, dirs_exist_ok=True)
                else:
                    shutil.copy(bencao_db_src, dest_dir / db_name)
            else:
                if db_name == "cmkg_kuzu_db":
                    print(f"  WARNING: data/{db_name} not found in bencao-graph. CMKG knowledge base might be missing.")
            
        # Copy docs_metadata.db
        docs_db = bencao_src / "data" / "docs_metadata.db"
        if docs_db.exists():
            shutil.copy(docs_db, dest_dir / "docs_metadata.db")
            
        # Copy intent files
        bencao_intent_src = bencao_src / "data" / "intent"
        if bencao_intent_src.exists():
            shutil.copytree(bencao_intent_src, dest_dir / "intent", dirs_exist_ok=True)
            
        # Copy model files (offline embedding models if present)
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
            shutil.copytree(bencao_model_src, dest_dir / "model", dirs_exist_ok=True)
            
        # Copy essential processed data (nodes_*.csv for NLU)
        processed_src = bencao_src / "data" / "processed"
        if processed_src.exists():
            dest_processed = dest_dir / "processed"
            dest_processed.mkdir(parents=True, exist_ok=True)
            for csv_file in processed_src.glob("nodes_*.csv"):
                shutil.copy(csv_file, dest_processed / csv_file.name)
            
            # Phase 11: Copy CMKG processed nodes if they exist
            bencao_cmkg_processed_src = processed_src / "cmkg"
            if bencao_cmkg_processed_src.exists():
                dest_cmkg_processed_dir = dest_processed / "cmkg"
                dest_cmkg_processed_dir.mkdir(parents=True, exist_ok=True)
                for csv_file in bencao_cmkg_processed_src.glob("nodes_*.csv"):
                    shutil.copy(csv_file, dest_cmkg_processed_dir / csv_file.name)

        print("  bencao-graph integrated successfully.")
    else:
        print(f"  WARNING: bencao-graph source not found at {bencao_src}. Skipping integration.")
    
    
    import re
    version = "1.0.0"
    pyproject_path = root_dir / "pyproject.toml"
    if pyproject_path.exists():
        content = pyproject_path.read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', content, re.MULTILINE)
        if match:
            version = match.group(1)

    # 5. 打包为自定义后缀文件 (.ai)
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    print_step(f"Packaging project into NanoMate_v{version}_{now_str}.ai...")
    archive_name = f"NanoMate_v{version}_{now_str}_win.ai"
    archive_path = release_dir / archive_name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(dist_dir)
                zf.write(file_path, arcname)
    
    print(f"  Archive created: {archive_path}")
    
    # 6. 生成 Windows 一键启动脚本
    print_step("Generating Launch Scripts...")

    win_script = release_dir / "start_win.bat"
    win_script_content = r"""@echo off
setlocal enabledelayedexpansion

:: 设置字符集为 UTF-8
chcp 65001 >nul

set TARGET_DIR=%USERPROFILE%\.nanobot_app
set LOG_DIR=%TARGET_DIR%\logs
set STARTUP_LOG=%LOG_DIR%\startup.log

if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo [%DATE% %TIME%] --- NanoMate Startup Session --- >> "%STARTUP_LOG%"

:: Find Archive
set "AI_FILE="
for /f "delims=" %%I in ('dir /b /a-d /o-n "%~dp0NanoMate*.ai" 2^>nul') do (
    set "AI_FILE=%%I"
    goto :found_ai
)
:found_ai
if "!AI_FILE!"=="" (
    set "AI_FILE={archive_name}"
)

set "INSTALL_FLAG=%TARGET_DIR%\.installed_!AI_FILE!"

if exist "%INSTALL_FLAG%" (
    echo NanoMate !AI_FILE! is already installed.
    echo [%DATE% %TIME%] Found install flag for !AI_FILE!, skipping extraction... >> "%STARTUP_LOG%"
    cd /d "%TARGET_DIR%"
    goto :start_services
)

echo Initializing NanoMate environment...
echo [%DATE% %TIME%] Initializing NanoMate environment... >> "%STARTUP_LOG%"

:: Stop old services
echo Stopping old services...
echo [%DATE% %TIME%] Stopping old services... >> "%STARTUP_LOG%"
taskkill /F /FI "WINDOWTITLE eq NanoMate_GUI*" >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'run_gui.*\.py|uvicorn main:app|nanobot gateway' } | Stop-Process -Force" >nul 2>&1
powershell -NoProfile -Command "Get-Process python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\.nanobot_app\.venv\*' } | Stop-Process -Force" >nul 2>&1
timeout /t 2 /nobreak >nul

:: Clean old folders
echo Cleaning up old code directories...
echo [%DATE% %TIME%] Cleaning up old code directories... >> "%STARTUP_LOG%"
set "DIRS_TO_CLEAN=backend nanobot web packages nanomate_ext tools"
for %%D in (%DIRS_TO_CLEAN%) do (
    if exist "%TARGET_DIR%\%%D" (
        rmdir /s /q "%TARGET_DIR%\%%D" 2>nul
        if exist "%TARGET_DIR%\%%D" (
            echo [WARNING] %%D is locked. Attempting to rename...
            echo [%DATE% %TIME%] [WARNING] %%D locked, renaming... >> "%STARTUP_LOG%"
            set "BAK_NAME=%%D_bak_!RANDOM!"
            move "%TARGET_DIR%\%%D" "%TARGET_DIR%\!BAK_NAME!" >nul 2>&1
            if exist "%TARGET_DIR%\%%D" (
                echo [ERROR] Failed to clean or rename %%D. Please close any programs using this folder.
                echo [%DATE% %TIME%] [ERROR] Failed to clean %%D. >> "%STARTUP_LOG%"
                pause
                exit /b 1
            )
            :: Try to delete the backup folder in the background
            start /b cmd /c "rmdir /s /q ""%TARGET_DIR%\!BAK_NAME!"" >nul 2>&1"
        )
    )
)

if not exist "%~dp0!AI_FILE!" (
    echo [ERROR] NanoMate archive ^(.ai^) not found in %~dp0
    echo [%DATE% %TIME%] [ERROR] Archive !AI_FILE! not found. >> "%STARTUP_LOG%"
    pause
    exit /b 1
)

echo Unpacking !AI_FILE!...
echo [%DATE% %TIME%] Unpacking !AI_FILE!... >> "%STARTUP_LOG%"
tar -xf "%~dp0!AI_FILE!" -C "%TARGET_DIR%" >> "%STARTUP_LOG%" 2>&1
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] Failed to extract !AI_FILE! archive!
    echo [%DATE% %TIME%] [ERROR] Failed to extract archive. >> "%STARTUP_LOG%"
    type "%STARTUP_LOG%"
    pause
    exit /b 1
)

cd /d "%TARGET_DIR%"

:: ====================== Offline Environment ======================
echo Setting up offline environment...
echo [%DATE% %TIME%] Setting up offline environment... >> "%STARTUP_LOG%"

set "UV_EXE=%TARGET_DIR%\tools\uv.exe"
set "PYTHON_EXE=%TARGET_DIR%\tools\python\python.exe"

if not exist "!UV_EXE!" (
    echo [ERROR] Embedded uv.exe not found!
    echo [%DATE% %TIME%] [ERROR] Embedded uv.exe not found! >> "%STARTUP_LOG%"
    pause
    exit /b 1
)

if not exist "!PYTHON_EXE!" (
    echo [ERROR] Embedded python.exe not found!
    echo [%DATE% %TIME%] [ERROR] Embedded python.exe not found! >> "%STARTUP_LOG%"
    pause
    exit /b 1
)

:: Create Virtual Environment using embedded tools
if not exist .venv (
    "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "%STARTUP_LOG%" 2>&1
    echo [%DATE% %TIME%] Venv created. >> "%STARTUP_LOG%"
)

:: Ensure MSVC Runtime DLLs are available for PyArmor
if exist "%TARGET_DIR%\tools\dlls" (
    echo Copying MSVC Runtime DLLs...
    echo [%DATE% %TIME%] Copying MSVC DLLs to .venv\Scripts... >> "%STARTUP_LOG%"
    copy /Y "%TARGET_DIR%\tools\dlls\*.dll" "%TARGET_DIR%\.venv\Scripts\" >nul 2>&1
    copy /Y "%TARGET_DIR%\tools\dlls\*.dll" "%TARGET_DIR%\" >nul 2>&1
)

:: ====================== Dependencies ======================
echo Installing dependencies...
echo [%DATE% %TIME%] Installing dependencies... >> "%STARTUP_LOG%"

if exist "packages" (
    echo Using offline cache...
    "!UV_EXE!" sync --all-extras --no-index --find-links packages > logs\install.log 2>&1
    if !ERRORLEVEL! NEQ 0 (
        echo Offline install failed, trying online...
        "!UV_EXE!" sync --all-extras > logs\install.log 2>&1
    )
    if exist "bencao-graph" (
        echo Installing bencao-graph dependencies offline...
        cd bencao-graph
        if not exist .venv (
            "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "..\logs\install.log" 2>&1
        )
        "!UV_EXE!" sync --all-extras --no-index --find-links ..\packages >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 (
             echo bencao-graph offline sync failed, trying online...
             "!UV_EXE!" sync --all-extras >> "..\logs\install.log" 2>&1
        )
        cd ..
    )
) else (
    echo No offline cache found, installing online...
    "!UV_EXE!" sync --all-extras > logs\install.log 2>&1
    if exist "bencao-graph" (
        echo Installing bencao-graph dependencies online...
        cd bencao-graph
        if not exist .venv (
            "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "..\logs\install.log" 2>&1
        )
        "!UV_EXE!" sync --all-extras >> "..\logs\install.log" 2>&1
        cd ..
    )
)

:: ====================== Create Desktop and Startup Shortcuts ======================
echo Creating Desktop and Startup Shortcuts...
set SHORTCUT_VBS="%TARGET_DIR%\create_shortcut.vbs"
echo Set oWS = WScript.CreateObject("WScript.Shell") > !SHORTCUT_VBS!

:: Desktop Shortcut
echo sLinkFile = "%USERPROFILE%\Desktop\NanoMate.lnk" >> !SHORTCUT_VBS!
echo Set oLink = oWS.CreateShortcut(sLinkFile) >> !SHORTCUT_VBS!
echo oLink.TargetPath = "%~dp0start_win.bat" >> !SHORTCUT_VBS!
echo oLink.Arguments = "" >> !SHORTCUT_VBS!
echo oLink.WorkingDirectory = "%~dp0" >> !SHORTCUT_VBS!
echo oLink.IconLocation = "%TARGET_DIR%\nanomate_tray.ico" >> !SHORTCUT_VBS!
echo oLink.WindowStyle = 7 >> !SHORTCUT_VBS!
echo oLink.Save >> !SHORTCUT_VBS!

:: Auto-start (Boot) Shortcut
echo sStartupPath = oWS.SpecialFolders("Startup") >> !SHORTCUT_VBS!
echo sStartupLink = sStartupPath ^& "\NanoMate.lnk" >> !SHORTCUT_VBS!
echo Set oLink2 = oWS.CreateShortcut(sStartupLink) >> !SHORTCUT_VBS!
echo oLink2.TargetPath = "%~dp0start_win.bat" >> !SHORTCUT_VBS!
echo oLink2.Arguments = "" >> !SHORTCUT_VBS!
echo oLink2.WorkingDirectory = "%~dp0" >> !SHORTCUT_VBS!
echo oLink2.IconLocation = "%TARGET_DIR%\nanomate_tray.ico" >> !SHORTCUT_VBS!
echo oLink2.WindowStyle = 7 >> !SHORTCUT_VBS!
echo oLink2.Save >> !SHORTCUT_VBS!

cscript //nologo !SHORTCUT_VBS! >> "%STARTUP_LOG%" 2>&1
del !SHORTCUT_VBS!

:: 清理旧标志，写入新标志
del "%TARGET_DIR%\.installed_*.ai" 2>nul
echo 1 > "%INSTALL_FLAG%"
echo [%DATE% %TIME%] Installation completed. Wrote flag %INSTALL_FLAG% >> "%STARTUP_LOG%"

:start_services
:: ====================== Start Services ======================
echo Starting NanoMate GUI...
echo [%DATE% %TIME%] Starting GUI via VBS wrapper... >> "%STARTUP_LOG%"

set PYTHONUTF8=1
set "LAUNCH_VBS=%TARGET_DIR%\launch_gui.vbs"

:: Add tools directory to PATH so `uv` executable can be found during runtime
set "PATH=%TARGET_DIR%\tools;%PATH%"

:: Create a temporary VBScript to launch python.exe silently (window style 0)
:: This preserves the Console Handle required by winpty/ptyprocess but hides the CMD window.
(
    echo Set oWS = WScript.CreateObject^("WScript.Shell"^)
    echo sCmd = "cmd /c " ^& Chr^(34^) ^& ".venv\Scripts\python.exe run_gui_win.py > logs\gui.log 2>&1" ^& Chr^(34^)
    echo oWS.Run sCmd, 0, False
) > "!LAUNCH_VBS!"

:: Execute the wrapper
cscript //nologo "!LAUNCH_VBS!"

echo.
echo =========================================
echo   NanoMate GUI started successfully!
echo   It is now running in the background.
echo   Check logs at: %TARGET_DIR%\logs\gui.log
echo   Desktop shortcut 'NanoMate' has been created.
echo   Auto-start (Boot) shortcut has been created.
echo =========================================
echo.

:: Cleanly exit the batch file without waiting
exit /b 0
"""
    win_script.write_text(win_script_content.replace("{archive_name}", archive_name), encoding="utf-8")
    
    print_step("Release package successfully created!")
    print(f"Directory: {Colors.BOLD}{release_dir}{Colors.RESET}")
    print("Files to distribute:")
    print(f"  - {archive_name} (The protected source archive)")
    print("  - start_win.bat (Windows Launcher)")

if __name__ == "__main__":
    main()
