#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON=".venv/bin/python"
if [ ! -x "$PYTHON" ]; then
    echo "[Error] .venv not found."
    echo "Run: uv sync"
    exit 1
fi

echo "Starting data build pipeline..."
echo "1/2: Running Polars ETL (JSON -> CSV)..."
"$PYTHON" scripts/etl_polars.py

echo "2/2: Importing CSVs into Kuzu Database..."
rm -rf data/kuzu_db
"$PYTHON" scripts/import_kuzu.py

echo "Data build complete."
