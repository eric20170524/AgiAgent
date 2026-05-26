@echo off
setlocal enabledelayedexpansion

echo ======================================
echo Starting AgentMate Backend (Windows)
echo ======================================

set PORT=18001

:: 1. Check and kill existing process on the target port
echo [1/4] Checking for existing processes on port %PORT%...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :%PORT% ^| findstr LISTENING') do (
    set PID=%%a
)
if defined PID (
    if not "!PID!"=="0" (
        echo Found existing process (PID: !PID!) listening on port %PORT%. Killing it...
        taskkill /PID !PID! /F
        echo Process killed.
    )
) else (
    echo No existing process found on port %PORT%.
)

:: 2. Navigate to backend directory
echo [2/4] Navigating to backend directory...
cd backend
if %errorlevel% neq 0 (
    echo ERROR: 'backend' directory not found. Please run this script from the AgentMate root directory.
    pause
    exit /b 1
)

:: 3. Check for virtual environment and activate if present
echo [3/4] Checking Python environment...
if exist "..\.venv\Scripts\activate.bat" (
    echo Activating virtual environment at ..\.venv...
    call "..\.venv\Scripts\activate.bat"
) else if exist ".venv\Scripts\activate.bat" (
    echo Activating virtual environment at .venv...
    call ".venv\Scripts\activate.bat"
) else (
    echo No local .venv found. Using system Python.
)

:: 4. Start the service
echo [4/4] Starting Uvicorn server...
set PYTHONPATH=%CD%
python -m uvicorn main:app --host 0.0.0.0 --port %PORT% --reload

pause
