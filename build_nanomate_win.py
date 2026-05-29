#!/usr/bin/env python3
"""
NanoMate Release Builder for Windows (Modular Package)

此脚本用于构建 NanoMate Windows 独立发布版本：
1. 使用 PyArmor 对 Python 源代码（nanobot和backend）进行保护。
2. 收集预构建好的前端 (NanoMate/web/dist)。
3. 打包为 `NanoMate_v{version}_{date}_win.ai` 文件。
4. 生成 Windows 一键启动脚本，支持检测并联合解压 bencao-graph.ai 和 agent-os.ai。
"""

import os
import sys
import shutil
import subprocess
import zipfile
import datetime
import re
from pathlib import Path

# 防止 Windows 终端下 UnicodeEncodeError
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass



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
        run_env = env if env is not None else os.environ.copy()
        run_env.pop("PYTHONPATH", None)
        subprocess.run(cmd, cwd=cwd, shell=shell, check=True, env=run_env)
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
    workspace_root = Path(__file__).resolve().parent
    nanomate_dir = workspace_root / "NanoMate"
    release_dir = workspace_root / "release_build_win"
    dist_dir = release_dir / "nanomate_dist"
    web_dist = nanomate_dir / "web" / "dist"
    
    print(f"{Colors.BOLD}Starting NanoMate Release Build for Windows...{Colors.RESET}")
    
    if sys.platform != "win32":
        print_warning("You are running the Windows build script on a non-Windows platform. Cross-compiling may have unexpected results.")

    check_dependencies()
    
    if dist_dir.exists():
        print("  Cleaning up old nanomate dist directory...")
        try:
            shutil.rmtree(dist_dir)
        except Exception as e:
            print_warning(f"Failed to clean {dist_dir}: {e}")
            
    if release_dir.exists():
        print("  Cleaning up old NanoMate .ai packages...")
        for item in release_dir.glob("NanoMate*.ai"):
            try:
                item.unlink()
            except Exception as e:
                print_warning(f"Failed to delete {item}: {e}")
    else:
        release_dir.mkdir(parents=True, exist_ok=True)
                
    dist_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. 安装 PyArmor 进行代码混淆保护
    print_step("Installing PyArmor for code obfuscation...")
    run_cmd(["uv", "pip", "install", "--system", "pyarmor>=8.0.0"])
    
    # 2. 混淆 Python 源代码
    print_step("Obfuscating core Python modules for Windows...")
    platforms = ["--platform", "windows.x86_64"]

    print("  Copying nanobot core (no obfuscation)...")
    nanobot_src_dir = nanomate_dir / "nanobot_core" / "nanobot"
    shutil.copytree(nanobot_src_dir, dist_dir / "nanobot", dirs_exist_ok=True)
    
    bridge_src_dir = nanomate_dir / "nanobot_core" / "bridge"
    if bridge_src_dir.exists():
        print("  Copying nanobot bridge...")
        shutil.copytree(bridge_src_dir, dist_dir / "nanobot" / "bridge", dirs_exist_ok=True)

    # 混淆 backend/app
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
    pkg_version = version_match.group(1) if version_match else "1.0.0"
    pyproject_content = pyproject_content.replace('"nanobot_core/nanobot', '"nanobot')
    pyproject_content = pyproject_content.replace('"nanobot_core/bridge', '"nanobot/bridge')
    (dist_dir / "pyproject.toml").write_text(pyproject_content, encoding="utf-8")
    
    if (nanomate_dir / "uv.lock").exists():
        shutil.copy(nanomate_dir / "uv.lock", dist_dir / "uv.lock")
        
    for doc_file in ["README.md", "README-cn.md", "LICENSE", "nanomate_tray.png", "nanomate_tray.ico"]:
        if (nanomate_dir / doc_file).exists():
            shutil.copy(nanomate_dir / doc_file, dist_dir / doc_file)
    
    # 3. 下载离线依赖包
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

    # Skip copying Redis (rely on user's manual installation)
    print("  Skipping copying Redis to tools/redis (users should install Redis themselves)...")

    # 提取 Python 3.11 运行环境及必要的 C 运行库
    print("  Locating uv-managed Python 3.11...")
    try:
        print("    Ensuring standalone Python 3.11 is installed...")
        subprocess.run(["uv", "python", "install", "3.11"], check=True, capture_output=True)
        python_find_res = subprocess.run(["uv", "python", "find", "3.11", "--system"], capture_output=True, text=True, check=True)
        python_exe_path = Path(python_find_res.stdout.strip())
        python_install_dir = python_exe_path.parent
        if python_exe_path.name.lower() == "scripts":
             python_install_dir = python_install_dir.parent
        
        print(f"  Copying Python 3.11 from {python_install_dir} to tools/python...")
        shutil.copytree(python_install_dir, tools_dir / "python", dirs_exist_ok=True)
        
        # 收集关键的 C 运行库
        dlls_dir = tools_dir / "dlls"
        dlls_dir.mkdir(parents=True, exist_ok=True)
        print(f"  Collecting MSVC Runtime DLLs into {dlls_dir}...")
        for dll_name in ["vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"]:
            dll_src = python_install_dir / dll_name
            if dll_src.exists():
                shutil.copy(dll_src, dlls_dir / dll_name)
                print(f"    - Copied {dll_name}")
            else:
                sys32_src = Path("C:/Windows/System32") / dll_name
                if sys32_src.exists():
                    shutil.copy(sys32_src, dlls_dir / dll_name)
                    print(f"    - Copied {dll_name} from System32")
    except subprocess.CalledProcessError as e:
        print_error("Failed to find Python 3.11 via uv. Ensure 'uv python install 3.11' was run.")
        sys.exit(1)

    import hashlib
    uv_lock_path = nanomate_dir / "uv.lock"
    pkg_cache_dir = workspace_root / ".pkg_cache_nanomate_win"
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
        print("  Using cached dependencies from .pkg_cache_nanomate_win")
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

        run_cmd([sys.executable, "-m", "pip", "wheel"] + pip_args + ["-r", str(req_file), "--wheel-dir", str(cache_packages_dir)], cwd=workspace_root)
        run_cmd([sys.executable, "-m", "pip", "download"] + pip_args + ["setuptools", "hatchling", "uv", "wheel", "packaging", "--dest", str(cache_packages_dir)])
        
        if current_md5:
            cache_md5_file.write_text(current_md5, encoding="utf-8")
            
        shutil.copytree(cache_packages_dir, packages_dir, dirs_exist_ok=True)
        
    print(f"  Compiled all dependencies to {packages_dir}")    

    # 4. 复制已构建的前端
    print_step("Copying Pre-built Web Frontend...")
    if not web_dist.exists():
        print_warning(f"Frontend dist not found at {web_dist}. Building now...")
        run_cmd(["npm", "install", "--silent"], cwd=nanomate_dir / "web", shell=sys.platform == "win32")
        run_cmd(["npm", "run", "build"], cwd=nanomate_dir / "web", shell=sys.platform == "win32")
        
    shutil.copytree(web_dist, dist_dir / "web" / "dist", dirs_exist_ok=True)
    print("  Web frontend copied successfully.")

    
    # 5. 打包为自定义后缀文件 (.ai)
    now_str = datetime.datetime.now().strftime("%Y%m%d")
    archive_name = f"NanoMate_v{pkg_version}_{now_str}_win.ai"
    print_step(f"Packaging project into {archive_name}...")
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

