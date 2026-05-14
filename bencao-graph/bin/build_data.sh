#!/bin/bash

# BenCao-Graph ETL and Data Build Script

set -e

if [ ! -d ".venv" ]; then
    echo "❌ Error: Virtual environment .venv not found."
    exit 1
fi

source .venv/bin/activate

echo "🚀 Starting Data Build Pipeline..."
echo "1/2: Running Polars ETL (JSON -> CSV)..."
python scripts/etl_polars.py

echo "2/2: Importing CSVs into Kuzu Database..."
rm -rf data/kuzu_db
python scripts/import_kuzu.py

echo "✅ Data Build Complete."
