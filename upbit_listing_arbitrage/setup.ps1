<#
.SYNOPSIS
    One-shot installer for the Upbit listing bot on Windows.

.DESCRIPTION
    - Verifies Python 3.10+
    - Creates .venv in the repo root
    - Installs requirements.txt (uvloop is auto-skipped on Windows)
    - Copies .env.example -> .env if missing
    - Runs pytest

.USAGE
    cd <repo>\upbit_listing_arbitrage
    .\setup.ps1
#>

$ErrorActionPreference = "Stop"
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot    = Split-Path -Parent $ScriptDir
$VenvDir     = Join-Path $RepoRoot ".venv"
$VenvPython  = Join-Path $VenvDir  "Scripts\python.exe"
$Requirements = Join-Path $ScriptDir "requirements.txt"
$EnvExample  = Join-Path $ScriptDir ".env.example"
$EnvFile     = Join-Path $ScriptDir ".env"

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "    [ok] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "    [warn] $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "    [fail] $msg" -ForegroundColor Red; exit 1 }

# ---- 1. Python check ----
Step "Checking Python 3.10+"
$pythonCmd = $null
foreach ($cmd in @("python", "py -3", "python3")) {
    try {
        $ver = & cmd /c "$cmd --version 2>&1"
        if ($ver -match "Python (\d+)\.(\d+)") {
            $major = [int]$Matches[1]; $minor = [int]$Matches[2]
            if ($major -gt 3 -or ($major -eq 3 -and $minor -ge 10)) {
                $pythonCmd = $cmd
                Ok "$cmd -> $ver"
                break
            }
        }
    } catch { }
}
if (-not $pythonCmd) {
    Fail "Python 3.10+ not found. Install from https://python.org (check 'Add Python to PATH')."
}

# ---- 2. Create venv ----
Step "Creating virtual environment at $VenvDir"
if (Test-Path $VenvDir) {
    Ok "venv already exists"
} else {
    & cmd /c "$pythonCmd -m venv `"$VenvDir`""
    if (-not (Test-Path $VenvPython)) { Fail "venv creation failed" }
    Ok "venv created"
}

# ---- 3. Upgrade pip ----
Step "Upgrading pip"
& $VenvPython -m pip install --upgrade pip --quiet
Ok "pip upgraded"

# ---- 4. Install requirements ----
Step "Installing requirements"
if (-not (Test-Path $Requirements)) { Fail "$Requirements not found" }
& $VenvPython -m pip install -r $Requirements --quiet
if ($LASTEXITCODE -ne 0) { Fail "pip install failed" }
Ok "requirements installed (uvloop is skipped on Windows by design)"

# ---- 5. Install pytest (for verification only) ----
Step "Installing pytest"
& $VenvPython -m pip install pytest --quiet
Ok "pytest installed"

# ---- 6. .env scaffolding ----
Step "Setting up .env"
if (Test-Path $EnvFile) {
    Ok ".env already exists (not overwriting)"
} else {
    Copy-Item $EnvExample $EnvFile
    Ok ".env created from template"
    Warn "Edit $EnvFile and fill in: GATE_API_KEY, GATE_API_SECRET, DISCORD_WEBHOOK_URL"
}

# ---- 7. Run tests ----
Step "Running unit tests"
Push-Location $RepoRoot
try {
    & $VenvPython -m pytest upbit_listing_arbitrage/tests -q
    if ($LASTEXITCODE -ne 0) { Fail "tests failed" }
    Ok "all tests passed"
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host " Setup complete." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""
Write-Host " Next steps:" -ForegroundColor White
Write-Host "  1. Open $EnvFile in notepad and fill the three secrets" -ForegroundColor White
Write-Host "  2. Test Discord webhook:" -ForegroundColor White
Write-Host "       $VenvPython -m upbit_listing_arbitrage.tools.test_discord" -ForegroundColor Gray
Write-Host "  3. Foreground DRY_RUN trial (Ctrl+C to stop):" -ForegroundColor White
Write-Host "       .\run_bot.bat" -ForegroundColor Gray
Write-Host "  4. Register Task Scheduler entry for 24/7 (see WINDOWS_SETUP.md)" -ForegroundColor White
Write-Host ""