chcp 65001 >nul
set UV_NO_WORKSPACE=1

set TARGET_DIR=%USERPROFILE%\.nanobot_app
set LOG_DIR=%TARGET_DIR%\logs
set STARTUP_LOG=%LOG_DIR%\startup.log

if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo [%DATE% %TIME%] --- NanoMate Startup Session --- >> "%STARTUP_LOG%"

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
    echo NanoMate !AI_FILE! is already installed. Checking other modules...
    echo [%DATE% %TIME%] Found install flag for !AI_FILE!, skipping extraction... >> "%STARTUP_LOG%"
    goto :check_other_modules
)

echo Initializing NanoMate environment...
echo [%DATE% %TIME%] Initializing NanoMate environment... >> "%STARTUP_LOG%"

echo Stopping old services...
echo [%DATE% %TIME%] Stopping old services... >> "%STARTUP_LOG%"
taskkill /F /FI "WINDOWTITLE eq NanoMate_GUI*" >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'run_gui.*\.py|uvicorn main:app|nanobot gateway' } | Stop-Process -Force" >nul 2>&1
powershell -NoProfile -Command "Get-Process python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\.nanobot_app\.venv\*' } | Stop-Process -Force" >nul 2>&1
timeout /t 2 /nobreak >nul

echo Cleaning up old code directories...
echo [%DATE% %TIME%] Cleaning up old code directories... >> "%STARTUP_LOG%"
set "DIRS_TO_CLEAN=backend nanobot web packages nanomate_ext tools"
for %%D in (%DIRS_TO_CLEAN%) do (
    if exist "%TARGET_DIR%\%%D" (
        rmdir /s /q "%TARGET_DIR%\%%D" 2>nul
        if exist "%TARGET_DIR%\%%D" (
            echo [WARNING] %%D is locked. Attempting to rename...
            set "BAK_NAME=%%D_bak_!RANDOM!"
            move "%TARGET_DIR%\%%D" "%TARGET_DIR%\!BAK_NAME!" >nul 2>&1
            start /b cmd /c "rmdir /s /q ""%TARGET_DIR%\!BAK_NAME!"" >nul 2>&1"
        )
    )
)

