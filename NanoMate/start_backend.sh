#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

#echo "🔄 更新所有子模块..."
#git submodule update --init --recursive --remote

echo "🧹 关闭旧服务 (端口 18000)..."
lsof -ti:18000 | xargs kill -9 2>/dev/null || true

echo "🚀 使用 uv 启动后端服务..."
uv run --python 3.12 python run_gui.py
