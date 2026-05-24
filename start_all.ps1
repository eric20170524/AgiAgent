# ==============================================================================
# AGI Agent & NanoMate & Agent-OS Unified Startup Script (Windows PowerShell)
# Features:
#   - Port-aware cleanup: kills any process holding port 18080 before startup
#   - Process-group kill: uses taskkill /F /T to wipe uvicorn + all child processes
#   - Wait-for-port-release: polls until port 18080 is confirmed free
#   - Single worker guard: prevents duplicate daemon.py instances
# ==============================================================================

# Script directory resolution
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $ScriptDir) { $ScriptDir = Get-Location }

# Configuration
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { 18080 }
$ApiLog = Join-Path $ScriptDir "agent-os\api.log"
$WorkerLog = Join-Path $ScriptDir "agent-os\worker.log"
$PidDir = Join-Path $ScriptDir ".pids"
$ApiPidFile = Join-Path $PidDir "api.pid"
$WorkerPidFile = Join-Path $PidDir "worker.pid"

# Ensure PID directory exists
if (-not (Test-Path $PidDir)) {
    New-Item -ItemType Directory -Path $PidDir -Force | Out-Null
}

Write-Host "============================================================"
Write-Host "   🤖 AGI Agent - NanoMate - Agent-OS Start Manager"
Write-Host "   API Port: $ApiPort"
Write-Host "============================================================"

# ------------------------------------------------------------------------------
# Helper: get PIDs by port (Get-NetTCPConnection first, fallback to netstat)
# ------------------------------------------------------------------------------
function Get-PidByPort {
    param (
        [int]$Port
    )
    # 1. Try Get-NetTCPConnection
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        if ($conns) {
            return ($conns | Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 0 })
        }
    } catch {}

    # 2. Fallback to netstat -ano
    $pids = @()
    $netstatOut = netstat -ano 2>$null
    if ($netstatOut) {
        foreach ($line in $netstatOut) {
            if ($line -match "TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)") {
                $pids += [int]$Matches[1]
            }
        }
    }
    return ($pids | Select-Object -Unique)
}

# ------------------------------------------------------------------------------
# Helper: kill a process tree (equivalent to kill_pgid)
# ------------------------------------------------------------------------------
function Stop-ProcessTree {
    param (
        [int]$PidVal,
        [string]$Name
    )
    if (-not $PidVal) { return }
    # Check if process is still running
    if (Get-Process -Id $PidVal -ErrorAction SilentlyContinue) {
        Write-Host "   ↳ Killing process tree ($Name, PID=$PidVal)..."
        # /F forces kill, /T kills the process and all child processes
        taskkill /F /T /PID $PidVal 2>$null | Out-Null
    }
}

# ------------------------------------------------------------------------------
# Helper: pattern-based process tree kill (equivalent to pkill -f)
# ------------------------------------------------------------------------------
function Stop-ProcessByPattern {
    param (
        [string]$Pattern
    )
    # Get processes via WMI to read full command lines
    $processes = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*$Pattern*" -and $_.ProcessId -ne $PID }
    foreach ($proc in $processes) {
        Write-Host "   ↳ Killing matching process: $($proc.Name) (PID=$($proc.ProcessId))"
        taskkill /F /T /PID $($proc.ProcessId) 2>$null | Out-Null
    }
}

# ------------------------------------------------------------------------------
# Step 0-A: Kill known PIDs from previous run (via .pids files)
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host "🧹 [Step 0] Cleaning up previous instances..."

if (Test-Path $ApiPidFile) {
    $OldApiPidStr = Get-Content $ApiPidFile -ErrorAction SilentlyContinue
    if ($OldApiPidStr -and $OldApiPidStr.Trim() -match '^\d+$') {
        Stop-ProcessTree -PidVal ([int]$OldApiPidStr.Trim()) -Name "run_api.py"
    }
    Remove-Item $ApiPidFile -Force -ErrorAction SilentlyContinue
}

if (Test-Path $WorkerPidFile) {
    $OldWorkerPidStr = Get-Content $WorkerPidFile -ErrorAction SilentlyContinue
    if ($OldWorkerPidStr -and $OldWorkerPidStr.Trim() -match '^\d+$') {
        Stop-ProcessTree -PidVal ([int]$OldWorkerPidStr.Trim()) -Name "daemon.py"
    }
    Remove-Item $WorkerPidFile -Force -ErrorAction SilentlyContinue
}

# ------------------------------------------------------------------------------
# Step 0-B: Pattern-based cleanup (catch strays not tracked by PID files)
# ------------------------------------------------------------------------------
Write-Host "   ↳ Pattern-scanning for stray run_api.py / daemon.py / vite processes..."
Stop-ProcessByPattern -Pattern "run_api.py"
Stop-ProcessByPattern -Pattern "daemon.py"
Stop-ProcessByPattern -Pattern "vite"
Start-Sleep -Milliseconds 500

# ------------------------------------------------------------------------------
# Step 0-C: Kill whatever is holding API_PORT (belt-and-suspenders)
# ------------------------------------------------------------------------------
$PortPids = Get-PidByPort -Port $ApiPort
if ($PortPids) {
    Write-Host "   ↳ Port $ApiPort is still occupied by PID(s): ($($PortPids -join ', ')) — force-killing..."
    foreach ($pidVal in $PortPids) {
        Stop-ProcessTree -PidVal $pidVal -Name "Port $ApiPort holder"
    }
    Start-Sleep -Milliseconds 500
}

