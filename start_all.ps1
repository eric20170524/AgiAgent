# ==============================================================================
# AGI Agent & NanoMate & Agent-OS Unified Startup Script (Windows PowerShell)
# Features:
#   - Process cleanup: terminates any old instances of run_gui_win.py, run_api.py, etc.
#   - Redis check: verifies and starts Redis service or background server
#   - Launcher: executes the root-level run_gui_win.py via NanoMate's .venv python
# ==============================================================================

# Script directory resolution
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $ScriptDir) { $ScriptDir = Get-Location }

Write-Host "============================================================"
Write-Host "   🤖 AgiAgent Unified Desktop Launcher (NanoMate & Agent-OS)"
Write-Host "============================================================"

# ------------------------------------------------------------------------------
# Helper: pattern-based process tree kill (equivalent to pkill -f)
# ------------------------------------------------------------------------------
function Stop-ProcessByPattern {
    param (
        [string]$Pattern
    )
    $processes = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*$Pattern*" -and $_.ProcessId -ne $PID }
    foreach ($proc in $processes) {
        Write-Host "   ↳ Killing matching process: $($proc.Name) (PID=$($proc.ProcessId))"
        taskkill /F /T /PID $($proc.ProcessId) 2>$null | Out-Null
    }
}

# ------------------------------------------------------------------------------
# Step 1: Clean up old processes
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host "🧹 [Step 1] Cleaning up previous GUI and backend instances..."
Stop-ProcessByPattern -Pattern "run_gui.py"
Stop-ProcessByPattern -Pattern "run_gui_win.py"
Stop-ProcessByPattern -Pattern "run_api.py"
Stop-ProcessByPattern -Pattern "daemon.py"
Stop-ProcessByPattern -Pattern "uvicorn app.main:app"
Stop-ProcessByPattern -Pattern "uvicorn main:app"
Stop-ProcessByPattern -Pattern "run_nanomate.py chat"
Stop-ProcessByPattern -Pattern "run_nanomate.py gateway"
Stop-ProcessByPattern -Pattern "nanobot gateway"
Stop-ProcessByPattern -Pattern "vite"
Start-Sleep -Milliseconds 500

# ------------------------------------------------------------------------------
# Step 2: Verify / Start Redis (Required for Agent-OS workers)
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host "🔍 [Step 2] Checking Redis Status..."
$redisRunning = $false
try {
    $pingResult = redis-cli ping 2>$null
    if ($pingResult -eq "PONG") {
        $redisRunning = $true
    }
} catch {}

if (-not $redisRunning) {
    Write-Host "   ⚠️  Redis is not running."
    
    # Try starting local Redis service if stopped
    $redisService = Get-Service -Name "redis", "Redis*", "Memurai*" -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq "Stopped" } | Select-Object -First 1
    if ($redisService) {
        Write-Host "   🔄 Starting Redis service '$($redisService.Name)'..."
        Start-Service -Name $redisService.Name -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    } else {
        # Check if redis-server.exe command is available to run in background
        $redisServerPath = Get-Command redis-server -ErrorAction SilentlyContinue
        if ($redisServerPath) {
            Write-Host "   🚀 Starting redis-server in a new minimized command window..."
            Start-Process cmd -ArgumentList "/c start /min redis-server" -WindowStyle Minimized
            Start-Sleep -Seconds 2
        } else {
            Write-Host "   ⚠️  redis-server command not found in PATH."
        }
    }

    # Verify again
    try {
        $pingResult = redis-cli ping 2>$null
        if ($pingResult -eq "PONG") {
            $redisRunning = $true
        }
    } catch {}

    if (-not $redisRunning) {
        Write-Error "❌ ERROR: Could not start Redis. Run 'redis-server' manually and retry."
        exit 1
    }
}
Write-Host "   ✅ Redis is running."

# ------------------------------------------------------------------------------
# Step 3: Launch Root-Level run_gui_win.py
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host "🚀 [Step 3] Launching AgiAgent Control Center..."
Write-Host "============================================================"
Set-Location $ScriptDir

function Test-PythonPtyDependency {
    param (
        [string]$PythonPath
    )
    if (-not (Test-Path $PythonPath)) {
        return $false
    }
    & $PythonPath -c "import winpty" *> $null
    return ($LASTEXITCODE -eq 0)
}

function Ensure-NanoMateVenv {
    $ProjectFile = Join-Path $ScriptDir "NanoMate\pyproject.toml"
    if (-not (Test-Path $ProjectFile)) {
        return $false
    }

    $UvCommand = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $UvCommand) {
        Write-Warning "   uv is not installed, cannot create NanoMate virtual environment automatically."
        return $false
    }

    Write-Host "   🔧 Setting up NanoMate virtual environment with uv..."
    Push-Location (Join-Path $ScriptDir "NanoMate")
    try {
        & $UvCommand.Source sync --python 3.11 --all-extras
        return ($LASTEXITCODE -eq 0)
    } finally {
        Pop-Location
    }
}

$VenvPython = $null
$NanoMateVenvPython = Join-Path $ScriptDir "NanoMate\.venv\Scripts\python.exe"
$RootVenvPython = Join-Path $ScriptDir ".venv\Scripts\python.exe"

if (Test-Path $NanoMateVenvPython) {
    if (Test-PythonPtyDependency -PythonPath $NanoMateVenvPython) {
        $VenvPython = $NanoMateVenvPython
    } else {
        Write-Warning "   Skipping NanoMate\.venv python: missing pywinpty."
    }
}

if (-not $VenvPython -and (Test-Path $RootVenvPython)) {
    if (Test-PythonPtyDependency -PythonPath $RootVenvPython) {
        $VenvPython = $RootVenvPython
    } else {
        Write-Warning "   Skipping root .venv python: missing pywinpty."
    }
}

if (-not $VenvPython) {
    Ensure-NanoMateVenv | Out-Null
    if (Test-PythonPtyDependency -PythonPath $NanoMateVenvPython) {
        $VenvPython = $NanoMateVenvPython
    }
}

if ($VenvPython -and (Test-Path $VenvPython)) {
    Write-Host "   Using virtual environment python: $VenvPython"
    & $VenvPython (Join-Path $ScriptDir "run_gui_win.py")
} else {
    $SystemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($SystemPython -and (Test-PythonPtyDependency -PythonPath $SystemPython.Source)) {
        Write-Warning "   Usable virtual environment not found. Using system python."
        & $SystemPython.Source (Join-Path $ScriptDir "run_gui_win.py")
    } else {
        Write-Error "❌ ERROR: No usable Python found with pywinpty installed. Install uv or run dependency setup in NanoMate, then retry."
        exit 1
    }
}
