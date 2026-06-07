@echo off
setlocal

set APP_NAME=BenCao Evidence
if not "%APP_NAME_OVERRIDE%"=="" set APP_NAME=%APP_NAME_OVERRIDE%
if "%PORT%"=="" set PORT=18010
if "%HOST%"=="" set HOST=127.0.0.1
if "%OPEN_BROWSER%"=="" set OPEN_BROWSER=1
if "%ENTRY_PATH%"=="" set ENTRY_PATH=/workbench
if "%RELOAD%"=="" set RELOAD=0
if "%AUTO_PORT%"=="" set AUTO_PORT=1

cd /d "%~dp0.."

if not exist ".venv" (
    echo [Error] .venv not found.
    echo Run: uv sync
    exit /b 1
)

set PREFLIGHT_FILE=%TEMP%\bencao_port_preflight_%RANDOM%.txt
".venv\Scripts\python.exe" scripts\port_preflight.py --host %HOST% --port %PORT% --auto-port %AUTO_PORT% > "%PREFLIGHT_FILE%"
for /f "tokens=1,2 delims==" %%A in (%PREFLIGHT_FILE%) do (
    if "%%A"=="STATUS" set PREFLIGHT_STATUS=%%B
    if "%%A"=="PORT" set PREFLIGHT_PORT=%%B
)
del "%PREFLIGHT_FILE%" >nul 2>nul

if "%PREFLIGHT_STATUS%"=="already_running" (
    set URL=http://%HOST%:%PREFLIGHT_PORT%%ENTRY_PATH%
    echo %APP_NAME% is already running.
    echo Docs: %URL%
    if "%OPEN_BROWSER%"=="1" start "" "%URL%"
    exit /b 0
)

if "%PREFLIGHT_STATUS%"=="changed" (
    echo [Warning] Port %PORT% is already in use. Switching to %PREFLIGHT_PORT%.
    set PORT=%PREFLIGHT_PORT%
) else if "%PREFLIGHT_STATUS%"=="blocked" (
    echo [Error] Port %PORT% is already in use and AUTO_PORT is disabled.
    echo Set PORT to another value, or run with AUTO_PORT=1.
    exit /b 1
)

if not exist "data\cmkg_kuzu_db" if not exist "data\kuzu_db" (
    echo [Warning] No Kuzu database found under data\.
    echo Expected data\cmkg_kuzu_db or data\kuzu_db.
    set /p response="Start %APP_NAME% anyway? (y/N): "
    if /I not "%response%"=="y" if /I not "%response%"=="yes" (
        echo Exiting.
        exit /b 1
    )
)

set URL=http://%HOST%:%PORT%%ENTRY_PATH%
echo Starting %APP_NAME%...
echo API:  http://%HOST%:%PORT%
echo Docs: %URL%
echo Stop: Ctrl+C
echo --------------------------------------------------------

if "%OPEN_BROWSER%"=="1" (
    start "" "%URL%"
)

set UVICORN_ARGS=app.main:app --host %HOST% --port %PORT%
if "%RELOAD%"=="1" set UVICORN_ARGS=%UVICORN_ARGS% --reload

".venv\Scripts\python.exe" -m uvicorn %UVICORN_ARGS%
