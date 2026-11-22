#!/usr/bin/env pwsh
#===============================================================================
# InfraMesh Local Development Launch Script
#
# Starts the InfraMesh backend (FastAPI) and frontend (Vite) for local
# development on Windows 11.
#
# Usage:
#   .\start.ps1
#
# Prerequisites:
#   - Python 3.12+ with pip
#   - Node.js 18+ with npm
#   - Frontend dependencies installed (run: cd frontend && npm install)
#===============================================================================

$ErrorActionPreference = "Stop"
Set-StrictMode -Version 3.0

#-------------------------------------------------------------------------------
# Configuration
#-------------------------------------------------------------------------------
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Definition
$BACKEND_DIR = $SCRIPT_DIR
$FRONTEND_DIR = Join-Path $SCRIPT_DIR "frontend"
$LOG_DIR = Join-Path $SCRIPT_DIR "logs"
$ENV_FILE = Join-Path $SCRIPT_DIR ".env"
$ENV_EXAMPLE_FILE = Join-Path $SCRIPT_DIR ".env.example"

$BACKEND_PORT = 8000
$FRONTEND_PORT = 5173
$BACKEND_URL = "http://127.0.0.1:$BACKEND_PORT"
$FRONTEND_URL = "http://127.0.0.1:$FRONTEND_PORT"
$API_URL = "$BACKEND_URL/api/v1"
# Wait on /ready rather than /health so schema bootstrap completes first.
$READY_ENDPOINT = "$BACKEND_URL/ready"

$BACKEND_LOG = Join-Path $LOG_DIR "backend.log"
$BACKEND_ERR_LOG = Join-Path $LOG_DIR "backend.err.log"
$FRONTEND_LOG = Join-Path $LOG_DIR "frontend.log"
$FRONTEND_ERR_LOG = Join-Path $LOG_DIR "frontend.err.log"

$BACKEND_CMD = "python"
# The FastAPI app lives in the inframesh package under src/. PYTHONPATH is
# set below so uvicorn can import inframesh.api.main:app.
$BACKEND_ARGS = @(
    "-m", "uvicorn", "inframesh.api.main:app",
    "--host", "127.0.0.1", "--port", "$BACKEND_PORT",
    "--reload",
    "--reload-dir", "src/inframesh/api",
    "--reload-dir", "src/inframesh/adapters",
    "--reload-dir", "src/inframesh/dependencies",
    "--reload-dir", "src/inframesh/domain",
    "--reload-dir", "src/inframesh/metrics",
    "--reload-dir", "src/inframesh/recovery",
    "--reload-dir", "src/inframesh/scenarios",
    "--reload-dir", "src/inframesh/simulation"
)
$FRONTEND_CMD = "npm.cmd"
$FRONTEND_ARGS = @("run", "dev")

#-------------------------------------------------------------------------------
# State tracking
#-------------------------------------------------------------------------------
$backendProcess = $null
$frontendProcess = $null

#-------------------------------------------------------------------------------
# Helper functions
#-------------------------------------------------------------------------------

