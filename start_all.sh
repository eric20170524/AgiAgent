#!/bin/bash
# ==============================================================================
# AGI Agent & NanoMate & Agent-OS Unified Startup Script (macOS)
# Features:
#   - Port-aware cleanup: kills any process holding port 18080 before startup
#   - Process-group kill: uses PGID to wipe uvicorn + all its child processes
#   - Wait-for-port-release: polls until port 18080 is confirmed free
#   - Single worker guard: prevents duplicate daemon.py instances
# ==============================================================================

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
API_PORT="${API_PORT:-18080}"          # Override with: API_PORT=19080 ./start_all.sh
API_LOG="$BASE_DIR/agent-os/api.log"
WORKER_LOG="$BASE_DIR/agent-os/worker.log"
PID_DIR="$BASE_DIR/.pids"
API_PID_FILE="$PID_DIR/api.pid"
WORKER_PID_FILE="$PID_DIR/worker.pid"

mkdir -p "$PID_DIR"

echo "============================================================"
echo "   🤖 AGI Agent - NanoMate - Agent-OS Start Manager"
echo "   API Port: $API_PORT"
echo "============================================================"

# ------------------------------------------------------------------------------
# Helper: kill a process group (PGID) — handles uvicorn worker tree
# ------------------------------------------------------------------------------
kill_pgid() {
    local pid="$1"
    local name="$2"
    if [ -z "$pid" ]; then return; fi
    local pgid
    pgid=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')
    if [ -n "$pgid" ] && [ "$pgid" != "0" ]; then
        echo "   ↳ Killing process group PGID=$pgid ($name, PID=$pid)"
        kill -- "-$pgid" 2>/dev/null || true
    else
        kill "$pid" 2>/dev/null || true
    fi
}

# ------------------------------------------------------------------------------
# Step 0-A: Kill known PIDs from previous run (via .pids files)
# ------------------------------------------------------------------------------
echo ""
echo "🧹 [Step 0] Cleaning up previous instances..."

if [ -f "$API_PID_FILE" ]; then
    OLD_API_PID=$(cat "$API_PID_FILE" 2>/dev/null)
    if [ -n "$OLD_API_PID" ]; then
        kill_pgid "$OLD_API_PID" "run_api.py"
    fi
    rm -f "$API_PID_FILE"
fi

if [ -f "$WORKER_PID_FILE" ]; then
    OLD_WORKER_PID=$(cat "$WORKER_PID_FILE" 2>/dev/null)
    if [ -n "$OLD_WORKER_PID" ]; then
        kill_pgid "$OLD_WORKER_PID" "daemon.py"
    fi
    rm -f "$WORKER_PID_FILE"
fi

# ------------------------------------------------------------------------------
# Step 0-B: Pattern-based cleanup (catch any strays not tracked by PID files)
# ------------------------------------------------------------------------------
echo "   ↳ Pattern-scanning for stray run_api.py / daemon.py / vite processes..."
pkill -TERM -f "run_api.py"  2>/dev/null || true
pkill -TERM -f "daemon.py"   2>/dev/null || true
pkill -TERM -f "vite"        2>/dev/null || true
sleep 0.5

# Force-kill any survivors
pkill -KILL -f "run_api.py"  2>/dev/null || true
pkill -KILL -f "daemon.py"   2>/dev/null || true
sleep 0.3

# ------------------------------------------------------------------------------
# Step 0-C: Kill whatever is holding API_PORT (belt-and-suspenders)
# ------------------------------------------------------------------------------
PORT_PIDS=$(lsof -ti tcp:"$API_PORT" 2>/dev/null || true)
if [ -n "$PORT_PIDS" ]; then
    echo "   ↳ Port $API_PORT is still occupied by PID(s): $PORT_PIDS — force-killing..."
    echo "$PORT_PIDS" | xargs kill -KILL 2>/dev/null || true
    sleep 0.5
fi

