param(
    [string]$BrowserChannel = "msedge",
    [switch]$CaptureScreenshots
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$webRoot = Join-Path $projectRoot "apps/web"
$logs = Join-Path $projectRoot "data/local/saas-browser"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$env:SITE_URL = "http://localhost:3000"
$env:API_URL = "http://127.0.0.1:8000"
$env:NEXT_TELEMETRY_DISABLED = "1"
$env:PORTFOLIOIQ_BROWSER_CHANNEL = $BrowserChannel
if ($CaptureScreenshots) { $env:PORTFOLIOIQ_SCREENSHOTS = Join-Path $projectRoot "docs/screenshots" }

$apiProcess = $null
$webProcess = $null
$testExit = 1
try {
    $apiStart = @{
        FilePath = Join-Path $projectRoot "apps/api/.venv/Scripts/python.exe"
        ArgumentList = "-m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000 --no-access-log"
        WorkingDirectory = $projectRoot
        RedirectStandardOutput = Join-Path $logs "api-out.log"
        RedirectStandardError = Join-Path $logs "api-error.log"
    }
    $webStart = @{
        FilePath = (Get-Command node).Source
        ArgumentList = "node_modules/next/dist/bin/next start --hostname localhost --port 3000"
        WorkingDirectory = $webRoot
        RedirectStandardOutput = Join-Path $logs "web-out.log"
        RedirectStandardError = Join-Path $logs "web-error.log"
    }
    $apiProcess = Start-Process @apiStart -WindowStyle Hidden -PassThru
    $webProcess = Start-Process @webStart -WindowStyle Hidden -PassThru
    $ready = $false
    for ($index = 0; $index -lt 25; $index++) {
        if ($apiProcess.HasExited -or $webProcess.HasExited) { break }
        try {
            $health = Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 3
            $webResponse = Invoke-WebRequest "http://localhost:3000" -TimeoutSec 3
            if ($health.status -eq "ok" -and $webResponse.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 450 }
    }
    if (!$ready) { throw "The API or built website could not start. Inspect the smoke test logs." }
    Push-Location $webRoot
    try {
        npm run test:e2e
        $testExit = $LASTEXITCODE
    } finally { Pop-Location }
} finally {
    if ($webProcess -and !$webProcess.HasExited) { Stop-Process -Id $webProcess.Id }
    if ($apiProcess -and !$apiProcess.HasExited) { Stop-Process -Id $apiProcess.Id }
    foreach ($name in "api-error.log", "web-error.log") {
        $log = Join-Path $logs $name
        if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 10 }
    }
}
exit $testExit
