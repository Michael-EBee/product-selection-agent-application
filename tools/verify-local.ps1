param(
    [switch]$Measurements,
    [string]$ReportDirectory
)

$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskPython = Join-Path $taskRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Install the hash-locked project environment from README first' }
$taskNpm = (Get-Command npm.cmd -ErrorAction Stop).Source
function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Verification failed: $Executable (exit $LASTEXITCODE)" }
}

Push-Location -LiteralPath $taskRoot
try {
    Invoke-Checked $taskPython @('-m', 'pip', 'check')
    Invoke-Checked $taskPython @('-m', 'selection_agent.cli', 'export-openapi', '--check')
    Push-Location -LiteralPath (Join-Path $taskRoot 'frontend')
    try {
        Invoke-Checked $taskNpm @('run', 'api:check')
        Invoke-Checked $taskNpm @('run', 'typecheck')
        Invoke-Checked $taskNpm @('run', 'build')
    } finally { Pop-Location }
    Invoke-Checked $taskPython @('-m', 'pytest', '-s')
    if (-not $env:PLAYWRIGHT_BROWSERS_PATH) {
        $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $taskRoot 'runtime/ms-playwright'
    }
    Push-Location -LiteralPath (Join-Path $taskRoot 'frontend')
    try { Invoke-Checked $taskNpm @('run', 'test:e2e') } finally { Pop-Location }
    if ($Measurements) {
        if (-not $ReportDirectory) {
            $ReportDirectory = Join-Path $taskRoot ('runtime/acceptance-' + [Guid]::NewGuid().ToString())
        }
        Invoke-Checked $taskPython @('tools/local_acceptance.py', '--output', $ReportDirectory)
    } else {
        Write-Output 'Checks passed. Fixed-load/resource measurements were not requested; use -Measurements for task 09 reproduction.'
    }
} finally { Pop-Location }
