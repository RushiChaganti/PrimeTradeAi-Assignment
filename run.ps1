# =============================================================================
# run.ps1 — Binance Futures Testnet Trading Bot Launcher
# Supports: Windows PowerShell 5.1+ / PowerShell 7+
# Usage:
#   Right-click → "Run with PowerShell"   OR
#   .\run.ps1              → interactive menu
#   .\run.ps1 cli          → jump straight to CLI order placer
#   .\run.ps1 telegram     → jump straight to Telegram bot
#
# First-time: if execution policy blocks the script, run once:
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
# =============================================================================

param(
    [ValidateSet("cli", "telegram", "menu", "")]
    [string]$Mode = "menu"
)

$ErrorActionPreference = "Stop"

# ── Paths ─────────────────────────────────────────────────────────────────────
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Definition
$VenvDir     = Join-Path $ScriptDir ".venv"
$EnvFile     = Join-Path $ScriptDir ".env"
$EnvExample  = Join-Path $ScriptDir ".env.example"
$Requirements= Join-Path $ScriptDir "requirements.txt"
$LogDir      = Join-Path $ScriptDir "logs"
$PythonExe   = ""

# ── Colour helpers ────────────────────────────────────────────────────────────
function Write-Info    { param($m) Write-Host "[INFO]  $m" -ForegroundColor Cyan }
function Write-Ok      { param($m) Write-Host "[OK]    $m" -ForegroundColor Green }
function Write-Warn    { param($m) Write-Host "[WARN]  $m" -ForegroundColor Yellow }
function Write-Err     { param($m) Write-Host "[ERROR] $m" -ForegroundColor Red }
function Die           { param($m) Write-Err $m; Read-Host "Press Enter to exit"; exit 1 }

# ── Banner ────────────────────────────────────────────────────────────────────
function Show-Banner {
    Write-Host ""
    Write-Host "  ╔══════════════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host "  ║   Binance Futures Testnet  —  Trading Bot    ║" -ForegroundColor Cyan
    Write-Host "  ╚══════════════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host ""
}

# ── Step 1: Python check ──────────────────────────────────────────────────────
function Check-Python {
    Write-Info "Checking Python 3 installation…"
    $candidates = @("python", "python3", "py")
    foreach ($cmd in $candidates) {
        try {
            $ver = & $cmd --version 2>&1
            if ($ver -match "Python 3") {
                Write-Ok "Found $ver"
                $script:PythonExe = $cmd
                return
            }
        } catch {}
    }
    Die "Python 3 not found. Install from https://python.org (tick 'Add to PATH') and re-run."
}

# ── Step 2: Virtual environment ───────────────────────────────────────────────
function Setup-Venv {
    if (Test-Path $VenvDir) {
        Write-Info "Virtual environment already exists — skipping creation."
    } else {
        Write-Info "Creating virtual environment at .venv …"
        & $script:PythonExe -m venv $VenvDir
        Write-Ok "Virtual environment created."
    }

    # Activate
    $activateScript = Join-Path $VenvDir "Scripts\Activate.ps1"
    if (-not (Test-Path $activateScript)) {
        Die "Could not find venv activation script at: $activateScript"
    }
    & $activateScript
    Write-Ok "Virtual environment activated."
}

# ── Step 3: Dependencies ──────────────────────────────────────────────────────
function Install-Deps {
    Write-Info "Installing / verifying dependencies…"
    & pip install --quiet --upgrade pip
    & pip install --quiet -r $Requirements
    Write-Ok "Dependencies up to date."
}

# ── Step 4: .env validation ───────────────────────────────────────────────────
function Load-Env {
    # Create .env from example if missing
    if (-not (Test-Path $EnvFile)) {
        Write-Warn ".env not found."
        if (Test-Path $EnvExample) {
            Copy-Item $EnvExample $EnvFile
            Write-Warn "Created .env from .env.example — please fill in your credentials."
        } else {
            Die ".env.example also missing. Create a .env file manually."
        }

        Write-Host ""
        Write-Host "  Required variables:" -ForegroundColor White
        Write-Host "    BINANCE_TESTNET_API_KEY"
        Write-Host "    BINANCE_TESTNET_API_SECRET"
        Write-Host "    TELEGRAM_BOT_TOKEN       (Telegram mode only)"
        Write-Host "    TELEGRAM_ALLOWED_USERS   (Telegram mode only)"
        Write-Host ""
        $open = Read-Host "  Open .env in Notepad now? [y/N]"
        if ($open -match "^[Yy]$") {
            Start-Process notepad -ArgumentList $EnvFile -Wait
        }
    }

    # Parse .env into the current process environment
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and $line -notmatch "^\s*#") {
            $parts = $line -split "=", 2
            if ($parts.Count -eq 2) {
                $key = $parts[0].Trim()
                $val = $parts[1].Trim().Trim('"').Trim("'")
                [System.Environment]::SetEnvironmentVariable($key, $val, "Process")
            }
        }
    }

    # Validate required keys
    $missing = @()
    if (-not $env:BINANCE_TESTNET_API_KEY)    { $missing += "BINANCE_TESTNET_API_KEY" }
    if (-not $env:BINANCE_TESTNET_API_SECRET) { $missing += "BINANCE_TESTNET_API_SECRET" }

    if ($missing.Count -gt 0) {
        Write-Err "Missing required .env values:"
        $missing | ForEach-Object { Write-Host "    • $_" -ForegroundColor Red }
        Die "Fill them in and re-run."
    }

    Write-Ok ".env loaded and validated."
}

