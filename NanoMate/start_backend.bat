@echo off
setlocal enabledelayedexpansion

:: Force UTF-8 encoding for Windows terminal
chcp 65001 >nul
set PYTHONUTF8=1

:: echo "🔄 更新所有子模块..."
:: git submodule update --init --recursive --remote

echo 🧹 尝试关闭旧服务 (端口 18000)...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":18000" ^| findstr "LISTENING"') do (
    echo 正在结束进程 PID: %%a
    taskkill /F /PID %%a >nul 2>&1
)

echo 🚀 使用 uv 启动后端服务...
uv run --python 3.12 python run_gui.py

endlocal
