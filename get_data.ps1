<#
.SYNOPSIS
    Daily end-of-day data pipeline for PTV Investing.
    1. Downloads latest Schwab price histories and option chains (and updates Excel/HP_file).
    2. Rebuilds all Gann N-bar swing JSON files in swings\.
    3. Exports combined swing + TA-Lib summary CSV to swings\ta_output.csv.
    4. Exports ATM (~30 DTE) option summary CSV to swings\option_summary.csv.
#>

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$Python = Join-Path $RootDir "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Error "Python interpreter not found at '$Python'. Check that backend\.venv exists."
    exit 1
}

function Invoke-Step {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string[]]$Arguments
    )

    Write-Host ""
    Write-Host "=== [$((Get-Date).ToString('HH:mm:ss'))] $Name ===" -ForegroundColor Cyan
    $stepTimer = [System.Diagnostics.Stopwatch]::StartNew()

    & $Python @Arguments
    $exitCode = $LASTEXITCODE

    $stepTimer.Stop()
    if ($exitCode -ne 0) {
        Write-Host "FAILED: $Name (exit code $exitCode) after $($stepTimer.Elapsed.ToString('mm\:ss'))" -ForegroundColor Red
        exit $exitCode
    }

    Write-Host "DONE: $Name ($($stepTimer.Elapsed.ToString('mm\:ss')))" -ForegroundColor Green
}

$totalTimer = [System.Diagnostics.Stopwatch]::StartNew()
Push-Location $RootDir

try {
    Write-Host "Starting PTV Investing EOD data pipeline in $RootDir ..." -ForegroundColor Yellow

    Invoke-Step -Name "1/4 Download Schwab stock & option data" -Arguments @(
        "src\get_stock_data.py"
    )

    Invoke-Step -Name "2/4 Build Gann swing JSON files" -Arguments @(
        "src\Progs\run_swings.py"
    )

    Invoke-Step -Name "3/4 Export swing + TA-Lib summary CSV" -Arguments @(
        "src\Progs\run_swings.py",
        "--CSV_Data",
        "swings\ta_output.csv"
    )

    Invoke-Step -Name "4/4 Export option summary CSV" -Arguments @(
        "src\Progs\option_summary.py",
        "--out",
        "swings\option_summary.csv"
    )

    $totalTimer.Stop()
    Write-Host ""
    Write-Host "All steps completed successfully in $($totalTimer.Elapsed.ToString('mm\:ss'))." -ForegroundColor Green
}
finally {
    Pop-Location
}
