#!/bin/bash

# BenCao-Graph API Server Startup Script

set -e

# Check if virtual environment exists
if [ ! -d ".venv" ]; then
    echo "❌ Error: Virtual environment .venv not found."
    echo "Please run python3 -m venv .venv and pip install -e .[dev] first."
    exit 1
fi

# Activate virtual environment
source .venv/bin/activate

# Check if data directory/file exists (basic check for ETL completion)
if [ ! -e "data/kuzu_db" ]; then
    echo "⚠️ Warning: data/kuzu_db not found."
    echo "It seems the database hasn't been built yet."
    echo "Please ensure you have raw data in data/raw/medical.json"
    echo "and run: python scripts/etl_polars.py followed by python scripts/import_kuzu.py"
    echo "Do you want to start the API anyway? (y/N)"
    read -r response
    if [[ ! "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        echo "Exiting."
        exit 1
    fi
fi

# Run Uvicorn server
PORT=${PORT:-18010}
echo "🚀 Starting BenCao-Graph API Server..."
echo "API will be available at: http://127.0.0.1:$PORT"
echo "API Documentation: http://127.0.0.1:$PORT/docs"
echo "Press Ctrl+C to stop."
echo "--------------------------------------------------------"

uvicorn app.main:app --host 0.0.0.0 --port $PORT --reload
