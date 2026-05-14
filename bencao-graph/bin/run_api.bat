@echo off

REM BenCao-Graph API Server Startup Script for Windows

REM Check if virtual environment exists
IF NOT EXIST ".venv" (
    echo [Error] Virtual environment .venv not found.
    echo Please run "python -m venv .venv" and "pip install -e .[dev]" first.
    exit /b 1
)

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Check if database exists
IF NOT EXIST "data\kuzu_db" (
    echo [Warning] data\kuzu_db not found.
    echo It seems the database hasn't been built yet.
    echo Please ensure you have raw data in data\raw\medical.json
    echo and run: "python scripts\etl_polars.py" followed by "python scripts\import_kuzu.py"
    set /p response="Do you want to start the API anyway? (y/N): "
    IF /I NOT "%response%"=="y" IF /I NOT "%response%"=="yes" (
        echo Exiting.
        exit /b 1
    )
)

IF "%PORT%"=="" SET PORT=18010

echo Starting BenCao-Graph API Server...
echo API will be available at: http://127.0.0.1:%PORT%
echo API Documentation: http://127.0.0.1:%PORT%/docs
echo Press Ctrl+C to stop.
echo --------------------------------------------------------

REM Run Uvicorn server
uvicorn app.main:app --host 0.0.0.0 --port %PORT% --reload