function Write-Header {
    Write-Host ""
    Write-Host "================================================================================" -ForegroundColor Cyan
    Write-Host "  InfraMesh - Simulation-First Infrastructure Testbed" -ForegroundColor Cyan
    Write-Host "  Local Development Server" -ForegroundColor Cyan
    Write-Host "================================================================================" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Section($title) {
    Write-Host ""
    Write-Host "--- $title ---" -ForegroundColor Green
}

function Write-Success($message) {
    Write-Host "  [OK] $message" -ForegroundColor Green
}

function Write-Warning($message) {
    Write-Host "  [WARN] $message" -ForegroundColor Yellow
}

function Write-Error-Msg($message) {
    Write-Host "  [ERROR] $message" -ForegroundColor Red
}

function Write-Info($message) {
    Write-Host "  [INFO] $message" -ForegroundColor Gray
}

function Ensure-Loopback {
    # Ensure 127.0.0.1 resolves (Windows sometimes has issues)
    try {
        [System.Net.Dns]::GetHostEntry("127.0.0.1") | Out-Null
    } catch {
        Write-Warning "127.0.0.1 not resolving. Adding to hosts file may be required."
    }
}

function Wait-For-Port {
    param(
        [string]$Url,
        [int]$TimeoutSeconds = 30,
        [string]$Label = "service"
    )

    $startTime = Get-Date
    $endTime = $startTime.AddSeconds($TimeoutSeconds)

    while ((Get-Date) -lt $endTime) {
        try {
            $response = Invoke-RestMethod -Uri $Url -Method Get -TimeoutSec 5 -ErrorAction SilentlyContinue
            if ($response) {
                Write-Success "$Label is ready at $Url"
                return $true
            }
        } catch {
            # Service not ready yet
        }
        Start-Sleep -Milliseconds 500
    }

    Write-Error-Msg "$Label did not become ready at $Url within $TimeoutSeconds seconds"
    return $false
}

function Start-Backend {
    Write-Section "Starting Backend (FastAPI)"

    # Check Python
    $pythonVersion = & $BACKEND_CMD --version 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Error-Msg "Python is not installed or not in PATH. Please install Python 3.12+."
        return $false
    }
    Write-Info "Python: $pythonVersion"

    # Check FastAPI
    & $BACKEND_CMD -c "import fastapi" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Error-Msg "FastAPI is not installed. Run: pip install -r requirements.txt"
        return $false
    }
    Write-Success "FastAPI is installed"

    # uvicorn imports inframesh.api.main:app, which lives under src/.
    $env:PYTHONPATH = Join-Path $BACKEND_DIR "src"

    # Create log directory
    if (-not (Test-Path $LOG_DIR)) {
        New-Item -ItemType Directory -Path $LOG_DIR | Out-Null
    }

    Write-Info "Starting backend on $BACKEND_URL..."
    # Assign to script scope: the watchdog loop and Cleanup must see the handle.
    $script:backendProcess = Start-Process -FilePath $BACKEND_CMD -ArgumentList $BACKEND_ARGS -WorkingDirectory $BACKEND_DIR -RedirectStandardOutput $BACKEND_LOG -RedirectStandardError $BACKEND_ERR_LOG -PassThru

    # Wait for backend to be ready
    $backendReady = Wait-For-Port -Url $READY_ENDPOINT -TimeoutSeconds 90 -Label "Backend"
    if (-not $backendReady) {
        Write-Error-Msg "Backend failed to start. Check logs at $BACKEND_LOG and $BACKEND_ERR_LOG"
        return $false
    }

    return $true
}

function Start-Frontend {
    Write-Section "Starting Frontend (Vite)"

    # Check Node.js
    $nodeVersion = & node --version 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Error-Msg "Node.js is not installed or not in PATH. Please install Node.js 18+."
        return $false
    }
    Write-Info "Node.js: $nodeVersion"

    $npmVersion = & npm --version 2>&1
    Write-Info "npm: $npmVersion"

    # Check node_modules
    if (-not (Test-Path (Join-Path $FRONTEND_DIR "node_modules"))) {
        Write-Error-Msg "Frontend dependencies not installed. Run: cd frontend && npm install"
        return $false
    }

    Write-Info "Starting frontend on $FRONTEND_URL..."
    # Assign to script scope: the watchdog loop and Cleanup must see the handle.
    $script:frontendProcess = Start-Process -FilePath $FRONTEND_CMD -ArgumentList $FRONTEND_ARGS -WorkingDirectory $FRONTEND_DIR -RedirectStandardOutput $FRONTEND_LOG -RedirectStandardError $FRONTEND_ERR_LOG -PassThru

    # Wait for frontend to be ready (Vite dev server)
    $frontendReady = Wait-For-Port -Url $FRONTEND_URL -TimeoutSeconds 60 -Label "Frontend"
    if (-not $frontendReady) {
        Write-Error-Msg "Frontend failed to start. Check logs at $FRONTEND_LOG and $FRONTEND_ERR_LOG"
        return $false
    }

    return $true
}

