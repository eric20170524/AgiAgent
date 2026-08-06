@echo off
chcp 65001 >nul 2>&1

rem ==============================================================================
rem AgiAgent Launcher (NanoMate & Agent-OS)
rem Uses the single root .venv_build Python environment.
rem ==============================================================================

setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

echo ============================================================
echo    AgiAgent Unified Launcher (NanoMate ^& Agent-OS)
echo ============================================================

rem ------------------------------------------------------------------------------
rem Step 1: Stop old processes
rem ------------------------------------------------------------------------------
echo.
echo [Step 1] Stopping old GUI and backend processes...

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
rem Step 2: Local database note & frontend build check
rem ------------------------------------------------------------------------------
echo.
echo [Step 2] AgiAgent uses the local SQLite database architecture.

if not exist "%SCRIPT_DIR%\NanoMate\web\dist" (
    where npm >nul 2>&1
    if !errorlevel!==0 (
        echo [Step 2] NanoMate\web\dist is missing. Building NanoMate frontend...
        cd /d "%SCRIPT_DIR%\NanoMate\web"
        call npm install
        call npm run build
        cd /d "%SCRIPT_DIR%"
    ) else (
        echo Warning: NanoMate\web\dist is missing and npm was not found.
    )
)

if exist "%SCRIPT_DIR%\agent-os-web" (
    if not exist "%SCRIPT_DIR%\agent-os-web\dist" (
        where npm >nul 2>&1
        if !errorlevel!==0 (
            echo [Step 2] agent-os-web\dist is missing. Building Agent-OS frontend...
            cd /d "%SCRIPT_DIR%\agent-os-web"
            call npm install
            call npm run build
            cd /d "%SCRIPT_DIR%"
        ) else (
            echo Warning: agent-os-web\dist is missing and npm was not found.
        )
    )
)

rem ------------------------------------------------------------------------------
rem Step 3: Start run_gui_win.py using NanoMate's .venv
rem ------------------------------------------------------------------------------
echo.
echo [Step 3] Starting AgiAgent Control Center...
echo ============================================================

cd /d "%SCRIPT_DIR%"

where uv >nul 2>&1
set "HAS_UV=!errorlevel!"

if exist "%SCRIPT_DIR%\NanoMate" (
    set "NANOMATE_PYTHON=%SCRIPT_DIR%\NanoMate\.venv\Scripts\python.exe"
    if not exist "!NANOMATE_PYTHON!" (
        if !HAS_UV!==0 (
            echo [Step 3] Setting up NanoMate virtual environment with uv...
            cd /d "%SCRIPT_DIR%\NanoMate"
            uv sync --python 3.12 --all-extras
            cd /d "%SCRIPT_DIR%"
        )
    )
)

if exist "%SCRIPT_DIR%\agent-os" (
    set "AGENTOS_PYTHON=%SCRIPT_DIR%\agent-os\.venv\Scripts\python.exe"
    if not exist "!AGENTOS_PYTHON!" (
        if !HAS_UV!==0 (
            echo [Step 3] Setting up Agent-OS virtual environment with uv...
            cd /d "%SCRIPT_DIR%\agent-os"
            uv sync --python 3.12
            cd /d "%SCRIPT_DIR%"
        )
    )
)

set "VENV_PYTHON=%SCRIPT_DIR%\NanoMate\.venv\Scripts\python.exe"

if not exist "%VENV_PYTHON%" (
    set "VENV_PYTHON=%SCRIPT_DIR%\.venv_build\Scripts\python.exe"
    echo [Step 3] Dedicated NanoMate virtual environment not found. Falling back to .venv_build...
)

if not exist "%VENV_PYTHON%" (
    echo Error: No usable Python environment found.
    echo        Please install uv or ensure NanoMate/.venv or .venv_build is prepared.
    pause
    exit /b 1
)

"%VENV_PYTHON%" --version >nul 2>&1
if not !errorlevel!==0 (
    echo Error: Python cannot start:
    echo        %VENV_PYTHON%
    "%VENV_PYTHON%" --version
    pause
    exit /b 1
)
ver >nul

"%VENV_PYTHON%" -c "import winpty" >nul 2>&1
if not !errorlevel!==0 (
    echo Warning: Selected Python environment is missing pywinpty. The embedded terminal may not work.
    echo          To enable it, install pywinpty.
)
ver >nul

echo    Using virtual environment:
echo    %VENV_PYTHON%
"%VENV_PYTHON%" "%SCRIPT_DIR%\run_gui_win.py"

goto :eof

rem ==============================================================================
rem Subroutine: match command line pattern and terminate processes.
rem ==============================================================================
:kill_pattern
set "PAT=%~1"
for /f "tokens=2 delims=," %%p in (
    'tasklist /FO CSV /NH 2^>nul ^| findstr /i "python"'
) do (
    set "MAYBE_PID=%%~p"
    rem tasklist cannot filter command lines directly; PowerShell handles it below.
)
powershell -NoProfile -NonInteractive -Command ^
    "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%PAT%*' -and $_.ProcessId -ne $PID } | ForEach-Object { Write-Host ('   Stopping process: ' + $_.Name + ' (PID=' + $_.ProcessId + ')'); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
ver >nul
goto :eof
