#!/usr/bin/env bash

echo "======================================"
echo "Starting AgentMate Backend (macOS/Linux)"
echo "======================================"

PORT=18001

# 1. Check and kill existing process on the target port
echo "[1/4] Checking for existing processes on port $PORT..."
PID=$(lsof -ti:$PORT)
if [ ! -z "$PID" ]; then
    echo "Found existing process (PID: $PID) listening on port $PORT. Killing it..."
    kill -9 $PID
    echo "Process killed."
else
    echo "No existing process found on port $PORT."
fi

# 2. Navigate to backend directory
echo "[2/4] Navigating to backend directory..."
cd backend || { echo "ERROR: 'backend' directory not found. Please run this script from the AgentMate root directory."; exit 1; }

# 3. Check for virtual environment and activate if present
echo "[3/4] Checking Python environment..."
if [ -f "../.venv/bin/activate" ]; then
    echo "Activating virtual environment at ../.venv..."
    source ../.venv/bin/activate
elif [ -f ".venv/bin/activate" ]; then
    echo "Activating virtual environment at .venv..."
    source .venv/bin/activate
else
    echo "No local .venv found. Using system Python."
fi

# 4. Start the service
echo "[4/4] Starting Uvicorn server..."
export PYTHONPATH=$(pwd)
python3 -m uvicorn main:app --host 0.0.0.0 --port $PORT --reload
