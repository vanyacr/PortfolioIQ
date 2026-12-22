param(
    [string]$Distro = "Ubuntu",
    [string]$SupabaseCli = "./data/local/auth-tools/supabase",
    [switch]$KeepRunning
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectInWsl = (wsl -d $Distro -- wslpath -a -u $projectRoot).Trim()
$webRoot = Join-Path $projectRoot "apps/web"
$python = Join-Path $projectRoot "apps/api/.venv/Scripts/python.exe"
$logs = Join-Path $projectRoot "data/local/auth-tools"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$testExit = 1
$wslKeepAlive = Start-Process -FilePath wsl.exe -ArgumentList @("-d", $Distro, "--", "tail", "-f", "/dev/null") -WindowStyle Hidden -PassThru
try {
    $settings = @{}
    $statusLines = wsl -d $Distro --cd $projectInWsl -- $SupabaseCli status -o env 2>$null
    if ($LASTEXITCODE -ne 0) { throw "Start the PortfolioIQ Supabase stack in WSL first." }
    foreach ($line in $statusLines) {
        if ($line -match '^([A-Z_]+)="(.*)"$') { $settings[$Matches[1]] = $Matches[2] }
    }
    $authUrl = if ($settings.API_URL) { $settings.API_URL } else { $settings.SUPABASE_URL }
    $publishable = if ($settings.PUBLISHABLE_KEY) { $settings.PUBLISHABLE_KEY } else { $settings.ANON_KEY }
    $serviceRole = if ($settings.SERVICE_ROLE_KEY) { $settings.SERVICE_ROLE_KEY } else { $settings.SECRET_KEY }
    $mailpit = if ($settings.MAILPIT_URL) { $settings.MAILPIT_URL } elseif ($settings.INBUCKET_URL) { $settings.INBUCKET_URL } else { "http://127.0.0.1:54324" }
    if (!$authUrl -or !$publishable -or !$serviceRole -or !$settings.DB_URL) {
        throw "Supabase CLI status is missing its local API URL, keys or database URL."
    }
    foreach ($url in @($authUrl, $mailpit)) {
        if (([uri]$url).Host -notin @("localhost", "127.0.0.1")) { throw "Only loopback Supabase and Mailpit are allowed." }
    }
    foreach ($url in @("http://localhost:3300", "http://127.0.0.1:8300/health")) {
        $uri = [uri]$url
        $client = [Net.Sockets.TcpClient]::new()
        try {
            try { $client.Connect($uri.Host, $uri.Port) } catch [Net.Sockets.SocketException] {}
            if ($client.Connected) { throw "Port $($uri.Port) is already in use. Stop the existing auth test process before rerunning." }
        } finally { $client.Dispose() }
    }

    $env:PORTFOLIOIQ_LOCAL_ADMIN_DSN = $settings.DB_URL
    try {
        $env:DATABASE_URL = (& $python (Join-Path $PSScriptRoot "local_auth_database.py")).Trim()
        if ($LASTEXITCODE -ne 0 -or !$env:DATABASE_URL) { throw "Could not provision the local API database login." }
    } finally { Remove-Item Env:PORTFOLIOIQ_LOCAL_ADMIN_DSN -ErrorAction SilentlyContinue }

    $env:SITE_URL = "http://localhost:3300"
    $env:API_URL = "http://127.0.0.1:8300"
    $env:SUPABASE_URL = $authUrl
    $env:SUPABASE_PUBLISHABLE_KEY = $publishable
    $env:SUPABASE_SERVICE_ROLE_KEY = $serviceRole
    $env:NEXT_PUBLIC_SUPABASE_URL = $authUrl
    $env:NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = $publishable
    $env:RECOVERY_COOKIE_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    $env:CORS_ORIGINS = $env:SITE_URL
    $env:NEXT_TELEMETRY_DISABLED = "1"
    $env:PLAYWRIGHT_BASE_URL = $env:SITE_URL
    $env:PLAYWRIGHT_LOCAL_SUPABASE_URL = $authUrl
    $env:PLAYWRIGHT_SUPABASE_MAILPIT_URL = $mailpit
    $env:PLAYWRIGHT_ENABLE_ACCOUNT_DELETION = "1"
    $env:PORTFOLIOIQ_BROWSER_CHANNEL = "msedge"

    $apiProcess = $null
    $webProcess = $null
    try {
        $apiOptions = @{
            FilePath = $python
            ArgumentList = "-m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8300 --no-access-log"
            WorkingDirectory = $projectRoot
            RedirectStandardOutput = Join-Path $logs "api-out.log"
            RedirectStandardError = Join-Path $logs "api-error.log"
        }
        $webOptions = @{
            FilePath = (Get-Command node).Source
            ArgumentList = "node_modules/next/dist/bin/next dev --hostname localhost --port 3300"
            WorkingDirectory = $webRoot
            RedirectStandardOutput = Join-Path $logs "web-out.log"
            RedirectStandardError = Join-Path $logs "web-error.log"
        }
        $apiProcess = Start-Process @apiOptions -WindowStyle Hidden -PassThru
        $webProcess = Start-Process @webOptions -WindowStyle Hidden -PassThru
        $ready = $false
        for ($index = 0; $index -lt 30; $index++) {
            if ($apiProcess.HasExited -or $webProcess.HasExited) { break }
            try {
                $health = Invoke-RestMethod "$env:API_URL/health" -TimeoutSec 3
                $webResponse = Invoke-WebRequest "$env:SITE_URL/sign-in" -TimeoutSec 8
                $authHealth = Invoke-WebRequest "$authUrl/auth/v1/health" -Headers @{ apikey = $publishable } -TimeoutSec 3
                if ($health.status -eq "ok" -and $webResponse.StatusCode -eq 200 -and $authHealth.StatusCode -eq 200) { $ready = $true; break }
            } catch { Start-Sleep -Milliseconds 500 }
        }
        if (!$ready) { throw "The local auth web app and API were not ready. See the ignored logs in $logs." }
        Push-Location $webRoot
        try {
            npm run test:e2e -- tests/e2e/local-auth.spec.ts
            $testExit = $LASTEXITCODE
        } finally { Pop-Location }
    } finally {
        if ($KeepRunning -and $testExit -eq 0) {
            [pscustomobject]@{ App = $env:SITE_URL; Mailpit = $mailpit; WebProcess = $webProcess.Id; ApiProcess = $apiProcess.Id; WslKeepAliveProcess = $wslKeepAlive.Id } |
                ConvertTo-Json | Tee-Object -FilePath (Join-Path $logs "auth-processes.json")
        } else {
            if ($webProcess -and !$webProcess.HasExited) { Stop-Process -Id $webProcess.Id }
            if ($apiProcess -and !$apiProcess.HasExited) { Stop-Process -Id $apiProcess.Id }
        }
    }
} finally {
    if ((!$KeepRunning -or $testExit -ne 0) -and !$wslKeepAlive.HasExited) { Stop-Process -Id $wslKeepAlive.Id }
}
exit $testExit
