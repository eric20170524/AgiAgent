@echo off
setlocal enabledelayedexpansion

:: ==============================================================================
:: AGI Agent & NanoMate & Agent-OS Unified Startup Script (Windows Batch)
:: 编码说明: 本文件以 UTF-8 无 BOM 保存，chcp 65001 切换控制台到 UTF-8
::   - 进程清理: 终止旧的 run_gui_win.py / run_api.py 等实例
::   - Redis 检测: 验证并启动 Redis 服务或后台服务器
::   - 启动器: 通过 NanoMate 的 .venv python 执行根目录 run_gui_win.py
:: ==============================================================================

:: 切换控制台编码为 UTF-8，支持中文显示
:: 注意：该命令本身会设置 errorlevel，需立即清除
chcp 65001 >nul 2>&1
ver >nul

set "SCRIPT_DIR=%~dp0"
:: 去掉末尾反斜杠
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

echo ============================================================
echo    AgiAgent 统一启动器 (NanoMate ^& Agent-OS)
echo ============================================================

:: ------------------------------------------------------------------------------
:: Step 1: 清理旧进程
:: ------------------------------------------------------------------------------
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

timeout /t 1 /nobreak >nul
ver >nul

:: ------------------------------------------------------------------------------
:: Step 2: 检测 / 启动 Redis
:: ------------------------------------------------------------------------------
echo.
echo [Step 2] 正在检测 Redis 状态...

set "REDIS_RUNNING=0"
for /f "tokens=*" %%i in ('redis-cli ping 2^>nul') do (
    if /i "%%i"=="PONG" set "REDIS_RUNNING=1"
)

if "!REDIS_RUNNING!"=="0" (
    echo    警告: Redis 未运行。

    :: 尝试启动 Windows Redis 服务
    set "SERVICE_STARTED=0"
    for %%s in (redis Redis Memurai) do (
        sc query "%%s" >nul 2>&1
        if !errorlevel!==0 (
            echo    正在启动 Windows 服务: %%s ...
            sc start "%%s" >nul 2>&1
            timeout /t 2 /nobreak >nul
            set "SERVICE_STARTED=1"
        )
    )
    ver >nul

    if "!SERVICE_STARTED!"=="0" (
        :: 尝试直接启动 redis-server
        where redis-server >nul 2>&1
        if !errorlevel!==0 (
            echo    正在以最小化窗口启动 redis-server ...
            start /min "Redis Server" redis-server
            timeout /t 2 /nobreak >nul
        ) else (
            echo    警告: PATH 中未找到 redis-server。
        )
        ver >nul
    )

    :: 再次验证
    set "REDIS_RUNNING=0"
    for /f "tokens=*" %%i in ('redis-cli ping 2^>nul') do (
        if /i "%%i"=="PONG" set "REDIS_RUNNING=1"
    )

    if "!REDIS_RUNNING!"=="0" (
        echo.
        echo 错误: 无法启动 Redis。请手动执行 redis-server 后重试。
        pause
        exit /b 1
    )
)
echo    OK: Redis 运行正常。

:: ------------------------------------------------------------------------------
:: Step 3: 启动 run_gui_win.py
:: ------------------------------------------------------------------------------
echo.
echo [Step 3] 正在启动 AgiAgent 控制中心...
echo ============================================================

cd /d "%SCRIPT_DIR%"

set "VENV_PYTHON="
set "NANOMATE_PYTHON=%SCRIPT_DIR%\NanoMate\.venv\Scripts\python.exe"
set "ROOT_PYTHON=%SCRIPT_DIR%\.venv\Scripts\python.exe"

:: 优先使用 NanoMate venv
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

:: 回退到根目录 venv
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

:: 尝试用 uv 自动创建 NanoMate 环境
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

:: 启动程序
if defined VENV_PYTHON (
    "%VENV_PYTHON%" "%SCRIPT_DIR%\run_gui_win.py"
) else (
    :: 最终回退到系统 Python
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

:: ==============================================================================
:: 子程序: 按命令行模式匹配并终止进程（兼容 Windows 10/11，不依赖 wmic）
:: ==============================================================================
:kill_pattern
set "PAT=%~1"
for /f "tokens=2 delims=," %%p in (
    'tasklist /FO CSV /NH 2^>nul ^| findstr /i "python"'
) do (
    set "MAYBE_PID=%%~p"
    :: 用 tasklist 无法直接过滤命令行，改用 PowerShell 单行查询
)
:: PowerShell 单行：查找包含 PAT 的进程并 kill（不依赖 wmic，兼容 Win11）
powershell -NoProfile -NonInteractive -Command ^
    "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%PAT%*' -and $_.ProcessId -ne $PID } | ForEach-Object { Write-Host ('   终止进程: ' + $_.Name + ' (PID=' + $_.ProcessId + ')'); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
ver >nul
goto :eof