# ------------------------------------------------------------------------------
# Step 0-D: Wait until the port is confirmed free (max 10 s)
# ------------------------------------------------------------------------------
Write-Host "   ↳ Waiting for port $ApiPort to become free..."
$WaitSecs = 0
$MaxWait = 10
while (Get-PidByPort -Port $ApiPort) {
    if ($WaitSecs -ge $MaxWait) {
        Write-Error "❌ ERROR: Port $ApiPort is still in use after $($MaxWait)s. Aborting."
        Write-Host "   Run: netstat -ano | findstr :$ApiPort   to inspect the blocking process."
        exit 1
    }
    Write-Host "   ↳ Still waiting... ($WaitSecs s)"
    Start-Sleep -Seconds 1
    $WaitSecs++
}
Write-Host "   ↳ ✅ Port $ApiPort is free."

# ------------------------------------------------------------------------------
# Step 1: Verify / Start Redis
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host "🔍 [Step 1] Checking Redis Status..."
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
# Global variables for PIDs to be accessed in the finally block
# ------------------------------------------------------------------------------
$ApiPid = $null
$WorkerPid = $null

# Define cleanup function for finally block
function Perform-Cleanup {
    Write-Host ""
    Write-Host "🛑 Shutting down all services..."
    
    if ($ApiPid) {
        Stop-ProcessTree -PidVal $ApiPid -Name "run_api.py"
    }
    if ($WorkerPid) {
        Stop-ProcessTree -PidVal $WorkerPid -Name "daemon.py"
    }
    
    # Final safety net check for the port
    $RemainingPids = Get-PidByPort -Port $ApiPort
    if ($RemainingPids) {
        foreach ($pidVal in $RemainingPids) {
            Stop-ProcessTree -PidVal $pidVal -Name "Port $ApiPort holder (cleanup)"
        }
    }
    
    Remove-Item $ApiPidFile -Force -ErrorAction SilentlyContinue
    Remove-Item $WorkerPidFile -Force -ErrorAction SilentlyContinue
    Write-Host "👋 Shutdown complete."
}

# ------------------------------------------------------------------------------
# Try-Finally execution wrapper (simulates Unix trap for Ctrl-C)
# ------------------------------------------------------------------------------
try {
    # --------------------------------------------------------------------------
    # Step 2: Launch Agent-OS Backend API
    # --------------------------------------------------------------------------
    Write-Host ""
    Write-Host "🚀 [Step 2] Launching Agent-OS Backend API on port $ApiPort (log: $ApiLog)..."
    
    $env:API_PORT = $ApiPort
    # Clear / initialize log file
    New-Item -ItemType File -Path $ApiLog -Force | Out-Null
    
    # Start background process
    Set-Location (Join-Path $ScriptDir "agent-os")
    $ApiProc = Start-Process -FilePath "uv" -ArgumentList "run python backend/run_api.py" -NoNewWindow -PassThru -RedirectStandardOutput $ApiLog -RedirectStandardError $ApiLog
    $ApiPid = $ApiProc.Id
    $ApiPid | Out-File -FilePath $ApiPidFile -Encoding ascii -Force
    Write-Host "   PID=$ApiPid saved to $ApiPidFile"

    # Brief smoke-test
    Start-Sleep -Milliseconds 1500
    if ($ApiProc.HasExited) {
        Write-Error "❌ ERROR: Backend API failed to start. Check $ApiLog"
        if (Test-Path $ApiLog) {
            Get-Content $ApiLog -Tail 20
        }
        exit 1
    }
    Write-Host "   ✅ Backend API is running (PID=$ApiPid)."

    # --------------------------------------------------------------------------
    # Step 3: Launch Worker Daemon (single instance guard)
    # --------------------------------------------------------------------------
    Write-Host ""
    Write-Host "🚀 [Step 3] Launching Agent-OS Worker Daemon (log: $WorkerLog)..."
    
    $env:PYTHONUNBUFFERED = "1"
    # Clear / initialize log file
    New-Item -ItemType File -Path $WorkerLog -Force | Out-Null
    
    # Start background process
    Set-Location (Join-Path $ScriptDir "agent-os")
    $WorkerProc = Start-Process -FilePath "uv" -ArgumentList "run python workers/nanobot_worker/daemon.py" -NoNewWindow -PassThru -RedirectStandardOutput $WorkerLog -RedirectStandardError $WorkerLog
    $WorkerPid = $WorkerProc.Id
    $WorkerPid | Out-File -FilePath $WorkerPidFile -Encoding ascii -Force
    Write-Host "   PID=$WorkerPid saved to $WorkerPidFile"

    Start-Sleep -Milliseconds 800
    if ($WorkerProc.HasExited) {
        Write-Warning "⚠️  WARNING: Worker Daemon may have exited early. Check $WorkerLog"
        if (Test-Path $WorkerLog) {
            Get-Content $WorkerLog -Tail 10
        }
    } else {
        Write-Host "   ✅ Worker Daemon is running (PID=$WorkerPid)."
    }

    # --------------------------------------------------------------------------
    # Step 4: Launch Frontend (foreground — blocks until Ctrl-C)
    # --------------------------------------------------------------------------
    Write-Host ""
    Write-Host "🚀 [Step 4] Launching Agent-OS Web Dashboard (React + Vite)..."
    Write-Host "   Press Ctrl-C to stop all services."
    Write-Host "============================================================"
    Set-Location (Join-Path $ScriptDir "agent-os-web")
    npm run dev

} finally {
    # Perform cleanup upon exit or interruption
    Perform-Cleanup
}