if not exist "%~dp0!AI_FILE!" (
    echo [ERROR] NanoMate archive ^(.ai^) not found in %~dp0
    pause
    exit /b 1
)

echo Unpacking !AI_FILE!...
tar -xf "%~dp0!AI_FILE!" -C "%TARGET_DIR%" >> "%STARTUP_LOG%" 2>&1
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] Failed to extract !AI_FILE! archive!
    pause
    exit /b 1
)

del "%TARGET_DIR%\.installed_*.ai" 2>nul
echo 1 > "%INSTALL_FLAG%"

:check_other_modules
:: ==================== 检测并解密/解包附加独立模块 ====================
:: Check and unpack bencao-graph.ai
set "BENCAO_AI="
for /f "delims=" %%I in ('dir /b /a-d /o-n "%~dp0bencao-graph*.ai" 2^>nul') do (
    set "BENCAO_AI=%%I"
    goto :found_bencao
)
:found_bencao
if not "!BENCAO_AI!"=="" (
    set "BENCAO_FLAG=%TARGET_DIR%\bencao-graph\.installed_!BENCAO_AI!"
    if exist "!BENCAO_FLAG!" (
        if not exist "%TARGET_DIR%\bencao-graph\pyproject.toml" del "!BENCAO_FLAG!" >nul 2>&1
    )
    if exist "!BENCAO_FLAG!" (
        if not exist "%TARGET_DIR%\bencao-graph\packages" del "!BENCAO_FLAG!" >nul 2>&1
    )
    if not exist "!BENCAO_FLAG!" (
        echo Unpacking bencao-graph: !BENCAO_AI!...
        echo [%DATE% %TIME%] Unpacking !BENCAO_AI! to %TARGET_DIR%\bencao-graph... >> "%STARTUP_LOG%"
        if exist "%TARGET_DIR%\bencao-graph" rmdir /s /q "%TARGET_DIR%\bencao-graph"
        mkdir "%TARGET_DIR%\bencao-graph"
        tar -xf "%~dp0!BENCAO_AI!" -C "%TARGET_DIR%\bencao-graph" >> "%STARTUP_LOG%" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo [ERROR] Failed to extract !BENCAO_AI! archive!
            echo [%DATE% %TIME%] [ERROR] Failed to extract !BENCAO_AI! archive! >> "%STARTUP_LOG%"
            pause
            exit /b 1
        )
        del "%TARGET_DIR%\bencao-graph\.installed_*.ai" >nul 2>&1
        echo 1 > "!BENCAO_FLAG!"
    )
)

