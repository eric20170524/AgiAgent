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
pkill -TERM -f "uvicorn app.main:app" 2>/dev/null || true
pkill -TERM -f "uvicorn main:app" 2>/dev/null || true
pkill -TERM -f "run_nanomate.py chat" 2>/dev/null || true
pkill -TERM -f "run_nanomate.py gateway" 2>/dev/null || true
pkill -TERM -f "nanobot gateway" 2>/dev/null || true
pkill -TERM -f "vite"        2>/dev/null || true
sleep 0.5

# Force-kill any survivors
pkill -KILL -f "run_gui.py"  2>/dev/null || true
pkill -KILL -f "run_gui_win.py" 2>/dev/null || true
pkill -KILL -f "run_api.py"  2>/dev/null || true
pkill -KILL -f "daemon.py"   2>/dev/null || true
pkill -KILL -f "uvicorn app.main:app" 2>/dev/null || true
pkill -KILL -f "uvicorn main:app" 2>/dev/null || true
pkill -KILL -f "run_nanomate.py chat" 2>/dev/null || true
pkill -KILL -f "run_nanomate.py gateway" 2>/dev/null || true
pkill -KILL -f "nanobot gateway" 2>/dev/null || true
pkill -KILL -f "vite"        2>/dev/null || true
sleep 0.3

# ------------------------------------------------------------------------------
# Step 2: 本地数据库架构验证与前端构建
# ------------------------------------------------------------------------------
echo ""
echo "⚙️ [Step 2] SQLite 本地数据库架构已启用，无需依赖 Redis 服务。"

if [ ! -d "$BASE_DIR/NanoMate/web/dist" ]; then
    if command -v npm >/dev/null 2>&1; then
        echo "   🔨 NanoMate/web/dist 缺失，正在自动构建 NanoMate 前端..."
        (cd "$BASE_DIR/NanoMate/web" && npm install && npm run build)
    else
        echo "   ⚠️  警告：NanoMate/web/dist 缺失且未找到 npm，请先安装 Node.js/npm。"
    fi
fi

if [ -d "$BASE_DIR/agent-os-web" ] && [ ! -d "$BASE_DIR/agent-os-web/dist" ]; then
    if command -v npm >/dev/null 2>&1; then
        echo "   🔨 agent-os-web/dist 缺失，正在自动构建 Agent-OS 前端..."
        (cd "$BASE_DIR/agent-os-web" && npm install && npm run build)
    else
        echo "   ⚠️  警告：agent-os-web/dist 缺失且未找到 npm，请先安装 Node.js/npm。"
    fi
fi

# ------------------------------------------------------------------------------
# Step 3: Launch Root-Level run_gui.py
# ------------------------------------------------------------------------------
echo ""
echo "🚀 [Step 3] Launching AgiAgent Control Center..."
echo "============================================================"
cd "$BASE_DIR"

python_has_pty_dependency() {
    "$1" -c "import ptyprocess" >/dev/null 2>&1
}

ensure_nanomate_venv() {
    if [ ! -f "$BASE_DIR/NanoMate/pyproject.toml" ]; then
        return 1
    fi

    if ! command -v uv >/dev/null 2>&1; then
        echo "   ⚠️  uv is not installed, cannot create NanoMate virtual environment automatically."
        return 1
    fi

    echo "   🔧 Setting up NanoMate virtual environment with uv..."
    (
        cd "$BASE_DIR/NanoMate"
        uv sync --python 3.12 --all-extras
    )
}

VENV_PYTHON=""
if [ -f "$BASE_DIR/NanoMate/.venv/bin/python" ]; then
    if python_has_pty_dependency "$BASE_DIR/NanoMate/.venv/bin/python"; then
        VENV_PYTHON="$BASE_DIR/NanoMate/.venv/bin/python"
    else
        echo "   ⚠️  Skipping NanoMate/.venv python: missing ptyprocess."
    fi
fi

if [ -z "$VENV_PYTHON" ] && [ -f "$BASE_DIR/.venv/bin/python" ]; then
    if python_has_pty_dependency "$BASE_DIR/.venv/bin/python"; then
        VENV_PYTHON="$BASE_DIR/.venv/bin/python"
    else
        echo "   ⚠️  Skipping root .venv python: missing ptyprocess."
    fi
fi

if [ -z "$VENV_PYTHON" ]; then
    ensure_nanomate_venv
    if [ -f "$BASE_DIR/NanoMate/.venv/bin/python" ] && python_has_pty_dependency "$BASE_DIR/NanoMate/.venv/bin/python"; then
        VENV_PYTHON="$BASE_DIR/NanoMate/.venv/bin/python"
    fi
fi

if [ -n "$VENV_PYTHON" ] && [ -f "$VENV_PYTHON" ]; then
    echo "   Using virtual environment python: $VENV_PYTHON"
    "$VENV_PYTHON" "$BASE_DIR/run_gui.py"
else
    if command -v python3 >/dev/null 2>&1 && python_has_pty_dependency python3; then
        echo "   ⚠️  Usable virtual environment not found. Using system python3."
        python3 "$BASE_DIR/run_gui.py"
    else
        echo "❌ ERROR: No usable Python found with ptyprocess installed."
        echo "   Install uv or run dependency setup in NanoMate, then retry."
        exit 1
    fi
fi
