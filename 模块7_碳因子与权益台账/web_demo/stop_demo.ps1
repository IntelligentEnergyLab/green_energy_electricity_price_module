$ErrorActionPreference = "Stop"
$demoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $demoRoot ".demo-pids.json"

function Stop-ProcessTree([int]$RootId) {
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$RootId" -ErrorAction SilentlyContinue)
    foreach ($child in $children) { Stop-ProcessTree -RootId $child.ProcessId }
    if (Get-Process -Id $RootId -ErrorAction SilentlyContinue) {
        Stop-Process -Id $RootId -Force -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path -LiteralPath $pidFile)) {
    Write-Host "No process record found for this demo."
    exit 0
}

$ids = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
foreach ($processId in @($ids.frontend, $ids.backend)) {
    if ($processId) { Stop-ProcessTree -RootId $processId }
}
Remove-Item -LiteralPath $pidFile -Force
Write-Host "Module 7 demo services stopped."