:: Check and unpack agent-os.ai
set "AGENTOS_AI="
for /f "delims=" %%I in ('dir /b /a-d /o-n "%~dp0agent-os*.ai" 2^>nul') do (
    set "AGENTOS_AI=%%I"
    goto :found_agentos
)
:found_agentos
if not "!AGENTOS_AI!"=="" (
    set "AGENTOS_FLAG=%TARGET_DIR%\agent-os\.installed_!AGENTOS_AI!"
    if exist "!AGENTOS_FLAG!" (
        if not exist "%TARGET_DIR%\agent-os\pyproject.toml" del "!AGENTOS_FLAG!" >nul 2>&1
    )
    if exist "!AGENTOS_FLAG!" (
        if not exist "%TARGET_DIR%\agent-os\packages" del "!AGENTOS_FLAG!" >nul 2>&1
    )
    if not exist "!AGENTOS_FLAG!" (
        echo Unpacking agent-os...
        if exist "%TARGET_DIR%\agent-os" rmdir /s /q "%TARGET_DIR%\agent-os"
        mkdir "%TARGET_DIR%\agent-os"
        tar -xf "%~dp0!AGENTOS_AI!" -C "%TARGET_DIR%\agent-os" >> "%STARTUP_LOG%" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo [ERROR] Failed to extract !AGENTOS_AI! archive!
            pause
            exit /b 1
        )
        del "%TARGET_DIR%\agent-os\.installed_*.ai" >nul 2>&1
        echo 1 > "!AGENTOS_FLAG!"
    )
)

cd /d "%TARGET_DIR%"

:: ====================== Offline Environment ======================
set "UV_EXE=%TARGET_DIR%\tools\uv.exe"
set "PYTHON_EXE=%TARGET_DIR%\tools\python\python.exe"
set "UV_CACHE_DIR=%TARGET_DIR%\.uv_cache"

if not exist "!UV_EXE!" (
    echo [ERROR] Embedded uv.exe not found!
    pause
    exit /b 1
)

if not exist "!PYTHON_EXE!" (
    echo [ERROR] Embedded python.exe not found!
    pause
    exit /b 1
)

if exist .venv (
    if not exist .venv\Scripts\python.exe (
        echo   [Diagnostic] Corrupted or incomplete NanoMate virtual environment detected. Cleaning up...
        rmdir /s /q .venv >nul 2>&1
        if exist .venv (
            echo   [WARNING] .venv is locked. Attempting to rename...
            set "BAK_NAME=.venv_bak_!RANDOM!"
            move .venv "!BAK_NAME!" >nul 2>&1
            start /b cmd /c "rmdir /s /q ""!BAK_NAME!"" >nul 2>&1"
        )
    )
)
if not exist .venv (
    echo   [Diagnostic] Creating NanoMate virtual environment...
    "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "%STARTUP_LOG%" 2>&1
)
set "NANOMATE_VENV_PY=%TARGET_DIR%\.venv\Scripts\python.exe"

if exist "%TARGET_DIR%\tools\dlls" (
    copy /Y "%TARGET_DIR%\tools\dlls\*.dll" "%TARGET_DIR%\.venv\Scripts\" >nul 2>&1
    copy /Y "%TARGET_DIR%\tools\dlls\*.dll" "%TARGET_DIR%\" >nul 2>&1
)

:: ====================== Dependencies ======================
echo Syncing NanoMate dependencies...
if exist "packages" (
    "!UV_EXE!" sync --python "!NANOMATE_VENV_PY!" --no-dev --all-extras --no-index --find-links packages > logs\install.log 2>&1
    if !ERRORLEVEL! NEQ 0 (
        "!UV_EXE!" sync --python "!NANOMATE_VENV_PY!" --no-dev --all-extras > logs\install.log 2>&1
    )
) else (
    "!UV_EXE!" sync --python "!NANOMATE_VENV_PY!" --no-dev --all-extras > logs\install.log 2>&1
)

