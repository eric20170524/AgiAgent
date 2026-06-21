@echo off
setlocal enabledelayedexpansion

set "MODE=workbench"
if not "%BENCAO_MODE%"=="" set "MODE=%BENCAO_MODE%"

if /I "%~1"=="--workbench" (
    set "MODE=workbench"
    shift
    goto :mode_ready
)
if /I "%~1"=="workbench" (
    set "MODE=workbench"
    shift
    goto :mode_ready
)
if /I "%~1"=="--api" (
    set "MODE=api"
    shift
    goto :mode_ready
)
if /I "%~1"=="api" (
    set "MODE=api"
    shift
    goto :mode_ready
)
if /I "%~1"=="--desktop" (
    set "MODE=desktop"
    shift
    goto :mode_ready
)
if /I "%~1"=="desktop" (
    set "MODE=desktop"
    shift
    goto :mode_ready
)
if /I "%~1"=="--help" goto :usage
if /I "%~1"=="-h" goto :usage

:mode_ready
cd /d "%~dp0.."
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo [Error] .venv not found.
    echo Run: uv sync
    exit /b 1
)

if /I "%MODE%"=="desktop" goto :desktop

if /I "%MODE%"=="api" (
    if "%APP_NAME_OVERRIDE%"=="" set "APP_NAME=BenCao-Graph API"
    if not "%APP_NAME_OVERRIDE%"=="" set "APP_NAME=%APP_NAME_OVERRIDE%"
    if "%HOST%"=="" set "HOST=0.0.0.0"
    if "%OPEN_BROWSER%"=="" set "OPEN_BROWSER=0"
    if "%ENTRY_PATH%"=="" set "ENTRY_PATH=/docs"
    if "%RELOAD%"=="" set "RELOAD=1"
) else (
    if "%APP_NAME_OVERRIDE%"=="" set "APP_NAME=BenCao Evidence"
    if not "%APP_NAME_OVERRIDE%"=="" set "APP_NAME=%APP_NAME_OVERRIDE%"
    if "%HOST%"=="" set "HOST=127.0.0.1"
    if "%OPEN_BROWSER%"=="" set "OPEN_BROWSER=1"
    if "%ENTRY_PATH%"=="" set "ENTRY_PATH=/workbench"
    if "%RELOAD%"=="" set "RELOAD=0"
)

if "%PORT%"=="" set "PORT=18010"
if "%AUTO_PORT%"=="" set "AUTO_PORT=1"

set "PREFLIGHT_FILE=%TEMP%\bencao_port_preflight_%RANDOM%.txt"
"%PYTHON%" scripts\port_preflight.py --host %HOST% --port %PORT% --auto-port %AUTO_PORT% > "%PREFLIGHT_FILE%"
for /f "usebackq tokens=1,2 delims==" %%A in ("%PREFLIGHT_FILE%") do (
    if "%%A"=="STATUS" set "PREFLIGHT_STATUS=%%B"
    if "%%A"=="PORT" set "PREFLIGHT_PORT=%%B"
)
del "%PREFLIGHT_FILE%" >nul 2>nul

if "%PREFLIGHT_STATUS%"=="already_running" (
    set "URL=http://%HOST%:%PREFLIGHT_PORT%%ENTRY_PATH%"
    echo %APP_NAME% is already running.
    echo Docs: !URL!
    if "%OPEN_BROWSER%"=="1" start "" "!URL!"
    exit /b 0
)

if "%PREFLIGHT_STATUS%"=="changed" (
    echo [Warning] Port %PORT% is already in use. Switching to %PREFLIGHT_PORT%.
    set "PORT=%PREFLIGHT_PORT%"
) else if "%PREFLIGHT_STATUS%"=="blocked" (
    echo [Error] Port %PORT% is already in use and AUTO_PORT is disabled.
    echo Set PORT to another value, or run with AUTO_PORT=1.
    exit /b 1
)

if not exist "data\cmkg_kuzu_db" if not exist "data\kuzu_db" (
    echo [Warning] No Kuzu database found under data\.
    echo Expected data\cmkg_kuzu_db or data\kuzu_db.
    set /p response="Start %APP_NAME% anyway? (y/N): "
    if /I not "!response!"=="y" if /I not "!response!"=="yes" (
        echo Exiting.
        exit /b 1
    )
)

set "URL=http://%HOST%:%PORT%%ENTRY_PATH%"
echo Starting %APP_NAME%...
echo API:  http://%HOST%:%PORT%
echo Docs: !URL!
echo Stop: Ctrl+C
echo --------------------------------------------------------

if "%OPEN_BROWSER%"=="1" start "" "!URL!"

set "UVICORN_ARGS=app.main:app --host %HOST% --port %PORT%"
if "%RELOAD%"=="1" set "UVICORN_ARGS=%UVICORN_ARGS% --reload"

"%PYTHON%" -m uvicorn %UVICORN_ARGS%
exit /b %ERRORLEVEL%

:desktop
set "DESKTOP_ARGS="
:desktop_args
if "%~1"=="" goto :desktop_run
set DESKTOP_ARGS=!DESKTOP_ARGS! "%~1"
shift
goto :desktop_args

:desktop_run
"%PYTHON%" run_bencao_evidence.py %DESKTOP_ARGS%
exit /b %ERRORLEVEL%

:usage
echo Usage:
echo   bin\start_bencao_evidence.bat [--workbench^|--api^|--desktop] [args]
echo.
echo Modes:
echo   --workbench  Start the local Workbench in a browser. This is the default.
echo   --api        Start the FastAPI docs/dev server profile.
echo   --desktop    Start the pywebview desktop shell via run_bencao_evidence.py.
exit /b 0
