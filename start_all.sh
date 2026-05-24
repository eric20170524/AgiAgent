#!/bin/bash
# ==============================================================================
# AGI Agent & NanoMate & Agent-OS Unified Startup Script (macOS/Linux)
# Features:
#   - Process cleanup: terminates any old instances of run_gui.py, run_api.py, etc.
#   - Redis check: verifies and starts Redis service or background server
#   - Launcher: executes the root-level run_gui.py via NanoMate's .venv python
# ==============================================================================

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "============================================================"
echo "   🤖 AgiAgent Unified Desktop Launcher (NanoMate & Agent-OS)"
echo "============================================================"

# ------------------------------------------------------------------------------
# Step 1: Clean up old processes
# ------------------------------------------------------------------------------
echo ""
echo "🧹 [Step 1] Cleaning up previous GUI and backend instances..."
pkill -TERM -f "run_gui.py"  2>/dev/null || true
pkill -TERM -f "run_gui_win.py" 2>/dev/null || true
pkill -TERM -f "run_api.py"  2>/dev/null || true
pkill -TERM -f "daemon.py"   2>/dev/null || true
pkill -TERM -f "vite"        2>/dev/null || true
sleep 0.5

# Force-kill any survivors
pkill -KILL -f "run_gui.py"  2>/dev/null || true
pkill -KILL -f "run_api.py"  2>/dev/null || true
pkill -KILL -f "daemon.py"   2>/dev/null || true
sleep 0.3

# ------------------------------------------------------------------------------
# Step 2: Verify / Start Redis (Required for Agent-OS workers)
# ------------------------------------------------------------------------------
echo ""
echo "🔍 [Step 2] Checking Redis Status..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "   ⚠️  Redis is not running."
    if command -v brew &> /dev/null && brew services list | grep -q "redis"; then
        echo "   🔄 Starting Redis via Homebrew services..."
        brew services start redis
        sleep 1.5
    else
        echo "   🚀 Starting redis-server in background..."
        redis-server --daemonize yes 2>/dev/null || redis-server &
        sleep 2
    fi
    
    if ! redis-cli ping > /dev/null 2>&1; then
        echo "❌ ERROR: Could not start Redis. Run 'redis-server' manually and retry."
        exit 1
    fi
fi
echo "   ✅ Redis is running."

# ------------------------------------------------------------------------------
# Step 3: Launch Root-Level run_gui.py
# ------------------------------------------------------------------------------
echo ""
echo "🚀 [Step 3] Launching AgiAgent Control Center..."
echo "============================================================"
cd "$BASE_DIR"

VENV_PYTHON="$BASE_DIR/NanoMate/.venv/bin/python"
if [ -f "$VENV_PYTHON" ]; then
    echo "   Using virtual environment python: $VENV_PYTHON"
    "$VENV_PYTHON" "$BASE_DIR/run_gui.py"
else
    echo "   ⚠️  Virtual environment not found at $VENV_PYTHON. Using system python3."
    python3 "$BASE_DIR/run_gui.py"
fi