if exist "bencao-graph" (
    echo Syncing bencao-graph dependencies...
    echo [%DATE% %TIME%] --- Syncing bencao-graph dependencies --- >> "%STARTUP_LOG%"
    cd bencao-graph
    if exist .venv (
        if not exist .venv\Scripts\python.exe (
            echo   [Diagnostic] Corrupted or incomplete bencao-graph virtual environment detected. Cleaning up...
            rmdir /s /q .venv >nul 2>&1
            if exist .venv (
                echo   [WARNING] .venv is locked. Attempting to rename...
                set "BAK_NAME=.venv_bak_!RANDOM!"
                move .venv "!BAK_NAME!" >nul 2>&1
                start /b cmd /c "rmdir /s /q ""!BAK_NAME!"" >nul 2>&1"
            )
        )
    )
    if not exist .venv (
        echo   Creating virtual environment for bencao-graph...
        echo [%DATE% %TIME%] Creating virtual env... >> "..\logs\install.log"
        "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "..\logs\install.log" 2>&1
    )
    set "BENCAO_VENV_PY=!TARGET_DIR!\bencao-graph\.venv\Scripts\python.exe"
    echo   Installing dependencies from wheels/local mirror...
    set "SYNC_FAILED=0"
    if exist "packages" (
        "!UV_EXE!" pip install --python "!BENCAO_VENV_PY!" --no-index --find-links packages -e . >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo   WARNING: Offline wheel sync failed. Trying online fallback...
            echo [%DATE% %TIME%] Offline wheel sync failed, trying online fallback... >> "..\logs\install.log"
            "!UV_EXE!" pip install --python "!BENCAO_VENV_PY!" -e . >> "..\logs\install.log" 2>&1
            if !ERRORLEVEL! NEQ 0 set "SYNC_FAILED=1"
        )
    ) else (
        "!UV_EXE!" pip install --python "!BENCAO_VENV_PY!" -e . >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 set "SYNC_FAILED=1"
    )
    
    if "!SYNC_FAILED!"=="1" (
        echo.
        echo ============================================================
        echo [ERROR] bencao-graph dependency installation failed!
        echo Please inspect logs\install.log for detailed errors.
        echo showing last 20 lines of logs\install.log below:
        echo ------------------------------------------------------------
        powershell -NoProfile -Command "Get-Content -Path '..\logs\install.log' | Select-Object -Last 20"
        echo ============================================================
        echo.
        pause
    ) else (
        echo   Verifying virtual environment integrity...
        "!BENCAO_VENV_PY!" -c "import sys, kuzu; print('    Python version:', sys.version); print('    Kuzu version:', kuzu.__version__)" >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo.
            echo ============================================================
            echo [ERROR] bencao-graph verification failed!
            echo Core dependencies like Kuzu cannot be loaded inside the venv.
            echo showing error diagnostic output below:
            echo ------------------------------------------------------------
            "!BENCAO_VENV_PY!" -c "import kuzu"
            echo ============================================================
            echo.
            pause
        ) else (
            echo   bencao-graph environment verified successfully.
        )
    )
    cd ..
)

