@echo off
chcp 65001 >nul 2>&1

rem ==============================================================================
rem AgiAgent Launcher (NanoMate & Agent-OS)
rem ==============================================================================

setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

echo ============================================================
echo    AgiAgent 统一启动器 (NanoMate ^& Agent-OS)
echo ============================================================

rem ------------------------------------------------------------------------------
rem Step 1: 清理旧进程
rem ------------------------------------------------------------------------------
echo.
echo [Step 1] 正在清理旧的 GUI 和后端进程...

call :kill_pattern "run_gui.py"
call :kill_pattern "run_gui_win.py"
call :kill_pattern "run_api.py"
call :kill_pattern "daemon.py"
call :kill_pattern "uvicorn"
call :kill_pattern "run_nanomate.py"
call :kill_pattern "nanobot"
call :kill_pattern "vite"

ping 127.0.0.1 -n 2 >nul
ver >nul

rem ------------------------------------------------------------------------------
rem Step 2: 本地数据库架构验证
rem ------------------------------------------------------------------------------
echo.
echo [Step 2] AgiAgent 已启用 SQLite 本地数据库架构，无需依赖 Redis 服务。

rem ------------------------------------------------------------------------------
rem Step 3: 启动 run_gui_win.py
rem ------------------------------------------------------------------------------
echo.
echo [Step 3] 正在启动 AgiAgent 控制中心...
echo ============================================================

cd /d "%SCRIPT_DIR%"

set "VENV_PYTHON="
set "NANOMATE_PYTHON=%SCRIPT_DIR%\NanoMate\.venv\Scripts\python.exe"
set "ROOT_PYTHON=%SCRIPT_DIR%\.venv\Scripts\python.exe"

rem 优先使用 NanoMate venv
if exist "%NANOMATE_PYTHON%" (
    "%NANOMATE_PYTHON%" -c "import winpty" >nul 2>&1
    if !errorlevel!==0 (
        set "VENV_PYTHON=%NANOMATE_PYTHON%"
        echo    使用 NanoMate 虚拟环境 Python。
    ) else (
        echo    警告: NanoMate\.venv 中缺少 pywinpty，跳过。
    )
    ver >nul
)

rem 回退到根目录 venv
if not defined VENV_PYTHON (
    if exist "%ROOT_PYTHON%" (
        "%ROOT_PYTHON%" -c "import winpty" >nul 2>&1
        if !errorlevel!==0 (
            set "VENV_PYTHON=%ROOT_PYTHON%"
            echo    使用根目录虚拟环境 Python。
        ) else (
            echo    警告: 根目录 .venv 中缺少 pywinpty，跳过。
        )
        ver >nul
    )
)

rem 尝试用 uv 自动创建 NanoMate 环境
if not defined VENV_PYTHON (
    where uv >nul 2>&1
    if !errorlevel!==0 (
        echo    正在用 uv 初始化 NanoMate 虚拟环境...
        pushd "%SCRIPT_DIR%\NanoMate"
        uv sync --python 3.11 --all-extras
        popd
        if exist "%NANOMATE_PYTHON%" (
            "%NANOMATE_PYTHON%" -c "import winpty" >nul 2>&1
            if !errorlevel!==0 (
                set "VENV_PYTHON=%NANOMATE_PYTHON%"
            )
            ver >nul
        )
    )
    ver >nul
)

rem 启动程序
if defined VENV_PYTHON (
    "%VENV_PYTHON%" "%SCRIPT_DIR%\run_gui_win.py"
) else (
    rem 最终回退到系统 Python
    where python >nul 2>&1
    if !errorlevel!==0 (
        python -c "import winpty" >nul 2>&1
        if !errorlevel!==0 (
            echo    警告: 未找到可用虚拟环境，使用系统 Python。
            python "%SCRIPT_DIR%\run_gui_win.py"
        ) else (
            echo 错误: 未找到包含 pywinpty 的可用 Python。
            echo       请安装 uv 或在 NanoMate 中运行依赖安装后重试。
            pause
            exit /b 1
        )
        ver >nul
    ) else (
        echo 错误: PATH 中未找到 python 命令。
        pause
        exit /b 1
    )
)

goto :eof

rem ==============================================================================
rem 子程序: 按命令行模式匹配并终止进程（兼容 Windows 10/11，不依赖 wmic）
rem ==============================================================================
:kill_pattern
set "PAT=%~1"
for /f "tokens=2 delims=," %%p in (
    'tasklist /FO CSV /NH 2^>nul ^| findstr /i "python"'
) do (
    set "MAYBE_PID=%%~p"
    rem 用 tasklist 无法直接过滤命令行，改用 PowerShell 单行查询
)
rem PowerShell 单行：查找包含 PAT 的进程并 kill（不依赖 wmic，兼容 Win11）
powershell -NoProfile -NonInteractive -Command ^
    "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%PAT%*' -and $_.ProcessId -ne $PID } | ForEach-Object { Write-Host ('   终止进程: ' + $_.Name + ' (PID=' + $_.ProcessId + ')'); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
ver >nul
goto :eof
