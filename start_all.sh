#!/bin/bash
# ==============================================================================
# AGI Agent & NanoMate & Agent-OS Unified Startup Script (macOS)
# ==============================================================================
set -e

# Absolute path of the project root
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "============================================================"
echo "   🤖 AGI Agent - NanoMate - Agent-OS Start Manager"
echo "============================================================"

# 0. Clean up any existing instances of the API, Worker, or Frontend
echo "🧹 Cleaning up existing backend, worker, and frontend processes..."
pkill -f "run_api.py" || true
pkill -f "daemon.py" || true
pkill -f "vite" || true
sleep 1

# 1. Verify/Start Redis Server
echo "🔍 Checking Redis Status..."
if ! redis-cli ping >/dev/null 2>&1; then
    echo "⚠️ Redis server is not running."
    
    # Try starting brew services first
    if command -v brew &> /dev/null && brew services list | grep -q "redis"; then
        echo "🔄 Starting Redis via Homebrew services..."
        brew services start redis
        sleep 1.5
    else
        echo "🚀 Starting redis-server in a new Terminal window..."
        osascript -e 'tell application "Terminal" to do script "redis-server"'
        sleep 1.5
    fi
    
    # Double check Redis connectivity
    if ! redis-cli ping >/dev/null 2>&1; then
        echo "❌ ERROR: Could not start Redis automatically."
        echo "   Please run 'redis-server' manually and try again."
        exit 1
    fi
else
    echo "✅ Redis is running."
fi

# 2. Launch Agent-OS Backend API in the background
echo "🚀 Launching Agent-OS Backend API Server in the background (log: agent-os/api.log)..."
cd "$BASE_DIR/agent-os"
uv run python backend/run_api.py > "$BASE_DIR/agent-os/api.log" 2>&1 &
API_PID=$!

# 3. Launch Agent-OS Worker Daemon in the background
echo "🚀 Launching Agent-OS Worker Daemon in the background (log: agent-os/worker.log)..."
PYTHONUNBUFFERED=1 uv run python workers/nanobot_worker/daemon.py > "$BASE_DIR/agent-os/worker.log" 2>&1 &
WORKER_PID=$!

# Set up exit trap to automatically kill background tasks on script exit or Ctrl+C
cleanup() {
    echo ""
    echo "🛑 Shutting down Agent-OS Backend API and Worker Daemon..."
    kill $API_PID 2>/dev/null || true
    kill $WORKER_PID 2>/dev/null || true
    echo "👋 Shutdown complete."
}
trap cleanup EXIT INT TERM

# 4. Boot independent Frontend Dashboard in the current window
echo "🚀 Launching Agent-OS Web Dashboard (React + Vite)..."
cd "$BASE_DIR/agent-os-web"
npm run dev