if exist "agent-os" (
    echo Syncing agent-os dependencies...
    echo [%DATE% %TIME%] --- Syncing agent-os dependencies --- >> "%STARTUP_LOG%"
    cd agent-os
    if exist .venv (
        if not exist .venv\Scripts\python.exe (
            echo   [Diagnostic] Corrupted or incomplete agent-os virtual environment detected. Cleaning up...
            rmdir /s /q .venv >nul 2>&1
            if exist .venv (
                echo   [WARNING] .venv is locked. Attempting to rename...
                set "BAK_NAME=.venv_bak_!RANDOM!"
                move .venv "!BAK_NAME!" >nul 2>&1
                start /b cmd /c "rmdir /s /q ""!BAK_NAME!"" >nul 2>&1"
            )
        )
    )
    if not exist .venv (
        echo   Creating virtual environment for agent-os...
        echo [%DATE% %TIME%] Creating virtual env... >> "..\logs\install.log"
        "!UV_EXE!" venv --python "!PYTHON_EXE!" .venv >> "..\logs\install.log" 2>&1
    )
    set "AGENTOS_VENV_PY=!TARGET_DIR!\agent-os\.venv\Scripts\python.exe"
    echo   Installing dependencies from wheels/local mirror...
    set "SYNC_FAILED=0"
    if exist "packages" (
        "!UV_EXE!" pip install --python "!AGENTOS_VENV_PY!" --no-index --find-links packages --find-links ..\packages redis pydantic fastapi uvicorn .. >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo   WARNING: Offline wheel sync failed. Trying online fallback...
            echo [%DATE% %TIME%] Offline wheel sync failed, trying online fallback... >> "..\logs\install.log"
            "!UV_EXE!" pip install --python "!AGENTOS_VENV_PY!" redis pydantic fastapi uvicorn .. >> "..\logs\install.log" 2>&1
            if !ERRORLEVEL! NEQ 0 set "SYNC_FAILED=1"
        )
    ) else (
        "!UV_EXE!" pip install --python "!AGENTOS_VENV_PY!" redis pydantic fastapi uvicorn .. >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 set "SYNC_FAILED=1"
    )
    
    if "!SYNC_FAILED!"=="1" (
        echo.
        echo ============================================================
        echo [ERROR] agent-os dependency installation failed!
        echo Please inspect logs\install.log for detailed errors.
        echo showing last 20 lines of logs\install.log below:
        echo ------------------------------------------------------------
        powershell -NoProfile -Command "Get-Content -Path '..\logs\install.log' | Select-Object -Last 20"
        echo ============================================================
        echo.
        pause
    ) else (
        echo   Verifying virtual environment integrity...
        "!AGENTOS_VENV_PY!" -c "import redis, pydantic, fastapi, uvicorn; print('    Redis, Pydantic, FastAPI, Uvicorn successfully verified.')" >> "..\logs\install.log" 2>&1
        if !ERRORLEVEL! NEQ 0 (
            echo.
            echo ============================================================
            echo [ERROR] agent-os verification failed!
            echo Core dependencies cannot be loaded inside the venv.
            echo showing error diagnostic output below:
            echo ------------------------------------------------------------
            "!AGENTOS_VENV_PY!" -c "import redis, pydantic, fastapi, uvicorn"
            echo ============================================================
            echo.
            pause
        ) else (
            echo   agent-os environment verified successfully.
        )
    )
    cd ..
)

:: ====================== Create Shortcuts ======================
echo Creating Desktop and Startup Shortcuts...
set SHORTCUT_VBS="%TARGET_DIR%\create_shortcut.vbs"
echo Set oWS = WScript.CreateObject("WScript.Shell") > !SHORTCUT_VBS!
echo sLinkFile = "%USERPROFILE%\Desktop\NanoMate.lnk" >> !SHORTCUT_VBS!
echo Set oLink = oWS.CreateShortcut(sLinkFile) >> !SHORTCUT_VBS!
echo oLink.TargetPath = "%~dp0start_win.bat" >> !SHORTCUT_VBS!
echo oLink.WorkingDirectory = "%~dp0" >> !SHORTCUT_VBS!
echo oLink.IconLocation = "%TARGET_DIR%\nanomate_tray.ico" >> !SHORTCUT_VBS!
echo oLink.WindowStyle = 7 >> !SHORTCUT_VBS!
echo oLink.Save >> !SHORTCUT_VBS!