# ------------------------------------------------------------------------------
# Step 0-D: Wait until the port is confirmed free (max 10 s)
# ------------------------------------------------------------------------------
echo "   ↳ Waiting for port $API_PORT to become free..."
WAIT_SECS=0
MAX_WAIT=10
while lsof -ti tcp:"$API_PORT" > /dev/null 2>&1; do
    if [ "$WAIT_SECS" -ge "$MAX_WAIT" ]; then
        echo "❌ ERROR: Port $API_PORT is still in use after ${MAX_WAIT}s. Aborting."
        echo "   Run: lsof -i tcp:$API_PORT   to inspect the blocking process."
        exit 1
    fi
    echo "   ↳ Still waiting... (${WAIT_SECS}s)"
    sleep 1
    WAIT_SECS=$((WAIT_SECS + 1))
done
echo "   ✅ Port $API_PORT is free."

# ------------------------------------------------------------------------------
# Step 1: Verify / Start Redis
# ------------------------------------------------------------------------------
echo ""
echo "🔍 [Step 1] Checking Redis Status..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "   ⚠️  Redis is not running."
    if command -v brew &> /dev/null && brew services list | grep -q "redis"; then
        echo "   🔄 Starting Redis via Homebrew services..."
        brew services start redis
        sleep 1.5
    else
        echo "   🚀 Starting redis-server in a new Terminal window..."
        osascript -e 'tell application "Terminal" to do script "redis-server"'
        sleep 2
    fi
    if ! redis-cli ping > /dev/null 2>&1; then
        echo "❌ ERROR: Could not start Redis. Run 'redis-server' manually and retry."
        exit 1
    fi
fi
echo "   ✅ Redis is running."

# ------------------------------------------------------------------------------
# Step 2: Launch Agent-OS Backend API
# (reload=False in run_api.py avoids child-process leaks)
# ------------------------------------------------------------------------------
echo ""
echo "🚀 [Step 2] Launching Agent-OS Backend API on port $API_PORT (log: $API_LOG)..."
cd "$BASE_DIR/agent-os"
API_PORT="$API_PORT" uv run python backend/run_api.py > "$API_LOG" 2>&1 &
API_PID=$!
echo "$API_PID" > "$API_PID_FILE"
echo "   PID=$API_PID saved to $API_PID_FILE"

# Brief smoke-test: confirm the process didn't immediately die
sleep 1.5
if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "❌ ERROR: Backend API failed to start. Check $API_LOG"
    tail -20 "$API_LOG"
    exit 1
fi
echo "   ✅ Backend API is running (PID=$API_PID)."

# ------------------------------------------------------------------------------
# Step 3: Launch Worker Daemon (single instance guard)
# ------------------------------------------------------------------------------
echo ""
echo "🚀 [Step 3] Launching Agent-OS Worker Daemon (log: $WORKER_LOG)..."
cd "$BASE_DIR/agent-os"
PYTHONUNBUFFERED=1 uv run python workers/nanobot_worker/daemon.py \
    > "$WORKER_LOG" 2>&1 &
WORKER_PID=$!
echo "$WORKER_PID" > "$WORKER_PID_FILE"
echo "   PID=$WORKER_PID saved to $WORKER_PID_FILE"

sleep 0.8
if ! kill -0 "$WORKER_PID" 2>/dev/null; then
    echo "⚠️  WARNING: Worker Daemon may have exited early. Check $WORKER_LOG"
    tail -10 "$WORKER_LOG"
    # Non-fatal: API can still serve without a worker
else
    echo "   ✅ Worker Daemon is running (PID=$WORKER_PID)."
fi

# ------------------------------------------------------------------------------
# Cleanup trap: kills the entire backend + worker tree on Ctrl-C / script exit
# ------------------------------------------------------------------------------
cleanup() {
    echo ""
    echo "🛑 Shutting down all services..."
    kill_pgid "$API_PID"    "run_api.py"
    kill_pgid "$WORKER_PID" "daemon.py"
    # Kill any port holder as final safety net
    lsof -ti tcp:"$API_PORT" 2>/dev/null | xargs kill -KILL 2>/dev/null || true
    rm -f "$API_PID_FILE" "$WORKER_PID_FILE"
    echo "👋 Shutdown complete."
}
trap cleanup EXIT INT TERM

# ------------------------------------------------------------------------------
# Step 4: Launch Frontend (foreground — blocks until Ctrl-C)
# ------------------------------------------------------------------------------
echo ""
echo "🚀 [Step 4] Launching Agent-OS Web Dashboard (React + Vite)..."
echo "   Press Ctrl-C to stop all services."
echo "============================================================"
cd "$BASE_DIR/agent-os-web"
npm run dev