# ── Step 5: Log directory ─────────────────────────────────────────────────────
function Ensure-Logs {
    if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
    Write-Ok "Log directory ready → $LogDir"
}

# ── Mode: CLI ─────────────────────────────────────────────────────────────────
function Run-Cli {
    Write-Host ""
    Write-Host "── CLI Order Placer ──────────────────────────────" -ForegroundColor White
    Write-Host ""
    Write-Host "  Examples:" -ForegroundColor Gray
    Write-Host "    MARKET : python cli.py place --symbol BTCUSDT --side BUY  --type MARKET --quantity 0.01"
    Write-Host "    LIMIT  : python cli.py place --symbol ETHUSDT --side SELL --type LIMIT  --quantity 0.1 --price 3200"
    Write-Host "    STOP   : python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 55000"
    Write-Host ""
    Write-Host "  Build your order interactively:" -ForegroundColor White
    Write-Host ""

    $symbol = Read-Host "  Symbol   (e.g. BTCUSDT)"
    $side   = Read-Host "  Side     [BUY/SELL]"
    $type   = Read-Host "  Type     [MARKET/LIMIT/STOP_MARKET]"
    $qty    = Read-Host "  Quantity (e.g. 0.01)"

    $extraArgs = @()
    $typeUpper = $type.ToUpper()

    if ($typeUpper -eq "LIMIT") {
        $price = Read-Host "  Limit Price"
        $extraArgs += "--price", $price
    } elseif ($typeUpper -eq "STOP_MARKET") {
        $stopPrice = Read-Host "  Stop Price"
        $extraArgs += "--stop-price", $stopPrice
    }

    Write-Host ""
    Write-Info "Running order…"

    & python (Join-Path $ScriptDir "cli.py") place `
        --symbol   $symbol `
        --side     $side `
        --type     $type `
        --quantity $qty `
        @extraArgs
}

# ── Mode: Telegram ────────────────────────────────────────────────────────────
function Run-Telegram {
    if (-not $env:TELEGRAM_BOT_TOKEN) {
        Die "TELEGRAM_BOT_TOKEN is not set in .env. Add it and re-run."
    }
    if (-not $env:TELEGRAM_ALLOWED_USERS) {
        Write-Warn "TELEGRAM_ALLOWED_USERS is not set — bot will be open to everyone!"
    }
    Write-Info "Starting Telegram bot (Ctrl+C to stop)…"
    Write-Host ""
    & python (Join-Path $ScriptDir "telegram_bot.py")
}

# ── Main menu ─────────────────────────────────────────────────────────────────
function Show-Menu {
    Write-Host "  Select mode:" -ForegroundColor White
    Write-Host "    1)  CLI      — place a single order now"
    Write-Host "    2)  Telegram — run the persistent bot"
    Write-Host "    Q)  Quit"
    Write-Host ""
    $choice = Read-Host "  Choice [1/2/Q]"

    switch ($choice.ToUpper()) {
        "1"  { Run-Cli }
        "CLI"{ Run-Cli }
        "2"  { Run-Telegram }
        "T"  { Run-Telegram }
        "Q"  { Write-Host "Goodbye."; exit 0 }
        default {
            Write-Warn "Invalid choice '$choice'"
            Show-Menu
        }
    }
}

# ── Entry ─────────────────────────────────────────────────────────────────────
Show-Banner
Check-Python
Setup-Venv
Install-Deps
Load-Env
Ensure-Logs
Write-Host ""

switch ($Mode.ToLower()) {
    "cli"      { Run-Cli }
    "telegram" { Run-Telegram }
    default    { Show-Menu }
}