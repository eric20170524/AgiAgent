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

# 2. Launch Agent-OS Backend API in a new window
echo "🚀 Launching Agent-OS Backend API Server in a new Terminal window..."
osascript -e "tell application \"Terminal\" to do script \"cd '$BASE_DIR/agent-os' && echo '====== Agent-OS Backend API Log ======' && uv run python backend/run_api.py\""

# 3. Launch Agent-OS Worker Daemon in a new window
echo "🚀 Launching Agent-OS Worker Daemon in a new Terminal window..."
osascript -e "tell application \"Terminal\" to do script \"cd '$BASE_DIR/agent-os' && echo '====== Agent-OS Worker Daemon Log ======' && PYTHONUNBUFFERED=1 uv run python workers/nanobot_worker/daemon.py\""

# 4. Boot independent Frontend Dashboard in the current window
echo "🚀 Launching Agent-OS Web Dashboard (React + Vite)..."
cd "$BASE_DIR/agent-os-web"
npm run dev