echo sStartupPath = oWS.SpecialFolders("Startup") >> !SHORTCUT_VBS!
echo sStartupLink = sStartupPath ^& "\NanoMate.lnk" >> !SHORTCUT_VBS!
echo Set oLink2 = oWS.CreateShortcut(sStartupLink) >> !SHORTCUT_VBS!
echo oLink2.TargetPath = "%~dp0start_win.bat" >> !SHORTCUT_VBS!
echo oLink2.WorkingDirectory = "%~dp0" >> !SHORTCUT_VBS!
echo oLink2.IconLocation = "%TARGET_DIR%\nanomate_tray.ico" >> !SHORTCUT_VBS!
echo oLink2.WindowStyle = 7 >> !SHORTCUT_VBS!
echo oLink2.Save >> !SHORTCUT_VBS!

cscript //nologo !SHORTCUT_VBS! >> "%STARTUP_LOG%" 2>&1
del !SHORTCUT_VBS!

:: ====================== Redis Detection & Startup ======================
echo Checking Redis status...
set "REDIS_OK=0"
tasklist /FI "IMAGENAME eq redis-server.exe" 2>NUL | find /I /N "redis-server.exe">NUL
if "%ERRORLEVEL%"=="0" set "REDIS_OK=1"

if "!REDIS_OK!"=="0" (
    echo Redis is not running. Attempting to start Windows Redis service...
    set "SERVICE_STARTED=0"
    for %%s in (redis Redis Memurai) do (
        sc query "%%s" >nul 2>&1
        if !errorlevel!==0 (
            echo Starting Windows service: %%s ...
            sc start "%%s" >nul 2>&1
            timeout /t 2 /nobreak >nul
            set "SERVICE_STARTED=1"
        )
    )
    ver >nul

    if "!SERVICE_STARTED!"=="0" (
        where redis-server >nul 2>&1
        if !errorlevel!==0 (
            echo Starting redis-server from PATH...
            start /min "Redis-Server" redis-server.exe >nul 2>&1
            timeout /t 3 /nobreak >nul
        )
    )
    ver >nul

    :: Re-check
    tasklist /FI "IMAGENAME eq redis-server.exe" 2>NUL | find /I /N "redis-server.exe">NUL
    if "%ERRORLEVEL%"=="0" (
        set "REDIS_OK=1"
        echo Redis started successfully.
    ) else (
        echo.
        echo ============================================================
        echo [警告] 未检测到正在运行的 Redis 服务！
        echo AgiAgent/Agent-OS 依赖 Redis，为了保证系统正常运行：
        echo 1. 请自行下载并安装 Redis ^(建议注册为 Windows 服务，如 Redis-x64-3.0.504^)。
        echo 2. 确保 Redis 服务已启动 ^(默认端口 6379^)。
        echo ============================================================
        echo.
        pause
    )
) else (
    echo Redis is already running.
)

:: ====================== Start Services ======================
echo Starting AgiAgent Control Center (NanoMate and Agent-OS)...
set PYTHONUTF8=1
set "LAUNCH_VBS=%TARGET_DIR%\launch_gui.vbs"
set "PATH=%TARGET_DIR%\tools;%PATH%"

(
    echo Set oWS = WScript.CreateObject^("WScript.Shell"^)
    echo sCmd = "cmd /c " ^& Chr^(34^) ^& ".venv\Scripts\python.exe run_gui_win.py > logs\gui.log 2>&1" ^& Chr^(34^)
    echo oWS.Run sCmd, 0, False
) > "!LAUNCH_VBS!"

cscript //nologo "!LAUNCH_VBS!"

echo.
echo =========================================
echo   NanoMate GUI started successfully!
echo   It is now running in the background.
echo   Check logs at: %TARGET_DIR%\logs\gui.log
echo =========================================
echo.
exit /b 0
"""
    win_script.write_text(win_script_content.replace("{archive_name}", archive_name), encoding="utf-8")
    
    print_step("NanoMate Windows package successfully created!")
    print(f"Directory: {Colors.BOLD}{release_dir}{Colors.RESET}")
    print(f"Archive: {archive_name}")


if __name__ == "__main__":
    main()