function Show-StartupInfo {
    Write-Section "InfraMesh is Running"

    Write-Host ""
    Write-Host "  Services:" -ForegroundColor Cyan
    Write-Host "    Backend (FastAPI):  $BACKEND_URL" -ForegroundColor White
    Write-Host "    Frontend (Vite):    $FRONTEND_URL" -ForegroundColor White
    Write-Host "    API Docs:           $BACKEND_URL/docs" -ForegroundColor White
    Write-Host ""
    Write-Host "  Open the frontend URL in your browser to use InfraMesh." -ForegroundColor Gray
    Write-Host ""
    Write-Host "  Logs:" -ForegroundColor Cyan
    Write-Host "    Backend: $BACKEND_LOG" -ForegroundColor Gray
    Write-Host "    Frontend: $FRONTEND_LOG" -ForegroundColor Gray
    Write-Host ""
    Write-Host "  Press Ctrl+C to stop all services." -ForegroundColor Yellow
    Write-Host ""
}

function Cleanup {
    Write-Section "Shutting Down"

    if ($script:backendProcess -and -not $script:backendProcess.HasExited) {
        Write-Info "Stopping backend process tree (PID $($script:backendProcess.Id))..."
        try {
            # uvicorn --reload runs a reloader parent plus a server child; kill
            # the whole tree so the listening socket is released.
            & taskkill /PID $script:backendProcess.Id /T /F 2>&1 | Out-Null
        } catch {}
    }

    if ($script:frontendProcess -and -not $script:frontendProcess.HasExited) {
        Write-Info "Stopping frontend process tree (PID $($script:frontendProcess.Id))..."
        try {
            & taskkill /PID $script:frontendProcess.Id /T /F 2>&1 | Out-Null
        } catch {}
    }

    Write-Success "All services stopped."
    Write-Host ""
}

#-------------------------------------------------------------------------------
# Environment setup
#-------------------------------------------------------------------------------

function Load-Environment {
    if (-not (Test-Path $ENV_FILE)) {
        if (Test-Path $ENV_EXAMPLE_FILE) {
            Write-Warning ".env not found. Copying from .env.example..."
            Copy-Item -Path $ENV_EXAMPLE_FILE -Destination $ENV_FILE
        } else {
            Write-Warning "No .env or .env.example found. Using defaults."
        }
    }

    # Load environment variables from .env file (simple key=value parser)
    if (Test-Path $ENV_FILE) {
        $envContent = Get-Content -Path $ENV_FILE -Raw
        $lines = $envContent -split "`n"
        foreach ($line in $lines) {
            $line = $line.Trim()
            if ($line -and -not $line.StartsWith("#")) {
                if ($line -match "^([^=]+)=(.*)$") {
                    $key = $Matches[1].Trim()
                    $value = $Matches[2].Trim().Trim('"')
                    [System.Environment]::SetEnvironmentVariable($key, $value, [System.EnvironmentVariableTarget]::Process)
                }
            }
        }
        Write-Success "Environment loaded from .env"
    }
}

#-------------------------------------------------------------------------------
# Main
#-------------------------------------------------------------------------------

Write-Header

Ensure-Loopback
Load-Environment

# Validate prerequisites
$errors = @()

if (-not (Test-Path (Join-Path $FRONTEND_DIR "node_modules"))) {
    $errors += "Frontend dependencies not installed. Run: cd frontend && npm install"
}

if ($errors.Count -gt 0) {
    Write-Section "Prerequisites Check - FAILED"
    foreach ($e in $errors) {
        Write-Error-Msg $e
    }
    Write-Host ""
    Write-Host "Please resolve the above issues and run .\start.ps1 again." -ForegroundColor Yellow
    exit 1
}

Write-Section "Prerequisites Check - PASSED"

# Start services
$backendOk = Start-Backend
if (-not $backendOk) {
    Cleanup
    exit 1
}

$frontendOk = Start-Frontend
if (-not $frontendOk) {
    Cleanup
    exit 1
}

Show-StartupInfo

# Keep the script running until Ctrl+C or a service exits.
try {
    while ($true) {
        Start-Sleep -Seconds 5

        # Check if processes are still running
        if ($script:backendProcess -and $script:backendProcess.HasExited) {
            Write-Error-Msg "Backend process exited unexpectedly. Check logs at $BACKEND_LOG"
            break
        }
        if ($script:frontendProcess -and $script:frontendProcess.HasExited) {
            Write-Error-Msg "Frontend process exited unexpectedly. Check logs at $FRONTEND_LOG"
            break
        }
    }
} catch {
    # Ctrl+C or other interrupt
} finally {
    Cleanup
}
