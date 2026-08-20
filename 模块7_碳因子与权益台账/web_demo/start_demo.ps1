param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$demoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonPath = Join-Path $demoRoot "backend\.venv\Scripts\python.exe"
$frontendPath = Join-Path $demoRoot "frontend"
$backendPath = Join-Path $demoRoot "backend"
$pidFile = Join-Path $demoRoot ".demo-pids.json"
$logDir = Join-Path $demoRoot ".demo-logs"
$backendOut = Join-Path $logDir "backend.stdout.log"
$backendErr = Join-Path $logDir "backend.stderr.log"
$frontendOut = Join-Path $logDir "frontend.stdout.log"
$frontendErr = Join-Path $logDir "frontend.stderr.log"

function Test-PortAvailable([int]$Port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    return $listeners.Count -eq 0
}

function Wait-HttpReady([string]$Uri, [System.Diagnostics.Process]$Process, [int]$Attempts = 40) {
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        if ($Process.HasExited) { return $false }
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) { return $true }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

function Stop-ProcessTree([int]$RootId) {
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$RootId" -ErrorAction SilentlyContinue)
    foreach ($child in $children) { Stop-ProcessTree -RootId $child.ProcessId }
    if (Get-Process -Id $RootId -ErrorAction SilentlyContinue) {
        Stop-Process -Id $RootId -Force -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Backend virtual environment is missing. See README.md."
}
if (-not (Test-Path -LiteralPath (Join-Path $frontendPath "node_modules"))) {
    throw "Frontend dependencies are missing. See README.md."
}
if (-not (Test-PortAvailable 8007)) { throw "Port 8007 is already in use. Run .\stop_demo.ps1 or stop the existing service." }
if (-not (Test-PortAvailable 5177)) { throw "Port 5177 is already in use. Run .\stop_demo.ps1 or stop the existing service." }

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
Remove-Item -LiteralPath $backendOut, $backendErr, $frontendOut, $frontendErr -Force -ErrorAction SilentlyContinue
$backend = $null
$frontend = $null

try {
    Write-Host "Starting backend..."
    $backend = Start-Process -FilePath $pythonPath -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8007" -WorkingDirectory $backendPath -WindowStyle Hidden -RedirectStandardOutput $backendOut -RedirectStandardError $backendErr -PassThru
    if (-not (Wait-HttpReady -Uri "http://127.0.0.1:8007/api/health" -Process $backend)) {
        throw "Backend health check failed. See $backendErr"
    }
    if (-not (Wait-HttpReady -Uri "http://127.0.0.1:8007/api/bootstrap" -Process $backend)) {
        throw "Backend bootstrap check failed. See $backendErr"
    }

    Write-Host "Backend is ready. Starting frontend..."
    $frontend = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $frontendPath -WindowStyle Hidden -RedirectStandardOutput $frontendOut -RedirectStandardError $frontendErr -PassThru
    if (-not (Wait-HttpReady -Uri "http://127.0.0.1:5177" -Process $frontend)) {
        throw "Frontend health check failed. See $frontendErr"
    }

    @{ backend = $backend.Id; frontend = $frontend.Id } | ConvertTo-Json | Set-Content -LiteralPath $pidFile -Encoding UTF8
    Write-Host "Module 7 demo is ready." -ForegroundColor Green
    Write-Host "Frontend: http://127.0.0.1:5177"
    Write-Host "API docs: http://127.0.0.1:8007/docs"
    Write-Host "Logs: $logDir"
    Write-Host "Run .\stop_demo.ps1 to stop."

    if (-not $NoBrowser) {
        Start-Process "http://127.0.0.1:5177"
    }
} catch {
    if ($frontend) { Stop-ProcessTree -RootId $frontend.Id }
    if ($backend) { Stop-ProcessTree -RootId $backend.Id }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    Write-Error $_
}
