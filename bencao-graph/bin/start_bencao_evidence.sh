#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage:
  bash bin/start_bencao_evidence.sh [--workbench|--api|--desktop] [args]

Modes:
  --workbench  Start the local Workbench in a browser. This is the default.
  --api        Start the FastAPI docs/dev server profile.
  --desktop    Start the pywebview desktop shell via run_bencao_evidence.py.

Examples:
  bash bin/start_bencao_evidence.sh
  bash bin/start_bencao_evidence.sh --api
  bash bin/start_bencao_evidence.sh --desktop --width 1440 --height 900
EOF
}

MODE="${BENCAO_MODE:-workbench}"
case "${1:-}" in
    --workbench|workbench) MODE="workbench"; shift ;;
    --api|api) MODE="api"; shift ;;
    --desktop|desktop) MODE="desktop"; shift ;;
    -h|--help) usage; exit 0 ;;
esac

cd "$(dirname "$0")/.."

PYTHON=".venv/bin/python"
if [ ! -x "$PYTHON" ]; then
    echo "[Error] .venv not found."
    echo "Run: uv sync"
    exit 1
fi

if [ "$MODE" = "desktop" ]; then
    exec "$PYTHON" run_bencao_evidence.py "$@"
fi

if [ "$MODE" = "api" ]; then
    export APP_NAME="${APP_NAME_OVERRIDE:-BenCao-Graph API}"
    HOST="${HOST:-0.0.0.0}"
    OPEN_BROWSER="${OPEN_BROWSER:-0}"
    ENTRY_PATH="${ENTRY_PATH:-/docs}"
    RELOAD="${RELOAD:-1}"
else
    export APP_NAME="${APP_NAME_OVERRIDE:-BenCao Evidence}"
    HOST="${HOST:-127.0.0.1}"
    OPEN_BROWSER="${OPEN_BROWSER:-1}"
    ENTRY_PATH="${ENTRY_PATH:-/workbench}"
    RELOAD="${RELOAD:-0}"
fi

PORT="${PORT:-18010}"
AUTO_PORT="${AUTO_PORT:-1}"

open_url() {
    [ "$OPEN_BROWSER" = "1" ] || return 0
    if command -v open >/dev/null 2>&1; then
        open "$1" >/dev/null 2>&1 || true
    elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$1" >/dev/null 2>&1 || true
    fi
}

PREFLIGHT_OUTPUT="$(
    "$PYTHON" scripts/port_preflight.py \
        --host "$HOST" \
        --port "$PORT" \
        --auto-port "$AUTO_PORT"
)"
PREFLIGHT_STATUS="$(printf "%s\n" "$PREFLIGHT_OUTPUT" | awk -F= '$1=="STATUS"{print $2}')"
PREFLIGHT_PORT="$(printf "%s\n" "$PREFLIGHT_OUTPUT" | awk -F= '$1=="PORT"{print $2}')"

if [ "$PREFLIGHT_STATUS" = "already_running" ]; then
    URL="http://${HOST}:${PREFLIGHT_PORT}${ENTRY_PATH}"
    echo "${APP_NAME} is already running."
    echo "Docs: ${URL}"
    open_url "$URL"
    exit 0
fi

if [ "$PREFLIGHT_STATUS" = "changed" ]; then
    OLD_PORT="$PORT"
    PORT="$PREFLIGHT_PORT"
    echo "[Warning] Port ${OLD_PORT} is already in use. Switching to ${PORT}."
elif [ "$PREFLIGHT_STATUS" = "blocked" ]; then
    echo "[Error] Port ${PORT} is already in use and AUTO_PORT is disabled."
    echo "Set PORT to another value, or run with AUTO_PORT=1."
    exit 1
fi

if [ ! -e "data/cmkg_kuzu_db" ] && [ ! -e "data/kuzu_db" ]; then
    echo "[Warning] No Kuzu database found under data/."
    echo "Expected data/cmkg_kuzu_db or data/kuzu_db."
    printf "Start %s anyway? (y/N): " "$APP_NAME"
    read -r response
    case "$response" in
        y|Y|yes|YES) ;;
        *) echo "Exiting."; exit 1 ;;
    esac
fi

URL="http://${HOST}:${PORT}${ENTRY_PATH}"
echo "Starting ${APP_NAME}..."
echo "API:  http://${HOST}:${PORT}"
echo "Docs: ${URL}"
echo "Stop: Ctrl+C"
echo "--------------------------------------------------------"

if [ "$OPEN_BROWSER" = "1" ]; then
    { sleep 2; open_url "$URL"; } &
fi

UVICORN_ARGS=(app.main:app --host "$HOST" --port "$PORT")
if [ "$RELOAD" = "1" ]; then
    UVICORN_ARGS+=(--reload)
fi

exec "$PYTHON" -m uvicorn "${UVICORN_ARGS[@]}"
